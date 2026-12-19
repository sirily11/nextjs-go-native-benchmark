#!/usr/bin/env python3
"""Generate publication-quality PNG charts and Markdown summary reports for Next.js 2x2 Server x Route benchmarks."""

import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COLOR_LIMIT = "#DC2626"
COLOR_GRID = "#E5E7EB"

VARIANT_KEYS = ["ts_node", "ts_go", "go_node", "go_go"]

VARIANT_META = {
    "ts_node": {
        "short": "TS + TS Server",
        "label": "TS Routes + TS Server (Node)",
        "color": "#EA580C",       # Warm orange
        "light": "#FDBA74",
        "marker": "o",
    },
    "ts_go": {
        "short": "TS + Go Server",
        "label": "TS Routes + Go Server (Switchyard)",
        "color": "#9333EA",       # Purple
        "light": "#D8B4FE",
        "marker": "^",
    },
    "go_node": {
        "short": "Go + TS Server",
        "label": "Go Routes + TS Server (Node)",
        "color": "#0284C7",       # Sky blue
        "light": "#7DD3FC",
        "marker": "s",
    },
    "go_go": {
        "short": "Go + Go Server",
        "label": "Go Routes + Go Server (Switchyard)",
        "color": "#059669",       # Emerald green
        "light": "#6EE7B7",
        "marker": "D",
    },
}

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "#FAFAFA",
    "axes.edgecolor": "#D1D5DB",
    "axes.grid": True,
    "grid.color": COLOR_GRID,
    "grid.linestyle": "--",
    "grid.alpha": 0.7,
    "font.size": 10,
    "axes.titlesize": 11.5,
    "axes.titleweight": "bold",
    "axes.labelsize": 10,
    "legend.frameon": True,
    "legend.facecolor": "white",
    "legend.edgecolor": "#D1D5DB",
})


def parse_cpu_limit_m(val: str) -> float:
    s = str(val).strip()
    if s.endswith("m"):
        return float(s[:-1])
    return float(s) * 1000.0


def parse_mem_limit_mib(val: str) -> float:
    s = str(val).strip()
    m = re.match(r"^([0-9.]+)(Ki|Mi|Gi|K|M|G)?$", s)
    if not m:
        return 512.0
    num = float(m.group(1))
    unit = m.group(2) or ""
    factors = {"Ki": 1 / 1024, "Mi": 1.0, "Gi": 1024.0, "K": 1 / 1024, "M": 1.0, "G": 1024.0}
    return num * factors.get(unit, 1 / (1024 * 1024))


def load_run(run_dir: Path) -> dict:
    return {
        "run_dir": run_dir,
        "metadata": json.loads((run_dir / "metadata.json").read_text()),
        "sizes_and_boot": json.loads((run_dir / "sizes_and_boot.json").read_text()),
        "idle": json.loads((run_dir / "idle_metrics.json").read_text()),
        "load": json.loads((run_dir / "load_results.json").read_text()),
    }


def is_matrix_run(data: dict) -> bool:
    return data["metadata"].get("schema_version") == 2 and all(
        k in data["load"] for k in VARIANT_KEYS
    )


def annotate_bars(ax, bars, fmt="{:.1f}", offset=3, fontsize=7.8):
    for b in bars:
        h = b.get_height()
        ax.annotate(
            fmt.format(h),
            xy=(b.get_x() + b.get_width() / 2, h),
            xytext=(0, offset),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=fontsize,
            fontweight="bold",
        )


def plot_sizes_and_boot(data: dict, out_path: Path):
    sb = data["sizes_and_boot"]
    meta = data["metadata"]
    fig, axes = plt.subplots(2, 2, figsize=(15, 9.5))
    fig.suptitle(
        f"Next.js {meta['versions']['next']} (TS Server vs Go Server): Image/Binary Size & Cold Boot\n"
        f"(kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']} | Run: {meta['run_id']})",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    w = 0.19
    offsets = [-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w]

    # Panel 1: Image, Unpacked /app, Standalone Bundle
    ax = axes[0, 0]
    labels = ["OCI Image Size", "Unpacked /app", "Standalone Bundle"]
    x = np.arange(len(labels))
    all_vals = []
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [
            sb[k]["oci_image_bytes"] / 1e6,
            sb[k]["app_unpacked_bytes"] / 1e6,
            sb[k]["standalone_bundle_bytes"] / 1e6,
        ]
        all_vals.extend(vals)
        bars = ax.bar(x + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.1f}", fontsize=7.2)
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Size (MB)")
    ax.set_title("Container Image & Bundle Size (MB)")
    ax.set_ylim(0, max(all_vals) * 1.24)
    ax.legend(ncol=2, fontsize=8.2)

    # Panel 2: Native Binaries & API Artifacts
    ax = axes[0, 1]
    labels2 = ["Switchyard\nGo Server Bin", "Go Route Bin\n(go-routes-*)", "Compiled API\nArtifacts"]
    x2 = np.arange(len(labels2))
    all_vals2 = []
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [
            sb[k].get("switchyard_binary_bytes", 0) / 1e6,
            sb[k].get("go_binary_bytes", 0) / 1e6,
            sb[k].get("api_artifact_bytes", 0) / 1e6,
        ]
        all_vals2.extend(vals)
        bars = ax.bar(x2 + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.1f}", fontsize=7.2)
    ax.set_xticks(x2)
    ax.set_xticklabels(labels2)
    ax.set_ylabel("Size (MB)")
    ax.set_title("Native Go Binaries & API Artifact Breakdown (MB)")
    ax.set_ylim(0, max(all_vals2 + [1]) * 1.26)
    ax.legend(ncol=2, fontsize=8.2)

    # Panel 3: App Process Cold-Start Time
    ax = axes[1, 0]
    labels3 = ["Health Endpoint Ready", "First /api/simple Response"]
    x3 = np.arange(len(labels3))
    all_boot = []
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [
            sb[k]["app_cold_start_health_avg_ms"],
            sb[k]["app_cold_start_first_api_avg_ms"],
        ]
        all_boot.extend(vals)
        bars = ax.bar(x3 + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.0f}", fontsize=7.5)
    ax.set_xticks(x3)
    ax.set_xticklabels(labels3)
    ax.set_ylabel("Boot Time (ms) — lower is better")
    ax.set_title(f"App Process Cold-Start Time (avg of {meta['config']['boot_trials']} trials)")
    ax.set_ylim(0, max(all_boot + [1]) * 1.26)
    ax.legend(ncol=2, fontsize=8.2)

    # Panel 4: K8s Pod Cold-Start Time
    ax = axes[1, 1]
    labels4 = ["K8s Pod Ready", "LB First HTTP 200"]
    x4 = np.arange(len(labels4))
    all_k8s = []
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [
            sb[k]["k8s_pod_ready_avg_ms"],
            sb[k]["k8s_lb_first_response_avg_ms"],
        ]
        all_k8s.extend(vals)
        bars = ax.bar(x4 + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.0f}", fontsize=7.5)
    ax.set_xticks(x4)
    ax.set_xticklabels(labels4)
    ax.set_ylabel("Time (ms) — lower is better")
    ax.set_title(f"K8s Pod Recreate Cold-Start (avg of {meta['config']['boot_trials']} trials)")
    ax.set_ylim(0, max(all_k8s + [1]) * 1.26)
    ax.legend(ncol=2, fontsize=8.2)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_throughput_concurrency(data: dict, out_path: Path):
    load = data["load"]
    meta = data["metadata"]
    tiers = [
        ("simple", "Simple API (GET JSON)"),
        ("medium", "Medium API (250-item Agg + SHA-256)"),
        ("complex", "Complex API (PNG -> Resize + Blur -> JPEG)"),
    ]
    rows = [
        ("TS Routes (route.ts): TS Server vs Go Server", "ts_node", "ts_go"),
        ("Go Routes (route.go): TS Server vs Go Server", "go_node", "go_go"),
    ]

    fig, axes = plt.subplots(2, 3, figsize=(16.5, 9.5))
    fig.suptitle(
        f"Throughput (Successful RPS) vs Concurrency: TS Server (Node) vs Go Server (Switchyard)\n"
        f"(Next.js {meta['versions']['next']} | kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.985,
    )

    for row_idx, (row_title, k_node, k_go) in enumerate(rows):
        for col_idx, (tier, tier_title) in enumerate(tiers):
            ax = axes[row_idx, col_idx]
            node_sweep = load[k_node]["sweep"][tier]
            go_sweep = load[k_go]["sweep"][tier]

            node_c = [e["concurrency"] for e in node_sweep]
            node_rps = [e["load"]["success_rps"] for e in node_sweep]
            go_c = [e["concurrency"] for e in go_sweep]
            go_rps = [e["load"]["success_rps"] for e in go_sweep]

            ax.plot(
                node_c,
                node_rps,
                marker=VARIANT_META[k_node]["marker"],
                linewidth=2.3,
                color=VARIANT_META[k_node]["color"],
                label=VARIANT_META[k_node]["short"],
            )
            ax.plot(
                go_c,
                go_rps,
                marker=VARIANT_META[k_go]["marker"],
                linewidth=2.3,
                color=VARIANT_META[k_go]["color"],
                label=VARIANT_META[k_go]["short"],
            )

            node_peak = max(node_rps) if node_rps else 0
            go_peak = max(go_rps) if go_rps else 0
            ratio = (go_peak / node_peak) if node_peak > 0 else 0
            badge = (
                f"Go Server Peak: {go_peak:.1f} RPS\n"
                f"TS Server Peak: {node_peak:.1f} RPS\n"
                f"Go/TS Server: {ratio:.2f}x"
            )
            ax.text(
                0.97,
                0.05,
                badge,
                transform=ax.transAxes,
                ha="right",
                va="bottom",
                fontsize=8.3,
                bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#9CA3AF", alpha=0.93),
            )

            title_prefix = "TS Routes" if row_idx == 0 else "Go Routes"
            ax.set_title(f"[{title_prefix}] {tier_title}", fontsize=10.5)
            ax.set_xlabel("Concurrent Requests")
            ax.set_ylabel("Successful RPS (higher is better)")
            ax.set_ylim(0, max(node_peak, go_peak, 1) * 1.28)
            ax.legend(loc="upper right", fontsize=8.5)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_latency_comparison(data: dict, out_path: Path):
    load = data["load"]
    meta = data["metadata"]
    tiers = [
        ("simple", "Simple API Latency", 200),
        ("medium", "Medium API Latency", 500),
        ("complex", "Complex API (Image Conv) Latency", 2500),
    ]
    rows = [
        ("TS Routes", "ts_node", "ts_go"),
        ("Go Routes", "go_node", "go_go"),
    ]

    fig, axes = plt.subplots(2, 3, figsize=(16.5, 9.5))
    fig.suptitle(
        f"Response Latency (p50 & p95) vs Concurrency: TS Server (Node) vs Go Server (Switchyard)\n"
        f"(Next.js {meta['versions']['next']} | kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.985,
    )

    for row_idx, (row_prefix, k_node, k_go) in enumerate(rows):
        for col_idx, (tier, tier_title, slo_ms) in enumerate(tiers):
            ax = axes[row_idx, col_idx]
            for k in (k_node, k_go):
                sweep = load[k]["sweep"][tier]
                ok = [e for e in sweep if e["load"]["success_requests"] > 0]
                c = [e["concurrency"] for e in ok]
                p50 = [e["load"]["latency_ms"]["p50"] for e in ok]
                p95 = [e["load"]["latency_ms"]["p95"] for e in ok]
                srv_label = "TS Server" if k == k_node else "Go Server"

                ax.plot(
                    c,
                    p95,
                    marker=VARIANT_META[k]["marker"],
                    linewidth=2.2,
                    color=VARIANT_META[k]["color"],
                    label=f"{srv_label} p95",
                )
                ax.plot(
                    c,
                    p50,
                    marker=VARIANT_META[k]["marker"],
                    linewidth=1.5,
                    linestyle="--",
                    color=VARIANT_META[k]["light"],
                    label=f"{srv_label} p50",
                )
                for e in sweep:
                    if e["load"]["success_requests"] == 0:
                        ax.axvline(e["concurrency"], color=VARIANT_META[k]["color"], linestyle="-.", alpha=0.5, linewidth=1.2)

            ax.axhline(slo_ms, color=COLOR_LIMIT, linestyle=":", linewidth=1.5, label=f"p95 SLO ({slo_ms}ms)")
            ax.set_title(f"[{row_prefix}] {tier_title}", fontsize=10.5)
            ax.set_xlabel("Concurrent Requests")
            ax.set_ylabel("Latency (ms) — lower is better")
            ax.legend(loc="upper left", fontsize=8)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_cpu_ram_idle_vs_load(data: dict, out_path: Path):
    idle = data["idle"]
    load = data["load"]
    meta = data["metadata"]
    cpu_limit = parse_cpu_limit_m(meta["pod_limits"]["cpu"])
    mem_limit = parse_mem_limit_mib(meta["pod_limits"]["memory"])

    fig, axes = plt.subplots(2, 2, figsize=(15, 9.5))
    fig.suptitle(
        f"CPU & RAM Usage: Idle vs Sustained Full Load (4-Way Matrix)\n"
        f"(Hard K8s Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    categories = ["Idle", "Full Load:\nSimple", "Full Load:\nMedium", "Full Load:\nComplex"]
    x = np.arange(len(categories))
    w = 0.19
    offsets = [-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w]

    # Panel 1: CPU Bar Chart
    ax = axes[0, 0]
    all_cpu = [cpu_limit]
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [
            idle[k]["cpu_millicores"]["avg"],
            load[k]["full_load"]["simple"]["resources"]["cpu_millicores"]["avg"],
            load[k]["full_load"]["medium"]["resources"]["cpu_millicores"]["avg"],
            load[k]["full_load"]["complex"]["resources"]["cpu_millicores"]["avg"],
        ]
        all_cpu.extend(vals)
        bars = ax.bar(x + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.0f}", fontsize=7.2)
    ax.axhline(cpu_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.6, label=f"CPU Limit ({cpu_limit:.0f}m)")
    ax.set_xticks(x)
    ax.set_xticklabels(categories)
    ax.set_ylabel("CPU Usage (millicores)")
    ax.set_title("Average CPU Usage: Idle vs Full Load")
    ax.set_ylim(0, max(all_cpu) * 1.34)
    ax.legend(loc="upper left", ncol=2, fontsize=8)

    # Panel 2: RAM Bar Chart
    ax = axes[0, 1]
    all_ram = [mem_limit]
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [
            idle[k]["ram_mib"]["avg"],
            load[k]["full_load"]["simple"]["resources"]["ram_mib"]["max"],
            load[k]["full_load"]["medium"]["resources"]["ram_mib"]["max"],
            load[k]["full_load"]["complex"]["resources"]["ram_mib"]["max"],
        ]
        all_ram.extend(vals)
        bars = ax.bar(x + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.0f}", fontsize=7.2)
    ax.axhline(mem_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.6, label=f"RAM Limit ({mem_limit:.0f} MiB)")
    ax.set_xticks(x)
    ax.set_xticklabels(categories)
    ax.set_ylabel("Memory Usage (MiB)")
    ax.set_title("Memory Usage: Idle Avg vs Full-Load Peak (MiB)")
    ax.set_ylim(0, max(all_ram) * 1.18)
    ax.legend(loc="upper left", ncol=2, fontsize=8)

    # Panel 3: Simple Full-Load CPU Timeline
    ax = axes[1, 0]
    for k in VARIANT_KEYS:
        samples = load[k]["full_load"]["simple"]["resources"]["samples"]
        if samples:
            ax.plot(
                range(1, len(samples) + 1),
                [s["cpu_millicores"] for s in samples],
                marker=VARIANT_META[k]["marker"],
                linewidth=1.8,
                color=VARIANT_META[k]["color"],
                label=VARIANT_META[k]["short"],
            )
    ax.axhline(cpu_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.5, label=f"CPU Limit ({cpu_limit:.0f}m)")
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("CPU (millicores)")
    ax.set_title("Simple API Full-Load CPU Timeline")
    ax.set_ylim(0, cpu_limit * 1.25)
    ax.legend(ncol=2, fontsize=8)

    # Panel 4: Complex Full-Load RAM Timeline
    ax = axes[1, 1]
    max_ram_ts = 100.0
    for k in VARIANT_KEYS:
        samples = load[k]["full_load"]["complex"]["resources"]["samples"]
        if samples:
            vals = [s["ram_mib"] for s in samples]
            max_ram_ts = max(max_ram_ts, max(vals))
            ax.plot(
                range(1, len(samples) + 1),
                vals,
                marker=VARIANT_META[k]["marker"],
                linewidth=1.8,
                color=VARIANT_META[k]["color"],
                label=VARIANT_META[k]["short"],
            )
    ax.axhline(mem_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.5, label=f"RAM Limit ({mem_limit:.0f} MiB)")
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("RAM (MiB)")
    ax.set_title("Complex API (Image Conv) Full-Load RAM Timeline")
    ax.set_ylim(0, max(max_ram_ts * 1.25, mem_limit * 1.05))
    ax.legend(ncol=2, fontsize=8)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_concurrency_limits(data: dict, out_path: Path):
    load = data["load"]
    meta = data["metadata"]
    tiers = ["simple", "medium", "complex"]
    tier_labels = ["Simple\n(SLO <=200ms)", "Medium\n(SLO <=500ms)", "Complex\n(SLO <=2500ms)"]

    fig, axes = plt.subplots(2, 2, figsize=(15, 9.5))
    fig.suptitle(
        f"Concurrency Limits, Peak RPS & Go Server Speedup — Next.js {meta['versions']['next']}\n"
        f"(kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    x = np.arange(len(tiers))
    w = 0.19
    offsets = [-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w]

    # Panel 1: Max SLO-Compliant Concurrency (all 4)
    ax = axes[0, 0]
    all_slo = [10]
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [load[k]["summary"][t]["max_slo_concurrency"] for t in tiers]
        all_slo.extend(vals)
        bars = ax.bar(x + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.0f}", fontsize=7.5)
    ax.set_xticks(x)
    ax.set_xticklabels(tier_labels)
    ax.set_ylabel("Max Concurrent Requests (SLO Met)")
    ax.set_title("Concurrent Requests Limit (<1% Error & p95 <= SLO)")
    ax.set_ylim(0, max(all_slo) * 1.26)
    ax.legend(ncol=2, fontsize=8)

    # Panel 2: Peak RPS Comparison (log scale, all 4)
    ax = axes[0, 1]
    all_peak = [10]
    for k, off in zip(VARIANT_KEYS, offsets):
        vals = [load[k]["summary"][t]["peak_success_rps"] for t in tiers]
        all_peak.extend(vals)
        bars = ax.bar(x + off, vals, w, label=VARIANT_META[k]["short"], color=VARIANT_META[k]["color"])
        annotate_bars(ax, bars, "{:.1f}", fontsize=7.0)
    ax.set_xticks(x)
    ax.set_xticklabels(["Simple", "Medium", "Complex"])
    ax.set_yscale("log")
    ax.set_ylabel("Peak Successful RPS (log scale)")
    ax.set_title("Peak Throughput Across All 4 Matrix Variants")
    ax.set_ylim(bottom=0.5, top=max(all_peak) * 3.5)
    ax.legend(ncol=2, fontsize=8)

    # Panel 3: Go Server vs TS Server Speedup for TS Routes (ts_go / ts_node)
    ax = axes[1, 0]
    ts_ratios = []
    for t in tiers:
        base = load["ts_node"]["summary"][t]["peak_success_rps"]
        new = load["ts_go"]["summary"][t]["peak_success_rps"]
        ts_ratios.append((new / base) if base > 0 else 0.0)
    colors = [VARIANT_META["ts_go"]["color"] if r >= 1.0 else VARIANT_META["ts_node"]["color"] for r in ts_ratios]
    bars = ax.bar(x, ts_ratios, width=0.48, color=colors)
    ax.axhline(1.0, color="#6B7280", linestyle="--", linewidth=1.3, label="Parity (1.0x)")
    annotate_bars(ax, bars, "{:.2f}x", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(["Simple", "Medium", "Complex\n(Image Conv)"])
    ax.set_ylabel("Ratio (Go Server RPS / TS Server RPS)")
    ax.set_title("For TS Routes: Go Server vs TS Server Speedup")
    ax.set_ylim(0, max(ts_ratios + [1.4]) * 1.28)
    ax.legend()

    # Panel 4: Go Server vs TS Server Speedup for Go Routes (go_go / go_node)
    ax = axes[1, 1]
    go_ratios = []
    for t in tiers:
        base = load["go_node"]["summary"][t]["peak_success_rps"]
        new = load["go_go"]["summary"][t]["peak_success_rps"]
        go_ratios.append((new / base) if base > 0 else 0.0)
    colors2 = [VARIANT_META["go_go"]["color"] if r >= 1.0 else VARIANT_META["go_node"]["color"] for r in go_ratios]
    bars2 = ax.bar(x, go_ratios, width=0.48, color=colors2)
    ax.axhline(1.0, color="#6B7280", linestyle="--", linewidth=1.3, label="Parity (1.0x)")
    annotate_bars(ax, bars2, "{:.2f}x", fontsize=9)
    ax.set_xticks(x)
    ax.set_xticklabels(["Simple", "Medium", "Complex\n(Image Conv)"])
    ax.set_ylabel("Ratio (Go Server RPS / TS Server RPS)")
    ax.set_title("For Go Routes: Go Server vs TS Server Speedup")
    ax.set_ylim(0, max(go_ratios + [1.4]) * 1.28)
    ax.legend()

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_multi_run_trend(all_runs: list[dict], out_path: Path):
    run_labels = [f"Run {i + 1}\n({r['metadata']['run_id'][:15]})" for i, r in enumerate(all_runs)]
    x = np.arange(len(all_runs))

    fig, axes = plt.subplots(2, 2, figsize=(15, 9.5))
    fig.suptitle(
        f"Multi-Run 2x2 Matrix Comparison ({len(all_runs)} Runs) — Next.js TS Server vs Go Server",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    panels = [
        (axes[0, 0], "simple", "Simple API Peak RPS Across Runs"),
        (axes[0, 1], "medium", "Medium API Peak RPS Across Runs"),
        (axes[1, 0], "complex", "Complex API (Image Conv) Peak RPS Across Runs"),
    ]
    for ax, tier, title in panels:
        for k in VARIANT_KEYS:
            vals = [r["load"][k]["summary"][tier]["peak_success_rps"] for r in all_runs]
            ax.plot(
                x,
                vals,
                marker=VARIANT_META[k]["marker"],
                linewidth=2.2,
                color=VARIANT_META[k]["color"],
                label=VARIANT_META[k]["short"],
            )
        ax.set_xticks(x)
        ax.set_xticklabels(run_labels, fontsize=8.5)
        ax.set_ylabel("Peak RPS")
        ax.set_title(title)
        ax.legend(ncol=2, fontsize=8)

    ax = axes[1, 1]
    for k in VARIANT_KEYS:
        vals = [r["load"][k]["full_load"]["complex"]["resources"]["ram_mib"]["max"] for r in all_runs]
        ax.plot(
            x,
            vals,
            marker=VARIANT_META[k]["marker"],
            linewidth=2.2,
            color=VARIANT_META[k]["color"],
            label=VARIANT_META[k]["short"],
        )
    ax.set_xticks(x)
    ax.set_xticklabels(run_labels, fontsize=8.5)
    ax.set_ylabel("Peak RAM (MiB)")
    ax.set_title("Complex Full-Load Peak RAM Across Runs")
    ax.legend(ncol=2, fontsize=8)

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def fmt_ratio(num: float, den: float) -> str:
    if den <= 0:
        return "N/A"
    return f"**{num / den:.2f}x**"


def write_run_summary_md(data: dict):
    run_dir = data["run_dir"]
    meta = data["metadata"]
    sb = data["sizes_and_boot"]
    idle = data["idle"]
    load = data["load"]

    lines = [
        f"# Next.js {meta['versions']['next']} Server Benchmark: TS Server (Node) vs Go Server (Switchyard)",
        "",
        f"- **Run ID:** `{meta['run_id']}`",
        f"- **Timestamp:** `{meta['timestamp_iso']}`",
        f"- **Kubernetes Runtime:** `kiac` ({meta['versions']['kiac']}) on Apple Silicon ({meta['host']['cpus']} cores, {meta['host']['total_ram_gb']} GB RAM)",
        f"- **Pod Resource Limits (Guaranteed QoS):** CPU = `{meta['pod_limits']['cpu']}`, RAM = `{meta['pod_limits']['memory']}`",
        f"- **Versions:** Next.js `{meta['versions']['next']}`, Node `{meta['versions']['node']}`, `{meta['versions']['go']}`",
        "",
        "## Executive Comparison 1: TS Server vs Go Server — for TS Routes (`route.ts`)",
        "",
        "| Complexity Tier | TS Server Peak RPS | Go Server Peak RPS | Go/TS Server Ratio | TS Server Full-Load p50 / p95 | Go Server Full-Load p50 / p95 | TS Server Max SLO C | Go Server Max SLO C |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    def fmt_lat(fl_load):
        if fl_load["success_requests"] == 0:
            return "timeout (0 RPS)"
        lat = fl_load["latency_ms"]
        return f"{lat['p50']:.1f} / {lat['p95']:.1f} ms"

    for tier in ["simple", "medium", "complex"]:
        a = load["ts_node"]["summary"][tier]
        b = load["ts_go"]["summary"][tier]
        afl = load["ts_node"]["full_load"][tier]["load"]
        bfl = load["ts_go"]["full_load"][tier]["load"]
        lines.append(
            f"| **{tier.capitalize()}** (SLO <= {a['slo_p95_ms']}ms) | "
            f"{a['peak_success_rps']:.1f} | {b['peak_success_rps']:.1f} | {fmt_ratio(b['peak_success_rps'], a['peak_success_rps'])} | "
            f"{fmt_lat(afl)} | {fmt_lat(bfl)} | "
            f"{a['max_slo_concurrency']} | {b['max_slo_concurrency']} |"
        )

    lines += [
        "",
        "## Executive Comparison 2: TS Server vs Go Server — for Go Routes (`route.go`)",
        "",
        "| Complexity Tier | TS Server Peak RPS | Go Server Peak RPS | Go/TS Server Ratio | TS Server Full-Load p50 / p95 | Go Server Full-Load p50 / p95 | TS Server Max SLO C | Go Server Max SLO C |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for tier in ["simple", "medium", "complex"]:
        a = load["go_node"]["summary"][tier]
        b = load["go_go"]["summary"][tier]
        afl = load["go_node"]["full_load"][tier]["load"]
        bfl = load["go_go"]["full_load"][tier]["load"]
        lines.append(
            f"| **{tier.capitalize()}** (SLO <= {a['slo_p95_ms']}ms) | "
            f"{a['peak_success_rps']:.1f} | {b['peak_success_rps']:.1f} | {fmt_ratio(b['peak_success_rps'], a['peak_success_rps'])} | "
            f"{fmt_lat(afl)} | {fmt_lat(bfl)} | "
            f"{a['max_slo_concurrency']} | {b['max_slo_concurrency']} |"
        )

    lines += [
        "",
        "## 1. Binary Size, Image Size & Cold Boot Time (All 4 Variants)",
        "",
        "| Metric | TS + TS Server | TS + Go Server | Go + TS Server | Go + Go Server |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| OCI Image Size | {sb['ts_node']['oci_image_bytes']/1e6:.2f} MB | {sb['ts_go']['oci_image_bytes']/1e6:.2f} MB | {sb['go_node']['oci_image_bytes']/1e6:.2f} MB | {sb['go_go']['oci_image_bytes']/1e6:.2f} MB |",
        f"| Unpacked `/app` Size | {sb['ts_node']['app_unpacked_bytes']/1e6:.2f} MB | {sb['ts_go']['app_unpacked_bytes']/1e6:.2f} MB | {sb['go_node']['app_unpacked_bytes']/1e6:.2f} MB | {sb['go_go']['app_unpacked_bytes']/1e6:.2f} MB |",
        f"| Standalone Bundle Size | {sb['ts_node']['standalone_bundle_bytes']/1e6:.2f} MB | {sb['ts_go']['standalone_bundle_bytes']/1e6:.2f} MB | {sb['go_node']['standalone_bundle_bytes']/1e6:.2f} MB | {sb['go_go']['standalone_bundle_bytes']/1e6:.2f} MB |",
        f"| Switchyard Go Server Binary | 0 MB | {sb['ts_go'].get('switchyard_binary_bytes', 0)/1e6:.2f} MB | 0 MB | {sb['go_go'].get('switchyard_binary_bytes', 0)/1e6:.2f} MB |",
        f"| Compiled Go Route Binary (`go-routes-*`) | 0 MB | 0 MB | {sb['go_node']['go_binary_bytes']/1e6:.2f} MB | {sb['go_go']['go_binary_bytes']/1e6:.2f} MB |",
        f"| App Cold-Start (Health 200) | {sb['ts_node']['app_cold_start_health_avg_ms']:.1f} ms | {sb['ts_go']['app_cold_start_health_avg_ms']:.1f} ms | {sb['go_node']['app_cold_start_health_avg_ms']:.1f} ms | {sb['go_go']['app_cold_start_health_avg_ms']:.1f} ms |",
        f"| App Cold-Start (First API 200) | {sb['ts_node']['app_cold_start_first_api_avg_ms']:.1f} ms | {sb['ts_go']['app_cold_start_first_api_avg_ms']:.1f} ms | {sb['go_node']['app_cold_start_first_api_avg_ms']:.1f} ms | {sb['go_go']['app_cold_start_first_api_avg_ms']:.1f} ms |",
        f"| K8s Pod Recreate -> Ready | {sb['ts_node']['k8s_pod_ready_avg_ms']:.0f} ms | {sb['ts_go']['k8s_pod_ready_avg_ms']:.0f} ms | {sb['go_node']['k8s_pod_ready_avg_ms']:.0f} ms | {sb['go_go']['k8s_pod_ready_avg_ms']:.0f} ms |",
        f"| K8s Pod Recreate -> LB HTTP 200 | {sb['ts_node']['k8s_lb_first_response_avg_ms']:.0f} ms | {sb['ts_go']['k8s_lb_first_response_avg_ms']:.0f} ms | {sb['go_node']['k8s_lb_first_response_avg_ms']:.0f} ms | {sb['go_go']['k8s_lb_first_response_avg_ms']:.0f} ms |",
        "",
        "![Sizes and Boot Time](charts/01_sizes_and_boot.png)",
        "",
        "## 2. Throughput, Latency & Concurrency Limits",
        "",
        "![Throughput vs Concurrency](charts/02_throughput_concurrency.png)",
        "",
        "![Latency vs Concurrency](charts/03_latency_comparison.png)",
        "",
        "![Concurrency Limits and Speedup](charts/05_concurrency_limit_and_errors.png)",
        "",
        "## 3. CPU & RAM Usage: Idle vs Sustained Full Load",
        "",
        "| State / Workload | TS + TS Server (CPU / RAM Peak) | TS + Go Server (CPU / RAM Peak) | Go + TS Server (CPU / RAM Peak) | Go + Go Server (CPU / RAM Peak) |",
        "| --- | ---: | ---: | ---: | ---: |",
        f"| **Idle** ({idle['duration_sec']}s) | "
        f"{idle['ts_node']['cpu_millicores']['avg']:.1f}m / {idle['ts_node']['ram_mib']['avg']:.1f} MiB | "
        f"{idle['ts_go']['cpu_millicores']['avg']:.1f}m / {idle['ts_go']['ram_mib']['avg']:.1f} MiB | "
        f"{idle['go_node']['cpu_millicores']['avg']:.1f}m / {idle['go_node']['ram_mib']['avg']:.1f} MiB | "
        f"{idle['go_go']['cpu_millicores']['avg']:.1f}m / {idle['go_go']['ram_mib']['avg']:.1f} MiB |",
    ]

    for tier in ["simple", "medium", "complex"]:
        c = load["ts_node"]["full_load"][tier]["concurrency"]
        cells = []
        for k in VARIANT_KEYS:
            fl = load[k]["full_load"][tier]
            cells.append(
                f"{fl['resources']['cpu_millicores']['avg']:.0f}m / {fl['resources']['ram_mib']['max']:.1f} MiB ({fl['load']['success_rps']:.1f} RPS)"
            )
        lines.append(f"| **Full Load: {tier.capitalize()}** (C={c}) | " + " | ".join(cells) + " |")

    lines += [
        "",
        "![Idle vs Full Load CPU & RAM](charts/04_cpu_ram_idle_vs_load.png)",
        "",
    ]

    (run_dir / "summary.md").write_text("\n".join(lines) + "\n")


def write_all_runs_summary_md(benchmark_dir: Path, all_runs: list[dict]):
    lines = [
        "# Multi-Run 2x2 Matrix Benchmark Summary (Next.js TS Server vs Go Server on kiac)",
        "",
        f"Total archived 2x2 matrix runs: **{len(all_runs)}**",
        "",
        "| # | Run ID | Pod Limits | Simple Peak RPS (TS: Node/GoSrv \\| Go: Node/GoSrv) | Medium Peak RPS (TS: Node/GoSrv \\| Go: Node/GoSrv) | Complex Peak RPS (TS: Node/GoSrv \\| Go: Node/GoSrv) | Go-Routes Simple Speedup (GoSrv/Node) |",
        "| ---: | --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for i, r in enumerate(all_runs, 1):
        m = r["metadata"]
        l = r["load"]

        def fmt_tier(t):
            return (
                f"{l['ts_node']['summary'][t]['peak_success_rps']:.1f} / {l['ts_go']['summary'][t]['peak_success_rps']:.1f} "
                f"\\| {l['go_node']['summary'][t]['peak_success_rps']:.1f} / {l['go_go']['summary'][t]['peak_success_rps']:.1f}"
            )

        go_s_node = l["go_node"]["summary"]["simple"]["peak_success_rps"]
        go_s_go = l["go_go"]["summary"]["simple"]["peak_success_rps"]
        sp = f"**{go_s_go / go_s_node:.2f}x**" if go_s_node > 0 else "N/A"
        lines.append(
            f"| {i} | [`{m['run_id']}`](runs/{m['run_id']}/summary.md) | "
            f"{m['pod_limits']['cpu']} / {m['pod_limits']['memory']} | "
            f"{fmt_tier('simple')} | {fmt_tier('medium')} | {fmt_tier('complex')} | {sp} |"
        )

    lines += [
        "",
        "![Multi-Run Comparison](multi_run_comparison.png)",
        "",
    ]
    (benchmark_dir / "summary_all_runs.md").write_text("\n".join(lines) + "\n")


def main():
    root = Path(__file__).resolve().parent.parent
    benchmark_dir = root / "benchmark"
    runs_dir = benchmark_dir / "runs"

    if len(sys.argv) > 1:
        target_run = Path(sys.argv[1]).resolve()
    else:
        latest = benchmark_dir / "latest"
        if not latest.exists():
            print("ERROR: No benchmark runs found.", file=sys.stderr)
            sys.exit(1)
        target_run = latest.resolve()

    print(f"Generating charts for run: {target_run.name}")
    data = load_run(target_run)
    if not is_matrix_run(data):
        print(f"ERROR: Run {target_run.name} is a legacy 2-variant run (schema_version != 2).", file=sys.stderr)
        sys.exit(1)

    charts_dir = target_run / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    plot_sizes_and_boot(data, charts_dir / "01_sizes_and_boot.png")
    plot_throughput_concurrency(data, charts_dir / "02_throughput_concurrency.png")
    plot_latency_comparison(data, charts_dir / "03_latency_comparison.png")
    plot_cpu_ram_idle_vs_load(data, charts_dir / "04_cpu_ram_idle_vs_load.png")
    plot_concurrency_limits(data, charts_dir / "05_concurrency_limit_and_errors.png")
    write_run_summary_md(data)

    # Multi-run aggregation across all completed 2x2 matrix runs
    completed_runs = []
    if runs_dir.exists():
        for d in sorted(runs_dir.iterdir()):
            if d.is_dir() and (d / "load_results.json").exists() and (d / "sizes_and_boot.json").exists():
                r = load_run(d)
                if is_matrix_run(r):
                    completed_runs.append(r)

    if completed_runs:
        plot_multi_run_trend(completed_runs, benchmark_dir / "multi_run_comparison.png")
        plot_multi_run_trend(completed_runs, charts_dir / "06_multi_run_comparison.png")
        write_all_runs_summary_md(benchmark_dir, completed_runs)

    print(f"Charts and summary written to {target_run}")
    print(f"Multi-run summary ({len(completed_runs)} matrix runs) written to {benchmark_dir / 'summary_all_runs.md'}")


if __name__ == "__main__":
    main()
