#!/usr/bin/env python3
"""
HELM Core Runtime
"""

import sys
import asyncio
from pathlib import Path

# ── Path setup ───────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# ── 0. Pre-flight Dependency Check ────────────────────────────────────
def preflight_check():
    import subprocess
    REQUIRED = {
        "rich": "rich",
        "requests": "requests",
        "cryptography": "cryptography",
        "telegram": "python-telegram-bot",
        "PIL": "Pillow",
        "psutil": "psutil",
        "playwright": "playwright",
        "playwright_stealth": "playwright-stealth",
        "mcp": "mcp",
        "aiohttp": "aiohttp",
        "prompt_toolkit": "prompt_toolkit"
    }
    missing = []
    for mod, pkg in REQUIRED.items():
        try:
            __import__(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print("\n[HELM] Missing dependency detected:")
        for m in missing:
            print(f"  - {m}")
        print("\nInstall now? [Y/N]")
        try:
            ans = input("> ").strip().lower()
        except KeyboardInterrupt:
            sys.exit(1)
        if ans == 'y':
            print("\n[HELM] Installing dependencies...")
            cmd = [sys.executable, "-m", "pip", "install"] + missing + ["--break-system-packages"]
            try:
                subprocess.check_call(cmd)
                print("\n[HELM] Dependencies installed successfully. Please restart HELM.")
            except Exception as e:
                print(f"\n[HELM] Failed to install dependencies: {e}")
                print("Please install them manually using:")
                print(f"pip install {' '.join(missing)} --break-system-packages")
            sys.exit(0)
        else:
            print("\n[HELM] Cannot start without required dependencies. Exiting.")
            sys.exit(1)

preflight_check()

# ── 1. Migrate old directories (silent, idempotent) ──────────────────
try:
    import helm as _helm_brain
    _helm_brain.migrate_helm_dirs()
except Exception as _e:
    print(f"[HELMTUI] Migration warning: {_e}")

# ── 2. Load & validate API key ───────────────────────────────────────
from agent.runtime import load_or_setup_openrouter_config
api_key = load_or_setup_openrouter_config()

# ── 3. Persona (first-run onboarding if needed) ──────────────────────
from agent.persona_engine import PersonaEngine
persona = PersonaEngine()

# ── 4. Dispatcher (brain + all Sheet 9 engines) ──────────────────────
from agent.dispatcher import Dispatcher
dispatcher = Dispatcher(api_key=api_key)

# ── 5. Hermes skill sync ─────────────────────────────────────────────
try:
    from agent.skill_loader import setup_hermes_symlink
    setup_hermes_symlink()
except Exception:
    pass

# ── 6. Guardian process ───────────────────────────────────────────────
from agent.runtime import start_guardian
_guardian_proc = start_guardian()

# ── 7. Audit + Cost Brain session init ────────────────────────────────
import uuid as _uuid
from agent.audit_trail import audit_trail
from agent.cost_brain import cost_brain

_session_id = f"sess_{_uuid.uuid4().hex[:8]}"
audit_trail.set_session(_session_id)
audit_trail.log_session_start(surface_name=persona.get_surface_name())
cost_brain.start_session(_session_id)

# ── 8. HELM Score weekly check ────────────────────────────────────────
import threading as _threading
try:
    from agent.helm_score import helm_score
    if helm_score.days_since_last_run() >= 7:
        _threading.Thread(target=helm_score.send_weekly_report, daemon=True).start()
except Exception:
    pass

# ── 9. Startup banner ─────────────────────────────────────────────────
from skills import skill_manager as _sm
_skills = _sm.list_skills()
_s_name = persona.get_surface_name()

print(f"\n⚓ HELM Agent — {_s_name}")
print(f"   Status   : HELM Core Initializing...")
print(f"   Skills   : {sum(1 for s in _skills if s.get('enabled'))}/{len(_skills)} active")
print(f"   Guardian : {'Active' if _guardian_proc else 'Offline'}")
print(f"   Session  : {_session_id}\n")

# ── 10. Telegram thread (optional) ───────────────────────────────────
import json as _json
_tg_thread = None
try:
    from agent.runtime import get_config, decrypt_key, run_telegram_thread
    _cfg = get_config()
    if _cfg.get("telegram_mode") and _cfg.get("telegram_bot_token"):
        _tg_token = decrypt_key(_cfg["telegram_bot_token"])
        _tg_thread = _threading.Thread(
            target=run_telegram_thread, args=(_tg_token, dispatcher), daemon=True
        )
        _tg_thread.start()
        print("[HELMTUI] Telegram thread started.")
except Exception as _e:
    pass  # Telegram optional

# ── 11. TUI (Rich — blocking event loop) ─────────────────────────────
async def _run():
    from agent.helm_tui import HELMTUI
    tui = HELMTUI(dispatcher)
    try:
        await tui.run()
    finally:
        # Cleanup on exit
        audit_trail.log_session_end(total_cost=cost_brain.session_cost())
        if _guardian_proc:
            try:
                _guardian_proc.terminate()
            except Exception:
                pass
        print("\n⚓ HELM session ended.")


if __name__ == "__main__":
    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        print("\n[HELMTUI] Interrupted.")
