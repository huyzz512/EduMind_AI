"""Pydantic is the authority even when an API offers JSON-schema generation."""

from typing import TypeVar

from pydantic import BaseModel, ValidationError

from edumind_ai_core.contracts.errors import fail

T = TypeVar("T", bound=BaseModel)


class StructuredOutputParser:
    def parse(self, text: str, model: type[T]) -> T:
        """No code-fence stripping, repair, coercion of JSON strings, or field synthesis."""
        try:
            return model.model_validate_json(text)
        except (ValidationError, ValueError, TypeError):
            raise fail("invalid_structured_output", "Provider output failed JSON/schema validation", "structured_output") from None
