import unittest

from rag.chunking import chunk_text
from rag.counting import count_phrase


class ChunkTextTest(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(chunk_text("   "), [])

    def test_short_text_is_one_chunk(self):
        self.assertEqual(chunk_text("hello   world"), ["hello world"])

    def test_long_text_respects_size_and_keeps_every_word(self):
        words = [f"w{i}" for i in range(500)]
        chunks = chunk_text(" ".join(words), size=100, overlap=20)
        self.assertTrue(all(len(c) <= 100 for c in chunks))
        seen = {w for c in chunks for w in c.split()}
        self.assertTrue(set(words) <= seen)

    def test_text_without_spaces_terminates(self):
        self.assertGreater(len(chunk_text("x" * 1000, size=100, overlap=20)), 1)

    def test_bad_overlap(self):
        with self.assertRaises(ValueError):
            chunk_text("abc", size=10, overlap=10)


class CountPhraseTest(unittest.TestCase):
    def test_whole_words_only_ignoring_case(self):
        self.assertEqual(count_phrase("AI, ai and A-I said: maintain AI-powered tools", "AI"), 3)

    def test_phrase(self):
        self.assertEqual(count_phrase("Machine\nlearning is machine learning.", "machine learning"), 2)

    def test_bangla_word_is_not_split(self):
        self.assertEqual(count_phrase("কাজ কাজে কাজ।", "কাজ"), 2)
        self.assertEqual(count_phrase("কি কী", "ক"), 0)

    def test_no_words(self):
        self.assertEqual(count_phrase("anything", "?!"), 0)


if __name__ == "__main__":
    unittest.main()
