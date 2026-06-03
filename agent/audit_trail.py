"""
HELM Audit Trail — Feature 11
Append-only structured event log for every HELM action.
Enables forensic replay after incidents.

Storage: ~/.helm/audit/audit.jsonl

Event types:
  message_received, message_sent
  shell_command, file_op, api_call
  skill_run, mission_stage, guardian_decision
  cost_threshold, session_start, session_end
"""

import json
import uuid
import datetime
from pathlib import Path
from typing import Optional

AUDIT_DIR  = Path.home() / ".helm" / "audit"
AUDIT_FILE = AUDIT_DIR / "audit.jsonl"

_event_counter = 0


def _gen_event_id() -> str:
    global _event_counter
    _event_counter += 1
    return f"evt_{_event_counter:05d}"


def _now() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


class AuditTrail:

    def __init__(self):
        AUDIT_DIR.mkdir(parents=True, exist_ok=True)
        self._session_id = "default"
        self._current_op: Optional[str] = None   # tracks destructive op in flight

    def set_session(self, session_id: str):
        self._session_id = session_id

    # ── Logging ──────────────────────────────────────────────────────

    def log(self, event_type: str, **kwargs) -> str:
        """
        Log an event. Returns the event_id.

        Common kwargs:
          input, result, guardian_approved, intent_score,
          reversible, cost_tokens, files_affected, skill, error
        """
        event = {
            "event_id":         _gen_event_id(),
            "timestamp":        _now(),
            "session_id":       self._session_id,
            "type":             event_type,
            "guardian_approved": kwargs.get("guardian_approved", None),
            "reversible":       kwargs.get("reversible", True),
            "cost_tokens":      kwargs.get("cost_tokens", 0),
        }
        # Merge all extra kwargs
        for k, v in kwargs.items():
            if k not in event:
                event[k] = v

        # Write to append-only log
        with open(AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")

        return event["event_id"]

    def log_message(self, direction: str, content: str, cost_tokens: int = 0) -> str:
        return self.log(
            f"message_{direction}",
            input=content[:500],
            cost_tokens=cost_tokens,
        )

    def log_shell(self, command: str, result: str, guardian_approved: bool,
                  reversible: bool = True, cost_tokens: int = 0) -> str:
        return self.log(
            "shell_command",
            input=command,
            result=result[:500],
            guardian_approved=guardian_approved,
            reversible=reversible,
            cost_tokens=cost_tokens,
        )

    def log_file_op(self, path: str, operation: str, guardian_approved: bool,
                    reversible: bool = True) -> str:
        return self.log(
            "file_op",
            path=path,
            operation=operation,
            guardian_approved=guardian_approved,
            reversible=reversible,
        )

    def log_skill(self, skill_name: str, result: str, cost_tokens: int = 0) -> str:
        return self.log(
            "skill_run",
            skill=skill_name,
            result=result[:500],
            cost_tokens=cost_tokens,
        )

    def log_guardian(self, action: str, tier: str, approved: bool, reason: str) -> str:
        return self.log(
            "guardian_decision",
            action=action,
            tier=tier,
            guardian_approved=approved,
            reason=reason,
            reversible=approved,
        )

    def log_session_start(self, surface_name: str = "") -> str:
        return self.log("session_start", surface_name=surface_name)

    def log_session_end(self, total_cost: float = 0.0) -> str:
        return self.log("session_end", total_cost=total_cost)

    # ── Query ─────────────────────────────────────────────────────────

    def _load_all(self) -> list:
        if not AUDIT_FILE.exists():
            return []
        events = []
        with open(AUDIT_FILE, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        events.append(json.loads(line))
                    except Exception:
                        pass
        return events

    def query(self, last_hours: int = None, event_type: str = None,
              session_id: str = None, min_cost: int = None,
              destructive_only: bool = False) -> list:
        """Filter audit events by various criteria."""
        events = self._load_all()

        if last_hours is not None:
            cutoff = datetime.datetime.utcnow() - datetime.timedelta(hours=last_hours)
            cutoff_str = cutoff.isoformat() + "Z"
            events = [e for e in events if e.get("timestamp", "") >= cutoff_str]

        if event_type:
            events = [e for e in events if e.get("type") == event_type]

        if session_id:
            events = [e for e in events if e.get("session_id") == session_id]

        if min_cost is not None:
            events = [e for e in events if e.get("cost_tokens", 0) >= min_cost]

        if destructive_only:
            events = [e for e in events if not e.get("reversible", True)]

        return events

    # ── Replay ───────────────────────────────────────────────────────

    def replay(self, session_id: str, pause_on_destructive: bool = False) -> str:
        """
        Return a human-readable replay of a session.
        """
        events = self.query(session_id=session_id)
        if not events:
            return f"No audit events found for session '{session_id}'."

        lines = [f"⚓ HELM AUDIT REPLAY — Session: {session_id}\n"]
        lines.append(f"Total events: {len(events)}\n")
        lines.append("─" * 50)

        for i, evt in enumerate(events, 1):
            ts       = evt.get("timestamp", "?")[:19].replace("T", " ")
            etype    = evt.get("type", "unknown")
            approved = evt.get("guardian_approved")
            rev      = evt.get("reversible", True)
            tokens   = evt.get("cost_tokens", 0)

            guardian_str = ""
            if approved is True:
                guardian_str = " [Guardian:✅]"
            elif approved is False:
                guardian_str = " [Guardian:🚫]"

            rev_str = " [⚠ IRREVERSIBLE]" if not rev else ""
            tok_str = f" [{tokens} tok]" if tokens else ""

            lines.append(f"\nStep {i} [{ts}] {etype}{guardian_str}{rev_str}{tok_str}")

            # Show relevant details
            for key in ("input", "command", "path", "skill", "result", "reason"):
                val = evt.get(key)
                if val:
                    lines.append(f"  {key}: {str(val)[:200]}")

        lines.append("\n" + "─" * 50)
        return "\n".join(lines)

    def summary_stats(self) -> dict:
        events = self._load_all()
        return {
            "total_events":       len(events),
            "total_sessions":     len(set(e.get("session_id") for e in events)),
            "total_tokens":       sum(e.get("cost_tokens", 0) for e in events),
            "destructive_ops":    sum(1 for e in events if not e.get("reversible", True)),
            "guardian_blocks":    sum(1 for e in events
                                      if e.get("type") == "guardian_decision"
                                      and not e.get("guardian_approved", True)),
        }


# Singleton
audit_trail = AuditTrail()
