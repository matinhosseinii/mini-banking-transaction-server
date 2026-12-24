# Assignment 4: Real-Time Financial Event Processing

This self-contained assignment publishes demo financial events to Kafka and independently
derives analytics and fraud outputs in PostgreSQL. It never changes authoritative account
balances. The deployment uses one Kafka 4.4.0 KRaft broker because broker replication is a
bonus, not a mandatory requirement.

## Architecture at a glance

- FastAPI producer: validated `POST /events`, `/health`, and `/ready`.
- Kafka: `financial-events` (3 partitions, RF=1) keyed by exact `account_id`; separate DLQ.
- Analytics: group `financial-analytics`, 2 pods, signed-flow/count derived output.
- Fraud: group `fraud-detection`, 2 pods, deterministic threshold decisions.
- PostgreSQL 16: atomic per-group dedup marker plus derived write; persistent volume.
- Delivery: Kafka at-least-once, manual synchronous offset commit after the SQL transaction;
  effectively-once database effects through `PRIMARY KEY (group_id,event_id)`.

See [architecture.md](docs/architecture.md) for invariants and failure behavior.

## Prerequisites and one-command path

Docker, Minikube, `kubectl`, Bash, OpenSSL, 4 CPUs, and about 4 GiB Minikube memory are
recommended. The configured image tags are `python:3.12-slim`, `apache/kafka:4.4.0`, and
`postgres:16-alpine`.

```bash
cd assignment4
./scripts/start-minikube.sh
./scripts/build.sh
./scripts/deploy.sh
./scripts/status.sh
```

`deploy.sh` creates a random namespace-scoped database password if the Secret is absent. It
does not print or commit it. The deployment is isolated in namespace `assignment4`.

## Local quality checks

```bash
cd assignment4
../.venv/bin/python -m pip install -r requirements-dev.txt
../.venv/bin/ruff check app tests
../.venv/bin/ruff format --check app tests
../.venv/bin/pytest -q
kubectl kustomize k8s >/tmp/assignment4.yaml
kubectl apply --dry-run=server -f /tmp/assignment4.yaml
```

## Produce and inspect

The API accepts a caller-supplied stable UUID, so an identical request can intentionally be
replayed. In one terminal:

```bash
kubectl -n assignment4 port-forward service/producer 8000:8000
```

```bash
curl -sS http://127.0.0.1:8000/ready
curl -sS -X POST http://127.0.0.1:8000/events \
  -H 'content-type: application/json' \
  -d '{"schema_version":1,"event_id":"11111111-1111-4111-8111-111111111111","transaction_id":"demo-1","account_id":"acct-7","event_type":"DEPOSIT","amount":"25.00","currency":"USD","occurred_at":"2026-12-17T00:00:00Z","account_sequence":1}'
```

Direct operational evidence:

```bash
kubectl -n assignment4 exec kafka-0 -- /opt/kafka/bin/kafka-topics.sh \
  --bootstrap-server kafka:9092 --describe --topic financial-events
kubectl -n assignment4 exec kafka-0 -- /opt/kafka/bin/kafka-consumer-groups.sh \
  --bootstrap-server kafka:9092 --describe --group financial-analytics
kubectl -n assignment4 exec postgres-0 -- psql -U assignment4 -d financial_events \
  -c 'TABLE analytics_accounts'
kubectl -n assignment4 logs -l app=analytics --prefix --tail=50
```

## Mandatory experiments

Each script performs its own preflight, uses a unique fixture prefix, waits on observed SQL
state, exits nonzero on failure, and writes ignored local evidence under `evidence/`. A curated,
Git-tracked copy of the six verified passing runs is under [`docs/evidence/`](docs/evidence/);
superseded runs are intentionally excluded.

```bash
./scripts/experiments/01_parallel_consumers.sh
./scripts/experiments/02_consumer_pod_failure.sh
./scripts/experiments/03_repeated_event.sh
./scripts/experiments/04_partition_ordering.sh
./scripts/experiments/05_invalid_dlq.sh
./scripts/experiments/06_offset_restart.sh
# Or all six:
make experiments
```

The last verified outcomes and evidence interpretation are in
[required-experiments.md](docs/required-experiments.md).

## Image references and registry publication

The checked-in manifests use `assignment4-app:local` with `IfNotPresent`; this is the image used
by the verified Minikube deployment. `scripts/build.sh` builds it from the repository root and
loads it into Minikube. For Docker Hub publication, choose a unique release tag that will not be
overwritten, push that exact image, update every application image reference, and reuse the safe
deployment workflow:

```bash
export A4_REGISTRY_USER=YOUR_DOCKERHUB_USER
export A4_RELEASE=assignment4-20261220
docker tag assignment4-app:local "${A4_REGISTRY_USER}/mini-banking-assignment4:${A4_RELEASE}"
docker login
docker push "${A4_REGISTRY_USER}/mini-banking-assignment4:${A4_RELEASE}"
sed -i "s|assignment4-app:local|${A4_REGISTRY_USER}/mini-banking-assignment4:${A4_RELEASE}|g" \
  k8s/jobs.yaml k8s/applications.yaml
./scripts/deploy.sh
```

`deploy.sh` preserves the existing Kafka/PostgreSQL StatefulSets and PVCs, deletes and recreates
the two completed initialization Jobs before applying their changed pod templates, and rolls out
the application Deployments. Do not use `kubectl apply -k k8s` for this image update: an existing
Job's pod template is immutable. The application image has been published to Docker Hub as `matinhosseinii/mini-banking-assignment4:assignment4-20261224`. Do not change the configured Kafka/PostgreSQL tags as part of application image
publication.

## Stop and cleanup

The safe default preserves the namespace and PVC data:

```bash
./scripts/cleanup.sh
```

Only an explicit opt-in deletes the isolated namespace and persistent data:

```bash
PURGE_ASSIGNMENT4_DATA=YES ./scripts/cleanup.sh
```

## Limits

One RF=1 broker has no broker-failure availability or replicated durability. Offset commits
and database transactions are not one distributed transaction, so a crash between them causes
a harmless replay. A crash after DLQ acknowledgement but before source commit can duplicate a
DLQ envelope; `dlq_id=group:topic:partition:offset` makes that detectable. TLS/SASL, schema
registry, production monitoring, and the optional three-broker bonus are intentionally absent.

