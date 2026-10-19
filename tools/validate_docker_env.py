"""Validate local Docker demo secrets without printing their values.

Invoke: python tools/validate_docker_env.py
"""
import re
from pathlib import Path

FILE = Path(__file__).resolve().parents[1] / ".env.docker"


def load_env(path: Path) -> dict[str, str]:
    values = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError("Invalid .env.docker line (missing =)")
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def validate(env: dict[str, str]) -> list[str]:
    errors = []
    password = env.get("POSTGRES_PASSWORD", "")
    jwt = env.get("JWT_SECRET_KEY", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{24,}", password) or "REPLACE" in password.upper() or "CHANGE" in password.upper():
        errors.append("POSTGRES_PASSWORD must be >=24 URL-safe characters [A-Za-z0-9_-].")
    if not jwt or len(jwt) < 32 or "REPLACE" in jwt.upper() or "CHANGE" in jwt.upper():
        errors.append("JWT_SECRET_KEY must be a new random secret of >=32 characters.")
    if env.get("ENVIRONMENT", "development") == "production" and (
        env.get("EMBEDDING_MODE") == "fixture_test" or env.get("LLM_MODE") == "fixture_test"
    ):
        errors.append("Fixture AI modes are forbidden in production.")
    return errors


if __name__ == "__main__":
    if not FILE.is_file():
        raise SystemExit("MISSING .env.docker. Run: copy .env.docker.example .env.docker")
    failures = validate(load_env(FILE))
    if failures:
        for message in failures:
            print("ERROR:", message)
        raise SystemExit(1)
    print("OK: Docker environment variables validated (values hidden).")
