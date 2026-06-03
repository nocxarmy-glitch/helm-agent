import asyncio
import io
import sys
from contextlib import redirect_stdout
from rich.console import Console
from rich.layout import Layout
from rich.panel import Panel
from rich.live import Live
from agent.persona_engine import PersonaEngine
from agent.session_manager import session_manager
from skills import skill_manager
from agent.memory_manager import memory_manager
from agent.cost_brain import cost_brain
from agent.mission_planner import mission_planner
from agent.guardian_client import GuardianClient
from agent.mood_detector import mood_detector

class HELMTUI:
    def __init__(self, dispatcher):
        self.dispatcher = dispatcher
        self.console = Console()
        self.history = []
        self.persona = PersonaEngine()

    def build_layout(self) -> Layout:
        s_name = self.persona.get_surface_name()

        # Window title
        print("\033]0;HELM\007", end="", flush=True)

        # ── Header ─────────────────────────────────────────────────
        guardian_status = "[green]G:✅[/green]" if GuardianClient.ping() else "[red]G:⚠[/red]"
        mood_icon = {"CRISIS": "🔴", "FOCUS": "🔵", "EXHAUSTED": "🟠", "CASUAL": "🟢"}.get(
            mood_detector.current_mode(), "🟢"
        )
        header_text = (
            f"[bold white]⚓ HELM[/bold white]  "
            f"[[bold cyan]{s_name}[/bold cyan]]  "
            f"[dim]deepseek[/dim]  "
            f"{guardian_status}  {mood_icon}"
        )
        header_panel = Panel(header_text, style="white on #1e1e1e")

        # ── Chat ────────────────────────────────────────────────────
        chat_text = ""
        for role, msg in self.history[-25:]:
            if role == "user":
                chat_text += f"[bold blue]You:[/bold blue] {msg}\n"
            elif role == "agent":
                chat_text += f"[bold green]{s_name}:[/bold green] {msg}\n"
            elif role == "system":
                chat_text += f"[dim cyan]-- {msg} --[/dim cyan]\n"
        main_panel = Panel(chat_text, title="[CHAT HISTORY]", padding=(1, 2))

        # ── Cost panel ──────────────────────────────────────────────
        cost_text = (
            f"[bold yellow]💰 COST BRAIN[/bold yellow]\n"
            f"Session: [cyan]${cost_brain.session_cost():.4f}[/cyan]  "
            f"Today: [cyan]${cost_brain.today_cost():.4f}[/cyan]  "
            f"Month: [cyan]${cost_brain.month_cost():.4f}[/cyan]\n"
            f"Cheapest path used: [green]{cost_brain.cheap_path_count()}×[/green]  "
            f"Costliest: [dim]{cost_brain.most_expensive_skill()}[/dim]"
        )
        cost_panel = Panel(cost_text, style="on #1a1a2e", padding=(0, 1))

        # ── Mission panel ────────────────────────────────────────────
        if mission_planner.has_active():
            m = mission_planner.get_active()
            mission_text = f"[bold magenta]📋 MISSION[/bold magenta] {m.id}\n{m.progress_text()}"
        else:
            mission_text = "[dim]No active mission[/dim]"
        mission_panel = Panel(mission_text, style="on #1a2a1e", padding=(0, 1))

        # ── Status Bar ───────────────────────────────────────────────
        skills = skill_manager.list_skills()
        num_enabled = sum(1 for s in skills if s.get("enabled"))
        skill_bars  = "■" * num_enabled + "□" * (len(skills) - num_enabled)
        temp        = self.persona.get_temperature()
        status_text = (
            f"⚓ HELM v1.0 | "
            f"skills: [green]{skill_bars}[/green]  "
            f"temp: {temp}  "
            f"[[bold green]online[/bold green]]"
        )
        status_panel = Panel(status_text)

        # ── Assemble ──────────────────────────────────────────────
        layout = Layout()
        layout.split(
            Layout(name="header", size=3),
            Layout(name="body"),
            Layout(name="info", size=5),
            Layout(name="status", size=3),
        )
        layout["body"].update(main_panel)
        layout["header"].update(header_panel)
        layout["info"].split_row(
            Layout(cost_panel,    name="cost"),
            Layout(mission_panel, name="mission"),
        )
        layout["status"].update(status_panel)
        return layout

    async def handle_command(self, cmd: str) -> bool:
        parts = cmd.strip().split()
        command = parts[0].lower()
        args = parts[1:]

        if command == "/new":
            if self.history:
                transcript = "\n".join([f"{r}: {m}" for r, m in self.history])
                asyncio.create_task(memory_manager.extract_facts(transcript))
                
            self.history = []
            session_manager.clear_session("local_tui")
            self.history.append(("system", "Session cleared. Memory extraction running in background..."))
            return True
        elif command == "/season":
            season = " ".join(args)
            if season:
                self.history.append(("system", f"Context season set to: {season}"))
            return True
        elif command == "/setname":
            if not args:
                self.history.append(("system", "Usage: /setname <name>"))
                return True
            new_name = " ".join(args)
            self.persona.set_surface_name(new_name)
            self.history.append(("system", f"Surface persona changed to {new_name}"))
            return True
        elif command == "/settemp":
            if not args:
                self.history.append(("system", "Usage: /settemp <0.0-1.0>"))
                return True
            try:
                temp = float(args[0])
                self.persona.set_temperature(temp)
                self.history.append(("system", f"Temperature set to {temp}"))
            except ValueError:
                self.history.append(("system", "Invalid temperature."))
            return True
        elif command == "/skills":
            skills = skill_manager.list_skills()
            msg = "Available Skills:\n"
            for s in skills:
                status = "enabled" if s.get("enabled") else "disabled"
                msg += f"  - {s['name']} [{status}]\n"
            self.history.append(("system", msg.strip()))
            return True
        elif command == "/status":
            self.history.append(("system",
                f"Surface: {self.persona.get_surface_name()}\n"
                f"Core: DEVIL GPT AI\n"
                f"Temp: {self.persona.get_temperature()}\n"
                f"Mood: {mood_detector.current_mode()}\n"
                f"HELM Workspace: Active\n"
                f"Guardian: {'active' if GuardianClient.ping() else 'offline'}"))
            return True
        elif command == "/exit":
            if self.history:
                transcript = "\n".join([f"{r}: {m}" for r, m in self.history])
                asyncio.create_task(memory_manager.extract_facts(transcript))
            return False
        elif command == "/cost":
            self.history.append(("system", cost_brain.dashboard_text()))
            return True
        elif command == "/mission":
            if args and args[0] == "list":
                missions = mission_planner.list_missions()
                if missions:
                    lines = [f"  {m['id']}: {m['goal']} [{m['status']}]" for m in missions]
                    self.history.append(("system", "Missions:\n" + "\n".join(lines)))
                else:
                    self.history.append(("system", "No missions found."))
            elif args and args[0] == "cancel":
                mission_planner.cancel()
                self.history.append(("system", "Active mission cancelled."))
            elif mission_planner.has_active():
                m = mission_planner.get_active()
                self.history.append(("system", m.context_injection()))
            else:
                self.history.append(("system", "No active mission. Start one by describing a big goal."))
            return True
        elif command == "/guardian":
            alive = GuardianClient.ping()
            self.history.append(("system", f"Guardian: {'✅ active' if alive else '⚠ offline'}"))
            return True
        elif command == "/know":
            topic = " ".join(args)
            if topic:
                from agent.knowledge_forge import knowledge_forge
                self.history.append(("system", knowledge_forge.query(topic)))
            else:
                from agent.knowledge_forge import knowledge_forge
                concepts = knowledge_forge.top_concepts(5)
                lines = [f"  {c['concept']} ({int(c['confidence']*100)}%)" for c in concepts]
                self.history.append(("system", f"Top knowledge ({knowledge_forge.graph_size()} concepts):\n" + "\n".join(lines)))
            return True
        elif command == "/score":
            from agent.helm_score import helm_score
            latest = helm_score.latest()
            if latest:
                self.history.append(("system", helm_score.format_report(latest)))
            else:
                self.history.append(("system", "No score yet. Run /score calc to calculate now."))
                if args and args[0] == "calc":
                    score = helm_score.calculate()
                    self.history.append(("system", helm_score.format_report(score)))
            return True
        elif command == "/resume":
            from agent.guardian_client import GuardianClient
            GuardianClient.send_resume()
            self.history.append(("system", "Guardian RED pause cleared. Operations may resume."))
            return True
        self.history.append(("system", (
            "Commands: /new /season /setname /settemp /skills /status /exit\n"
            "Sheet 9:  /cost /mission [list|cancel] /guardian /know [topic] /score /resume"
        )))
        return True

    async def run(self):
        # Load local session
        saved_hist = session_manager.load_session_history("local_tui")
        for item in saved_hist:
            self.history.append((item["role"], item["content"]))
            
        # Phase 4: First conversation
        first_conv = self.persona.config.get("first_conversation_done", False)
        if not first_conv:
            self.history.append(("agent", "What should I call you?\nWhat are you working on?\nHow can I help today?"))
            self.persona.config["first_conversation_done"] = True
            self.persona._save_config()
            
        while True:
            self.console.print(self.build_layout())
            
            try:
                user_input = input("  > ").strip()
            except (KeyboardInterrupt, EOFError):
                break
                
            if not user_input:
                continue
                
            if user_input.startswith("/"):
                keep_going = await self.handle_command(user_input)
                if not keep_going:
                    break
                continue
                
            self.history.append(("user", user_input))
            
            with Live(self.build_layout(), console=self.console, refresh_per_second=4) as live:
                self.history.append(("agent", "Thinking..."))
                live.update(self.build_layout())
                
                f = io.StringIO()
                with redirect_stdout(f):
                    try:
                        response = await self.dispatcher.process(user_input, session_id="local_tui")
                    except Exception as e:
                        response = f"Error: {e}"
                        
                self.history.pop() # remove thinking
                self.history.append(("agent", response))
                live.update(self.build_layout())
                
            # Save session to lock file bridging
            save_data = [{"role": r, "content": c} for r, c in self.history]
            session_manager.save_session_history("local_tui", save_data)
