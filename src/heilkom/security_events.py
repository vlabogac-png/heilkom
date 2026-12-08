"""Security event types and breach detection for HeilKom."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from dataclasses import dataclass, field
from enum import Enum


class SecurityEventType(str, Enum):
    UNAUTHORIZED_ACCESS_ATTEMPT = "unauthorized_access_attempt"
    MULTIPLE_FAILED_LOGINS = "multiple_failed_logins"
    SQL_INJECTION_ATTEMPT = "sql_injection_attempt"
    XSS_ATTEMPT = "xss_attempt"
    PRIVILEGE_ESCALATION = "privilege_escalation"
    UNEXPECTED_DATA_ACCESS = "unexpected_data_access"
    TAMPERING_DETECTED = "tampering_detected"
    AUTH_TOKEN_LEAK = "auth_token_leak"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    UNUSUAL_VOLUME_ACCESS = "unusual_volume_access"
    BREACH_DETECTED = "breach_detected"
    BREACH_RESOLVED = "breach_resolved"
    BREACH_NOTIFICATION_SENT = "breach_notification_sent"


class BreachSeverity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class SecurityEvent:
    event_type: SecurityEventType
    tenant_id: str | None = None
    actor_id: str | None = None
    severity: str = "LOW"
    ip_address: str | None = None
    user_agent: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    details: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SecurityEvent":
        return cls(
            id=data.get("id", secrets.token_urlsafe(16)),
            tenant_id=data.get("tenant_id"),
            actor_id=data.get("actor_id"),
            event_type=SecurityEventType(data["event_type"]),
            severity=data.get("severity", "LOW"),
            ip_address=data.get("ip_address"),
            user_agent=data.get("user_agent"),
            resource_type=data.get("resource_type"),
            resource_id=data.get("resource_id"),
            details=data.get("details", {}),
            created_at=datetime.fromisoformat(data["created_at"])
            if data.get("created_at")
            else datetime.now(timezone.utc),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "actor_id": self.actor_id,
            "event_type": self.event_type.value,
            "severity": self.severity,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "details": self.details,
            "created_at": self.created_at.isoformat(),
        }


@dataclass
class BreachIncident:
    tenant_id: str
    title: str
    description: str
    severity: BreachSeverity
    affected_data_categories: list[str] = field(default_factory=list)
    affected_patients_count: int = 0
    details: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    status: str = "DETECTED"
    detected_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    notification_due_at: datetime | None = None
    notified_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        if self.notification_due_at is None:
            self.notification_due_at = self.detected_at + timedelta(hours=72)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BreachIncident":
        return cls(
            id=data.get("id", secrets.token_urlsafe(16)),
            tenant_id=data["tenant_id"],
            title=data["title"],
            description=data.get("description", ""),
            severity=BreachSeverity(data.get("severity", "medium")),
            status=data.get("status", "DETECTED"),
            affected_data_categories=data.get("affected_data_categories", []),
            affected_patients_count=data.get("affected_patients_count", 0),
            detected_at=datetime.fromisoformat(data["detected_at"])
            if data.get("detected_at")
            else datetime.now(timezone.utc),
            notification_due_at=datetime.fromisoformat(data["notification_due_at"])
            if data.get("notification_due_at")
            else None,
            notified_at=datetime.fromisoformat(data["notified_at"])
            if data.get("notified_at")
            else None,
            resolved_at=datetime.fromisoformat(data["resolved_at"])
            if data.get("resolved_at")
            else None,
            details=data.get("details", {}),
            created_at=datetime.fromisoformat(data["created_at"])
            if data.get("created_at")
            else datetime.now(timezone.utc),
            updated_at=datetime.fromisoformat(data["updated_at"])
            if data.get("updated_at")
            else datetime.now(timezone.utc),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "tenant_id": self.tenant_id,
            "title": self.title,
            "description": self.description,
            "severity": self.severity.value,
            "status": self.status,
            "affected_data_categories": self.affected_data_categories,
            "affected_patients_count": self.affected_patients_count,
            "detected_at": self.detected_at.isoformat(),
            "notification_due_at": self.notification_due_at.isoformat()
            if self.notification_due_at
            else None,
            "notified_at": self.notified_at.isoformat() if self.notified_at else None,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "details": self.details,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
        }


class BreachDetector:
    THRESHOLD_FAILED_LOGINS_PER_IP = 5
    THRESHOLD_FAILED_LOGINS_PER_ACCOUNT = 10
    THRESHOLD_FAILED_LOGINS_WINDOW_MINUTES = 5
    THRESHOLD_UNUSUAL_VOLUME = 50
    THRESHOLD_UNUSUAL_VOLUME_WINDOW_MINUTES = 5

    def __init__(self) -> None:
        self._failed_login_counts: dict[str, list[float]] = {}
        self._volume_access_counts: dict[str, list[dict[str, Any]]] = {}

    def record_failed_login(self, identifier: str, ip_address: str) -> str | None:
        key = f"{ip_address}:{identifier}"
        now_ts = datetime.now(timezone.utc).timestamp()

        if key not in self._failed_login_counts:
            self._failed_login_counts[key] = []

        self._failed_login_counts[key].append(now_ts)
        self._cleanup_old_events()

        if self._check_login_threshold_exceeded(key, now_ts):
            return "multiple_failed_logins"

        return None

    def record_volume_access(self, actor_id: str, count: int) -> str | None:
        key = actor_id
        now_ts = datetime.now(timezone.utc).timestamp()

        if key not in self._volume_access_counts:
            self._volume_access_counts[key] = []

        self._volume_access_counts[key].append({"time": now_ts, "count": count})
        self._cleanup_old_events()

        if self._check_volume_threshold_exceeded(key, now_ts):
            return "unusual_volume_access"

        return None

    def _cleanup_old_events(self) -> None:
        now_ts = datetime.now(timezone.utc).timestamp()
        window = max(
            self.THRESHOLD_FAILED_LOGINS_WINDOW_MINUTES,
            self.THRESHOLD_UNUSUAL_VOLUME_WINDOW_MINUTES,
        )
        cutoff = now_ts - (window * 60)

        for key in list(self._failed_login_counts.keys()):
            self._failed_login_counts[key] = [
                t for t in self._failed_login_counts[key] if t > cutoff
            ]
            if not self._failed_login_counts[key]:
                del self._failed_login_counts[key]

        for key in list(self._volume_access_counts.keys()):
            self._volume_access_counts[key] = [
                v for v in self._volume_access_counts[key] if v["time"] > cutoff
            ]
            if not self._volume_access_counts[key]:
                del self._volume_access_counts[key]

    def _check_login_threshold_exceeded(self, key: str, now_ts: float) -> bool:
        events = self._failed_login_counts.get(key, [])
        if not events:
            return False

        cutoff = now_ts - (self.THRESHOLD_FAILED_LOGINS_WINDOW_MINUTES * 60)
        recent_count = sum(1 for t in events if t > cutoff)

        return recent_count >= self.THRESHOLD_FAILED_LOGINS_PER_IP

    def _check_volume_threshold_exceeded(self, key: str, now_ts: float) -> bool:
        events = self._volume_access_counts.get(key, [])
        if not events:
            return False

        cutoff = now_ts - (self.THRESHOLD_UNUSUAL_VOLUME_WINDOW_MINUTES * 60)
        recent_events = [v for v in events if v["time"] > cutoff]
        total = sum(v["count"] for v in recent_events)

        return total >= self.THRESHOLD_UNUSUAL_VOLUME
