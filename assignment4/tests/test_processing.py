from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

import pytest

from app.database import MessageMeta, fraud_decision, process_event, signed_amount
from app.models import EventType, FinancialEvent


def make_event(event_type: EventType = EventType.DEPOSIT, amount: str = "100.00") -> FinancialEvent:
    return FinancialEvent(
        event_id=UUID("22222222-2222-4222-8222-222222222222"),
        transaction_id="tx",
        account_id="acct",
        event_type=event_type,
        amount=Decimal(amount),
        occurred_at=datetime(2026, 12, 17, tzinfo=UTC),
        account_sequence=1,
    )


def test_signed_flow_is_derived_not_a_balance() -> None:
    assert signed_amount(make_event()) == Decimal("100.00")
    assert signed_amount(make_event(EventType.WITHDRAWAL)) == Decimal("-100.00")


@pytest.mark.parametrize(
    ("kind", "amount", "flagged"),
    [
        (EventType.DEPOSIT, "9999.99", False),
        (EventType.DEPOSIT, "10000", True),
        (EventType.WITHDRAWAL, "5000", True),
        (EventType.WITHDRAWAL, "4999.99", False),
    ],
)
def test_fraud_rule_is_deterministic(kind: EventType, amount: str, flagged: bool) -> None:
    decision, reason = fraud_decision(make_event(kind, amount), Decimal("10000"))
    assert decision is flagged
    assert reason == ("amount_threshold" if flagged else "none")


class Result:
    def __init__(self, row: tuple[str] | None = None) -> None:
        self.row = row

    def fetchone(self) -> tuple[str] | None:
        return self.row


class Transaction:
    def __init__(self, connection: FakeConnection) -> None:
        self.connection = connection

    def __enter__(self) -> Transaction:
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        self.connection.rolled_back = exc is not None
        self.connection.committed = exc is None
        return False


class FakeConnection:
    def __init__(self, duplicate: bool = False, fail_derived: bool = False) -> None:
        self.duplicate = duplicate
        self.fail_derived = fail_derived
        self.statements: list[str] = []
        self.committed = False
        self.rolled_back = False

    def __enter__(self) -> FakeConnection:
        return self

    def __exit__(self, exc_type, exc, traceback) -> bool:
        return False

    def transaction(self) -> Transaction:
        return Transaction(self)

    def execute(self, sql: str, params=None) -> Result:
        normalized = " ".join(sql.split())
        self.statements.append(normalized)
        if normalized.startswith("INSERT INTO processed_events"):
            return Result(None if self.duplicate else ("event",))
        if self.fail_derived:
            raise RuntimeError("derived write failed")
        return Result()


def test_duplicate_marker_prevents_second_derived_effect(monkeypatch) -> None:
    connection = FakeConnection(duplicate=True)
    monkeypatch.setattr("app.database.psycopg.connect", lambda _: connection)
    applied = process_event(
        "postgresql://test",
        "analytics",
        "financial-analytics",
        make_event(),
        MessageMeta("financial-events", 1, 10),
    )
    assert applied is False
    assert len(connection.statements) == 1
    assert connection.committed


def test_dedup_and_derived_write_rollback_together(monkeypatch) -> None:
    connection = FakeConnection(fail_derived=True)
    monkeypatch.setattr("app.database.psycopg.connect", lambda _: connection)
    with pytest.raises(RuntimeError, match="derived write failed"):
        process_event(
            "postgresql://test",
            "analytics",
            "financial-analytics",
            make_event(),
            MessageMeta("financial-events", 1, 10),
        )
    assert connection.rolled_back
    assert not connection.committed
