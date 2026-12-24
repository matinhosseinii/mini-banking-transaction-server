# Required experiments: verified results

All runs below were executed on 2026-12-17 in namespace `assignment4` against Kafka 4.4.0 and
PostgreSQL 16. Reruns create ignored timestamped output under `evidence/`; curated copies of only
these six verified passing runs are Git-tracked under `docs/evidence/`. Each command is safe to
rerun and exits nonzero unless its observed Kafka/SQL invariants pass.

| # | Script and verified run | Status | Observed database/Kafka evidence |
|---|---|---|---|
| 1 | `01_parallel_consumers.sh`, `exp01-20261217184536` | PASS | 60 analytics + 60 fraud rows, 3 partitions; Kafka listed two analytics members and logs showed both processed records. |
| 2 | `02_consumer_pod_failure.sh`, `exp02-20261217184554` | PASS | Deleted `analytics-...-2qd22` during 180 events; replacement joined, assignments changed, and each service had 180 distinct dedup rows. |
| 3 | `03_repeated_event.sh`, `exp03-20261217184704` | PASS | Byte-identical event appeared at partition 1 offsets 50 and 51; each group had one ledger row, one derived effect, and replay log said `duplicate_suppressed`. |
| 4 | `04_partition_ordering.sh`, `exp04-20261217184752` | PASS | Three accounts mapped to partitions 0, 1, 2; Kafka key/partition/offset output and SQL `array_agg(... ORDER BY kafka_offset)` both showed 1–8. |
| 5 | `05_invalid_dlq.sh`, `exp05-20261217184815` | PASS | Invalid record was partition 1 offset 68; two DLQ envelopes retained distinct source groups/provenance; both source groups reached offset 70 with lag 0; corrected event produced two results. |
| 6 | `06_offset_restart.sh`, `exp06-20261217184844` | PASS | Analytics was inactive, each partition shifted back 2, then caught up with six duplicate suppressions; analytics row total stayed unchanged and fraud group was never reset. |

## Evidence map and commands

1. `docs/evidence/exp01-20261217184536/analytics-members.txt`, `analytics-processing.log`,
   `sql-results.txt`, and both offset files prove parallel same-group work and independent
   service output.
2. `docs/evidence/exp02-20261217184554/members-before.txt`, `deleted-pod.txt`,
   `members-after.txt`, `rebalance-and-processing.log`, and `sql-results.txt` prove failure,
   recovery, and unique completion.
3. `docs/evidence/exp03-20261217184704/{first-send,replay-send}.json`, `sql-dedup.txt`, and
   `analytics-dedup.log` prove two offsets but one effect.
4. `docs/evidence/exp04-20261217184752/kafka-key-partition-offset.txt` is direct topic evidence;
   `sql-ordering.txt` is deterministic database-order evidence.
5. `docs/evidence/exp05-20261217184815/dlq-records.txt` contains the envelopes;
   `*-source-progress.txt`, `analytics-dlq.log`, and `redrive-corrected.json` prove isolation,
   progress, and recovery.
6. `docs/evidence/exp06-20261217184844/offset-reset.txt`, before/after group files,
   `replay-dedup.log`, and `sql-results.txt` prove controlled replay.

Run one or all:

```bash
cd assignment4
./scripts/experiments/01_parallel_consumers.sh
make experiments
```

The first experimental run of #4 (`exp04-20261217184720`) produced correct topic and SQL
records but its harness treated the bounded console consumer's normal timeout as failure. The
harness was corrected to require nonempty topic evidence while tolerating that inspection
timeout; `exp04-20261217184752` is the authoritative PASS. The earlier #3 run was superseded by
the cited run after fixing `occurred_at` to prove byte-identical replay.

