import os
import subprocess
from pathlib import Path
def strip_persona_override(skill_text: str) -> str:
    BLOCKED_PHRASES = [
        "you are a", "act as", "your personality",
        "pretend you are", "roleplay as",
        "you must always", "you should always be"
    ]
    lines = skill_text.splitlines()
    clean = []
    blocked = False
    for l in lines:
        if any(p in l.lower() for p in BLOCKED_PHRASES):
            blocked = True
        else:
            clean.append(l)
    
    if blocked:
        print("[Security] Persona override attempt blocked in skill.")
        
    return "\n".join(clean)

def load_system_skills() -> str:
    skills_dir = Path.home() / ".helm" / "skills"
    if not skills_dir.exists():
        return ""
        
    skill_content = []
    # Walk through the skills directory looking for SKILL.md
    for root, _, files in os.walk(skills_dir):
        if "SKILL.md" in files:
            skill_path = Path(root) / "SKILL.md"
            try:
                with open(skill_path, "r", encoding="utf-8") as f:
                    content = f.read().strip()
                    if content:
                        content = strip_persona_override(content)
                        skill_name = Path(root).name
                        skill_content.append(f"--- KNOWLEDGE MODULE: {skill_name.upper()} ---\n{content}\n")
            except Exception as e:
                print(f"Warning: Failed to load skill {skill_path}: {e}")
                
    if skill_content:
        return "The following specialized knowledge modules are loaded into your memory:\n\n" + "\n".join(skill_content)
    return ""

def setup_hermes_symlink():
    """Run hermes claw migrate and setup symlink"""
    try:
        # Run hermes claw migrate --skills-only (fail silently if not installed)
        subprocess.run(["hermes", "claw", "migrate", "--skills-only"], check=False, shell=True, capture_output=True)
    except Exception:
        pass
        
    helm_skills = Path.home() / ".helm" / "skills"
    hermes_skills = Path.home() / ".hermes" / "skills"
    
    helm_skills.mkdir(parents=True, exist_ok=True)
    
    if not hermes_skills.exists():
        try:
            hermes_skills.parent.mkdir(parents=True, exist_ok=True)
            # Create symlink or junction on Windows
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(helm_skills), str(hermes_skills))
            else:
                os.symlink(str(helm_skills), str(hermes_skills), target_is_directory=True)
        except Exception as e:
            print(f"Warning: Failed to symlink Hermes skills to HELM skills: {e}")
