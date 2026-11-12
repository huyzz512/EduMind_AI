"""Pinned, local-only cross encoder. Loading/scoring never downloads or executes model code."""
from hashlib import sha256
import json
from pathlib import Path
import re
import threading


def verify_reranker_snapshot(path: str | Path, revision: str, *, verify_hashes: bool = False) -> dict:
    root = Path(path).resolve()
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or root.name != revision:
        raise ValueError("Reranker needs an immutable 40-character snapshot revision")
    manifest = json.loads((root / "edumind-reranker.json").read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("revision") != revision or not isinstance(manifest.get("files"), dict):
        raise ValueError("Reranker snapshot identity is invalid")
    if not isinstance(manifest.get("repo_id"), str) or not manifest["repo_id"].strip():
        raise ValueError("Reranker repository identity is missing")
    files = manifest["files"]
    if not {"config.json", "model.safetensors", "tokenizer_config.json"}.issubset(files):
        raise ValueError("Reranker snapshot is incomplete")
    for name, expected in files.items():
        target = (root / name).resolve()
        if Path(name).is_absolute() or ".." in Path(name).parts or not target.is_relative_to(root):
            raise ValueError("Reranker asset outside the snapshot")
        if not target.is_file() or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("Reranker asset/hash missing")
        if verify_hashes:
            digest = sha256()
            with target.open("rb") as stream:
                for part in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(part)
            if digest.hexdigest() != expected:
                raise ValueError("Reranker asset hash mismatch")
    config = json.loads((root / "config.json").read_text(encoding="utf-8"))
    if not any("ForSequenceClassification" in name for name in config.get("architectures", [])):
        raise ValueError("Model is not a sequence-classification cross encoder")
    if len(config.get("id2label", {"0": "score"})) != 1:
        raise ValueError("Reranker must return one relevance score per pair")
    return manifest


class LocalCrossEncoderReranker:
    def __init__(self, path: str | Path, *, revision: str, device="cpu", batch_size=4, max_length=512):
        if device != "cpu" and not re.fullmatch(r"cuda(?::[0-9]+)?", device):
            raise ValueError("Unsupported reranker device")
        if not 1 <= batch_size <= 16 or not 64 <= max_length <= 1024:
            raise ValueError("Invalid reranker limits")
        manifest = verify_reranker_snapshot(path, revision, verify_hashes=True)
        from transformers import AutoModelForSequenceClassification, AutoTokenizer
        self._tokenizer = AutoTokenizer.from_pretrained(str(path), local_files_only=True, trust_remote_code=False)
        self._model = AutoModelForSequenceClassification.from_pretrained(str(path),
            local_files_only=True, trust_remote_code=False, use_safetensors=True).to(device).eval()
        self.device, self.batch_size, self.max_length = device, batch_size, max_length
        fingerprint = sha256(json.dumps(manifest["files"], sort_keys=True).encode()).hexdigest()
        self.revision = f"{revision}:{fingerprint}:len{max_length}"
        self.model_id = manifest["repo_id"]
        self._lock = threading.Lock()

    def score(self, query, hits):
        import torch
        result = []
        with self._lock, torch.inference_mode():
            for start in range(0, len(hits), self.batch_size):
                batch = hits[start:start + self.batch_size]
                # Truncation affects ranking only; full source chunks are retained for QA/gating.
                encoded = self._tokenizer([query] * len(batch), [hit.text for hit in batch],
                    padding=True, truncation=True, max_length=self.max_length, return_tensors="pt")
                encoded = {key: value.to(self.device) for key, value in encoded.items()}
                values = self._model(**encoded).logits.reshape(-1).float().sigmoid().cpu().tolist()
                result.extend(float(value) for value in values)
        return tuple(result)
