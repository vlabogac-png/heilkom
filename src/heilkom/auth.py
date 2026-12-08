"""JWT-based authentication utilities for API requests."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import os
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from heilkom.errors import ApiError
from heilkom.security import validate_identifier
from heilkom.types import RequestContext

_SHA256_DIGESTINFO_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


@dataclass(frozen=True)
class AuthSettings:
    mode: str = "HS256"
    secret: str | None = None
    issuer: str | None = None
    audience: str | None = None
    allow_header_fallback: bool = False
    jwks: dict[str, Any] | None = None
    jwks_path: str | None = None
    jwks_url: str | None = None
    jwks_refresh_seconds: int = 300
    jwks_http_timeout_seconds: float = 2.0


def _base64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _base64url_decode(raw: str) -> bytes:
    padding = "=" * (-len(raw) % 4)
    try:
        return base64.urlsafe_b64decode((raw + padding).encode("ascii"))
    except (ValueError, binascii.Error) as exc:
        raise ApiError(401, "invalid_token_encoding") from exc


def _json_loads(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ApiError(401, "invalid_token_json") from exc
    if not isinstance(value, dict):
        raise ApiError(401, "invalid_token_json")
    return value


def _normalized_mode(mode: str | None) -> str:
    normalized = (mode or "HS256").strip().upper()
    if normalized not in {"HS256", "RS256"}:
        raise ValueError(f"unsupported auth mode: {mode}")
    return normalized


def _b64_to_int(value: str) -> int:
    raw = _base64url_decode(value)
    if not raw:
        raise ApiError(401, "invalid_jwks")
    return int.from_bytes(raw, "big")


def _pkcs1_v1_5_sha256_em(signing_input: bytes, modulus_length: int) -> bytes:
    digest = hashlib.sha256(signing_input).digest()
    payload = _SHA256_DIGESTINFO_PREFIX + digest
    ps_len = modulus_length - len(payload) - 3
    if ps_len < 8:
        raise ApiError(401, "invalid_rsa_key_size")
    return b"\x00\x01" + (b"\xff" * ps_len) + b"\x00" + payload


def _verify_rs256_signature(
    signing_input: bytes,
    signature: bytes,
    *,
    n: int,
    e: int,
) -> bool:
    modulus_length = (n.bit_length() + 7) // 8
    if len(signature) != modulus_length:
        return False

    signature_int = int.from_bytes(signature, "big")
    if signature_int <= 0 or signature_int >= n:
        return False

    decoded = pow(signature_int, e, n).to_bytes(modulus_length, "big")
    expected = _pkcs1_v1_5_sha256_em(signing_input, modulus_length)
    return hmac.compare_digest(decoded, expected)


def _sign_rs256(
    signing_input: bytes,
    *,
    n: int,
    d: int,
) -> bytes:
    modulus_length = (n.bit_length() + 7) // 8
    encoded = _pkcs1_v1_5_sha256_em(signing_input, modulus_length)
    encoded_int = int.from_bytes(encoded, "big")
    signature_int = pow(encoded_int, d, n)
    return signature_int.to_bytes(modulus_length, "big")


def mint_hs256_token(
    *,
    secret: str,
    claims: dict[str, Any],
    header: dict[str, Any] | None = None,
) -> str:
    payload_header = {"alg": "HS256", "typ": "JWT"}
    if header:
        payload_header.update(header)

    header_segment = _base64url_encode(
        json.dumps(payload_header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    payload_segment = _base64url_encode(
        json.dumps(claims, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    signature = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    return f"{header_segment}.{payload_segment}.{_base64url_encode(signature)}"


def mint_rs256_token(
    *,
    private_jwk: dict[str, str],
    claims: dict[str, Any],
    header: dict[str, Any] | None = None,
) -> str:
    if private_jwk.get("kty") != "RSA":
        raise ValueError("private_jwk.kty must be RSA")

    n_value = private_jwk.get("n")
    d_value = private_jwk.get("d")
    if not isinstance(n_value, str) or not isinstance(d_value, str):
        raise ValueError("private_jwk must include n and d")

    payload_header = {"alg": "RS256", "typ": "JWT"}
    kid = private_jwk.get("kid")
    if isinstance(kid, str) and kid:
        payload_header["kid"] = kid
    if header:
        payload_header.update(header)

    header_segment = _base64url_encode(
        json.dumps(payload_header, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    payload_segment = _base64url_encode(
        json.dumps(claims, sort_keys=True, separators=(",", ":")).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")

    n = _b64_to_int(n_value)
    d = _b64_to_int(d_value)
    signature = _sign_rs256(signing_input, n=n, d=d)
    return f"{header_segment}.{payload_segment}.{_base64url_encode(signature)}"


class _JwksStore:
    def __init__(self, settings: AuthSettings):
        self._inline_jwks = settings.jwks
        self._jwks_path = settings.jwks_path
        self._jwks_url = settings.jwks_url
        self._refresh_seconds = max(1, settings.jwks_refresh_seconds)
        self._http_timeout_seconds = max(0.5, settings.jwks_http_timeout_seconds)

        self._cache: dict[str, Any] | None = None
        self._loaded_monotonic = 0.0

    @property
    def is_dynamic(self) -> bool:
        return bool(self._jwks_path or self._jwks_url)

    def get(self, *, force_refresh: bool = False) -> dict[str, Any]:
        now = time.monotonic()
        if not force_refresh and self._cache is not None:
            if not self.is_dynamic:
                return self._cache
            if (now - self._loaded_monotonic) < self._refresh_seconds:
                return self._cache

        jwks = self._load()
        self._validate_jwks(jwks)
        self._cache = jwks
        self._loaded_monotonic = now
        return jwks

    def _load(self) -> dict[str, Any]:
        if self._inline_jwks is not None:
            if not isinstance(self._inline_jwks, dict):
                raise ApiError(401, "invalid_jwks")
            return self._inline_jwks

        if self._jwks_path:
            try:
                raw = Path(self._jwks_path).read_text(encoding="utf-8")
            except OSError as exc:
                raise ApiError(401, "jwks_fetch_failed") from exc
            try:
                value = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ApiError(401, "invalid_jwks") from exc
            if not isinstance(value, dict):
                raise ApiError(401, "invalid_jwks")
            return value

        if self._jwks_url:
            try:
                request = urllib.request.Request(self._jwks_url, method="GET")
                with urllib.request.urlopen(request, timeout=self._http_timeout_seconds) as response:
                    raw = response.read().decode("utf-8")
            except Exception as exc:  # pragma: no cover - runtime protection
                raise ApiError(401, "jwks_fetch_failed") from exc
            try:
                value = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ApiError(401, "invalid_jwks") from exc
            if not isinstance(value, dict):
                raise ApiError(401, "invalid_jwks")
            return value

        raise ApiError(401, "jwks_not_configured")

    @staticmethod
    def _validate_jwks(jwks: dict[str, Any]) -> None:
        keys = jwks.get("keys")
        if not isinstance(keys, list):
            raise ApiError(401, "invalid_jwks")
        for key in keys:
            if not isinstance(key, dict):
                raise ApiError(401, "invalid_jwks")


def _select_rsa_jwk(jwks: dict[str, Any], kid: str | None) -> dict[str, Any]:
    candidates: list[dict[str, Any]] = []
    for key in jwks.get("keys", []):
        if not isinstance(key, dict):
            continue
        if key.get("kty") != "RSA":
            continue
        use = key.get("use")
        if use is not None and use != "sig":
            continue
        alg = key.get("alg")
        if alg is not None and alg != "RS256":
            continue
        if not isinstance(key.get("n"), str) or not isinstance(key.get("e"), str):
            continue

        key_kid = key.get("kid")
        if kid is not None:
            if key_kid == kid:
                return key
            continue
        candidates.append(key)

    if kid is not None:
        raise ApiError(401, "unknown_kid")
    if not candidates:
        raise ApiError(401, "no_rsa_signing_keys")
    if len(candidates) > 1:
        raise ApiError(401, "missing_kid")
    return candidates[0]


class JwtAuthVerifier:
    def __init__(self, settings: AuthSettings):
        self.settings = settings
        self.mode = _normalized_mode(settings.mode)
        env_name = (os.getenv("HEILKOM_ENV", "development") or "development").strip().lower()
        if env_name == "production" and settings.allow_header_fallback:
            raise ValueError("header-based auth fallback is forbidden in production")

        if self.mode == "HS256":
            secret = settings.secret or ""
            if len(secret) < 32:
                raise ValueError("auth secret must have at least 32 characters")
            self._secret = secret
            self._jwks_store = None
        else:
            if not (settings.jwks or settings.jwks_path or settings.jwks_url):
                raise ValueError("RS256 mode requires jwks, jwks_path, or jwks_url")
            self._secret = ""
            self._jwks_store = _JwksStore(settings)

    def context_from_headers(
        self,
        headers: dict[str, str],
        *,
        now: datetime | None = None,
    ) -> RequestContext:
        normalized = {key.lower(): value for key, value in headers.items()}

        authorization = normalized.get("authorization", "")
        if authorization:
            claims = self._decode_and_validate_token(authorization, now=now)
            return self._context_from_claims(claims)

        if self.settings.allow_header_fallback:
            return RequestContext(
                tenant_id=normalized.get("x-tenant-id", ""),
                actor_id=normalized.get("x-actor-id", ""),
                role=normalized.get("x-role", ""),
                purpose=normalized.get("x-purpose", ""),
                session_id=normalized.get("x-session-id"),
                auth_method=normalized.get("x-auth-method"),
            )

        raise ApiError(401, "missing_bearer_token")

    def _decode_and_validate_token(
        self,
        authorization_header: str,
        *,
        now: datetime | None,
    ) -> dict[str, Any]:
        prefix = "bearer "
        if not authorization_header.lower().startswith(prefix):
            raise ApiError(401, "invalid_authorization_header")

        token = authorization_header[len(prefix) :].strip()
        parts = token.split(".")
        if len(parts) != 3:
            raise ApiError(401, "invalid_token_format")

        header_segment, payload_segment, signature_segment = parts
        header = _json_loads(_base64url_decode(header_segment))
        signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
        signature = _base64url_decode(signature_segment)

        alg = header.get("alg")
        if alg != self.mode:
            raise ApiError(401, "unsupported_jwt_alg")

        if self.mode == "HS256":
            expected_signature = hmac.new(
                self._secret.encode("utf-8"),
                signing_input,
                hashlib.sha256,
            ).digest()
            if not hmac.compare_digest(expected_signature, signature):
                raise ApiError(401, "invalid_token_signature")
        else:
            kid = header.get("kid")
            if kid is not None and not isinstance(kid, str):
                raise ApiError(401, "invalid_token_header")

            jwk = self._resolve_rs256_key(kid)
            n = _b64_to_int(jwk["n"])
            e = _b64_to_int(jwk["e"])
            if not _verify_rs256_signature(signing_input, signature, n=n, e=e):
                raise ApiError(401, "invalid_token_signature")

        claims = _json_loads(_base64url_decode(payload_segment))
        self._validate_registered_claims(claims, now=now)
        return claims

    def _resolve_rs256_key(self, kid: str | None) -> dict[str, Any]:
        if self._jwks_store is None:
            raise ApiError(401, "jwks_not_configured")

        jwks = self._jwks_store.get(force_refresh=False)
        try:
            return _select_rsa_jwk(jwks, kid)
        except ApiError as exc:
            if exc.message != "unknown_kid" or not self._jwks_store.is_dynamic:
                raise

        refreshed = self._jwks_store.get(force_refresh=True)
        return _select_rsa_jwk(refreshed, kid)

    def _validate_registered_claims(
        self,
        claims: dict[str, Any],
        *,
        now: datetime | None,
    ) -> None:
        now_ts = int((now or datetime.now(timezone.utc)).timestamp())

        exp = claims.get("exp")
        if exp is None:
            raise ApiError(401, "missing_exp_claim")
        if not isinstance(exp, int):
            raise ApiError(401, "invalid_exp_claim")
        if now_ts >= exp:
            raise ApiError(401, "token_expired")

        nbf = claims.get("nbf")
        if nbf is not None:
            if not isinstance(nbf, int):
                raise ApiError(401, "invalid_nbf_claim")
            if now_ts < nbf:
                raise ApiError(401, "token_not_yet_valid")

        issuer = self.settings.issuer
        if issuer is not None and claims.get("iss") != issuer:
            raise ApiError(401, "invalid_issuer")

        audience = self.settings.audience
        if audience is not None:
            aud = claims.get("aud")
            if isinstance(aud, str):
                aud_values = {aud}
            elif isinstance(aud, list) and all(isinstance(item, str) for item in aud):
                aud_values = set(aud)
            else:
                raise ApiError(401, "invalid_audience")
            if audience not in aud_values:
                raise ApiError(401, "invalid_audience")

    def _context_from_claims(self, claims: dict[str, Any]) -> RequestContext:
        tenant_id = claims.get("tid")
        actor_id = claims.get("aid") or claims.get("sub")
        role = claims.get("role")
        purpose = claims.get("purpose")
        session_id = claims.get("sid")
        auth_method = claims.get("auth_method")

        if not isinstance(tenant_id, str) or not isinstance(actor_id, str):
            raise ApiError(401, "invalid_token_claims")
        if not isinstance(role, str) or not isinstance(purpose, str):
            raise ApiError(401, "invalid_token_claims")
        if session_id is not None and not isinstance(session_id, str):
            raise ApiError(401, "invalid_token_claims")
        if auth_method is not None and not isinstance(auth_method, str):
            raise ApiError(401, "invalid_token_claims")

        try:
            validate_identifier(tenant_id, "tenant_id")
            validate_identifier(actor_id, "actor_id")
            if isinstance(session_id, str) and session_id:
                validate_identifier(session_id, "session_id")
        except ApiError as exc:
            raise ApiError(401, "invalid_token_claims") from exc

        return RequestContext(
            tenant_id=tenant_id,
            actor_id=actor_id,
            role=role,
            purpose=purpose,
            session_id=session_id,
            auth_method=auth_method,
        )
