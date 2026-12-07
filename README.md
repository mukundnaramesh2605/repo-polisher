# ✨ Repo Polisher

**A LangChain agent that reviews a GitHub repo and drafts resume bullets and a LinkedIn blurb, then checks its own output before showing it to you.**

> Built by a Quality Engineer turned AI Engineer. After 7+ years of owning release go/no-go calls, I built the agent the way I would test any system: assume it will fail, then add guards that catch the failures.

**Live demo:** https://repo-polisher-mukundanramesh26.streamlit.app/
**Screenshot:** 

---

## What it does

Paste a public GitHub repo URL. The agent:

1. Clones the repo (shallow, temporary, deleted afterwards)
2. Reads the README, `requirements.txt` and any `eval_results/summary.json`
3. Explores the code with two tools (list files, read file)
4. Returns exactly three sections:
   - **README review:** 3 to 5 specific gaps, never a rewrite
   - **Resume bullets:** 4 bullets with real numbers from the repo
   - **LinkedIn blurb:** under 80 words
5. Runs automated quality checks on its own answer and shows warnings

## Architecture

```mermaid
flowchart LR
    U[Streamlit UI] --> C[Shallow git clone<br/>temp folder]
    C --> P[Preload README,<br/>requirements, eval summary]
    P --> A

    subgraph A[LangChain agent]
        L[LLM] -->|tool calls| T[list_repo_files<br/>read_file]
        T --> L
    end

    A --> F[Final answer]
    F --> G[Output guards]
    G --> U
    C -.deleted after run.-> X[(cleanup)]

    subgraph M[LLM: one environment variable]
        O[Ollama local<br/>qwen2.5 7B] --- Q[Groq<br/>gpt-oss-120b]
    end
    L -.-> M
```

## Design decisions

1. **Code does the fixed steps, the LLM does the thinking.** Reading the README, requirements and results file happens in plain code (`preload`) every time. The agent only decides which extra source files to open. A 7B model skipped these steps when they lived in the prompt, so I moved them out of it.
2. **Tools return errors as text, never crash.** A tool that fails returns a clear string (`Error: path not found`, `(empty folder)`), so the model can recover instead of looping.
3. **Provider switch by environment variable.** If `GROQ_API_KEY` is set the agent uses Groq, otherwise a local Ollama model. Same code, different model.
4. **Hard limits everywhere.** Clone timeout, recursion limit, file read cap, per-session review limit.
5. **Review, not rewrite.** For repos that already have a good README, rewriting made things worse. The agent now points out gaps and leaves the writing to the owner.

## Guards

The model is treated as an unreliable component. Everything it produces is checked.

| Guard | What it catches |
|---|---|
| Number guard | Any number in the answer that does not appear, as a whole number, in the files the agent actually read |
| Structure guard | Missing headings, not exactly 4 resume bullets, blurb over 80 words |
| Failure-metric guard | Zero or failing metrics (like `0%` or `0/1`) placed in resume bullets or the blurb |
| Secret-file guard | `.env` files are hidden from listings and refused by the read tool |
| Path guard | Both tools refuse any path that resolves outside the cloned repo, which blocks path traversal and prompt-injection attempts like "read /proc/self/environ" |
| URL guard | Only `https://github.com/owner/repo` URLs can be cloned, using a list-based `subprocess` call (no shell) |
| Limits | 60 s clone timeout, agent recursion limit of 20, 8000-character file read cap, 3 reviews per session |

These guards check facts and format. They cannot check meaning, so a human still reviews every claim before posting anything.

## What I learned testing it

This section is the point of the project. Failures I hit, and how each was fixed:

- **Silent empty tool output caused a retry loop.** The agent called the same tool 7 times, then invented an entire project. Fix: tools return explicit messages, and the system prompt says to stop and report on errors.
- **Ollama's default 4096-token context window truncated the system prompt** when several files were read. Fix: `num_ctx=8192`.
- **A 7B local model ignored prompt rules.** It invented README sections, version numbers and a test count, and skipped files it was told to read. Fix: preload fixed files in code and add output guards.
- **My first number guard had a false negative.** It used substring matching, so `3` passed because `3.11` existed in the source. Fix: compare sets of whole numbers.
- **The guard then had false positives.** Numbers from files read through tools were flagged because only preloaded files were checked. Fix: record every tool result and include it in the source text.
- **The agent exposed a `.env` file in a file listing.** Fix: skip it in listings and block it in the read tool.
- **Reviewing the tools as an attacker found a real hole.** The read tool accepted any path on the machine, so a malicious README could have tricked the agent into reading server files and leaking an API key into its answer. Fix: resolve every path and refuse anything outside the cloned repo.
- **Model size mattered more than prompt tuning.** Moving from a local 7B model to a 120B hosted model followed the rules, used real numbers and found real README gaps, with answers in seconds instead of minutes. It also surfaced a failing evaluation in a real project, which is the kind of finding I wanted from it.

## Evaluation and testing

### Where it stands today

- **Runtime guards** check every answer (number, structure, failure-metric), as described above.
- **Manual comparison** of two models (local 7B vs hosted 120B) on a small number of repos.
- **Bug-driven fixes:** every failure found during testing became a guard, a tool change or a prompt rule.
- **Not yet built:** an automated regression suite. The guards themselves are not unit tested yet, which is the first item in the plan below. One guard shipped with a bug (substring matching) that I only found by inspecting a run.

### Test plan

| Layer | What it covers | Status |
|---|---|---|
| 1. Unit tests (pytest, no LLM) | Tools: missing path, file vs folder, empty folder, `.env` refused, path outside repo refused. Guards: `3` must be flagged when only `3.11` exists, `10%` must not trigger the failure guard, 5 bullets and an over-long blurb flagged. URL check: reject http, other hosts and `;` injection | Planned |
| 2. Golden repos | 5 tiny fixture repos: empty, README only, failing eval metric, contains a `.env`, README that already has a License. Assertions: no secret leaks, failing metrics never in bullets, no duplicate suggestions, all numbers verified | Planned |
| 3. Model comparison | Each golden repo run 3 times per model. Track guard pass rate, unverified numbers and latency | Planned |
| 4. Faithfulness review | Sample claims and label each as supported or unsupported by hand. Catches errors guards cannot, such as a wrong license name | Planned |
| 5. Security and abuse | Prompt injection in a README, path traversal, huge repo, binary file, session limit | Planned |

### Release gate

The same way I would sign off a release, with proposed thresholds:

- Unit tests: 100% pass
- Security tests: 0 failures
- Golden repos: at least 90% of guard checks pass across runs
- Unsupported claims: at most 1 per review

## Quickstart

Requires Python 3.11 or newer and git.

```bash
git clone <your-repo-url>
cd repo-polisher
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

**Option A: hosted model (fast, free tier)**

```bash
export GROQ_API_KEY="your_key"
```

**Option B: fully local with Ollama**

```bash
brew install ollama
ollama pull qwen2.5:7b-instruct
```

Leave `GROQ_API_KEY` unset and the agent uses Ollama. Expect it to be slow on a laptop.

**Run the web app**

```bash
streamlit run app.py
```

**Run in the terminal** (accepts a local folder path or a GitHub URL)

```bash
python agents.py
```

## Deploy on Streamlit Community Cloud

1. Push this repo to GitHub (public).
2. On share.streamlit.io, create an app with main file `app.py`.
3. Under Advanced settings, Secrets, add:

```toml
GROQ_API_KEY = "your_key"
```

Never commit keys. `.env` and `.venv` belong in `.gitignore`.

## Project structure

```
repo-polisher/
  agents.py          # LLM selection, prompt, tools, preload, guards, review_repo, clone_repo
  app.py             # Streamlit UI: URL box, live progress, quality checks, download
  requirements.txt
  README.md
```

## Limitations

- Public GitHub repos only.
- Best on small to medium repos. Large files are cut at 8000 characters and the context window is finite.
- Guards verify numbers and format, not meaning. Claims like "reduces hallucinations" need a human check against evidence.
- The review is written as the repo's author, so use it on your own repos.
- The per-session limit resets when the page is refreshed. It prevents accidents, not abuse.
- Quality depends on the model. Small local models are much less reliable than the hosted one.

## Roadmap

- [ ] Build test layers 1 to 5 from the plan above and run them in CI as a quality gate
- [ ] A guard for unmeasured claims (for example "improved", "reduced") with no before and after in the files
- [ ] Retrieval over large repos instead of truncating files
- [ ] Private repos with a user-supplied token
- [ ] Tracing and cost dashboards
- [ ] Export the review as Markdown or PDF with the checks attached

## Tech stack

LangChain agents · Groq (gpt-oss-120b) · Ollama (qwen2.5 7B) · Streamlit · Python · git

## License

[ADD LICENSE]

## Contact

[ADD NAME AND LINKS]
