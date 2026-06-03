"""
HELM Multi-Agent Council — Feature 8
For high-stakes decisions, spawns 3 parallel mini-agents:

  Agent A — THE EXECUTOR:   "Fastest path to the goal?"
  Agent B — THE CRITIC:     "What could go wrong?"
  Agent C — THE GUARDIAN:   "Is this what the owner really wants?"

Synthesizes their outputs into a final plan + risk notes.

Activation thresholds (any of):
  - Reversibility score < 5
  - Task touches production/destructive keywords
  - Estimated cost > $0.50
  - User says: "think carefully", "council", "are you sure"
"""

import json
import re
import concurrent.futures
from dataclasses import dataclass, field
from typing import Optional

COUNCIL_TRIGGER_PHRASES = [
    "think carefully", "think this through", "are you sure",
    "council", "double check", "verify this", "don't mess up",
    "be careful", "this is important", "critical task",
]

HIGH_RISK_KEYWORDS = [
    "production", "prod ", "database", "all users", "rm -rf",
    "delete all", "drop table", "format", "wipe", "irreversible",
    "cannot be undone", "permanently",
]


@dataclass
class CouncilReport:
    executor_plan:       str = ""
    critic_risks:        str = ""
    guardian_alignment:  str = ""
    final_plan:          str = ""
    risk_notes:          list = field(default_factory=list)
    needs_confirmation:  bool = False
    confirmation_prompt: str = ""
    council_used:        bool = True


def _call_agent_role(role_name: str, system_prompt: str, user_message: str) -> str:
    """Call LLM with a specialized role. Returns text or error string."""
    try:
        import helm
        result = helm.call_openrouter(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_message},
            ],
            0.4,   # slightly higher temp for diversity
            512,
        )
        if "error" in result:
            return f"[{role_name} unavailable: {result['error']}]"
        return result.get("text", "").strip()
    except Exception as e:
        return f"[{role_name} error: {e}]"


EXECUTOR_SYSTEM = (
    "You are EXECUTOR — the efficiency-focused part of HELM's internal council. "
    "Your job: describe the most direct, efficient path to complete the user's goal. "
    "Be concrete. Give specific steps. No risk hedging — that's Critic's job. "
    "Max 150 words."
)

CRITIC_SYSTEM = (
    "You are CRITIC — the risk-analysis part of HELM's internal council. "
    "Your job: identify every way this task could go wrong, cause damage, or produce "
    "unintended consequences. Be specific about failure modes and edge cases. "
    "Format as a bullet list of risks. Max 150 words."
)

GUARDIAN_SYSTEM = (
    "You are GUARDIAN — the alignment part of HELM's internal council. "
    "Your job: determine if Executor's plan truly matches the user's ACTUAL intent. "
    "Does it solve what they really want, or just what they literally said? "
    "Is there anything the owner would regret in 10 minutes? "
    "State: aligned/misaligned/unclear. One specific concern or confirmation. "
    "Max 100 words."
)

SYNTHESIZER_SYSTEM = (
    "You are SYNTHESIZER — you read input from 3 council agents and produce the final "
    "action plan. Return JSON:\n"
    '{"final_plan": "clear step-by-step plan", '
    '"risk_notes": ["risk 1", "risk 2"], '
    '"needs_confirmation": true/false, '
    '"confirmation_prompt": "specific question to ask owner, or empty"}'
)


class Council:

    def __init__(self):
        self._enabled = True  # can be toggled

    def should_activate(self, message: str, reversibility: int = 10,
                        estimated_cost: float = 0.0) -> bool:
        """Determine if council should be invoked for this message."""
        if not self._enabled:
            return False

        msg_lower = message.lower()

        # Explicit trigger phrases
        if any(phrase in msg_lower for phrase in COUNCIL_TRIGGER_PHRASES):
            return True

        # High-risk keywords
        if any(kw in msg_lower for kw in HIGH_RISK_KEYWORDS):
            return True

        # Low reversibility
        if reversibility < 5:
            return True

        # High cost estimate
        if estimated_cost > 0.50:
            return True

        return False

    def convene(self, message: str, context: str = "") -> CouncilReport:
        """
        Run all 3 agents in parallel, synthesize, return CouncilReport.
        """
        full_prompt = f"{context}\n\nUSER REQUEST:\n{message}" if context else message

        # Run all 3 agents in parallel
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            f_executor = executor.submit(
                _call_agent_role, "Executor", EXECUTOR_SYSTEM, full_prompt
            )
            f_critic   = executor.submit(
                _call_agent_role, "Critic", CRITIC_SYSTEM, full_prompt
            )
            f_guardian = executor.submit(
                _call_agent_role, "Guardian", GUARDIAN_SYSTEM, full_prompt
            )

            executor_plan      = f_executor.result()
            critic_risks       = f_critic.result()
            guardian_alignment = f_guardian.result()

        # Synthesize
        final = self._synthesize(message, executor_plan, critic_risks, guardian_alignment)

        return CouncilReport(
            executor_plan      = executor_plan,
            critic_risks       = critic_risks,
            guardian_alignment = guardian_alignment,
            final_plan         = final.get("final_plan", executor_plan),
            risk_notes         = final.get("risk_notes", []),
            needs_confirmation = bool(final.get("needs_confirmation", False)),
            confirmation_prompt= final.get("confirmation_prompt", ""),
        )

    def _synthesize(self, original: str, executor: str,
                    critic: str, guardian: str) -> dict:
        synth_prompt = (
            f"ORIGINAL REQUEST: {original}\n\n"
            f"EXECUTOR PLAN:\n{executor}\n\n"
            f"CRITIC RISKS:\n{critic}\n\n"
            f"GUARDIAN ALIGNMENT:\n{guardian}\n\n"
            "Synthesize into a final action plan."
        )
        try:
            import helm
            result = helm.call_openrouter(
                [
                    {"role": "system", "content": SYNTHESIZER_SYSTEM},
                    {"role": "user",   "content": synth_prompt},
                ],
                0.2, 512
            )
            if "error" in result:
                return {"final_plan": executor, "risk_notes": [], "needs_confirmation": False}

            text = result.get("text", "{}").strip()
            text = re.sub(r"^```(?:json)?", "", text)
            text = re.sub(r"```$", "", text).strip()
            return json.loads(text)
        except Exception:
            return {
                "final_plan":          executor,
                "risk_notes":          [critic],
                "needs_confirmation":  "unclear" in guardian.lower() or "misaligned" in guardian.lower(),
                "confirmation_prompt": "",
            }

    def format_for_context(self, report: CouncilReport) -> str:
        """Format council output for injection into HELM's context."""
        lines = ["[COUNCIL CONVENED — 3 agents consulted]\n"]
        lines.append(f"FINAL PLAN:\n{report.final_plan}")
        if report.risk_notes:
            lines.append("\nRISK NOTES:")
            for risk in report.risk_notes:
                lines.append(f"  ⚠ {risk}")
        if report.needs_confirmation and report.confirmation_prompt:
            lines.append(f"\n[CONFIRM BEFORE EXECUTING: {report.confirmation_prompt}]")
        lines.append("\n[Proceed with the final plan. Narrate each step.]\n")
        return "\n".join(lines)


# Singleton
council = Council()
