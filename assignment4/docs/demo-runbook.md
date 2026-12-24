# Demo runbook (12–14 minutes)

Before recording, run `./scripts/status.sh`; keep a terminal in `assignment4/`. Commands below
are deterministic, but each experiment creates a fresh run ID.

## 0:00–2:00 — workloads and architecture

```bash
kubectl -n assignment4 get pod,service,pvc
kubectl -n assignment4 exec kafka-0 -- /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --describe --topic financial-events
```

Explain one persistent KRaft broker, persistent PostgreSQL, producer Deployment, two pods in
each independent group, key=`account_id`, RF=1 limitation, and derived—not authoritative—data.

## 2:00–4:00 — independent and parallel consumption

```bash
./scripts/experiments/01_parallel_consumers.sh
```

Point to two member IDs, all three partitions, analytics processing from both pod prefixes, and
60 rows in each service.

## 4:00–6:00 — pod failure and rebalance

```bash
./scripts/experiments/02_consumer_pod_failure.sh
```

Show the named deleted pod, before/after memberships, continued log offsets, and 180 unique rows
per group.

## 6:00–7:30 — identical replay

```bash
./scripts/experiments/03_repeated_event.sh
```

Compare identical JSON at two offsets, then show one SQL effect and
`duplicate_suppressed`. Explain SQL-before-offset crash safety.

## 7:30–9:00 — key and ordering

```bash
./scripts/experiments/04_partition_ordering.sh
```

Show direct topic keys/partitions/offsets and SQL arrays `{1,...,8}`. State that ordering is
per partition/account, not global.

## 9:00–11:00 — poison event, DLQ, recovery

```bash
./scripts/experiments/05_invalid_dlq.sh
```

Show two group-specific envelopes, their source coordinates/error/raw payload, lag 0, and the
corrected redrive. Explain that source commit occurs only after DLQ acknowledgement.

## 11:00–13:00 — controlled offset replay

```bash
./scripts/experiments/06_offset_restart.sh
```

Show stopped analytics pods, three `NEW-OFFSET` values, six suppressions after restart, stable
row count, and fraud before/after files. Explain why reset requires an inactive group.

## Recovery during recording

```bash
./scripts/status.sh
kubectl -n assignment4 get events --sort-by=.lastTimestamp | tail -20
kubectl -n assignment4 logs kafka-0 --tail=80
kubectl -n assignment4 logs -l app=analytics --prefix --tail=80
./scripts/deploy.sh
```

Do not delete PVCs. If a script fails, retain its evidence directory, explain the observed
failure, restore with `deploy.sh`, and rerun with a new run ID.

