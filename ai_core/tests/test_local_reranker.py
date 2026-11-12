"""Snapshot integrity checks without downloading or importing a model runtime."""
from hashlib import sha256
import json
import pytest
from edumind_ai_core.v2.local_reranker import verify_reranker_snapshot


def snapshot(tmp_path):
    root=tmp_path/('a'*40);root.mkdir()
    files={'config.json':json.dumps({'architectures':['BertForSequenceClassification'],'id2label':{'0':'score'}}),
           'tokenizer_config.json':'{}','model.safetensors':'test-only-not-real-weights'}
    hashes={}
    for name,value in files.items():
        (root/name).write_text(value,encoding='utf-8')
        hashes[name]=sha256((root/name).read_bytes()).hexdigest()
    manifest={'repo_id':'synthetic/test','revision':root.name,'files':hashes}
    (root/'edumind-reranker.json').write_text(json.dumps(manifest),encoding='utf-8')
    return root,manifest


def test_snapshot_requires_commit_and_detects_changed_weights(tmp_path):
    root,manifest=snapshot(tmp_path)
    assert verify_reranker_snapshot(root,root.name,verify_hashes=True)==manifest
    with pytest.raises(ValueError): verify_reranker_snapshot(root,'main')
    (root/'model.safetensors').write_bytes(b'changed')
    with pytest.raises(ValueError,match='hash mismatch'):
        verify_reranker_snapshot(root,root.name,verify_hashes=True)


def test_snapshot_refuses_path_escape_and_incomplete_weights(tmp_path):
    root,manifest=snapshot(tmp_path)
    manifest['files']['../outside']='b'*64
    (root/'edumind-reranker.json').write_text(json.dumps(manifest),encoding='utf-8')
    with pytest.raises(ValueError,match='outside'): verify_reranker_snapshot(root,root.name)
    del manifest['files']['../outside'];del manifest['files']['model.safetensors']
    (root/'edumind-reranker.json').write_text(json.dumps(manifest),encoding='utf-8')
    with pytest.raises(ValueError,match='incomplete'): verify_reranker_snapshot(root,root.name)
