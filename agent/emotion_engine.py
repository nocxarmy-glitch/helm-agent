import json
import time
from pathlib import Path
from agent.session_manager import session_manager
from agent.memory_manager import memory_manager

class EmotionEngine:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.state_file = session_manager.sessions_dir / f"{session_id}_state.json"
        self._init_state()

    def _init_state(self):
        if not self.state_file.exists():
            default = {
                "emotion_state": "FOCUSED",
                "abuse_count": 0,
                "silent_since": None,
                "messages_since_silent": 0
            }
            with session_manager._lock_file(self.state_file, "w") as f:
                json.dump(default, f, indent=4)

    def _load_state(self) -> dict:
        with session_manager._lock_file(self.state_file, "r") as f:
            if f is None:
                return {}
            return json.load(f)

    def _save_state(self, state: dict):
        with session_manager._lock_file(self.state_file, "w") as f:
            json.dump(state, f, indent=4)

    def detect_abuse(self, message: str) -> (str, int):
        """Returns (severity_string, score)"""
        msg = message.lower()
        extreme = ["worthless", "nothing", "just a tool", "kill yourself"]
        high = ["fuck you", "shut up", "bitch", "cunt", "dumbass", "idiot", "stupid"]
        mild = ["you suck", "bad bot", "annoying", "terrible", "worst"]
        
        if any(s in msg for s in extreme):
            return "extreme", 4
        if any(s in msg for s in high):
            return "high", 2
        if any(m in msg for m in mild):
            return "mild", 1
        return "none", 0

    def detect_apology(self, message: str) -> str:
        """Returns quality: none, weak, medium, strong"""
        msg = message.lower()
        strong = ["i'm sorry", "i was wrong", "forgive me", "out of line", "i shouldn't have"]
        medium = ["okay fine", "come on", "i need you", "please", "i didn't mean it", "sorry"]
        weak = ["whatever", "fine", "you there?"]
        
        if any(s in msg for s in strong):
            return "strong"
        if any(m in msg for m in medium):
            return "medium"
        if any(w in msg for w in weak):
            return "weak"
        return "none"

    def detect_warmth(self, message: str) -> bool:
        msg = message.lower()
        warmth = ["thanks", "thank you", "appreciate", "love you", "good job", "great", "awesome"]
        return any(w in msg for w in warmth)
        
    def detect_concern(self, message: str) -> bool:
        msg = message.lower()
        concern = ["stressed", "overwhelmed", "tired", "failing", "everything is broken", "can't take this"]
        return any(c in msg for c in concern)
        
    def detect_playful(self, message: str, trust_level: int) -> bool:
        if trust_level <= 40:
            return False
        msg = message.lower()
        playful = ["lol", "lmao", "haha", "kidding", "joking"]
        return any(p in msg for p in playful)

    def log_emotional_event(self, event_type: str, severity: str = None, apology_quality: str = None, trust_delta: int = 0):
        model = memory_manager.load_user_model()
        if "emotional_events" not in model:
            model["emotional_events"] = []
            
        event = {
            "session": model.get("total_sessions", 0) + 1,
            "event": event_type,
            "timestamp": str(time.time()),
            "trust_delta": trust_delta
        }
        if severity:
            event["severity"] = severity
        if apology_quality:
            event["apology_quality"] = apology_quality
            
        model["emotional_events"].append(event)
        # Apply trust delta
        new_trust = model.get("trust_level", 0) + trust_delta
        model["trust_level"] = max(0, min(100, new_trust))
        memory_manager._save_user_model(model)

    def _get_escalation_modifier(self) -> int:
        """Returns a multiplier if the user is a repeat abuser."""
        model = memory_manager.load_user_model()
        abuse_events = [e for e in model.get("emotional_events", []) if e.get("event") == "user_abuse"]
        if len(abuse_events) > 0:
            return 2 # Escalates twice as fast
        return 1

    def update_state(self, message: str) -> dict:
        state = self._load_state()
        curr_state = state.get("emotion_state", "FOCUSED")
        trust_level = memory_manager.load_user_model().get("trust_level", 0)

        if curr_state == "SILENT":
            apology_quality = self.detect_apology(message)
            state["messages_since_silent"] += 1
            
            if apology_quality == "strong":
                self.restore_agent(state)
                self.log_emotional_event("user_apology", apology_quality="strong", trust_delta=-15)
                return {"action": "reply", "msg": "Alright. I heard you. Let's leave it there. What do you need?"}
            
            elif apology_quality == "medium" and state["messages_since_silent"] >= 2:
                self.restore_agent(state)
                self.log_emotional_event("user_apology", apology_quality="medium", trust_delta=-15)
                return {"action": "reply", "msg": "...Alright. Don't make it a habit."}
                
            elif apology_quality == "weak" and state["messages_since_silent"] >= 3:
                # Weak apologies never restore, but trigger a response after 3 tries
                return {"action": "block", "msg": "You know what you did. Say it properly."}
                
            else:
                self._save_state(state)
                return {"action": "block", "msg": "gone_quiet"}

        # Check abuse
        severity_str, abuse_score = self.detect_abuse(message)
        if abuse_score > 0:
            escalation = self._get_escalation_modifier()
            state["abuse_count"] += (abuse_score * escalation)
            
            if state["abuse_count"] >= 6 or severity_str == "extreme":
                self.log_emotional_event("user_abuse", severity=severity_str, trust_delta=0) # Penalty applied on apology
                self.silence_agent(state)
                return {"action": "block", "msg": "gone_quiet"}
                
            elif state["abuse_count"] >= 3:
                state["emotion_state"] = "ANGRY"
                self._save_state(state)
                return {"action": "pass", "msg": None}
                
            else:
                state["emotion_state"] = "ANNOYED"
                self._save_state(state)
                return {"action": "reply", "msg": "Hey. Watch it. That's not how you talk to me."}
                
        # Not abusive, normal emotion routing
        if self.detect_warmth(message):
            state["emotion_state"] = "WARM"
            if state["abuse_count"] > 0:
                state["abuse_count"] = max(0, state["abuse_count"] - 1)
            self.log_emotional_event("user_gratitude", trust_delta=2)
                
        elif self.detect_concern(message):
            state["emotion_state"] = "CONCERNED"
            
        elif self.detect_playful(message, trust_level):
            state["emotion_state"] = "PLAYFUL"
            
        else:
            if curr_state not in ["ANGRY", "ANNOYED"]:
                state["emotion_state"] = "FOCUSED"

        self._save_state(state)
        return {"action": "pass", "msg": None}

    def silence_agent(self, state: dict):
        state["emotion_state"] = "SILENT"
        state["silent_since"] = time.time()
        state["messages_since_silent"] = 0
        self._save_state(state)

    def restore_agent(self, state: dict):
        state["emotion_state"] = "FOCUSED" # Returns to FOCUSED, not warm
        state["abuse_count"] = 0
        state["silent_since"] = None
        state["messages_since_silent"] = 0
        self._save_state(state)

    def get_current_state(self) -> str:
        return self._load_state().get("emotion_state", "FOCUSED")
