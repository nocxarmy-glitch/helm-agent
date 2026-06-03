"""
HELM Mission Planner — Feature 5
Enables long-running multi-stage goals with checkpoints.
Missions persist across sessions and resume automatically.

Storage: ~/.helm/missions/{mission_id}/
  mission.yaml   — goal, stages, status
  stage_N.log    — execution trace per stage
  checkpoint.json — last known good state
  artifacts/      — files produced per stage
"""

import json
import uuid
import time
import datetime
from pathlib import Path
from typing import Optional

# PyYAML optional — fall back to JSON
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

MISSIONS_DIR = Path.home() / ".helm" / "missions"

MISSION_TRIGGER_KEYWORDS = [
    "build me", "create a", "set up", "deploy", "migrate",
    "implement", "design and", "make a complete", "build and",
    "research and", "plan and", "develop a", "configure a",
    "install and", "over the next", "step by step",
]

STAGE_STATUSES = ("pending", "in_progress", "complete", "failed", "skipped")


def _now_iso() -> str:
    return datetime.datetime.utcnow().isoformat() + "Z"


def _gen_id() -> str:
    return f"m_{uuid.uuid4().hex[:8]}"


class Mission:
    """Represents one multi-stage goal."""

    def __init__(self, mission_id: str, data: dict, base_dir: Path):
        self.id       = mission_id
        self.data     = data
        self.base_dir = base_dir

    @property
    def goal(self) -> str:
        return self.data.get("goal", "")

    @property
    def stages(self) -> list:
        return self.data.get("stages", [])

    @property
    def status(self) -> str:
        return self.data.get("status", "active")

    def current_stage_index(self) -> Optional[int]:
        for i, stage in enumerate(self.stages):
            if stage.get("status") in ("pending", "in_progress"):
                return i
        return None

    def current_stage(self) -> Optional[dict]:
        idx = self.current_stage_index()
        return self.stages[idx] if idx is not None else None

    def is_complete(self) -> bool:
        return all(s.get("status") in ("complete", "skipped") for s in self.stages)

    def advance_stage(self, result: str = ""):
        idx = self.current_stage_index()
        if idx is None:
            return
        self.stages[idx]["status"]   = "complete"
        self.stages[idx]["result"]   = result
        self.stages[idx]["finished"] = _now_iso()

        # Start next stage
        if idx + 1 < len(self.stages):
            self.stages[idx + 1]["status"]  = "in_progress"
            self.stages[idx + 1]["started"] = _now_iso()

        if self.is_complete():
            self.data["status"]   = "complete"
            self.data["finished"] = _now_iso()

    def fail_stage(self, reason: str = ""):
        idx = self.current_stage_index()
        if idx is None:
            return
        self.stages[idx]["status"] = "failed"
        self.stages[idx]["reason"] = reason
        self.data["status"]        = "stalled"

    def progress_text(self) -> str:
        done  = sum(1 for s in self.stages if s.get("status") == "complete")
        total = len(self.stages)
        current = self.current_stage()
        current_name = current.get("name", "done") if current else "done"
        return f"{done}/{total} stages complete — current: {current_name}"

    def save(self):
        self.base_dir.mkdir(parents=True, exist_ok=True)
        if HAS_YAML:
            with open(self.base_dir / "mission.yaml", "w", encoding="utf-8") as f:
                yaml.dump(self.data, f, default_flow_style=False, allow_unicode=True)
        else:
            with open(self.base_dir / "mission.json", "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)

    def log_stage(self, text: str):
        idx = self.current_stage_index()
        if idx is None:
            return
        log_file = self.base_dir / f"stage_{idx + 1}.log"
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(f"[{_now_iso()}] {text}\n")

    def write_checkpoint(self, state: dict):
        with open(self.base_dir / "checkpoint.json", "w", encoding="utf-8") as f:
            json.dump({"timestamp": _now_iso(), "state": state}, f, indent=2)

    def context_injection(self) -> str:
        current = self.current_stage()
        if not current:
            return f"[MISSION COMPLETE: {self.goal}]"
        progress = self.progress_text()
        return (
            f"[ACTIVE MISSION]\n"
            f"Goal: {self.goal}\n"
            f"Progress: {progress}\n"
            f"Current stage: {current.get('name', 'unknown')}\n"
            f"Mission ID: {self.id}\n"
            f"[Focus on the current stage. Narrate each action.]\n"
        )


class MissionPlanner:

    def __init__(self):
        MISSIONS_DIR.mkdir(parents=True, exist_ok=True)
        self._active: Optional[Mission] = None
        self._load_active()

    # ── Detection ────────────────────────────────────────────────────

    def is_mission_request(self, message: str) -> bool:
        msg_lower = message.lower()
        return (
            any(kw in msg_lower for kw in MISSION_TRIGGER_KEYWORDS)
            and len(message.split()) > 10
        )

    # ── Create ────────────────────────────────────────────────────────

    def create_from_message(self, message: str) -> Mission:
        """Ask LLM to decompose the message into stages, create and persist mission."""
        mission_id = _gen_id()
        base_dir   = MISSIONS_DIR / mission_id

        # Try LLM decomposition
        stages = self._decompose_with_llm(message)
        if not stages:
            # Fallback: single-stage mission
            stages = [{"id": 1, "name": "Complete task", "status": "in_progress", "started": _now_iso()}]

        data = {
            "mission_id": mission_id,
            "goal":       message[:500],
            "created":    _now_iso(),
            "status":     "active",
            "stages":     stages,
        }
        mission = Mission(mission_id, data, base_dir)
        mission.save()
        self._active = mission
        self._save_active_id(mission_id)
        print(f"[Mission] Created '{mission_id}': {len(stages)} stages")
        return mission

    def _decompose_with_llm(self, message: str) -> list:
        try:
            import helm
            prompt = (
                "Decompose this goal into 3–7 concrete sequential stages for an AI agent. "
                "Return JSON only: [{\"id\":1,\"name\":\"...\",\"status\":\"pending\"},...]\n"
                f"The first stage should have status 'in_progress'.\n\nGOAL: {message}"
            )
            result = helm.call_openrouter(
                [{"role": "system", "content": "Return JSON array only."},
                 {"role": "user",   "content": prompt}],
                0.2, 512
            )
            if "error" in result:
                return []
            text = result.get("text", "").strip()
            text = text.split("```json")[-1].split("```")[0].strip() if "```" in text else text
            stages = json.loads(text)
            # Ensure first stage is in_progress
            if stages:
                stages[0]["status"]  = "in_progress"
                stages[0]["started"] = _now_iso()
                for s in stages[1:]:
                    s["status"] = "pending"
            return stages
        except Exception:
            return []

    # ── Active mission management ─────────────────────────────────────

    def _active_id_file(self) -> Path:
        return MISSIONS_DIR / "active_mission.txt"

    def _save_active_id(self, mission_id: str):
        self._active_id_file().write_text(mission_id, encoding="utf-8")

    def _load_active(self):
        aid_file = self._active_id_file()
        if not aid_file.exists():
            return
        mission_id = aid_file.read_text().strip()
        if not mission_id:
            return
        self._active = self._load_mission(mission_id)
        if self._active and self._active.is_complete():
            self._active = None
            aid_file.unlink(missing_ok=True)

    def _load_mission(self, mission_id: str) -> Optional[Mission]:
        base = MISSIONS_DIR / mission_id
        for fname in ("mission.yaml", "mission.json"):
            fp = base / fname
            if fp.exists():
                try:
                    with open(fp, "r", encoding="utf-8") as f:
                        if fp.suffix == ".yaml" and HAS_YAML:
                            data = yaml.safe_load(f)
                        else:
                            data = json.load(f)
                    return Mission(mission_id, data, base)
                except Exception:
                    pass
        return None

    # ── Public API ────────────────────────────────────────────────────

    def get_active(self) -> Optional[Mission]:
        return self._active

    def has_active(self) -> bool:
        return self._active is not None and not self._active.is_complete()

    def advance(self, result: str = ""):
        if self._active:
            self._active.advance_stage(result)
            self._active.save()
            if self._active.is_complete():
                print(f"[Mission] '{self._active.id}' complete! ✅")
                self._active_id_file().unlink(missing_ok=True)

    def fail_current(self, reason: str = ""):
        if self._active:
            self._active.fail_stage(reason)
            self._active.save()

    def cancel(self):
        if self._active:
            self._active.data["status"] = "cancelled"
            self._active.save()
            self._active = None
            self._active_id_file().unlink(missing_ok=True)

    def list_missions(self) -> list:
        missions = []
        for d in MISSIONS_DIR.iterdir():
            if d.is_dir():
                m = self._load_mission(d.name)
                if m:
                    missions.append({
                        "id":       m.id,
                        "goal":     m.goal[:80],
                        "status":   m.status,
                        "progress": m.progress_text(),
                    })
        return missions

    def telegram_update(self) -> str:
        if not self._active:
            return ""
        m = self._active
        return (
            f"📋 Mission Update\n"
            f"Goal: {m.goal[:100]}\n"
            f"Progress: {m.progress_text()}\n"
            f"Status: {m.status}"
        )


# Singleton
mission_planner = MissionPlanner()
