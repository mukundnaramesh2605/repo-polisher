from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from pathlib import Path
from langchain.agents import create_agent
llm = ChatOllama(model="qwen2.5:7b-instruct", temperature=0)
SYSTEM = """
You polish portfolio repos for a Quality Engineer turned AI Engineer
first list files, then read the README and 2 to 4 key files
output three sections: README draft, 4 resume bullets, LinkedIn blurb under 80 words
use only facts from the repo, never invent metrics, write [ADD METRIC] if a number is missing
plain wording, no em dashes 
"""
@tool
def list_repo_files(path: str = ".") -> str:
    """List files and folders at a path in the repo."""
    if not Path(path).exists():
        return "Error: path not found"

    skip = {".git", ".venv", "__pycache__", "node_modules", ".gitignore", ".gitattributes"}
    names = []
    for item in Path(path).iterdir():
        if item.name in skip:
            continue
        names.append(item.name + "/" if item.is_dir() else item.name)

    if not names:
        return "(empty folder)"
    return "\n".join(names)

@tool
def read_file(path: str) -> str:
    """Read a file in the repo."""
    try:
        return Path(path).read_text(errors="ignore")
    except Exception as e:
        return f"Error reading file {path}: {e}"

#print(read_file.invoke({"path": "README.md"}))
#print(read_file.invoke({"path": "nope.txt"}))

agent = create_agent(model=llm, tools=[list_repo_files, read_file], system_prompt=SYSTEM)
result = agent.invoke({"messages": [{"role": "user", "content": "Polish the repo at ./temp"}]})
for m in result["messages"]:
    print(type(m).__name__, "|", getattr(m, "tool_calls", ""), "|", str(m.content)[:200])
    print("-" * 40)