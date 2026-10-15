"""Reproducible word budget; this is not a provider/model token estimator."""

import re

TOKENIZER_VERSION = "whitespace-v1"


def token_spans(text: str) -> tuple[tuple[int, int], ...]:
    return tuple((match.start(), match.end()) for match in re.finditer(r"\S+", text))


def count_tokens(text: str) -> int:
    return len(token_spans(text))
