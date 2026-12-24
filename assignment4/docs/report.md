# Technical report: real-time financial event processing

## 1. Scope and architecture

This system demonstrates event-driven distribution rather than rebuilding the Assignment 3
bank. A FastAPI producer publishes validated financial events. A single Kafka 4.4.0 KRaft
broker distributes them to analytics and fraud detection as independent consumer groups. Each
group has two Kubernetes pods. PostgreSQL stores durable dedup identities and derived results.
Kafka and PostgreSQL use persistent volumes; application services use Deployments.

The single broker is the deliberate mandatory-scope design. Multi-broker failure and replica
recovery are bonus work and are not claimed. Consequently RF=1 cannot tolerate broker or
storage loss.

## 2. Schema, keys, and partitions

Schema v1 contains a stable UUID event ID, transaction ID, account ID, event type, decimal
string amount, currency, UTC occurrence timestamp, and optional per-account sequence. Only
deposit and withdrawal are accepted. Strict Pydantic validation rejects unknown or malformed
fields. Decimal/NUMERIC avoids binary floating-point money errors.

`financial-events` has three partitions and RF=1. The message key is exactly the canonical
account ID. The idempotent producer uses `acks=all`, effectively unlimited retries, five
in-flight requests, and murmur2 partitioning. Serial sends for an account preserve its append
order within one partition. Kafka supplies no global order or cross-account transaction
atomicity.

## 3. Consumer groups and processing

`financial-analytics` and `fraud-detection` independently receive every source event. Two
members per group share three partitions under the range assignor. Assignment and revocation
logs identify pod, group, and partitions. Event logs identify topic, partition, offset, event,
account, and applied/duplicate result.

Auto commit and auto offset store are disabled. The consumer validates an event, commits the
dedup record and derived writes in one SQL transaction, and only then synchronously commits the
Kafka offset. `processed_events` has primary key `(group_id,event_id)`. A replay after SQL
commit but before offset commit sees the conflict, performs no derived write, and advances the
offset. The guarantee is at-least-once delivery with effectively-once DB effects, not an
end-to-end distributed transaction.

Analytics stores a signed flow per event plus count/flow aggregates; these are not balances.
Fraud stores a deterministic threshold decision. Independent tables retain event identity,
account sequence, partition, and offset for auditing.

## 4. Failure, retry, and DLQ

Database errors are transient: processing retries three times in order with backoff. Exhaustion
terminates the pod without offset commit, preventing later same-partition effects from passing
the failure. Kubernetes restarts the consumer. Invalid schema or a key/account mismatch is a
poison event. The consumer publishes an acknowledged group-specific DLQ envelope before
committing the source offset.

The envelope includes stable `group:topic:partition:offset` identity, group, source metadata,
key, original bytes encoded in base64, error, and UTC failure time. If the DLQ is unavailable,
the source offset remains. A crash after DLQ acknowledgement and before source commit may
duplicate the envelope, but stable identity makes this inspectable. Correction/redrive is an
explicit operator action.

## 5. Kubernetes and operations

Kafka and PostgreSQL are StatefulSets with 2 GiB and 1 GiB PVCs. Kafka uses stable KRaft ID,
stable controller DNS, in-cluster advertised broker DNS, and a ClusterIP client service. An
idempotent Job creates main and DLQ topics; another applies idempotent SQL. Configuration is a
ConfigMap, while `deploy.sh` generates a random Secret. Images use explicit tags and are loaded
locally.
Probes, resource requests/limits, structured logs, consumer counters, group tools, and SQL
queries provide health and processing observability.

The verified application image is the locally built `assignment4-app:local` with
`imagePullPolicy: IfNotPresent`; the broker and database images are `apache/kafka:4.4.0` and
`postgres:16-alpine`, and the application build base is `python:3.12-slim`. No Docker Hub image
has been published yet. For publication, the local application image must be pushed under a
unique release tag that will not be overwritten, both application manifests updated to that
reference, and `scripts/deploy.sh` rerun. That workflow deletes and recreates the completed Jobs
before applying them, avoiding an invalid update to a Job's immutable pod template while
preserving Kafka/PostgreSQL StatefulSets and PVC data.

## 6. Experimental results

All six mandatory scripts passed using direct Kafka and SQL evidence. Two same-group members
processed a 60-event fixture across all partitions, while both services independently stored
60 results. Deleting one analytics pod during a 180-event workload caused a replacement and
rebalance; each service ended with 180 unique effects.

Publishing one byte-identical event twice created adjacent source offsets but one effect in
each service. Three ordered accounts mapped to three partitions and each database sequence was
1–8 in Kafka-offset order. A malformed record created one DLQ envelope per group, did not block
source progress, and a corrected redrive processed normally. Finally, the inactive analytics
group was shifted back two offsets per partition; it logged six duplicate suppressions, caught
up, and changed no derived row count, while fraud offsets were not reset. Exact run IDs and
evidence files are documented in `required-experiments.md` and preserved under `docs/evidence/`.

## 7. Limitations

RF=1 and single-instance PostgreSQL have no HA. There is no atomic Kafka/SQL transaction, TLS,
SASL, schema registry, long-term metrics backend, or automatic DLQ remediation. The fixed fraud
rule is educational rather than a real risk model. The application image has been published to Docker Hub as `matinhosseinii/mini-banking-assignment4:assignment4-20261224`. These limits are explicit and do not weaken the demonstrated mandatory
partition, group, replay, dedup, DLQ, and offset behavior.

