# HELM AGENT

**The most advanced local AI agent runtime.**

HELM is a highly sophisticated, vision-enabled autonomous AI agent built to manage, orchestrate, and execute complex workflows entirely on your local machine. Leveraging a powerful Multi-Agent Council, real-time memory management, and deep visual intelligence, HELM acts as a complete, context-aware digital brain capable of handling everything from rapid code analysis to multi-lingual document translation natively via Telegram or the built-in TUI.

![Python Version](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Status](https://img.shields.io/badge/status-Active-success)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-lightgrey)

---

## ✨ Features

- **Autonomous Agent Runtime:** Uninterrupted, asynchronous background execution driven by the core dispatcher.
- **Telegram Integration:** Interact with HELM from anywhere. Send messages, commands, and images directly from your phone.
- **OpenRouter Support:** Natively integrates with `gpt-4o`, `claude-3`, and open-source models via OpenRouter.
- **Vision Intelligence:** Multimodal support capable of understanding charts, documents, and screenshots instantly.
- **OCR:** Extracts raw text, cleans formatting, and summarizes content instantly.
- **Screenshot Analysis:** Automatically detects Web UI, Mobile UI, terminals, and software configuration screens.
- **Memory System:** Long-term vector persistence, context compression, and automatic state summarization.
- **Knowledge Forge:** Dynamically organizes and retrieves specialized domain context.
- **Mission Planner:** Autonomously breaks down complex goals into executable steps.
- **Guardian Layer:** Real-time safety filters preventing catastrophic operations or PII extraction.
- **Multi-Agent Council:** Dynamically assigns specialized sub-agents to solve complex problems asynchronously.
- **Skill System:** Extensible tool framework supporting plugins, file operations, web browsing, and code execution.
- **Emotion Engine:** Adapts HELM's responses based on user sentiment, tone, and historical interaction.
- **Context Compression:** Keeps token usage low while retaining critical conversational context over long periods.
- **Audit Trail:** Logs every token, action, and decision for full cost and security transparency.

---

## 🚀 Quick Start

Get HELM running in under two minutes:

```bash
git clone https://github.com/your-username/helm-agent.git
cd helm-agent
pip install -r requirements.txt
python agent/runtime.py
```

---

## ⚙️ Configuration

HELM uses OpenRouter to access world-class models without tying you to a single provider. 

**OpenRouter API Key**
1. Get your free API key from [openrouter.ai/keys](https://openrouter.ai/keys).
2. During your **first launch**, HELM will automatically ask you to input your API key in the terminal.
3. The key is securely encrypted using machine-specific cryptographic signatures and stored locally in your `config` directory. You will never need to enter it again.

---

## 📱 Telegram Setup

You can control HELM remotely and seamlessly using Telegram.

1. **Create Bot:** Message [@BotFather](https://t.me/botfather) on Telegram and use `/newbot` to create a new bot.
2. **Get Token:** Copy the HTTP API Token provided by BotFather.
3. **Configure HELM:** Run `python agent/runtime.py --setup-telegram` (or via the TUI menu) to securely save your token and whitelist your personal Telegram ID.
4. **Launch Integration:** Start the agent with the Telegram flag enabled, and HELM will instantly process all messages and images sent to the bot.

---

## 👁️ Vision Capabilities

HELM features a dedicated Vision Engine (`vision/`) that understands visual context natively. Just send an image to HELM via Telegram, and it will immediately analyze it without requiring any extra commands.

- **Read Screenshots:** HELM identifies the UI layout, spots bugs, and suggests immediate improvements.
- **Read Code Images:** Send a picture of a syntax error or IDE window; HELM extracts the code and suggests fixes.
- **Analyze Errors:** Point HELM at a traceback and it will diagnose the root cause.
- **OCR:** HELM can seamlessly read signs, receipts, invoices, and whiteboards.
- **Translate Text:** Automatically detects foreign text across multiple languages (Hindi, Bengali, Chinese, Japanese, Korean, Arabic) and returns a clean English translation.

---

## 🏗️ Project Architecture

```text
helm-agent/
├── agent/       # Core brain logic, dispatcher, emotion engine, and agent lifecycle
├── config/      # Encrypted settings, user preferences, and OpenRouter keys
├── skills/      # Tool registry (Browser, File Management, Vision, and Community plugins)
├── storage/     # Local database, audit trails, memory vectors, and session history
└── vision/      # Standalone Vision Engine (OCR, screenshot, and document analyzers)
```

- **`agent/`**: The central nervous system. Contains the runtime, memory manager, mission planner, and persona engine.
- **`config/`**: Where encrypted API keys and behavioral whitelists are persisted.
- **`skills/`**: The extensible capability layer. Drop new Python scripts here to give HELM new abilities.
- **`storage/`**: The brain's hippocampus. Holds SQLite databases, vector embeddings, and audit logs.
- **`vision/`**: The visual cortex. Contains the API bridges to multimodal LLMs for interpreting images.

---

## 📸 Screenshots

| Dashboard | Telegram Integration |
| :---: | :---: |
| ![Dashboard](docs/images/dashboard.png) | ![Telegram](docs/images/telegram.png) |
| **Vision Intelligence** | **TUI Interface** |
| ![Vision](docs/images/vision.png) | ![TUI](docs/images/tui.png) |

---

## 🛠️ Troubleshooting

- **API Key Errors:** If you typed your OpenRouter API key incorrectly, delete `config/settings.json` and restart the agent to trigger the setup prompt again.
- **Missing Dependencies:** Ensure you ran `pip install -r requirements.txt`. If you encounter missing module errors for `cryptography` or `pillow`, install them manually: `pip install cryptography pillow`.
- **Telegram Connection Issues:** Verify that your Telegram user ID is explicitly listed in the `whitelist` inside `config/settings.json`. HELM ignores messages from unauthorized users for safety.
- **Permission Issues:** If HELM fails to execute skills or create directories, ensure you are running the terminal as an Administrator (Windows) or have correct folder ownership (Linux/macOS).

---

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.