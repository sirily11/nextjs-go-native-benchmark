# Next.js 16.5.3 Go vs TS Benchmark Report

- **Run ID:** `20261219-031033_cpu500m-mem512Mi`
- **Timestamp:** `2026-12-18T19:10:33.060Z`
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
| App Cold-Start (Health 200) | 490.4 ms | 399.6 ms | -90.8 ms |
| App Cold-Start (First API 200) | 525.1 ms | 420.4 ms | -104.7 ms |
| K8s Pod Recreate -> Ready | 1775 ms | 1873 ms | +97 ms |
| K8s Pod Recreate -> LB HTTP 200 | 2110 ms | 2195 ms | +85 ms |

![Sizes and Boot Time](charts/01_sizes_and_boot.png)

## 2. Throughput, Latency & Concurrency Limits

| Complexity Tier | TS Peak RPS | Go Peak RPS | Go/TS Ratio | TS Max SLO Concurrency | Go Max SLO Concurrency | TS Zero-Err Concurrency | Go Zero-Err Concurrency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **Simple** (SLO p95 <= 200ms) | 574.8 | 3146.4 | **5.47x** | 50 | 200 | 100 | 200 |
| **Medium** (SLO p95 <= 500ms) | 432.2 | 529.3 | **1.22x** | 100 | 30 | 100 | 100 |
| **Complex** (SLO p95 <= 2500ms) | 2.9 | 24.0 | **8.15x** | 2 | 8 | 16 | 32 |

![Throughput vs Concurrency](charts/02_throughput_concurrency.png)

![Latency vs Concurrency](charts/03_latency_comparison.png)

![Concurrency Limits](charts/05_concurrency_limit_and_errors.png)

## 3. CPU & RAM Usage: Idle vs Sustained Full Load

| State / Workload | TS CPU Avg (mCPU) | Go CPU Avg (mCPU) | TS RAM Avg/Peak (MiB) | Go RAM Avg/Peak (MiB) | TS Full-Load RPS | Go Full-Load RPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **Idle** (12s) | 12.9 | 9.6 | 46.2 / 46.6 | 42.7 / 43.6 | — | — |
| **Full Load: Simple** (C=100) | 497.9 | 496.6 | 155.2 / 159.9 | 143.2 / 144.3 | 412.7 | 2282.3 |
| **Full Load: Medium** (C=60) | 499.5 | 499.4 | 222.9 / 225.1 | 224.8 / 228.9 | 412.1 | 208.1 |
| **Full Load: Complex** (C=16) | 497.1 | 501.1 | 306.0 / 313.1 | 354.7 / 371.7 | 2.1 | 8.7 |

![Idle vs Full Load CPU & RAM](charts/04_cpu_ram_idle_vs_load.png)

