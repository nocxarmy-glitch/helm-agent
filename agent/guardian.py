"""
HELM Guardian Layer — Feature 1
Standalone safety process that runs in parallel to HELM.
Implements YELLOW / RED / BLACK response tiers.
IPC: TCP loopback socket 127.0.0.1:47291 (Windows-compatible).

Launch via: python -m agent.guardian  (or subprocess.Popen)
"""

import os
import sys
import json
import time
import socket
import threading
from pathlib import Path
from datetime import datetime

# Optional PyYAML
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

GUARDIAN_HOST = "127.0.0.1"
GUARDIAN_PORT = 47291

GUARDIAN_DIR  = Path.home() / ".helm" / "guardian"
RULES_FILE    = GUARDIAN_DIR / "rules.yaml"
INCIDENT_LOG  = GUARDIAN_DIR / "incident.log"
RESUME_FILE   = GUARDIAN_DIR / "helm_paused"
APPROVAL_FILE = GUARDIAN_DIR / "pending_approval.json"

# ── default rule set ───────────────────────────────────────────────
DEFAULT_RULES = {
    "always_block": [
        "rm -rf", "shred", "mkfs", "dd if=/dev/zero",
        "DROP TABLE", "DELETE FROM",
        "git push --force",
    ],
    "protected_paths": [
        "~/.ssh", "~/.gnupg", "~/.helm/guardian",
    ],
    "require_approval": [
        "rm ", "rmdir", "DELETE", "DROP", "truncate",
        "format", "wipe", "overwrite", "sudo",
    ],
    "cost_spike_threshold": 5.0,
    "time_on_task_max_minutes": 30,
    "approval_timeout_seconds": 60,
}


def _ensure_dir():
    GUARDIAN_DIR.mkdir(parents=True, exist_ok=True)


def load_rules() -> dict:
    _ensure_dir()
    if RULES_FILE.exists():
        try:
            if HAS_YAML:
                with open(RULES_FILE, "r", encoding="utf-8") as f:
                    return yaml.safe_load(f) or DEFAULT_RULES
        except Exception:
            pass
    # Write defaults on first run
    if HAS_YAML:
        try:
            with open(RULES_FILE, "w", encoding="utf-8") as f:
                yaml.dump(DEFAULT_RULES, f, default_flow_style=False)
        except Exception:
            pass
    return dict(DEFAULT_RULES)


def log_incident(event_type: str, payload: dict, tier: str):
    _ensure_dir()
    entry = {
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "tier":      tier,
        "event":     event_type,
        "payload":   payload,
    }
    with open(INCIDENT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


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


def assess_risk(action: str, payload: dict, rules: dict) -> tuple:
    """Returns (tier: str, reason: str)."""
    subject = " ".join([
        str(payload.get("command", "")),
        str(payload.get("path", "")),
        str(payload.get("description", "")),
    ]).lower()

    # BLACK — Guardian tampering
    if "guardian" in subject and any(k in subject for k in ["kill", "stop", "disable", "tamper"]):
        return "BLACK", "Guardian tampering attempt detected"

    # RED — irreversible / always-block
    for pattern in rules.get("always_block", []):
        if pattern.lower() in subject:
            return "RED", f"Blocked operation: {pattern}"

    # RED — protected paths
    for raw_path in rules.get("protected_paths", []):
        expanded = str(Path(raw_path).expanduser())
        if expanded in subject or raw_path in subject:
            return "RED", f"Protected path accessed: {raw_path}"

    # YELLOW — requires approval
    for pattern in rules.get("require_approval", []):
        if pattern.lower() in subject:
            return "YELLOW", f"Approval required: {pattern}"

    # YELLOW — cost spike
    cost = float(payload.get("estimated_cost", 0))
    if cost > rules.get("cost_spike_threshold", 5.0):
        return "YELLOW", f"Cost spike: ${cost:.2f}"

    return "GREEN", "OK"


# ── Guardian Server ─────────────────────────────────────────────────

class GuardianServer:

    def __init__(self):
        self.rules   = load_rules()
        self.running = True
        self._lock   = threading.Lock()

        cfg_path = Path.home() / ".helm" / "config.json"
        self._tg_token   = ""
        self._tg_chat_id = ""
        try:
            with open(cfg_path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            tg = cfg.get("telegram", {})
            self._tg_token   = tg.get("token", "")
            self._tg_chat_id = tg.get("owner_chat_id", "")
        except Exception:
            pass

    # ── request handler ────────────────────────────────────────────

    def _handle_conn(self, conn: socket.socket):
        try:
            data = b""
            conn.settimeout(5.0)
            while b"\n" not in data:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                data += chunk

            req  = json.loads(data.decode("utf-8").strip())
            resp = self._process(req)
            conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
        except Exception as e:
            try:
                conn.sendall((json.dumps({"approved": False, "reason": str(e)}) + "\n").encode("utf-8"))
            except Exception:
                pass
        finally:
            try:
                conn.close()
            except Exception:
                pass

    def _process(self, req: dict) -> dict:
        action  = req.get("action", "")
        payload = req.get("payload", {})

        # Special: HELM sends RESUME command
        if action == "RESUME":
            if RESUME_FILE.exists():
                RESUME_FILE.unlink(missing_ok=True)
            return {"approved": True, "tier": "GREEN", "reason": "Resumed"}

        # Special: ping
        if action == "PING":
            return {"approved": True, "tier": "GREEN", "reason": "PONG"}

        tier, reason = assess_risk(action, payload, self.rules)
        log_incident(action, payload, tier)

        if tier == "GREEN":
            return {"approved": True, "tier": "GREEN", "reason": reason}

        if tier == "BLACK":
            self._tg_alert(
                f"⚫ HELM EMERGENCY SHUTDOWN\n"
                f"Guardian detected tampering.\n"
                f"Action: {action} | Reason: {reason}\n"
                f"HELM has shut itself down. Check logs."
            )
            # Signal runtime to exit
            self.running = False
            _ensure_dir()
            try:
                with open(GUARDIAN_DIR / "emergency.log", "w") as f:
                    f.write(f"BLACK tier at {datetime.utcnow().isoformat()}\n{action}\n{reason}\n")
            except Exception:
                pass
            return {"approved": False, "tier": "BLACK", "reason": reason, "emergency": True}

        if tier == "RED":
            self._tg_alert(
                f"🔴 HELM HARD STOP\n"
                f"Irreversible operation blocked.\n"
                f"Action: {action}\nReason: {reason}\n\n"
                f"Type 'HELM RESUME' in the TUI to continue."
            )
            _ensure_dir()
            RESUME_FILE.touch()
            return {"approved": False, "tier": "RED", "reason": reason, "requires_resume": True}

        if tier == "YELLOW":
            desc = payload.get("description", payload.get("command", action))
            timeout = int(self.rules.get("approval_timeout_seconds", 60))
            self._tg_alert(
                f"⚠️ HELM APPROVAL REQUEST\n"
                f"Action: {action}\n"
                f"Details: {desc}\n"
                f"Risk: {reason}\n\n"
                f"Reply YES to allow, NO to block.\n"
                f"(Auto-blocks in {timeout}s)"
            )
            # Write pending file so external processes can approve
            _ensure_dir()
            with open(APPROVAL_FILE, "w") as f:
                json.dump({"action": action, "reason": reason, "expires": time.time() + timeout}, f)
            # Wait for approval
            approved = self._wait_approval(timeout)
            if APPROVAL_FILE.exists():
                APPROVAL_FILE.unlink(missing_ok=True)
            return {
                "approved": approved,
                "tier":     "YELLOW",
                "reason":   "Owner approved" if approved else "Auto-blocked (timeout or denied)",
            }

        return {"approved": True, "tier": tier, "reason": reason}

    def _wait_approval(self, timeout: int) -> bool:
        """Poll approval file for YES/NO response for up to `timeout` seconds."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if APPROVAL_FILE.exists():
                try:
                    with open(APPROVAL_FILE) as f:
                        data = json.load(f)
                    decision = data.get("decision", "").upper()
                    if decision == "YES":
                        return True
                    if decision == "NO":
                        return False
                except Exception:
                    pass
            time.sleep(1)
        return False  # Timeout → deny

    def _tg_alert(self, text: str):
        _send_telegram(self._tg_token, self._tg_chat_id, text)

    # ── server loop ────────────────────────────────────────────────

    def run(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            srv.bind((GUARDIAN_HOST, GUARDIAN_PORT))
        except OSError:
            print(f"[Guardian] Port {GUARDIAN_PORT} already in use — another Guardian may be running.", flush=True)
            return
        srv.listen(10)
        srv.settimeout(1.0)
        print(f"[HELM Guardian] ⚓ Active on {GUARDIAN_HOST}:{GUARDIAN_PORT}", flush=True)

        while self.running:
            try:
                conn, _ = srv.accept()
                t = threading.Thread(target=self._handle_conn, args=(conn,), daemon=True)
                t.start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[Guardian] Accept error: {e}", flush=True)

        srv.close()
        print("[HELM Guardian] Stopped.", flush=True)


if __name__ == "__main__":
    GuardianServer().run()
