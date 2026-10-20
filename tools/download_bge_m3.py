"""One-time, explicit download of *real* BAAI/bge-m3 to an immutable commit folder.

Only run on your own computer when you choose to download the large public model.
Install: python -m pip install huggingface_hub
Usage: python tools/download_bge_m3.py
Never add downloaded weights to Git or a ZIP for sharing.
"""
from pathlib import Path
from huggingface_hub import HfApi, snapshot_download

root = Path(__file__).resolve().parents[1]
revision = HfApi().model_info("BAAI/bge-m3").sha
if not revision or len(revision) != 40:
    raise SystemExit("Cannot obtain a fixed 40-character revision from Hugging Face")
target = root / "models" / "bge-m3" / "snapshots" / revision
target.parent.mkdir(parents=True, exist_ok=True)
path = snapshot_download(
    repo_id="BAAI/bge-m3", revision=revision,
    local_dir=str(target),
)
print("MODEL_COMMIT_SHA=" + revision)
print("MODEL_PATH=" + path)
print("Docker BGE_MODEL_PATH=/models/bge-m3/snapshots/" + revision)
