"""Check that a quote the model attributes to a document really appears in it.

Models paraphrase, re-punctuate and occasionally invent quotes. A citation only earns
trust (and confidence points) when the quoted words are actually in the cited document.
"""

from __future__ import annotations

import re
from difflib import SequenceMatcher

_QUOTE_CHARS = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})
_TOKEN_RE = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)?")

# Below this many words a fuzzy match is too easy to hit by accident; require an exact match.
MIN_FUZZY_TOKENS = 6
FUZZY_THRESHOLD = 0.9


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(_QUOTE_CHARS).lower()).strip()


def tokens(text: str) -> list[str]:
    return _TOKEN_RE.findall(normalize(text))


def quote_in_text(quote: str, text: str) -> bool:
    """True if `quote` appears in `text`, allowing case, whitespace, punctuation and small wording slips."""
    q_tokens = tokens(quote)
    if not q_tokens:
        return False
    t_tokens = tokens(text)
    joined_q = " ".join(q_tokens)
    if joined_q in " ".join(t_tokens):
        return True
    if len(q_tokens) < MIN_FUZZY_TOKENS:
        return False

    width = len(q_tokens)
    first = set(q_tokens[:3])
    for start in range(0, max(1, len(t_tokens) - width + 1)):
        # Cheap prefilter: a real match starts near one of the quote's first words.
        if t_tokens[start] not in first:
            continue
        window = t_tokens[start : start + width + 2]
        matcher = SequenceMatcher(None, q_tokens, window, autojunk=False)
        # Share of the quote's words found in order in the window.
        covered = sum(block.size for block in matcher.get_matching_blocks()) / width
        if covered >= FUZZY_THRESHOLD:
            return True
    return False
