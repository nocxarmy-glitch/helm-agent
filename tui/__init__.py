import sys
import asyncio
import io
from contextlib import redirect_stdout
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.live import Live
from pathlib import Path

root_dir = Path(__file__).resolve().parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from tui.commands import handle_slash_command

class TUIApplication:
    def __init__(self, dispatcher):
        self.dispatcher = dispatcher
        self.history = []
        self.console = Console()
        
    def clear_history(self):
        self.history = []

    def update_ui(self):
        pass

    def build_layout(self) -> Layout:
        p = self.dispatcher.persona
        s_name = p.surface_name
        name_str = f"DEVIL GPT AI [{s_name}]" if s_name else "DEVIL GPT AI"
        
        sys_info = self.dispatcher.linux_context.get_display_info()
        distro = sys_info["distro"]
        
        skills = self.dispatcher.skill_manager.list_skills()
        num_skills = len(skills)
        num_enabled = sum(1 for s in skills if s.get("enabled"))
        
        header_text = f"{name_str}  \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500 {distro} \u00B7 {num_enabled} skills enabled"
        
        # Build chat panel
        chat_text = ""
        for role, msg in self.history[-30:]:
            if role == "user":
                chat_text += f"[bold cyan]You:[/bold cyan] {msg}\n"
            elif role == "agent":
                disp_name = s_name if s_name else "DEVIL GPT AI"
                chat_text += f"[bold green]{disp_name}:[/bold green] {msg}\n"
            elif role == "skill":
                chat_text += f"[dim]\u25cf {msg}[/dim]\n"
        
        chat_panel = Panel(chat_text, title="[CHAT HISTORY]", padding=(1,2))
        
        # Build skills panel
        skill_text = ""
        for s in skills:
            if s.get("enabled"):
                skill_text += f"[green]\u25cf[/green] {s['name']}  [dim][enabled][/dim]\n"
            else:
                skill_text += f"[gray]\u25cb[/gray] {s['name']}  [dim][disabled][/dim]\n"
        skills_panel = Panel(skill_text, title="SKILLS")
        
        # Build system panel
        sys_text = f"{distro}\n{sys_info['user_at_host']}\nModel: DeepSeek (OpenRouter)\nSkills: {num_enabled}/{num_skills} enabled\n"
        sys_panel = Panel(sys_text, title="SYSTEM")
        
        # Build layout
        layout = Layout()
        layout.split(
            Layout(name="header", size=3),
            Layout(name="main"),
            Layout(name="commands", size=3)
        )
        
        layout["header"].update(Panel(f"[bold]{header_text}[/bold]"))
        
        layout["main"].split_row(
            Layout(name="chat", ratio=3),
            Layout(name="sidebar", ratio=1)
        )
        layout["main"]["chat"].update(chat_panel)
        layout["main"]["sidebar"].split(
            Layout(name="skills"),
            Layout(name="system")
        )
        layout["main"]["sidebar"]["skills"].update(skills_panel)
        layout["main"]["sidebar"]["system"].update(sys_panel)
        
        cmds = "/skills /install /persona /default /sysinfo /help /clear /exit"
        layout["commands"].update(Panel(cmds))
        
        return layout

    async def run(self):
        while True:
            # Print the layout initially
            self.console.print(self.build_layout())
            
            try:
                user_input = input(" \u25b6 ").strip()
            except (KeyboardInterrupt, EOFError):
                break
                
            if not user_input:
                continue
                
            if user_input.startswith("/"):
                if user_input == "/persona":
                    self.console.print("[cyan]Change surface name? (Enter to keep, 'clear' to reset): [/cyan]", end="")
                    new_name = input("").strip()
                    if new_name.lower() == 'clear':
                        self.dispatcher.persona.reset_to_default()
                        self.history.append(("skill", "Switched to default persona: DEVIL GPT AI"))
                    elif new_name:
                        self.dispatcher.persona.set_surface_name(new_name)
                        self.history.append(("skill", f"Surface name changed to {new_name}"))
                    continue
                    
                if user_input.startswith("/install "):
                    url = user_input.split(" ", 1)[1]
                    self.console.print("Cloning... Installing deps... ", end="", flush=True)
                    # Install is handled in commands.py but we want to show it dynamically,
                    # Actually commands.py handles it
                    pass
                    
                resp = await handle_slash_command(user_input, self.dispatcher, self)
                if resp == "EXIT":
                    break
                self.history.append(("skill", resp))
                continue
                
            self.history.append(("user", user_input))
            
            # Using Live to update layout dynamically while waiting for agent
            with Live(self.build_layout(), console=self.console, refresh_per_second=4) as live:
                self.history.append(("agent", "Thinking..."))
                live.update(self.build_layout())
                
                # Capture helm's stdout to avoid breaking the Rich layout
                f = io.StringIO()
                with redirect_stdout(f):
                    try:
                        if user_input.startswith("/install"):
                            # If install is async we just await handle
                            pass
                        response = await self.dispatcher.process(user_input)
                    except Exception as e:
                        response = f"Error: {e}"
                        
                self.history.pop() # remove thinking
                self.history.append(("agent", response))
                live.update(self.build_layout())

def start_tui(dispatcher):
    app = TUIApplication(dispatcher)
    asyncio.run(app.run())
