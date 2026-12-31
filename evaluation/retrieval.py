"""Measure retrieval hit rate.

Usage: python -m evaluation.retrieval questions.json
questions.json: [{"question": "...", "source": "file.pdf", "page": 3}, ...]
"""

import json
import sys

from rag import store


def main(path: str, k: int = 4) -> None:
    with open(path, encoding="utf-8") as f:
        cases = json.load(f)
    hits = 0
    for case in cases:
        found = store.search(case["question"], k)
        hit = any(p["source"] == case["source"] and p["page"] == case["page"] for p in found)
        hits += hit
        print("HIT " if hit else "MISS", case["question"])
    print(f"hit@{k}: {hits}/{len(cases)} = {hits / len(cases):.1%}")


if __name__ == "__main__":
    main(sys.argv[1])
