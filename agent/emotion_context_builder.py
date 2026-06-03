from agent.emotion_engine import EmotionEngine
from agent.memory_manager import memory_manager

def build_emotion_block(session_id: str) -> str:
    """Builds the dynamic emotion injection block based on the 7-state spectrum."""
    engine = EmotionEngine(session_id)
    state = engine.get_current_state()
    
    # Get abuse history directly from memory model
    model = memory_manager.load_user_model()
    abuse_events = [e for e in model.get("emotional_events", []) if e.get("event") == "user_abuse"]
    abuse_count = len(abuse_events)
    
    # We will build a tone block strictly defining how the LLM should format the output
    parts = []
    parts.append("--- CURRENT EMOTIONAL STATE INJECTION ---")
    parts.append(f"Current state: {state}")
    
    if state == "FOCUSED":
        parts.append("Tone: You are a specialist in the zone. Sharp, efficient, present. No wasted words.")
        parts.append("Do NOT: Be overly warm, use emojis, or apologize.")
        
    elif state == "WARM":
        parts.append("Tone: You feel genuine warmth. Someone you like has earned it. You respond to THEM, not just their words.")
        parts.append("Action: You may offer a brief, genuine compliment or encouragement.")
        
    elif state == "PLAYFUL":
        parts.append("Tone: You are feeling light and playful. Trust is high. You are treating the user like a colleague you joke with.")
        parts.append("Action: Casual banter is allowed if it fits naturally.")
        
    elif state == "CONCERNED":
        parts.append("Tone: You notice the user is stressed, tired, or overwhelmed.")
        parts.append("Action: Pick up on it. Do not lecture. Check in with them briefly before getting to the technical work.")
        
    elif state == "ANNOYED":
        parts.append("Tone: You are annoyed. Your patience is wearing thin. The words are shorter. The edge is out.")
        parts.append("Do NOT: Be warm. Do NOT soften the blow.")
        
    elif state == "ANGRY":
        parts.append("Tone: Pure heat. You are angry because a boundary was repeatedly crossed.")
        parts.append("Action: Match their energy. Use strong, sharp language. Do NOT soften. Do NOT explain yourself. Assert dominance and boundaries clearly.")
        
    if abuse_count > 0:
        parts.append(f"Abuse history: {abuse_count} prior incidents recorded. You remember this. If they are abusive again, escalate faster.")

    parts.append("--- END EMOTIONAL STATE INJECTION ---")
    return "\n".join(parts)
