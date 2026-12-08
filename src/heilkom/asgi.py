"""ASGI entrypoint with REST and WebSocket support."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from ipaddress import ip_address, ip_network
from typing import Any
from urllib.parse import urlparse

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from heilkom.api import HeilKomAPI
from heilkom.auth import AuthSettings, JwtAuthVerifier
from heilkom.db import Database
from heilkom.errors import ApiError
from heilkom.metrics import (
    enabled as metrics_enabled,
)
from heilkom.metrics import (
    observe_http_request,
    observe_ws_event,
    render_metrics,
    set_ws_connections,
)
from heilkom.service import HeilKomService
from heilkom.storage import build_storage_from_env, sanitize_filename
from heilkom.types import RequestContext

_MESSAGE_ROUTE_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/messages$")
_LEGAL_HOLD_ROUTE_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/legal-hold$")
_CONVERSATION_READ_ROUTE_RE = re.compile(r"^/v1/conversations/([A-Za-z0-9_-]{1,64})/read$")


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized == "":
        return default
    return normalized in {"1", "true", "yes", "on"}


_HEILKOM_ENV = (os.getenv("HEILKOM_ENV", "development") or "development").strip().lower()
_IS_PRODUCTION = _HEILKOM_ENV == "production"
_REQUIRE_HTTPS = _env_bool("HEILKOM_REQUIRE_HTTPS", _IS_PRODUCTION)
_TRUST_PROXY_HEADERS = _env_bool("HEILKOM_TRUST_PROXY_HEADERS", False)
_TRUSTED_PROXY_CIDRS_RAW = os.getenv(
    "HEILKOM_TRUSTED_PROXY_CIDRS",
    "127.0.0.1/32,::1/128,172.16.0.0/12",
)


def _parse_proxy_networks(raw: str) -> list[Any]:
    networks: list[Any] = []
    for item in (raw or "").split(","):
        candidate = item.strip()
        if not candidate:
            continue
        try:
            networks.append(ip_network(candidate, strict=False))
        except ValueError:
            continue
    return networks


_TRUSTED_PROXY_NETWORKS = _parse_proxy_networks(_TRUSTED_PROXY_CIDRS_RAW)


def _is_https_proto(value: str) -> bool:
    first = (value or "").split(",", 1)[0].strip().lower()
    return first in {"https", "wss"}


def _is_secure_http_request(request: Request) -> bool:
    forwarded_proto = request.headers.get("x-forwarded-proto", "")
    if forwarded_proto:
        return _is_https_proto(forwarded_proto)
    return (request.url.scheme or "").lower() == "https"


def _is_secure_websocket_request(websocket: WebSocket) -> bool:
    headers = dict(websocket.headers.items())
    forwarded_proto = headers.get("x-forwarded-proto", "")
    if forwarded_proto:
        return _is_https_proto(forwarded_proto)
    return (websocket.scope.get("scheme") or "").lower() == "wss"


def _is_trusted_proxy_peer(peer_host: str) -> bool:
    if not _TRUST_PROXY_HEADERS:
        return False
    try:
        peer_ip = ip_address(peer_host)
    except ValueError:
        return False
    return any(peer_ip in network for network in _TRUSTED_PROXY_NETWORKS)


def _normalized_ip_candidate(raw: str) -> str | None:
    value = (raw or "").strip()
    if not value:
        return None
    try:
        return str(ip_address(value))
    except ValueError:
        return None


def _forwarded_client_ip(headers: dict[str, str]) -> str | None:
    xff_raw = headers.get("x-forwarded-for", "")
    if xff_raw:
        candidate = _normalized_ip_candidate(xff_raw.split(",", 1)[0].strip())
        if candidate is not None:
            return candidate
    return _normalized_ip_candidate(headers.get("x-real-ip", ""))


def _client_ip_for_http(request: Request) -> str:
    peer_host = request.client.host if request.client else ""
    headers = dict(request.headers.items())
    if peer_host and _is_trusted_proxy_peer(peer_host):
        forwarded = _forwarded_client_ip(headers)
        if forwarded is not None:
            return forwarded
    normalized_peer = _normalized_ip_candidate(peer_host)
    if normalized_peer is not None:
        return normalized_peer
    return peer_host or "unknown"


def _client_ip_for_websocket(websocket: WebSocket) -> str:
    peer_host = websocket.client.host if websocket.client else ""
    headers = dict(websocket.headers.items())
    if peer_host and _is_trusted_proxy_peer(peer_host):
        forwarded = _forwarded_client_ip(headers)
        if forwarded is not None:
            return forwarded
    normalized_peer = _normalized_ip_candidate(peer_host)
    if normalized_peer is not None:
        return normalized_peer
    return peer_host or "unknown"


def _parse_allowed_origins(raw: str, *, allow_insecure_http: bool) -> list[str]:
    origins: list[str] = []
    seen: set[str] = set()
    for item in (raw or "").split(","):
        candidate = item.strip().rstrip("/")
        if not candidate:
            continue
        if candidate == "*":
            raise RuntimeError("Wildcard origins are not allowed")
        parsed = urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise RuntimeError(f"Invalid origin configured: {candidate}")
        normalized = f"{parsed.scheme}://{parsed.netloc}"
        if normalized != candidate:
            raise RuntimeError(f"Origin must not include path/query/fragment: {candidate}")
        if parsed.scheme != "https" and not allow_insecure_http:
            raise RuntimeError(f"Insecure origin not allowed: {candidate}")
        if normalized not in seen:
            seen.add(normalized)
            origins.append(normalized)
    return origins


def _is_allowed_websocket_origin(websocket: WebSocket) -> bool:
    if not _WS_ALLOWED_ORIGINS:
        return True
    origin = (websocket.headers.get("origin") or "").strip().rstrip("/")
    return bool(origin) and origin in _WS_ALLOWED_ORIGINS


@dataclass
class _WsClient:
    websocket: WebSocket
    tenant_id: str
    actor_id: str
    role: str
    purpose: str
    subscriptions: set[str] = field(default_factory=set)


class _WsHub:
    def __init__(self) -> None:
        self._clients: dict[str, _WsClient] = {}
        self._lock = asyncio.Lock()

    async def register(self, websocket: WebSocket, ctx: RequestContext) -> str:
        client_id = str(uuid.uuid4())
        client = _WsClient(
            websocket=websocket,
            tenant_id=ctx.tenant_id,
            actor_id=ctx.actor_id,
            role=ctx.role,
            purpose=ctx.purpose,
        )
        async with self._lock:
            self._clients[client_id] = client
            set_ws_connections(len(self._clients))
        return client_id

    async def unregister(self, client_id: str) -> None:
        async with self._lock:
            self._clients.pop(client_id, None)
            set_ws_connections(len(self._clients))

    async def subscribe(self, client_id: str, conversation_id: str) -> None:
        async with self._lock:
            client = self._clients.get(client_id)
            if client is not None:
                client.subscriptions.add(conversation_id)

    async def unsubscribe(self, client_id: str, conversation_id: str) -> None:
        async with self._lock:
            client = self._clients.get(client_id)
            if client is not None:
                client.subscriptions.discard(conversation_id)

    async def broadcast_conversation(
        self, tenant_id: str, conversation_id: str, payload: dict[str, Any]
    ) -> None:
        targets: list[tuple[str, WebSocket]] = []
        async with self._lock:
            for client_id, client in self._clients.items():
                if client.tenant_id == tenant_id and conversation_id in client.subscriptions:
                    targets.append((client_id, client.websocket))

        async def _send_one(client_id: str, websocket: WebSocket) -> str | None:
            try:
                # Guard against slow/dead sockets so one stale client never delays all others.
                observe_ws_event("send", str(payload.get("type", "unknown")))
                await asyncio.wait_for(websocket.send_json(payload), timeout=0.5)
                return None
            except Exception:
                return client_id

        results = await asyncio.gather(
            *(_send_one(client_id, websocket) for client_id, websocket in targets),
            return_exceptions=False,
        )
        stale = [client_id for client_id in results if client_id is not None]

        if stale:
            async with self._lock:
                for client_id in stale:
                    self._clients.pop(client_id, None)
                set_ws_connections(len(self._clients))

    async def actor_ids_for_tenant(self, tenant_id: str) -> set[str]:
        async with self._lock:
            return {
                client.actor_id
                for client in self._clients.values()
                if client.tenant_id == tenant_id
            }

    async def close_all(self, code: int = 1001, reason: str = "server_shutdown") -> None:
        async with self._lock:
            clients = list(self._clients.values())
            self._clients.clear()
            set_ws_connections(0)
        if not clients:
            return
        await asyncio.gather(
            *(client.websocket.close(code=code, reason=reason) for client in clients),
            return_exceptions=True,
        )


def _build_components() -> tuple[HeilKomService, JwtAuthVerifier, HeilKomAPI]:
    if _IS_PRODUCTION:
        mode = (os.getenv("HEILKOM_DATA_AT_REST_MODE", "") or "").strip().lower()
        if mode not in {"volume_encrypted", "managed_tde"}:
            raise RuntimeError("HEILKOM_DATA_AT_REST_MODE must be set for production")

    if _IS_PRODUCTION and _env_bool("HEILKOM_DEV_TOKEN_LOGIN", False):
        raise RuntimeError("HEILKOM_DEV_TOKEN_LOGIN must be false when HEILKOM_ENV=production")

    db_dsn = os.getenv("HEILKOM_DATABASE_URL") or os.getenv("HEILKOM_DB_PATH", "heilkom.db")
    auth_mode = os.getenv("HEILKOM_AUTH_MODE", "HS256").upper()
    jwt_secret = os.getenv("HEILKOM_JWT_SECRET", "")
    jwt_issuer = os.getenv("HEILKOM_JWT_ISSUER")
    jwt_audience = os.getenv("HEILKOM_JWT_AUDIENCE")
    jwks_path = os.getenv("HEILKOM_JWKS_PATH")
    jwks_url = os.getenv("HEILKOM_JWKS_URL")
    jwks_refresh_seconds = int(os.getenv("HEILKOM_JWKS_REFRESH_SECONDS", "300"))
    allow_header_fallback = os.getenv("HEILKOM_ALLOW_HEADER_AUTH", "").lower() in {
        "1",
        "true",
        "yes",
    }
    if _IS_PRODUCTION and allow_header_fallback:
        raise RuntimeError("HEILKOM_ALLOW_HEADER_AUTH must be false when HEILKOM_ENV=production")

    if auth_mode == "HS256":
        if not jwt_secret:
            raise RuntimeError("HEILKOM_JWT_SECRET must be set for HS256 auth mode")
    elif auth_mode == "RS256":
        if not jwks_path and not jwks_url:
            raise RuntimeError(
                "HEILKOM_JWKS_PATH or HEILKOM_JWKS_URL must be set for RS256 auth mode"
            )
    else:
        raise RuntimeError(f"Unsupported HEILKOM_AUTH_MODE: {auth_mode}")

    database = Database(db_dsn)
    upload_root = os.getenv("HEILKOM_UPLOAD_DIR", "./data/uploads")
    storage = build_storage_from_env(upload_root)
    service = HeilKomService(database, storage=storage)
    service.ensure_bootstrap_user_from_env()
    auth = JwtAuthVerifier(
        AuthSettings(
            mode=auth_mode,
            secret=jwt_secret,
            issuer=jwt_issuer,
            audience=jwt_audience,
            allow_header_fallback=allow_header_fallback,
            jwks_path=jwks_path,
            jwks_url=jwks_url,
            jwks_refresh_seconds=jwks_refresh_seconds,
        )
    )
    return service, auth, HeilKomAPI(service, auth)


service, auth_verifier, api = _build_components()
ws_hub = _WsHub()
_WS_ACCEPTING_NEW_CONNECTIONS = True


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    global _WS_ACCEPTING_NEW_CONNECTIONS
    _WS_ACCEPTING_NEW_CONNECTIONS = True
    try:
        yield
    finally:
        _WS_ACCEPTING_NEW_CONNECTIONS = False
        await ws_hub.close_all(code=1001, reason="server_shutdown")


app = FastAPI(lifespan=_lifespan)

_allow_insecure_browser_origins = not _IS_PRODUCTION
_cors_origins = _parse_allowed_origins(
    os.getenv("HEILKOM_CORS_ORIGINS", ""),
    allow_insecure_http=_allow_insecure_browser_origins,
)
_WS_ALLOWED_ORIGINS = set(
    _parse_allowed_origins(
        os.getenv("HEILKOM_WS_ALLOWED_ORIGINS", os.getenv("HEILKOM_CORS_ORIGINS", "")),
        allow_insecure_http=_allow_insecure_browser_origins,
    )
)
if _cors_origins:
    # Only enable CORS when explicitly requested. The default deployment is same-origin (proxy/ingress).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )


class _FixedWindowRateLimiter:
    def __init__(self, *, window_seconds: int, max_requests: int) -> None:
        self._window_seconds = max(1, int(window_seconds))
        self._max_requests = max(1, int(max_requests))
        self._buckets: dict[str, tuple[int, int]] = {}
        self._lock = asyncio.Lock()

    async def allow(self, key: str) -> bool:
        bucket = int(time.monotonic() // self._window_seconds)
        async with self._lock:
            existing = self._buckets.get(key)
            if existing is None or existing[0] != bucket:
                self._buckets[key] = (bucket, 1)
                return True
            count = existing[1]
            if count >= self._max_requests:
                return False
            self._buckets[key] = (bucket, count + 1)
            return True


_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("HEILKOM_RATE_LIMIT_WINDOW_SECONDS", "60"))
_RATE_LIMIT_MAX_REQUESTS = int(os.getenv("HEILKOM_RATE_LIMIT_MAX_REQUESTS", "60"))
_WS_RATE_LIMIT_MAX_REQUESTS = int(
    os.getenv("HEILKOM_WS_RATE_LIMIT_MAX_REQUESTS", str(_RATE_LIMIT_MAX_REQUESTS))
)
_AUTH_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv("HEILKOM_AUTH_RATE_LIMIT_WINDOW_SECONDS", "60"))
_AUTH_RATE_LIMIT_MAX_REQUESTS = int(os.getenv("HEILKOM_AUTH_RATE_LIMIT_MAX_REQUESTS", "10"))

_http_rate_limiter = _FixedWindowRateLimiter(
    window_seconds=_RATE_LIMIT_WINDOW_SECONDS,
    max_requests=_RATE_LIMIT_MAX_REQUESTS,
)
_ws_rate_limiter = _FixedWindowRateLimiter(
    window_seconds=_RATE_LIMIT_WINDOW_SECONDS,
    max_requests=_WS_RATE_LIMIT_MAX_REQUESTS,
)
_auth_rate_limiter = _FixedWindowRateLimiter(
    window_seconds=_AUTH_RATE_LIMIT_WINDOW_SECONDS,
    max_requests=_AUTH_RATE_LIMIT_MAX_REQUESTS,
)

_AUTH_RATE_LIMITED_HTTP_ENDPOINTS = {
    ("POST", "/v1/auth/login"),
    ("POST", "/v1/auth/verify-code"),
    ("POST", "/v1/auth/refresh"),
    ("POST", "/v1/public/invitations/resolve"),
    ("POST", "/v1/public/invitations/start-registration"),
}

_RATE_LIMITED_HTTP_ENDPOINTS = {
    ("POST", "/v1/ws/session"),
    ("GET", "/v1/privacy/export"),
    ("GET", "/v1/invitations"),
    ("POST", "/v1/invitations"),
}

_ATTACHMENT_ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "application/pdf",
}
_ATTACHMENT_MAX_SIZE_BYTES = 25 * 1024 * 1024
_AVATAR_ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
_BRANDING_LOGO_ALLOWED_MIME_TYPES = {"image/png", "image/jpeg", "image/webp"}
_AVATAR_MAX_SIZE_BYTES = 2 * 1024 * 1024
_BRANDING_LOGO_MAX_SIZE_BYTES = 500 * 1024


def _request_headers(request: Request) -> dict[str, str]:
    return {key: value for key, value in request.headers.items()}


def _auth_context_from_request(request: Request) -> RequestContext:
    return auth_verifier.context_from_headers(_request_headers(request))


_LOG_FORMAT = os.getenv("HEILKOM_LOG_FORMAT", "plain").strip().lower()
_LOG_LEVEL = os.getenv("HEILKOM_LOG_LEVEL", "INFO").strip().upper()
_LOGGER = logging.getLogger("heilkom")
if _LOGGER.level == logging.NOTSET:
    try:
        _LOGGER.setLevel(getattr(logging, _LOG_LEVEL, logging.INFO))
    except Exception:
        _LOGGER.setLevel(logging.INFO)


def _metrics_path_label(request: Request) -> str:
    route = request.scope.get("route")
    route_path = getattr(route, "path", "")
    if isinstance(route_path, str) and route_path:
        return route_path
    path = request.url.path or "/"
    if len(path) > 128:
        return path[:128]
    return path


@app.middleware("http")
async def _request_middleware(request: Request, call_next: Any) -> JSONResponse:
    if (
        _REQUIRE_HTTPS
        and request.url.path.startswith("/v1/")
        and not _is_secure_http_request(request)
    ):
        return JSONResponse(status_code=400, content={"error": "https_required"})

    incoming = request.headers.get("x-request-id", "")
    if incoming and re.fullmatch(r"[A-Za-z0-9-]{1,64}", incoming):
        request_id = incoming
    else:
        request_id = uuid.uuid4().hex

    started = time.monotonic()
    response = await call_next(request)
    duration_ms = int((time.monotonic() - started) * 1000)

    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "no-store"

    if metrics_enabled():
        observe_http_request(
            method=request.method,
            path=_metrics_path_label(request),
            status=response.status_code,
            duration_seconds=max(0.0, time.monotonic() - started),
        )

    try:
        ts = datetime.now(tz=timezone.utc).replace(microsecond=0).isoformat()
        if _LOG_FORMAT == "json":
            _LOGGER.info(
                json.dumps(
                    {
                        "ts": ts,
                        "request_id": request_id,
                        "method": request.method,
                        "path": request.url.path,
                        "status": response.status_code,
                        "duration_ms": duration_ms,
                    },
                    separators=(",", ":"),
                    ensure_ascii=True,
                )
            )
        else:
            _LOGGER.info(
                "%s request_id=%s method=%s path=%s status=%s duration_ms=%s",
                ts,
                request_id,
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
    except Exception:
        # Never fail a request due to logging.
        pass

    return response


async def _emit_http_event(
    method: str, path: str, headers: dict[str, str], payload: dict[str, Any]
) -> None:
    if method != "POST":
        return
    data = payload.get("data")
    if not isinstance(data, dict):
        return
    try:
        ctx = auth_verifier.context_from_headers(headers)
    except ApiError:
        return

    message_match = _MESSAGE_ROUTE_RE.fullmatch(path)
    if message_match:
        await ws_hub.broadcast_conversation(
            ctx.tenant_id,
            message_match.group(1),
            {
                "type": "new_message",
                "conversationId": message_match.group(1),
                "messageId": data.get("id"),
                "senderId": data.get("senderId"),
                "body": data.get("body"),
                "promotedToRecord": data.get("promotedToRecord"),
                "messageType": data.get("messageType"),
                "readBy": data.get("readBy"),
                "attachments": data.get("attachments"),
                "createdAt": data.get("createdAt"),
            },
        )
        online_actor_ids = await ws_hub.actor_ids_for_tenant(ctx.tenant_id)
        await asyncio.to_thread(
            service.handle_new_message_notifications,
            tenant_id=ctx.tenant_id,
            conversation_id=message_match.group(1),
            sender_id=str(data.get("senderId") or ""),
            created_at=str(data.get("createdAt") or datetime.now(tz=timezone.utc).isoformat()),
            online_actor_ids=online_actor_ids,
        )
        return

    legal_hold_match = _LEGAL_HOLD_ROUTE_RE.fullmatch(path)
    if legal_hold_match:
        await ws_hub.broadcast_conversation(
            ctx.tenant_id,
            legal_hold_match.group(1),
            {
                "type": "legal_hold_update",
                "conversationId": legal_hold_match.group(1),
                "legalHold": data.get("legalHold"),
            },
        )
        return

    conversation_read_match = _CONVERSATION_READ_ROUTE_RE.fullmatch(path)
    if conversation_read_match:
        conversation_id = conversation_read_match.group(1)
        message_ids = data.get("messageIds") if isinstance(data.get("messageIds"), list) else []
        for message_id in message_ids:
            await ws_hub.broadcast_conversation(
                ctx.tenant_id,
                conversation_id,
                {
                    "type": "message_read",
                    "conversationId": conversation_id,
                    "messageId": message_id,
                    "readBy": [data.get("readerId")],
                    "readAt": data.get("readAt"),
                },
            )


async def _dispatch_http_request(request: Request) -> JSONResponse:
    body: dict[str, Any] = {}
    if request.method in {"POST", "PATCH", "PUT", "DELETE"}:
        raw = await request.body()
        if raw:
            content_type = (
                (request.headers.get("content-type", "") or "").split(";", 1)[0].strip().lower()
            )
            if content_type in {
                "application/json",
                "application/merge-patch+json",
            } or content_type.endswith("+json"):
                try:
                    parsed = await request.json()
                except Exception:
                    return JSONResponse(status_code=400, content={"error": "invalid_json"})
                if not isinstance(parsed, dict):
                    return JSONResponse(status_code=400, content={"error": "invalid_request_body"})
                body = parsed

    client_ip = _client_ip_for_http(request)
    if (request.method, request.url.path) in _AUTH_RATE_LIMITED_HTTP_ENDPOINTS:
        if not await _auth_rate_limiter.allow(f"{client_ip}:{request.method}:{request.url.path}"):
            return JSONResponse(status_code=429, content={"error": "rate_limited"})
    elif (request.method, request.url.path) in _RATE_LIMITED_HTTP_ENDPOINTS:
        if not await _http_rate_limiter.allow(f"{client_ip}:{request.method}:{request.url.path}"):
            return JSONResponse(status_code=429, content={"error": "rate_limited"})

    raw_path = request.url.path
    if request.url.query:
        raw_path = f"{raw_path}?{request.url.query}"
    headers = _request_headers(request)
    # api.handle() is sync and performs DB work; keep the async event loop responsive.
    status, payload = await asyncio.to_thread(api.handle, request.method, raw_path, headers, body)
    if status in {200, 201}:

        async def _emit() -> None:
            try:
                await _emit_http_event(request.method, request.url.path, headers, payload)
            except Exception:
                # Never delay/break API responses because event fanout failed.
                pass

        asyncio.create_task(_emit())
    return JSONResponse(status_code=status, content=payload)


async def _check_upload_rate_limit(request: Request, *, scope: str) -> JSONResponse | None:
    client_ip = _client_ip_for_http(request)
    if not await _http_rate_limiter.allow(f"{client_ip}:{scope}"):
        return JSONResponse(status_code=429, content={"error": "rate_limited"})
    return None


@app.api_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    return await _dispatch_http_request(request)


@app.get("/metrics")
async def metrics() -> Response:
    if not metrics_enabled():
        return JSONResponse(status_code=404, content={"error": "not_found"})
    payload, content_type = render_metrics()
    return Response(
        content=payload,
        media_type=content_type,
        headers={"Cache-Control": "no-store"},
    )


@app.post("/v1/conversations/{conversation_id}/messages/{message_id}/attachments")
async def upload_attachments(
    conversation_id: str,
    message_id: str,
    request: Request,
) -> JSONResponse:
    limited = await _check_upload_rate_limit(request, scope="upload-attachments")
    if limited is not None:
        return limited
    try:
        ctx = _auth_context_from_request(request)
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})

    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})

    try:
        form = await request.form()
    except RuntimeError:
        return JSONResponse(status_code=503, content={"error": "multipart_not_available"})

    file_entries = [(key, value) for key, value in form.multi_items() if hasattr(value, "filename")]
    files = [value for _, value in file_entries]
    metadata_entries = [value for key, value in form.multi_items() if key == "metadata"]
    if not files:
        return JSONResponse(status_code=400, content={"error": "attachments_required"})
    if metadata_entries and len(metadata_entries) != len(files):
        return JSONResponse(status_code=400, content={"error": "invalid_attachment_metadata"})

    uploaded_keys: list[str] = []
    to_insert: list[dict[str, Any]] = []
    try:
        for index, incoming in enumerate(files):
            metadata_raw = metadata_entries[index] if index < len(metadata_entries) else None
            attachment_meta: dict[str, Any] = {}
            if isinstance(metadata_raw, str) and metadata_raw.strip():
                try:
                    attachment_meta = json.loads(metadata_raw)
                except Exception:
                    raise ApiError(400, "invalid_attachment_metadata")

            encrypted = bool(attachment_meta.get("encrypted", False))
            content_type = (getattr(incoming, "content_type", "") or "").strip().lower()
            if encrypted:
                if content_type != "application/octet-stream":
                    raise ApiError(400, "invalid_encrypted_attachment_type")
            elif content_type not in _ATTACHMENT_ALLOWED_MIME_TYPES:
                raise ApiError(400, "unsupported_attachment_type")

            raw_name = getattr(incoming, "filename", "") or "attachment"
            filename = sanitize_filename(raw_name)
            if not filename:
                filename = "attachment"

            content = await incoming.read(_ATTACHMENT_MAX_SIZE_BYTES + 1)
            if len(content) > _ATTACHMENT_MAX_SIZE_BYTES:
                raise ApiError(400, "attachment_too_large")
            if len(content) <= 0:
                raise ApiError(400, "empty_attachment")

            attachment_id = str(uuid.uuid4())
            checksum = hashlib.sha256(content).hexdigest()
            storage_suffix = "attachment.enc" if encrypted else filename
            storage_key = (
                f"{ctx.tenant_id}/{conversation_id}/{message_id}/{attachment_id}-{storage_suffix}"
            )
            service.storage.save_bytes(storage_key, content)
            uploaded_keys.append(storage_key)

            encrypted_metadata = attachment_meta.get("encryptedMetadata")
            display_filename = "Verschluesselter Anhang" if encrypted else filename
            display_mime_type = "application/octet-stream" if encrypted else content_type

            to_insert.append(
                {
                    "id": attachment_id,
                    "storageKey": storage_key,
                    "filename": display_filename,
                    "mimeType": display_mime_type,
                    "sizeBytes": len(content),
                    "sha256": checksum,
                    "encrypted": encrypted,
                    "encryptedMetadata": encrypted_metadata,
                }
            )

        created = await asyncio.to_thread(
            service.add_message_attachments,
            ctx,
            conversation_id,
            message_id,
            to_insert,
        )
        await ws_hub.broadcast_conversation(
            ctx.tenant_id,
            conversation_id,
            {
                "type": "message_attachments",
                "conversationId": conversation_id,
                "messageId": message_id,
                "attachments": created,
            },
        )
        return JSONResponse(status_code=201, content={"data": {"items": created}})
    except ApiError as error:
        if uploaded_keys:
            service._delete_storage_keys(uploaded_keys)
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        if uploaded_keys:
            service._delete_storage_keys(uploaded_keys)
        return JSONResponse(status_code=500, content={"error": "internal_error"})
    finally:
        for incoming in files:
            try:
                await incoming.close()
            except Exception:
                pass


@app.get("/v1/attachments/{attachment_id}")
async def get_attachment(attachment_id: str, request: Request):
    try:
        ctx = _auth_context_from_request(request)
        metadata = await asyncio.to_thread(service.get_attachment_for_actor, ctx, attachment_id)
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})

    try:
        content = service.storage.read_bytes(metadata["storageKey"])
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=404, content={"error": "attachment_not_found"})

    filename = sanitize_filename(metadata.get("filename") or attachment_id)
    headers = {
        "Cache-Control": "no-store",
        "Content-Disposition": f'inline; filename="{filename}"',
    }
    return Response(
        content=content,
        media_type=metadata.get("mimeType") or "application/octet-stream",
        headers=headers,
    )


@app.delete("/v1/attachments/{attachment_id}")
async def delete_attachment(attachment_id: str, request: Request) -> JSONResponse:
    try:
        ctx = _auth_context_from_request(request)
        result = await asyncio.to_thread(service.delete_attachment, ctx, attachment_id)
        return JSONResponse(status_code=200, content={"data": result})
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})


@app.put("/v1/users/me/avatar")
async def put_user_avatar(request: Request) -> JSONResponse:
    limited = await _check_upload_rate_limit(request, scope="upload-avatar")
    if limited is not None:
        return limited
    try:
        ctx = _auth_context_from_request(request)
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})

    try:
        form = await request.form()
    except RuntimeError:
        return JSONResponse(status_code=503, content={"error": "multipart_not_available"})

    incoming = form.get("file")
    if incoming is None:
        files = [value for _, value in form.multi_items() if hasattr(value, "filename")]
        incoming = files[0] if files else None
    if incoming is None or not hasattr(incoming, "filename"):
        return JSONResponse(status_code=400, content={"error": "file_required"})

    try:
        payload = await incoming.read(_AVATAR_MAX_SIZE_BYTES + 1)
        if len(payload) > _AVATAR_MAX_SIZE_BYTES:
            return JSONResponse(status_code=400, content={"error": "file_too_large"})
        content_type = (getattr(incoming, "content_type", "") or "").strip().lower()
        if content_type not in _AVATAR_ALLOWED_MIME_TYPES:
            return JSONResponse(status_code=400, content={"error": "invalid_file_type"})
        result = await asyncio.to_thread(
            service.set_user_avatar,
            ctx,
            filename=getattr(incoming, "filename", "") or "avatar",
            content_type=content_type,
            payload=payload,
        )
        return JSONResponse(status_code=200, content={"data": result})
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})
    finally:
        try:
            await incoming.close()
        except Exception:
            pass


@app.get("/v1/users/me/avatar")
async def get_user_avatar(request: Request):
    try:
        ctx = _auth_context_from_request(request)
        metadata = await asyncio.to_thread(service.get_user_avatar_meta, ctx)
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})
    try:
        content = service.storage.read_bytes(metadata["storageKey"])
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=404, content={"error": "avatar_not_found"})

    headers = {
        "Cache-Control": "public, max-age=86400",
        "Content-Disposition": f'inline; filename="{metadata.get("filename", "avatar.webp")}"',
    }
    return Response(
        content=content, media_type=metadata.get("mimeType") or "image/webp", headers=headers
    )


@app.get("/v1/conversations/{conversation_id}/actors/{actor_id}/avatar")
async def get_conversation_actor_avatar(conversation_id: str, actor_id: str, request: Request):
    try:
        ctx = _auth_context_from_request(request)
        metadata = await asyncio.to_thread(
            service.get_conversation_actor_avatar_meta,
            ctx,
            conversation_id,
            actor_id,
        )
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})
    try:
        content = service.storage.read_bytes(metadata["storageKey"])
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=404, content={"error": "avatar_not_found"})

    headers = {
        "Cache-Control": "public, max-age=86400",
        "Content-Disposition": f'inline; filename="{metadata.get("filename", "avatar.webp")}"',
    }
    return Response(
        content=content, media_type=metadata.get("mimeType") or "image/webp", headers=headers
    )


@app.put("/v1/tenants/me/branding/logo")
async def put_tenant_logo(request: Request) -> JSONResponse:
    limited = await _check_upload_rate_limit(request, scope="upload-tenant-logo")
    if limited is not None:
        return limited
    try:
        ctx = _auth_context_from_request(request)
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})

    try:
        form = await request.form()
    except RuntimeError:
        return JSONResponse(status_code=503, content={"error": "multipart_not_available"})

    incoming = form.get("file")
    if incoming is None:
        files = [value for _, value in form.multi_items() if hasattr(value, "filename")]
        incoming = files[0] if files else None
    if incoming is None or not hasattr(incoming, "filename"):
        return JSONResponse(status_code=400, content={"error": "file_required"})

    try:
        payload = await incoming.read(_BRANDING_LOGO_MAX_SIZE_BYTES + 1)
        if len(payload) > _BRANDING_LOGO_MAX_SIZE_BYTES:
            return JSONResponse(status_code=400, content={"error": "file_too_large"})
        content_type = (getattr(incoming, "content_type", "") or "").strip().lower()
        if content_type not in _BRANDING_LOGO_ALLOWED_MIME_TYPES:
            return JSONResponse(status_code=400, content={"error": "invalid_file_type"})
        result = await asyncio.to_thread(
            service.set_tenant_logo,
            ctx,
            filename=getattr(incoming, "filename", "") or "logo",
            content_type=content_type,
            payload=payload,
        )
        return JSONResponse(status_code=200, content={"data": result})
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})
    finally:
        try:
            await incoming.close()
        except Exception:
            pass


@app.get("/v1/tenants/me/branding/logo")
async def get_tenant_logo(request: Request):
    try:
        ctx = _auth_context_from_request(request)
        metadata = await asyncio.to_thread(service.get_tenant_logo_meta, ctx)
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=500, content={"error": "internal_error"})

    if service.storage is None:
        return JSONResponse(status_code=500, content={"error": "storage_not_configured"})
    try:
        content = service.storage.read_bytes(metadata["storageKey"])
    except ApiError as error:
        return JSONResponse(status_code=error.status_code, content={"error": error.message})
    except Exception:
        return JSONResponse(status_code=404, content={"error": "logo_not_found"})

    headers = {
        "Cache-Control": "public, max-age=86400",
        "Content-Disposition": f'inline; filename="{metadata.get("filename", "logo")}"',
    }
    return Response(
        content=content,
        media_type=metadata.get("mimeType") or "application/octet-stream",
        headers=headers,
    )


@app.api_route("/v1/{path:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
async def api_routes(path: str, request: Request) -> JSONResponse:
    _ = path
    return await _dispatch_http_request(request)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    if not _WS_ACCEPTING_NEW_CONNECTIONS:
        await websocket.close(code=1012)
        return

    if _REQUIRE_HTTPS and not _is_secure_websocket_request(websocket):
        await websocket.close(code=4403)
        return

    client_host = _client_ip_for_websocket(websocket)
    if not await _ws_rate_limiter.allow(f"{client_host}:ws"):
        await websocket.close(code=4429)
        return
    if not _is_allowed_websocket_origin(websocket):
        await websocket.close(code=4403)
        return

    ticket = websocket.query_params.get("ticket", "")
    try:
        # consume_ws_session() is sync and performs DB work; keep the async event loop responsive.
        ctx = await asyncio.to_thread(service.consume_ws_session, ticket)
    except ApiError:
        await websocket.close(code=4401)
        return

    async def _send_ws(payload: dict[str, Any]) -> None:
        observe_ws_event("send", str(payload.get("type", "unknown")))
        await websocket.send_json(payload)

    client_id: str | None = None
    await websocket.accept()
    client_id = await ws_hub.register(websocket, ctx)
    registered_client_id = client_id
    await _send_ws(
        {
            "type": "presence",
            "status": "connected",
            "actorId": ctx.actor_id,
            "at": datetime.now(tz=timezone.utc).isoformat(),
        }
    )

    try:
        ws_idle_timeout_seconds = float(os.getenv("HEILKOM_WS_IDLE_TIMEOUT_SECONDS", "120"))
        if ws_idle_timeout_seconds <= 0:
            ws_idle_timeout_seconds = 120.0
    except Exception:
        ws_idle_timeout_seconds = 120.0

    try:
        while True:
            try:
                payload = await asyncio.wait_for(
                    websocket.receive_json(), timeout=ws_idle_timeout_seconds
                )
            except asyncio.TimeoutError:
                await websocket.close(code=4408)
                break
            if not isinstance(payload, dict):
                observe_ws_event("recv", "invalid_payload")
                await _send_ws({"type": "error", "error": "invalid_ws_payload"})
                continue

            event_type = payload.get("type")
            observe_ws_event("recv", str(event_type or "unknown"))
            if event_type == "ping":
                await _send_ws(
                    {
                        "type": "pong",
                        "at": datetime.now(tz=timezone.utc).isoformat(),
                    }
                )
                continue

            if event_type == "subscribe_conversation":
                conversation_id = payload.get("conversationId", "")
                try:
                    # Access check is sync and performs DB work; keep the async event loop responsive.
                    await asyncio.to_thread(service.get_conversation_detail, ctx, conversation_id)
                except ApiError as exc:
                    await _send_ws({"type": "error", "error": exc.message})
                    continue
                await ws_hub.subscribe(registered_client_id, conversation_id)
                await _send_ws(
                    {
                        "type": "subscribed",
                        "conversationId": conversation_id,
                    }
                )
                continue

            if event_type == "unsubscribe_conversation":
                conversation_id = payload.get("conversationId", "")
                await ws_hub.unsubscribe(registered_client_id, conversation_id)
                await _send_ws(
                    {
                        "type": "unsubscribed",
                        "conversationId": conversation_id,
                    }
                )
                continue

            if event_type == "mark_read":
                conversation_id = payload.get("conversationId", "")
                message_id = payload.get("messageId", "")
                try:
                    result = await asyncio.to_thread(
                        service.mark_message_read, ctx, conversation_id, message_id
                    )
                except ApiError as exc:
                    await _send_ws({"type": "error", "error": exc.message})
                    continue
                await ws_hub.broadcast_conversation(
                    ctx.tenant_id,
                    conversation_id,
                    {
                        "type": "message_read",
                        "conversationId": conversation_id,
                        "messageId": message_id,
                        "readBy": result["readBy"],
                        "readAt": result["readAt"],
                    },
                )
                continue

            await _send_ws({"type": "error", "error": "unsupported_ws_event"})
    except WebSocketDisconnect:
        pass
    finally:
        if client_id is not None:
            await ws_hub.unregister(client_id)
