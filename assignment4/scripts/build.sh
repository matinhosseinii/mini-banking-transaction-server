#!/usr/bin/env bash
set -Eeuo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
image="${A4_IMAGE:-assignment4-app:local}"

docker image inspect python:3.12-slim >/dev/null
docker build -f "${root}/assignment4/Dockerfile" -t "${image}" "${root}"
minikube image load --daemon=true "${image}"
for base in apache/kafka:4.4.0 postgres:16-alpine; do
  docker image inspect "${base}" >/dev/null
  minikube image load --daemon=true "${base}"
done
minikube image ls | grep -E 'assignment4-app|apache/kafka|postgres'

