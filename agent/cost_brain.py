"""
HELM Cost Brain — Feature 4
Real-time token economy awareness.
Tracks per-session / daily / weekly / monthly spend.
Implements warn / pause / hard-stop thresholds.
Provides cheap-path routing suggestions.

DeepSeek pricing (via OpenRouter, approximate):
  Input:  $0.14 / 1M tokens
  Output: $0.28 / 1M tokens
"""

import json
import datetime
from pathlib import Path
from dataclasses import dataclass, asdict


COSTS_DIR    = Path.home() / ".helm" / "costs"
LEDGER_FILE  = COSTS_DIR / "cost_ledger.json"

# DeepSeek via OpenRouter pricing (USD per token)
PRICE_INPUT  = 0.14  / 1_000_000
PRICE_OUTPUT = 0.28  / 1_000_000


@dataclass
class CostRecord:
    date:        str   = ""
    session_id:  str   = ""
    input_tokens:  int = 0
    output_tokens: int = 0
    cost_usd:    float = 0.0
    skill:       str   = ""
    cheap_path:  bool  = False


def _today() -> str:
    return datetime.date.today().isoformat()


def _week_start() -> str:
    today = datetime.date.today()
    return (today - datetime.timedelta(days=today.weekday())).isoformat()


def _month_start() -> str:
    today = datetime.date.today()
    return today.replace(day=1).isoformat()


class CostBrain:

    def __init__(self):
        COSTS_DIR.mkdir(parents=True, exist_ok=True)
        self._ledger: list[dict] = self._load()
        self._session_cost: float = 0.0
        self._session_id: str = ""

        # Thresholds (owner overrides via ~/.helm/config.json)
        self._warn_at  = 0.50
        self._pause_at = 2.00
        self._stop_at  = 5.00
        self._load_thresholds()

    # ── Persistence ─────────────────────────────────────────────────

    def _load(self) -> list:
        if LEDGER_FILE.exists():
            try:
                with open(LEDGER_FILE, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def _save(self):
        with open(LEDGER_FILE, "w", encoding="utf-8") as f:
            json.dump(self._ledger[-5000:], f, indent=2)  # keep last 5k records

    def _load_thresholds(self):
        cfg_path = Path.home() / ".helm" / "config.json"
        try:
            with open(cfg_path) as f:
                cfg = json.load(f)
            thresholds = cfg.get("cost_thresholds", {})
            self._warn_at  = float(thresholds.get("warn_at",  0.50))
            self._pause_at = float(thresholds.get("pause_at", 2.00))
            self._stop_at  = float(thresholds.get("stop_at",  5.00))
        except Exception:
            pass

    # ── Core API ────────────────────────────────────────────────────

    def start_session(self, session_id: str):
        self._session_id   = session_id
        self._session_cost = 0.0

    def record(self, input_tokens: int, output_tokens: int,
               skill: str = "", cheap_path: bool = False) -> dict:
        """
        Record a model call. Returns a status dict:
          {"status": "ok"|"warn"|"pause"|"stop", "session_cost": float, "message": str}
        """
        cost = (input_tokens * PRICE_INPUT) + (output_tokens * PRICE_OUTPUT)
        self._session_cost += cost

        record = CostRecord(
            date=_today(),
            session_id=self._session_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=round(cost, 6),
            skill=skill,
            cheap_path=cheap_path,
        )
        self._ledger.append(asdict(record))
        self._save()

        return self._check_thresholds()

    def _check_thresholds(self) -> dict:
        sc = self._session_cost
        if sc >= self._stop_at:
            return {
                "status":       "stop",
                "session_cost": round(sc, 4),
                "message":      f"⛔ HARD STOP — session cost ${sc:.4f} exceeded ${self._stop_at:.2f} limit.",
            }
        if sc >= self._pause_at:
            return {
                "status":       "pause",
                "session_cost": round(sc, 4),
                "message":      f"⏸ PAUSE — ${sc:.4f} spent this session. Confirm to continue (limit ${self._pause_at:.2f}).",
            }
        if sc >= self._warn_at:
            return {
                "status":       "warn",
                "session_cost": round(sc, 4),
                "message":      f"💰 Heads up — ${sc:.4f} spent this session.",
            }
        return {"status": "ok", "session_cost": round(sc, 4), "message": ""}

    def estimate(self, prompt_chars: int) -> float:
        """Rough cost estimate from character count (1 token ≈ 4 chars)."""
        tokens = prompt_chars / 4
        return tokens * (PRICE_INPUT + PRICE_OUTPUT)

    def suggest_cheap_path(self, prompt: str, available_skills: list) -> str:
        """
        Check if a cheaper cached skill can answer this.
        Returns skill name if found, else empty string.
        """
        prompt_lower = prompt.lower()
        for skill in available_skills:
            name = skill.get("name", "").lower()
            if len(name) > 3 and name in prompt_lower:
                return skill.get("name", "")
        return ""

    # ── Dashboard data ───────────────────────────────────────────────

    def today_cost(self) -> float:
        today = _today()
        return round(sum(r["cost_usd"] for r in self._ledger if r.get("date") == today), 4)

    def week_cost(self) -> float:
        ws = _week_start()
        return round(sum(r["cost_usd"] for r in self._ledger if r.get("date", "") >= ws), 4)

    def month_cost(self) -> float:
        ms = _month_start()
        return round(sum(r["cost_usd"] for r in self._ledger if r.get("date", "") >= ms), 4)

    def most_expensive_skill(self) -> str:
        skill_costs: dict[str, float] = {}
        for r in self._ledger:
            sk = r.get("skill", "direct")
            skill_costs[sk] = skill_costs.get(sk, 0.0) + r.get("cost_usd", 0.0)
        if not skill_costs:
            return "none"
        return max(skill_costs, key=skill_costs.get)

    def cheap_path_count(self) -> int:
        return sum(1 for r in self._ledger if r.get("cheap_path"))

    def session_cost(self) -> float:
        return round(self._session_cost, 4)

    def dashboard_text(self) -> str:
        return (
            f"Today:     ${self.today_cost():.4f}\n"
            f"This week: ${self.week_cost():.4f}\n"
            f"This month:${self.month_cost():.4f}\n"
            f"Session:   ${self.session_cost():.4f}\n"
            f"Costliest: {self.most_expensive_skill()}\n"
            f"Saved via cheap path: {self.cheap_path_count()} times"
        )


# Singleton
cost_brain = CostBrain()
