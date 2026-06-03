import sys
from pathlib import Path
import asyncio

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from skills import skill_manager

HELP_TEXT = """Available Commands:
  /help      - Print all commands with descriptions
  /skills    - List all skills with status
  /install <url> - Install a ClawHub skill from GitHub
  /enable <name> - Enable a skill
  /disable <name> - Disable a skill
  /persona   - Show or change current persona settings
  /default   - Reset persona to default (DEVIL GPT AI)
  /sysinfo   - Print full Linux system info
  /clear     - Clear chat history from display
  /exit      - Clean shutdown
"""

async def handle_slash_command(cmd: str, dispatcher, tui_app) -> str:
    parts = cmd.strip().split()
    if not parts:
        return ""
    command = parts[0].lower()
    args = parts[1:]

    if command == "/help":
        return HELP_TEXT

    elif command == "/skills":
        skills = skill_manager.list_skills()
        if not skills:
            return "No skills installed."
        res = "Skills Registry:\n"
        for s in skills:
            status = "enabled" if s.get("enabled") else "disabled"
            res += f"  - {s['name']} [{status}] (v{s.get('version', 'unknown')})\n"
        return res

    elif command == "/install":
        if not args:
            return "Usage: /install <github_url>"
        url = args[0]
        # Actual install
        from agent.mcp_bridge import installer
        try:
            success = await installer.install_from_github(url)
            if success:
                skill_manager.discover()
                return "Skill installed (disabled). Use /enable <name> to activate."
            else:
                return "Skill installation failed."
        except Exception as e:
            return f"Error installing skill: {e}"
        
    elif command == "/enable":
        if not args:
            return "Usage: /enable <skill_name>"
        name = args[0]
        if skill_manager.enable(name):
            tui_app.update_ui()
            return f"Skill '{name}' enabled."
        return f"Skill '{name}' not found."

    elif command == "/disable":
        if not args:
            return "Usage: /disable <skill_name>"
        name = args[0]
        if skill_manager.disable(name):
            tui_app.update_ui()
            return f"Skill '{name}' disabled."
        return f"Skill '{name}' not found."

    elif command == "/persona":
        p = dispatcher.persona
        curr = p.surface_name or "None (Default)"
        res = f"Current surface name: {curr}\n"
        return res + "(To change, use TUI input or /default to reset)"

    elif command == "/default":
        dispatcher.persona.reset_to_default()
        tui_app.update_ui()
        return "Switched to default persona: DEVIL GPT AI"

    elif command == "/sysinfo":
        info = dispatcher.linux_context.get_system_info()
        res = "System Info:\n"
        for k, v in info.items():
            res += f"  {k}: {v}\n"
        return res

    elif command == "/clear":
        tui_app.clear_history()
        return "Chat history cleared from display."

    elif command == "/exit":
        return "EXIT"

    else:
        return "Unknown command. Type /help for list."
