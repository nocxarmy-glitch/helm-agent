# HELM AGENT

## PHASE 1: CORE RUNTIME

Phase 1 establishes the core runtime for the HELM Agent, acting as the primary interface to `helm.py` without modifying its internal brain logic or personas.

### Installation Steps
1. Ensure Python 3.10+ is installed on your system.
2. Clone this repository (or navigate to your working directory).
3. Install the required dependencies:
   ```bash
   pip install -r requirements.txt
   ```

### OpenRouter API Key Setup
The system securely manages your OpenRouter API key using machine-local symmetric encryption (Fernet). The key is never logged, exposed to UIs, or printed after setup.

On your first run, the agent will prompt you in the terminal ONLY:
`Enter your OpenRouter API key:`

Simply paste your key. It will be encrypted and stored in `config/settings.json`. If you move the project to another machine, the encryption will fail gracefully and prompt you to re-enter the key.

### How to Run
Start the core runtime with the following command:
```bash
python agent/runtime.py
```

## PHASE 2: TELEGRAM + SKILLS + MEMORY

Phase 2 introduces Telegram channel integration, a secure skills architecture, and an isolated agent memory system.

### Telegram Setup
To configure Telegram as the primary interface, run:
```bash
python agent/runtime.py --setup-telegram
```
You will be prompted to enter your Telegram Bot Token and a comma-separated list of whitelisted user IDs or usernames. The bot token is securely encrypted using machine-local symmetric encryption, just like the OpenRouter key. 

After setup, running `python agent/runtime.py` will launch the agent in Telegram mode. The bot will automatically ignore any messages from users or groups not in the whitelist. You can also explicitly ban users by adding them to the `blacklist` array in `config/settings.json`.

### Skills System
The agent supports a dynamic, plugin-based skills architecture:
- **Browser Skill**: Web searching (DuckDuckGo), URL fetching, crawling, and AI-powered page summarization.
- **Files Skill**: Secure local file read/write operations strictly sandboxed to the `storage/` directory.
- **Memory Skill**: Key-value agent memory operations.
- **Search Skill**: Unified federated search across web, files, and memory.

**Security**: All skills are disabled by default. You must explicitly enable them. Untrusted skills require manual approval before execution.

### Memory System
Agent memory is stored persistently in a local SQLite database (`storage/memory.db`) and separated strictly from chat conversation history. The Agent Memory is used for storing tasks, notes, preferences, skill states, and logs persistently across sessions.

## PHASE 3: AGENT CONTROL CENTER

Phase 3 introduces the HELM CC (Control Center), a secure, local web dashboard for managing the agent's state, skills, and settings.

### Starting the Dashboard
Run the following command to start the dashboard:
```bash
python dashboard/app.py
```
By default, the dashboard runs on `http://127.0.0.1:7860`. You can change the port by modifying `dashboard/app.py`.

### Security Implementation
The Control Center is designed to be management-only and strictly secure:
- **First-Run Authentication**: On the first visit, you will be prompted to set a master password. This password is hashed via bcrypt and stored in `settings.json`.
- **Session Protection**: All routes are protected by a session-based `login_required` decorator.
- **CSRF Tokens**: All configuration forms require CSRF token validation to prevent cross-site request forgery.
- **Rate Limiting**: To prevent brute force attacks, 5 failed login attempts will result in a 15-minute lockout based on IP address.
- **Secret Masking**: Any secrets (like Telegram bot tokens or OpenRouter API keys) are strictly masked in logs as `••••••••` + the last 4 characters. The dashboard NEVER returns your raw secrets.
- **Skill Authorizations**: For safety, enabling any skill flagged as untrusted requires explicit manual confirmation.

## PHASE 4: TUI & SKILL ECOSYSTEM

Phase 4 introduces the rich terminal interface, the dual persona wrapper, and the dynamic OpenClaw MCP skill bridge.

### How to Start TUI
The new interactive Terminal UI (TUI) is the primary local interface. Start it by running:
```bash
python agent/runtime.py
```
To run both the TUI locally and the Telegram bot in the background simultaneously:
```bash
python agent/runtime.py --telegram
```

### Slash Commands
Inside the TUI, you can manage the agent and skills dynamically using slash commands:
- `/help` - Print all commands with descriptions
- `/skills` - List all skills with status
- `/install <github_url>` - Install a ClawHub skill from GitHub. Example: `/install https://github.com/user/repo`
- `/enable <name>` - Enable a skill. Example: `/enable browser`
- `/disable <name>` - Disable a skill. Example: `/disable search`
- `/persona` - Show or change current persona settings
- `/default` - Reset persona to default (DEVIL GPT AI)
- `/sysinfo` - Print full Linux system info from the host telemetry
- `/clear` - Clear chat history from display
- `/exit` - Clean shutdown

### Installing a ClawHub Skill
You can install external MCP skills seamlessly inside the TUI:
```
▶ /install https://github.com/user/awesome-mcp-skill
```
The agent will automatically clone the repository to `skills/community/`, detect the project type (Node.js/Python), install dependencies (`npm`/`pip`), and register the skill in `registry.json`. You must then `/enable` the skill to activate its tools.

### Persona Configuration
The agent supports a Dual Persona wrapper. By default, its core unchangeable persona is **DEVIL GPT AI**. However, you can configure a Surface Name to interact with it day-to-day.
To set or change your persona:
```
▶ /persona
```
You will be prompted to type a new surface name. If you want to revert back to the core persona, simply type `clear` when prompted, or use the `/default` slash command.