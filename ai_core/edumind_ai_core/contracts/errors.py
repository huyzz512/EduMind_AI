"""Safe AI errors suitable for serialization at the integration boundary."""

from typing import Literal

from pydantic import StrictBool

from edumind_ai_core.contracts.base import ContractModel, NonEmptyStr


class AIError(ContractModel):
    schema_version: Literal["0.1.0"] = "0.1.0"
    code: NonEmptyStr
    message: NonEmptyStr
    stage: NonEmptyStr
    retryable: StrictBool = False
    details: tuple[NonEmptyStr, ...] = ()

    @property
    def safe_detail(self) -> str:
        """Stable, sanitized detail for a worker/API boundary."""
        return self.message


class AICoreError(Exception):
    """Expose a safe message; never include provider responses or credentials."""

    def __init__(self, error: AIError):
        self.error = error
        super().__init__(f"{error.code}: {error.message}")


def fail(code: str, message: str, stage: str, *, retryable: bool = False) -> AICoreError:
    return AICoreError(AIError(code=code, message=message, stage=stage, retryable=retryable))
