"""FastAPI demo event producer; this is deliberately not a banking ledger API."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from confluent_kafka import Producer
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel

from app.config import Settings
from app.kafka_client import build_producer, publish_event
from app.logging_config import configure_logging
from app.models import FinancialEvent

configure_logging()
log = logging.getLogger("producer")


class PublishedEvent(BaseModel):
    event: FinancialEvent
    topic: str
    partition: int
    offset: int


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings.from_env("producer")
    producer = build_producer(settings, "financial-event-api")
    app.state.settings = settings
    app.state.producer = producer
    yield
    producer.flush(10)


app = FastAPI(
    title="Assignment 4 Demo Financial Event Producer",
    description="Publishes derived-processing events; it is not an authoritative banking API.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready")
def ready(request: Request) -> dict[str, str]:
    producer: Producer = request.app.state.producer
    settings: Settings = request.app.state.settings
    metadata = producer.list_topics(settings.topic, timeout=3)
    if metadata.topics.get(settings.topic) is None or metadata.topics[settings.topic].error:
        raise HTTPException(status_code=503, detail="Kafka topic unavailable")
    return {"status": "ready", "topic": settings.topic}


@app.post("/events", response_model=PublishedEvent, status_code=201)
def create_event(event: FinancialEvent, request: Request) -> PublishedEvent:
    """Publish a caller-supplied stable event_id, permitting deliberate replay."""
    settings: Settings = request.app.state.settings
    try:
        meta = publish_event(request.app.state.producer, settings.topic, event)
    except Exception as exc:
        log.exception("event publish failed", extra={"event": "publish_failed", "error": str(exc)})
        raise HTTPException(status_code=503, detail="Kafka publish failed") from exc
    log.info(
        "event published",
        extra={
            "event": "event_published",
            "event_id": str(event.event_id),
            "account_id": event.account_id,
            "topic": settings.topic,
            "partition": meta["partition"],
            "offset": meta["offset"],
        },
    )
    return PublishedEvent(event=event, topic=settings.topic, **meta)
