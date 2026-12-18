# Next.js 16.5.3 Go vs TS Benchmark Report

- **Run ID:** `20261219-032109_cpu500m-mem512Mi-run2`
- **Timestamp:** `2026-12-18T19:21:09.813Z`
- **Kubernetes Runtime:** `kiac` (kiac v0.14.0) on Apple Silicon (16 cores, 128 GB RAM)
- **Pod Resource Limits (Guaranteed QoS):** CPU = `500m`, RAM = `512Mi`
- **Versions:** Next.js `16.5.3`, Node `v22.19.0`, `go version go1.26.3 darwin/arm64`

## 1. Binary Size, Image Size & Cold Boot Time

| Metric | Next.js TS | Next.js Go | Delta (Go vs TS) |
| --- | ---: | ---: | ---: |
| OCI Image Size | 85.30 MB | 89.73 MB | +4.43 MB |
| Unpacked `/app` Size | 66.21 MB | 73.89 MB | +7.68 MB |
| Standalone Bundle Size | 61.50 MB | 69.27 MB | +7.77 MB |
| Compiled Go Route Binary (`go-routes-*`) | N/A (0 MB) | 8.27 MB | +8.27 MB |
| Compiled API Artifacts Total | 0.71 MB | 8.27 MB | +7.56 MB |
| App Cold-Start (Health 200) | 760.7 ms | 665.4 ms | -95.3 ms |
| App Cold-Start (First API 200) | 854.3 ms | 670.3 ms | -183.9 ms |
| K8s Pod Recreate -> Ready | 1631 ms | 1801 ms | +169 ms |
| K8s Pod Recreate -> LB HTTP 200 | 1698 ms | 3339 ms | +1640 ms |

![Sizes and Boot Time](charts/01_sizes_and_boot.png)

## 2. Throughput, Latency & Concurrency Limits

| Complexity Tier | TS Peak RPS | Go Peak RPS | Go/TS Ratio | TS Max SLO Concurrency | Go Max SLO Concurrency | TS Zero-Err Concurrency | Go Zero-Err Concurrency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Simple** (SLO p95 <= 200ms) | 452.9 | 2491.8 | **5.50x** | 50 | 200 | 100 | 100 |
| **Medium** (SLO p95 <= 500ms) | 407.4 | 489.6 | **1.20x** | 100 | 30 | 100 | 100 |
| **Complex** (SLO p95 <= 2500ms) | 2.5 | 25.3 | **10.06x** | 2 | 8 | 16 | 32 |

![Throughput vs Concurrency](charts/02_throughput_concurrency.png)

![Latency vs Concurrency](charts/03_latency_comparison.png)

![Concurrency Limits](charts/05_concurrency_limit_and_errors.png)

## 3. CPU & RAM Usage: Idle vs Sustained Full Load

| State / Workload | TS CPU Avg (mCPU) | Go CPU Avg (mCPU) | TS RAM Avg/Peak (MiB) | Go RAM Avg/Peak (MiB) | TS Full-Load RPS | Go Full-Load RPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Idle** (12s) | 8.8 | 7.5 | 46.2 / 46.8 | 42.9 / 43.7 | — | — |
| **Full Load: Simple** (C=100) | 495.9 | 496.9 | 155.8 / 160.0 | 141.9 / 142.9 | 338.7 | 2098.0 |
| **Full Load: Medium** (C=60) | 496.8 | 498.8 | 222.8 / 225.9 | 224.7 / 228.9 | 279.5 | 225.1 |
| **Full Load: Complex** (C=16) | 498.4 | 500.5 | 306.8 / 312.6 | 345.1 / 366.5 | 0.0 | 9.9 |

![Idle vs Full Load CPU & RAM](charts/04_cpu_ram_idle_vs_load.png)

