"""PostgreSQL migration and atomic idempotent derived processing."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import psycopg

from app.models import EventType, FinancialEvent


@dataclass(frozen=True, slots=True)
class MessageMeta:
    topic: str
    partition: int
    offset: int


def signed_amount(event: FinancialEvent) -> Decimal:
    return event.amount if event.event_type == EventType.DEPOSIT else -event.amount


def fraud_decision(event: FinancialEvent, threshold: Decimal) -> tuple[bool, str]:
    flagged = event.amount >= threshold or (
        event.event_type == EventType.WITHDRAWAL and event.amount >= threshold / 2
    )
    return flagged, "amount_threshold" if flagged else "none"


def migrate(database_url: str) -> None:
    sql = Path(__file__).resolve().parents[1].joinpath("db/schema.sql").read_text()
    with psycopg.connect(database_url) as connection:
        connection.execute(sql)


def process_event(
    database_url: str,
    service: str,
    group_id: str,
    event: FinancialEvent,
    meta: MessageMeta,
    fraud_threshold: Decimal = Decimal("10000.00"),
) -> bool:
    """Apply one derived effect and dedup marker in the same DB transaction."""
    with psycopg.connect(database_url) as connection, connection.transaction():
        inserted = connection.execute(
            """
            INSERT INTO processed_events
                (group_id,event_id,service,topic,partition_id,kafka_offset,account_id,account_sequence)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
            ON CONFLICT (group_id,event_id) DO NOTHING
            RETURNING event_id
            """,
            (
                group_id,
                event.event_id,
                service,
                meta.topic,
                meta.partition,
                meta.offset,
                event.account_id,
                event.account_sequence,
            ),
        ).fetchone()
        if inserted is None:
            return False

        if service == "analytics":
            signed = signed_amount(event)
            connection.execute(
                """INSERT INTO analytics_events
                   (event_id,account_id,account_sequence,event_type,signed_amount,currency,topic,partition_id,kafka_offset)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    event.event_id,
                    event.account_id,
                    event.account_sequence,
                    event.event_type.value,
                    signed,
                    event.currency,
                    meta.topic,
                    meta.partition,
                    meta.offset,
                ),
            )
            connection.execute(
                """INSERT INTO analytics_accounts (account_id,event_count,signed_flow)
                   VALUES (%s,1,%s)
                   ON CONFLICT (account_id) DO UPDATE SET
                     event_count=analytics_accounts.event_count+1,
                     signed_flow=analytics_accounts.signed_flow+EXCLUDED.signed_flow,
                     updated_at=now()""",
                (event.account_id, signed),
            )
        elif service == "fraud":
            flagged, reason = fraud_decision(event, fraud_threshold)
            connection.execute(
                """INSERT INTO fraud_results
                   (event_id,account_id,account_sequence,event_type,amount,currency,flagged,reason,topic,partition_id,kafka_offset)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    event.event_id,
                    event.account_id,
                    event.account_sequence,
                    event.event_type.value,
                    event.amount,
                    event.currency,
                    flagged,
                    reason,
                    meta.topic,
                    meta.partition,
                    meta.offset,
                ),
            )
        else:
            raise ValueError(f"unsupported consumer service: {service}")
    return True
