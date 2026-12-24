from __future__ import annotations

import base64
import json

import pytest

from app.config import Settings
from app.consumer import _decode, _publish_dlq, consumer_config
from app.models import FinancialEvent
from tests.test_models import event


class FakeMessage:
    def __init__(self, value: bytes, key: bytes = b"account-1") -> None:
        self._value = value
        self._key = key

    def value(self) -> bytes:
        return self._value

    def key(self) -> bytes:
        return self._key

    def topic(self) -> str:
        return "financial-events"

    def partition(self) -> int:
        return 2

    def offset(self) -> int:
        return 19


class FakeProducer:
    def __init__(self) -> None:
        self.key: bytes | None = None
        self.value: bytes | None = None

    def produce(self, topic, key, value, on_delivery) -> None:
        self.key = key
        self.value = value
        on_delivery(None, object())

    def flush(self, timeout: int) -> int:
        return 0


def test_manual_offset_configuration() -> None:
    config = consumer_config(Settings(service="analytics", group_id="financial-analytics"))
    assert config["enable.auto.commit"] is False
    assert config["enable.auto.offset.store"] is False
    assert config["auto.offset.reset"] == "earliest"


def test_decode_rejects_key_account_mismatch() -> None:
    with pytest.raises(ValueError, match="does not match"):
        _decode(FakeMessage(event().to_bytes(), b"other-account"))


def test_decode_valid_message() -> None:
    decoded = _decode(FakeMessage(event().to_bytes()))
    assert isinstance(decoded, FinancialEvent)


def test_dlq_retains_payload_and_stable_provenance_identity() -> None:
    producer = FakeProducer()
    settings = Settings(service="analytics", group_id="financial-analytics")
    message = FakeMessage(b"not-json", b"bad-account")
    identity = _publish_dlq(producer, settings, message, ValueError("bad"))
    envelope = json.loads(producer.value)
    assert identity == "financial-analytics:financial-events:2:19"
    assert producer.key.decode() == identity
    assert base64.b64decode(envelope["original_payload"]) == b"not-json"
    assert envelope["source_group"] == "financial-analytics"
