import json
import subprocess
import os
import asyncio
from pathlib import Path
from contextlib import AsyncExitStack
from mcp.client.stdio import stdio_client, StdioServerParameters
from mcp.client.session import ClientSession

root_dir = Path(__file__).resolve().parent.parent

class MCPSessionWrapper:
    def __init__(self, session: ClientSession, stack: AsyncExitStack):
        self.session = session
        self.stack = stack

    async def close(self):
        await self.stack.aclose()

class MCPSkillBridge:
    def __init__(self):
        self._tool_cache = {}

    async def start_skill(self, skill_name: str) -> MCPSessionWrapper:
        skill_dir = root_dir / "skills" / "community" / skill_name
        skill_json_path = skill_dir / "skill.json"
        
        with open(skill_json_path, "r", encoding="utf-8") as f:
            metadata = json.load(f)
            
        entry_file = metadata.get("entry")
        if not entry_file:
            raise ValueError(f"No 'entry' found in {skill_name}'s skill.json")
            
        entry_path = str(skill_dir / entry_file)
        
        has_package_json = (skill_dir / "package.json").exists()
        has_requirements = (skill_dir / "requirements.txt").exists()
        
        if has_package_json:
            command = "node"
        elif has_requirements or entry_file.endswith(".py"):
            command = "python"
        else:
            command = "python" if entry_file.endswith(".py") else "node"
            
        server_params = StdioServerParameters(
            command=command,
            args=[entry_path],
            env=os.environ.copy()
        )
        
        stack = AsyncExitStack()
        try:
            read, write = await stack.enter_async_context(stdio_client(server_params))
            session = await stack.enter_async_context(ClientSession(read, write))
            await session.initialize()
            return MCPSessionWrapper(session, stack)
        except Exception as e:
            await stack.aclose()
            raise e

    async def list_tools(self, skill_name: str) -> list[dict]:
        wrapper = await self.start_skill(skill_name)
        try:
            tools_response = await wrapper.session.list_tools()
            tools = []
            for t in tools_response.tools:
                tools.append({
                    "name": t.name,
                    "description": t.description or ""
                })
            return tools
        finally:
            await wrapper.close()

    async def call_tool(self, skill_name: str, tool_name: str, arguments: dict) -> str:
        wrapper = await self.start_skill(skill_name)
        try:
            result = await wrapper.session.call_tool(tool_name, arguments)
            output = []
            for content in result.content:
                if content.type == "text":
                    output.append(content.text)
            if not output:
                if result.isError:
                    return f"Error: {result}"
                return "Tool executed but returned no text."
            return "\n".join(output)
        finally:
            await wrapper.close()

    async def build_context_injection(self, enabled_skills: list) -> str:
        lines = ["Available tools:"]
        for skill_name in enabled_skills:
            try:
                # Browser is handled differently but we can check if it's browser
                # Wait, the prompt says "For each enabled skill, list its tools with descriptions"
                # Browser is builtin, so it might not have descriptions in MCP.
                if skill_name == "browser":
                    # Hardcode browser descriptions to keep it simple since it's builtin
                    lines.append(f"- browser.fetch_url: Fetches a URL and returns text")
                    lines.append(f"- browser.summarize_url: Fetches and summarizes a URL")
                    lines.append(f"- browser.search_web: Searches the web and returns results")
                    lines.append(f"- browser.screenshot_url: Takes a screenshot of a URL")
                    continue
                
                # Caching list_tools to avoid booting MCP server repeatedly per message
                if skill_name not in self._tool_cache:
                    tools = await self.list_tools(skill_name)
                    self._tool_cache[skill_name] = tools
                else:
                    tools = self._tool_cache[skill_name]
                    
                for tool in tools:
                    lines.append(f"- {skill_name}.{tool['name']}: {tool['description']}")
            except Exception as e:
                lines.append(f"- Error loading tools for {skill_name}: {e}")
                
        if len(lines) == 1:
            return "" # No tools
        return "\n".join(lines) + "\n\nIf you want to use a tool, specify the tool name and arguments clearly."

class SkillInstaller:
    async def install_from_github(self, github_url: str) -> bool:
        repo_name = github_url.rstrip('/').split('/')[-1]
        if repo_name.endswith('.git'):
            repo_name = repo_name[:-4]
            
        skill_dir = root_dir / "skills" / "community" / repo_name
        
        if not skill_dir.exists():
            subprocess.run(["git", "clone", github_url, str(skill_dir)], check=True)
            
        has_package_json = (skill_dir / "package.json").exists()
        has_requirements = (skill_dir / "requirements.txt").exists()
        
        if has_package_json:
            subprocess.run(["npm", "install"], cwd=str(skill_dir), check=True)
        if has_requirements:
            subprocess.run(["pip", "install", "-r", "requirements.txt"], cwd=str(skill_dir), check=True)
            
        skill_json_path = skill_dir / "skill.json"
        
        if not skill_json_path.exists():
            entry = self.detect_entry_point(skill_dir)
            metadata = {
                "name": repo_name,
                "enabled": False,
                "trusted": False,
                "version": "unknown",
                "github_url": github_url,
                "entry": entry
            }
            with open(skill_json_path, "w", encoding="utf-8") as f:
                json.dump(metadata, f, indent=4)
                
        registry_path = root_dir / "skills" / "registry.json"
        try:
            with open(registry_path, "r", encoding="utf-8") as f:
                registry = json.load(f)
        except Exception:
            registry = {}
            
        registry[repo_name] = {"github_url": github_url, "path": f"community/{repo_name}"}
        with open(registry_path, "w", encoding="utf-8") as f:
            json.dump(registry, f, indent=4)
            
        return True

    def detect_entry_point(self, skill_dir: Path) -> str:
        skill_json = skill_dir / "skill.json"
        if skill_json.exists():
            with open(skill_json, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "entry" in data:
                    return data["entry"]
                    
        for node_file in ["index.js", "main.js", "server.js"]:
            if (skill_dir / node_file).exists():
                return node_file
                
        for py_file in ["server.py", "main.py", "__main__.py"]:
            if (skill_dir / py_file).exists():
                return py_file
                
        raise ValueError("Could not detect entry point for skill")

mcp_bridge = MCPSkillBridge()
installer = SkillInstaller()
