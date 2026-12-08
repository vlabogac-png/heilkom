"""Access control and validation helpers."""

import os
import re
from collections.abc import Iterable

from heilkom.constants import ROLE_PRACTICE_ADMIN, ROLE_PRACTITIONER, ROLES
from heilkom.errors import ApiError
from heilkom.types import RequestContext

_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def validate_identifier(value: object, label: str) -> None:
    if not isinstance(value, str) or not value or not _ID_PATTERN.fullmatch(value):
        raise ApiError(400, f"invalid_{label}")


def validate_storage_key(storage_key: object) -> None:
    if not isinstance(storage_key, str) or not storage_key:
        raise ApiError(400, "invalid_storage_key")
    if len(storage_key) > 256:
        raise ApiError(400, "storage_key_too_long")
    if storage_key.startswith("/") or ".." in storage_key:
        raise ApiError(400, "invalid_storage_key")


def validate_context(ctx: RequestContext) -> None:
    validate_identifier(ctx.tenant_id, "tenant_id")
    validate_identifier(ctx.actor_id, "actor_id")
    if ctx.role not in ROLES:
        raise ApiError(403, "forbidden_role")
    if not ctx.purpose:
        raise ApiError(403, "missing_purpose")


def assert_role(ctx: RequestContext, allowed_roles: Iterable[str]) -> None:
    allowed = set(allowed_roles)
    # MVP override: practitioner is treated as admin-equivalent.
    if ctx.role == ROLE_PRACTITIONER and ROLE_PRACTICE_ADMIN in allowed:
        return
    if ctx.role not in allowed:
        raise ApiError(403, "forbidden_role")


def assert_purpose(ctx: RequestContext, allowed_purposes: Iterable[str]) -> None:
    # MVP override is now environment-scoped.
    raw_override = os.getenv("HEILKOM_PRACTITIONER_PURPOSE_OVERRIDE")
    if raw_override is None:
        env_name = (os.getenv("HEILKOM_ENV", "development") or "development").strip().lower()
        allow_practitioner_override = env_name == "development"
    else:
        allow_practitioner_override = raw_override.strip().lower() in {"1", "true", "yes", "on"}

    if ctx.role == ROLE_PRACTITIONER and allow_practitioner_override:
        return
    if ctx.purpose not in set(allowed_purposes):
        raise ApiError(403, "forbidden_purpose")
