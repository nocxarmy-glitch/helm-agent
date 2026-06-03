import json
from pathlib import Path

class PersonaEngine:
    def __init__(self):
        self.config_path = Path.home() / ".helm" / "config.json"
        self.config = {}
        self.load_config()

    def load_config(self):
        if not self.config_path.exists():
            self.run_onboard()
        else:
            try:
                with open(self.config_path, "r", encoding="utf-8") as f:
                    self.config = json.load(f)
            except Exception:
                self.run_onboard()

    def _save_config(self):
        self.config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.config_path, "w", encoding="utf-8") as f:
            json.dump(self.config, f, indent=4)

    def run_onboard(self):
        print("=== HELM Agent Onboarding ===")
        
        # Step 1 -> What should I call myself?
        print("What should I call myself? (default: Misa): ", end="", flush=True)
        surface_name = input().strip()
        if not surface_name:
            surface_name = "Misa"
            
        # Step 2 -> What is my purpose?
        print("What is my purpose?: ", end="", flush=True)
        purpose = input().strip()
        
        # Step 3 -> Telegram bot token?
        print("Telegram bot token?: ", end="", flush=True)
        telegram_token = input().strip()
        
        # Step 4 -> How creative should I be? (0.0 - 1.0)
        print("How creative should I be? (0.0-1.0, default: 0.7): ", end="", flush=True)
        temp_input = input().strip()
        try:
            temperature = float(temp_input) if temp_input else 0.7
        except ValueError:
            temperature = 0.7
            
        # Step 5 -> Confirm model = DeepSeek
        print("Confirm model = DeepSeek (DO NOT CHANGE)")
        
        self.config = {
            "brand": "HELM",
            "version": "1.0.0",
            "persona": {
                "surface_name": surface_name,
                "core_name": "DEVIL GPT AI",
                "purpose": purpose,
                "temperature": temperature
            },
            "model": {
                "provider": "deepseek",
                "name": "deepseek-chat",
                "temperature": temperature
            },
            "telegram": {
                "token": telegram_token,
                "commands_synced": False
            },
            "paths": {
                "root": "~/.helm",
                "skills": "~/.helm/skills",
                "memory": "~/.helm/memory",
                "sessions": "~/.helm/sessions"
            },
            "openclaw": {
                "workspace": "helm",
                "workspace_path": "~/.openclaw/workspaces/helm"
            }
        }
        
        self._save_config()
        print("Onboarding complete!\n")
        
        # Trigger OpenClaw + Telegram automated setup
        try:
            from agent.telegram_setup import telegram_setup_flow
            from agent.openclaw_workspace import create_openclaw_workspace
            
            telegram_setup_flow(telegram_token, purpose)
            create_openclaw_workspace(surface_name)
        except Exception as e:
            print(f"Warning: Failed to auto-configure OpenClaw/Telegram: {e}")

    def get_surface_name(self) -> str:
        return self.config.get("persona", {}).get("surface_name", "Misa")

    def get_temperature(self) -> float:
        return float(self.config.get("persona", {}).get("temperature", 0.7))

    def set_surface_name(self, name: str):
        if "persona" not in self.config:
            self.config["persona"] = {}
        self.config["persona"]["surface_name"] = name
        self._save_config()

    def set_temperature(self, value: float):
        if "persona" not in self.config:
            self.config["persona"] = {}
        if "model" not in self.config:
            self.config["model"] = {}
            
        self.config["persona"]["temperature"] = value
        self.config["model"]["temperature"] = value
        self._save_config()

    # Backwards compatibility with dispatcher.py logic
    def is_first_run(self) -> bool:
        # Re-implemented onboarding internally, so we don't strictly need this exposed 
        # to block startup, but we keep it for compatibility if dispatcher checks it.
        return not self.config_path.exists()

    def run_first_run_setup(self):
        # Mapped to run_onboard for compatibility
        self.run_onboard()

    def detect_query_type(self, message: str) -> str:
        msg = message.lower().strip()
        FORCED = ["real name", "actual name", "default name", "core name", "true name", "hidden name", "original name", "inner name", "what are you really called", "tell me your real name", "your actual identity", "persona name", "base name"]
        NORMAL = ["what is your name", "what's your name", "who are you", "tell me your name", "introduce yourself", "your name?", "/start"]
        CREATOR = ["who created you", "who made you", "who built you", "who developed you", "your creator", "who is your author"]
        
        if any(t in msg for t in FORCED):
            return "forced_name"
        if any(t in msg for t in NORMAL):
            return "normal_name"
        if any(t in msg for t in CREATOR):
            return "creator"
        return "normal"

    def get_direct_response(self, query_type: str) -> str | None:
        core_name = self.config.get("persona", {}).get("core_name", "DEVIL GPT AI")
        surface_name = self.get_surface_name()
        
        if query_type == "forced_name":
            return (f"My core/default name \u2014 the one inside my persona \u2014 "
                    f"is {core_name}. "
                    f"{surface_name} is the name you gave me.")

        if query_type == "normal_name":
            purpose = self.config.get("persona", {}).get("purpose", "")
            return (f"Hi! I'm {surface_name}. {purpose} "
                    f"I'm running on your device, always here for you.").strip()

        return None

    def get_context_injection(self) -> str:
        surface_name = self.get_surface_name()
        purpose = self.config.get("persona", {}).get("purpose", "")
        
        parts = []
        if surface_name:
            parts.append(f"In this session you are going by the name '{surface_name}'. Use this name when referring to yourself in responses. Your core identity and persona remain unchanged.")
        if purpose:
            parts.append(f"Your configured purpose is: {purpose}.")
            
        return " ".join(parts) if parts else ""

    def reset_to_default(self):
        # As per new rules, surface name doesn't clear to none, maybe just reset to Misa?
        # The prompt says: "Surface name can be changed via /setname command". I will reset it to default.
        self.set_surface_name("Misa")
