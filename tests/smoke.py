"""Upload the sample PDF to a running server and check the responses.

Usage: python tests/smoke.py http://127.0.0.1:7860
"""

import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SESSION = "0123456789abcdef0123456789abcdef"
SAMPLE = Path(__file__).parent.parent / "samples" / "handbook.pdf"


def request(url: str, data: bytes | None = None, content_type: str = "application/json") -> bytes:
    req = urllib.request.Request(
        url, data=data, headers={"Content-Type": content_type, "X-Session-Id": SESSION}
    )
    with urllib.request.urlopen(req, timeout=120) as response:
        return response.read()


def wait_until_up(base: str) -> None:
    for _ in range(60):
        try:
            request(base)
            return
        except (urllib.error.URLError, ConnectionError):
            time.sleep(2)
    raise SystemExit("server did not start")


def main(base: str) -> None:
    wait_until_up(base)
    boundary = "smoketestboundary"
    head = (
        f"\r\n".join(
            [
                "\x2d\x2d" + boundary,
                'Content-Disposition: form-data; name="file"; filename="handbook.pdf"',
                "Content-Type: application/pdf",
                "",
                "",
            ]
        )
    ).encode()
    tail = ("\r\n" + "\x2d\x2d" + boundary + "\x2d\x2d\r\n").encode()
    upload = head + SAMPLE.read_bytes() + tail
    request(f"{base}/upload", upload, f"multipart/form-data; boundary={boundary}")

    asked = json.loads(
        request(f"{base}/ask", json.dumps({"question": "When does the library close?"}).encode())
    )
    assert asked["sources"][0]["page"] == 1, asked

    counted = json.loads(request(f"{base}/count", json.dumps({"phrase": "internship"}).encode()))
    assert counted["files"][0]["total"] == 2, counted
    print("smoke test passed")


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
