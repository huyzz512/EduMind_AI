"""Fail safely when tracked files contain likely credentials.

The scanner reports only detector names and file locations. It never prints a
matched value, so CI logs cannot become a second secret leak.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import subprocess
import sys


TOKEN_PATTERNS = {
    "google_api_key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "github_token": re.compile(r"(?:gh[pousr]_[0-9A-Za-z]{30,}|github_pat_[0-9A-Za-z_]{20,})"),
    "aws_access_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "openai_style_key": re.compile(r"sk-[0-9A-Za-z_-]{20,}"),
}
SENSITIVE_ENV_NAME = re.compile(
    r"(?i)(?:^|_)(?:API_KEY|SECRET|SECRET_KEY|PASSWORD|ACCESS_TOKEN|"
    r"REFRESH_TOKEN|PRIVATE_KEY|CLIENT_SECRET|CREDENTIAL|CREDENTIALS)$"
)
PLACEHOLDER = re.compile(
    r"(?i)(?:replace|change|example|placeholder|dummy|test-only|development-only|"
    r"your[-_ ]|<[^>]+>|\$\{|not-a-real|do-not-use)"
)


def git(*args: str) -> str:
    return subprocess.check_output(
        ["git", *args], text=True, encoding="utf-8", errors="replace"
    )


def is_env_path(path: str) -> bool:
    name = Path(path).name.lower()
    return name == ".env" or name.startswith(".env.") or ".env" in name


def is_template(path: str) -> bool:
    return Path(path).name.lower().endswith(".example")


def scan_text(path: str, text: str, *, revision: str = "WORKTREE") -> list[str]:
    findings: list[str] = []
    if is_env_path(path) and not is_template(path):
        findings.append(f"{revision} {path}: tracked_private_env_file")
    for line_number, line in enumerate(text.splitlines(), 1):
        for detector, pattern in TOKEN_PATTERNS.items():
            if pattern.search(line):
                findings.append(f"{revision} {path}:{line_number} {detector}")
        if is_env_path(path) and not line.lstrip().startswith("#"):
            match = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$", line)
            if match and SENSITIVE_ENV_NAME.search(match.group(1)):
                value = match.group(2).strip().strip("\"'")
                if value and not PLACEHOLDER.search(value):
                    findings.append(
                        f"{revision} {path}:{line_number} non_placeholder_{match.group(1)}"
                    )
    return findings


def scan_worktree() -> list[str]:
    findings: list[str] = []
    for path in git("ls-files").splitlines():
        file_path = Path(path)
        if not file_path.is_file():
            continue
        try:
            text = file_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        findings.extend(scan_text(path, text))
    return findings


def scan_history() -> list[str]:
    findings: list[str] = []
    for revision in git("rev-list", "--all").splitlines():
        short = revision[:8]
        paths = git("ls-tree", "-r", "--name-only", revision).splitlines()
        for path in paths:
            if not is_env_path(path):
                continue
            try:
                text = git("show", f"{revision}:{path}")
            except subprocess.CalledProcessError:
                continue
            findings.extend(scan_text(path, text, revision=short))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", action="store_true")
    args = parser.parse_args()
    findings = scan_worktree()
    if args.history:
        findings.extend(scan_history())
    findings = sorted(set(findings))
    if findings:
        print("Secret scan failed; matched values are intentionally redacted:")
        print("\n".join(findings))
        return 1
    print("Secret scan passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
