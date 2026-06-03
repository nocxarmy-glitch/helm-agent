"""
HELM Agent Core Runtime — Sheet 9 enhanced.
Launches Guardian process, integrates Audit Trail, HELM Score scheduling.
"""

import sys
import os
import json
import uuid
import hashlib
import base64
import argparse
import asyncio
import threading
import subprocess
from pathlib import Path
from cryptography.fernet import Fernet

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

from agent.dispatcher    import Dispatcher
from agent.persona_engine import PersonaEngine

CONFIG_PATH = root_dir / "config" / "settings.json"


# ── Key management ───────────────────────────────────────────────────

def get_machine_secret() -> bytes:
    node   = uuid.getnode()
    digest = hashlib.sha256(str(node).encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


def encrypt_key(plain_key: str) -> str:
    return Fernet(get_machine_secret()).encrypt(plain_key.encode("utf-8")).decode("utf-8")


def decrypt_key(encrypted_key: str) -> str:
    return Fernet(get_machine_secret()).decrypt(encrypted_key.encode("utf-8")).decode("utf-8")


def get_config() -> dict:
    if not CONFIG_PATH.exists():
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        default_config = {
            "openrouter_api_key": "",
            "telegram_bot_token": "",
            "telegram_mode":      False,
            "whitelist":          [],
            "blacklist":          [],
        }
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(default_config, f, indent=4)
        return default_config

    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_or_setup_openrouter_config():
    config = get_config()
    if not config.get("openrouter_api_key"):
        print("Enter your OpenRouter API key: ", end="", flush=True)
        raw_key = input().strip()
        config["openrouter_api_key"] = encrypt_key(raw_key)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
        return raw_key
    try:
        return decrypt_key(config["openrouter_api_key"])
    except Exception:
        print("Failed to decrypt API key. Enter your OpenRouter API key: ", end="", flush=True)
        raw_key = input().strip()
        config["openrouter_api_key"] = encrypt_key(raw_key)
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4)
        return raw_key


def setup_telegram():
    config = get_config()
    print("=== TELEGRAM SETUP ===")
    token = input("Enter your Telegram Bot Token: ").strip()
    if not token:
        print("Token cannot be empty. Setup aborted.")
        return
    config["telegram_bot_token"] = encrypt_key(token)

    whitelist_raw = input("Enter whitelist user IDs/usernames (comma separated): ").strip()
    whitelist = []
    for w in whitelist_raw.split(","):
        w = w.strip()
        if not w:
            continue
        whitelist.append(int(w) if w.isdigit() else w)

    config["whitelist"]    = whitelist
    config["telegram_mode"] = True
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)
    print("Telegram setup complete!")
    sys.exit(0)


def run_telegram_thread(token, dispatcher):
    from channels.telegram import start_telegram_bot
    start_telegram_bot(token, dispatcher)


# ── Guardian launch ───────────────────────────────────────────────────

def start_guardian() -> subprocess.Popen:
    """Launch Guardian as a standalone background subprocess."""
    guardian_script = root_dir / "agent" / "guardian.py"
    if not guardian_script.exists():
        print("[Runtime] Guardian script not found — skipping.", flush=True)
        return None
    try:
        proc = subprocess.Popen(
            [sys.executable, str(guardian_script)],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        # Read first line to confirm startup
        first_line = proc.stdout.readline()
        if first_line:
            print(f"[Runtime] {first_line.strip()}", flush=True)
        return proc
    except Exception as e:
        print(f"[Runtime] Failed to start Guardian: {e}", flush=True)
        return None


# ── Audit / Replay CLI ────────────────────────────────────────────────

def handle_audit_command(args):
    from agent.audit_trail import audit_trail

    if args.replay:
        print(audit_trail.replay(args.replay))
        sys.exit(0)

    # Query mode
    last_hours      = int(args.last.rstrip("h")) if args.last else None
    event_type_arg  = args.type or None
    min_cost        = int(args.cost_over) if args.cost_over else None
    destructive     = args.destructive

    events = audit_trail.query(
        last_hours=last_hours,
        event_type=event_type_arg,
        min_cost=min_cost,
        destructive_only=destructive,
    )

    if not events:
        print("No matching audit events.")
        sys.exit(0)

    for evt in events:
        ts    = evt.get("timestamp", "?")[:19].replace("T", " ")
        etype = evt.get("type", "?")
        tok   = evt.get("cost_tokens", 0)
        rev   = "" if evt.get("reversible", True) else " [IRREVERSIBLE]"
        print(f"[{ts}] {etype}{rev}  {tok} tok")
    sys.exit(0)


# ── HELM Score scheduler ──────────────────────────────────────────────

def maybe_run_weekly_score():
    try:
        from agent.helm_score import helm_score
        if helm_score.days_since_last_run() >= 7:
            print("[HelmScore] Running weekly score...", flush=True)
            threading.Thread(target=helm_score.send_weekly_report, daemon=True).start()
    except Exception as e:
        print(f"[HelmScore] Error: {e}", flush=True)


# ── Main ──────────────────────────────────────────────────────────────

async def main():
    parser = argparse.ArgumentParser(description="HELM Agent Core Runtime")
    parser.add_argument("--setup-telegram",  action="store_true", help="Run Telegram setup")
    parser.add_argument("--telegram",        action="store_true", help="Run TUI + Telegram")
    parser.add_argument("--setup-persona",   action="store_true", help="Re-run persona setup")
    parser.add_argument("--no-guardian",     action="store_true", help="Skip Guardian process")

    # Audit sub-commands
    parser.add_argument("--audit",           action="store_true", help="Query audit log")
    parser.add_argument("--replay",          metavar="SESSION_ID",  help="Replay a session")
    parser.add_argument("--last",            metavar="Nh",          help="Filter last N hours (e.g. 24h)")
    parser.add_argument("--type",            metavar="TYPE",        help="Filter by event type")
    parser.add_argument("--cost-over",       metavar="TOKENS",      help="Filter by min cost tokens")
    parser.add_argument("--destructive",     action="store_true",   help="Show only destructive ops")

    args = parser.parse_args()

    if args.setup_telegram:
        setup_telegram()
        return

    if args.audit or args.replay:
        handle_audit_command(args)
        return

    # ── Guardian startup ─────────────────────────────────────────────
    guardian_proc = None
    if not args.no_guardian:
        guardian_proc = start_guardian()

    # ── API key ──────────────────────────────────────────────────────
    api_key = load_or_setup_openrouter_config()

    # ── Persona ──────────────────────────────────────────────────────
    persona = PersonaEngine()
    if args.setup_persona or persona.is_first_run():
        persona.run_first_run_setup()

    # ── Dispatcher ───────────────────────────────────────────────────
    dispatcher = Dispatcher(api_key=api_key)

    # ── Hermes skill sync ────────────────────────────────────────────
    from agent.skill_loader import setup_hermes_symlink
    setup_hermes_symlink()

    # ── Startup info ─────────────────────────────────────────────────
    skills      = dispatcher.skill_manager.list_skills()
    num_skills  = len(skills)
    num_enabled = sum(1 for s in skills if s.get("enabled"))
    s_name      = persona.surface_name if hasattr(persona, "surface_name") else persona.get_surface_name()
    agent_display = f"NoxGPT-AI | {s_name}" if s_name else "NoxGPT-AI"

    config    = get_config()
    run_tg    = args.telegram or config.get("telegram_mode", False)
    mode_str  = "TUI + Telegram" if run_tg else "TUI"

    print(f"Agent:   {agent_display}")
    print(f"Model:   DeepSeek (via OpenRouter)")
    print(f"Skills:  {num_skills} available, {num_enabled} enabled")
    print(f"Mode:    {mode_str}")
    print(f"Guardian: {'active' if guardian_proc else 'offline'}")

    # ── Audit: log session start ──────────────────────────────────────
    from agent.audit_trail import audit_trail
    audit_trail.log_session_start(surface_name=s_name or "")

    # ── Cost Brain: start session ─────────────────────────────────────
    from agent.cost_brain import cost_brain
    import uuid as _uuid
    session_id = f"sess_{_uuid.uuid4().hex[:8]}"
    cost_brain.start_session(session_id)

    # ── HELM Score: weekly check ──────────────────────────────────────
    maybe_run_weekly_score()

    # ── Telegram thread ───────────────────────────────────────────────
    tasks = []
    if run_tg:
        try:
            token = decrypt_key(config["telegram_bot_token"])
            tasks.append(asyncio.to_thread(run_telegram_thread, token, dispatcher))
        except Exception:
            print("Failed to start Telegram. Run --setup-telegram first.")

    # ── TUI ───────────────────────────────────────────────────────────
    from agent.helm_tui import HELMTUI
    tui_app = HELMTUI(dispatcher)
    tasks.append(tui_app.run())

    try:
        await asyncio.gather(*tasks)
    finally:
        # Session end logging
        audit_trail.log_session_end(total_cost=cost_brain.session_cost())
        if guardian_proc:
            guardian_proc.terminate()


if __name__ == "__main__":
    asyncio.run(main())
