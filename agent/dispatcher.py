"""
HELM Dispatcher — central message routing hub.
Integrates: Emotion Engine, Intent Engine, Mood Detector,
Council, Mission Planner, Cost Brain, Audit Trail, and all skill/memory layers.
"""

import sys
import asyncio
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

import helm
from agent.persona_engine        import PersonaEngine
from agent.linux_context         import LinuxContext
from skills                      import skill_manager
from agent.skill_loader          import load_system_skills, setup_hermes_symlink
from agent.memory_manager        import memory_manager
from agent.emotion_engine        import EmotionEngine
from agent.emotion_context_builder import build_emotion_block

# Sheet 9 — Superiority Engine integrations
from agent.intent_engine         import intent_engine
from agent.mood_detector         import mood_detector
from agent.council               import council
from agent.mission_planner       import mission_planner
from agent.cost_brain            import cost_brain
from agent.audit_trail           import audit_trail
from agent.context_compressor    import context_compressor


class Dispatcher:
    def __init__(self, api_key: str):
        self.brain = helm
        self.brain.OPENROUTER_API_KEY = api_key

        self.persona        = PersonaEngine()
        self.linux_context  = LinuxContext()
        self.skill_manager  = skill_manager

    async def process(self, message: str, session_id: str = "default_session") -> str:

        # ── AUDIT: incoming message ─────────────────────────────────
        audit_trail.set_session(session_id)
        audit_trail.log_message("received", message)

        # ── CONTEXT COMPRESSOR: pre-flight check ────────────────────
        compress_result = context_compressor.compress(self.brain.conversation_history)
        if compress_result["hard_pause"]:
            # TIER 4 — ask owner what to do
            return compress_result["message"]
        if compress_result["action"] != "none" and compress_result["message"]:
            print(f"[CompressEngine] {compress_result['message']}", flush=True)

        # ── EMOTION ENGINE ──────────────────────────────────────────
        emotion_engine = EmotionEngine(session_id)
        emotion_res    = emotion_engine.update_state(message)

        if emotion_res["action"] == "block":
            s_name = self.persona.get_surface_name()
            reply  = f"[{s_name} has gone quiet.]" if emotion_res["msg"] == "gone_quiet" else ""
            audit_trail.log_message("sent", reply)
            return reply

        if emotion_res["action"] == "reply":
            reply = emotion_res["msg"]
            audit_trail.log_message("sent", reply)
            return reply

        # ── PERSONA: direct identity responses ──────────────────────
        query_type   = self.persona.detect_query_type(message)
        direct_reply = self.persona.get_direct_response(query_type)
        if direct_reply:
            audit_trail.log_message("sent", direct_reply)
            return direct_reply

        # ── MOOD DETECTOR ────────────────────────────────────────────
        mood = mood_detector.detect(message)
        if mood.tg_alert:
            self._send_tg_alert(mood.tg_alert)

        # ── MISSION PLANNER: check active or detect new ──────────────
        mission_context = ""
        if mission_planner.has_active():
            m = mission_planner.get_active()
            mission_context = m.context_injection()
        elif mission_planner.is_mission_request(message):
            m = mission_planner.create_from_message(message)
            mission_context = m.context_injection()
            print(f"[Mission] New mission created: {m.id}", flush=True)

        # ── INTENT ENGINE ─────────────────────────────────────────────
        is_simple = intent_engine.is_simple(message)
        if not is_simple:
            analysis = intent_engine.analyze(message, use_llm=True)
            if analysis.needs_clarification and analysis.clarifying_question:
                # Return the clarifying question rather than executing blindly
                q = analysis.clarifying_question
                audit_trail.log_message("sent", q)
                return q
            intent_prefix = intent_engine.build_narration_prefix(analysis)
        else:
            analysis      = intent_engine.analyze(message, use_llm=False)
            intent_prefix = ""

        # ── COUNCIL: high-stakes decisions ───────────────────────────
        council_context = ""
        if council.should_activate(message, reversibility=analysis.reversibility):
            print("[Council] Convening...", flush=True)
            report = council.convene(message)
            council_context = council.format_for_context(report)
            if report.needs_confirmation and report.confirmation_prompt:
                # Council says: ask first
                q = report.confirmation_prompt
                audit_trail.log_message("sent", q)
                return q

        # ── COST BRAIN: cheap-path routing ───────────────────────────
        skills_list  = self.skill_manager.list_skills()
        cheap_skill  = cost_brain.suggest_cheap_path(message, skills_list)
        cost_status  = cost_brain._check_thresholds()
        if cost_status["status"] == "stop":
            return cost_status["message"]
        if cost_status["status"] == "pause":
            # Inject a pause warning but continue
            print(f"[CostBrain] {cost_status['message']}", flush=True)

        # ── CONTEXT ASSEMBLY (stacking order per Sheet 7) ────────────
        context_parts = []

        # [1] Memory block
        memories = memory_manager.get_top_memories_context()
        if memories:
            context_parts.append(memories)

        # [2] Emotion block
        context_parts.append(build_emotion_block(session_id))

        # [3] Mood directive
        if mood.directive:
            context_parts.append(mood.directive)

        # [4] Mission context
        if mission_context:
            context_parts.append(mission_context)

        # [5] Intent narration prefix
        if intent_prefix:
            context_parts.append(intent_prefix)

        # [6] Council synthesis
        if council_context:
            context_parts.append(council_context)

        # [7] Skills
        skill_ctx = await self.skill_manager.get_enabled_tools_context()
        if skill_ctx:
            context_parts.append(skill_ctx)
        sys_skills = load_system_skills()
        if sys_skills:
            context_parts.append(sys_skills)

        # [8] Linux context
        linux_ctx = self.linux_context.build_context_string()
        context_parts.append(linux_ctx)

        # Build enriched message
        if context_parts:
            enriched = "[CONTEXT: " + " ".join(context_parts) + "]\n\n" + message
        else:
            enriched = message

        # ── LLM CALL ─────────────────────────────────────────────────
        response = await asyncio.to_thread(self.brain.send_message_streaming, enriched)

        # ── COST BRAIN: record tokens ────────────────────────────────
        # Approximate: input ≈ len(enriched)/4, output ≈ len(response)/4
        in_tok  = len(enriched) // 4
        out_tok = len(response) // 4
        cost_result = cost_brain.record(in_tok, out_tok,
                                         skill=cheap_skill or "direct",
                                         cheap_path=bool(cheap_skill))
        if cost_result["status"] in ("warn", "pause", "stop"):
            print(f"[CostBrain] {cost_result['message']}", flush=True)

        # ── AUDIT: log response ───────────────────────────────────────
        audit_trail.log_message("sent", response, cost_tokens=in_tok + out_tok)

        # ── MISSION: advance stage if active ─────────────────────────
        if mission_planner.has_active():
            mission_planner.advance(result=response[:200])

        return response

    def _send_tg_alert(self, text: str):
        cfg_path = Path.home() / ".helm" / "config.json"
        try:
            import json, requests
            with open(cfg_path) as f:
                cfg = json.load(f)
            token   = cfg.get("telegram", {}).get("token", "")
            chat_id = cfg.get("telegram", {}).get("owner_chat_id", "")
            if token and chat_id:
                requests.post(
                    f"https://api.telegram.org/bot{token}/sendMessage",
                    json={"chat_id": chat_id, "text": text},
                    timeout=8,
                )
        except Exception:
            pass
