"""Conservative concept registry; semantic similarity never authorizes a merge."""

import hashlib
import unicodedata
from collections import defaultdict
from collections.abc import Sequence

from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr
from edumind_ai_core.contracts.knowledge import Concept


def normalize_concept_name(name: str) -> str:
    result = " ".join(unicodedata.normalize("NFC", name).split()).casefold()
    if not result:
        raise ValueError("Concept name cannot be blank")
    return result


class NormalizationResult(ContractModel):
    concept: Concept
    status: str
    warnings: tuple[NonEmptyStr, ...] = ()


class ConceptNormalizer:
    def __init__(self, concepts: Sequence[Concept] = (), *, namespace: str = "default"):
        self.namespace = namespace
        self._concepts: dict[str, Concept] = {}
        self._names: dict[str, set[str]] = defaultdict(set)
        for concept in concepts:
            self.register(concept)

    def register(self, concept: Concept) -> None:
        existing = self._concepts.get(concept.concept_id)
        if existing is not None and existing != concept:
            raise ValueError("Conflicting concept ID in registry")
        self._concepts[concept.concept_id] = concept
        for name in (concept.concept_name, concept.normalized_name, *concept.aliases):
            self._names[normalize_concept_name(name)].add(concept.concept_id)

    def normalize(self, name: str) -> NormalizationResult:
        normalized = normalize_concept_name(name)
        matches = self._names.get(normalized, set())
        if len(matches) == 1:
            concept = self._concepts[next(iter(matches))]
            return NormalizationResult(concept=concept, status="existing")
        digest = hashlib.sha256(f"{self.namespace}\0{normalized}".encode()).hexdigest()[:20]
        concept = Concept(concept_id=f"concept-{digest}", concept_name=unicodedata.normalize("NFC", " ".join(name.split())), normalized_name=normalized, validation_status="needs_review" if len(matches) > 1 else "valid")
        if len(matches) > 1:
            return NormalizationResult(concept=concept, status="needs_review", warnings=("ambiguous_alias",))
        self.register(concept)
        return NormalizationResult(concept=concept, status="new")

    def detect_duplicate_concepts(self, concepts: Sequence[Concept]) -> tuple[tuple[str, ...], ...]:
        groups: dict[str, list[str]] = defaultdict(list)
        for concept in concepts:
            groups[normalize_concept_name(concept.concept_name)].append(concept.concept_id)
        return tuple(tuple(ids) for ids in groups.values() if len(ids) > 1)

    @property
    def concepts(self) -> tuple[Concept, ...]:
        return tuple(self._concepts.values())
