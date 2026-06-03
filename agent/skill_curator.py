import os
import re
import time
from pathlib import Path
from datetime import datetime, timedelta
import asyncio
import helm

class SkillCurator:
    def __init__(self):
        self.skills_dir = Path.home() / ".helm" / "skills"
        self.auto_dir = self.skills_dir / "auto"
        self.auto_dir.mkdir(parents=True, exist_ok=True)

    def auto_create_skill(self, transcript: str, complex_tasks: list):
        """Creates a new skill based on extracted complex tasks."""
        if not complex_tasks:
            return
            
        for task in complex_tasks:
            prompt = (
                f"You solved the following complex task: '{task}'\n"
                f"Review the transcript and write a concise, reusable 'SKILL.md' document outlining the exact approach.\n"
                f"It must not contain persona overrides (e.g. 'you are a').\n"
                f"Transcript:\n{transcript}"
            )
            
            messages = [{"role": "system", "content": "You are a technical knowledge extractor. Output ONLY the raw Markdown content for the skill."}, 
                        {"role": "user", "content": prompt}]
            
            try:
                # Synchronous internally, but wrapped by asyncio.to_thread in memory_manager
                result = helm.call_openrouter(messages, 0.3, 1024)
                if "error" not in result:
                    skill_content = result.get("text", "").strip()
                    
                    # Clean markdown code block if present
                    if skill_content.startswith("```markdown"):
                        skill_content = skill_content[11:-3].strip()
                    elif skill_content.startswith("```"):
                        skill_content = skill_content[3:-3].strip()
                        
                    # Derive a filename
                    clean_name = re.sub(r'[^a-zA-Z0-9]', '_', task[:30]).lower().strip('_')
                    if not clean_name:
                        clean_name = f"auto_skill_{int(time.time())}"
                        
                    skill_dir = self.auto_dir / clean_name
                    skill_dir.mkdir(exist_ok=True)

                    skill_file = skill_dir / "SKILL.md"
                    with open(skill_file, "w", encoding="utf-8") as f:
                        f.write(f"<!-- source=helm_self confidence=0.7 last_used={datetime.now().date()} -->\n\n")
                        f.write(skill_content)

                    # ── Skill Vault: validate before activating ────────────
                    try:
                        from agent.skill_vault import skill_vault
                        result = skill_vault.validate_skill(skill_dir, source="helm_self")
                        if result["status"] == "approved":
                            print(f"[Curator] ✅ Auto-created + vaulted skill: {clean_name}")
                        elif result["status"] == "sandbox":
                            print(f"[Curator] ⚠ Skill '{clean_name}' sandboxed (risk={result['risk_score']})")
                        else:
                            print(f"[Curator] 🚫 Skill '{clean_name}' quarantined (risk={result['risk_score']})")
                    except Exception as vault_err:
                        print(f"[Curator] Vault error: {vault_err} — skill stored but not validated")
                        print(f"[Curator] Auto-created new skill: {clean_name}")
            except Exception as e:
                print(f"[Curator] Failed to create skill: {e}")

    def grade_skills(self):
        print("[Curator] Grading skills...")
        # Placeholder for complex grading logic
        # In a full implementation, we'd cross-reference tool logs with history.db

    def prune_unused_skills(self, days=30):
        print(f"[Curator] Pruning skills unused for {days} days...")
        cutoff = datetime.now() - timedelta(days=days)
        
        for root, dirs, files in os.walk(self.skills_dir):
            if "SKILL.md" in files:
                skill_path = Path(root) / "SKILL.md"
                content = skill_path.read_text(encoding="utf-8")
                
                # Check for last_used tag
                match = re.search(r'last_used=([\d-]+)', content)
                if match:
                    try:
                        last_used = datetime.strptime(match.group(1), "%Y-%m-%d")
                        if last_used < cutoff:
                            print(f"[Curator] Pruning unused skill: {skill_path.parent.name}")
                            skill_path.unlink()
                            if not any(skill_path.parent.iterdir()):
                                skill_path.parent.rmdir()
                    except ValueError:
                        pass

    def merge_duplicate_skills(self):
        print("[Curator] Merging duplicate skills...")
        # Placeholder: Iterate auto-skills, use LLM to detect overlaps, and merge content

    def evolve_failed_skills(self):
        print("[Curator] Evolving failed skills...")
        # Placeholder: Fetch history.db failure states and rewrite SKILL.md via LLM

    def run_weekly_cycle(self):
        print("=== Starting Weekly Skill Curator Cycle ===")
        self.grade_skills()
        self.prune_unused_skills()
        self.merge_duplicate_skills()
        self.evolve_failed_skills()
        print("=== Curator Cycle Complete ===")

skill_curator = SkillCurator()

if __name__ == "__main__":
    # Can be run manually or via cron
    skill_curator.run_weekly_cycle()
