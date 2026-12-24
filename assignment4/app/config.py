"""Environment-backed configuration for producer and consumers."""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass


def _positive_int(name: str, default: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    bootstrap_servers: str = "kafka:9092"
    topic: str = "financial-events"
    dlq_topic: str = "financial-events.dlq"
    database_url: str = ""
    service: str = "producer"
    group_id: str = ""
    instance_id: str = ""
    retry_attempts: int = 3
    retry_backoff_ms: int = 250
    fraud_threshold: str = "10000.00"
    health_port: int = 8080

    @classmethod
    def from_env(cls, service: str | None = None) -> Settings:
        selected = service or os.getenv("SERVICE", "producer")
        groups = {
            "analytics": "financial-analytics",
            "fraud": "fraud-detection",
        }
        return cls(
            bootstrap_servers=os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka:9092"),
            topic=os.getenv("KAFKA_TOPIC", "financial-events"),
            dlq_topic=os.getenv("KAFKA_DLQ_TOPIC", "financial-events.dlq"),
            database_url=os.getenv("DATABASE_URL", ""),
            service=selected,
            group_id=os.getenv("KAFKA_GROUP_ID", groups.get(selected, "")),
            instance_id=os.getenv("INSTANCE_ID", socket.gethostname()),
            retry_attempts=_positive_int("RETRY_ATTEMPTS", 3),
            retry_backoff_ms=_positive_int("RETRY_BACKOFF_MS", 250),
            fraud_threshold=os.getenv("FRAUD_THRESHOLD", "10000.00"),
            health_port=_positive_int("HEALTH_PORT", 8080),
        )
