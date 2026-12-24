# Completion audit

Verified locally on 2026-12-17. `PASS` means a command was actually executed; registry and
human submission actions are explicitly not claimed.

| Criterion | Status | Evidence |
|---|---|---|
| Assignments 1–3 preserved | PASS | `git status`/diff show no paths under those directories changed. |
| Versioned producer and meaningful key | PASS | 24 tests; experiments show strict events and exact account keys. |
| Main topic >=3 partitions | PASS | Live topic description: 3 partitions, RF=1, ISR=1. |
| Two independent groups, 2 pods each | PASS | Live group descriptions and experiment 1 evidence. |
| Manual offsets + SQL atomic dedup | PASS | Unit rollback/dedup tests and experiments 3/6. |
| PostgreSQL derived persistence | PASS | Migration Job completed; all experiments queried real tables. |
| Retry and acknowledged DLQ | PASS | Code/unit evidence plus experiment 5's two envelopes and lag 0. |
| Persistent KRaft/PostgreSQL Kubernetes workloads | PASS | Both StatefulSets ready and PVCs Bound. |
| Config, Secret, probes, logs/counters | PASS | Live healthy Deployments; runtime Secret; captured structured logs. |
| Experiment 1 parallel processing | PASS | `exp01-20261217184536`. |
| Experiment 2 pod failure | PASS | `exp02-20261217184554`. |
| Experiment 3 identical replay | PASS | `exp03-20261217184704`. |
| Experiment 4 key/order | PASS | `exp04-20261217184752`. |
| Experiment 5 invalid/DLQ/redrive | PASS | `exp05-20261217184815`. |
| Experiment 6 offset replay | PASS | `exp06-20261217184844`. |
| Ruff check and format check | PASS | 17 Python files checked. |
| Pytest | PASS | 24 passed. |
| Docker image build/load | PASS | `assignment4-app:local`, local digest `sha256:cccb3043...`, loaded in Minikube. |
| Kustomize/server schema validation | PASS | `kubectl kustomize` plus server-side dry run. |
| Remote registry push | UNVERIFIED | No registry credentials/authorization; exact commands are in README. |
| Demo video/LMS submission | UNVERIFIED | Human recording and submission task; runbook is complete. |

## Actual image references

- Application: `assignment4-app:local` (verified local image, `IfNotPresent`).
- Broker: `apache/kafka:4.4.0`.
- Database: `postgres:16-alpine`.
- Build base: `python:3.12-slim`.

Branch: `feat/assignment4-kafka`. No remote push or commit was performed. The bonus
three-broker failure experiment is explicitly out of scope.

