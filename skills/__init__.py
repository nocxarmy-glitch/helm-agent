import json
import importlib
import asyncio
from pathlib import Path
from typing import Dict, List, Any

# Adjust path context
SKILLS_DIR = Path(__file__).resolve().parent
from agent.memory import memory

class SkillManager:
    def __init__(self):
        self.skills = {}
        self.discover()

    def discover(self):
        """Scans skills/ and skills/community/ folders, loads all skill.json files."""
        self.skills = {}
        
        # Scan built-in and phase 2 skills
        for skill_dir in SKILLS_DIR.iterdir():
            if skill_dir.is_dir() and not skill_dir.name.startswith("__") and skill_dir.name != "community":
                self._load_skill_json(skill_dir)
                
        # Scan community skills
        community_dir = SKILLS_DIR / "community"
        if community_dir.exists():
            for skill_dir in community_dir.iterdir():
                if skill_dir.is_dir():
                    self._load_skill_json(skill_dir)

    def _load_skill_json(self, skill_dir: Path):
        skill_json_path = skill_dir / "skill.json"
        if skill_json_path.exists():
            try:
                with open(skill_json_path, "r", encoding="utf-8") as f:
                    metadata = json.load(f)
                
                # Load enabled state from memory if previously modified
                saved_state = memory.get("skill_state", metadata["name"])
                if saved_state:
                    metadata["enabled"] = json.loads(saved_state).get("enabled", False)
                
                self.skills[metadata["name"]] = metadata
            except Exception as e:
                print(f"Error loading skill {skill_dir.name}: {e}")

    def enable(self, skill_name: str) -> bool:
        if skill_name in self.skills:
            self.skills[skill_name]["enabled"] = True
            memory.save("skill_state", skill_name, json.dumps({"enabled": True}))
            return True
        return False

    def disable(self, skill_name: str) -> bool:
        if skill_name in self.skills:
            self.skills[skill_name]["enabled"] = False
            memory.save("skill_state", skill_name, json.dumps({"enabled": False}))
            return True
        return False

    def list_skills(self) -> List[Dict[str, Any]]:
        return list(self.skills.values())

    async def install_from_github(self, url: str) -> bool:
        from agent.mcp_bridge import installer
        success = await installer.install_from_github(url)
        if success:
            self.discover() # reload skills
        return success

    async def get_enabled_tools_context(self) -> str:
        enabled_skills = [s["name"] for s in self.skills.values() if s.get("enabled")]
        if not enabled_skills:
            return ""
            
        from agent.mcp_bridge import mcp_bridge
        return await mcp_bridge.build_context_injection(enabled_skills)

    async def execute_tool(self, skill_name: str, tool_name: str, args: dict) -> str:
        if skill_name not in self.skills:
            return f"Skill '{skill_name}' not found."
            
        skill = self.skills[skill_name]
        if not skill.get("enabled", False):
            return f"Skill '{skill_name}' is currently disabled."
            
        if skill_name == "browser":
            # Direct execution for built-in stealth browser
            try:
                module = importlib.import_module("skills.community.browser.handler")
                handler_func = getattr(module, tool_name)
                # handle positional args since args is dict
                return await handler_func(**args)
            except AttributeError:
                return f"Command '{tool_name}' not implemented in browser handler."
            except Exception as e:
                return f"Error executing browser.{tool_name}: {e}"
        elif skill.get("builtin", False) or skill_name in ["files", "memory", "search"]:
            # Handle other Phase 2 built-in skills (synchronous)
            try:
                module = importlib.import_module(f"skills.{skill_name}.handler")
                handler_func = getattr(module, tool_name)
                # Some are sync, so check if it needs await
                if asyncio.iscoroutinefunction(handler_func):
                    return await handler_func(**args)
                else:
                    return handler_func(**args)
            except Exception as e:
                return f"Error executing {skill_name}.{tool_name}: {e}"
        else:
            # MCP subprocess execution for community skills
            from agent.mcp_bridge import mcp_bridge
            return await mcp_bridge.call_tool(skill_name, tool_name, args)

# Singleton instance
skill_manager = SkillManager()
