import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from langchain_core.tools import tool
from langchain.agents import create_agent
from langchain_ollama import ChatOllama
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
- Resume bullets: write exactly 4. Start with strong verbs like Built, Designed, Implemented, Evaluated. Never use "Contributed to" or "Managed". Use real numbers from the README or results files, such as chunk size, number of file types, threshold, latency, or accuracy. If a number is missing, write [ADD METRIC].
- LinkedIn blurb: under 80 words.
- Use only facts from files you read. Never invent versions, metrics, or files.
- Plain wording, no em dashes.
- Before suggesting a README improvement, check the README text you were given. Never suggest something it already has.
- Never claim an improvement or optimization unless the files show a before and after. Report measurements as measurements.
- If a result looks like a failure (for example 0/1), state it plainly and do not frame it as an achievement.
- Write as the repo's author, since the user will only paste their own repos.
- Never put failing or zero metrics (like 0%, 0/1) in resume bullets or the blurb. Resume bullets show only strengths.
- Put failing metrics under README review as an item named "Evaluation needs attention", stated plainly.
"""

SKIP = {".git", ".venv", "__pycache__", "node_modules", ".gitignore",
        ".gitattributes", ".env", ".DS_Store"}

def structure_problems(final: str) -> list[str]:
    problems = []
    for h in ["## README review", "## Resume bullets", "## LinkedIn blurb"]:
        if h not in final:
            problems.append(f"missing heading: {h}")
    if "## Resume bullets" in final and "## LinkedIn blurb" in final:
        bullets_part = final.split("## Resume bullets")[1].split("## LinkedIn blurb")[0]
        n = sum(1 for line in bullets_part.splitlines() if line.strip().startswith(("-", "*")))
        if n != 4:
            problems.append(f"expected 4 resume bullets, found {n}")
        blurb = final.split("## LinkedIn blurb")[1]
        if len(blurb.split()) > 80:
            problems.append(f"blurb is {len(blurb.split())} words, limit is 80")
    return problems

def failure_metrics_in_wins(final: str) -> list[str]:
    wins = final.split("## README review")[-1].split("## Resume bullets")[-1]
    return re.findall(r"\b0\s?%|\b0/\d+\b", wins)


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


def preload(repo: str) -> str:
    wanted = {"README.md": 9000, "requirements.txt": 2000, "eval_results/summary.json": 3000}
    parts = []
    for rel, cap in wanted.items():
        p = Path(repo) / rel
        if p.is_file():
            parts.append(f"=== {rel} ===\n{p.read_text(errors='ignore')[:cap]}")
    return "\n\n".join(parts)


def unverified_numbers(answer: str, source: str) -> list[str]:
    pattern = r"(?<![\d.])\d+(?:\.\d+)*(?![\d.]*\d)"
    answer_nums = set(re.findall(pattern, answer))
    source_nums = set(re.findall(pattern, source))
    return sorted(answer_nums - source_nums)


def check_numbers(final: str, repo: str, seen: str = "") -> list[str]:
    return unverified_numbers(final, preload(repo) + "\n" + seen)


def review_repo(repo: str) -> tuple[str, str]:
    final = ""
    seen = []
    message = (
        f"Review the repo at {repo}.\n\n"
        "These files are already read for you. Do not re-read them:\n\n"
        f"{preload(repo)}\n\n"
        "You may read 1 or 2 more source files with the tools."
    )
    for step in agent.stream(
        {"messages": [{"role": "user", "content": message}]},
        config={"recursion_limit": 20},
        stream_mode="updates",
    ):
        for node, update in step.items():
            for m in update["messages"]:
                calls = getattr(m, "tool_calls", None)
                if calls:
                    print("TOOL CALL:", calls[0]["name"], calls[0]["args"])
                elif type(m).__name__ == "ToolMessage":
                    seen.append(str(m.content))
                    print("   result:", str(m.content)[:100].replace("\n", " "))
                elif m.content:
                    final = m.content
    return final, "\n".join(seen)


GITHUB_RE = re.compile(r"^https://github\.com/[\w.-]+/[\w.-]+?(?:\.git)?/?$")


def clone_repo(url: str) -> str:
    url = url.strip()
    if not GITHUB_RE.match(url):
        raise ValueError("Please paste a public URL like https://github.com/owner/repo")
    tmp = tempfile.mkdtemp(prefix="repo_")
    dest = f"{tmp}/repo"
    subprocess.run(
        ["git", "clone", "--depth", "1", url, dest],
        check=True, capture_output=True, timeout=60,
    )
    return dest


if __name__ == "__main__":
    target = input("Repo path or GitHub URL: ").strip()
    cloned = target.startswith("https://github.com/")
    repo = None

    try:
        repo = clone_repo(target) if cloned else str(Path(target).expanduser())

        if not Path(repo).is_dir():
            print(f"Not a folder: {repo}")
            raise SystemExit

        final, seen = review_repo(repo)
        print("\nFINAL ANSWER\n")
        print(final)
        bad = check_numbers(final, repo, seen)
        print(f"\n⚠️ UNVERIFIED NUMBERS: {bad}" if bad else "\n✅ All numbers verified.")
        for p in structure_problems(final):
            print("⚠️ STRUCTURE:", p)
        fails = failure_metrics_in_wins(final)
        if fails:
            print("⚠️ FAILING METRICS IN RESUME OR BLURB:", fails)

    finally:
        if cloned and repo:
            shutil.rmtree(Path(repo).parent, ignore_errors=True)
            print("Cleaned up cloned repo.")