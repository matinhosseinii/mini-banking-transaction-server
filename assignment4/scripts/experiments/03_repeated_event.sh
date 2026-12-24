#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"
preflight
new_evidence_dir exp03

event_id="$(cat /proc/sys/kernel/random/uuid)"
args=(python -m app.cli event --event-id "${event_id}" --transaction-id "${A4_RUN_ID}-tx" \
  --account-id "${A4_RUN_ID}-account" --event-type DEPOSIT --amount 123.45 --sequence 1 \
  --occurred-at 2026-12-17T00:00:00Z)
producer_exec "${args[@]}" | tee "${A4_EVIDENCE_DIR}/first-send.json"
producer_exec "${args[@]}" | tee "${A4_EVIDENCE_DIR}/replay-send.json"
wait_for_sql_count "SELECT count(*) FROM processed_events WHERE event_id='${event_id}'" "2"

psql_exec -P pager=off -c "SELECT group_id,event_id,count(*) FROM processed_events WHERE event_id='${event_id}' GROUP BY group_id,event_id ORDER BY group_id; SELECT event_count,signed_flow FROM analytics_accounts WHERE account_id='${A4_RUN_ID}-account'; SELECT count(*) FROM fraud_results WHERE event_id='${event_id}'" \
  | tee "${A4_EVIDENCE_DIR}/sql-dedup.txt"
analytics_effects="$(psql_exec -Atc "SELECT count(*) FROM analytics_events WHERE event_id='${event_id}'" | tr -d '[:space:]')"
fraud_effects="$(psql_exec -Atc "SELECT count(*) FROM fraud_results WHERE event_id='${event_id}'" | tr -d '[:space:]')"
kubectl -n "${A4_NAMESPACE}" logs -l app=analytics --prefix=true --since=10m \
  | grep "${event_id}" | tee "${A4_EVIDENCE_DIR}/analytics-dedup.log"
capture_standard_state
[[ "${analytics_effects}" == "1" && "${fraud_effects}" == "1" ]] \
  || fail "replayed event created duplicate derived effects"
pass "two Kafka records advanced offsets but event ${event_id} has one effect per service"

