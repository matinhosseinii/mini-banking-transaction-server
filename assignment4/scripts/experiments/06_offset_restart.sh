#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"
preflight
new_evidence_dir exp06

producer_exec python -m app.cli fixture --run-id "${A4_RUN_ID}" \
  --account-count 3 --events-per-account 4 | tee "${A4_EVIDENCE_DIR}/produced.jsonl"
wait_for_sql_count "SELECT count(*) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%'" "12"
wait_for_sql_count "SELECT count(*) FROM fraud_results WHERE account_id LIKE '${A4_RUN_ID}-%'" "12"
group_describe financial-analytics >"${A4_EVIDENCE_DIR}/analytics-before.txt"
group_describe fraud-detection >"${A4_EVIDENCE_DIR}/fraud-before.txt"
rows_before="$(psql_exec -Atc 'SELECT count(*) FROM analytics_events' | tr -d '[:space:]')"

kubectl -n "${A4_NAMESPACE}" scale deployment analytics --replicas=0
kubectl -n "${A4_NAMESPACE}" wait --for=delete pod -l app=analytics --timeout=120s
sleep 12
kafka_exec /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:9092 \
  --group financial-analytics --topic financial-events --reset-offsets --shift-by -2 --execute \
  | tee "${A4_EVIDENCE_DIR}/offset-reset.txt"
kubectl -n "${A4_NAMESPACE}" scale deployment analytics --replicas=2
kubectl -n "${A4_NAMESPACE}" rollout status deployment/analytics --timeout=180s

deadline=$((SECONDS + 120))
while :; do
  lag="$(group_describe financial-analytics | awk 'NR>1 && $1=="financial-analytics" {sum+=$6} END {print sum+0}')"
  [[ "${lag}" == "0" ]] && break
  (( SECONDS < deadline )) || fail "analytics group did not catch up after offset reset"
  sleep 2
done
rows_after="$(psql_exec -Atc 'SELECT count(*) FROM analytics_events' | tr -d '[:space:]')"
group_describe financial-analytics >"${A4_EVIDENCE_DIR}/analytics-after.txt"
group_describe fraud-detection >"${A4_EVIDENCE_DIR}/fraud-after.txt"
kubectl -n "${A4_NAMESPACE}" logs -l app=analytics --prefix=true --since=10m \
  | grep duplicate_suppressed | tee "${A4_EVIDENCE_DIR}/replay-dedup.log"
psql_exec -P pager=off -c "SELECT group_id,count(*) FROM processed_events WHERE account_id LIKE '${A4_RUN_ID}-%' GROUP BY group_id ORDER BY group_id" \
  | tee "${A4_EVIDENCE_DIR}/sql-results.txt"
capture_standard_state
[[ "${rows_before}" == "${rows_after}" ]] || fail "offset replay changed analytics derived row count"
pass "inactive analytics group shifted two offsets per partition, replay caught up with duplicates suppressed; fraud group was not reset"

