"""Independent AI Core commands: PDF, knowledge, retrieval, quality and research."""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from edumind_ai_core.config import AIConfig
from edumind_ai_core.contracts.dataset import DatasetDocument, DatasetManifest
from edumind_ai_core.contracts.documents import DocumentReference, ParsedDocument
from edumind_ai_core.dataset import load_dataset_manifest, validate_dataset_manifest
from edumind_ai_core.dataset.validation import DataPreparationReport
from edumind_ai_core.cli.commands import register_commands, execute
from edumind_ai_core.contracts.errors import AICoreError
from edumind_ai_core.parsing import ParserError
from edumind_ai_core.contracts.catalog import SCHEMA_MODELS, contract_examples

def main(argv: list[str] | None = None) -> int:
    """Return 2 for invalid input/I/O, 1 for metadata errors, otherwise 0."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate-manifest", help="Inspect manifest metadata only")
    validate.add_argument("manifest", type=Path)
    validate.add_argument("--output", type=Path, help="Optional report JSON file")
    export = commands.add_parser("export-schemas", help="Export current AI JSON Schemas")
    export.add_argument("--output", type=Path, required=True)
    export.add_argument("--with-examples", action="store_true", help="Generate twelve developer-fixture integration payloads")
    register_commands(commands)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command not in {"export-schemas", "validate-manifest"}:
            return execute(arguments)
        if arguments.command == "export-schemas":
            arguments.output.mkdir(parents=True, exist_ok=True)
            for model in SCHEMA_MODELS:
                schema = json.dumps(model.model_json_schema(), ensure_ascii=False, indent=2, sort_keys=True)
                (arguments.output / f"{model.__name__}.schema.json").write_text(schema + "\n", encoding="utf-8")
            if arguments.with_examples:
                examples = arguments.output / "examples"
                examples.mkdir(exist_ok=True)
                for name, value in contract_examples().items():
                    (examples / f"{name}.example.json").write_text(value.model_dump_json(indent=2) + "\n", encoding="utf-8")
            return 0
        report = validate_dataset_manifest(load_dataset_manifest(arguments.manifest))
        json_report = report.model_dump_json(indent=2)
        if arguments.output:
            arguments.output.write_text(json_report + "\n", encoding="utf-8")
        else:
            print(json_report)
        return 1 if any(issue.severity == "error" for issue in report.issues) else 0
    except ValidationError as error:
        # Never echo source values (which could contain private metadata).
        known_fields = set(DatasetManifest.model_fields) | set(DatasetDocument.model_fields)
        details = error.errors(include_input=False, include_context=False, include_url=False)
        for detail in details:
            detail["loc"] = tuple(
                part if isinstance(part, int) or part in known_fields else "<unknown_field>"
                for part in detail["loc"]
            )
        print(json.dumps({"error": "invalid_manifest" if arguments.command == "validate-manifest" else "invalid_input", "details": details}), file=sys.stderr)
        return 2
    except AICoreError as error:
        print(json.dumps({"error": error.error.code, "stage": error.error.stage}), file=sys.stderr)
        return 2
    except ParserError as error:
        print(json.dumps({"error": error.code.value, "stage": "parsing"}), file=sys.stderr)
        return 2
    except (ValueError, TypeError, RuntimeError, KeyError):
        print('{"error": "invalid_input"}', file=sys.stderr)
        return 2
    except OSError:
        print('{"error": "file_io_error"}', file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
