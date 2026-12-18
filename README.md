# Next.js 16.5 Experimental Go API vs TypeScript API Benchmark (on `kiac`)

End-to-end benchmark comparing Next.js 16.5's experimental **Go Route Handlers (`experimental.goRoutes: true`, `route.go`)** against standard **TypeScript Route Handlers (`route.ts`)**, running inside **Kubernetes in Apple Containers ([kiac](https://github.com/saiyam1814/kiac))** with strict pod CPU & RAM limits (`Guaranteed` QoS).

## API Complexity Tiers (Identical Algorithms in Go & TS)

| Tier | Endpoint | Workload |
| --- | --- | --- |
| **Simple** | `GET /api/simple?name=benchmark` | Minimal JSON serialization & query echo — isolates framework routing & concurrency overhead. |
| **Medium** | `POST /api/medium` | Parses a 250-item JSON order payload, filters, groups by category, computes revenue percentiles (p50/p95), sorts top-10 items, and runs a 50-round iterative SHA-256 checksum chain (verified bit-for-bit identical between Go & TS). |
| **Complex (CPU-Heavy)** | `POST /api/complex` | Image format conversion & processing: decodes an 800×600 PNG, runs bilinear resize to 480×360, applies 2 passes of 3×3 Gaussian blur convolution + contrast tone curve, and encodes to JPEG (`image/jpeg`). Pure Go stdlib (`image/png`, `image/jpeg`) vs pure JS/TS (`pngjs`, `jpeg-js`). |

## What Gets Measured

1. **Binary Size & Image Size**: Compiled Go route executable (`go-routes-*`), compiled API artifacts, `.next/standalone` bundle, unpacked `/app` size, and `linux/arm64` OCI container image size (both built on identical `node:22-alpine` runtime base images, with no Go toolchain in production).
2. **Cold Boot Time**:
   - App process cold-start time (ms precision inside the constrained pod to first `/api/health` and `/api/simple` HTTP 200).
   - Kubernetes pod recreate cold-start time (pod delete → Ready → LoadBalancer first HTTP 200).
3. **Idle CPU & RAM**: 1-second container cgroup v2 telemetry (`/sys/fs/cgroup/cpu.stat` & `memory.current`) + `kubectl top pods` after pod settle.
4. **Concurrent Requests Limit, Throughput & Latency**: Step-up concurrency sweeps per tier measuring successful RPS, p50/p95/p99 latency, error/timeout rates, max zero-error concurrency, and max SLO-compliant concurrency.
5. **Sustained Full-Load CPU & RAM**: Sustained saturation windows per tier with 1-second cgroup CPU (millicores), CPU throttling (%), and RAM (MiB) timelines.
6. **Charts & Multi-Run Archive**: Automatic PNG charts + Markdown reports per run in `benchmark/runs/<timestamp>_<label>/` plus cross-run trend comparison in `benchmark/summary_all_runs.md`.

## Usage

```bash
# Full end-to-end benchmark (setup kiac -> build & load images -> run benchmark -> draw charts)
make benchmark

# Run multiple consecutive runs (archived under benchmark/runs/ and aggregated)
make benchmark RUNS=2

# Override pod CPU/RAM limits
make benchmark POD_CPU_LIMIT=1000m POD_MEM_LIMIT=512Mi

# Re-run benchmark without rebuilding container images
make benchmark-only RUNS=2

# Regenerate charts for latest & all archived runs
make charts
```

## Output Layout

```text
benchmark/
├── latest -> runs/<latest-run-id>
├── multi_run_comparison.png
├── summary_all_runs.md
└── runs/
    └── <YYYYMMDD-HHMMSS>_<label>/
        ├── metadata.json
        ├── sizes_and_boot.json
        ├── idle_metrics.json
        ├── load_results.json
        ├── summary.md
        └── charts/
            ├── 01_sizes_and_boot.png
            ├── 02_throughput_concurrency.png
            ├── 03_latency_comparison.png
            ├── 04_cpu_ram_idle_vs_load.png
            ├── 05_concurrency_limit_and_errors.png
            └── 06_multi_run_comparison.png
```
