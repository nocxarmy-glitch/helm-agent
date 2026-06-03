"""
HELM Intent Engine — Feature 3
Pre-execution intent analysis for multi-step tasks.
Solves literal-execution problem: understands what you MEAN,
not just what you SAY.

Pipeline:
  1. DECOMPOSE  — breaks request into goal / constraints / risk
  2. REFLECT    — internal self-check for regret potential
  3. CLARIFY    — asks ONE targeted question if risk is high
  4. NARRATE    — returns step narration hooks for execution
"""

import json
import re
from dataclasses import dataclass, field
from typing import Optional


# ── Scoring ─────────────────────────────────────────────────────────

REVERSIBILITY_SIGNALS = {
    # Irreversible signals → low score
    "delete": -3, "remove": -3, "rm ": -3, "drop": -3, "wipe": -4,
    "format": -4, "overwrite": -3, "truncate": -3, "destroy": -4,
    "send email": -2, "send message": -2, "push": -2, "deploy": -2,
    "publish": -2, "release": -3,
    # Reversible signals → high score
    "backup": +2, "copy": +2, "archive": +2, "save": +1,
    "list": +3, "show": +3, "read": +3, "print": +3, "display": +3,
    "create": +1, "write": +1, "generate": +1,
}

RISK_KEYWORDS = [
    "production", "prod ", "live", "server", "database", "db ",
    "all users", "all files", "everything", "entire", "system",
    "secret", "password", "key ", "token", "root", "admin",
]


@dataclass
class IntentAnalysis:
    primary_goal: str        = ""
    implied_constraints: list = field(default_factory=list)
    risk_surface: str        = "LOW"          # LOW / MEDIUM / HIGH
    reversibility: int       = 7              # 0–10 (10 = fully reversible)
    needs_clarification: bool = False
    clarifying_question: str = ""
    execution_plan: list     = field(default_factory=list)  # narration steps
    raw_message: str         = ""


class IntentEngine:

    def __init__(self):
        # Lazy import to avoid circular imports
        self._helm = None

    def _get_helm(self):
        if self._helm is None:
            import helm
            self._helm = helm
        return self._helm

    # ── Step 1: Decompose (local heuristics, no LLM cost) ───────────

    def _decompose_local(self, message: str) -> IntentAnalysis:
        msg_lower = message.lower()
        analysis  = IntentAnalysis(raw_message=message)

        # Reversibility score
        rev = 7
        for kw, delta in REVERSIBILITY_SIGNALS.items():
            if kw in msg_lower:
                rev += delta
        analysis.reversibility = max(0, min(10, rev))

        # Risk surface
        risk_count = sum(1 for kw in RISK_KEYWORDS if kw in msg_lower)
        if risk_count >= 3:
            analysis.risk_surface = "HIGH"
        elif risk_count >= 1:
            analysis.risk_surface = "MEDIUM"
        else:
            analysis.risk_surface = "LOW"

        # Implied constraints (basic)
        constraints = []
        if "don't" in msg_lower or "do not" in msg_lower or "without" in msg_lower:
            constraints.append("User explicitly stated something to avoid")
        if "only" in msg_lower or "just" in msg_lower:
            constraints.append("User implied scope limitation")
        if "backup" in msg_lower or "keep" in msg_lower or "save" in msg_lower:
            constraints.append("User wants original preserved")
        analysis.implied_constraints = constraints

        # Does it need clarification?
        analysis.needs_clarification = (
            analysis.reversibility < 4 or analysis.risk_surface == "HIGH"
        )
        return analysis

    # ── Step 2: Reflect (LLM internal monologue, cheap call) ────────

    def _reflect_llm(self, message: str, local: IntentAnalysis) -> IntentAnalysis:
        helm = self._get_helm()
        prompt = (
            "You are the internal reasoning system of an AI agent called HELM. "
            "Analyze this user request and return JSON only.\n\n"
            f"USER REQUEST: {message}\n\n"
            f"LOCAL ANALYSIS: reversibility={local.reversibility}/10, "
            f"risk={local.risk_surface}, constraints={local.implied_constraints}\n\n"
            "Return exactly:\n"
            '{"primary_goal": "one sentence", '
            '"implied_constraints": ["list of things user would never want"], '
            '"risk_surface": "LOW|MEDIUM|HIGH", '
            '"reversibility": 0-10, '
            '"needs_clarification": true/false, '
            '"clarifying_question": "one specific question or empty string", '
            '"execution_steps": ["step 1 narration", "step 2 narration"]}'
        )
        messages = [
            {"role": "system", "content": "You are an internal reasoning module. Output JSON only."},
            {"role": "user", "content": prompt},
        ]
        try:
            result = helm.call_openrouter(messages, 0.2, 512)
            if "error" in result:
                return local

            text = result.get("text", "{}").strip()
            # Strip markdown code fences
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)

            data = json.loads(text)
            local.primary_goal          = data.get("primary_goal", local.primary_goal)
            local.implied_constraints   = data.get("implied_constraints", local.implied_constraints)
            local.risk_surface          = data.get("risk_surface", local.risk_surface)
            local.reversibility         = int(data.get("reversibility", local.reversibility))
            local.needs_clarification   = bool(data.get("needs_clarification", local.needs_clarification))
            local.clarifying_question   = data.get("clarifying_question", "")
            local.execution_plan        = data.get("execution_steps", [])
        except Exception as e:
            print(f"[IntentEngine] LLM reflection failed, falling back to local analysis: {e}")

        return local

    # ── Public API ───────────────────────────────────────────────────

    def analyze(self, message: str, use_llm: bool = True) -> IntentAnalysis:
        """
        Full intent analysis pass. Returns IntentAnalysis.
        If needs_clarification is True, HELM should ask the clarifying_question
        BEFORE executing. If False, execution_plan contains narration steps.

        use_llm=False forces local-only (cheaper, for simple messages).
        """
        analysis = self._decompose_local(message)

        # Only spend tokens on LLM reflection for ambiguous/risky requests
        if use_llm and (analysis.needs_clarification or len(message.split()) > 8):
            analysis = self._reflect_llm(message, analysis)

        return analysis

    def is_simple(self, message: str) -> bool:
        """Quick check: is this a simple, low-risk, single-step request?"""
        msg_lower = message.lower()
        # Simple if: short + no risky keywords + starts with question word
        question_starters = ["what", "who", "when", "where", "how", "why", "is", "can", "does", "tell"]
        is_question = any(msg_lower.strip().startswith(w) for w in question_starters)
        is_short    = len(message.split()) <= 15
        has_risk    = any(kw in msg_lower for kw in RISK_KEYWORDS)
        has_destruct = any(kw in msg_lower for kw in ["delete", "remove", "drop", "rm ", "wipe"])
        return is_question and is_short and not has_risk and not has_destruct

    def build_narration_prefix(self, analysis: IntentAnalysis) -> str:
        """Build a context string injected before task execution."""
        if not analysis.execution_plan:
            return ""
        steps = "\n".join(
            f"Step {i+1}/{len(analysis.execution_plan)}: {s}"
            for i, s in enumerate(analysis.execution_plan)
        )
        return (
            f"[INTENT ENGINE — EXECUTION PLAN]\n"
            f"Goal: {analysis.primary_goal}\n"
            f"Risk: {analysis.risk_surface} | Reversibility: {analysis.reversibility}/10\n"
            f"Plan:\n{steps}\n"
            f"Constraints: {', '.join(analysis.implied_constraints) or 'none'}\n"
            f"[Execute step by step. Narrate each step as you complete it.]\n"
        )


# Singleton
intent_engine = IntentEngine()
