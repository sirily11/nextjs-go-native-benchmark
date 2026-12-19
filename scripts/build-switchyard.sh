#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NEXT_VERSION="${NEXT_VERSION:-$(node -p "require('${ROOT_DIR}/apps/nextjs-go/package.json').dependencies.next")}"
TAG="v${NEXT_VERSION}"
CACHE_DIR="${ROOT_DIR}/.switchyard/${TAG}"
SRC_DIR="${CACHE_DIR}/next.js"
SW_SRC="${SRC_DIR}/packages/next/src/server/switchyard"
LINUX_BIN="${CACHE_DIR}/switchyard-linux-arm64"
DARWIN_BIN="${CACHE_DIR}/switchyard-darwin-arm64"

mkdir -p "${CACHE_DIR}"

if [ ! -f "${SW_SRC}/go.mod" ]; then
  echo "==> Cloning Next.js ${TAG} Switchyard Go source (sparse checkout)..."
  rm -rf "${SRC_DIR}"
  git clone --depth 1 --filter=blob:none --sparse --branch "${TAG}" \
    https://github.com/vercel/next.js.git "${SRC_DIR}"
  git -C "${SRC_DIR}" sparse-checkout set packages/next/src/server/switchyard
fi

if [ ! -f "${LINUX_BIN}" ] || [ "${FORCE_REBUILD:-0}" = "1" ]; then
  echo "==> Building Switchyard binary for linux/arm64 (Next.js ${TAG})..."
  (
    cd "${SW_SRC}"
    CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -o "${LINUX_BIN}" .
  )
fi

if [ "$(uname -s)" = "Darwin" ] && [ "$(uname -m)" = "arm64" ]; then
  if [ ! -f "${DARWIN_BIN}" ] || [ "${FORCE_REBUILD:-0}" = "1" ]; then
    echo "==> Building Switchyard binary for darwin/arm64 (local verification)..."
    (
      cd "${SW_SRC}"
      CGO_ENABLED=0 GOOS=darwin GOARCH=arm64 go build -o "${DARWIN_BIN}" .
    )
  fi
fi

mkdir -p "${ROOT_DIR}/apps/nextjs-ts/.switchyard" "${ROOT_DIR}/apps/nextjs-go/.switchyard"
cp "${LINUX_BIN}" "${ROOT_DIR}/apps/nextjs-ts/.switchyard/switchyard-linux-arm64"
cp "${LINUX_BIN}" "${ROOT_DIR}/apps/nextjs-go/.switchyard/switchyard-linux-arm64"
chmod +x "${ROOT_DIR}/apps/nextjs-ts/.switchyard/switchyard-linux-arm64" \
         "${ROOT_DIR}/apps/nextjs-go/.switchyard/switchyard-linux-arm64"

echo "==> Switchyard binary ready:"
ls -lh "${LINUX_BIN}"
