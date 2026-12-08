"""CLI utility to mint development JWTs for manual API testing."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

from heilkom.auth import mint_hs256_token, mint_rs256_token


def main() -> None:
    parser = argparse.ArgumentParser(description="Mint a HeilKom development JWT")
    parser.add_argument("--tenant", required=True)
    parser.add_argument("--actor", required=True)
    parser.add_argument("--role", required=True)
    parser.add_argument("--purpose", required=True)
    parser.add_argument("--expires-in", type=int, default=3600)
    parser.add_argument("--mode", default="HS256", choices=["HS256", "RS256"])
    parser.add_argument("--issuer", default=os.getenv("HEILKOM_JWT_ISSUER", "heilkom"))
    parser.add_argument("--audience", default=os.getenv("HEILKOM_JWT_AUDIENCE", "heilkom-api"))
    parser.add_argument("--secret", default=os.getenv("HEILKOM_JWT_SECRET", ""))
    parser.add_argument(
        "--private-jwk-path",
        help="Path to private RSA JWK (requires n,e,d and optional kid) for RS256 mode",
    )
    args = parser.parse_args()

    exp = int((datetime.now(timezone.utc) + timedelta(seconds=args.expires_in)).timestamp())
    claims = {
        "tid": args.tenant,
        "sub": args.actor,
        "role": args.role,
        "purpose": args.purpose,
        "iss": args.issuer,
        "aud": args.audience,
        "exp": exp,
    }

    if args.mode == "HS256":
        if len(args.secret) < 32:
            raise ValueError("Provide --secret or HEILKOM_JWT_SECRET with at least 32 characters")
        token = mint_hs256_token(
            secret=args.secret,
            claims=claims,
        )
    else:
        if not args.private_jwk_path:
            raise ValueError("--private-jwk-path is required in RS256 mode")
        private_jwk = json.loads(Path(args.private_jwk_path).read_text(encoding="utf-8"))
        if not isinstance(private_jwk, dict):
            raise ValueError("private JWK file must contain a JSON object")
        token = mint_rs256_token(
            private_jwk=private_jwk,
            claims=claims,
        )
    print(token)


if __name__ == "__main__":
    main()
