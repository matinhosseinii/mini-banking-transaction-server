from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest
from pydantic import ValidationError

from app.models import EventType, FinancialEvent


def event(**changes: object) -> FinancialEvent:
    values = {
        "event_id": UUID("11111111-1111-4111-8111-111111111111"),
        "transaction_id": "tx-1",
        "account_id": "account-1",
        "event_type": EventType.DEPOSIT,
        "amount": Decimal("12.30"),
        "currency": "USD",
        "occurred_at": datetime(2026, 12, 17, tzinfo=UTC),
        "account_sequence": 1,
    }
    values.update(changes)
    return FinancialEvent(**values)


def test_serialization_round_trip_preserves_decimal_string_and_utc() -> None:
    original = event()
    payload = original.to_bytes()
    assert b'"amount":"12.30"' in payload
    assert b'"occurred_at":"2026-12-17T00:00:00Z"' in payload
    assert FinancialEvent.from_bytes(payload) == original


def test_message_key_is_exact_canonical_account_id() -> None:
    assert event(account_id="acct.A-_9").message_key() == b"acct.A-_9"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("amount", "0"),
        ("currency", "usd"),
        ("account_id", "bad account"),
        ("schema_version", 2),
        ("occurred_at", "2026-12-17T00:00:00"),
    ],
)
def test_invalid_event_rejected(field: str, value: object) -> None:
    with pytest.raises(ValidationError):
        event(**{field: value})


def test_extra_field_rejected() -> None:
    with pytest.raises(ValidationError):
        FinancialEvent.model_validate({**event().model_dump(), "balance": "100.00"})
