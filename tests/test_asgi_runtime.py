from __future__ import annotations

import importlib
import os
import pathlib
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from heilkom.auth import mint_hs256_token


class AsgiRuntimeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = f"{self.temp_dir.name}/heilkom.sqlite"
        # Use real time so JWTs minted in tests are not expired when the suite runs later.
        self.now = datetime.now(timezone.utc).replace(microsecond=0)

        self.jwt_secret = "test-secret-with-minimum-length-32!"
        self.jwt_issuer = "heilkom"
        self.jwt_audience = "heilkom-api"

        self._env_backup: dict[str, str | None] = {}
        for key in (
            "HEILKOM_DB_PATH",
            "HEILKOM_DATABASE_URL",
            "HEILKOM_AUTH_MODE",
            "HEILKOM_JWT_SECRET",
            "HEILKOM_JWT_ISSUER",
            "HEILKOM_JWT_AUDIENCE",
            "HEILKOM_ENV",
            "HEILKOM_REQUIRE_HTTPS",
            "HEILKOM_DEV_TOKEN_LOGIN",
            "HEILKOM_ALLOW_HEADER_AUTH",
            "HEILKOM_DATA_AT_REST_MODE",
            "HEILKOM_AUTH_RATE_LIMIT_WINDOW_SECONDS",
            "HEILKOM_AUTH_RATE_LIMIT_MAX_REQUESTS",
            "HEILKOM_TRUST_PROXY_HEADERS",
            "HEILKOM_TRUSTED_PROXY_CIDRS",
            "HEILKOM_METRICS_ENABLED",
            "HEILKOM_CORS_ORIGINS",
            "HEILKOM_WS_ALLOWED_ORIGINS",
        ):
            self._env_backup[key] = os.getenv(key)

        os.environ["HEILKOM_DB_PATH"] = self.db_path
        os.environ.pop("HEILKOM_DATABASE_URL", None)
        os.environ["HEILKOM_AUTH_MODE"] = "HS256"
        os.environ["HEILKOM_JWT_SECRET"] = self.jwt_secret
        os.environ["HEILKOM_JWT_ISSUER"] = self.jwt_issuer
        os.environ["HEILKOM_JWT_AUDIENCE"] = self.jwt_audience

        import heilkom.asgi as asgi_module

        self.asgi_module = importlib.reload(asgi_module)
        self.client = TestClient(self.asgi_module.app)

    def _reload_client(self) -> None:
        self.client.close()
        self.asgi_module = importlib.reload(self.asgi_module)
        self.client = TestClient(self.asgi_module.app)

    def tearDown(self) -> None:
        self.client.close()
        for key, value in self._env_backup.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temp_dir.cleanup()

    def _token(self, *, tenant_id: str, actor_id: str, role: str, purpose: str) -> str:
        return mint_hs256_token(
            secret=self.jwt_secret,
            claims={
                "tid": tenant_id,
                "sub": actor_id,
                "role": role,
                "purpose": purpose,
                "iss": self.jwt_issuer,
                "aud": self.jwt_audience,
                "exp": int((self.now + timedelta(hours=1)).timestamp()),
            },
        )

    def _auth_headers(
        self, *, tenant_id: str, actor_id: str, role: str, purpose: str
    ) -> dict[str, str]:
        return {
            "authorization": f"Bearer {self._token(tenant_id=tenant_id, actor_id=actor_id, role=role, purpose=purpose)}"
        }

    def test_v1_responses_have_no_store_header(self) -> None:
        response = self.client.get("/v1/auth/config")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers.get("cache-control"), "no-store")

        health = self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertIsNone(health.headers.get("cache-control"))
        payload = health.json()
        self.assertEqual(payload["data"]["status"], "ok")
        self.assertEqual(payload["data"]["checks"]["db"], "ok")

    def test_metrics_endpoint_can_be_enabled_and_disabled(self) -> None:
        disabled_response = self.client.get("/metrics")
        self.assertEqual(disabled_response.status_code, 404)
        self.assertEqual(disabled_response.json(), {"error": "not_found"})

        os.environ["HEILKOM_METRICS_ENABLED"] = "true"
        self._reload_client()
        enabled_response = self.client.get("/metrics")
        self.assertEqual(enabled_response.status_code, 200)
        self.assertIn("text/plain", enabled_response.headers.get("content-type", ""))
        self.assertIn("heilkom_http_requests_total", enabled_response.text)

        os.environ["HEILKOM_METRICS_ENABLED"] = "false"
        self._reload_client()
        disabled_response = self.client.get("/metrics")
        self.assertEqual(disabled_response.status_code, 404)
        self.assertEqual(disabled_response.json(), {"error": "not_found"})

        os.environ.pop("HEILKOM_METRICS_ENABLED", None)
        self._reload_client()

    def test_production_rejects_insecure_cors_origin(self) -> None:
        os.environ["HEILKOM_ENV"] = "production"
        os.environ["HEILKOM_DATA_AT_REST_MODE"] = "volume_encrypted"
        os.environ["HEILKOM_CORS_ORIGINS"] = "http://example.com"
        self.client.close()
        with self.assertRaises(RuntimeError):
            importlib.reload(self.asgi_module)
        os.environ.pop("HEILKOM_ENV", None)
        os.environ.pop("HEILKOM_DATA_AT_REST_MODE", None)
        os.environ.pop("HEILKOM_CORS_ORIGINS", None)
        self.asgi_module = importlib.reload(self.asgi_module)
        self.client = TestClient(self.asgi_module.app)

    def test_production_rejects_dev_token_login_enabled(self) -> None:
        os.environ["HEILKOM_ENV"] = "production"
        os.environ["HEILKOM_DATA_AT_REST_MODE"] = "volume_encrypted"
        os.environ["HEILKOM_DEV_TOKEN_LOGIN"] = "true"
        self.client.close()
        with self.assertRaises(RuntimeError):
            importlib.reload(self.asgi_module)
        os.environ.pop("HEILKOM_ENV", None)
        os.environ.pop("HEILKOM_DATA_AT_REST_MODE", None)
        os.environ.pop("HEILKOM_DEV_TOKEN_LOGIN", None)
        self.asgi_module = importlib.reload(self.asgi_module)
        self.client = TestClient(self.asgi_module.app)

    def test_production_rejects_header_auth_fallback(self) -> None:
        os.environ["HEILKOM_ENV"] = "production"
        os.environ["HEILKOM_DATA_AT_REST_MODE"] = "volume_encrypted"
        os.environ["HEILKOM_ALLOW_HEADER_AUTH"] = "true"
        self.client.close()
        with self.assertRaises(RuntimeError):
            importlib.reload(self.asgi_module)
        os.environ.pop("HEILKOM_ENV", None)
        os.environ.pop("HEILKOM_DATA_AT_REST_MODE", None)
        os.environ.pop("HEILKOM_ALLOW_HEADER_AUTH", None)
        self.asgi_module = importlib.reload(self.asgi_module)
        self.client = TestClient(self.asgi_module.app)

    def test_production_requires_data_at_rest_mode(self) -> None:
        os.environ["HEILKOM_ENV"] = "production"
        os.environ.pop("HEILKOM_DATA_AT_REST_MODE", None)
        self.client.close()
        with self.assertRaises(RuntimeError):
            importlib.reload(self.asgi_module)
        os.environ.pop("HEILKOM_ENV", None)
        self.asgi_module = importlib.reload(self.asgi_module)
        self.client = TestClient(self.asgi_module.app)

    def test_https_required_blocks_insecure_v1_and_allows_forwarded_https(self) -> None:
        os.environ["HEILKOM_REQUIRE_HTTPS"] = "true"
        self._reload_client()

        blocked = self.client.get("/v1/auth/config")
        self.assertEqual(blocked.status_code, 400)
        self.assertEqual(blocked.json(), {"error": "https_required"})

        allowed = self.client.get("/v1/auth/config", headers={"x-forwarded-proto": "https"})
        self.assertEqual(allowed.status_code, 200)

        os.environ.pop("HEILKOM_REQUIRE_HTTPS", None)
        self._reload_client()

    def test_websocket_rejects_invalid_ticket(self) -> None:
        with self.assertRaises(WebSocketDisconnect) as error:
            with self.client.websocket_connect("/ws?ticket=invalid"):
                pass
        self.assertEqual(error.exception.code, 4401)

    def test_websocket_rejects_disallowed_origin(self) -> None:
        os.environ["HEILKOM_WS_ALLOWED_ORIGINS"] = "https://app.heilkom.example"
        self._reload_client()

        with self.assertRaises(WebSocketDisconnect) as error:
            with self.client.websocket_connect(
                "/ws?ticket=invalid", headers={"origin": "https://evil.example"}
            ):
                pass
        self.assertEqual(error.exception.code, 4403)

        os.environ.pop("HEILKOM_WS_ALLOWED_ORIGINS", None)
        self._reload_client()

    def test_auth_endpoints_use_dedicated_rate_limit(self) -> None:
        os.environ["HEILKOM_AUTH_RATE_LIMIT_WINDOW_SECONDS"] = "60"
        os.environ["HEILKOM_AUTH_RATE_LIMIT_MAX_REQUESTS"] = "1"
        self._reload_client()

        first = self.client.post("/v1/auth/login", json={"email": "a@b.com", "password": "invalid"})
        self.assertIn(first.status_code, {400, 401})
        second = self.client.post(
            "/v1/auth/login", json={"email": "a@b.com", "password": "invalid"}
        )
        self.assertEqual(second.status_code, 429)
        self.assertEqual(second.json(), {"error": "rate_limited"})

        os.environ.pop("HEILKOM_AUTH_RATE_LIMIT_WINDOW_SECONDS", None)
        os.environ.pop("HEILKOM_AUTH_RATE_LIMIT_MAX_REQUESTS", None)
        self._reload_client()

    def test_forwarded_ip_parser_uses_leftmost_address(self) -> None:
        resolved = self.asgi_module._forwarded_client_ip(  # type: ignore[attr-defined]
            {
                "x-forwarded-for": "198.51.100.10, 10.0.0.5",
                "x-real-ip": "203.0.113.5",
            }
        )
        self.assertEqual(resolved, "198.51.100.10")

    def test_websocket_ping_subscribe_and_mark_read(self) -> None:
        headers = self._auth_headers(
            tenant_id="tenantA",
            actor_id="hpA",
            role="PRACTITIONER",
            purpose="treatment",
        )
        patient_headers = self._auth_headers(
            tenant_id="tenantA",
            actor_id="patientA",
            role="PATIENT",
            purpose="treatment",
        )

        created = self.client.post(
            "/v1/conversations",
            headers=headers,
            json={"conversationId": "conv-ws-1", "patientId": "patientA"},
        )
        self.assertEqual(created.status_code, 201)

        message = self.client.post(
            "/v1/conversations/conv-ws-1/messages",
            headers=headers,
            json={"messageId": "msg-ws-1", "body": "Hallo"},
        )
        self.assertEqual(message.status_code, 201)

        session = self.client.post("/v1/ws/session", headers=patient_headers, json={})
        self.assertEqual(session.status_code, 200)
        ticket = session.json()["data"]["ticket"]

        with self.client.websocket_connect(f"/ws?ticket={ticket}") as websocket:
            presence = websocket.receive_json()
            self.assertEqual(presence["type"], "presence")

            websocket.send_json({"type": "ping"})
            pong = websocket.receive_json()
            self.assertEqual(pong["type"], "pong")

            websocket.send_json({"type": "subscribe_conversation", "conversationId": "conv-ws-1"})
            subscribed = websocket.receive_json()
            self.assertEqual(subscribed, {"type": "subscribed", "conversationId": "conv-ws-1"})

            websocket.send_json(
                {"type": "mark_read", "conversationId": "conv-ws-1", "messageId": "msg-ws-1"}
            )
            message_read = websocket.receive_json()
            self.assertEqual(message_read["type"], "message_read")
            self.assertEqual(message_read["conversationId"], "conv-ws-1")
            self.assertEqual(message_read["messageId"], "msg-ws-1")
            self.assertEqual(message_read["readBy"], ["patientA"])


if __name__ == "__main__":
    unittest.main()
