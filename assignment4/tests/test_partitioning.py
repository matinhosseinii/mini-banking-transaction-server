from __future__ import annotations

from app.cli import accounts_covering_partitions, partition_for


def test_deterministic_accounts_cover_every_partition() -> None:
    accounts = accounts_covering_partitions("proof", 3, 6)
    partitions = [partition_for(account, 3) for account in accounts]
    assert set(partitions) == {0, 1, 2}
    assert partitions == [partition_for(account, 3) for account in accounts]


def test_same_account_always_selects_same_partition() -> None:
    assert {partition_for("account-42", 3) for _ in range(20)} == {partition_for("account-42", 3)}
