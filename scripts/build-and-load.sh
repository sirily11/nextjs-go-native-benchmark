#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CLUSTER_NAME="${CLUSTER_NAME:-nextjs-bench}"
BUILDER_CPUS="${BUILDER_CPUS:-4}"
BUILDER_MEM="${BUILDER_MEM:-4G}"

echo "==> Ensuring Switchyard Go server binary is built..."
"${ROOT_DIR}/scripts/build-switchyard.sh"

echo "==> Building Go HTTP load generator..."
(cd "${ROOT_DIR}/scripts/loadgen" && go build -o loadgen .)

echo "==> Building 4 container images (2x2 matrix: [TS/Go routes] x [Node/Go server])..."
echo "  -> localhost/nextjs-ts-node:bench (TS routes + Node/TS server)"
container build -c "${BUILDER_CPUS}" -m "${BUILDER_MEM}" --target runner-node \
  -t localhost/nextjs-ts-node:bench "${ROOT_DIR}/apps/nextjs-ts"

echo "  -> localhost/nextjs-ts-goserver:bench (TS routes + Switchyard Go server)"
container build -c "${BUILDER_CPUS}" -m "${BUILDER_MEM}" --target runner-goserver \
  -t localhost/nextjs-ts-goserver:bench "${ROOT_DIR}/apps/nextjs-ts"

echo "  -> localhost/nextjs-go-node:bench (Go routes + Node/TS server)"
container build -c "${BUILDER_CPUS}" -m "${BUILDER_MEM}" --target runner-node \
  -t localhost/nextjs-go-node:bench "${ROOT_DIR}/apps/nextjs-go"

echo "  -> localhost/nextjs-go-goserver:bench (Go routes + Switchyard Go server)"
container build -c "${BUILDER_CPUS}" -m "${BUILDER_MEM}" --target runner-goserver \
  -t localhost/nextjs-go-goserver:bench "${ROOT_DIR}/apps/nextjs-go"

echo "==> Loading images into kiac cluster '${CLUSTER_NAME}' node(s)..."
NODES=$(kubectl --context "kiac-${CLUSTER_NAME}" get nodes -o jsonpath='{.items[*].metadata.name}')
TMP_DIR=$(mktemp -d)
trap 'rm -rf "${TMP_DIR}"' EXIT

IMAGES=(
  localhost/nextjs-ts-node:bench
  localhost/nextjs-ts-goserver:bench
  localhost/nextjs-go-node:bench
  localhost/nextjs-go-goserver:bench
)

for IMG in "${IMAGES[@]}"; do
  SAFE_NAME=$(echo "${IMG}" | tr '/:' '__')
  TAR_PATH="${TMP_DIR}/${SAFE_NAME}.tar"
  echo "  -> Saving ${IMG}..."
  container image save --platform linux/arm64 -o "${TAR_PATH}" "${IMG}" >/dev/null

  # Extract OCI image config digest from the saved OCI archive
  CONFIG_DIGEST=$(node -e '
    const { execFileSync } = require("node:child_process");
    const tar = process.argv[1];
    const idx = JSON.parse(execFileSync("tar", ["-xOf", tar, "index.json"], { encoding: "utf8" }));
    let desc = idx.manifests[0];
    let blob = JSON.parse(execFileSync("tar", ["-xOf", tar, "blobs/sha256/" + desc.digest.replace("sha256:", "")], { encoding: "utf8" }));
    if (blob.manifests) {
      desc = blob.manifests.find(m => m.platform && m.platform.architecture === "arm64") || blob.manifests[0];
      blob = JSON.parse(execFileSync("tar", ["-xOf", tar, "blobs/sha256/" + desc.digest.replace("sha256:", "")], { encoding: "utf8" }));
    }
    console.log(blob.config.digest);
  ' "${TAR_PATH}")

  for NODE in ${NODES}; do
    echo "  -> Importing ${IMG} (${CONFIG_DIGEST}) into ${NODE} containerd..."
    container exec -i "${NODE}" ctr -n k8s.io images import --digests - < "${TAR_PATH}" >/dev/null
    container exec "${NODE}" ctr -n k8s.io images tag --force "${CONFIG_DIGEST}" "${IMG}" >/dev/null
    container exec "${NODE}" crictl inspecti "${IMG}" >/dev/null
  done
done

echo "==> Verified loaded images in kiac node:"
FIRST_NODE=$(echo "${NODES}" | awk '{print $1}')
container exec "${FIRST_NODE}" crictl images | grep -E "IMAGE|nextjs-(ts|go)-(node|goserver)" || true
