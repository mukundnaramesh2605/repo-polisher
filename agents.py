from langchain_ollama import ChatOllama
from langchain_core.tools import tool
from pathlib import Path
llm = ChatOllama(model="qwen2.5:7b-instruct", temperature=0)
@tool
def list_repo_files(path: str=".") -> str:
    """List files and folders at a path in the repo."""
    items = Path(path).iterdir()
    return "\n".join([str(item)+'\\' if item.is_dir() else str(item) for item in items if str(item) not in {".git", ".venv", "__pycache__", "node_modules",".gitignore",".gitattributes"}])
print(list_repo_files.invoke({"path": "."}))