"""Run the reviewer on a fixed set of repos and log guard results.

Usage: python eval/run_eval.py 7b|120b
The 120b run needs GROQ_API_KEY. Results go to eval/results_<model>.json.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ME = "https://github.com/mukundnaramesh2605/"
REPOS = [
    ME + "repo-polisher",
    ME + "Personal-AI-Knowledge-Assistant-using-Retrieval-Augmented-Generation-RAG-",
    ME + "sebi-circular-assistant",
    ME + "brand_visibility_intelligence_dashboard",
    ME + "langchain-langraph-bootcamp",
    "https://github.com/pypa/sampleproject",
    "https://github.com/karpathy/micrograd",
    "https://github.com/karpathy/minbpe",
    "https://github.com/pallets/markupsafe",
    "https://github.com/navdeep-G/setup.py",
]

HERE = Path(__file__).resolve().parent
CLONES = HERE / "clones"  # one snapshot per repo, shared by both models
model = sys.argv[1]
if model == "7b":
    os.environ.pop("GROQ_API_KEY", None)
elif not os.getenv("GROQ_API_KEY"):
    sys.exit("GROQ_API_KEY is not set")

sys.path.insert(0, str(HERE.parent))
import agents  # noqa: E402  (picks the model from the environment)

root = None
blocked = []


def confine(tool):
    original = tool.func

    def safe(path: str = "."):
        if not Path(path).resolve().is_relative_to(root):
            blocked.append(path)
            return "Error: path not found"
        return original(path)

    tool.func = safe


confine(agents.read_file)
confine(agents.list_repo_files)


def snapshot(url):
    dest = CLONES / "__".join(url.split("/")[-2:])
    if not dest.exists():
        subprocess.run(["git", "clone", "--depth", "1", url, str(dest)],
                       check=True, capture_output=True, timeout=300)
    sha = subprocess.run(["git", "-C", str(dest), "rev-parse", "HEAD"],
                         capture_output=True, text=True, check=True).stdout.strip()
    return dest.resolve(), sha


out = HERE / f"results_{model}.json"
results = json.loads(out.read_text()) if out.exists() else {}
CLONES.mkdir(exist_ok=True)

for url in REPOS:
    if url in results:
        continue
    for attempt in range(6):
        try:
            root, sha = snapshot(url)
            blocked.clear()
            tools_used = []
            start = time.time()
            final, seen = agents.review_repo(str(root), on_step=tools_used.append)
            row = {
                "sha": sha,
                "seconds": round(time.time() - start),
                "unverified_numbers": agents.check_numbers(final, str(root), seen),
                "structure": agents.structure_problems(final),
                "failing_metrics": agents.failure_metrics_in_wins(final),
                "blocked_paths": list(blocked),
                "steps": tools_used,
                "answer": final,
            }
            row["passed"] = bool(final) and not (
                row["unverified_numbers"] or row["structure"] or row["failing_metrics"])
            break
        except Exception as e:
            # Rate limits are the provider's fault, so wait and retry.
            if "rate_limit" in str(e).lower() and attempt < 5:
                print("rate limited, waiting 65s", flush=True)
                time.sleep(65)
                continue
            row = {"passed": False, "error": f"{type(e).__name__}: {e}"[:500]}
            break
    results[url] = row
    out.write_text(json.dumps(results, indent=2))
    print(url.split("/")[-1], "PASS" if row["passed"] else "FAIL",
          row.get("seconds"), row.get("error", ""), flush=True)

passed = sum(r["passed"] for r in results.values())
print(f"{model}: {passed} of {len(results)} passed all checks")
