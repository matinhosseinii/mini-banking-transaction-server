#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"
preflight
new_evidence_dir exp01

expected=60
producer_exec python -m app.cli fixture --run-id "${A4_RUN_ID}" \
  --account-count 6 --events-per-account 10 | tee "${A4_EVIDENCE_DIR}/produced.jsonl"
wait_for_sql_count "SELECT count(*) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%'" "${expected}"
wait_for_sql_count "SELECT count(*) FROM fraud_results WHERE account_id LIKE '${A4_RUN_ID}-%'" "${expected}"

kafka_exec /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --describe --group financial-analytics --members --verbose \
  | tee "${A4_EVIDENCE_DIR}/analytics-members.txt"
kubectl -n "${A4_NAMESPACE}" logs -l app=analytics --prefix=true --since=15m \
  | grep "${A4_RUN_ID}" | tee "${A4_EVIDENCE_DIR}/analytics-processing.log"
psql_exec -P pager=off -c "SELECT service,count(*) AS events,count(DISTINCT partition_id) AS partitions FROM processed_events WHERE account_id LIKE '${A4_RUN_ID}-%' GROUP BY service ORDER BY service" \
  | tee "${A4_EVIDENCE_DIR}/sql-results.txt"

pods_processing="$(sed -n 's/^\[pod\/\([^/]*\)\/[^]]*\].*/\1/p' "${A4_EVIDENCE_DIR}/analytics-processing.log" | sort -u | wc -l)"
partitions="$(psql_exec -Atc "SELECT count(DISTINCT partition_id) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%'" | tr -d '[:space:]')"
capture_standard_state
[[ "${pods_processing}" -ge 2 ]] || fail "fewer than two analytics instances processed the fixture"
[[ "${partitions}" == "3" ]] || fail "fixture did not span all three partitions"
pass "two same-group instances processed ${expected} events across three partitions; both services persisted independent results"

