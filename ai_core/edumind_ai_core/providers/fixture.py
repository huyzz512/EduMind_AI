"""Extractive, deterministic test provider. Never represents model inference."""

import hashlib
import json
import re
import time
from typing import Any

from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.providers.base import LLMRequest, LLMResponse, ProviderMetadata


def stable_id(prefix: str, *values: str) -> str:
    digest = hashlib.sha256("\0".join(values).encode("utf-8")).hexdigest()[:20]
    return f"{prefix}-{digest}"


class FixtureLLMProvider:
    """For unit tests and explicit CLI fixture mode; uses only supplied source text.

    Extraction copies source sentences. Generators copy validated unit claims.
    Distractor definitions come from other supplied units, never invented terms.
    This provider does not simulate LLM intelligence or assert research validity.
    """

    model = "extractive-fixture-v1"

    def generate(self, request: LLMRequest) -> LLMResponse:
        started = time.monotonic()
        if request.task == "knowledge_extract":
            output = self._extract(request.user_data)
        elif request.task.startswith("content_generate:"):
            output = self._generate(request.task.split(":", 1)[1], request.user_data)
        elif request.task == "baseline_answer":
            sources = request.user_data["sources"]
            if not sources:
                raise fail("insufficient_fixture_context", "No baseline source text", "fixture_provider")
            # Lexical selection is a deterministic plumbing fixture, not LLM inference.
            query_words = set(re.findall(r"\w+", request.user_data["question"].casefold()))
            choices = []
            for source in sources:
                for match in re.finditer(r"[^\n.!?]+[.!?]*", source["text"]):
                    quote = match.group().strip()
                    if quote:
                        start = match.start() + len(match.group()) - len(match.group().lstrip())
                        score = len(query_words.intersection(re.findall(r"\w+", quote.casefold())))
                        choices.append((score, source["chunk_id"], start, quote))
            if not choices:
                raise fail("insufficient_fixture_context", "No baseline sentences", "fixture_provider")
            _, chunk_id, start, quote = max(choices, key=lambda item: item[0])
            output = {"answer": quote, "citations": [{"chunk_id": chunk_id, "quote": quote, "start": start, "end": start + len(quote)}]}
        else:
            raise fail("unsupported_fixture_task", "Fixture provider does not support this task", "fixture_provider")
        return LLMResponse(text=json.dumps(output, ensure_ascii=False), metadata=ProviderMetadata(
            model=self.model, mode="fixture_test", prompt_version=request.prompt_version,
            latency_ms=(time.monotonic()-started)*1000,
        ))

    @staticmethod
    def _extract(data: dict[str, Any]) -> dict[str, Any]:
        units = []
        for source in data["sources"]:
            text = source["text"]
            # Sentence ranges refer to original chunk chars, never a rewritten string.
            for match in re.finditer(r"[^\n.!?]+(?:[.!?]+|(?=\n)|$)", text):
                raw = match.group()
                quote = raw.strip()
                if not quote:
                    continue
                start = match.start() + len(raw) - len(raw.lstrip())
                end = start + len(quote)
                definition = re.match(r"(.{1,120}?)\s+(?:is|are|là)\s+.+", quote, flags=re.I)
                colon_definition = re.match(r"(.{1,120}?):\s+.+", quote)
                name = (definition or colon_definition).group(1).strip() if definition or colon_definition else " ".join(quote.split()[:4]).rstrip(".!?")
                evidence_id = stable_id("evidence", source["document_id"], source["chunk_id"], str(start), quote)
                units.append({
                    "knowledge_unit_id": stable_id("knowledge", source["document_id"], source["chunk_id"], str(start), quote),
                    "concept_name": name, "unit_type": "definition" if definition or colon_definition else "fact",
                    "content": quote, "topic": data["topic"], "difficulty": "unknown",
                    "document_id": source["document_id"], "evidence": [{
                        "evidence_id": evidence_id, "document_id": source["document_id"], "source_chunk_id": source["chunk_id"],
                        "quote": quote, "chunk_start": start, "chunk_end": end,
                    }],
                })
        return {"units": units}

    @staticmethod
    def _generate(kind: str, data: dict[str, Any]) -> dict[str, Any]:
        units = data["knowledge_units"]
        if not units:
            raise fail("insufficient_fixture_context", "Fixture generation requires validated source claims", "fixture_provider")
        first = units[0]
        selected = units if kind in {"summary", "mindmap"} else units[:1]
        if kind == "mcq":
            distinct = []
            seen = set()
            for unit in units:
                key = " ".join(unit["content"].casefold().split())
                if key not in seen:
                    seen.add(key)
                    distinct.append(unit)
            if len(distinct) < 3:
                raise fail("insufficient_fixture_context", "Fixture MCQ requires three distinct source definitions", "fixture_provider")
            selected = distinct[:3]
        if kind == "mindmap":
            selected = list({unit["concept_id"]: unit for unit in selected}.values())
        concept_ids = list(dict.fromkeys(u["concept_id"] for u in selected)) if kind in {"summary", "mindmap", "mcq"} else [first["concept_id"]]
        evidence_ids = list(dict.fromkeys(ref for u in selected for ref in u["evidence_ids"]))
        artifact_id = stable_id("artifact", kind, *(u["knowledge_unit_id"] for u in selected))
        if kind == "summary":
            payload = {"kind": kind, "title": f"Source summary: {first['topic']}", "topic": first["topic"], "summary_text": "\n".join(u["content"] for u in selected), "key_points": [u["content"] for u in selected], "concept_ids": concept_ids, "evidence_ids": evidence_ids}
        elif kind == "flashcard":
            payload = {"kind": kind, "flashcard_id": artifact_id, "front": f"What does the source state about {first['concept_name']}?", "back": first["content"], "concept_id": first["concept_id"], "difficulty": first["difficulty"], "evidence_ids": evidence_ids}
        elif kind == "mcq":
            payload = {"kind": kind, "question_id": artifact_id, "question_text": f"Select the exact source definition of {first['concept_name']}.", "options": [{"option_id": f"option-{i+1}", "text": unit["content"]} for i, unit in enumerate(selected)], "correct_option_id": "option-1", "explanation": first["content"], "concept_ids": concept_ids, "difficulty": first["difficulty"], "evidence_ids": evidence_ids}
        elif kind == "mindmap":
            # No relationships are invented. Isolated nodes are valid map data.
            unique = {unit["concept_id"]: unit for unit in selected}
            payload = {"kind": kind, "nodes": [{"node_id": unit["concept_id"], "label": unit["content"], "concept_id": unit["concept_id"], "evidence_ids": unit["evidence_ids"]} for unit in unique.values()], "edges": []}
            evidence_ids = list(dict.fromkeys(ref for node in payload["nodes"] for ref in node["evidence_ids"]))
        elif kind == "practice_question":
            payload = {"kind": kind, "question_id": artifact_id, "question_text": f"State the source definition or fact about {first['concept_name']}.", "reference_answer": first["content"], "concept_ids": concept_ids, "difficulty": first["difficulty"], "evidence_ids": evidence_ids}
        else:
            raise fail("unsupported_fixture_task", "Unknown artifact type", "fixture_provider")
        return {"artifact_id": artifact_id, "artifact_type": kind, "payload": payload, "concept_ids": concept_ids, "knowledge_unit_ids": [unit["knowledge_unit_id"] for unit in selected], "evidence_ids": evidence_ids}
