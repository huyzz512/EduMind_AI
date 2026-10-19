"""Read-only smoke tests against a RUNNING local API, no database mutations.

Run: python -m scripts.smoke_step11 --base-url http://127.0.0.1:8000
This does not create accounts, upload files, run migrations, or call external AI.
"""
import argparse
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def check(base: str, path: str, expected: int) -> bool:
    try:
        with urlopen(Request(base + path, method="GET"), timeout=5) as response:
            status = response.status
            headers = response.headers
    except HTTPError as e:
        status = e.code
        headers = e.headers
    except URLError as e:
        print(f"FAIL {path}: backend unreachable ({type(e.reason).__name__})")
        return False
    # Only print status and harmless diagnostics; never print response bodies.
    secure = headers.get("X-Content-Type-Options") == "nosniff"
    request_id = bool(headers.get("X-Request-ID"))
    ok = status == expected and secure and request_id
    print(f"{'PASS' if ok else 'FAIL'} {path}: HTTP {status} expected {expected}; headers={secure and request_id}")
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description="EduMind Step 11 read-only HTTP smoke tests")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--check-db", action="store_true", help="Also check PostgreSQL readiness")
    args = parser.parse_args()
    base = args.base_url.rstrip("/")
    if not base.startswith("http://127.0.0.1:") and not base.startswith("http://localhost:"):
        parser.error("Smoke tests are restricted to localhost, to avoid accidentally probing another server")
    tests = [("/api/v1/health", 200), ("/api/v1/auth/me", 401)]
    if args.check_db:
        tests.append(("/api/v1/health/db", 200))
    success = all(check(base, path, expected) for path, expected in tests)
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main())
