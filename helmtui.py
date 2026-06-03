#!/usr/bin/env python3
"""
HELMTUI — The ONE and only entry point for the HELM Agent.

Connection model:
    python helmtui.py
        ↓
    Loads helm.py brain (API key, persona, memory)
        ↓
    Starts Dispatcher (all Sheet 9 engines)
        ↓
    Launches agent/helm_tui.py Rich TUI
        ↓
    All user messages → helm.py → response → TUI

No other entry point required. No duplicates.
"""

import sys
import asyncio
from pathlib import Path

# ── Path setup ───────────────────────────────────────────────────────
ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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
if persona.is_first_run():
    persona.run_first_run_setup()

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
print(f"   Brain    : helm.py (deepseek via OpenRouter)")
print(f"   Skills   : {sum(1 for s in _skills if s.get('enabled'))}/{len(_skills)} active")
print(f"   Guardian : {'active' if _guardian_proc else 'offline'}")
print(f"   Session  : {_session_id}")
print(f"   TUI      : agent/helm_tui.py (Rich)\n")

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
