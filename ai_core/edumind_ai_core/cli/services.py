"""Provider selection is explicit; no key or model is loaded in fixture mode."""

import os

from ..embeddings import BGEEmbeddingService, FixtureEmbeddingService
from ..providers.fixture import FixtureLLMProvider
from ..providers.openai import OpenAIProvider, OpenAIProviderConfig


def provider_for(mode: str, *, allow_paid: bool = False):
    if mode == "fixture":
        return FixtureLLMProvider()
    if mode != "real" or not allow_paid:
        raise ValueError("Real OpenAI calls require --allow-paid-inference")
    return OpenAIProvider(OpenAIProviderConfig.from_env())


def embedding_for(mode: str, *, device: str = "cpu"):
    if mode == "fixture":
        return FixtureEmbeddingService()
    if mode != "real":
        raise ValueError("Unknown embedding mode")
    path = os.environ.get("EDUMIND_BGE_LOCAL_PATH")
    revision = os.environ.get("EDUMIND_BGE_REVISION")
    if not path or not revision:
        raise ValueError("Supply EDUMIND_BGE_LOCAL_PATH and EDUMIND_BGE_REVISION")
    return BGEEmbeddingService(path, revision, device=device)
