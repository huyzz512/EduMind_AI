"""Step 11: structured HTTP access log without body, headers, raw URL or user input.

No SQL, PDF text, user email, JWT, IP or query strings are logged.
Log shipping/retention must be configured by infrastructure in a real deployment.
"""
from datetime import datetime, timezone
import json
import logging
import sys
from typing import Any

SAFE_FIELDS = {"request_id", "method", "route", "status_code", "duration_ms", "exception_type",
               "job_id", "stage", "error_code", "page_count", "chunk_count"}


class SafeJsonFormatter(logging.Formatter):
    """Only serialize explicitly allowlisted diagnostic fields."""

    def format(self, record: logging.LogRecord) -> str:
        fields: dict[str, Any] = getattr(record, "safe_fields", {})
        output = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "event": record.msg if isinstance(record.msg, str) else "event",
        }
        if isinstance(fields, dict):
            for key in SAFE_FIELDS:
                if key in fields and isinstance(fields[key], (str, int, float)):
                    output[key] = fields[key]
        return json.dumps(output, ensure_ascii=False, separators=(",", ":"))


def configure_access_logger(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("edumind.access")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False
    if not any(getattr(h, "_edumind_access_handler", False) for h in logger.handlers):
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(SafeJsonFormatter())
        handler._edumind_access_handler = True  # type: ignore[attr-defined]
        logger.addHandler(handler)
    return logger
