"""Small JSON logger suitable for Kubernetes log collection."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "event": getattr(record, "event", record.getMessage()),
        }
        for name in (
            "service",
            "group_id",
            "instance_id",
            "event_id",
            "account_id",
            "topic",
            "partition",
            "offset",
            "outcome",
            "error",
            "assignments",
        ):
            value = getattr(record, name, None)
            if value is not None:
                data[name] = value
        return json.dumps(data, separators=(",", ":"), default=str)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(os_log_level())


def os_log_level() -> str:
    import os

    return os.getenv("LOG_LEVEL", "INFO").upper()
