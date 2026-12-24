#!/usr/bin/env bash
set -Eeuo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
namespace="assignment4"

kubectl apply -f "${root}/k8s/namespace.yaml"
if ! kubectl -n "${namespace}" get secret assignment4-secrets >/dev/null 2>&1; then
  password="${A4_POSTGRES_PASSWORD:-$(openssl rand -hex 18)}"
  kubectl -n "${namespace}" create secret generic assignment4-secrets \
    --from-literal=POSTGRES_PASSWORD="${password}" \
    --from-literal=DATABASE_URL="postgresql://assignment4:${password}@postgres:5432/financial_events"
fi

kubectl -n "${namespace}" apply -f "${root}/k8s/configmap.yaml"
kubectl -n "${namespace}" apply -f "${root}/k8s/postgres.yaml"
kubectl -n "${namespace}" apply -f "${root}/k8s/kafka.yaml"
kubectl -n "${namespace}" rollout status statefulset/postgres --timeout=240s
kubectl -n "${namespace}" rollout status statefulset/kafka --timeout=300s

kubectl -n "${namespace}" delete job kafka-topic-init database-migrate --ignore-not-found
kubectl -n "${namespace}" apply -f "${root}/k8s/jobs.yaml"
kubectl -n "${namespace}" wait --for=condition=complete job/kafka-topic-init --timeout=180s
kubectl -n "${namespace}" wait --for=condition=complete job/database-migrate --timeout=180s
kubectl -n "${namespace}" apply -f "${root}/k8s/applications.yaml"
kubectl -n "${namespace}" rollout status deployment/producer --timeout=240s
kubectl -n "${namespace}" rollout status deployment/analytics --timeout=240s
kubectl -n "${namespace}" rollout status deployment/fraud --timeout=240s
kubectl -n "${namespace}" get pod,service,pvc

