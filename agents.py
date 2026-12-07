from langchain_ollama import ChatOllama
llm = ChatOllama(model="qwen2.5:7b-instruct", temperature=0)
answer = llm.invoke("Say hi in 5 words")
print(answer.content)