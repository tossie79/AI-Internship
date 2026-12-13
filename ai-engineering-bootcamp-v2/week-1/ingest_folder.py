#!/usr/bin/env python3
"""Batch ingest: POST every .txt / .md file in a folder to /ingest (document_id = file name).

Usage:
  python ingest_folder.py docs/northwind
  python ingest_folder.py docs/northwind --base-url https://YOUR-SERVICE.onrender.com
"""

import argparse
import re
import sys
from pathlib import Path

import httpx


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    args = parser.parse_args()

    # Skip READMEs: corpus READMEs describe the docs (and can leak answers) rather than being docs.
    files = sorted(
        p
        for p in args.folder.rglob("*")
        if p.suffix.lower() in {".txt", ".md"} and p.stem.lower() != "readme"
    )
    if not files:
        print(f"No .txt/.md files in {args.folder}")
        return 1

    failed = 0
    for path in files:
        # Match the API's document_id pattern: letters, digits, '.', '_', '-'.
        document_id = re.sub(r"[^A-Za-z0-9._-]+", "-", path.stem).strip("-")
        payload = {"text": path.read_text(encoding="utf-8"), "document_id": document_id, "source": path.name}
        response = httpx.post(f"{args.base_url.rstrip('/')}/ingest", json=payload, timeout=120.0)
        if response.status_code == 200:
            print(f"  [OK]   {document_id}: {response.json()['chunks_upserted']} chunks")
        else:
            failed += 1
            print(f"  [FAIL] {document_id}: HTTP {response.status_code} {response.text[:200]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
