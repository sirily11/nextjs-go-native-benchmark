# syntax=docker/dockerfile:1
FROM golang:1.25-alpine AS go-toolchain

FROM node:22-alpine AS builder
WORKDIR /app

# Provide Go toolchain only during build (production image has NO Go toolchain)
COPY --from=go-toolchain /usr/local/go /usr/local/go
ENV PATH="/usr/local/go/bin:${PATH}"
ENV CGO_ENABLED=0

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
RUN npm run build && node record-metrics.mjs

# Target 1: Standard Next.js Node (TS) production server
FROM node:22-alpine AS runner-node
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/build-metrics-node.json ./build-metrics.json

EXPOSE 3000
CMD ["node", "server.js"]

# Target 2: Experimental Next.js Go production server (Switchyard)
FROM runner-node AS runner-goserver
ENV __NEXT_EXPERIMENTAL_SWITCHYARD=1

COPY --from=builder /app/.switchyard/switchyard-linux-arm64 ./node_modules/next/dist/server/switchyard/switchyard-linux-arm64
COPY --from=builder /app/build-metrics-goserver.json ./build-metrics.json
