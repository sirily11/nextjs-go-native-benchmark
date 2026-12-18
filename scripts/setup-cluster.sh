#!/usr/bin/env bash
set -euo pipefail

CLUSTER_NAME="${CLUSTER_NAME:-nextjs-bench}"
CLUSTER_CPUS="${CLUSTER_CPUS:-4}"
CLUSTER_MEMORY="${CLUSTER_MEMORY:-6G}"

echo "==> Checking Apple container system service..."
if ! container system status >/dev/null 2>&1; then
  echo "==> Starting Apple container system service..."
  container system start
fi

echo "==> Checking kiac installation..."
if ! command -v kiac >/dev/null 2>&1; then
  echo "ERROR: kiac not found. Install with: brew install --cask saiyam1814/tap/kiac" >&2
  exit 1
fi

echo "==> Checking kiac cluster '${CLUSTER_NAME}'..."
if kiac get clusters 2>/dev/null | grep -qE "(^|[[:space:]])${CLUSTER_NAME}([[:space:]]|$)"; then
  echo "==> Cluster '${CLUSTER_NAME}' already exists. Verifying reachability..."
  if ! kubectl --context "kiac-${CLUSTER_NAME}" get nodes >/dev/null 2>&1; then
    echo "==> Resuming stopped cluster '${CLUSTER_NAME}'..."
    kiac resume --name "${CLUSTER_NAME}"
  fi
else
  echo "==> Creating kiac cluster '${CLUSTER_NAME}' (cpus=${CLUSTER_CPUS}, cp-memory=${CLUSTER_MEMORY})..."
  kiac create cluster --name "${CLUSTER_NAME}" --cpus "${CLUSTER_CPUS}" --cp-memory "${CLUSTER_MEMORY}"
fi

kubectl --context "kiac-${CLUSTER_NAME}" get nodes -o wide
