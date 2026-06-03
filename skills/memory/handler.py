import sys
from pathlib import Path

# Adjust path context
root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from agent.memory import memory

def save_memory(category: str, key: str, value: str) -> str:
    valid_categories = ["task", "note", "preference", "skill_state", "log"]
    if category not in valid_categories:
        return f"Error: Invalid category. Must be one of {valid_categories}"
    try:
        memory.save(category, key, value)
        return f"Successfully saved to memory [{category}] {key}"
    except Exception:
        return "Failed to save to short-term memory."

def get_memory(category: str, key: str) -> str:
    try:
        val = memory.get(category, key)
        if val is None:
            return f"No memory found for [{category}] {key}"
        return val
    except Exception:
        return "Failed to retrieve from short-term memory."

def list_memory(category: str) -> str:
    try:
        items = memory.list(category)
        if not items:
            return f"No items found in category {category}"
        return "\n".join([f"- {item['key']}: {item['value']}" for item in items])
    except Exception as e:
        return f"Error listing memory: {e}"

def delete_memory(category: str, key: str) -> str:
    try:
        memory.delete(category, key)
        return f"Successfully deleted [{category}] {key}"
    except Exception as e:
        return f"Error deleting memory: {e}"

def search_memory(query: str) -> str:
    try:
        results = memory.search(query)
        if not results:
            return f"No results found for '{query}'"
        return "\n".join([f"[{r['category']}] {r['key']}: {r['value']}" for r in results])
    except Exception as e:
        return f"Error searching memory: {e}"
