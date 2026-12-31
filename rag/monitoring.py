"""One JSON line per request: timing and usage only, never the question or document text."""

import json
import time
from pathlib import Path

LOG_FILE = Path("data/requests.jsonl")


def record(**fields) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"time": round(time.time()), **fields}) + "\n")


def summary() -> dict:
    if not LOG_FILE.exists():
        return {"requests": 0}
    rows = [json.loads(line) for line in LOG_FILE.read_text(encoding="utf-8").splitlines()]
    latencies = sorted(row["latency_ms"] for row in rows)
    return {
        "requests": len(rows),
        "errors": sum(not row["ok"] for row in rows),
        "median_latency_ms": latencies[len(latencies) // 2],
        "tokens": sum(row.get("tokens", 0) for row in rows),
    }


if __name__ == "__main__":
    print(summary())
