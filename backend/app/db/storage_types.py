"""Lossless NUL-safe persistence; Core text, offsets and hashes never change.

PostgreSQL TEXT/JSONB cannot represent U+0000. Only strings containing it (or
our reserved prefix) are encoded at the database boundary and decoded on load.
Normal rows keep their existing wire/storage representation and SQL types.
"""
import base64
import binascii
from hashlib import sha256
from sqlalchemy import JSON, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import TypeDecorator

PREFIX = "~edumind:utf8:v1~"


def encode_text(value):
    if not isinstance(value, str) or ("\x00" not in value and not value.startswith(PREFIX)):
        return value
    raw = value.encode("utf-8")
    return PREFIX + sha256(raw).hexdigest() + ":" + base64.b64encode(raw).decode("ascii")


def decode_text(value):
    if not isinstance(value, str) or not value.startswith(PREFIX):
        return value
    try:
        digest, encoded = value[len(PREFIX):].split(":", 1)
        raw = base64.b64decode(encoded, validate=True)
        if sha256(raw).hexdigest() == digest:
            return raw.decode("utf-8")
    except (ValueError, UnicodeError, binascii.Error):
        pass
    return value


def map_strings(value, transform):
    if isinstance(value, str):
        return transform(value)
    if isinstance(value, dict):
        return {transform(key) if isinstance(key, str) else key: map_strings(item, transform)
                for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [map_strings(item, transform) for item in value]
    return value


class SourceText(TypeDecorator):
    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encode_text(value)

    def process_result_value(self, value, dialect):
        return decode_text(value)


class SourceJSON(TypeDecorator):
    impl = JSON
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(JSONB() if dialect.name == "postgresql" else JSON())

    def coerce_compared_value(self, op, value):
        # Retain JSON path/index handling used by revision and owner guards.
        return self.impl.coerce_compared_value(op, value)

    def process_bind_param(self, value, dialect):
        return map_strings(value, encode_text)

    def process_result_value(self, value, dialect):
        return map_strings(value, decode_text)


def searchable_text(column):
    """PostgreSQL FTS sees readable source text, never the encoded storage envelope.

    NUL is omitted from the search projection only; ORM source text/offsets remain lossless.
    Validate the envelope before decoding; ordinary legacy rows are untouched.
    """
    from sqlalchemy import and_, case, func, type_coerce
    payload = func.substr(column, len(PREFIX) + 66)
    expected_hash = func.substr(column, len(PREFIX) + 1, 64)
    envelope = and_(column.op("~")("^" + PREFIX + "[a-f0-9]{64}:[A-Za-z0-9+/]*={0,2}$"),
                    func.length(payload) % 4 == 0)
    raw = func.decode(payload, "base64")
    valid_hash = func.encode(func.sha256(raw), "hex") == expected_hash
    # Each match consumes exactly one hex byte; only the NUL byte is omitted.
    hex_text = func.regexp_replace(func.encode(raw, "hex"), "00|(..)", r"\1", "g")
    readable = func.convert_from(func.decode(hex_text, "hex"), "UTF8")
    return type_coerce(case((envelope, case((valid_hash, readable), else_=column)), else_=column), Text())
