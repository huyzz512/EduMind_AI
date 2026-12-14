from hashlib import sha256
import pytest
import os
from sqlalchemy import Column, Integer, MetaData, Table, select, func, literal_column
from app.db.storage_types import PREFIX, SourceJSON, SourceText, encode_text, decode_text, map_strings, searchable_text
from app.services.text_display import sanitize_extracted_text
from test_worker_postgres import postgres_engine

@pytest.mark.parametrize("value", ["", None, "Phép nhân", "A\x00B × 3", PREFIX+"literal", "😀\x00"])
def test_storage_codec_preserves_original_utf8_and_prefix_literals(value):
    encoded=encode_text(value)
    assert encoded is None or "\x00" not in encoded
    assert decode_text(encoded)==value
    assert encode_text("plain")=="plain"


def test_json_roundtrip_keeps_types_keys_and_source_offsets():
    value={"quote":"A\x00B", "source\x00key":[True,None,3,1.5,{"start":1,"end":3}], "literal":PREFIX+"x"}
    encoded=map_strings(value,encode_text)
    assert map_strings(encoded,decode_text)==value
    assert decode_text(PREFIX+"not-a-serialized-value")==PREFIX+"not-a-serialized-value"
    assert "\x00" not in sanitize_extracted_text("A\x00B")
    assert value["quote"]=="A\x00B"
    from app.services.document_quality import page_observation
    from types import SimpleNamespace
    observation=page_observation(SimpleNamespace(raw_text="A\x00B",diagnostics={},needs_ocr=False,page_number=1))
    assert observation["broken_character_count"]==1 and observation["character_integrity"]<1
    assert "broken_font_characters" in observation["warnings"]


@pytest.mark.skipif(not os.environ.get("EDUMIND_TEST_POSTGRES_BIN"), reason="Opt-in isolated PostgreSQL")
def test_postgres_lossless_text_jsonb_and_revision_queries(postgres_engine):
    metadata=MetaData()
    table=Table("test_lossless_nul_source",metadata,Column("id",Integer,primary_key=True),
                Column("raw",SourceText()),Column("payload",SourceJSON()))
    metadata.create_all(postgres_engine)
    original="Trang 3 😀 phép nhân\x00"
    payload={"source_revision_sha256":"a"*64,"quote":original,"span":[0,len(original)]}
    try:
        with postgres_engine.begin() as connection:
            connection.execute(table.insert().values(id=1,raw=original,payload=payload))
            row=connection.execute(select(table).where(table.c.payload["source_revision_sha256"].as_string()=="a"*64)).one()
            assert row.raw==original and row.payload==payload
            assert sha256(row.raw.encode()).hexdigest()==sha256(original.encode()).hexdigest()
            assert row.raw[row.payload["span"][0]:row.payload["span"][1]]==row.payload["quote"]
            raw=connection.exec_driver_sql("SELECT raw, payload::text FROM test_lossless_nul_source").one()
            assert "\x00" not in raw[0] and "\x00" not in raw[1]
            projected=connection.scalar(select(searchable_text(table.c.raw)))
            assert projected==original.replace("\x00", "")
            config=literal_column("'simple'::regconfig")
            matched=connection.scalar(select(table.c.id).where(func.to_tsvector(config, searchable_text(table.c.raw)).op("@@")(func.plainto_tsquery(config,"phép nhân"))))
            assert matched==1
    finally:
        metadata.drop_all(postgres_engine)
