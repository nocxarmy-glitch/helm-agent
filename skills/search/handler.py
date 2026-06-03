import sys
from pathlib import Path

# Adjust path context
root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

from agent.memory import memory
from skills.browser.handler import search_web
from skills.files.handler import search_in_files

def search_all(query: str) -> str:
    """Searches memory, files, and the web for the given query."""
    results = []
    
    # 1. Search Memory
    mem_results = memory.search(query)
    if mem_results:
        results.append("=== MEMORY RESULTS ===")
        for r in mem_results:
            results.append(f"[{r['category']}] {r['key']}: {r['value']}")
    
    # 2. Search Files
    file_results = search_in_files(query)
    if file_results and not file_results.startswith("Error"):
        results.append("=== FILE RESULTS ===")
        results.append(file_results)
        
    # 3. Search Web
    web_results = search_web(query)
    if web_results and not web_results.startswith("Error"):
        results.append("=== WEB RESULTS ===")
        results.append(web_results)
        
    if not results:
        return f"No results found for '{query}' anywhere."
        
    return "\n".join(results)
