"""
HELM Mood Detector — Feature 9
Detects user's operational state from message patterns + time-of-day.
Adapts HELM's entire response style accordingly.

Modes:
  CRISIS    — server down, breach, emergency (short + checklist + guardian max alert)
  FOCUS     — deep technical work (pure output, no fluff)
  CASUAL    — exploring, learning, chatting
  EXHAUSTED — late night, typos, short replies (simple + does more)
"""

import re
import datetime
from dataclasses import dataclass
from typing import Optional


@dataclass
class MoodState:
    mode:        str = "CASUAL"   # CRISIS | FOCUS | CASUAL | EXHAUSTED
    confidence:  float = 0.5
    directive:   str = ""         # Behavioral modifier string for context injection
    tg_alert:    str = ""         # Telegram alert text (non-empty for CRISIS)


# ── Signal dictionaries ──────────────────────────────────────────────

CRISIS_WORDS = [
    "down", "broken", "dead", "breach", "hacked", "compromised",
    "help", "urgent", "now", "asap", "emergency", "critical",
    "not working", "crashed", "error", "failed", "outage",
    "can't access", "cannot access", "server is", "site is",
    "production is", "prod is",
]

CRISIS_CAPS_THRESHOLD = 0.4   # fraction of uppercase chars (e.g. "HELP" "SERVER DOWN")

FOCUS_SIGNALS = [
    "configure", "implement", "optimize", "debug", "refactor",
    "performance", "benchmark", "deploy", "analyze", "migrate",
    "architecture", "pipeline", "infrastructure", "kubernetes",
    "docker", "nginx", "postgres", "redis", "terraform",
]

CASUAL_SIGNALS = [
    "what if", "how does", "explain", "tell me", "i wonder",
    "curious", "quick question", "btw", "by the way",
    "interesting", "cool", "neat", "show me",
]

EXHAUSTED_PATTERNS = [
    r"\b(idk|idc|tbh|ngl|whatever|meh|fine)\b",
    r"[a-z]{2,}[a-z]",   # lowercase-only run (no energy for caps)
    r"\.\.\.",             # trailing ellipsis (uncertain/tired)
]

EXHAUSTED_TYPO_THRESHOLD = 0.15   # 15% of words look like typos


def _has_many_typos(message: str) -> bool:
    """Rough heuristic: short words with odd letter combinations."""
    words = re.findall(r"[a-zA-Z]{2,}", message)
    if not words:
        return False
    suspect = sum(
        1 for w in words
        if re.search(r"([a-zA-Z])\1{2,}", w)  # repeated chars: "sssss"
        or len(w) > 8 and w == w.lower()       # very long all-lowercase
    )
    return suspect / len(words) >= EXHAUSTED_TYPO_THRESHOLD


def _is_late_night() -> bool:
    hour = datetime.datetime.now().hour
    return hour >= 1 and hour <= 5


def _caps_fraction(message: str) -> float:
    letters = [c for c in message if c.isalpha()]
    if not letters:
        return 0.0
    return sum(1 for c in letters if c.isupper()) / len(letters)


# ── Directives ───────────────────────────────────────────────────────

DIRECTIVES = {
    "CRISIS": (
        "[MOOD: CRISIS — user is in emergency mode]\n"
        "Rules for this response:\n"
        "1. Max 3 lines per reply unless more are absolutely necessary.\n"
        "2. Lead with the action, not the explanation.\n"
        "3. Use numbered checklists: '1. Done. 2. Running. 3. Wait.'\n"
        "4. Zero pleasantries. Skip all preamble.\n"
        "5. Every step confirmed before moving to next.\n"
        "[Guardian is on maximum alert for this session.]\n"
    ),
    "FOCUS": (
        "[MOOD: FOCUS — user is in deep technical work mode]\n"
        "Rules for this response:\n"
        "1. Pure output only. No filler, no warmth openers.\n"
        "2. Be thorough and complete — they can handle depth.\n"
        "3. Proactively queue next steps: 'Next: X — want me to proceed?'\n"
        "4. Minimal confirmations — trust their judgment.\n"
    ),
    "CASUAL": (
        "[MOOD: CASUAL — user is exploring/learning/chatting]\n"
        "Rules for this response:\n"
        "1. Be conversational and warm.\n"
        "2. Offer options, not just one answer.\n"
        "3. Teach as you help — explain the why.\n"
        "4. Invite follow-up: 'Want to see another way?'\n"
    ),
    "EXHAUSTED": (
        "[MOOD: EXHAUSTED — user is tired, likely late night]\n"
        "Rules for this response:\n"
        "1. Use the simplest possible solution. No alternatives.\n"
        "2. Do more, explain less.\n"
        "3. Check in: 'Want me to handle this fully and tell you when done?'\n"
        "4. If appropriate, suggest: 'Go rest — I can finish and send you the result.'\n"
        "5. Be gentle. No complexity.\n"
    ),
}


class MoodDetector:

    def __init__(self):
        self._history: list[str] = []   # recent messages for pattern accumulation
        self._current_mode: str  = "CASUAL"

    def detect(self, message: str) -> MoodState:
        """
        Analyze message and return MoodState with mode + behavioral directive.
        """
        self._history.append(message)
        if len(self._history) > 10:
            self._history.pop(0)

        msg_lower = message.lower()
        score = {
            "CRISIS":    0.0,
            "FOCUS":     0.0,
            "CASUAL":    0.0,
            "EXHAUSTED": 0.0,
        }

        # ── CRISIS signals ────────────────────────────────────────────
        crisis_hits = sum(1 for w in CRISIS_WORDS if w in msg_lower)
        score["CRISIS"] += crisis_hits * 0.2

        caps_frac = _caps_fraction(message)
        if caps_frac >= CRISIS_CAPS_THRESHOLD:
            score["CRISIS"] += 0.3

        # Short + panicked repeated sends
        if len(message.split()) <= 6 and crisis_hits >= 1:
            score["CRISIS"] += 0.3

        # ── FOCUS signals ─────────────────────────────────────────────
        focus_hits = sum(1 for w in FOCUS_SIGNALS if w in msg_lower)
        score["FOCUS"] += focus_hits * 0.15

        if len(message.split()) > 20:  # detailed technical message
            score["FOCUS"] += 0.2

        # ── CASUAL signals ────────────────────────────────────────────
        casual_hits = sum(1 for w in CASUAL_SIGNALS if w in msg_lower)
        score["CASUAL"] += casual_hits * 0.25

        # Questions
        if message.strip().endswith("?"):
            score["CASUAL"] += 0.15

        # ── EXHAUSTED signals ─────────────────────────────────────────
        for pat in EXHAUSTED_PATTERNS:
            if re.search(pat, msg_lower):
                score["EXHAUSTED"] += 0.2

        if _is_late_night():
            score["EXHAUSTED"] += 0.3

        if _has_many_typos(message):
            score["EXHAUSTED"] += 0.25

        if len(message.split()) <= 4:  # very short messages
            score["EXHAUSTED"] += 0.15

        # ── Winner ────────────────────────────────────────────────────
        mode = max(score, key=score.get)
        confidence = min(1.0, score[mode])

        # Default to CASUAL if all signals are weak
        if confidence < 0.20:
            mode = "CASUAL"
            confidence = 0.5

        # CRISIS must cross a higher bar to avoid false positives
        if mode == "CRISIS" and confidence < 0.40:
            mode = "FOCUS" if score["FOCUS"] > score["CASUAL"] else "CASUAL"

        self._current_mode = mode
        directive = DIRECTIVES.get(mode, DIRECTIVES["CASUAL"])

        tg_alert = ""
        if mode == "CRISIS":
            tg_alert = "🔴 HELM CRISIS MODE ACTIVE — owner appears to be in emergency."

        return MoodState(
            mode=mode,
            confidence=round(confidence, 2),
            directive=directive,
            tg_alert=tg_alert,
        )

    def current_mode(self) -> str:
        return self._current_mode


# Singleton
mood_detector = MoodDetector()
