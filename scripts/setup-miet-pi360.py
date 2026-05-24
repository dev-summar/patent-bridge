#!/usr/bin/env python3
"""
Register (or log in) MIET Jammu university on PatentBridge and sync all PI-360 patents.

  python scripts/setup-miet-pi360.py
  python scripts/setup-miet-pi360.py --base http://localhost:8000/api/v1

Uses MIET_UNIVERSITY_* env vars or defaults for local demo.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

import httpx

DEFAULT_NAME = "Model Institute of Engineering and Technology Jammu"
DEFAULT_EMAIL = "summar.adm@mietjammu.in"
DEFAULT_PASSWORD = "Summar@2002"


def register_or_login(base: str, name: str, email: str, password: str) -> str:
    with httpx.Client(timeout=120.0) as client:
        login = client.post(
            f"{base}/auth/login",
            json={"contact_email": email, "password": password},
        )
        if login.status_code == 200:
            return login.json()["access_token"]

        if login.status_code != 401:
            login.raise_for_status()

        reg = client.post(
            f"{base}/auth/register",
            json={
                "name": name,
                "contact_email": email,
                "password": password,
                "org_type": "University",
                "entity_type": "GovtFunded",
                "domains": [],
                "intent": "sell",
            },
        )
        if reg.status_code == 409:
            raise SystemExit(
                f"Account exists for {email} but password did not match. "
                "Reset password or use correct credentials."
            )
        reg.raise_for_status()
        return reg.json()["access_token"]


def sync_pi360(base: str, token: str) -> dict:
    with httpx.Client(timeout=300.0) as client:
        r = client.post(
            f"{base}/me/patents/sync-pi360",
            headers={"Authorization": f"Bearer {token}"},
        )
        r.raise_for_status()
        return r.json()


def main() -> None:
    parser = argparse.ArgumentParser(description="Setup MIET + PI-360 patent sync")
    parser.add_argument("--base", default="http://localhost:8000/api/v1")
    parser.add_argument("--name", default=os.getenv("MIET_UNIVERSITY_NAME", DEFAULT_NAME))
    parser.add_argument(
        "--email", default=os.getenv("MIET_UNIVERSITY_EMAIL", DEFAULT_EMAIL)
    )
    parser.add_argument(
        "--password",
        default=os.getenv("MIET_UNIVERSITY_PASSWORD", DEFAULT_PASSWORD),
    )
    args = parser.parse_args()

    print(f"PatentBridge: {args.base}")
    print(f"Organisation: {args.name}")
    print(f"Email: {args.email}")

    token = register_or_login(args.base, args.name, args.email, args.password)
    print("Authenticated.")

    summary = sync_pi360(args.base, token)
    print(json.dumps(summary, indent=2))
    print(
        f"\nDone: {summary.get('total_fetched')} from PI-360, "
        f"{summary.get('created')} created, {summary.get('skipped')} skipped, "
        f"{summary.get('failed')} failed."
    )
    print("AI classification and matching continue in the API process after ingest.")


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPStatusError as exc:
        print(exc.response.text, file=sys.stderr)
        sys.exit(1)
