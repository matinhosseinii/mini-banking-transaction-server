#!/usr/bin/env bash
set -Eeuo pipefail

memory="${MINIKUBE_MEMORY:-4096}"
cpus="${MINIKUBE_CPUS:-4}"
if minikube status >/dev/null 2>&1; then
  echo "Minikube is already running."
else
  minikube start --driver=docker --memory="${memory}" --cpus="${cpus}"
fi
minikube status

