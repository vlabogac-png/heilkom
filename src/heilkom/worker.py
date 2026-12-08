"""Retention worker process for scheduled cleanup jobs."""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import time
from datetime import datetime, timezone

from heilkom.db import Database
from heilkom.service import HeilKomService

LOGGER = logging.getLogger("heilkom.worker")


class _JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.getMessage()),
            "message": record.getMessage(),
        }
        for key in (
            "deleted_conversations",
            "deleted_record_entries",
            "deleted_users",
            "executed_at",
            "signal",
        ):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        for key in ("notification_reminders_sent",):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def _configure_logging() -> None:
    level_name = os.getenv("HEILKOM_LOG_LEVEL", "INFO").strip().upper() or "INFO"
    log_format = os.getenv("HEILKOM_LOG_FORMAT", "plain").strip().lower()
    level = getattr(logging, level_name, logging.INFO)
    if not logging.getLogger().handlers:
        handler = logging.StreamHandler()
        if log_format == "json":
            handler.setFormatter(_JsonLogFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
            )
        logging.basicConfig(level=level, handlers=[handler])
    LOGGER.setLevel(level)


def _ensure_runtime_guards() -> None:
    env_name = (os.getenv("HEILKOM_ENV", "development") or "development").strip().lower()
    if env_name != "production":
        return
    mode = (os.getenv("HEILKOM_DATA_AT_REST_MODE", "") or "").strip().lower()
    if mode not in {"volume_encrypted", "managed_tde"}:
        raise RuntimeError("HEILKOM_DATA_AT_REST_MODE must be set for production")


def run_once(db_dsn: str) -> dict[str, object]:
    database = Database(db_dsn)
    service = HeilKomService(database)
    retention = service.run_retention_job()
    reminders = service.run_notification_reminder_job()
    return {
        **retention,
        "notificationRemindersSent": reminders.get("sent", 0),
    }


def run_forever(db_dsn: str, interval_seconds: int) -> None:
    stop_requested = False

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal stop_requested
        stop_requested = True
        LOGGER.info(
            "retention worker signal received",
            extra={"event": "retention_worker_signal_received", "signal": signum},
        )

    handlers: dict[int, object] = {}
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            handlers[sig] = signal.getsignal(sig)
            signal.signal(sig, _handle_signal)
        except Exception:
            continue

    try:
        LOGGER.info("retention worker started", extra={"event": "retention_worker_started"})
        while not stop_requested:
            try:
                result = run_once(db_dsn)
                LOGGER.info(
                    "retention worker run completed",
                    extra={
                        "event": "retention_worker_run",
                        "deleted_conversations": result.get("deletedConversations", 0),
                        "deleted_record_entries": result.get("deletedRecordEntries", 0),
                        "deleted_users": result.get("deletedUsers", 0),
                        "notification_reminders_sent": result.get("notificationRemindersSent", 0),
                        "executed_at": result.get("executedAt", ""),
                    },
                )
            except Exception:
                LOGGER.exception(
                    "retention worker run failed",
                    extra={"event": "retention_worker_run_failed"},
                )

            if stop_requested:
                break
            time.sleep(interval_seconds)
    finally:
        for sig, original in handlers.items():
            try:
                signal.signal(sig, original)
            except Exception:
                continue
        LOGGER.info("retention worker stopped", extra={"event": "retention_worker_stopped"})


def main() -> None:
    _configure_logging()
    _ensure_runtime_guards()

    parser = argparse.ArgumentParser(description="Run HeilKom retention worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="run a single retention iteration and exit",
    )
    args = parser.parse_args()

    db_dsn = os.getenv("HEILKOM_DATABASE_URL") or os.getenv("HEILKOM_DB_PATH", "heilkom.db")
    interval_seconds = int(os.getenv("HEILKOM_RETENTION_INTERVAL_SECONDS", "300"))
    if interval_seconds < 5:
        raise ValueError("HEILKOM_RETENTION_INTERVAL_SECONDS must be >= 5")

    if args.once:
        try:
            result = run_once(db_dsn)
            LOGGER.info(
                "retention worker run completed",
                extra={
                    "event": "retention_worker_run",
                    "deleted_conversations": result.get("deletedConversations", 0),
                    "deleted_record_entries": result.get("deletedRecordEntries", 0),
                    "deleted_users": result.get("deletedUsers", 0),
                    "notification_reminders_sent": result.get("notificationRemindersSent", 0),
                    "executed_at": result.get("executedAt", ""),
                },
            )
        except Exception:
            LOGGER.exception(
                "retention worker run failed",
                extra={"event": "retention_worker_run_failed"},
            )
            raise
        return

    run_forever(db_dsn, interval_seconds)


if __name__ == "__main__":
    main()
