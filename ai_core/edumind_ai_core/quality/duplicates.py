"""Exact/normalized duplicates and semantic candidates requiring a decision."""

from typing import Callable, Literal, Sequence

import numpy as np

from edumind_ai_core.contracts.content import LearningContentCandidate, MCQContent
from edumind_ai_core.contracts.quality import DuplicateMatch
from edumind_ai_core.embeddings.service import EmbeddingServiceProtocol
from edumind_ai_core.quality.scoring import factual_claims, normalized_text

PairClassifier = Callable[[str, str], Literal["duplicate", "different", "uncertain"]]


class DuplicateDetector:
    """Cosine similarity alone never establishes semantic equivalence.

    Answer-content within the same artifact type is the duplicate unit; same-answer
    paraphrased questions are still possible duplicate learning objectives. Negation
    is preserved by normalization. An optional pair classifier can dismiss similar
    but meaningfully different items or confirm a duplicate, with its method logged.
    """

    def __init__(
        self, embedding: EmbeddingServiceProtocol | None = None, *,
        semantic_threshold: float = 0.90, pair_classifier: PairClassifier | None = None,
    ):
        if isinstance(semantic_threshold, bool) or not isinstance(semantic_threshold, (int, float)) or not 0 <= semantic_threshold <= 1:
            raise ValueError("semantic_threshold must be finite and within [0,1]")
        self.embedding = embedding
        self.semantic_threshold = semantic_threshold
        self.pair_classifier = pair_classifier

    def detect(
        self, candidate: LearningContentCandidate, peers: Sequence[LearningContentCandidate],
    ) -> tuple[DuplicateMatch, ...]:
        # Delimiters prevent one claim's tail joining another claim's head.
        body = "\n".join(factual_claims(candidate))
        question = normalized_text(candidate.payload.question_text) if isinstance(candidate.payload, MCQContent) else None
        found = []
        for peer in peers:
            if peer.artifact_type != candidate.artifact_type:
                continue
            other = "\n".join(factual_claims(peer))
            other_question = normalized_text(peer.payload.question_text) if isinstance(peer.payload, MCQContent) else None
            if question is not None and question == other_question:
                found.append(DuplicateMatch(artifact_id=peer.artifact_id, duplicate_type="normalized", status="confirmed_duplicate"))
            elif body == other:
                found.append(DuplicateMatch(artifact_id=peer.artifact_id, duplicate_type="exact", status="confirmed_duplicate"))
            elif normalized_text(body) == normalized_text(other):
                found.append(DuplicateMatch(artifact_id=peer.artifact_id, duplicate_type="normalized", status="confirmed_duplicate"))
            elif self.embedding:
                vectors = self.embedding.embed_batch([body, other])
                if vectors.shape[0] != 2 or not np.isfinite(vectors).all():
                    raise ValueError("Duplicate embedding service returned invalid vectors")
                norms = np.linalg.norm(vectors, axis=1)
                if np.any(norms <= 0):
                    raise ValueError("Duplicate comparison cannot use zero embeddings")
                similarity = float(np.clip(np.dot(vectors[0], vectors[1]) / (norms[0] * norms[1]), -1, 1))
                if similarity >= self.semantic_threshold:
                    classification = self.pair_classifier(body, other) if self.pair_classifier else "uncertain"
                    if classification not in {"duplicate", "different", "uncertain"}:
                        raise ValueError("Duplicate classifier returned an invalid status")
                    if classification != "different":
                        found.append(DuplicateMatch(
                            artifact_id=peer.artifact_id, duplicate_type="semantic", similarity=similarity,
                            status="confirmed_duplicate" if classification == "duplicate" else "candidate_for_review",
                        ))
        return tuple(found)

    @staticmethod
    def uniqueness_score(matches: Sequence[DuplicateMatch]) -> float | None:
        if any(match.status == "confirmed_duplicate" for match in matches):
            return 0.0
        if matches:
            return None
        return 1.0
