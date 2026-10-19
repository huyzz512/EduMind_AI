"""Integrated AI Fixture generation, Quality Gate and Quiz. No PostgreSQL."""
from test_learning import sample, index, body


def test_ai_fixture_mcq_pipeline_and_start(sample):
    c, _, _, alice, _, doc, _ = sample
    index(c, doc, alice)
    response = c.post(f"/api/v1/learning/documents/{doc}/generate", headers=alice, json=body('mcq'))
    assert response.status_code == 200, response.text
    assert response.json()['artifact_type'] == 'mcq'
    assert response.json()['payload'] is None  # Never expose the answer key in learning API.
    if response.json()['status'] == 'accepted':
        started = c.post(f"/api/v1/quiz/documents/{doc}/sessions", headers=alice, json={"requested_count": 5})
        assert started.status_code == 201, started.text
        assert started.json()['total_questions'] == 1
        assert 'correct_option_id' not in started.text
    else:
        # No unapproved question is selectable.
        assert c.post(f"/api/v1/quiz/documents/{doc}/sessions", headers=alice, json={"requested_count": 5}).status_code == 409
