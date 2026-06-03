import os
import json
from pathlib import Path
from contextlib import contextmanager

try:
    import msvcrt
    HAS_MSVCRT = True
except ImportError:
    HAS_MSVCRT = False
    import fcntl

class SessionManager:
    def __init__(self):
        self.base_dir = Path.home() / ".helm"
        self.config_path = self.base_dir / "config.json"
        self.sessions_dir = self.base_dir / "sessions"
        self.skills_dir = self.base_dir / "skills"
        self.memory_dir = self.base_dir / "memory"
        
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.skills_dir.mkdir(parents=True, exist_ok=True)
        self.memory_dir.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def _lock_file(self, filepath: Path, mode="r+"):
        """Cross-platform file locking"""
        if not filepath.exists() and "r" in mode:
            # If reading and file doesn't exist, we fallback
            yield None
            return

        # Ensure directory exists
        filepath.parent.mkdir(parents=True, exist_ok=True)

        if not filepath.exists() and "w" in mode:
            filepath.touch()

        f = open(filepath, mode, encoding="utf-8")
        try:
            if HAS_MSVCRT:
                # Lock the first byte
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_EX)
                
            yield f
            
        finally:
            if HAS_MSVCRT:
                f.seek(0)
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass
            else:
                fcntl.flock(f, fcntl.LOCK_UN)
            f.close()

    def get_config(self) -> dict:
        with self._lock_file(self.config_path, "r") as f:
            if f is None:
                return {}
            try:
                return json.load(f)
            except Exception:
                return {}

    def save_config(self, config_data: dict):
        with self._lock_file(self.config_path, "w") as f:
            json.dump(config_data, f, indent=4)

    def load_session_history(self, session_id: str) -> list:
        session_file = self.sessions_dir / f"{session_id}.json"
        with self._lock_file(session_file, "r") as f:
            if f is None:
                return []
            try:
                return json.load(f)
            except Exception:
                return []

    def save_session_history(self, session_id: str, history: list):
        session_file = self.sessions_dir / f"{session_id}.json"
        with self._lock_file(session_file, "w") as f:
            json.dump(history, f, indent=4)

    def clear_session(self, session_id: str):
        self.save_session_history(session_id, [])

# Singleton instance
session_manager = SessionManager()
