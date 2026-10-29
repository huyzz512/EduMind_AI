from app.core.config import Settings
from app.db.models.ai_v2 import DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, AIJobV2, AIGenerationRunV2
from app.api.v1.endpoints.pipeline_v2 import pipeline_v2_status

def test_flag_off_by_default():
    assert Settings(_env_file=None).ai_pipeline_v2_enabled is False

def test_status_does_not_claim_readiness():
    result = pipeline_v2_status(Settings(_env_file=None, ai_pipeline_v2_enabled=True))
    assert result["available"] is False
    assert result["serving"] == "v1"

def test_tables_and_unique_constraints():
    for model in (DocumentAIState, KnowledgeUnitV2, EvidenceReferenceV2, AIJobV2, AIGenerationRunV2):
        assert model.__table__.primary_key is not None
        assert any(c.__class__.__name__ == "UniqueConstraint" for c in model.__table__.constraints)
