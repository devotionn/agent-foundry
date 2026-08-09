from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass


def tokenize(text: str) -> list[str]:
    """Tokenize Latin/digit words and overlapping CJK bigrams.

    This is deliberately lexical, not linguistic segmentation. CJK bigrams
    preserve a little local shape without letting common single characters
    dominate similarity, and avoid treating a whole sentence as one token.
    """
    tokens: list[str] = []
    for part in re.findall(r"[a-z0-9_]+|[\u4e00-\u9fff]+", text.lower()):
        if re.fullmatch(r"[\u4e00-\u9fff]+", part):
            tokens.extend(
                [part] if len(part) == 1 else [part[i : i + 2] for i in range(len(part) - 1)]
            )
        else:
            tokens.append(part)
    return tokens


@dataclass
class LexicalVectorizer:
    """TEACHING-ONLY bag-of-tokens vectorizer; it has no semantic understanding."""

    def encode(self, text: str) -> Counter[str]:
        return Counter(tokenize(text))

    def similarity(self, left: str, right: str) -> float:
        left_vec = self.encode(left)
        right_vec = self.encode(right)
        return cosine_similarity(left_vec, right_vec)


def cosine_similarity(left: Counter[str], right: Counter[str]) -> float:
    if not left or not right:
        return 0.0
    dot = sum(left[token] * right[token] for token in left.keys() & right.keys())
    left_norm = math.sqrt(sum(value * value for value in left.values()))
    right_norm = math.sqrt(sum(value * value for value in right.values()))
    if left_norm == 0.0 or right_norm == 0.0:
        return 0.0
    return dot / (left_norm * right_norm)


def rank_texts(
    query: str,
    records: list[dict[str, str | int]],
    *,
    top_k: int = 3,
    embedding_model: LexicalVectorizer | None = None,
) -> list[dict[str, str | int | float]]:
    model = embedding_model or LexicalVectorizer()
    ranked: list[dict[str, str | int | float]] = []
    for record in records:
        item = dict(record)
        item["score"] = round(model.similarity(query, str(record.get("content", ""))), 4)
        ranked.append(item)
    ranked.sort(key=lambda item: float(item["score"]), reverse=True)
    return ranked[:top_k]


# Backward-compatible course name. New explanations should prefer
# LexicalVectorizer so learners do not confuse word overlap with embeddings.
LocalEmbeddings = LexicalVectorizer
