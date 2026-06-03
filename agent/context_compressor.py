"""
HELM Context Compression Engine — Feature 7
Intelligently manages the context window before it overflows.
Solves OpenClaw's context compaction disasters.

Tiers (based on fill %):
  TIER 1: < 60%  — no action
  TIER 2: 60–80% — soft compress oldest 20%
  TIER 3: 80–95% — aggressive compress + snapshot
  TIER 4: > 95%  — HARD PAUSE (never auto-compress during destructive op)

Safety rule: NEVER compress mid-destructive-operation.
"""

import json
import datetime
from pathlib import Path
from typing import Optional

SESSIONS_DIR  = Path.home() / ".helm" / "sessions"
SNAPSHOTS_DIR = Path.home() / ".helm" / "snapshots"

# DeepSeek context window (tokens). We use chars as a proxy (1 tok ≈ 4 chars).
MODEL_CONTEXT_TOKENS  = 64_000
MODEL_CONTEXT_CHARS   = MODEL_CONTEXT_TOKENS * 4          # 256 000 chars
HELM_CONTEXT_BUDGET   = int(MODEL_CONTEXT_CHARS * 0.80)   # leave 20% for output

TIER2_THRESHOLD = 0.60
TIER3_THRESHOLD = 0.80
TIER4_THRESHOLD = 0.95

# Track whether a destructive operation is currently in flight
_destructive_in_progress: bool = False


def set_destructive_in_progress(value: bool):
    global _destructive_in_progress
    _destructive_in_progress = value


def is_destructive_in_progress() -> bool:
    return _destructive_in_progress


def _measure_history(history: list) -> int:
    return sum(len(m.get("content", "")) for m in history)


def _fill_ratio(history: list) -> float:
    return _measure_history(history) / HELM_CONTEXT_BUDGET


def _save_snapshot(session_id: str, history: list, extra: dict = None):
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%S")
    snap = {
        "session_id":  session_id,
        "timestamp":   ts,
        "history":     history,
        "extra":       extra or {},
    }
    snap_file = SNAPSHOTS_DIR / f"{session_id}_{ts}.json"
    with open(snap_file, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)
    return snap_file


def _compress_summary_with_llm(history_slice: list) -> str:
    """Ask LLM to compress a chunk of history into key facts."""
    try:
        import helm
        parts = []
        for m in history_slice:
            prefix = "User:" if m["role"] == "user" else "HELM:"
            parts.append(f"{prefix} {m.get('content', '')[:500]}")
        text = "\n".join(parts)
        result = helm.call_openrouter(
            [
                {"role": "system", "content": (
                    "You are a compression engine. Summarize this conversation history "
                    "into the minimum key facts needed to continue the conversation. "
                    "Keep: decisions made, commands run, results, active task state. "
                    "Drop: pleasantries, repeated context, filler. Max 200 words."
                )},
                {"role": "user", "content": text},
            ],
            0.1, 300
        )
        if "error" in result:
            return "[Context compressed — summary unavailable]"
        return result.get("text", "").strip()
    except Exception:
        return "[Context compressed]"


class ContextCompressor:
    """
    Plugs into helm.py's build_chat_messages() before every API call.
    Takes the conversation_history list (in-place mutation) and
    returns a status dict.
    """

    def __init__(self):
        self._session_id   = "default"
        self._last_tier    = 1
        self._hard_paused  = False

    def set_session(self, session_id: str):
        self._session_id = session_id

    def is_hard_paused(self) -> bool:
        return self._hard_paused

    def clear_hard_pause(self):
        self._hard_paused = False

    def compress(self, history: list, force: bool = False) -> dict:
        """
        Evaluate context fill and compress if needed.

        Args:
            history: the mutable conversation_history list from helm.py
            force:   bypass the safety lock (use only after completing a destructive op)

        Returns:
            {"tier": int, "action": str, "message": str, "hard_pause": bool}
        """
        ratio = _fill_ratio(history)

        # TIER 1 — comfortable
        if ratio < TIER2_THRESHOLD:
            return {"tier": 1, "action": "none", "message": "", "hard_pause": False}

        # Safety: never compress during destructive operation (unless forced)
        if _destructive_in_progress and not force:
            return {
                "tier":       0,
                "action":     "deferred",
                "message":    "Compression deferred — destructive operation in progress.",
                "hard_pause": False,
            }

        # TIER 4 — danger zone
        if ratio >= TIER4_THRESHOLD:
            self._hard_paused = True
            summary = self._build_state_summary(history)
            return {
                "tier":       4,
                "action":     "hard_pause",
                "message":    (
                    f"⚠️ Context full ({ratio*100:.0f}%). I need to reset.\n\n"
                    f"Current state:\n{summary}\n\n"
                    "Say CONTINUE to proceed with compressed context, or SAVE to archive this session."
                ),
                "hard_pause": True,
            }

        # TIER 3 — aggressive compress + snapshot
        if ratio >= TIER3_THRESHOLD:
            _save_snapshot(self._session_id, history[:])
            self._compress_tier3(history)
            return {
                "tier":       3,
                "action":     "aggressive_compress",
                "message":    "[HELM] Context compressed — session snapshot saved.",
                "hard_pause": False,
            }

        # TIER 2 — soft compress oldest 20%
        if ratio >= TIER2_THRESHOLD:
            self._compress_tier2(history)
            return {
                "tier":       2,
                "action":     "soft_compress",
                "message":    "[HELM] Old context summarised to save space.",
                "hard_pause": False,
            }

        return {"tier": 1, "action": "none", "message": "", "hard_pause": False}

    # ── Compression implementations ──────────────────────────────────

    def _compress_tier2(self, history: list):
        """Summarize oldest 20% of history, replace with [COMPRESSED] block."""
        cut = max(1, len(history) // 5)  # oldest 20%
        old_chunk = history[:cut]
        summary   = _compress_summary_with_llm(old_chunk)
        compressed_msg = {
            "role":    "system",
            "content": f"[COMPRESSED: turns 1–{cut}]\n{summary}\n[/COMPRESSED]",
        }
        del history[:cut]
        history.insert(0, compressed_msg)

    def _compress_tier3(self, history: list):
        """Keep only: compressed summary + last 10 turns."""
        keep_tail = history[-10:] if len(history) > 10 else history[:]
        full_summary = _compress_summary_with_llm(history)
        compressed_msg = {
            "role":    "system",
            "content": f"[AGGRESSIVE COMPRESS — session snapshot saved]\n{full_summary}\n[/COMPRESS]",
        }
        history.clear()
        history.append(compressed_msg)
        history.extend(keep_tail)

    def _build_state_summary(self, history: list) -> str:
        """Build a brief state summary for TIER 4 hard-pause notification."""
        recent = history[-5:] if len(history) >= 5 else history
        parts  = []
        for m in recent:
            prefix = "You" if m["role"] == "user" else "HELM"
            parts.append(f"{prefix}: {m.get('content', '')[:150]}")
        return "\n".join(parts) or "No recent history."


# Singleton
context_compressor = ContextCompressor()
