#!/usr/bin/env python3
"""Generate publication-quality PNG charts and Markdown summary reports for Next.js Go vs TS benchmarks."""

import json
import os
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COLOR_GO = "#00ADD8"      # Go cyan/blue
COLOR_TS = "#3178C6"      # TypeScript deep blue
COLOR_TS_ALT = "#F97316"  # High-contrast orange for TS vs Go clarity
COLOR_LIMIT = "#DC2626"
COLOR_GRID = "#E5E7EB"

# Use distinct high-contrast colors: Go = Teal/Cyan (#0EA5E9), TS = Warm Orange (#F97316)
C_GO = "#0284C7"
C_TS = "#EA580C"
C_GO_LIGHT = "#7DD3FC"
C_TS_LIGHT = "#FDBA74"

plt.rcParams.update({
    "figure.facecolor": "white",
    "axes.facecolor": "#FAFAFA",
    "axes.edgecolor": "#D1D5DB",
    "axes.grid": True,
    "grid.color": COLOR_GRID,
    "grid.linestyle": "--",
    "grid.alpha": 0.7,
    "font.size": 10,
    "axes.titlesize": 12,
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


def annotate_bars(ax, bars, fmt="{:.1f}", offset=3):
    for b in bars:
        h = b.get_height()
        ax.annotate(
            fmt.format(h),
            xy=(b.get_x() + b.get_width() / 2, h),
            xytext=(0, offset),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="bold",
        )


def plot_sizes_and_boot(data: dict, out_path: Path):
    sb = data["sizes_and_boot"]
    meta = data["metadata"]
    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fig.suptitle(
        f"Next.js {meta['versions']['next']} Go vs TS: Binary Size, Image Size & Cold Boot Time\n"
        f"(kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']} | Run: {meta['run_id']})",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    # Panel 1: Image & Unpacked App Size (MB)
    ax = axes[0, 0]
    labels = ["OCI Image Size", "Unpacked /app", "Standalone Bundle"]
    ts_vals = [
        sb["ts"]["oci_image_bytes"] / 1e6,
        sb["ts"]["app_unpacked_bytes"] / 1e6,
        sb["ts"]["standalone_bundle_bytes"] / 1e6,
    ]
    go_vals = [
        sb["go"]["oci_image_bytes"] / 1e6,
        sb["go"]["app_unpacked_bytes"] / 1e6,
        sb["go"]["standalone_bundle_bytes"] / 1e6,
    ]
    x = np.arange(len(labels))
    w = 0.35
    b1 = ax.bar(x - w / 2, ts_vals, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x + w / 2, go_vals, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.1f} MB")
    annotate_bars(ax, b2, "{:.1f} MB")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Size (MB)")
    ax.set_title("Container Image & Bundle Size")
    ax.set_ylim(0, max(ts_vals + go_vals) * 1.2)
    ax.legend()

    # Panel 2: Compiled API Artifact / Go Binary Size (MB)
    ax = axes[0, 1]
    labels2 = ["Go Route Binary\n(go-routes-*)", "Compiled API\nArtifacts Total", "Standalone\nnode_modules"]
    ts_vals2 = [
        sb["ts"]["go_binary_bytes"] / 1e6,
        sb["ts"]["api_artifact_bytes"] / 1e6,
        sb["ts"]["standalone_node_modules_bytes"] / 1e6,
    ]
    go_vals2 = [
        sb["go"]["go_binary_bytes"] / 1e6,
        sb["go"]["api_artifact_bytes"] / 1e6,
        sb["go"]["standalone_node_modules_bytes"] / 1e6,
    ]
    x2 = np.arange(len(labels2))
    b1 = ax.bar(x2 - w / 2, ts_vals2, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x2 + w / 2, go_vals2, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.2f} MB")
    annotate_bars(ax, b2, "{:.2f} MB")
    ax.set_xticks(x2)
    ax.set_xticklabels(labels2)
    ax.set_ylabel("Size (MB)")
    ax.set_title("Compiled Binary & API Artifact Breakdown")
    ax.set_ylim(0, max(ts_vals2 + go_vals2) * 1.22)
    ax.legend()

    # Panel 3: App Process Cold-Start Time (ms)
    ax = axes[1, 0]
    labels3 = ["Health Endpoint Ready", "First /api/simple Response"]
    ts_boot = [
        sb["ts"]["app_cold_start_health_avg_ms"],
        sb["ts"]["app_cold_start_first_api_avg_ms"],
    ]
    go_boot = [
        sb["go"]["app_cold_start_health_avg_ms"],
        sb["go"]["app_cold_start_first_api_avg_ms"],
    ]
    x3 = np.arange(len(labels3))
    b1 = ax.bar(x3 - w / 2, ts_boot, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x3 + w / 2, go_boot, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.0f} ms")
    annotate_bars(ax, b2, "{:.0f} ms")
    ax.set_xticks(x3)
    ax.set_xticklabels(labels3)
    ax.set_ylabel("Boot Time (ms) — lower is better")
    ax.set_title(f"App Process Cold-Start Time (avg of {meta['config']['boot_trials']} trials)")
    ax.set_ylim(0, max(ts_boot + go_boot + [1]) * 1.25)
    ax.legend()

    # Panel 4: Kubernetes Pod Cold-Start Time (ms)
    ax = axes[1, 1]
    labels4 = ["K8s Pod Ready", "LB First HTTP 200"]
    ts_k8s = [
        sb["ts"]["k8s_pod_ready_avg_ms"],
        sb["ts"]["k8s_lb_first_response_avg_ms"],
    ]
    go_k8s = [
        sb["go"]["k8s_pod_ready_avg_ms"],
        sb["go"]["k8s_lb_first_response_avg_ms"],
    ]
    x4 = np.arange(len(labels4))
    b1 = ax.bar(x4 - w / 2, ts_k8s, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x4 + w / 2, go_k8s, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.0f} ms")
    annotate_bars(ax, b2, "{:.0f} ms")
    ax.set_xticks(x4)
    ax.set_xticklabels(labels4)
    ax.set_ylabel("Time (ms) — lower is better")
    ax.set_title(f"K8s Pod Recreate Cold-Start (avg of {meta['config']['boot_trials']} trials)")
    ax.set_ylim(0, max(ts_k8s + go_k8s + [1]) * 1.25)
    ax.legend()

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_throughput_concurrency(data: dict, out_path: Path):
    load = data["load"]
    meta = data["metadata"]
    tiers = [
        ("simple", "Simple API (GET JSON)"),
        ("medium", "Medium API (POST 250-item Aggregation + SHA-256)"),
        ("complex", "Complex API (PNG -> Resize + Blur -> JPEG)"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2))
    fig.suptitle(
        f"Throughput (Successful RPS) vs Concurrency — Next.js Go vs TS\n"
        f"(kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.99,
    )

    for ax, (tier, title) in zip(axes, tiers):
        ts_sweep = load["ts"]["sweep"][tier]
        go_sweep = load["go"]["sweep"][tier]

        ts_c = [e["concurrency"] for e in ts_sweep]
        ts_rps = [e["load"]["success_rps"] for e in ts_sweep]
        go_c = [e["concurrency"] for e in go_sweep]
        go_rps = [e["load"]["success_rps"] for e in go_sweep]

        ax.plot(ts_c, ts_rps, marker="o", linewidth=2.3, color=C_TS, label="Next.js TS")
        ax.plot(go_c, go_rps, marker="s", linewidth=2.3, color=C_GO, label="Next.js Go")

        ts_peak = max(ts_rps) if ts_rps else 0
        go_peak = max(go_rps) if go_rps else 0
        ratio = (go_peak / ts_peak) if ts_peak > 0 else 0
        badge = f"Peak Go: {go_peak:.1f} RPS\nPeak TS: {ts_peak:.1f} RPS\nRatio (Go/TS): {ratio:.2f}x"
        ax.text(
            0.97,
            0.05,
            badge,
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=8.5,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white", edgecolor="#9CA3AF", alpha=0.92),
        )
        ax.set_title(title, fontsize=10.5)
        ax.set_xlabel("Concurrent Requests")
        ax.set_ylabel("Successful RPS (higher is better)")
        ax.legend(loc="upper left")

    plt.tight_layout(rect=[0, 0, 1, 0.91])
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
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2))
    fig.suptitle(
        f"Response Latency (p50 & p95) vs Concurrency — Next.js Go vs TS\n"
        f"(kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.99,
    )

    for ax, (tier, title, slo_ms) in zip(axes, tiers):
        ts_sweep = load["ts"]["sweep"][tier]
        go_sweep = load["go"]["sweep"][tier]

        ts_ok = [e for e in ts_sweep if e["load"]["success_requests"] > 0]
        go_ok = [e for e in go_sweep if e["load"]["success_requests"] > 0]

        ts_c = [e["concurrency"] for e in ts_ok]
        ts_p50 = [e["load"]["latency_ms"]["p50"] for e in ts_ok]
        ts_p95 = [e["load"]["latency_ms"]["p95"] for e in ts_ok]
        go_c = [e["concurrency"] for e in go_ok]
        go_p50 = [e["load"]["latency_ms"]["p50"] for e in go_ok]
        go_p95 = [e["load"]["latency_ms"]["p95"] for e in go_ok]

        ax.plot(ts_c, ts_p95, marker="o", linewidth=2.2, color=C_TS, label="TS p95")
        ax.plot(ts_c, ts_p50, marker="o", linewidth=1.6, linestyle="--", color=C_TS_LIGHT, label="TS p50")
        ax.plot(go_c, go_p95, marker="s", linewidth=2.2, color=C_GO, label="Go p95")
        ax.plot(go_c, go_p50, marker="s", linewidth=1.6, linestyle="--", color=C_GO_LIGHT, label="Go p50")
        ax.axhline(slo_ms, color=COLOR_LIMIT, linestyle=":", linewidth=1.5, label=f"p95 SLO ({slo_ms}ms)")

        for label_prefix, sweep_list, color in [("TS", ts_sweep, C_TS), ("Go", go_sweep, C_GO)]:
            for e in sweep_list:
                if e["load"]["success_requests"] == 0:
                    ax.axvline(e["concurrency"], color=color, linestyle="-.", alpha=0.5, linewidth=1.2)
                    ax.annotate(
                        f"{label_prefix} C={e['concurrency']}\n100% timeout",
                        xy=(e["concurrency"], slo_ms),
                        xytext=(-6, 12),
                        textcoords="offset points",
                        ha="right",
                        fontsize=8,
                        fontweight="bold",
                        color=COLOR_LIMIT,
                    )

        ax.set_title(title, fontsize=11)
        ax.set_xlabel("Concurrent Requests")
        ax.set_ylabel("Latency (ms) — lower is better")
        ax.legend(loc="upper left", fontsize=8.5)

    plt.tight_layout(rect=[0, 0, 1, 0.91])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_cpu_ram_idle_vs_load(data: dict, out_path: Path):
    idle = data["idle"]
    load = data["load"]
    meta = data["metadata"]
    cpu_limit = parse_cpu_limit_m(meta["pod_limits"]["cpu"])
    mem_limit = parse_mem_limit_mib(meta["pod_limits"]["memory"])

    fig, axes = plt.subplots(2, 2, figsize=(14, 9.5))
    fig.suptitle(
        f"CPU & RAM Usage: Idle vs Sustained Full Load — Next.js Go vs TS\n"
        f"(Hard K8s Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    categories = ["Idle", "Full Load:\nSimple", "Full Load:\nMedium", "Full Load:\nComplex"]
    ts_cpu = [
        idle["ts"]["cpu_millicores"]["avg"],
        load["ts"]["full_load"]["simple"]["resources"]["cpu_millicores"]["avg"],
        load["ts"]["full_load"]["medium"]["resources"]["cpu_millicores"]["avg"],
        load["ts"]["full_load"]["complex"]["resources"]["cpu_millicores"]["avg"],
    ]
    go_cpu = [
        idle["go"]["cpu_millicores"]["avg"],
        load["go"]["full_load"]["simple"]["resources"]["cpu_millicores"]["avg"],
        load["go"]["full_load"]["medium"]["resources"]["cpu_millicores"]["avg"],
        load["go"]["full_load"]["complex"]["resources"]["cpu_millicores"]["avg"],
    ]

    ts_ram = [
        idle["ts"]["ram_mib"]["avg"],
        load["ts"]["full_load"]["simple"]["resources"]["ram_mib"]["max"],
        load["ts"]["full_load"]["medium"]["resources"]["ram_mib"]["max"],
        load["ts"]["full_load"]["complex"]["resources"]["ram_mib"]["max"],
    ]
    go_ram = [
        idle["go"]["ram_mib"]["avg"],
        load["go"]["full_load"]["simple"]["resources"]["ram_mib"]["max"],
        load["go"]["full_load"]["medium"]["resources"]["ram_mib"]["max"],
        load["go"]["full_load"]["complex"]["resources"]["ram_mib"]["max"],
    ]

    x = np.arange(len(categories))
    w = 0.35

    # Panel 1: CPU Bar Chart
    ax = axes[0, 0]
    b1 = ax.bar(x - w / 2, ts_cpu, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x + w / 2, go_cpu, w, label="Next.js Go", color=C_GO)
    ax.axhline(cpu_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.6, label=f"CPU Limit ({cpu_limit:.0f}m)")
    annotate_bars(ax, b1, "{:.0f}m")
    annotate_bars(ax, b2, "{:.0f}m")
    ax.set_xticks(x)
    ax.set_xticklabels(categories)
    ax.set_ylabel("CPU Usage (millicores)")
    ax.set_title("Average CPU Usage: Idle vs Full Load")
    ax.set_ylim(0, max(ts_cpu + go_cpu + [cpu_limit]) * 1.22)
    ax.legend(loc="upper left")

    # Panel 2: RAM Bar Chart
    ax = axes[0, 1]
    b1 = ax.bar(x - w / 2, ts_ram, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x + w / 2, go_ram, w, label="Next.js Go", color=C_GO)
    ax.axhline(mem_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.6, label=f"RAM Limit ({mem_limit:.0f} MiB)")
    annotate_bars(ax, b1, "{:.0f}")
    annotate_bars(ax, b2, "{:.0f}")
    ax.set_xticks(x)
    ax.set_xticklabels(categories)
    ax.set_ylabel("Memory Usage (MiB)")
    ax.set_title("Memory Usage: Idle Avg vs Full-Load Peak (MiB)")
    ax.set_ylim(0, max(ts_ram + go_ram + [mem_limit]) * 1.18)
    ax.legend(loc="upper left")

    # Panel 3: Time-series CPU during Complex Full Load
    ax = axes[1, 0]
    ts_s = load["ts"]["full_load"]["complex"]["resources"]["samples"]
    go_s = load["go"]["full_load"]["complex"]["resources"]["samples"]
    if ts_s:
        ax.plot(range(1, len(ts_s) + 1), [s["cpu_millicores"] for s in ts_s], marker="o", color=C_TS, label="Next.js TS")
    if go_s:
        ax.plot(range(1, len(go_s) + 1), [s["cpu_millicores"] for s in go_s], marker="s", color=C_GO, label="Next.js Go")
    ax.axhline(cpu_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.5, label=f"CPU Limit ({cpu_limit:.0f}m)")
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("CPU (millicores)")
    ax.set_title("Complex API (Image Conv) Full-Load CPU Timeline")
    ax.set_ylim(0, cpu_limit * 1.25)
    ax.legend()

    # Panel 4: Time-series RAM during Complex Full Load
    ax = axes[1, 1]
    if ts_s:
        ax.plot(range(1, len(ts_s) + 1), [s["ram_mib"] for s in ts_s], marker="o", color=C_TS, label="Next.js TS")
    if go_s:
        ax.plot(range(1, len(go_s) + 1), [s["ram_mib"] for s in go_s], marker="s", color=C_GO, label="Next.js Go")
    ax.axhline(mem_limit, color=COLOR_LIMIT, linestyle="--", linewidth=1.5, label=f"RAM Limit ({mem_limit:.0f} MiB)")
    ax.set_xlabel("Time (seconds)")
    ax.set_ylabel("RAM (MiB)")
    ax.set_title("Complex API (Image Conv) Full-Load RAM Timeline")
    max_ram_ts = max([s["ram_mib"] for s in ts_s + go_s] + [100])
    ax.set_ylim(0, max(max_ram_ts * 1.25, mem_limit * 1.05))
    ax.legend()

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_concurrency_limits(data: dict, out_path: Path):
    load = data["load"]
    meta = data["metadata"]
    tiers = ["simple", "medium", "complex"]
    tier_labels = ["Simple\n(SLO <=200ms)", "Medium\n(SLO <=500ms)", "Complex\n(SLO <=2500ms)"]

    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    fig.suptitle(
        f"Concurrency Limits, Peak RPS & Reliability — Next.js Go vs TS\n"
        f"(kiac Pod Limits: CPU={meta['pod_limits']['cpu']}, RAM={meta['pod_limits']['memory']})",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    x = np.arange(len(tiers))
    w = 0.35

    # Panel 1: Max SLO-Compliant Concurrency
    ax = axes[0, 0]
    ts_slo = [load["ts"]["summary"][t]["max_slo_concurrency"] for t in tiers]
    go_slo = [load["go"]["summary"][t]["max_slo_concurrency"] for t in tiers]
    b1 = ax.bar(x - w / 2, ts_slo, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x + w / 2, go_slo, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.0f}")
    annotate_bars(ax, b2, "{:.0f}")
    ax.set_xticks(x)
    ax.set_xticklabels(tier_labels)
    ax.set_ylabel("Max Concurrent Requests (SLO Met)")
    ax.set_title("Concurrent Requests Limit (<1% Error & p95 <= SLO)")
    ax.set_ylim(0, max(ts_slo + go_slo + [10]) * 1.25)
    ax.legend()

    # Panel 2: Max Zero-Error Concurrency
    ax = axes[0, 1]
    ts_ze = [load["ts"]["summary"][t]["max_zero_error_concurrency"] for t in tiers]
    go_ze = [load["go"]["summary"][t]["max_zero_error_concurrency"] for t in tiers]
    b1 = ax.bar(x - w / 2, ts_ze, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x + w / 2, go_ze, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.0f}")
    annotate_bars(ax, b2, "{:.0f}")
    ax.set_xticks(x)
    ax.set_xticklabels(["Simple", "Medium", "Complex"])
    ax.set_ylabel("Max Zero-Error Concurrency")
    ax.set_title("Highest Concurrency with 0% Errors")
    ax.set_ylim(0, max(ts_ze + go_ze + [10]) * 1.25)
    ax.legend()

    # Panel 3: Peak RPS Comparison (log scale or side-by-side normalized speedup)
    ax = axes[1, 0]
    ts_peak = [load["ts"]["summary"][t]["peak_success_rps"] for t in tiers]
    go_peak = [load["go"]["summary"][t]["peak_success_rps"] for t in tiers]
    b1 = ax.bar(x - w / 2, ts_peak, w, label="Next.js TS", color=C_TS)
    b2 = ax.bar(x + w / 2, go_peak, w, label="Next.js Go", color=C_GO)
    annotate_bars(ax, b1, "{:.1f}")
    annotate_bars(ax, b2, "{:.1f}")
    ax.set_xticks(x)
    ax.set_xticklabels(["Simple", "Medium", "Complex"])
    ax.set_yscale("log")
    ax.set_ylabel("Peak Successful RPS (log scale)")
    ax.set_title("Peak Throughput Across Complexity Tiers")
    ax.set_ylim(bottom=0.5, top=max(ts_peak + go_peak + [10]) * 3.0)
    ax.legend()

    # Panel 4: Go Speedup Multiplier (Go / TS) across tiers
    ax = axes[1, 1]
    speedups = [
        (go_peak[i] / ts_peak[i]) if ts_peak[i] > 0 else 0.0
        for i in range(len(tiers))
    ]
    colors = [C_GO if s >= 1.0 else C_TS for s in speedups]
    bars = ax.bar(x, speedups, width=0.5, color=colors)
    ax.axhline(1.0, color="#6B7280", linestyle="--", linewidth=1.3, label="Parity (1.0x)")
    annotate_bars(ax, bars, "{:.2f}x")
    ax.set_xticks(x)
    ax.set_xticklabels(["Simple", "Medium", "Complex\n(Image Conv)"])
    ax.set_ylabel("Throughput Ratio (Go RPS / TS RPS)")
    ax.set_title("Next.js Go vs TS Speedup Multiplier")
    ax.set_ylim(0, max(speedups + [1.5]) * 1.28)
    ax.legend()

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_multi_run_trend(all_runs: list[dict], out_path: Path):
    run_labels = [f"Run {i + 1}\n({r['metadata']['run_id'][:15]})" for i, r in enumerate(all_runs)]
    x = np.arange(len(all_runs))

    fig, axes = plt.subplots(2, 2, figsize=(14, 9))
    fig.suptitle(
        f"Multi-Run Benchmark Comparison ({len(all_runs)} Runs) — Next.js Go vs TS",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )

    # Panel 1: Complex Peak RPS across runs
    ax = axes[0, 0]
    ts_v = [r["load"]["ts"]["summary"]["complex"]["peak_success_rps"] for r in all_runs]
    go_v = [r["load"]["go"]["summary"]["complex"]["peak_success_rps"] for r in all_runs]
    ax.plot(x, ts_v, marker="o", linewidth=2.2, color=C_TS, label="Next.js TS")
    ax.plot(x, go_v, marker="s", linewidth=2.2, color=C_GO, label="Next.js Go")
    ax.set_xticks(x)
    ax.set_xticklabels(run_labels, fontsize=8.5)
    ax.set_ylabel("Peak RPS")
    ax.set_title("Complex API (Image Conv) Peak RPS Across Runs")
    ax.legend()

    # Panel 2: Medium Peak RPS across runs
    ax = axes[0, 1]
    ts_v = [r["load"]["ts"]["summary"]["medium"]["peak_success_rps"] for r in all_runs]
    go_v = [r["load"]["go"]["summary"]["medium"]["peak_success_rps"] for r in all_runs]
    ax.plot(x, ts_v, marker="o", linewidth=2.2, color=C_TS, label="Next.js TS")
    ax.plot(x, go_v, marker="s", linewidth=2.2, color=C_GO, label="Next.js Go")
    ax.set_xticks(x)
    ax.set_xticklabels(run_labels, fontsize=8.5)
    ax.set_ylabel("Peak RPS")
    ax.set_title("Medium API Peak RPS Across Runs")
    ax.legend()

    # Panel 3: Simple Peak RPS across runs
    ax = axes[1, 0]
    ts_v = [r["load"]["ts"]["summary"]["simple"]["peak_success_rps"] for r in all_runs]
    go_v = [r["load"]["go"]["summary"]["simple"]["peak_success_rps"] for r in all_runs]
    ax.plot(x, ts_v, marker="o", linewidth=2.2, color=C_TS, label="Next.js TS")
    ax.plot(x, go_v, marker="s", linewidth=2.2, color=C_GO, label="Next.js Go")
    ax.set_xticks(x)
    ax.set_xticklabels(run_labels, fontsize=8.5)
    ax.set_ylabel("Peak RPS")
    ax.set_title("Simple API Peak RPS Across Runs")
    ax.legend()

    # Panel 4: Complex Full-Load Peak RAM across runs
    ax = axes[1, 1]
    ts_v = [r["load"]["ts"]["full_load"]["complex"]["resources"]["ram_mib"]["max"] for r in all_runs]
    go_v = [r["load"]["go"]["full_load"]["complex"]["resources"]["ram_mib"]["max"] for r in all_runs]
    ax.plot(x, ts_v, marker="o", linewidth=2.2, color=C_TS, label="Next.js TS")
    ax.plot(x, go_v, marker="s", linewidth=2.2, color=C_GO, label="Next.js Go")
    ax.set_xticks(x)
    ax.set_xticklabels(run_labels, fontsize=8.5)
    ax.set_ylabel("Peak RAM (MiB)")
    ax.set_title("Complex Full-Load Peak RAM Across Runs")
    ax.legend()

    plt.tight_layout(rect=[0, 0, 1, 0.93])
    plt.savefig(out_path, dpi=160)
    plt.close(fig)


def write_run_summary_md(data: dict):
    run_dir = data["run_dir"]
    meta = data["metadata"]
    sb = data["sizes_and_boot"]
    idle = data["idle"]
    load = data["load"]

    lines = [
        f"# Next.js {meta['versions']['next']} Go vs TS Benchmark Report",
        "",
        f"- **Run ID:** `{meta['run_id']}`",
        f"- **Timestamp:** `{meta['timestamp_iso']}`",
        f"- **Kubernetes Runtime:** `kiac` ({meta['versions']['kiac']}) on Apple Silicon ({meta['host']['cpus']} cores, {meta['host']['total_ram_gb']} GB RAM)",
        f"- **Pod Resource Limits (Guaranteed QoS):** CPU = `{meta['pod_limits']['cpu']}`, RAM = `{meta['pod_limits']['memory']}`",
        f"- **Versions:** Next.js `{meta['versions']['next']}`, Node `{meta['versions']['node']}`, `{meta['versions']['go']}`",
        "",
        "## 1. Binary Size, Image Size & Cold Boot Time",
        "",
        "| Metric | Next.js TS | Next.js Go | Delta (Go vs TS) |",
        "| --- | ---: | ---: | ---: |",
        f"| OCI Image Size | {sb['ts']['oci_image_bytes']/1e6:.2f} MB | {sb['go']['oci_image_bytes']/1e6:.2f} MB | {(sb['go']['oci_image_bytes']-sb['ts']['oci_image_bytes'])/1e6:+.2f} MB |",
        f"| Unpacked `/app` Size | {sb['ts']['app_unpacked_bytes']/1e6:.2f} MB | {sb['go']['app_unpacked_bytes']/1e6:.2f} MB | {(sb['go']['app_unpacked_bytes']-sb['ts']['app_unpacked_bytes'])/1e6:+.2f} MB |",
        f"| Standalone Bundle Size | {sb['ts']['standalone_bundle_bytes']/1e6:.2f} MB | {sb['go']['standalone_bundle_bytes']/1e6:.2f} MB | {(sb['go']['standalone_bundle_bytes']-sb['ts']['standalone_bundle_bytes'])/1e6:+.2f} MB |",
        f"| Compiled Go Route Binary (`go-routes-*`) | N/A (0 MB) | {sb['go']['go_binary_bytes']/1e6:.2f} MB | +{sb['go']['go_binary_bytes']/1e6:.2f} MB |",
        f"| Compiled API Artifacts Total | {sb['ts']['api_artifact_bytes']/1e6:.2f} MB | {sb['go']['api_artifact_bytes']/1e6:.2f} MB | {(sb['go']['api_artifact_bytes']-sb['ts']['api_artifact_bytes'])/1e6:+.2f} MB |",
        f"| App Cold-Start (Health 200) | {sb['ts']['app_cold_start_health_avg_ms']:.1f} ms | {sb['go']['app_cold_start_health_avg_ms']:.1f} ms | {sb['go']['app_cold_start_health_avg_ms']-sb['ts']['app_cold_start_health_avg_ms']:+.1f} ms |",
        f"| App Cold-Start (First API 200) | {sb['ts']['app_cold_start_first_api_avg_ms']:.1f} ms | {sb['go']['app_cold_start_first_api_avg_ms']:.1f} ms | {sb['go']['app_cold_start_first_api_avg_ms']-sb['ts']['app_cold_start_first_api_avg_ms']:+.1f} ms |",
        f"| K8s Pod Recreate -> Ready | {sb['ts']['k8s_pod_ready_avg_ms']:.0f} ms | {sb['go']['k8s_pod_ready_avg_ms']:.0f} ms | {sb['go']['k8s_pod_ready_avg_ms']-sb['ts']['k8s_pod_ready_avg_ms']:+.0f} ms |",
        f"| K8s Pod Recreate -> LB HTTP 200 | {sb['ts']['k8s_lb_first_response_avg_ms']:.0f} ms | {sb['go']['k8s_lb_first_response_avg_ms']:.0f} ms | {sb['go']['k8s_lb_first_response_avg_ms']-sb['ts']['k8s_lb_first_response_avg_ms']:+.0f} ms |",
        "",
        "![Sizes and Boot Time](charts/01_sizes_and_boot.png)",
        "",
        "## 2. Throughput, Latency & Concurrency Limits",
        "",
        "| Complexity Tier | TS Peak RPS | Go Peak RPS | Go/TS Ratio | TS Max SLO Concurrency | Go Max SLO Concurrency | TS Zero-Err Concurrency | Go Zero-Err Concurrency |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for tier in ["simple", "medium", "complex"]:
        ts_s = load["ts"]["summary"][tier]
        go_s = load["go"]["summary"][tier]
        ratio = (go_s["peak_success_rps"] / ts_s["peak_success_rps"]) if ts_s["peak_success_rps"] > 0 else 0
        lines.append(
            f"| **{tier.capitalize()}** (SLO p95 <= {ts_s['slo_p95_ms']}ms) | "
            f"{ts_s['peak_success_rps']:.1f} | {go_s['peak_success_rps']:.1f} | **{ratio:.2f}x** | "
            f"{ts_s['max_slo_concurrency']} | {go_s['max_slo_concurrency']} | "
            f"{ts_s['max_zero_error_concurrency']} | {go_s['max_zero_error_concurrency']} |"
        )

    lines += [
        "",
        "![Throughput vs Concurrency](charts/02_throughput_concurrency.png)",
        "",
        "![Latency vs Concurrency](charts/03_latency_comparison.png)",
        "",
        "![Concurrency Limits](charts/05_concurrency_limit_and_errors.png)",
        "",
        "## 3. CPU & RAM Usage: Idle vs Sustained Full Load",
        "",
        "| State / Workload | TS CPU Avg (mCPU) | Go CPU Avg (mCPU) | TS RAM Avg/Peak (MiB) | Go RAM Avg/Peak (MiB) | TS Full-Load RPS | Go Full-Load RPS |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        f"| **Idle** ({idle['duration_sec']}s) | {idle['ts']['cpu_millicores']['avg']:.1f} | {idle['go']['cpu_millicores']['avg']:.1f} | {idle['ts']['ram_mib']['avg']:.1f} / {idle['ts']['ram_mib']['max']:.1f} | {idle['go']['ram_mib']['avg']:.1f} / {idle['go']['ram_mib']['max']:.1f} | — | — |",
    ]

    for tier in ["simple", "medium", "complex"]:
        ts_fl = load["ts"]["full_load"][tier]
        go_fl = load["go"]["full_load"][tier]
        lines.append(
            f"| **Full Load: {tier.capitalize()}** (C={ts_fl['concurrency']}) | "
            f"{ts_fl['resources']['cpu_millicores']['avg']:.1f} | {go_fl['resources']['cpu_millicores']['avg']:.1f} | "
            f"{ts_fl['resources']['ram_mib']['avg']:.1f} / {ts_fl['resources']['ram_mib']['max']:.1f} | "
            f"{go_fl['resources']['ram_mib']['avg']:.1f} / {go_fl['resources']['ram_mib']['max']:.1f} | "
            f"{ts_fl['load']['success_rps']:.1f} | {go_fl['load']['success_rps']:.1f} |"
        )

    lines += [
        "",
        "![Idle vs Full Load CPU & RAM](charts/04_cpu_ram_idle_vs_load.png)",
        "",
    ]

    (run_dir / "summary.md").write_text("\n".join(lines) + "\n")


def write_all_runs_summary_md(benchmark_dir: Path, all_runs: list[dict]):
    lines = [
        "# Multi-Run Benchmark Summary (Next.js Go vs TS on kiac)",
        "",
        f"Total archived runs: **{len(all_runs)}**",
        "",
        "| # | Run ID | Pod Limits | Simple Peak RPS (TS / Go) | Medium Peak RPS (TS / Go) | Complex Peak RPS (TS / Go) | Complex Speedup | Idle RAM MiB (TS / Go) | Full-Load Complex Peak RAM MiB (TS / Go) |",
        "| ---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for i, r in enumerate(all_runs, 1):
        m = r["metadata"]
        l = r["load"]
        id_m = r["idle"]
        ts_c = l["ts"]["summary"]["complex"]["peak_success_rps"]
        go_c = l["go"]["summary"]["complex"]["peak_success_rps"]
        sp = (go_c / ts_c) if ts_c > 0 else 0
        lines.append(
            f"| {i} | [`{m['run_id']}`](runs/{m['run_id']}/summary.md) | "
            f"{m['pod_limits']['cpu']} / {m['pod_limits']['memory']} | "
            f"{l['ts']['summary']['simple']['peak_success_rps']:.1f} / {l['go']['summary']['simple']['peak_success_rps']:.1f} | "
            f"{l['ts']['summary']['medium']['peak_success_rps']:.1f} / {l['go']['summary']['medium']['peak_success_rps']:.1f} | "
            f"{ts_c:.1f} / {go_c:.1f} | **{sp:.2f}x** | "
            f"{id_m['ts']['ram_mib']['avg']:.1f} / {id_m['go']['ram_mib']['avg']:.1f} | "
            f"{l['ts']['full_load']['complex']['resources']['ram_mib']['max']:.1f} / {l['go']['full_load']['complex']['resources']['ram_mib']['max']:.1f} |"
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
    charts_dir = target_run / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    plot_sizes_and_boot(data, charts_dir / "01_sizes_and_boot.png")
    plot_throughput_concurrency(data, charts_dir / "02_throughput_concurrency.png")
    plot_latency_comparison(data, charts_dir / "03_latency_comparison.png")
    plot_cpu_ram_idle_vs_load(data, charts_dir / "04_cpu_ram_idle_vs_load.png")
    plot_concurrency_limits(data, charts_dir / "05_concurrency_limit_and_errors.png")
    write_run_summary_md(data)

    # Multi-run aggregation across all completed runs in benchmark/runs/
    completed_runs = []
    if runs_dir.exists():
        for d in sorted(runs_dir.iterdir()):
            if d.is_dir() and (d / "load_results.json").exists() and (d / "sizes_and_boot.json").exists():
                completed_runs.append(load_run(d))

    if completed_runs:
        plot_multi_run_trend(completed_runs, benchmark_dir / "multi_run_comparison.png")
        plot_multi_run_trend(completed_runs, charts_dir / "06_multi_run_comparison.png")
        write_all_runs_summary_md(benchmark_dir, completed_runs)

    print(f"Charts and summary written to {target_run}")
    print(f"Multi-run summary ({len(completed_runs)} runs) written to {benchmark_dir / 'summary_all_runs.md'}")


if __name__ == "__main__":
    main()
