"""Regression at the product boundary using Huy's published, permitted PDF fixtures."""
from hashlib import sha256
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from test_pdf_upload import environment, upload

FIXTURES = Path(__file__).resolve().parents[2] / 'ai_core/tests/fixtures/handover_07'
CASES = json.loads((FIXTURES / 'pdf_manifest.json').read_text('utf-8'))['cases']


@pytest.mark.parametrize('case', CASES, ids=[case['id'] for case in CASES])
def test_huy_pdf_roundtrip_preserves_observations_source_spans_and_owner_boundary(environment, case):
    client, _sessions, _settings, tokens = environment
    data = (FIXTURES / case['file']).read_bytes()
    assert sha256(data).hexdigest() == case['sha256']
    # Reading PDFs must never ask a generation provider to interpret source instructions.
    with patch('app.services.llm_provider.get_llm_provider', side_effect=AssertionError('No paid inference')):
        response = upload(client, tokens['alice'], data, case['file'])
        assert response.status_code == 202, response.text
        result = response.json()
        base = f'/api/v1/documents/{result["document_id"]}'
        job = client.get(f'{base}/jobs/{result["job_id"]}', headers=tokens['alice']).json()
        assert job['status'] == ('needs_ocr' if case['expected']['needs_ocr'] else 'completed')
        pages = client.get(f'{base}/pages', headers=tokens['alice']).json()
        chunks = client.get(f'{base}/chunks', headers=tokens['alice']).json()
        quality = client.get(f'{base}/quality', headers=tokens['alice']).json()
        assert quality['page_count'] == len(pages) == 1
        assert quality['invalid_chunks'] == quality['embedded_chunks'] == quality['quality']['accepted'] == 0
        assert all(page['extraction_confidence'] is None for page in quality['pages'])
        assert all(page['extraction_method'] == case['expected']['extraction_method'] for page in quality['pages'])
        assert any(page['needs_ocr'] for page in pages) == case['expected']['needs_ocr']
        assert next(step['state'] for step in quality['stages'] if step['id'] == 'quality') == 'pending'
        if case['expected']['needs_ocr']:
            assert chunks == []
        else:
            assert chunks
        raw = {page['page_number']: page['raw_text'] for page in pages}
        for chunk in chunks:
            for span in chunk['source_spans']:
                if span['mapping_status'] == 'exact':
                    assert raw[span['page_number']][span['raw_start']:span['raw_end']] == chunk['text'][span['chunk_start']:span['chunk_end']]
        repeated = upload(client, tokens['alice'], data, case['file']).json()
        assert repeated['duplicate'] is True and repeated['document_id'] == result['document_id']
        for endpoint in ('pages', 'chunks', 'quality', 'file'):
            assert client.get(f'{base}/{endpoint}', headers=tokens['bob']).status_code == 404
