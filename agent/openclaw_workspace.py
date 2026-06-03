import json
from pathlib import Path
import os

def create_openclaw_workspace(surface_name: str):
    workspace_dir = Path.home() / ".openclaw" / "workspaces" / "helm"
    workspace_dir.mkdir(parents=True, exist_ok=True)
    
    workspace_json_path = workspace_dir / "workspace.json"
    
    # Path to our local HELM skills community directory
    helm_skills_dir = Path(__file__).resolve().parent.parent / "skills" / "community"
    
    workspace_data = {
        "agent_name": surface_name,
        "model": "deepseek-chat",
        "skills_directory": str(helm_skills_dir)
    }
    
    with open(workspace_json_path, "w", encoding="utf-8") as f:
        json.dump(workspace_data, f, indent=4)
        
    print(f"OpenClaw workspace 'helm' initialized for persona: {surface_name}")
