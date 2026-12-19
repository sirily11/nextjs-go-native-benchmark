# Next.js 16.5.3 Server Benchmark: TS Server (Node) vs Go Server (Switchyard)

- **Run ID:** `20261219-141204_matrix-cpu500m-mem512Mi`
- **Timestamp:** `2026-12-19T06:12:04.433Z`
- **Kubernetes Runtime:** `kiac` (kiac v0.14.0) on Apple Silicon (16 cores, 128 GB RAM)
- **Pod Resource Limits (Guaranteed QoS):** CPU = `500m`, RAM = `512Mi`
- **Versions:** Next.js `16.5.3`, Node `v22.19.0`, `go version go1.26.3 darwin/arm64`

## Executive Comparison 1: TS Server vs Go Server — for TS Routes (`route.ts`)

| Complexity Tier | TS Server Peak RPS | Go Server Peak RPS | Go/TS Server Ratio | TS Server Full-Load p50 / p95 | Go Server Full-Load p50 / p95 | TS Server Max SLO C | Go Server Max SLO C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Simple** (SLO <= 200ms) | 259.9 | 308.0 | **1.19x** | 185.6 / 442.7 ms | 176.2 / 515.3 ms | 25 | 10 |
| **Medium** (SLO <= 500ms) | 129.1 | 298.6 | **2.31x** | 184.6 / 361.5 ms | 90.9 / 110.6 ms | 30 | 100 |
| **Complex** (SLO <= 2500ms) | 1.6 | 3.4 | **2.09x** | timeout (0 RPS) | 3607.0 / 9926.7 ms | 2 | 2 |

## Executive Comparison 2: TS Server vs Go Server — for Go Routes (`route.go`)

| Complexity Tier | TS Server Peak RPS | Go Server Peak RPS | Go/TS Server Ratio | TS Server Full-Load p50 / p95 | Go Server Full-Load p50 / p95 | TS Server Max SLO C | Go Server Max SLO C |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Simple** (SLO <= 200ms) | 2673.8 | 4615.6 | **1.73x** | 25.3 / 92.8 ms | 5.6 / 97.9 ms | 200 | 200 |
| **Medium** (SLO <= 500ms) | 486.8 | 410.0 | **0.84x** | 196.8 / 513.8 ms | 234.2 / 697.7 ms | 60 | 30 |
| **Complex** (SLO <= 2500ms) | 24.9 | 23.1 | **0.93x** | 1387.2 / 3498.1 ms | 1389.7 / 2902.4 ms | 8 | 8 |

## 1. Binary Size, Image Size & Cold Boot Time (All 4 Variants)

| Metric | TS + TS Server | TS + Go Server | Go + TS Server | Go + Go Server |
| --- | ---: | ---: | ---: | ---: |
| OCI Image Size | 85.30 MB | 90.86 MB | 89.73 MB | 95.29 MB |
| Unpacked `/app` Size | 66.21 MB | 76.37 MB | 73.89 MB | 84.05 MB |
| Standalone Bundle Size | 61.50 MB | 71.65 MB | 69.27 MB | 79.43 MB |
| Switchyard Go Server Binary | 0 MB | 10.15 MB | 0 MB | 10.15 MB |
| Compiled Go Route Binary (`go-routes-*`) | 0 MB | 0 MB | 8.27 MB | 8.27 MB |
| App Cold-Start (Health 200) | 1144.6 ms | 1248.0 ms | 1052.5 ms | 1058.0 ms |
| App Cold-Start (First API 200) | 1252.7 ms | 1369.2 ms | 1078.0 ms | 1104.6 ms |
| K8s Pod Recreate -> Ready | 1922 ms | 2019 ms | 2145 ms | 2013 ms |
| K8s Pod Recreate -> LB HTTP 200 | 2191 ms | 2831 ms | 3775 ms | 2510 ms |

![Sizes and Boot Time](charts/01_sizes_and_boot.png)

## 2. Throughput, Latency & Concurrency Limits

![Throughput vs Concurrency](charts/02_throughput_concurrency.png)

![Latency vs Concurrency](charts/03_latency_comparison.png)

![Concurrency Limits and Speedup](charts/05_concurrency_limit_and_errors.png)

## 3. CPU & RAM Usage: Idle vs Sustained Full Load

| State / Workload | TS + TS Server (CPU / RAM Peak) | TS + Go Server (CPU / RAM Peak) | Go + TS Server (CPU / RAM Peak) | Go + Go Server (CPU / RAM Peak) |
| --- | ---: | ---: | ---: | ---: |
| **Idle** (12s) | 6.1m / 46.3 MiB | 7.0m / 49.6 MiB | 4.4m / 44.0 MiB | 3.0m / 46.8 MiB |
| **Full Load: Simple** (C=100) | 498m / 155.0 MiB (175.8 RPS) | 496m / 180.7 MiB (195.2 RPS) | 497m / 147.4 MiB (2156.5 RPS) | 489m / 158.3 MiB (3219.9 RPS) |
| **Full Load: Medium** (C=60) | 498m / 226.6 MiB (120.0 RPS) | 497m / 240.5 MiB (303.7 RPS) | 498m / 228.5 MiB (211.4 RPS) | 497m / 241.6 MiB (175.3 RPS) |
| **Full Load: Complex** (C=16) | 498m / 319.1 MiB (0.0 RPS) | 499m / 337.5 MiB (2.1 RPS) | 498m / 392.1 MiB (9.6 RPS) | 499m / 382.0 MiB (10.7 RPS) |

![Idle vs Full Load CPU & RAM](charts/04_cpu_ram_idle_vs_load.png)

