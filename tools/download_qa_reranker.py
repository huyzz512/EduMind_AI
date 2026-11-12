"""Explicit one-time public reranker download; never invoked from an API/worker request."""
import argparse
from hashlib import sha256
import json
from pathlib import Path


def main():
    from huggingface_hub import HfApi, snapshot_download
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default="cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")
    parser.add_argument("--revision", default="main")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "models"
    info = HfApi(token=False).model_info(args.repo, revision=args.revision)
    revision = info.sha
    if not revision or len(revision) != 40:
        raise ValueError("Cannot resolve a pinned model revision")
    available = {item.rfilename for item in info.siblings}
    if "model.safetensors" not in available:
        raise ValueError("This loader requires safetensors; no pickle-weight fallback")
    allowed = {"config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json",
        "special_tokens_map.json", "sentencepiece.bpe.model", "tokenizer.model", "vocab.txt", "merges.txt", "README.md"}
    target = root / "qa-reranker" / "snapshots" / revision
    snapshot_download(repo_id=args.repo, revision=revision, token=False,
        local_dir=str(target), cache_dir=str(root / ".hf-cache"), allow_patterns=sorted(allowed))
    files = {}
    for name in sorted(allowed & available):
        digest = sha256()
        with (target / name).open("rb") as stream:
            for part in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(part)
        files[name] = digest.hexdigest()
    manifest = {"repo_id": args.repo, "revision": revision, "files": files}
    (target / "edumind-reranker.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("QA_RERANKER_MODEL_PATH=/models/qa-reranker/snapshots/" + revision)
    print("QA_RERANKER_REVISION=" + revision)


if __name__ == "__main__":
    main()
