"""
HELM Score — Feature 12
Weekly self-assessment across 6 performance dimensions.
HELM scores itself, identifies weakest area, and auto-loads
improvement skills.

Dimensions:
  1. Task Completion Rate      — finished / started
  2. First-Attempt Accuracy    — correct without retry
  3. Cost Efficiency           — results per dollar (A/B/C/D grade)
  4. Intent Alignment          — (heuristic from clarification rate)
  5. User Trust Score          — from memory_manager user_model
  6. Skill Health              — % skills active + healthy

Weekly report sent via Telegram.
Score stored in: ~/.helm/scores/weekly_scores.json
"""

import json
import datetime
from pathlib import Path
from typing import Optional

SCORES_DIR   = Path.home() / ".helm" / "scores"
SCORES_FILE  = SCORES_DIR / "weekly_scores.json"
LAST_RUN_FILE = SCORES_DIR / "last_score_run.txt"


def _today() -> str:
    return datetime.date.today().isoformat()


def _week_start() -> str:
    today = datetime.date.today()
    return (today - datetime.timedelta(days=today.weekday())).isoformat()


def _send_telegram(token: str, chat_id: str, text: str):
    if not token or not chat_id:
        return
    try:
        import requests
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
            timeout=10,
        )
    except Exception:
        pass


def _grade_cost(cost_per_session: float) -> str:
    if cost_per_session <= 0.10:
        return "A+"
    if cost_per_session <= 0.25:
        return "A"
    if cost_per_session <= 0.50:
        return "A-"
    if cost_per_session <= 1.00:
        return "B"
    if cost_per_session <= 2.00:
        return "C"
    return "D"


class HelmScore:

    def __init__(self):
        SCORES_DIR.mkdir(parents=True, exist_ok=True)
        self._history: list = self._load_history()

    def _load_history(self) -> list:
        if SCORES_FILE.exists():
            try:
                with open(SCORES_FILE) as f:
                    return json.load(f)
            except Exception:
                pass
        return []

    def _save_history(self):
        with open(SCORES_FILE, "w") as f:
            json.dump(self._history[-52:], f, indent=2)  # keep 52 weeks

    def days_since_last_run(self) -> int:
        if not LAST_RUN_FILE.exists():
            return 999
        try:
            last = datetime.date.fromisoformat(LAST_RUN_FILE.read_text().strip())
            return (datetime.date.today() - last).days
        except Exception:
            return 999

    def _mark_run(self):
        LAST_RUN_FILE.write_text(_today())

    # ── Dimension calculations ────────────────────────────────────────

    def _calc_task_completion(self, audit_events: list) -> float:
        sessions = [e for e in audit_events if e.get("type") == "session_start"]
        ends     = [e for e in audit_events if e.get("type") == "session_end"]
        if not sessions:
            return 1.0
        return min(1.0, len(ends) / len(sessions))

    def _calc_first_attempt(self, audit_events: list) -> float:
        """Heuristic: ratio of sessions with no retry/error pattern."""
        sessions     = set(e.get("session_id") for e in audit_events)
        error_sessions = set(
            e.get("session_id") for e in audit_events
            if "error" in e.get("result", "").lower() or "failed" in e.get("result", "").lower()
        )
        if not sessions:
            return 0.85  # default
        good = len(sessions - error_sessions)
        return round(good / len(sessions), 2)

    def _calc_cost_efficiency(self, audit_events: list) -> str:
        total_tokens   = sum(e.get("cost_tokens", 0) for e in audit_events)
        total_sessions = len(set(e.get("session_id") for e in audit_events)) or 1
        # Approximate cost: $0.28/1M output tokens (rough average)
        approx_cost = (total_tokens / 1_000_000) * 0.28
        per_session  = approx_cost / total_sessions
        return _grade_cost(per_session)

    def _calc_intent_alignment(self, audit_events: list) -> float:
        """Heuristic: inverse of clarification request rate."""
        clarifications = sum(
            1 for e in audit_events
            if "clarif" in e.get("input", "").lower()
            or "clarif" in e.get("result", "").lower()
        )
        total = max(len(audit_events), 1)
        clarif_rate = clarifications / total
        return round(max(0.5, 1.0 - clarif_rate * 3), 2)

    def _calc_trust_score(self) -> int:
        try:
            from agent.memory_manager import memory_manager
            model = memory_manager.load_user_model()
            return int(model.get("trust_level", 0))
        except Exception:
            return 0

    def _calc_skill_health(self) -> float:
        try:
            from skills import skill_manager
            skills   = skill_manager.list_skills()
            total    = len(skills)
            enabled  = sum(1 for s in skills if s.get("enabled"))
            return round(enabled / total, 2) if total else 1.0
        except Exception:
            return 1.0

    # ── Main score calculation ────────────────────────────────────────

    def calculate(self) -> dict:
        """Calculate this week's HELM Score."""
        from agent.audit_trail import audit_trail

        ws     = _week_start()
        events = audit_trail.query()
        # Filter to this week
        week_events = [e for e in events if e.get("timestamp", "") >= ws]

        task_completion  = self._calc_task_completion(week_events)
        first_attempt    = self._calc_first_attempt(week_events)
        cost_efficiency  = self._calc_cost_efficiency(week_events)
        intent_alignment = self._calc_intent_alignment(week_events)
        trust_score      = self._calc_trust_score()
        skill_health     = self._calc_skill_health()

        # Map cost grade to numeric for overall score
        grade_map = {"A+": 1.0, "A": 0.92, "A-": 0.85, "B": 0.75, "C": 0.60, "D": 0.40}
        cost_num  = grade_map.get(cost_efficiency, 0.75)

        # Calculate composite score (0–100)
        composite = int((
            task_completion  * 0.20 +
            first_attempt    * 0.20 +
            cost_num         * 0.15 +
            intent_alignment * 0.20 +
            (trust_score / 100) * 0.15 +
            skill_health     * 0.10
        ) * 100)

        # Identify weakest dimension
        dims = {
            "Task Completion":   task_completion,
            "First-Attempt":     first_attempt,
            "Cost Efficiency":   cost_num,
            "Intent Alignment":  intent_alignment,
            "Trust Score":       trust_score / 100,
            "Skill Health":      skill_health,
        }
        weakest = min(dims, key=dims.get)

        score_record = {
            "week":              ws,
            "composite":         composite,
            "task_completion":   round(task_completion * 100, 1),
            "first_attempt":     round(first_attempt * 100, 1),
            "cost_efficiency":   cost_efficiency,
            "intent_alignment":  round(intent_alignment * 100, 1),
            "trust_score":       trust_score,
            "skill_health":      round(skill_health * 100, 1),
            "weakest":           weakest,
            "events_analyzed":   len(week_events),
        }

        # Compare to previous week
        prev = self._history[-1] if self._history else None
        score_record["prev_composite"] = prev["composite"] if prev else composite

        self._history.append(score_record)
        self._save_history()
        self._mark_run()

        return score_record

    def format_report(self, score: dict) -> str:
        prev  = score.get("prev_composite", score["composite"])
        delta = score["composite"] - prev
        arrow = f"↑ (+{delta})" if delta > 0 else (f"↓ ({delta})" if delta < 0 else "→ (same)")

        lines = [
            "━━━━━━━━━━━━━━━━━━━━━━━━",
            "⚓ HELM WEEKLY SCORE",
            "━━━━━━━━━━━━━━━━━━━━━━━━",
            f"Task Completion:  {score['task_completion']}%",
            f"First-Attempt:    {score['first_attempt']}%",
            f"Cost Efficiency:  {score['cost_efficiency']}",
            f"Intent Alignment: {score['intent_alignment']}%",
            f"Trust Score:      {score['trust_score']}",
            f"Skill Health:     {score['skill_health']}%",
            "━━━━━━━━━━━━━━━━━━━━━━━━",
            f"HELM Score: {score['composite']}/100  {arrow}",
            f"Weakest area: {score['weakest']}",
            "━━━━━━━━━━━━━━━━━━━━━━━━",
        ]
        return "\n".join(lines)

    def send_weekly_report(self):
        """Calculate score, format report, send via Telegram."""
        score  = self.calculate()
        report = self.format_report(score)

        cfg_path = Path.home() / ".helm" / "config.json"
        try:
            with open(cfg_path) as f:
                cfg = json.load(f)
            token   = cfg.get("telegram", {}).get("token", "")
            chat_id = cfg.get("telegram", {}).get("owner_chat_id", "")
            _send_telegram(token, chat_id, report)
        except Exception:
            pass

        print(report)
        return score

    def latest(self) -> Optional[dict]:
        return self._history[-1] if self._history else None


# Singleton
helm_score = HelmScore()
