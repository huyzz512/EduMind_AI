"""Shared application boundary for Core concept identities, never a semantic merge."""
from collections.abc import Iterable
from pydantic import TypeAdapter
from edumind_ai_core.contracts.base import Identifier
from edumind_ai_core.knowledge.normalization import normalize_concept_name

_identifier = TypeAdapter(Identifier)


def normalize_concept_id(value: str, *, concepts: Iterable[tuple[str, str]] = ()) -> str:
    """Keep authoritative opaque IDs case-sensitive. Resolve a name only in a supplied registry.

    Core Identifier trims boundary whitespace. Name matching uses Core's NFC/space/case
    normalizer; ambiguous names fail instead of combining distinct mastery histories.
    """
    key = _identifier.validate_python(value)
    registry = tuple(concepts)
    if not registry or key in {concept_id for concept_id, _ in registry}:
        return key
    name = normalize_concept_name(key)
    matches = {concept_id for concept_id, label in registry if normalize_concept_name(label) == name}
    if len(matches) != 1:
        raise ValueError("Unknown or ambiguous concept identity")
    return _identifier.validate_python(matches.pop())


def normalize_concept_ids(values: Iterable[str]) -> tuple[str, ...]:
    # Retain primary-first ordering; BKT's primary-concept policy is unchanged.
    result = tuple(dict.fromkeys(normalize_concept_id(value) for value in values))
    if not result:
        raise ValueError("At least one concept identity is required")
    return result
