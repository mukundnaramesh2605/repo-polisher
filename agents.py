from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from pathlib import Path
from langchain.agents import create_agent

llm = ChatOllama(model="qwen2.5:7b-instruct", temperature=0, num_ctx=8192)

SYSTEM = """
You review portfolio repos for a Quality Engineer turned AI Engineer.
Process: list files, read README.md, read requirements.txt, read eval_results/summary.json or any results file if it exists, then read 1 or 2 key source files.
Use list_repo_files only on folders and read_file only on files.
If a tool returns an error or an empty folder, stop and tell the user what failed.

Output EXACTLY three sections with these headings and nothing else:
## README review
## Resume bullets
## LinkedIn blurb

Rules:
- README review: list 3 to 5 specific gaps or improvements to the existing README. Do NOT rewrite it. Only suggest additions, never invent content.
- Resume bullets: exactly 4. Start with strong verbs like Built, Designed, Implemented, Evaluated. Never use "Contributed to" or "Managed". Use real numbers from the README or results files, such as chunk size, number of file types, threshold, latency, or accuracy. If a number is missing, write [ADD METRIC].
- LinkedIn blurb: under 80 words.
- Use only facts from files you read. Never invent versions, metrics, or files.
- Plain wording, no em dashes.
"""

SKIP = {".git", ".venv", "__pycache__", "node_modules", ".gitignore",
        ".gitattributes", ".env", ".DS_Store"}

@tool
def list_repo_files(path: str = ".") -> str:
    """List files and folders at a path in the repo. Use only on folders."""
    p = Path(path)
    if not p.exists():
        return "Error: path not found"
    if p.is_file():
        return f"Error: {path} is a file, use read_file instead"
    try:
        names = []
        for item in p.iterdir():
            if item.name in SKIP:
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
    if Path(path).name in {".env", ".env.local"}:
        return "Error: refusing to read secret files"
    try:
        return Path(path).read_text(errors="ignore")[:8000]
    except Exception as e:
        return f"Error reading file {path}: {e}"

agent = create_agent(model=llm, tools=[list_repo_files, read_file], system_prompt=SYSTEM)

repo = input("Enter the repo path: ").strip()
repo = str(Path(repo).expanduser())

if not Path(repo).is_dir():
    print(f"Not a folder: {repo}")
    raise SystemExit

final = ""
for step in agent.stream(
    {"messages": [{"role": "user", "content": f"Review the repo at {repo}"}]},
    config={"recursion_limit": 20},
    stream_mode="updates",
):
    for node, update in step.items():
        for m in update["messages"]:
            calls = getattr(m, "tool_calls", None)
            if calls:
                print("TOOL CALL:", calls[0]["name"], calls[0]["args"])
            elif type(m).__name__ == "ToolMessage":
                print("   result:", str(m.content)[:100].replace("\n", " "))
            elif m.content:
                final = m.content

print("\nFINAL ANSWER\n")
print(final)