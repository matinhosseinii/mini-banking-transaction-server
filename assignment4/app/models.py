"""Versioned financial event and dead-letter schemas."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any
from uuid import UUID, uuid4

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
)

ACCOUNT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


class EventType(StrEnum):
    DEPOSIT = "DEPOSIT"
    WITHDRAWAL = "WITHDRAWAL"


def _utc_datetime(value: Any) -> Any:
    if isinstance(value, str) and value.endswith("Z"):
        return value[:-1] + "+00:00"
    return value


UtcDateTime = Annotated[datetime, BeforeValidator(_utc_datetime)]


class FinancialEvent(BaseModel):
    """Immutable v1 event placed on the financial-events topic."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int = Field(default=1, ge=1, le=1)
    event_id: UUID = Field(default_factory=uuid4)
    transaction_id: str = Field(min_length=1, max_length=128)
    account_id: str = Field(min_length=1, max_length=64)
    event_type: EventType
    amount: Decimal = Field(gt=Decimal("0"), max_digits=20, decimal_places=2)
    currency: str = Field(default="USD", pattern=r"^[A-Z]{3}$")
    occurred_at: UtcDateTime = Field(default_factory=lambda: datetime.now(UTC))
    account_sequence: int | None = Field(default=None, ge=1)

    @field_validator("account_id")
    @classmethod
    def account_id_is_canonical(cls, value: str) -> str:
        if not ACCOUNT_RE.fullmatch(value):
            raise ValueError("account_id must be canonical ASCII identifier")
        return value

    @field_validator("occurred_at")
    @classmethod
    def occurred_at_is_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value.astimezone(UTC)

    @field_serializer("amount")
    def serialize_amount(self, value: Decimal) -> str:
        return format(value, "f")

    @field_serializer("occurred_at")
    def serialize_occurred_at(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")

    def to_bytes(self) -> bytes:
        return self.model_dump_json().encode()

    def message_key(self) -> bytes:
        return self.account_id.encode()

    @classmethod
    def from_bytes(cls, payload: bytes) -> FinancialEvent:
        return cls.model_validate_json(payload)


class DeadLetter(BaseModel):
    """Envelope retaining the exact poison record and its provenance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dlq_id: str
    source_group: str
    source_topic: str
    source_partition: int
    source_offset: int
    original_key: str | None
    original_payload: str
    error: str
    failed_at: UtcDateTime = Field(default_factory=lambda: datetime.now(UTC))

    @field_serializer("failed_at")
    def serialize_failed_at(self, value: datetime) -> str:
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")

    def to_bytes(self) -> bytes:
        return json.dumps(self.model_dump(mode="json"), separators=(",", ":")).encode()
