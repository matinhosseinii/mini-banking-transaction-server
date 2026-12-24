"""At-least-once Kafka consumer with atomic database effects and poison isolation."""

from __future__ import annotations

import base64
import json
import logging
import signal
import threading
import time
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg
from confluent_kafka import Consumer, KafkaError, KafkaException, Message, Producer

from app.config import Settings
from app.database import MessageMeta, process_event
from app.kafka_client import build_producer
from app.logging_config import configure_logging
from app.models import DeadLetter, FinancialEvent

log = logging.getLogger("consumer")


class HealthState:
    def __init__(self) -> None:
        self.live = True
        self.ready = False
        self.processed = 0
        self.duplicates = 0
        self.dlq = 0
        self.errors = 0


class HealthHandler(BaseHTTPRequestHandler):
    state: HealthState

    def do_GET(self) -> None:
        if self.path not in {"/health", "/ready", "/metrics"}:
            self.send_response(404)
            self.end_headers()
            return
        ok = self.state.live and (self.path != "/ready" or self.state.ready)
        payload = json.dumps(
            {
                "status": "ok" if ok else "not_ready",
                "processed": self.state.processed,
                "duplicates": self.state.duplicates,
                "dlq": self.state.dlq,
                "errors": self.state.errors,
            }
        ).encode()
        self.send_response(200 if ok else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args: object) -> None:
        return


def start_health_server(state: HealthState, port: int) -> ThreadingHTTPServer:
    handler = type("BoundHealthHandler", (HealthHandler,), {"state": state})
    server = ThreadingHTTPServer(("0.0.0.0", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def consumer_config(settings: Settings) -> dict[str, object]:
    return {
        "bootstrap.servers": settings.bootstrap_servers,
        "group.id": settings.group_id,
        "client.id": f"{settings.service}-{settings.instance_id}",
        "enable.auto.commit": False,
        "enable.auto.offset.store": False,
        "auto.offset.reset": "earliest",
        # Eager range assignment matches the explicit assign/unassign callbacks below.
        "partition.assignment.strategy": "range",
        "session.timeout.ms": 10_000,
        "max.poll.interval.ms": 300_000,
    }


def _log_context(settings: Settings, message: Message | None = None) -> dict[str, object]:
    context: dict[str, object] = {
        "service": settings.service,
        "group_id": settings.group_id,
        "instance_id": settings.instance_id,
    }
    if message is not None:
        context.update(
            topic=message.topic(), partition=message.partition(), offset=message.offset()
        )
    return context


def _publish_dlq(producer: Producer, settings: Settings, message: Message, error: Exception) -> str:
    dlq_id = f"{settings.group_id}:{message.topic()}:{message.partition()}:{message.offset()}"
    key = message.key().decode(errors="replace") if message.key() else None
    envelope = DeadLetter(
        dlq_id=dlq_id,
        source_group=settings.group_id,
        source_topic=message.topic(),
        source_partition=message.partition(),
        source_offset=message.offset(),
        original_key=key,
        original_payload=base64.b64encode(message.value() or b"").decode(),
        error=f"{type(error).__name__}: {error}"[:1000],
    )
    failures: list[str] = []

    def delivered(err, _) -> None:
        if err is not None:
            failures.append(str(err))

    producer.produce(
        settings.dlq_topic,
        key=dlq_id.encode(),
        value=envelope.to_bytes(),
        on_delivery=delivered,
    )
    remaining = producer.flush(10)
    if remaining or failures:
        raise RuntimeError(
            f"DLQ publication not acknowledged: remaining={remaining}, errors={failures}"
        )
    return dlq_id


def _decode(message: Message) -> FinancialEvent:
    event = FinancialEvent.from_bytes(message.value() or b"")
    key = (message.key() or b"").decode()
    if key != event.account_id:
        raise ValueError(f"message key {key!r} does not match account_id {event.account_id!r}")
    return event


def run(settings: Settings) -> None:
    if settings.service not in {"analytics", "fraud"} or not settings.group_id:
        raise ValueError("SERVICE must be analytics or fraud with a group id")
    if not settings.database_url:
        raise ValueError("DATABASE_URL is required")

    state = HealthState()
    health_server = start_health_server(state, settings.health_port)
    consumer = Consumer(consumer_config(settings))
    dlq_producer = build_producer(settings, f"{settings.service}-dlq-{settings.instance_id}")
    stopping = False

    def stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    def assigned(client: Consumer, partitions) -> None:
        client.assign(partitions)
        state.ready = True
        log.info(
            "partitions assigned",
            extra={
                "event": "partitions_assigned",
                **_log_context(settings),
                "assignments": [f"{p.topic}[{p.partition}]@{p.offset}" for p in partitions],
            },
        )

    def revoked(client: Consumer, partitions) -> None:
        state.ready = False
        log.info(
            "partitions revoked",
            extra={
                "event": "partitions_revoked",
                **_log_context(settings),
                "assignments": [f"{p.topic}[{p.partition}]" for p in partitions],
            },
        )
        client.unassign()

    consumer.subscribe([settings.topic], on_assign=assigned, on_revoke=revoked)
    log.info("consumer started", extra={"event": "consumer_started", **_log_context(settings)})
    try:
        while not stopping:
            message = consumer.poll(1.0)
            if message is None:
                continue
            if message.error():
                if message.error().code() == KafkaError._PARTITION_EOF:
                    continue
                raise KafkaException(message.error())
            try:
                event = _decode(message)
            except Exception as exc:
                try:
                    dlq_id = _publish_dlq(dlq_producer, settings, message, exc)
                    consumer.commit(message=message, asynchronous=False)
                    state.dlq += 1
                    log.warning(
                        "poison event isolated",
                        extra={
                            "event": "event_sent_to_dlq",
                            **_log_context(settings, message),
                            "outcome": dlq_id,
                            "error": str(exc),
                        },
                    )
                except Exception as dlq_error:
                    state.errors += 1
                    log.exception(
                        "DLQ failed; source offset retained",
                        extra={
                            "event": "dlq_publish_failed",
                            **_log_context(settings, message),
                            "error": str(dlq_error),
                        },
                    )
                    time.sleep(settings.retry_backoff_ms / 1000)
                    raise RuntimeError(
                        "DLQ unavailable; exiting without committing or advancing source"
                    ) from dlq_error
                continue

            applied: bool | None = None
            for attempt in range(1, settings.retry_attempts + 1):
                try:
                    applied = process_event(
                        settings.database_url,
                        settings.service,
                        settings.group_id,
                        event,
                        MessageMeta(message.topic(), message.partition(), message.offset()),
                        Decimal(settings.fraud_threshold),
                    )
                    break
                except psycopg.Error as exc:
                    state.errors += 1
                    log.warning(
                        "transient database failure",
                        extra={
                            "event": "processing_retry",
                            **_log_context(settings, message),
                            "event_id": str(event.event_id),
                            "outcome": attempt,
                            "error": str(exc),
                        },
                    )
                    time.sleep((settings.retry_backoff_ms * attempt) / 1000)
            if applied is None:
                raise RuntimeError(
                    "database retry budget exhausted; exiting without committing source offset"
                )

            consumer.commit(message=message, asynchronous=False)
            if applied:
                state.processed += 1
                outcome = "applied"
            else:
                state.duplicates += 1
                outcome = "duplicate_suppressed"
            log.info(
                "event processed",
                extra={
                    "event": "event_processed",
                    **_log_context(settings, message),
                    "event_id": str(event.event_id),
                    "account_id": event.account_id,
                    "outcome": outcome,
                },
            )
    finally:
        state.ready = False
        consumer.close()
        dlq_producer.flush(10)
        health_server.shutdown()
        state.live = False


def main() -> None:
    configure_logging()
    run(Settings.from_env())


if __name__ == "__main__":
    main()
