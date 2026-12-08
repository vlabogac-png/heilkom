from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from heilkom.auth import AuthSettings, JwtAuthVerifier, mint_hs256_token, mint_rs256_token
from heilkom.errors import ApiError


_KEY1_PRIVATE = {
    "kty": "RSA",
    "kid": "k1",
    "n": "paO_571NMwFw85S2PEJ8a9Ta8M5q1ZeqvQey6nM_YjVeQWtS30PotlndqwdTVQe6tpG8EJXAGoe8UylurjnAMLjyX9glhc4qteTZL00QDjkO3nx1RnCGFV-gEcwUMBBLraahfjDZLU7aoauQXp7SrzhnVseuV1P1k-j6NnTm29E",
    "e": "AQAB",
    "d": "iK99ED3Nc9avn8HLNCTlSZKH7YlY7dNPaNfuk7vwxRknI7Lt2yHN6pRz8MuFv7g2IqxWVhVNRldWWAXruMgdSINXn5C-e4ZzXsaEGfAlpVbXtoG9FIW97lG4jtMyfu3ZdAd38bwCevysNOJIUt-Dfb6270q1MAzjC-ytWD4Bb7U",
}

_KEY2_PRIVATE = {
    "kty": "RSA",
    "kid": "k2",
    "n": "5d-0bhDdcBnamn6UsULAGpGTsus2FLLU14eluMFhgNOAzX9P9q0I8Z32ouwrIfgxGFy8PIgds3yyA81c8_1_mx4h0Sd1HMQ8vSJI0cHoPKb-TeSBhIUyYBnEa1HEB6IAF7T9Ls48B4Rg3E25iFKkW9FCZNZqgsp3ZhKU2UW920M",
    "e": "AQAB",
    "d": "w-2HSSUAyJKQu4vWSrvdJwgbvq0yPDQsq8PHYZEZ_QbIyt6Plm3nqKD93eGz5dE4b05jdqiBwEExLYJ1jtTrU_qulKmZ0v3r85hubavcH7TYi1NgRo_KXfJL3fWYXSAedMdsduvqwtPwBQdhR9vjb-d82eWxRDK6j5hcJZvhXDk",
}


def _public_jwk(private_jwk: dict[str, str]) -> dict[str, str]:
    return {
        "kty": "RSA",
        "kid": private_jwk["kid"],
        "alg": "RS256",
        "use": "sig",
        "n": private_jwk["n"],
        "e": private_jwk["e"],
    }


class JwksAuthTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = datetime(2026, 2, 9, 12, 0, tzinfo=timezone.utc)

    def _claims(self) -> dict[str, object]:
        return {
            "tid": "tenantA",
            "sub": "hpA",
            "role": "PRACTITIONER",
            "purpose": "treatment",
            "iss": "heilkom",
            "aud": "heilkom-api",
            "exp": int((self.now + timedelta(hours=1)).timestamp()),
        }

    def _headers(self, token: str) -> dict[str, str]:
        return {"authorization": f"Bearer {token}"}

    def test_rs256_token_validates_with_inline_jwks(self) -> None:
        verifier = JwtAuthVerifier(
            AuthSettings(
                mode="RS256",
                issuer="heilkom",
                audience="heilkom-api",
                jwks={"keys": [_public_jwk(_KEY1_PRIVATE)]},
            )
        )
        token = mint_rs256_token(private_jwk=_KEY1_PRIVATE, claims=self._claims())
        context = verifier.context_from_headers(self._headers(token), now=self.now)

        self.assertEqual(context.tenant_id, "tenantA")
        self.assertEqual(context.actor_id, "hpA")
        self.assertEqual(context.role, "PRACTITIONER")

    def test_rs256_unknown_kid_rejected(self) -> None:
        verifier = JwtAuthVerifier(
            AuthSettings(
                mode="RS256",
                issuer="heilkom",
                audience="heilkom-api",
                jwks={"keys": [_public_jwk(_KEY1_PRIVATE)]},
            )
        )
        token = mint_rs256_token(
            private_jwk={**_KEY1_PRIVATE, "kid": "k-missing"},
            claims=self._claims(),
        )

        with self.assertRaises(ApiError) as error:
            verifier.context_from_headers(self._headers(token), now=self.now)
        self.assertEqual(error.exception.status_code, 401)
        self.assertEqual(error.exception.message, "unknown_kid")

    def test_rs256_rotation_refreshes_jwks_file_on_unknown_kid(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            jwks_path = pathlib.Path(temp_dir) / "jwks.json"
            jwks_path.write_text(
                json.dumps({"keys": [_public_jwk(_KEY1_PRIVATE)]}, separators=(",", ":")),
                encoding="utf-8",
            )

            verifier = JwtAuthVerifier(
                AuthSettings(
                    mode="RS256",
                    issuer="heilkom",
                    audience="heilkom-api",
                    jwks_path=str(jwks_path),
                    jwks_refresh_seconds=3600,
                )
            )

            first_token = mint_rs256_token(private_jwk=_KEY1_PRIVATE, claims=self._claims())
            verifier.context_from_headers(self._headers(first_token), now=self.now)

            jwks_path.write_text(
                json.dumps({"keys": [_public_jwk(_KEY2_PRIVATE)]}, separators=(",", ":")),
                encoding="utf-8",
            )
            second_token = mint_rs256_token(private_jwk=_KEY2_PRIVATE, claims=self._claims())
            context = verifier.context_from_headers(self._headers(second_token), now=self.now)
            self.assertEqual(context.actor_id, "hpA")

    def test_rs256_multiple_keys_require_kid(self) -> None:
        verifier = JwtAuthVerifier(
            AuthSettings(
                mode="RS256",
                issuer="heilkom",
                audience="heilkom-api",
                jwks={"keys": [_public_jwk(_KEY1_PRIVATE), _public_jwk(_KEY2_PRIVATE)]},
            )
        )
        token = mint_rs256_token(
            private_jwk={**_KEY1_PRIVATE, "kid": ""},
            claims=self._claims(),
            header={"kid": None},
        )

        with self.assertRaises(ApiError) as error:
            verifier.context_from_headers(self._headers(token), now=self.now)
        self.assertEqual(error.exception.status_code, 401)
        self.assertEqual(error.exception.message, "missing_kid")

    def test_rs256_rejects_hs256_token(self) -> None:
        verifier = JwtAuthVerifier(
            AuthSettings(
                mode="RS256",
                issuer="heilkom",
                audience="heilkom-api",
                jwks={"keys": [_public_jwk(_KEY1_PRIVATE)]},
            )
        )

        token = mint_hs256_token(
            secret="test-secret-with-minimum-length-32!",
            claims=self._claims(),
        )

        with self.assertRaises(ApiError) as error:
            verifier.context_from_headers(self._headers(token), now=self.now)
        self.assertEqual(error.exception.status_code, 401)
        self.assertEqual(error.exception.message, "unsupported_jwt_alg")


if __name__ == "__main__":
    unittest.main()
