"""Start the web app.

python serve.py          local use, reloads when code changes
HOST and PORT can be set in the environment (Docker does this).
"""

import os

import uvicorn

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    uvicorn.run(
        "app:app",
        host=host,
        port=int(os.getenv("PORT", "8000")),
        reload=host == "127.0.0.1",
    )
