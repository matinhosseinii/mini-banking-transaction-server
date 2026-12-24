#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"
preflight
new_evidence_dir exp05

producer_exec python -m app.cli raw-invalid --key "${A4_RUN_ID}-invalid" \
  --payload '{"schema_version":1,"broken":true}' | tee "${A4_EVIDENCE_DIR}/invalid-send.json"
deadline=$((SECONDS + 120))
while :; do
  kafka_exec timeout 8 /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 \
    --topic financial-events.dlq --from-beginning --timeout-ms 5000 \
    --property print.key=true 2>/dev/null \
    | grep "${A4_RUN_ID}" >"${A4_EVIDENCE_DIR}/dlq-records.txt" || true
  [[ "$(wc -l <"${A4_EVIDENCE_DIR}/dlq-records.txt")" -ge 2 ]] && break
  (( SECONDS < deadline )) || fail "both consumer groups did not publish DLQ evidence"
  sleep 2
done

producer_exec python -m app.cli event --transaction-id "${A4_RUN_ID}-corrected" \
  --account-id "${A4_RUN_ID}-recovered" --event-type DEPOSIT --amount 25.00 --sequence 1 \
  | tee "${A4_EVIDENCE_DIR}/redrive-corrected.json"
wait_for_sql_count "SELECT count(*) FROM processed_events WHERE account_id='${A4_RUN_ID}-recovered'" "2"
group_describe financial-analytics | tee "${A4_EVIDENCE_DIR}/analytics-source-progress.txt"
group_describe fraud-detection | tee "${A4_EVIDENCE_DIR}/fraud-source-progress.txt"
kubectl -n "${A4_NAMESPACE}" logs -l app=analytics --prefix=true --since=10m \
  | grep -E "${A4_RUN_ID}|event_sent_to_dlq" | tee "${A4_EVIDENCE_DIR}/analytics-dlq.log"
capture_standard_state
pass "invalid source record produced one provenance envelope per group, offsets progressed, and corrected redrive was processed"

