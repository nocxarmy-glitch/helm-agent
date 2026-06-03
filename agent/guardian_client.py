"""
HELM Guardian Client — Feature 1
Thin client stub used by dispatcher and other modules
to submit operations for Guardian approval before execution.
Falls back to ALLOW if Guardian process isn't running.
"""

import json
import socket
import time
from pathlib import Path

GUARDIAN_HOST = "127.0.0.1"
GUARDIAN_PORT = 47291
RESUME_FILE   = Path.home() / ".helm" / "guardian" / "helm_paused"


class GuardianClient:
    """Submit operations to the Guardian process for risk assessment."""

    TIMEOUT = 120  # seconds — allows for YELLOW approval window

    @staticmethod
    def _send(request: dict) -> dict:
        """Send a JSON request to Guardian, return the response dict."""
        try:
            with socket.create_connection((GUARDIAN_HOST, GUARDIAN_PORT), timeout=GuardianClient.TIMEOUT) as s:
                s.sendall((json.dumps(request) + "\n").encode("utf-8"))
                data = b""
                s.settimeout(GuardianClient.TIMEOUT)
                while b"\n" not in data:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                return json.loads(data.decode("utf-8").strip())
        except ConnectionRefusedError:
            # Guardian not running — fail open (log but allow)
            print("[Guardian] Not running — operation allowed by default.", flush=True)
            return {"approved": True, "tier": "UNKNOWN", "reason": "Guardian offline"}
        except Exception as e:
            print(f"[Guardian] Client error: {e}", flush=True)
            return {"approved": True, "tier": "UNKNOWN", "reason": str(e)}

    @classmethod
    def ping(cls) -> bool:
        """Returns True if Guardian is alive."""
        try:
            resp = cls._send({"action": "PING", "payload": {}})
            return resp.get("reason") == "PONG"
        except Exception:
            return False

    @classmethod
    def check(cls, action: str, description: str = "", command: str = "",
               path: str = "", estimated_cost: float = 0.0) -> dict:
        """
        Submit an operation for approval.

        Returns dict with keys:
          approved (bool), tier (str), reason (str)
          requires_resume (bool) — set on RED tier
          emergency (bool)       — set on BLACK tier
        """
        # Block if HELM is currently paused (RED tier previous incident)
        if RESUME_FILE.exists():
            return {
                "approved": False,
                "tier":     "RED",
                "reason":   "HELM is paused. Type 'HELM RESUME' in TUI to continue.",
                "requires_resume": True,
            }

        payload = {
            "description":    description or action,
            "command":        command,
            "path":           path,
            "estimated_cost": estimated_cost,
        }
        return cls._send({"action": action, "payload": payload})

    @classmethod
    def shell(cls, command: str, estimated_cost: float = 0.0) -> dict:
        """Convenience method for shell command approval."""
        return cls.check("shell_command", command=command,
                         description=f"Shell: {command}",
                         estimated_cost=estimated_cost)

    @classmethod
    def file_op(cls, path: str, op: str = "write") -> dict:
        """Convenience method for filesystem operation approval."""
        return cls.check(f"file_{op}", path=path,
                         description=f"File {op}: {path}")

    @classmethod
    def api_call(cls, description: str, estimated_cost: float = 0.0) -> dict:
        """Convenience method for API call approval."""
        return cls.check("api_call", description=description,
                         estimated_cost=estimated_cost)

    @classmethod
    def send_resume(cls):
        """Tell Guardian to clear the RED pause state."""
        return cls._send({"action": "RESUME", "payload": {}})


# Module-level singleton
guardian = GuardianClient()
