#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/common.sh"
preflight
new_evidence_dir exp04

producer_exec python -m app.cli fixture --run-id "${A4_RUN_ID}" \
  --account-count 3 --events-per-account 8 | tee "${A4_EVIDENCE_DIR}/produced.jsonl"
wait_for_sql_count "SELECT count(*) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%'" "24"

psql_exec -P pager=off -c "SELECT account_id,count(DISTINCT partition_id) AS partitions,array_agg(account_sequence ORDER BY kafka_offset) AS sequence_by_offset,min(kafka_offset),max(kafka_offset) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%' GROUP BY account_id ORDER BY account_id" \
  | tee "${A4_EVIDENCE_DIR}/sql-ordering.txt"
{
  kafka_exec timeout 8 /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server kafka:9092 \
    --topic financial-events --from-beginning --timeout-ms 5000 \
    --property print.key=true --property print.partition=true --property print.offset=true \
    2>/dev/null || true
} | grep "${A4_RUN_ID}" | tee "${A4_EVIDENCE_DIR}/kafka-key-partition-offset.txt"
violations="$(psql_exec -Atc "WITH ordered AS (SELECT account_id,count(DISTINCT partition_id) parts,array_agg(account_sequence ORDER BY kafka_offset) seqs FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%' GROUP BY account_id) SELECT count(*) FROM ordered WHERE parts<>1 OR seqs<>ARRAY[1,2,3,4,5,6,7,8]::bigint[]" | tr -d '[:space:]')"
accounts="$(psql_exec -Atc "SELECT count(DISTINCT account_id) FROM analytics_events WHERE account_id LIKE '${A4_RUN_ID}-%'" | tr -d '[:space:]')"
capture_standard_state
[[ -s "${A4_EVIDENCE_DIR}/kafka-key-partition-offset.txt" ]] \
  || fail "Kafka key/partition/offset evidence is empty"
[[ "${accounts}" == "3" && "${violations}" == "0" ]] || fail "partition affinity or per-account offset ordering violated"
pass "three accounts each stayed on one partition and sequences 1..8 follow Kafka offset order"

