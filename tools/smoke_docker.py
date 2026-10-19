"""Read-only smoke test: local endpoints, proxy, db health, auth protection."""
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CHECKS = [
    ("http://127.0.0.1:3000/", 200),
    ("http://127.0.0.1:3000/api/v1/health", 200),
    ("http://127.0.0.1:3000/api/v1/health/db", 200),
    ("http://127.0.0.1:3000/api/v1/auth/me", 401),
    ("http://127.0.0.1:8000/api/v1/health/db", 200),
]


def run() -> int:
    failed = False
    for url, expected in CHECKS:
        try:
            with urlopen(Request(url, headers={"User-Agent": "EduMind-Smoke/1"}), timeout=6) as response:
                status = response.status
                request_id = response.headers.get("X-Request-ID", "")
        except HTTPError as exc:
            status = exc.code
            request_id = exc.headers.get("X-Request-ID", "")
        except (URLError, TimeoutError, OSError) as exc:
            print(f"FAIL {url}: connection unavailable ({type(exc).__name__})")
            failed = True
            continue
        ok = status == expected and ("/api/v1/" not in url or bool(request_id))
        print(f"{'PASS' if ok else 'FAIL'} {url}: HTTP {status} expected {expected}; request-id={bool(request_id)}")
        failed |= not ok
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(run())
