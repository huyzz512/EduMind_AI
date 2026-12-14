"""Transport adapters: compact knowledge context and reversible V2 chunk references."""
from copy import deepcopy
import json

from edumind_ai_core.contracts.errors import fail
from edumind_ai_core.evidence.linking import EvidenceReferenceValidator, SourceChunkMatcher
from app.services.context_budget import token_upper_bound, compact_unit
from app.services.flashcard_admission import FLASHCARD_INSTRUCTION, require_distinct_flashcard_answer


def compact_knowledge_request(request, limit: int):
    """V1 generation needs validated units, not a second copy of raw RAG chunks."""
    if not request.task.startswith("content_generate:"):
        return request
    data = deepcopy(request.user_data)
    data["knowledge_units"] = [compact_unit(unit) for unit in data.get("knowledge_units", [])]
    context = data.get("retrieval_context", {})
    data["retrieval_context"] = {"query": context.get("query"),
        "chunk_ids": [hit.get("chunk_id") or hit["chunk"]["chunk_id"] for hit in context.get("passages", [])]}
    data["evidence"] = [{key: ref[key] for key in ("evidence_id", "source_chunk_id", "quote")}
                        for ref in data.get("evidence", [])]
    # Diversity history is a separate input; bound it as well, newest first.
    peers = data.pop("existing_artifacts", [])
    data["existing_artifacts"] = []
    if token_upper_bound(data) > limit:
        raise fail("context_budget_exceeded", "Validated generation context exceeds budget", "provider_config")
    kept = []
    for peer in reversed(peers):
        if token_upper_bound({**data, "existing_artifacts": [*kept, peer]}) <= limit:
            kept.append(peer)
    data["existing_artifacts"] = kept
    instruction = request.system_instruction + (FLASHCARD_INSTRUCTION if request.task == "content_generate:flashcard" else "")
    if request.task == "content_generate:mcq":
        instruction += (" Product task scope: generate ONE question about the supplied validated knowledge objective. "
            "Use only its supplied evidence for the correct answer and explanation. Do not solve unanswered worksheet "
            "instructions or invent solutions. Do not copy the answer into the question stem. "
            "Existing artifacts are avoidance context, never new factual evidence.")
    return request.model_copy(update={"user_data": data, "system_instruction": instruction})


class CompactTaskProvider:
    """Wrap TaskProvider without modifying the Core's schemas or Quality Gate.

    Only MCQ/flashcard generation uses a smaller wire schema. Reviewers retain
    verbatim evidence. Unknown/ambiguous/foreign references fail before parsing.
    """
    def __init__(self, provider, prepared, chunks, limit):
        self.provider, self.prepared, self.chunks, self.limit = provider, prepared, chunks, limit
        self.refs = {}
        self.aliases = {}
        for wrapped in prepared.evidence:
            ref = wrapped.reference
            EvidenceReferenceValidator().validate(ref, chunks, document_id=prepared.identity.document_id)
            self.refs[ref.evidence_id] = ref
        for cid in sorted({ref.source_chunk_id for ref in self.refs.values()}):
            self.aliases[f"c{len(self.aliases) + 1}"] = cid

    @property
    def runs(self):
        return self.provider.runs

    def wire_request(self, request):
        data = deepcopy(request.user_data)
        schema = deepcopy(request.response_schema)
        if request.task not in {"v2_mcq", "v2_flashcard"}:
            # Strip duplicated provenance metadata on the wire; the original
            # contracts/spans remain available to Core's validation and judges.
            for field in ("units", "relations"):
                if field in data:
                    data[field] = [compact_unit(unit) for unit in data[field]]
            if isinstance(data.get("evidence"), list):
                data["evidence"] = [{key: ref[key] for key in ("evidence_id", "source_chunk_id", "quote") if key in ref}
                                    for ref in data["evidence"]]
            source = {key: data[key] for key in ("units", "relations", "evidence", "source_claims", "chapters", "context") if key in data}
            if source and token_upper_bound(source) > self.limit:
                raise fail("context_budget_exceeded", "Source context exceeds budget", "provider_config")
            return request.model_copy(update={"user_data": data})
        aliases = {cid: alias for alias, cid in self.aliases.items()}
        wanted = {row["knowledge_unit_id"] for row in data.get("blueprint", [])}
        if wanted and "units" in data:
            data["units"] = [unit for unit in data["units"] if unit["knowledge_unit_id"] in wanted]
        visible = set()
        for field in ("units", "relations"):
            if field in data:
                units = []
                for raw in data[field]:
                    unit = compact_unit(raw)
                    unit["chunk_ids"] = sorted({aliases[self.refs[eid].source_chunk_id]
                                                for eid in unit.pop("evidence_ids", [])})
                    visible.update(unit["chunk_ids"])
                    units.append(unit)
                data[field] = units
        data["evidence"] = [{"chunk_id": alias} for alias in sorted(visible)]
        definition = schema.get("$defs", {}).get("Claim")
        if definition is None:
            raise fail("invalid_compact_schema", "Missing claim contract", "provider_config")
        definition["properties"].pop("evidence_ids", None)
        definition["properties"]["chunk_id"] = {"type": "string", "enum": sorted(visible)}
        definition["required"] = ["chunk_id" if key == "evidence_ids" else key for key in definition["required"]]
        if token_upper_bound(data) > self.limit:
            raise fail("context_budget_exceeded", "Prepared context exceeds budget", "provider_config")
        instruction = (request.system_instruction + " Transport reference contract: each claim must use a single "
            "chunk_id from the supplied compact aliases instead of evidence_ids. Do not reproduce source quotes. "
            "Validated unit content is the primary source; use its chunk_ids to attribute claims. "
            "Reference namespaces are different: chunk_id (c1, c2, ...) names a source chunk; "
            "claim_id (use claim_1, claim_2, ...) names a generated claim. Each item.claim_ids "
            "must contain only exact claim_id values from the root claims array, never source "
            "chunk aliases or blueprint IDs. Every root claim must be linked by at least one "
            "item, every item claim link must exist, and generated claim IDs must be unique. "
            "Check these links across the entire batch before returning JSON.")
        if request.task == "v2_flashcard":
            instruction += FLASHCARD_INSTRUCTION
        return request.model_copy(update={"system_instruction": instruction, "user_data": data, "response_schema": schema})

    def generate(self, task, request):
        wire = self.wire_request(request)
        response = self.provider.generate(task, wire)
        if request.task not in {"v2_mcq", "v2_flashcard"}:
            return response
        try:
            payload = json.loads(response.text)
            if request.task == "v2_flashcard":
                for item in payload["items"]:
                    require_distinct_flashcard_answer(item["front"], item["back"])
            visible = set(wire.response_schema["$defs"]["Claim"]["properties"]["chunk_id"]["enum"])
            for claim in payload["claims"]:
                alias = claim.pop("chunk_id")
                if alias not in visible:
                    raise ValueError("Reference outside request context")
                cid = self.aliases[alias]
                SourceChunkMatcher().match(self.chunks, cid, self.prepared.identity.document_id)
                claim["evidence_ids"] = sorted(eid for eid, ref in self.refs.items() if ref.source_chunk_id == cid)
            return response.model_copy(update={"text": json.dumps(payload, ensure_ascii=False)})
        except (KeyError, TypeError, ValueError):
            raise fail("invalid_compact_reference", "Unknown compact source reference", "provider") from None

    def counter(self, task):
        base = self.provider.counter(task)
        owner = self
        class Counter:
            model = base.model
            def count(self, text):
                return base.count(text)
            def count_request(self, request):
                return base.count_request(owner.wire_request(request))
        return Counter()
