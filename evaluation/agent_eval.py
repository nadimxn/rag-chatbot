"""Check the agent's tool choice and answers on the sample handbook.

Usage: python -m evaluation.agent_eval   (needs the LLM settings in .env)
Sends only text from samples/handbook.pdf, using a separate index.
"""

import time
from pathlib import Path

from dotenv import load_dotenv

from rag import agent, llm, store

SESSION = "0" * 32
CASES = [  # question, tool it should use, text the answer must contain (any one)
    ("How much attendance is required for the final exam?", "search_documents", ["80"]),
    ("When does the library close?", "search_documents", ["10"]),
    ("ফাইনাল পরীক্ষা দিতে কত শতাংশ উপস্থিতি লাগবে?", "search_documents", ["80", "৮০"]),
    ("লাইব্রেরি কখন বন্ধ হয়?", "search_documents", ["10", "১০"]),
    ("How many times does the word internship appear?", "count_phrase", ["2", "two", "twice"]),
    ("internship শব্দটা কত বার আছে?", "count_phrase", ["2", "২", "দুই"]),
]


def main() -> None:
    load_dotenv()
    if not llm.configured():
        raise SystemExit("Set the LLM settings in .env first")
    store.add_pdf("handbook.pdf", Path("samples/handbook.pdf").read_bytes(), SESSION)
    tool_ok = answer_ok = tokens = 0
    for question, tool, expected in CASES:
        out = agent.run(
            question,
            llm.chat,
            lambda query: store.search(query, session=SESSION),
            lambda phrase: store.count_word(phrase, SESSION),
        )
        used = [step["tool"] for step in out["steps"]]
        right_tool = tool in used
        right_answer = any(text in out["answer"] for text in expected)
        tool_ok += right_tool
        answer_ok += right_answer
        tokens += out["tokens"]
        print("OK  " if right_tool and right_answer else "FAIL", question, used, "->", out["answer"])
        time.sleep(15)  # stay under free-tier rate limits
    n = len(CASES)
    print(f"tool choice {tool_ok}/{n}, answers {answer_ok}/{n}, {tokens} tokens")


if __name__ == "__main__":
    main()
