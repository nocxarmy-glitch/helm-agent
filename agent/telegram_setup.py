import json
import urllib.request
import urllib.error
import subprocess
from pathlib import Path

def setup_telegram_commands(token: str, purpose: str):
    url = f"https://api.telegram.org/bot{token}/setMyCommands"
    commands = [
        {"command": "start", "description": "Greet user and initialize"},
        {"command": "new", "description": "Start new conversation session"},
        {"command": "season", "description": "Set conversation context/theme"},
        {"command": "setname", "description": "Change surface persona name"},
        {"command": "settemp", "description": "Adjust creativity (0.0-1.0)"},
        {"command": "skills", "description": "List available skills"},
        {"command": "status", "description": "Show agent status + model info"},
        {"command": "help", "description": "Full command list"}
    ]
    
    data = json.dumps({"commands": commands}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    
    try:
        urllib.request.urlopen(req)
        print("Telegram commands synced via BotFather API.")
    except urllib.error.URLError as e:
        print(f"Failed to sync Telegram commands: {e}")

    # Set description (purpose)
    desc_url = f"https://api.telegram.org/bot{token}/setMyDescription"
    desc_data = json.dumps({"description": purpose}).encode("utf-8")
    desc_req = urllib.request.Request(desc_url, data=desc_data, headers={"Content-Type": "application/json"})
    
    try:
        urllib.request.urlopen(desc_req)
        print("Telegram bot description synced.")
    except urllib.error.URLError as e:
        print(f"Failed to sync Telegram description: {e}")

def configure_helm_telegram(token: str, purpose: str):
    helm_dir = Path.home() / ".helm"
    helm_dir.mkdir(parents=True, exist_ok=True)
    
    config_path = helm_dir / "config.json"
    
    config = {}
    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
        except Exception:
            pass
            
    if "channels" not in config:
        config["channels"] = {}
    if "telegram" not in config["channels"]:
        config["channels"]["telegram"] = {}
        
    config["channels"]["telegram"]["token"] = token
    
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=4)
        
    try:
        import subprocess
        # Check if openclaw is installed first
        result = subprocess.run(["openclaw", "--version"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            subprocess.run(["openclaw", "channel", "add", "telegram", "--token", token], check=True, stderr=subprocess.DEVNULL)
            print("HELM Telegram channel linked to legacy OpenClaw.")
        else:
            print("HELM Telegram channel configured (legacy OpenClaw skipped).")
    except FileNotFoundError:
        print("HELM Telegram channel configured (legacy OpenClaw skipped).")
    except Exception as e:
        pass

    # Sync commands
    setup_telegram_commands(token, purpose)

def telegram_setup_flow(token: str, purpose: str):
    if not token:
        return
    configure_helm_telegram(token, purpose)
