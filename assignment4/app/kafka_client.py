"""Kafka clients with assignment-required durability settings."""

from __future__ import annotations

from confluent_kafka import Producer

from app.config import Settings
from app.models import FinancialEvent


def producer_config(settings: Settings, client_id: str) -> dict[str, object]:
    return {
        "bootstrap.servers": settings.bootstrap_servers,
        "client.id": client_id,
        "acks": "all",
        "enable.idempotence": True,
        "retries": 2_147_483_647,
        "max.in.flight.requests.per.connection": 5,
        "delivery.timeout.ms": 120_000,
        "partitioner": "murmur2_random",
    }


def build_producer(settings: Settings, client_id: str) -> Producer:
    return Producer(producer_config(settings, client_id))


def publish_event(
    producer: Producer, topic: str, event: FinancialEvent, timeout: float = 10
) -> dict[str, int]:
    result: dict[str, int] = {}
    error: list[Exception] = []

    def delivered(err, message) -> None:
        if err is not None:
            error.append(RuntimeError(str(err)))
        else:
            result.update(partition=message.partition(), offset=message.offset())

    producer.produce(topic, key=event.message_key(), value=event.to_bytes(), on_delivery=delivered)
    remaining = producer.flush(timeout)
    if remaining:
        raise TimeoutError(f"{remaining} Kafka message(s) not delivered")
    if error:
        raise error[0]
    return result
