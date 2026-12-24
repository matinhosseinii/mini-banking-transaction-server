#!/usr/bin/env bash
set -Eeuo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/common.sh"
preflight
kubectl -n "${A4_NAMESPACE}" get pod,service,pvc -o wide
echo "Main topic:"
kafka_exec /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
  --describe --topic financial-events
echo "Analytics group:"
group_describe financial-analytics
echo "Fraud group:"
group_describe fraud-detection

