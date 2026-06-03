import os
import re
import requests
from pathlib import Path
import sys

root_dir = Path(__file__).resolve().parent.parent.parent
if str(root_dir) not in sys.path:
    sys.path.append(str(root_dir))

import helm

BROWSER_CACHE = root_dir / "storage" / "browser_cache"

def fetch_url(url: str) -> str:
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        text = resp.text
        # Basic tag stripping
        clean = re.sub(r'<[^>]+>', ' ', text)
        clean = re.sub(r'\s+', ' ', clean).strip()
        return clean[:10000]
    except Exception:
        return f"Failed to fetch content from {url}."

def summarize_page(url: str) -> str:
    content = fetch_url(url)
    if content.startswith("Error"):
        return content
    
    messages = [
        {"role": "system", "content": "Summarize the following web content comprehensively."},
        {"role": "user", "content": content}
    ]
    result = helm.call_openrouter(messages, 0.3, 1024)
    if "error" in result:
        return f"Summary error: {result['error']}"
    return result.get("text", "")

def search_web(query: str) -> str:
    try:
        url = "https://lite.duckduckgo.com/lite/"
        data = {"q": query}
        resp = requests.post(url, data=data, timeout=10)
        resp.raise_for_status()
        
        # Simple extraction for duckduckgo lite
        links = re.findall(r'<a class="result-url" href="([^"]+)">', resp.text)
        
        results = []
        for i in range(min(5, len(links))):
            results.append(f"{i+1}. {links[i]}")
        
        if not results:
            return "No results found."
        return "\n".join(results)
    except Exception:
        return "Failed to execute web search."

def follow_links(url: str, depth: int = 1) -> str:
    if int(depth) > 1:
        return "Max depth of 1 supported currently to prevent loops."
    
    try:
        resp = requests.get(url, timeout=10)
        resp.raise_for_status()
        links = re.findall(r'href="([^"]+)"', resp.text)
        unique = list(set(links))
        return "\n".join(unique[:10])
    except Exception:
        return f"Failed to extract links from {url}."

def save_findings(content: str, filename: str) -> str:
    try:
        BROWSER_CACHE.mkdir(parents=True, exist_ok=True)
        safe_name = os.path.basename(filename)
        path = BROWSER_CACHE / safe_name
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return f"Saved findings to {path}"
    except Exception:
        return f"Failed to save findings to cache."
