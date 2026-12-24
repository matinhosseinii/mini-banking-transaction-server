#!/usr/bin/env bash
set -Eeuo pipefail

namespace="assignment4"
if [[ "${PURGE_ASSIGNMENT4_DATA:-NO}" == "YES" ]]; then
  kubectl delete namespace "${namespace}" --ignore-not-found
  echo "Deleted the assignment4 namespace including its PVCs (explicit purge requested)."
else
  kubectl -n "${namespace}" scale deployment producer analytics fraud --replicas=0
  kubectl -n "${namespace}" scale statefulset kafka postgres --replicas=0
  echo "Stopped Assignment 4 workloads; PVCs and namespace were preserved."
  echo "Set PURGE_ASSIGNMENT4_DATA=YES to delete the isolated namespace and its data."
fi

