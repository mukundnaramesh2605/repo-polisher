from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from pathlib import Path
from langchain.agents import create_agent

import os
from langchain_groq import ChatGroq

if os.getenv("GROQ_API_KEY"):
    llm = ChatGroq(model="openai/gpt-oss-120b", temperature=0)
    print("Using Groq")
else:
    llm = ChatOllama(model="qwen2.5:7b-instruct", temperature=0, num_ctx=8192)
    print("Using Ollama")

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
- Before suggesting a README improvement, check the README text you were given. Never suggest something it already has.
- Resume bullets: write exactly 4, no more.
- Never claim an improvement or optimization unless the files show a before and after. Report measurements as measurements.
- If a result looks like a failure (for example 0/1), state it plainly and do not frame it as an achievement.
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

def preload(repo: str) -> str:
    wanted = {"README.md": 9000, "requirements.txt": 2000, "eval_results/summary.json": 3000}
    parts = []
    for rel, cap in wanted.items():
        p = Path(repo) / rel
        if p.is_file():
            parts.append(f"=== {rel} ===\n{p.read_text(errors='ignore')[:cap]}")
    return "\n\n".join(parts)

final = ""
for step in agent.stream(
    {"messages": [{"role": "user", "content": (
    f"Review the repo at {repo}.\n\n"
    "These files are already read for you. Do not re-read them:\n\n"
    f"{preload(repo)}\n\n"
    "You may read 1 or 2 more source files with the tools."
),}]},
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
import re

def unverified_numbers(answer: str, source: str) -> list[str]:
    nums = set(re.findall(r"\d+(?:\.\d+)?", answer))
    return sorted(n for n in nums if n not in source)

source_text = preload(repo)
bad = unverified_numbers(final, source_text)

if bad:
    print(f"\n⚠️ UNVERIFIED NUMBERS (not found in the files read): {bad}")
else:
    print("\n✅ All numbers in the answer appear in the source files.")