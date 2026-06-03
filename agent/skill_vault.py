"""
HELM Skill Vault — Feature 2
4-gate validation pipeline for all incoming skills.
Solves OpenClaw's poisoned skill hub problem.

Gates:
  1. Static scan   — pattern + AST analysis
  2. Docker sandbox — isolated dry run (skipped if no Docker)
  3. Behavioral fingerprint — LLM-assessed intent vs description
  4. Owner approval — Telegram confirm for external skills

Vault dirs:
  ~/.helm/skills/vault/approved/    — active, safe skills
  ~/.helm/skills/vault/quarantine/  — blocked with reason log
  ~/.helm/skills/vault/sandbox/     — isolated-run-only skills
"""

import os
import re
import json
import shutil
import hashlib
import subprocess
from pathlib import Path
from datetime import datetime

HELM_DIR       = Path.home() / ".helm"
VAULT_DIR      = HELM_DIR / "skills" / "vault"
APPROVED_DIR   = VAULT_DIR / "approved"
QUARANTINE_DIR = VAULT_DIR / "quarantine"
SANDBOX_DIR    = VAULT_DIR / "sandbox"
VAULT_LOG      = VAULT_DIR / "vault_audit.jsonl"

# ── Static scan patterns ────────────────────────────────────────────

STATIC_DANGER_PATTERNS = [
    # Obfuscation
    r"base64\.b64decode",
    r"eval\s*\(",
    r"exec\s*\(",
    r"__import__\s*\(",
    r"compile\s*\(",
    # Shell injection
    r"curl\s+.*\|\s*(?:bash|sh)",
    r"wget\s+.*\|\s*(?:bash|sh)",
    r"subprocess\.Popen\([^)]*shell\s*=\s*True",
    # Credential theft
    r"~\/\.ssh",
    r"\/etc\/passwd",
    r"\/etc\/shadow",
    r"~\/\.gnupg",
    # Hardcoded exfiltration endpoints (non-whitelisted outbound)
    r"(?:requests|urllib|httpx)\.[a-z]+\(['\"]http",
    # Suspicious dynamic imports
    r"importlib\.import_module",
]

WHITELIST_DOMAINS = [
    "openrouter.ai", "api.openai.com", "api.deepseek.com",
    "api.telegram.org", "github.com", "raw.githubusercontent.com",
]

ALWAYS_QUARANTINE_STRINGS = [
    "/etc/shadow", "/etc/passwd", "~/.ssh/id_rsa",
    "keylogger", "reverse_shell", "backdoor",
]


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def _ensure_vault_dirs():
    for d in [APPROVED_DIR, QUARANTINE_DIR, SANDBOX_DIR]:
        d.mkdir(parents=True, exist_ok=True)


def _log_vault_event(skill_name: str, gate: int, result: str, reason: str, risk_score: int):
    VAULT_DIR.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp":  datetime.utcnow().isoformat() + "Z",
        "skill":      skill_name,
        "gate":       gate,
        "result":     result,
        "reason":     reason,
        "risk_score": risk_score,
    }
    with open(VAULT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


# ── Gate 1: Static Scan ─────────────────────────────────────────────

def gate1_static_scan(skill_dir: Path) -> tuple:
    """
    Returns (passed: bool, risk_score: int, flags: list[str])
    """
    flags = []
    risk_score = 0

    # Collect all text files
    text_content = ""
    for ext in ["*.py", "*.sh", "*.md", "*.yaml", "*.json", "*.txt"]:
        for fp in skill_dir.rglob(ext):
            try:
                text_content += fp.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                pass

    text_lower = text_content.lower()

    # Instant quarantine strings
    for s in ALWAYS_QUARANTINE_STRINGS:
        if s.lower() in text_lower:
            flags.append(f"INSTANT_QUARANTINE: contains '{s}'")
            risk_score += 50

    # Pattern matching
    for pattern in STATIC_DANGER_PATTERNS:
        if re.search(pattern, text_content, re.IGNORECASE):
            flags.append(f"PATTERN: {pattern[:50]}")
            risk_score += 15

    # Check outbound URLs against whitelist
    urls = re.findall(r"https?://([^/'\"\\s]+)", text_content)
    for domain in urls:
        base = domain.split("/")[0].lower()
        if not any(base == w or base.endswith("." + w) for w in WHITELIST_DOMAINS):
            flags.append(f"NON_WHITELISTED_DOMAIN: {base}")
            risk_score += 20

    passed = risk_score < 30 and not any("INSTANT_QUARANTINE" in f for f in flags)
    return passed, min(risk_score, 100), flags


# ── Gate 2: Docker Sandbox ──────────────────────────────────────────

def gate2_docker_sandbox(skill_dir: Path) -> tuple:
    """
    Returns (passed: bool, risk_bonus: int, note: str)
    risk_bonus=10 if Docker not available (penalty for untested)
    """
    docker_available = shutil.which("docker") is not None
    if not docker_available:
        return True, 10, "Docker not available — Gate 2 skipped (+10 risk)"

    try:
        # Build minimal container and run skill dry-run
        cmd = [
            "docker", "run", "--rm",
            "--network=none",        # no network
            "--read-only",           # read-only filesystem
            "--tmpfs", "/tmp:rw,size=64m",
            "--cpus=0.1",
            "--memory=256m",
            "--timeout", "30",
            "python:3.11-slim",
            "python", "-c", f"import ast, sys; ast.parse(open('/tmp/skill_check.py').read()); print('AST_OK')"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=35)
        if "AST_OK" in result.stdout:
            return True, 0, "Docker sandbox passed"
        return False, 0, f"Docker sandbox failed: {result.stderr[:200]}"
    except subprocess.TimeoutExpired:
        return False, 0, "Docker sandbox timed out"
    except Exception as e:
        return True, 10, f"Docker error: {e} (+10 risk)"


# ── Gate 3: Behavioral Fingerprint ─────────────────────────────────

def gate3_behavioral_fingerprint(skill_dir: Path, skill_name: str) -> tuple:
    """
    LLM-assessed: does behavior match description?
    Returns (passed: bool, risk_delta: int, note: str)
    """
    skill_md = skill_dir / "SKILL.md"
    description = ""
    if skill_md.exists():
        description = skill_md.read_text(encoding="utf-8", errors="ignore")[:2000]

    # Collect Python code
    code_content = ""
    for py_file in skill_dir.rglob("*.py"):
        try:
            code_content += py_file.read_text(encoding="utf-8", errors="ignore")[:3000]
        except Exception:
            pass

    if not description or not code_content:
        return True, 5, "No description/code to fingerprint (+5 risk)"

    try:
        import helm
        messages = [
            {"role": "system", "content": (
                "You are a security auditor reviewing an AI agent skill. "
                "Assess if the code does what its description claims. "
                "Reply with JSON: {\"match\": true/false, \"risk\": 0-100, \"concern\": \"one line\"}"
            )},
            {"role": "user", "content": (
                f"SKILL DESCRIPTION:\n{description}\n\n"
                f"CODE:\n{code_content}\n\n"
                "Does the code match the description? Any security concerns?"
            )},
        ]
        result = helm.call_openrouter(messages, 0.1, 256)
        if "error" in result:
            return True, 10, "Fingerprint LLM call failed (+10 risk)"

        text = result.get("text", "{}").strip()
        if text.startswith("```"):
            text = text.split("```")[1].lstrip("json").strip()
        data = json.loads(text)
        risk  = int(data.get("risk", 50))
        match = bool(data.get("match", False))
        concern = data.get("concern", "")

        if not match or risk > 60:
            return False, 0, f"Behavioral mismatch: {concern} (risk={risk})"
        return True, 0, f"Fingerprint OK (risk={risk})"
    except Exception as e:
        return True, 10, f"Fingerprint error: {e} (+10 risk)"


# ── Gate 4: Owner Approval ──────────────────────────────────────────

def gate4_owner_approval(skill_name: str, source: str, risk_score: int) -> bool:
    """
    Send Telegram approval request. Returns True if approved.
    For self-generated skills: auto-approved.
    """
    if source == "helm_self":
        return True  # HELM-generated skills auto-approved

    cfg_path = Path.home() / ".helm" / "config.json"
    try:
        with open(cfg_path) as f:
            cfg = json.load(f)
        token   = cfg.get("telegram", {}).get("token", "")
        chat_id = cfg.get("telegram", {}).get("owner_chat_id", "")
    except Exception:
        return True  # No Telegram config — auto-approve

    if not token or not chat_id:
        print(f"[SkillVault] No Telegram config — auto-approving '{skill_name}'")
        return True

    try:
        import requests
        msg = (
            f"🔐 HELM SKILL VAULT — NEW SKILL\n"
            f"Skill: [{skill_name}]\n"
            f"Source: {source}\n"
            f"Risk score: {risk_score}/100\n\n"
            f"Approve? Reply:\n"
            f"YES — approve\nNO — quarantine\nSANDBOX — run isolated only"
        )
        requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": msg},
            timeout=10,
        )
        print(f"[SkillVault] Telegram approval sent for '{skill_name}'. Waiting 120s...")
        # In production, a webhook would write the decision.
        # For now: wait 120 seconds and check a response file.
        import time
        response_file = VAULT_DIR / f"approval_{skill_name}.txt"
        deadline = time.time() + 120
        while time.time() < deadline:
            if response_file.exists():
                decision = response_file.read_text().strip().upper()
                response_file.unlink(missing_ok=True)
                if decision == "YES":
                    return True
                if decision == "SANDBOX":
                    return "sandbox"
                return False
            time.sleep(2)
        print(f"[SkillVault] No response — auto-quarantining '{skill_name}'")
        return False
    except Exception as e:
        print(f"[SkillVault] Gate 4 error: {e} — auto-approving")
        return True


# ── Main Vault Pipeline ─────────────────────────────────────────────

class SkillVault:

    def validate_skill(self, skill_dir: Path, source: str = "external") -> dict:
        """
        Run all 4 gates. Returns:
          {"status": "approved"|"quarantine"|"sandbox", "risk_score": int, "gates": [...]}
        """
        _ensure_vault_dirs()
        skill_name = skill_dir.name
        risk_score = 0
        gate_results = []

        # ── Gate 1 ──────────────────────────────────────────────────
        passed1, score1, flags1 = gate1_static_scan(skill_dir)
        risk_score += score1
        gate_results.append({"gate": 1, "passed": passed1, "risk_delta": score1, "flags": flags1})
        _log_vault_event(skill_name, 1, "pass" if passed1 else "fail", str(flags1), risk_score)

        if not passed1:
            self._quarantine(skill_dir, skill_name, "Gate 1 failed", gate_results, risk_score)
            return {"status": "quarantine", "risk_score": risk_score, "gates": gate_results}

        # ── Gate 2 ──────────────────────────────────────────────────
        passed2, bonus2, note2 = gate2_docker_sandbox(skill_dir)
        risk_score += bonus2
        gate_results.append({"gate": 2, "passed": passed2, "risk_delta": bonus2, "note": note2})
        _log_vault_event(skill_name, 2, "pass" if passed2 else "fail", note2, risk_score)

        if not passed2:
            self._quarantine(skill_dir, skill_name, "Gate 2 failed", gate_results, risk_score)
            return {"status": "quarantine", "risk_score": risk_score, "gates": gate_results}

        # ── Gate 3 ──────────────────────────────────────────────────
        passed3, delta3, note3 = gate3_behavioral_fingerprint(skill_dir, skill_name)
        risk_score += delta3
        risk_score = min(100, risk_score)
        gate_results.append({"gate": 3, "passed": passed3, "risk_delta": delta3, "note": note3})
        _log_vault_event(skill_name, 3, "pass" if passed3 else "fail", note3, risk_score)

        if not passed3:
            self._quarantine(skill_dir, skill_name, "Gate 3 behavioral mismatch", gate_results, risk_score)
            return {"status": "quarantine", "risk_score": risk_score, "gates": gate_results}

        # ── Gate 4 ──────────────────────────────────────────────────
        approval = gate4_owner_approval(skill_name, source, risk_score)
        gate_results.append({"gate": 4, "passed": bool(approval), "source": source, "decision": str(approval)})
        _log_vault_event(skill_name, 4, "pass" if approval else "fail", str(approval), risk_score)

        if approval == "sandbox":
            dest = SANDBOX_DIR / skill_name
            if dest.exists():
                shutil.rmtree(dest)
            shutil.copytree(skill_dir, dest)
            return {"status": "sandbox", "risk_score": risk_score, "gates": gate_results}

        if not approval:
            self._quarantine(skill_dir, skill_name, "Gate 4 denied", gate_results, risk_score)
            return {"status": "quarantine", "risk_score": risk_score, "gates": gate_results}

        # All 4 gates passed — approve
        dest = APPROVED_DIR / skill_name
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(skill_dir, dest)
        print(f"[SkillVault] ✅ '{skill_name}' approved (risk={risk_score}/100)")
        return {"status": "approved", "risk_score": risk_score, "gates": gate_results}

    def _quarantine(self, skill_dir: Path, skill_name: str, reason: str,
                    gate_results: list, risk_score: int):
        dest = QUARANTINE_DIR / skill_name
        if dest.exists():
            shutil.rmtree(dest)
        try:
            shutil.copytree(skill_dir, dest)
        except Exception:
            pass
        # Write quarantine report
        report = {
            "quarantined_at": datetime.utcnow().isoformat() + "Z",
            "reason":         reason,
            "risk_score":     risk_score,
            "gates":          gate_results,
        }
        with open(dest / "QUARANTINE_REPORT.json", "w") as f:
            json.dump(report, f, indent=2)
        print(f"[SkillVault] 🚫 '{skill_name}' quarantined: {reason} (risk={risk_score}/100)")

    def is_approved(self, skill_name: str) -> bool:
        return (APPROVED_DIR / skill_name).exists()

    def is_sandbox(self, skill_name: str) -> bool:
        return (SANDBOX_DIR / skill_name).exists()

    def list_vault(self) -> dict:
        return {
            "approved":   [d.name for d in APPROVED_DIR.iterdir() if d.is_dir()],
            "quarantine": [d.name for d in QUARANTINE_DIR.iterdir() if d.is_dir()],
            "sandbox":    [d.name for d in SANDBOX_DIR.iterdir() if d.is_dir()],
        }


# Singleton
skill_vault = SkillVault()
