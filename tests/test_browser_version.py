import unittest
from pathlib import Path

from rag import agent

ROOT = Path(__file__).parent.parent


class BrowserVersionTest(unittest.TestCase):
    """docs/ is the version without a server; only its backend.js, llm.js and worker.js are its own."""

    def test_interface_files_are_the_same(self):
        for name in ("index.html", "style.css", "ui.js"):
            app, docs = ((ROOT / d / name).read_text(encoding="utf-8") for d in ("static", "docs"))
            self.assertEqual(app, docs, f"copy static/{name} to docs/{name}")

    def test_agent_prompt_is_the_same(self):
        text = (ROOT / "docs" / "llm.js").read_text(encoding="utf-8")
        self.assertIn(agent.SYSTEM_PROMPT, text)


if __name__ == "__main__":
    unittest.main()
