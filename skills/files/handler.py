import os
from pathlib import Path

# Adjust path context
root_dir = Path(__file__).resolve().parent.parent.parent
STORAGE_DIR = root_dir / "storage"

def _is_safe_path(path: str) -> bool:
    try:
        requested_path = Path(STORAGE_DIR / path).resolve()
        return STORAGE_DIR.resolve() in requested_path.parents or requested_path == STORAGE_DIR.resolve()
    except Exception:
        return False

def read_file(path: str) -> str:
    if not _is_safe_path(path):
        return f"Error: Access denied. Path traversal blocked for {path}"
    
    target = STORAGE_DIR / path
    if not target.exists():
        return f"Error: File {path} does not exist."
    if not target.is_file():
        return f"Error: {path} is not a file."
        
    try:
        with open(target, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return f"Error reading {path}: {e}"

def write_file(path: str, content: str) -> str:
    if not _is_safe_path(path):
        return f"Error: Access denied. Path traversal blocked for {path}"
    
    target = STORAGE_DIR / path
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Successfully wrote to {path}"
    except Exception as e:
        return f"Error writing to {path}: {e}"

def list_directory(path: str) -> str:
    if not _is_safe_path(path):
        return f"Error: Access denied. Path traversal blocked for {path}"
    
    target = STORAGE_DIR / path
    if not target.exists():
        return f"Error: Directory {path} does not exist."
    if not target.is_dir():
        return f"Error: {path} is not a directory."
        
    try:
        items = os.listdir(target)
        if not items:
            return "Directory is empty."
        return "\n".join(items)
    except Exception as e:
        return f"Error listing {path}: {e}"

def delete_file(path: str) -> str:
    if not _is_safe_path(path):
        return f"Error: Access denied. Path traversal blocked for {path}"
    
    target = STORAGE_DIR / path
    if not target.exists():
        return f"Error: {path} does not exist."
        
    try:
        if target.is_file():
            target.unlink()
            return f"Successfully deleted file {path}"
        elif target.is_dir():
            target.rmdir()
            return f"Successfully deleted directory {path}"
    except Exception as e:
        return f"Error deleting {path}: {e}"

def search_in_files(query: str, directory: str = ".") -> str:
    if not _is_safe_path(directory):
        return f"Error: Access denied. Path traversal blocked for {directory}"
    
    target_dir = STORAGE_DIR / directory
    if not target_dir.exists() or not target_dir.is_dir():
        return f"Error: Directory {directory} does not exist."
        
    results = []
    try:
        for root, _, files in os.walk(target_dir):
            for file in files:
                file_path = Path(root) / file
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        for line_num, line in enumerate(f, 1):
                            if query in line:
                                rel_path = file_path.relative_to(STORAGE_DIR)
                                results.append(f"{rel_path}:{line_num}: {line.strip()}")
                except UnicodeDecodeError:
                    continue # skip binary files
                except Exception:
                    continue
                    
        if not results:
            return f"No matches found for '{query}'"
        return "\n".join(results[:50]) # limit output
    except Exception as e:
        return f"Error searching files: {e}"
