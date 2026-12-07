import os
import shutil
from pathlib import Path

import streamlit as st

# Streamlit Cloud secrets -> environment, before agents.py picks the model
try:
    if "GROQ_API_KEY" in st.secrets:
        os.environ["GROQ_API_KEY"] = st.secrets["GROQ_API_KEY"]
except Exception:
    pass

from agents import (check_numbers, clone_repo, failure_metrics_in_wins,
                    review_repo, structure_problems)

SAMPLE_URL = "https://github.com/mukundnaramesh2605/Personal-AI-Knowledge-Assistant-using-Retrieval-Augmented-Generation-RAG-"
MAX_RUNS = 3

st.set_page_config(page_title="Repo Polisher", page_icon="✨")
st.title("✨ Repo Polisher")
st.caption(
    "Paste your public GitHub repo. A LangChain agent reviews the README and drafts "
    "resume bullets and a LinkedIn blurb. Use your own repo, since the draft is "
    "written as its author."
)

if "runs" not in st.session_state:
    st.session_state.runs = 0


def use_sample():
    st.session_state.repo_url = SAMPLE_URL


st.button("Try with the author's repo", on_click=use_sample)

url = st.text_input(
    "Public GitHub repo URL",
    key="repo_url",
    placeholder="https://github.com/owner/repo",
)

limit_reached = st.session_state.runs >= MAX_RUNS
if limit_reached:
    st.info(f"Limit of {MAX_RUNS} reviews per session reached. Refresh the page to start over.")

if st.button("Review my repo", type="primary", disabled=not url or limit_reached):
    st.session_state.runs += 1
    repo = None
    try:
        with st.status("Cloning and reviewing...", expanded=True) as status:
            repo = clone_repo(url)
            st.write("📥 Cloned repo")
            final, seen = review_repo(repo, on_step=st.write)
            status.update(label="Done", state="complete")

        st.markdown(final)
        st.download_button("Download as markdown", final, file_name="repo_review.md")

        st.subheader("Quality checks")
        bad = check_numbers(final, repo, seen)
        problems = structure_problems(final)
        fails = failure_metrics_in_wins(final)
        if bad:
            st.warning(f"Numbers not found in the files read: {bad}")
        if problems:
            st.warning(f"Structure: {problems}")
        if fails:
            st.warning(f"Failing metrics in resume or blurb: {fails}")
        if not (bad or problems or fails):
            st.success("All checks passed. Still review claims before you post.")

    except ValueError as e:
        st.error(str(e))
    except Exception as e:
        st.error(f"Could not review that repo: {e}")
    finally:
        if repo:
            shutil.rmtree(Path(repo).parent, ignore_errors=True)