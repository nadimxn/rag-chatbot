"""Compare embedding models on Bangla and English questions over English passages.

Usage: python -m evaluation.compare_models MODEL [MODEL ...]
A model that is not on disk yet is downloaded.
"""

import json
import sys
import time
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding
from huggingface_hub import hf_hub_download

TOKENIZER_FILES = ["config.json", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json"]


def load(name: str) -> TextEmbedding:
    # Download file by file: listing a repository hits the anonymous rate limit (HTTP 429).
    info = next(m for m in TextEmbedding.list_supported_models() if m["model"] == name)
    files = [info["model_file"], *info.get("additional_files", []), *TOKENIZER_FILES]
    repo = info["sources"]["hf"]
    paths = [hf_hub_download(repo, f) for f in files]
    root = Path(paths[-len(TOKENIZER_FILES)]).parent  # config.json sits at the snapshot root
    return TextEmbedding(name, specific_model_path=str(root))


def embed(model: TextEmbedding, texts: list[str]) -> np.ndarray:
    vectors = np.array(list(model.embed(texts)))
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def main(names: list[str]) -> None:
    data = json.loads((Path(__file__).parent / "bangla_cases.json").read_text(encoding="utf-8"))
    for name in names:
        model = load(name)
        # E5 models are trained to see these prefixes.
        q_prefix, p_prefix = ("query: ", "passage: ") if "e5" in name else ("", "")
        start = time.perf_counter()
        passages = embed(model, [p_prefix + p for p in data["passages"]])
        for lang in ("bn", "en"):
            scores = embed(model, [q_prefix + q[lang] for q in data["questions"]]) @ passages.T
            ranks = [
                int((row > row[q["answer"]]).sum()) + 1
                for row, q in zip(scores, data["questions"])
            ]
            n = len(ranks)
            print(
                f"{name} [{lang}] top1 {sum(r == 1 for r in ranks)}/{n}, "
                f"top4 {sum(r <= 4 for r in ranks)}/{n}, MRR {sum(1 / r for r in ranks) / n:.2f}"
            )
        print(f"{name} time {time.perf_counter() - start:.1f}s")


if __name__ == "__main__":
    main(sys.argv[1:])
