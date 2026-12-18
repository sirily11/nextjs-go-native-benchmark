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

FROM node:22-alpine AS runner
WORKDIR /app
ENV NODE_ENV=production
ENV NEXT_TELEMETRY_DISABLED=1
ENV PORT=3000
ENV HOSTNAME=0.0.0.0

COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
COPY --from=builder /app/build-metrics.json ./build-metrics.json

EXPOSE 3000
CMD ["node", "server.js"]
