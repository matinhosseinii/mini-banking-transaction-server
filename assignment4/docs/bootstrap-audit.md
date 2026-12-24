# Bootstrap audit

The source of truth was read first from `assignment4-codex-kit-v2/ASSIGNMENT_4_SOURCE.pdf`,
then reconciled with `CODEX_GOAL.md` and `ARCHITECTURE_DECISIONS.md`.

## Existing repository patterns examined

- `assignment3/server/app/config.py`: immutable environment-backed settings and fail-fast
  validation informed `app/config.py`.
- `assignment3/server/app/database.py`: short-lived synchronous database scopes informed the
  explicit psycopg transaction boundary.
- `assignment3/server/app/logging_config.py`: structured JSON logging informed the smaller
  allowlisted Kafka metadata logger.
- `assignment3/server/Dockerfile`: Python 3.12, unbuffered output, and a non-root runtime user
  were retained. Assignment 4 does not retain the environment-specific Debian mirror edit or
  OS packages because binary wheels require neither.
- `assignment3/k8s/applications.yaml`: resource limits, named ports, and readiness/liveness
  probe patterns were retained.
- Assignment 3's pytest layout and pinned dev tools informed `tests/`, `requirements-dev.txt`,
  and `pyproject.toml`.

## Deliberately excluded

The sharded account servers, gateway, coordinator, 2PC, Patroni, HAProxy, HPA, and bank-balance
logic are unrelated to event distribution and were not copied. Kafka stores events and derived
processing inputs; it is not an authoritative ledger. Assignments 1–3 were not modified.

## Environment audit

Docker, kubectl, and Minikube were available. Required base images were already cached locally.
Minikube was initially stopped and was started using its existing Docker-driver profile. The
local Python environment already contained FastAPI, Pydantic, psycopg, pytest, and Ruff;
`confluent-kafka` was the only new runtime client family introduced. No `AGENTS.md` existed.

