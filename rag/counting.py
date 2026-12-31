"""Exact whole-word and phrase counting (standard library only)."""

import unicodedata


def words(text: str) -> list[str]:
    """Split into case-folded words.

    Combining marks count as part of a word, so Bangla words stay whole
    (the regex \\b boundary would split them at vowel signs).
    """
    text = unicodedata.normalize("NFC", text).replace("\u200c", "").replace("\u200d", "")
    kept = "".join(c if unicodedata.category(c)[0] in "LMN" else " " for c in text)
    return kept.casefold().split()


def count_phrase(text: str, phrase: str) -> int:
    target = words(phrase)
    found = words(text)
    if not target:
        return 0
    n = len(target)
    return sum(found[i : i + n] == target for i in range(len(found) - n + 1))
