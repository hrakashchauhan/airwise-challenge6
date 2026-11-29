#!/usr/bin/env python3
"""Check approximate source file size intended for the public GitHub submission.

Run after staging/adding intended source files. Historical ZIP snapshots are kept in
this full planning pack but intentionally ignored in the public code repository.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT_BYTES = 10_000_000  # Competition asks for <10 MB.
TARGET_BYTES = 9_000_000  # Internal safety target.


def tracked_and_untracked_files() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        paths = [p.decode("utf-8", errors="surrogateescape") for p in result.stdout.split(b"\0") if p]
        return [ROOT / p for p in paths if (ROOT / p).is_file()]
    except (FileNotFoundError, subprocess.CalledProcessError):
        excluded_parts = {
            ".git", "node_modules", ".venv", "venv", "__pycache__", "dist", ".vite",
            "coverage", "playwright-report", "test-results", "legacy_source_packages",
        }
        excluded_suffixes = {".pyc", ".pyo", ".log", ".dump", ".backup", ".bak"}
        files: list[Path] = []
        for path in ROOT.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(ROOT)
            if any(part in excluded_parts for part in relative.parts):
                continue
            if path.suffix.lower() in excluded_suffixes or path.name == ".env":
                continue
            files.append(path)
        return files


def main() -> int:
    files = tracked_and_untracked_files()
    total = sum(p.stat().st_size for p in files)
    print(f"Candidate Git working-tree file total: {total:,} bytes ({total / 1_000_000:.2f} MB)")
    print(f"Competition limit: < {LIMIT_BYTES:,} bytes (10 MB)")
    print(f"Internal target: <= {TARGET_BYTES:,} bytes (9 MB)")
    if total >= LIMIT_BYTES:
        print("FAIL: reduce the public repository payload before submission.")
        return 1
    if total > TARGET_BYTES:
        print("WARNING: below the stated limit, but above the internal safety target.")
    else:
        print("PASS: under the internal 9 MB safety target.")
    # Estimate the local Git object database after commits; this catches large deleted files
    # that remain in history. GitHub's displayed size remains the final authority.
    try:
        objects = subprocess.run(
            ["git", "count-objects", "-v"], cwd=ROOT, check=True,
            capture_output=True, text=True,
        ).stdout
        metrics = {}
        for line in objects.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                metrics[key.strip()] = value.strip()
        loose_kb = int(metrics.get("size", "0"))
        packed_kb = int(metrics.get("size-pack", "0"))
        object_bytes = (loose_kb + packed_kb) * 1024
        print(f"Approximate Git object storage: {object_bytes:,} bytes ({object_bytes / 1_000_000:.2f} MB)")
        if object_bytes >= LIMIT_BYTES:
            print("WARNING: Git object storage is at/above 10 MB; inspect history before submission.")
        elif object_bytes > TARGET_BYTES:
            print("WARNING: Git object storage exceeds the 9 MB internal target.")
    except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
        print("Git history estimate unavailable (run this inside the application Git repository).")
    print("Final authority: check the remote public GitHub repository and the competition portal's size result.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
