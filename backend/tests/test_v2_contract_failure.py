import pytest
from unittest.mock import patch
from pydantic import ValidationError
from test_v2_generation_stage3b import v2_env, queued_summary
from app.workers.v2 import execute_one

@pytest.mark.parametrize("message,code",[
    ("Every claim must be used and every claim link must exist","generation_claim_links_invalid"),
    ("private provider fragment must not leak","ai_contract_validation_failed"),
])
def test_worker_contract_error_is_safe_nonretryable_and_keeps_artifacts_private(v2_env,message,code):
    client,factory,_,alice,_,_,_=v2_env
    job,settings=queued_summary(v2_env)
    error=ValidationError.from_exception_data("Artifact",[{"type":"value_error","loc":(),"ctx":{"error":ValueError(message)},"input":"private answer"}])
    with patch("app.workers.v2.execute_ai_job",side_effect=error):assert execute_one(factory,settings)
    result=client.get(f"/api/v1/pipeline-v2/jobs/{job}",headers=alice)
    assert result.json()["error"]["code"]==code and result.json()["error"]["retryable"] is False
    assert message not in result.text and "private answer" not in result.text
    assert client.get(f"/api/v1/pipeline-v2/jobs/{job}/artifacts",headers=alice).json()["artifacts"]==[]
