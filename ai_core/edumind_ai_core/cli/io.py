"""Explicit UTF-8 JSON/JSONL inputs and exclusive output files."""

import json
from pathlib import Path

from pydantic import BaseModel


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def read_records(path: Path) -> list:
    if path.suffix.lower() == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    data = read_json(path)
    if not isinstance(data, list):
        raise ValueError("Expected a JSON array or JSONL records")
    return data


def jsonable(value):
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, dict):
        return {key: jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


def write_output(path: Path, data) -> None:
    # Never replace another run's artifacts, including when user reuses a path.
    with path.open("x", encoding="utf-8") as stream:
        if path.suffix.lower() == ".jsonl":
            for record in data:
                stream.write(json.dumps(jsonable(record), ensure_ascii=False, allow_nan=False) + "\n")
        else:
            json.dump(jsonable(data), stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")


def write_text(path: Path, content: str) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(content)
