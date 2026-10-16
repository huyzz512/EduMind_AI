import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from edumind_ai_core.contracts.catalog import SCHEMA_MODELS, contract_examples
from edumind_ai_core.contracts.documents import DocumentInput
from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.pipeline import PDFPipeline


def test_all_twelve_contract_examples_validate_and_stay_labelled():
    examples = contract_examples()
    assert len(examples) == 12
    registry = {model.__name__: model for model in SCHEMA_MODELS}
    for name, instance in examples.items():
        restored = registry[name].model_validate_json(instance.model_dump_json())
        assert restored == instance
    assert examples["LearningContentCandidate"].lineage.mode == "fixture_test"
    assert examples["QualityGateResult"].threshold_calibrated is False


def test_document_input_requires_recorded_permission_before_parsing():
    example = contract_examples()["DocumentInput"]
    with pytest.raises(ValidationError):
        DocumentInput(reference=example.reference, permission_status="permitted")
    unverified = DocumentInput(reference=example.reference)
    with pytest.raises(AICoreError, match="permission_not_verified"):
        PDFPipeline().run_input(b"untrusted bytes must not reach parser", document_input=unverified)


def test_checked_in_example_payloads_validate_against_current_models():
    directory = Path(__file__).parents[1] / "schemas/examples"
    registry = {model.__name__: model for model in SCHEMA_MODELS}
    files = list(directory.glob("*.example.json"))
    assert len(files) == 12
    for path in files:
        name = path.name.removesuffix(".example.json")
        registry[name].model_validate_json(path.read_text(encoding="utf-8"))
