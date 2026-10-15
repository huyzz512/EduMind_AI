"""Deterministic whole-document grouping by exact hash and reviewed group IDs."""

from hashlib import sha256
from typing import Mapping

from ..contracts.dataset import DatasetManifest, DatasetSplit


def split_dataset(manifest: DatasetManifest, *, test_fraction: float = 0.2, seed: int = 0,
                  reviewed_group_ids: Mapping[str, str] | None = None) -> DatasetManifest:
    """Keep connected hash/reviewed near-duplicate groups in one split.

    Fractions are target probabilities per group, not guaranteed document
    proportions. Review group IDs are supplied by the caller after comparing
    chapter/content duplicates; the splitter does not infer semantic equality.
    """
    if isinstance(test_fraction, bool) or not 0 <= test_fraction <= 1:
        raise ValueError("test_fraction must be in [0,1]")
    if isinstance(seed, bool) or not isinstance(seed,int) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    documents = {doc.document_id:doc for doc in manifest.documents}
    mapping = reviewed_group_ids or {}
    if set(mapping)-set(documents):
        raise ValueError("Reviewed groups reference unknown document IDs")
    if any(not isinstance(value,str) or not value.strip() for value in mapping.values()):
        raise ValueError("Reviewed group IDs must be nonblank strings")
    parent = {doc_id:doc_id for doc_id in documents}

    def find(doc_id):
        while parent[doc_id] != doc_id:
            parent[doc_id] = parent[parent[doc_id]]
            doc_id = parent[doc_id]
        return doc_id

    def union(a,b):
        a,b = find(a),find(b)
        parent[max(a,b)] = min(a,b)

    by_hash = {}
    by_review = {}
    for doc_id, doc in documents.items():
        if doc.sha256 in by_hash:
            union(doc_id,by_hash[doc.sha256])
        by_hash[doc.sha256] = doc_id
        if doc_id in mapping:
            value = mapping[doc_id]
            if value in by_review:
                union(doc_id,by_review[value])
            by_review[value] = doc_id
    groups = {}
    for doc_id in documents:
        groups.setdefault(find(doc_id),[]).append(doc_id)
    assignments = {}
    for ids in groups.values():
        fingerprint = "|".join(sorted({documents[doc_id].sha256 for doc_id in ids}))
        value = int(sha256(f"{seed}|{fingerprint}".encode()).hexdigest(),16)/2**256
        split = DatasetSplit.TEST if value < test_fraction else DatasetSplit.DEVELOPMENT
        assignments.update({doc_id:split for doc_id in ids})
    return DatasetManifest.model_validate({**manifest.model_dump(),
                                           "documents":[{**doc.model_dump(),"dataset_split":assignments[doc.document_id]} for doc in manifest.documents],
                                           "split_seed":seed,"split_method":f"connected-hash-reviewed-groups-v1:test_fraction={test_fraction}"})


def find_group_leakage(manifest: DatasetManifest, *, reviewed_group_ids: Mapping[str,str] | None = None) -> tuple[tuple[str,...],...]:
    """Report exact or reviewed groups intersecting development and test."""
    groups = {}
    mapping = reviewed_group_ids or {}
    for doc in manifest.documents:
        groups.setdefault("hash:"+doc.sha256,[]).append(doc)
        if doc.document_id in mapping:
            groups.setdefault("review:"+mapping[doc.document_id],[]).append(doc)
    return tuple(tuple(doc.document_id for doc in docs) for _,docs in sorted(groups.items())
                 if {DatasetSplit.DEVELOPMENT,DatasetSplit.TEST}.issubset({doc.dataset_split for doc in docs}))
