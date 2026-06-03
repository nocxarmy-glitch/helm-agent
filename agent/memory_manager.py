import json
import sqlite3
import datetime
from pathlib import Path
import asyncio

import helm
from agent.session_manager import session_manager
from skills import skill_manager

class MemoryManager:
    def __init__(self):
        self.memory_dir = session_manager.memory_dir
        self.facts_file = self.memory_dir / "facts.json"
        self.prefs_file = self.memory_dir / "prefs.json"
        self.db_file = self.memory_dir / "history.db"
        self.user_model_file = self.memory_dir / "user_model.json"
        
        self._init_db()
        self._init_json(self.facts_file, [])
        self._init_json(self.prefs_file, {})
        self._init_user_model()

    def _init_json(self, path: Path, default_data):
        if not path.exists():
            with session_manager._lock_file(path, "w") as f:
                json.dump(default_data, f, indent=4)

    def _init_user_model(self):
        default_model = {
            "user_name": "User",
            "personality_notes": "Unknown",
            "interests": [],
            "triggers": [],
            "trust_level": 0,
            "last_seen": str(datetime.datetime.now().date()),
            "total_sessions": 0,
            "emotional_history": []
        }
        self._init_json(self.user_model_file, default_model)

    def _init_db(self):
        conn = sqlite3.connect(str(self.db_file))
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                role TEXT,
                content TEXT
            )
        ''')
        conn.commit()
        conn.close()

    def load_user_model(self) -> dict:
        with session_manager._lock_file(self.user_model_file, "r") as f:
            if f is None:
                return {}
            return json.load(f)

    def _save_user_model(self, data: dict):
        with session_manager._lock_file(self.user_model_file, "w") as f:
            json.dump(data, f, indent=4)

    def update_trust_level(self, delta: int):
        model = self.load_user_model()
        new_trust = model.get("trust_level", 0) + delta
        model["trust_level"] = max(0, min(100, new_trust))
        self._save_user_model(model)

    async def extract_facts(self, transcript: str):
        prompt = (
            "Review this session transcript. Extract:\n"
            "1. Any new facts about the user (name, job, preferences, frustrations, goals)\n"
            "2. Any complex task that was solved in 5+ steps\n"
            "3. Any workflow that failed and what went wrong\n"
            "4. One sentence describing the user's mood today\n\n"
            "Output strictly as valid JSON with keys: 'new_facts' (list), 'complex_tasks_solved' (list), 'failed_workflows' (list), 'mood_summary' (str).\n"
            f"Transcript:\n{transcript}"
        )
        
        # Call helm's native model
        messages = [{"role": "system", "content": "You are a data extraction engine. Output JSON only."}, 
                    {"role": "user", "content": prompt}]
        
        try:
            # We must use asyncio.to_thread because call_openrouter is synchronous
            result = await asyncio.to_thread(helm.call_openrouter, messages, 0.2, 1024)
            if "error" in result:
                print(f"[Memory] Failed to extract facts: {result['error']}")
                return
            
            raw_text = result.get("text", "").strip()
            
            # Clean json block if markdown formatted
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:-3].strip()
            elif raw_text.startswith("```"):
                raw_text = raw_text[3:-3].strip()
                
            data = json.loads(raw_text)
            self.update_user_model(data)
            
            # Trigger skill creation if 5+ steps
            if data.get("complex_tasks_solved"):
                from agent.skill_curator import skill_curator
                await asyncio.to_thread(skill_curator.auto_create_skill, transcript, data["complex_tasks_solved"])

            # Knowledge Forge: update graph from this session
            try:
                from agent.knowledge_forge import knowledge_forge
                session_id = f"session_{self.user_model_file.stat().st_mtime:.0f}"
                await asyncio.to_thread(
                    knowledge_forge.forge,
                    transcript,
                    session_id,
                    data.get("complex_tasks_solved", []),
                    data.get("failed_workflows", []),
                )
            except Exception as kg_err:
                print(f"[KnowledgeForge] Error: {kg_err}")
                
        except Exception as e:
            print(f"[Memory] Failed parsing JSON extraction: {e}")

    def update_user_model(self, extracted_data: dict):
        model = self.load_user_model()
        
        # Append new facts
        new_facts = extracted_data.get("new_facts", [])
        if new_facts:
            # For simplicity, append directly to facts.json (layer 1/2 fusion)
            for fact in new_facts:
                self.add_fact(fact)
                
        # Append mood summary
        mood = extracted_data.get("mood_summary", "")
        if mood:
            model["emotional_history"].append(f"Session {model.get('total_sessions', 0) + 1}: {mood}")
            if len(model["emotional_history"]) > 10:
                model["emotional_history"].pop(0)
                
        model["total_sessions"] = model.get("total_sessions", 0) + 1
        model["last_seen"] = str(datetime.datetime.now().date())
        
        # Increase trust per session
        model["trust_level"] = min(100, model.get("trust_level", 0) + 2)
        
        self._save_user_model(model)

    def add_fact(self, fact: str):
        with session_manager._lock_file(self.facts_file, "r+") as f:
            if f is None:
                return
            facts = json.load(f)
            if fact not in facts:
                facts.append(fact)
                f.seek(0)
                json.dump(facts, f, indent=4)
                f.truncate()

    def get_top_memories_context(self) -> str:
        """Inject top 10 relevant memories and episodic trust into context window."""
        model = self.load_user_model()
        
        context_lines = []
        
        trust = model.get("trust_level", 0)
        
        # Trust scaling behavior directive
        trust_directive = ""
        if trust <= 20:
            trust_directive = "Trust Level: Stranger (0-20). Be polite, reserved. Do not assume preferences."
        elif trust <= 50:
            trust_directive = "Trust Level: Acquaintance (21-50). Be warmer. Remember preferences."
        elif trust <= 80:
            trust_directive = "Trust Level: Trusted User (51-80). Be direct, casual, skip pleasantries. Challenge them if they are wrong."
        else:
            trust_directive = "Trust Level: Deep Trust (81-100). Fully human-like rapport. Proactive and empathetic."

        context_lines.append(f"User: {model.get('user_name', 'User')} | Sessions: {model.get('total_sessions', 0)}")
        context_lines.append(f"Trust level: {trust}/100 -> {trust_directive}")
        context_lines.append(f"Last seen: {model.get('last_seen', 'Never')}")
        context_lines.append(f"Personality: {model.get('personality_notes', 'Unknown')}")
        
        # Load top 5 facts
        with session_manager._lock_file(self.facts_file, "r") as f:
            facts = json.load(f) if f else []
            if facts:
                context_lines.append("Key facts: " + "; ".join(facts[-5:]))

        if model.get("emotional_history"):
            context_lines.append(f"Last session summary: {model['emotional_history'][-1]}")
            
        # Top active skills
        skills = skill_manager.list_skills()
        enabled_skills = [s["name"] for s in skills if s.get("enabled")][:10]
        context_lines.append(f"Active skills: {', '.join(enabled_skills)}")

        if context_lines:
            return "--- MEMORY CONTEXT BLOCK ---\n" + "\n".join(context_lines) + "\n--- END MEMORY CONTEXT BLOCK ---"
        return ""

memory_manager = MemoryManager()
