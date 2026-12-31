import json
import unittest

from rag import agent

PASSAGE = {"source": "a.pdf", "page": 2, "text": "80 percent", "score": 0.9}


def reply(content=None, calls=None):
    message = {"content": content, "tool_calls": calls}
    return {"choices": [{"message": message}], "usage": {"total_tokens": 10}}


def call(name, arguments):
    return {"id": "c1", "type": "function", "function": {"name": name, "arguments": arguments}}


def scripted(*replies):
    queue, seen = list(replies), []

    def chat(messages, tools, tool_choice):
        seen.append((list(messages), tool_choice))
        return queue.pop(0)

    return chat, seen


def run(chat):
    return agent.run("q", chat, lambda q: [PASSAGE], lambda p: {"total": 3})


class AgentTest(unittest.TestCase):
    def test_search_then_answer(self):
        chat, seen = scripted(
            reply(calls=[call("search_documents", '{"query": "attendance"}')]), reply("80% [1]")
        )
        out = run(chat)
        self.assertEqual(out["answer"], "80% [1]")
        self.assertEqual(out["sources"], [PASSAGE])
        self.assertEqual(out["steps"], [{"tool": "search_documents", "input": "attendance"}])
        self.assertEqual(out["tokens"], 20)
        self.assertEqual(json.loads(seen[1][0][-1]["content"])[0]["cite"], 1)

    def test_count_tool(self):
        chat, seen = scripted(
            reply(calls=[call("count_phrase", '{"phrase": "AI"}')]), reply("3 times")
        )
        out = run(chat)
        self.assertEqual(out["steps"], [{"tool": "count_phrase", "input": "AI"}])
        self.assertEqual(json.loads(seen[1][0][-1]["content"]), {"total": 3})

    def test_bad_arguments_are_reported_to_the_model(self):
        chat, seen = scripted(reply(calls=[call("count_phrase", "not json")]), reply("sorry"))
        out = run(chat)
        self.assertEqual(out["steps"], [])
        self.assertIn("error", seen[1][0][-1]["content"])

    def test_history_comes_before_the_question(self):
        chat, seen = scripted(reply("ok"))
        history = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}]
        agent.run("q", chat, None, None, history)
        self.assertEqual([m["content"] for m in seen[0][0][1:]], ["a", "b", "q"])

    def test_loop_is_bounded(self):
        endless = reply(calls=[call("search_documents", '{"query": "x"}')])
        chat, seen = scripted(*[endless] * (agent.MAX_STEPS + 1))
        out = run(chat)
        self.assertEqual(len(seen), agent.MAX_STEPS + 1)
        self.assertEqual(seen[-1][1], "none")
        self.assertEqual(out["answer"], "I could not produce an answer.")


if __name__ == "__main__":
    unittest.main()
