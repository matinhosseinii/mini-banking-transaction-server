#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"
preflight
new_evidence_dir exp02

expected=180
victim="$(kubectl -n "${A4_NAMESPACE}" get pod -l app=analytics -o jsonpath='{.items[0].metadata.name}')"
kafka_exec /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --describe --group financial-analytics --members --verbose >"${A4_EVIDENCE_DIR}/members-before.txt"
producer_exec python -m app.cli fixture --run-id "${A4_RUN_ID}" \
  --account-count 6 --events-per-account 30 --delay-ms 40 \
  >"${A4_EVIDENCE_DIR}/produced.jsonl" &
producer_pid=$!
sleep 2
kubectl -n "${A4_NAMESPACE}" delete pod "${victim}" --wait=false \
  | tee "${A4_EVIDENCE_DIR}/deleted-pod.txt"
wait "${producer_pid}"
kubectl -n "${A4_NAMESPACE}" rollout status deployment/analytics --timeout=180s
wait_for_sql_count "SELECT count(*) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%'" "${expected}" 180
wait_for_sql_count "SELECT count(*) FROM fraud_results WHERE account_id LIKE '${A4_RUN_ID}-%'" "${expected}" 180

kafka_exec /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --describe --group financial-analytics --members --verbose \
  | tee "${A4_EVIDENCE_DIR}/members-after.txt"
kubectl -n "${A4_NAMESPACE}" logs -l app=analytics --prefix=true --since=15m \
  | grep -E "${A4_RUN_ID}|partitions_(assigned|revoked)" \
  | tee "${A4_EVIDENCE_DIR}/rebalance-and-processing.log"
psql_exec -P pager=off -c "SELECT service,count(*) AS dedup_rows,count(DISTINCT event_id) AS unique_events FROM processed_events WHERE account_id LIKE '${A4_RUN_ID}-%' GROUP BY service ORDER BY service" \
  | tee "${A4_EVIDENCE_DIR}/sql-results.txt"
capture_standard_state
pass "deleted ${victim}; replacement/rebalance completed and both services contain exactly ${expected} unique effects"

