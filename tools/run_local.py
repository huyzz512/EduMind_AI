"""Start/stop the single local EduMind stack: browser3000 -> API8000 -> edumind_db.

Run with the project's virtualenv: python tools/run_local.py start --build
Does not change secrets, create another database, or invoke an LLM request.
"""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "tmp/local-runtime"
SERVICES = {
    "backend": (8000, ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]),
    "pdf": (None, ["-m", "app.workers.pdf"]),
    "v2": (None, ["-m", "app.workers.v2"]),
    "frontend": (3000, [str(ROOT / "frontend/node_modules/next/dist/bin/next"), "start", "--hostname", "127.0.0.1", "--port", "3000"]),
}


def listening(port):
    with socket.socket() as probe:
        probe.settimeout(.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


def process_command(pid):
    if os.name != "nt":
        try:
            return Path(f"/proc/{pid}/cmdline").read_bytes().replace(b"\0", b" ").decode()
        except FileNotFoundError:
            return ""
    # PID is parsed as an integer; no shell text or credentials are interpolated.
    result = subprocess.run(["powershell", "-NoProfile", "-Command",
        f"(Get-CimInstance Win32_Process -Filter \"ProcessId = {int(pid)}\").CommandLine"],
        capture_output=True, text=True, encoding="utf-8")
    return result.stdout.strip()


def stop():
    for name in reversed(SERVICES):
        record = RUNTIME / f"{name}.json"
        if not record.exists():
            continue
        data = json.loads(record.read_text())
        command = process_command(data["pid"])
        if command:
            expected = SERVICES[name][1][1] if name != "frontend" else "next"
            if str(ROOT).lower() not in command.lower() or expected not in command:
                raise RuntimeError(f"Refusing to stop an unrelated process recorded as {name}")
            if os.name == "nt":
                subprocess.run(["powershell", "-NoProfile", "-Command", f"Stop-Process -Id {int(data['pid'])} -ErrorAction Stop"], check=True, capture_output=True)
            else:
                import signal
                os.kill(data["pid"], signal.SIGTERM)
        record.unlink()
        print(f"Stopped {name}", flush=True)


def start(build):
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from app.core.config import get_settings
    from alembic import command
    from alembic.config import Config
    settings = get_settings()
    if settings.environment != "development":
        raise RuntimeError("This launcher is for local development")
    url = make_url(settings.database_url)
    if url.database != "edumind_db" or settings.upload_dir.resolve() != ROOT / "backend/uploads":
        raise RuntimeError("Use the shared edumind_db and backend/uploads configuration")
    for name, (port, _) in SERVICES.items():
        if port and listening(port):
            raise RuntimeError(f"Port {port} is occupied; stop the previous local/Docker application before starting {name}")
    engine = create_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        raise RuntimeError("Shared PostgreSQL is unavailable; start compose.db.yml first") from None
    finally:
        engine.dispose()
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "database/migrations"))
    command.upgrade(config, "head")
    environment = os.environ.copy()
    environment.update(BACKEND_INTERNAL_URL="http://127.0.0.1:8000", NEXT_PUBLIC_API_BASE_URL="/api/v1",
        OMP_NUM_THREADS="2", MKL_NUM_THREADS="2", TOKENIZERS_PARALLELISM="false")
    if build:
        npm = "npm.cmd" if os.name == "nt" else "npm"
        subprocess.run([npm, "run", "build"], cwd=ROOT / "frontend", env=environment, check=True)
    if not (ROOT / "frontend/.next/BUILD_ID").exists():
        raise RuntimeError("Frontend production build missing; run start --build")
    RUNTIME.mkdir(parents=True, exist_ok=True)
    for name, (port, args) in SERVICES.items():
        executable = "node" if name == "frontend" else sys.executable
        with (RUNTIME / f"{name}.stdout.log").open("ab") as out, (RUNTIME / f"{name}.stderr.log").open("ab") as err:
            flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
            process = subprocess.Popen([executable, *args], cwd=ROOT / ("frontend" if name == "frontend" else "backend"),
                env=environment, stdin=subprocess.DEVNULL, stdout=out, stderr=err, creationflags=flags)
        (RUNTIME / f"{name}.json").write_text(json.dumps({"pid": process.pid, "port": port}), encoding="utf-8")
        print(f"Started {name} (PID {process.pid})", flush=True)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urlopen("http://127.0.0.1:3000/api/v1/health/db", timeout=2) as response:
                if response.status == 200:
                    print("Web: http://127.0.0.1:3000", flush=True)
                    return
        except (URLError, OSError):
            pass
        time.sleep(.5)
    raise RuntimeError("Stack did not become ready; inspect tmp/local-runtime/*.stderr.log")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("start", "stop", "restart", "status"))
    parser.add_argument("--build", action="store_true", help="Build frontend with the single API proxy before starting")
    args = parser.parse_args()
    try:
        if args.action == "status":
            for name, (port, _) in SERVICES.items():
                record = RUNTIME / f"{name}.json"
                alive = record.exists() and bool(process_command(json.loads(record.read_text())["pid"]))
                print(f"{name}: {'running' if alive else 'stopped'}" + (f" (port {port})" if port else ""))
        else:
            if args.action in {"stop", "restart"}:
                stop()
            if args.action in {"start", "restart"}:
                start(args.build)
    except Exception as error:
        # Driver/subprocess exceptions may include secret connection parameters.
        if isinstance(error, RuntimeError):
            print(str(error), file=sys.stderr)
        else:
            print(f"Local startup failed ({type(error).__name__}); inspect the local logs", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
