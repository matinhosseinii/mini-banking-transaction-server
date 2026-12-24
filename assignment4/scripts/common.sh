#!/usr/bin/env bash
set -Eeuo pipefail

A4_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
A4_NAMESPACE="${A4_NAMESPACE:-assignment4}"
A4_EVIDENCE_ROOT="${A4_EVIDENCE_ROOT:-${A4_ROOT}/evidence}"

require_tools() {
  local missing=0
  for tool in kubectl minikube; do
    if ! command -v "${tool}" >/dev/null; then
      echo "FAIL: missing prerequisite: ${tool}" >&2
      missing=1
    fi
  done
  (( missing == 0 ))
}

preflight() {
  require_tools
  minikube status >/dev/null
  kubectl get namespace "${A4_NAMESPACE}" >/dev/null
  kubectl -n "${A4_NAMESPACE}" wait --for=condition=available deployment/producer \
    deployment/analytics deployment/fraud --timeout=180s >/dev/null
  kubectl -n "${A4_NAMESPACE}" get pod kafka-0 postgres-0 >/dev/null
}

new_evidence_dir() {
  local experiment="$1"
  A4_RUN_ID="${experiment}-$(date -u +%Y%m%d%H%M%S)"
  A4_EVIDENCE_DIR="${A4_EVIDENCE_ROOT}/${A4_RUN_ID}"
  mkdir -p "${A4_EVIDENCE_DIR}"
  export A4_RUN_ID A4_EVIDENCE_DIR
  printf 'Evidence: %s\nRun ID: %s\n' "${A4_EVIDENCE_DIR}" "${A4_RUN_ID}"
}

producer_exec() {
  local pod
  pod="$(kubectl -n "${A4_NAMESPACE}" get pod -l app=producer \
    -o jsonpath='{.items[0].metadata.name}')"
  kubectl -n "${A4_NAMESPACE}" exec "${pod}" -- "$@"
}

kafka_exec() {
  kubectl -n "${A4_NAMESPACE}" exec kafka-0 -- "$@"
}

psql_exec() {
  kubectl -n "${A4_NAMESPACE}" exec postgres-0 -- \
    psql -v ON_ERROR_STOP=1 -U assignment4 -d financial_events "$@"
}

group_describe() {
  local group="$1"
  kafka_exec /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
    --describe --group "${group}"
}

wait_for_sql_count() {
  local sql="$1" expected="$2" timeout_seconds="${3:-120}"
  local deadline=$((SECONDS + timeout_seconds)) actual
  while (( SECONDS < deadline )); do
    actual="$(psql_exec -Atc "${sql}" | tr -d '[:space:]')"
    if [[ "${actual}" == "${expected}" ]]; then
      return 0
    fi
    sleep 2
  done
  echo "FAIL: expected SQL count ${expected}, observed ${actual:-<none>}" >&2
  return 1
}

capture_standard_state() {
  kubectl -n "${A4_NAMESPACE}" get pod,service,pvc -o wide >"${A4_EVIDENCE_DIR}/kubernetes-state.txt"
  group_describe financial-analytics >"${A4_EVIDENCE_DIR}/analytics-offsets.txt"
  group_describe fraud-detection >"${A4_EVIDENCE_DIR}/fraud-offsets.txt"
}

pass() {
  echo "PASS: $*"
}

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

