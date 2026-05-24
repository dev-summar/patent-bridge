#!/usr/bin/env python3
"""
Import university patents (title + abstract) into PatentBridge.

1. Register university account on http://localhost:8000 (intent=sell).
2. Export patents from your API to JSON (see data/university-patents.example.json).
3. Login and copy JWT from browser localStorage key patentbridge_token, or use email/password below.

Usage:
  python scripts/import-university-patents.py --email you@uni.in --password YourPass123 --file data/patents.json
  python scripts/import-university-patents.py --token eyJ... --file data/patents.json
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

DEFAULT_BASE = "http://localhost:8000/api/v1"


def http_json(method: str, url: str, body: dict | None = None, token: str | None = None) -> dict:
    data = None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {e.code}: {detail}") from e


def login(base: str, email: str, password: str) -> str:
    out = http_json(
        "POST",
        f"{base}/auth/login",
        {"contact_email": email, "password": password},
    )
    return out["access_token"]


def chunk(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def main() -> None:
    parser = argparse.ArgumentParser(description="Bulk-import university patents")
    parser.add_argument("--base", default=DEFAULT_BASE, help="API base URL")
    parser.add_argument("--file", required=True, help="JSON file with patents array")
    parser.add_argument("--token", help="JWT access token")
    parser.add_argument("--email", help="Login email if no token")
    parser.add_argument("--password", help="Login password if no token")
    parser.add_argument("--batch", type=int, default=50, help="Patents per API call (max 200)")
    args = parser.parse_args()

    with open(args.file, encoding="utf-8") as f:
        doc = json.load(f)
    patents = doc.get("patents", doc if isinstance(doc, list) else [])
    if not patents:
        raise SystemExit("No patents in file. Expected { \"patents\": [ {...}, ... ] }")

    token = args.token
    if not token:
        if not args.email or not args.password:
            raise SystemExit("Provide --token or --email and --password")
        token = login(args.base, args.email, args.password)

    total_created = total_skipped = total_failed = 0
    for batch_num, batch in enumerate(chunk(patents, min(args.batch, 200)), start=1):
        print(f"Batch {batch_num}: {len(batch)} patents...")
        result = http_json(
            "POST",
            f"{args.base}/me/patents/bulk-ingest",
            {"patents": batch},
            token=token,
        )
        total_created += result["created"]
        total_skipped += result["skipped"]
        total_failed += result["failed"]
        print(
            f"  created={result['created']} skipped={result['skipped']} failed={result['failed']}"
        )

    print(
        f"\nDone. created={total_created} skipped={total_skipped} failed={total_failed}\n"
        "Wait for in-process AI background tasks to finish, then log in as startup (buy) and open Matches."
    )


if __name__ == "__main__":
    main()
