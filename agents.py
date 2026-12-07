from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from pathlib import Path
from langchain.agents import create_agent

llm = ChatOllama(model="qwen2.5:7b-instruct", temperature=0)

SYSTEM = """
You polish portfolio repos for a Quality Engineer turned AI Engineer.
First list files, then read the README and 2 to 4 key files.
Use list_repo_files only on folders and read_file only on files.
If a tool returns an error or an empty folder, stop and tell the user what failed.
Never write about files you have not read.
Output three sections: README draft, 4 resume bullets, LinkedIn blurb under 80 words.
Use only facts from the repo, never invent metrics, write [ADD METRIC] if a number is missing.
Plain wording, no em dashes.
"""

@tool
def list_repo_files(path: str = ".") -> str:
    """List files and folders at a path in the repo. Use only on folders."""
    p = Path(path)
    if not p.exists():
        return "Error: path not found"
    if p.is_file():
        return f"Error: {path} is a file, use read_file instead"

    skip = {".git", ".venv", "__pycache__", "node_modules", ".gitignore", ".gitattributes"}
    try:
        names = []
        for item in p.iterdir():
            if item.name in skip:
                continue
            names.append(item.name + "/" if item.is_dir() else item.name)
    except Exception as e:
        return f"Error listing {path}: {e}"

    if not names:
        return "(empty folder)"
    return "\n".join(names)

@tool
def read_file(path: str) -> str:
    """Read a text file in the repo. Use only on files."""
    try:
        return Path(path).read_text(errors="ignore")[:6000]
    except Exception as e:
        return f"Error reading file {path}: {e}"

agent = create_agent(model=llm, tools=[list_repo_files, read_file], system_prompt=SYSTEM)

result = agent.invoke(
    {"messages": [{"role": "user", "content": "Polish the repo at ./temp"}]},
    config={"recursion_limit": 12},
)

for m in result["messages"]:
    print(type(m).__name__, "|", getattr(m, "tool_calls", ""), "|", str(m.content)[:200])
    print("-" * 40)

print("\nFINAL ANSWER\n")
print(result["messages"][-1].content)