"""Deterministic event and poison-record generator used by demo scripts."""

from __future__ import annotations

import argparse
import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from app.config import Settings
from app.kafka_client import build_producer, publish_event
from app.models import EventType, FinancialEvent


def murmur2(data: bytes) -> int:
    """Kafka's Java-compatible murmur2 hash."""
    length = len(data)
    seed = 0x9747B28C
    m = 0x5BD1E995
    h = (seed ^ length) & 0xFFFFFFFF
    length4 = length // 4
    for index in range(length4):
        offset = index * 4
        k = (
            data[offset]
            | (data[offset + 1] << 8)
            | (data[offset + 2] << 16)
            | (data[offset + 3] << 24)
        )
        k = (k * m) & 0xFFFFFFFF
        k ^= (k & 0xFFFFFFFF) >> 24
        k = (k * m) & 0xFFFFFFFF
        h = (h * m) & 0xFFFFFFFF
        h ^= k
    remaining = length % 4
    offset = length4 * 4
    if remaining >= 3:
        h ^= data[offset + 2] << 16
    if remaining >= 2:
        h ^= data[offset + 1] << 8
    if remaining >= 1:
        h ^= data[offset]
        h = (h * m) & 0xFFFFFFFF
    h ^= (h & 0xFFFFFFFF) >> 13
    h = (h * m) & 0xFFFFFFFF
    h ^= (h & 0xFFFFFFFF) >> 15
    return h


def partition_for(account_id: str, partition_count: int) -> int:
    return (murmur2(account_id.encode()) & 0x7FFFFFFF) % partition_count


def accounts_covering_partitions(prefix: str, partition_count: int, count: int) -> list[str]:
    accounts: list[str] = []
    covered: set[int] = set()
    candidate = 0
    while len(accounts) < count:
        account = f"{prefix}-{candidate:04d}"
        partition = partition_for(account, partition_count)
        if partition not in covered or len(covered) == partition_count:
            accounts.append(account)
            covered.add(partition)
        candidate += 1
    return accounts


def _event(args: argparse.Namespace) -> None:
    settings = Settings.from_env("producer")
    producer = build_producer(settings, "assignment4-cli")
    event = FinancialEvent(
        event_id=(
            UUID(args.event_id) if args.event_id else uuid5(NAMESPACE_URL, args.transaction_id)
        ),
        transaction_id=args.transaction_id,
        account_id=args.account_id,
        event_type=EventType(args.event_type),
        amount=Decimal(args.amount),
        currency=args.currency,
        occurred_at=args.occurred_at or datetime.now(UTC),
        account_sequence=args.sequence,
    )
    meta = publish_event(producer, settings.topic, event)
    print(json.dumps({"event": event.model_dump(mode="json"), **meta}, default=str))


def _fixture(args: argparse.Namespace) -> None:
    settings = Settings.from_env("producer")
    producer = build_producer(settings, f"fixture-{args.run_id}")
    metadata = producer.list_topics(settings.topic, timeout=10)
    topic = metadata.topics.get(settings.topic)
    if topic is None or topic.error:
        raise RuntimeError(f"topic metadata unavailable: {topic.error if topic else 'missing'}")
    partition_count = len(topic.partitions)
    accounts = accounts_covering_partitions(args.run_id, partition_count, args.account_count)
    for sequence in range(1, args.events_per_account + 1):
        for account in accounts:
            transaction_id = f"{args.run_id}:{account}:{sequence}"
            event = FinancialEvent(
                event_id=uuid5(NAMESPACE_URL, transaction_id),
                transaction_id=transaction_id,
                account_id=account,
                event_type=EventType.DEPOSIT if sequence % 2 else EventType.WITHDRAWAL,
                amount=Decimal(sequence) + Decimal("0.25"),
                currency="USD",
                occurred_at=datetime.now(UTC),
                account_sequence=sequence,
            )
            meta = publish_event(producer, settings.topic, event)
            print(
                json.dumps(
                    {
                        "event_id": str(event.event_id),
                        "account_id": account,
                        "account_sequence": sequence,
                        **meta,
                    },
                    separators=(",", ":"),
                ),
                flush=True,
            )
            if args.delay_ms:
                time.sleep(args.delay_ms / 1000)


def _raw(args: argparse.Namespace) -> None:
    settings = Settings.from_env("producer")
    producer = build_producer(settings, "invalid-event-cli")
    errors: list[str] = []
    metadata: dict[str, int] = {}

    def delivered(err, message) -> None:
        if err:
            errors.append(str(err))
        else:
            metadata.update(partition=message.partition(), offset=message.offset())

    producer.produce(
        settings.topic,
        key=args.key.encode(),
        value=args.payload.encode(),
        on_delivery=delivered,
    )
    remaining = producer.flush(10)
    if remaining or errors:
        raise RuntimeError(f"invalid event delivery failed: remaining={remaining}, errors={errors}")
    print(json.dumps({"key": args.key, "payload": args.payload, **metadata}))


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)
    event = commands.add_parser("event")
    event.add_argument("--event-id")
    event.add_argument("--transaction-id", required=True)
    event.add_argument("--account-id", required=True)
    event.add_argument(
        "--event-type", choices=[item.value for item in EventType], default="DEPOSIT"
    )
    event.add_argument("--amount", default="10.00")
    event.add_argument("--currency", default="USD")
    event.add_argument("--sequence", type=int)
    event.add_argument("--occurred-at", help="fixed ISO-8601 timestamp for byte-identical replay")
    event.set_defaults(action=_event)

    fixture = commands.add_parser("fixture")
    fixture.add_argument("--run-id", required=True)
    fixture.add_argument("--account-count", type=int, default=6)
    fixture.add_argument("--events-per-account", type=int, default=5)
    fixture.add_argument("--delay-ms", type=int, default=0)
    fixture.set_defaults(action=_fixture)

    raw = commands.add_parser("raw-invalid")
    raw.add_argument("--key", default="invalid-account")
    raw.add_argument("--payload", default="{not-json")
    raw.set_defaults(action=_raw)
    return root


def main() -> None:
    args = parser().parse_args()
    args.action(args)


if __name__ == "__main__":
    main()
