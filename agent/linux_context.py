import os
import platform
import subprocess
from pathlib import Path

class LinuxContext:

    def get_system_info(self) -> dict:
        return {
            "os": platform.system(),
            "distro": self._get_distro_name(),
            "kernel": platform.release(),
            "architecture": platform.machine(),
            "hostname": platform.node(),
            "username": os.environ.get("USER", os.environ.get("USERNAME", "unknown")),
            "home": str(Path.home()),
            "shell": os.environ.get("SHELL", os.environ.get("COMSPEC", "unknown")),
            "cwd": os.getcwd(),
            "python_version": platform.python_version(),
        }

    def _get_distro_name(self) -> str:
        # If it's not linux, just return OS name
        if platform.system() != "Linux":
            return platform.system()
            
        try:
            result = subprocess.run(
                ["lsb_release", "-d", "-s"],
                capture_output=True, text=True, timeout=3
            )
            val = result.stdout.strip()
            if val:
                return val
        except Exception:
            try:
                with open("/etc/os-release") as f:
                    for line in f:
                        if line.startswith("PRETTY_NAME="):
                            return line.split("=")[1].strip().strip('"')
            except Exception:
                return "Linux"
        return "Linux"

    def build_context_string(self) -> str:
        info = self.get_system_info()
        return (
            f"[System: Running on {info['distro']}, "
            f"kernel {info['kernel']}, {info['architecture']}. "
            f"User: {info['username']}@{info['hostname']}. "
            f"Shell: {info['shell']}. "
            f"Python {info['python_version']}.]"
        )

    def get_display_info(self) -> dict:
        info = self.get_system_info()
        return {
            "distro": info["distro"],
            "user_at_host": f"{info['username']}@{info['hostname']}",
            "arch": info["architecture"],
        }
