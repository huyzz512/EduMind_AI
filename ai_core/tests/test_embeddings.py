import json
import os
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from edumind_ai_core.embeddings import BGEEmbeddingService, FixtureEmbeddingService


def test_fixture_stable_lexical_embeddings_have_honest_metadata():
    service = FixtureEmbeddingService(dimension=512)
    output = service.embed_batch(["máy học học", "máy học", "đại số"])
    assert output.shape == (3, 512)
    assert np.allclose(np.linalg.norm(output, axis=1), 1)
    assert np.array_equal(output, FixtureEmbeddingService(512).embed_batch(["máy học học", "máy học", "đại số"]))
    assert np.dot(output[0], output[1]) > np.dot(output[0], output[2])
    assert service.get_model_metadata().mode == "fixture_test"
    assert service.get_model_metadata().model_id == "fixture-only/token-hash"
    assert service.get_embedding_dimension() == 512


@pytest.mark.parametrize("text", ["", "  ", None, 12, b"abc"])
def test_fixture_rejects_empty_and_invalid_text(text):
    with pytest.raises(ValueError):
        FixtureEmbeddingService().embed_text(text)


def test_fixture_empty_batch_and_character_bound():
    service = FixtureEmbeddingService(max_characters=3)
    assert service.embed_batch([]).shape == (0, 128)
    assert service.embed_query("... ".strip()).shape == (128,)
    with pytest.raises(ValueError):
        service.embed_text("long")
    with pytest.raises(ValueError):
        service.embed_batch("abc")


@pytest.mark.parametrize("kwargs", [
    {"revision": "main"}, {"revision": "A" * 40}, {"batch_size": 0},
    {"max_length": 8193}, {"device": "invalid"}, {"normalize": "true"},
])
def test_bge_rejects_unpinned_or_invalid_configuration(tmp_path, kwargs):
    params = {"local_path": tmp_path, "revision": "a" * 40, **kwargs}
    with pytest.raises(ValueError):
        BGEEmbeddingService(**params)


def test_bge_never_uses_hub_identifier_as_download(tmp_path):
    adapter = BGEEmbeddingService(tmp_path / "not-downloaded", "a" * 40)
    assert adapter.get_embedding_dimension() == 1024
    with pytest.raises(FileNotFoundError, match="download is disabled"):
        adapter.embed_query("hello")


def test_bge_lazy_adapter_offline_cpu_and_validates_actual_dimensions(tmp_path, monkeypatch):
    revision = "a" * 40
    snapshot = tmp_path / revision
    snapshot.mkdir()
    (snapshot / "config.json").write_text(json.dumps({"hidden_size": 1024}), encoding="utf-8")
    (snapshot / "model.safetensors").write_bytes(b"fixture-only-not-model-weights")
    calls = []

    class FakeModel:
        def __init__(self, path, **kwargs):
            calls.append((path, kwargs))
            assert os.environ["HF_HUB_OFFLINE"] == "1"
            assert os.environ["TRANSFORMERS_OFFLINE"] == "1"
            self.tokenizer = lambda text, **kw: {"input_ids": list(range(len(text.split()) + 2))}

        def encode(self, texts, **kwargs):
            calls.append(kwargs)
            return {"dense_vecs": np.ones((len(texts), 1024))}

    monkeypatch.setitem(sys.modules, "FlagEmbedding", SimpleNamespace(BGEM3FlagModel=FakeModel))
    monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
    adapter = BGEEmbeddingService(snapshot, revision, batch_size=2, max_length=5)
    assert calls == []
    vectors = adapter.embed_batch(["one", "two three"])
    assert vectors.shape == (2, 1024)
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
    assert calls[0][1]["use_fp16"] is False
    assert calls[0][1]["devices"] == "cpu"
    assert calls[0][1]["trust_remote_code"] is False
    assert "HF_HUB_OFFLINE" not in os.environ
    assert adapter.get_model_metadata().model_fingerprint
    with pytest.raises(ValueError, match="rechunk"):
        adapter.embed_text("one two three four")
    adapter._model.encode = lambda texts, **kwargs: {"dense_vecs": np.ones((len(texts), 3))}
    with pytest.raises(ValueError, match="dimension"):
        adapter.embed_text("one")


def test_bge_checks_local_revision_and_config(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"hidden_size": 1024}), encoding="utf-8")
    with pytest.raises(ValueError, match="revision"):
        BGEEmbeddingService(tmp_path, "a" * 40).load_model()


@pytest.mark.real_model
def test_optional_real_bge_cpu_local_smoke():
    if os.environ.get("EDUMIND_RUN_REAL_BGE") != "1":
        pytest.skip("Requires explicit opt-in plus predownloaded local BGE-M3 weights; no download performed")
    path = os.environ.get("EDUMIND_BGE_LOCAL_PATH")
    revision = os.environ.get("EDUMIND_BGE_REVISION")
    if not path or not revision:
        pytest.fail("Set EDUMIND_BGE_LOCAL_PATH and pinned EDUMIND_BGE_REVISION")
    adapter = BGEEmbeddingService(path, revision)
    vectors = adapter.embed_batch(["Học máy học từ dữ liệu.", "Machine learning learns from data."])
    assert vectors.shape == (2, 1024)
    assert np.isfinite(vectors).all()
    assert np.allclose(np.linalg.norm(vectors, axis=1), 1)
    assert adapter.get_model_metadata().mode == "real_model"
