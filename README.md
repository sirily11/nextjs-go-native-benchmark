# Next.js 16.5 Server Benchmark: TS Server (Node) vs Go Server (Switchyard) on `kiac`

End-to-end 2×2 matrix benchmark comparing Next.js 16.5's default **TS/Node production server (`startServer`)** against its experimental **Go production server (Switchyard / `--experimental-new-server`)**, across both **TypeScript Route Handlers (`route.ts`)** and **Go Route Handlers (`route.go`)**, running inside **Kubernetes in Apple Containers ([kiac](https://github.com/saiyam1814/kiac))** with strict pod CPU & RAM limits (`Guaranteed` QoS).

## Benchmark Matrix (2×2)

| Variant | Route Handlers | Production Server | Request Path |
| --- | --- | --- | --- |
| **TS + TS Server** (`nextjs-ts-node`) | `route.ts` | Default Node/TS server | Client → Node (`route.ts`) |
| **TS + Go Server** (`nextjs-ts-goserver`) | `route.ts` | Switchyard Go server | Client → Switchyard (Go) → Node (`route.ts`) |
| **Go + TS Server** (`nextjs-go-node`) | `route.go` | Default Node/TS server | Client → Node → `go-routes-*` worker (Go) |
| **Go + Go Server** (`nextjs-go-goserver`) | `route.go` | Switchyard Go server | Client → Switchyard (Go) → `go-routes-*` worker (Go, **bypasses Node**) |

This directly isolates:
1. **TS Server vs Go Server for TS routes (`route.ts`)** — measures proxy overhead/benefit when Switchyard fronts Node.js.
2. **TS Server vs Go Server for Go routes (`route.go`)** — measures throughput, latency, and CPU/RAM gains when Switchyard routes directly to Go workers without Node.js on the hot path.

## Benchmark Reports

All archived runs include raw JSON telemetry (`metadata.json`, `sizes_and_boot.json`, `idle_metrics.json`, `load_results.json`), PNG charts (`charts/`), and a Markdown report (`summary.md`).

- **Multi-Run Matrix Summary:** [`benchmark/summary_all_runs.md`](benchmark/summary_all_runs.md)

| Benchmark | Run ID & Report | Pod Limits | Highlights |
| --- | --- | --- | --- |
| **2×2 Matrix (TS vs Go Server × TS vs Go Routes)** | [`20261219-141204_matrix-cpu500m-mem512Mi`](benchmark/runs/20261219-141204_matrix-cpu500m-mem512Mi/summary.md) | `500m` / `512Mi` | Go routes + Go server hits **4,615.6 RPS** on Simple (**1.73×** vs Node server); TS routes + Go server reaches **2.31×** on Medium and **2.09×** on Complex vs Node server. |
| **Go vs TS Route Handlers (Run 1)** | [`20261219-031033_cpu500m-mem512Mi`](benchmark/runs/20261219-031033_cpu500m-mem512Mi/summary.md) | `500m` / `512Mi` | Go routes vs TS routes on Node server: Simple **5.47×** (3,146 vs 575 RPS), Medium **1.22×** (529 vs 432 RPS), Complex **8.15×** (24.0 vs 2.9 RPS). |
| **Go vs TS Route Handlers (Run 2)** | [`20261219-032109_cpu500m-mem512Mi-run2`](benchmark/runs/20261219-032109_cpu500m-mem512Mi-run2/summary.md) | `500m` / `512Mi` | Go routes vs TS routes on Node server: Simple **5.50×** (2,492 vs 453 RPS), Medium **1.20×** (490 vs 407 RPS), Complex **10.06×** (25.3 vs 2.5 RPS). |

![Multi-Run Comparison](benchmark/multi_run_comparison.png)

## API Complexity Tiers (Identical Algorithms in Go & TS)

| Tier | Endpoint | Workload |
| --- | --- | --- |
| **Simple** | `GET /api/simple?name=benchmark` | Minimal JSON serialization & query echo — isolates HTTP server routing & concurrency overhead. |
| **Medium** | `POST /api/medium` | Parses a 250-item JSON order payload, filters, groups by category, computes revenue percentiles (p50/p95), sorts top-10 items, and runs a 50-round iterative SHA-256 checksum chain (verified bit-for-bit identical across all 4 variants). |
| **Complex (CPU-Heavy)** | `POST /api/complex` | Image format conversion & processing: decodes an 800×600 PNG, runs bilinear resize to 480×360, applies 2 passes of 3×3 Gaussian blur convolution + contrast tone curve, and encodes to JPEG. Pure Go stdlib (`image/png`, `image/jpeg`) vs pure JS/TS (`pngjs`, `jpeg-js`). |

## What Gets Measured

1. **Binary Size & Image Size**: Switchyard Go server binary (`switchyard-linux-arm64`), compiled Go route executable (`go-routes-*`), compiled API artifacts, `.next/standalone` bundle, unpacked `/app` size, and `linux/arm64` OCI container image size.
2. **Cold Boot Time**:
   - App process cold-start time (ms precision inside the constrained pod to first `/api/health` and `/api/simple` HTTP 200).
   - Kubernetes pod recreate cold-start time (pod delete → Ready → LoadBalancer first HTTP 200).
3. **Idle CPU & RAM**: 1-second container cgroup v2 telemetry (`/sys/fs/cgroup/cpu.stat` & `memory.current`) + `kubectl top pods` after pod settle.
4. **Concurrent Requests Limit, Throughput & Latency**: Step-up concurrency sweeps per tier measuring successful RPS, p50/p95/p99 latency, error/timeout rates, max zero-error concurrency, and max SLO-compliant concurrency.
5. **Sustained Full-Load CPU & RAM**: Sustained saturation windows per tier with 1-second cgroup CPU (millicores), CPU throttling (%), and RAM (MiB) timelines.
6. **Charts & Multi-Run Archive**: Automatic PNG charts + Markdown reports per run in `benchmark/runs/<timestamp>_<label>/` plus cross-run comparison in `benchmark/summary_all_runs.md`.

## Usage

```bash
# Full end-to-end 2x2 matrix benchmark (setup kiac -> build Switchyard & 4 images -> benchmark -> charts)
make benchmark

# Build only the Switchyard binary (compiled from official vercel/next.js tag matching package.json)
make build-switchyard

# Re-run benchmark without rebuilding container images
make benchmark-only RUNS=2

# Override pod CPU/RAM limits
make benchmark POD_CPU_LIMIT=1000m POD_MEM_LIMIT=512Mi

# Regenerate charts for latest & all archived matrix runs
make charts
```
