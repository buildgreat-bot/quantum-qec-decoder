"""Publication-grade figure generator for qldpc-rs.

Supports deterministic regeneration from saved JSON/CSV results (`--from-results <dir>`)
as well as a fast CI dry-run smoke mode (`--no-save`).
Saves 300-DPI PNG and vector PDF figures using a crisp black-line and blue-fill theme.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import numpy as np

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Clean two-color publication theme: black lines/borders + blue fills
THEME = {
    "black": "#000000",
    "ink": "#111827",
    "navy": "#08306B",
    "blue": "#0072B2",
    "mid_blue": "#3B82F6",
    "sky_blue": "#7FBCE6",
    "pale_blue": "#DBEAFE",
    "grid": "#D0D7DE",
}


def apply_academic_style() -> None:
    """Configure plain academic matplotlib styling (white background, crisp axes)."""
    plt.rcParams.update(
        {
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
            "font.family": "sans-serif",
            "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
            "font.size": 10,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 10.5,
            "axes.edgecolor": "#1f2328",
            "axes.linewidth": 1.0,
            "xtick.color": "#1f2328",
            "ytick.color": "#1f2328",
            "grid.color": "#d0d7de",
            "grid.linestyle": "--",
            "grid.linewidth": 0.6,
            "grid.alpha": 0.7,
            "legend.frameon": True,
            "legend.facecolor": "white",
            "legend.edgecolor": "#d0d7de",
            "legend.fontsize": 8.8,
        }
    )


def format_footer(manifest: dict[str, Any], extra: str = "", two_line: bool = False) -> str:
    """Build a compact metadata footer string from the benchmark manifest."""
    circ = manifest.get("circuits", {})
    dec = manifest.get("decoder", {})
    hw = manifest.get("hardware", {})
    git_sha = manifest.get("git", {}).get("short_sha", "unknown")
    mode = manifest.get("mode", "unknown")
    cpu = hw.get("cpu_model", "unknown")
    if len(cpu) > 36:
        cpu = cpu[:33] + "..."
    line1_parts = [
        f"{circ.get('code_params', '[[18,4,4]]')} ({circ.get('noise_model', 'SI1000')}, R={circ.get('rounds', 5)})",
        f"BP(max={dec.get('benchmark_max_bp_iters', 25)}, alpha={dec.get('bp_alpha', 0.625)})+OSD-0",
    ]
    if extra:
        line1_parts.insert(1, extra)
    line2_parts = [
        f"{cpu} ({hw.get('logical_cores', '?')}T)",
        f"mode={mode} | git={git_sha}",
    ]
    if two_line:
        return "  |  ".join(line1_parts) + "\n" + "  |  ".join(line2_parts)
    return "  |  ".join(line1_parts + line2_parts)


def configure_log_p_axis(ax: plt.Axes) -> None:
    """Set clean non-overlapping x-ticks for log-scale physical noise p."""
    ax.set_xscale("log")
    ticks = [0.0005, 0.001, 0.002, 0.003, 0.005, 0.008]
    ax.xaxis.set_major_locator(mticker.FixedLocator(ticks))
    ax.xaxis.set_major_formatter(mticker.FixedFormatter(["5e-4", "1e-3", "2e-3", "3e-3", "5e-3", "8e-3"]))
    ax.xaxis.set_minor_locator(mticker.NullLocator())
    ax.xaxis.set_minor_formatter(mticker.NullFormatter())


def save_figure(fig: plt.Figure, out_dir: str, stem: str, footer: str, no_save: bool) -> None:
    """Attach metadata footer and save 300-DPI PNG + vector PDF (unless --no-save)."""
    is_multiline = "\n" in footer
    fig.text(0.5, 0.010, footer, ha="center", va="bottom", fontsize=7.4, color="#4d4d4d")
    bottom_pad = 0.075 if is_multiline else 0.045
    fig.tight_layout(rect=(0.0, bottom_pad, 1.0, 1.0))
    if not no_save:
        os.makedirs(out_dir, exist_ok=True)
        png_path = os.path.join(out_dir, f"{stem}.png")
        pdf_path = os.path.join(out_dir, f"{stem}.pdf")
        fig.savefig(png_path, dpi=300, facecolor="white")
        fig.savefig(pdf_path, facecolor="white")
        print(f"  [+] Saved: {png_path} & {pdf_path}")
    plt.close(fig)


def _load_json(path: str) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_csv(path: str) -> list[dict[str, str]]:
    with open(path, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def plot_ler_vs_noise(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 1: Log-log LER_round (X, Z) and BLER vs p with 95% Wilson CIs."""
    rows = _load_json(os.path.join(results_dir, "noise_sweep.json"))["rows"]

    def _series(basis: str, solver: str) -> list[dict[str, Any]]:
        return sorted([r for r in rows if r["basis"] == basis and r["solver"] == solver], key=lambda x: x["p"])

    qx = _series("X", "qldpc_rs")
    qz = _series("Z", "qldpc_rs")
    lx_b0 = _series("X", "ldpc_osd0")
    lx_cs = _series("X", "ldpc_osd_cs10")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    # Panel (a): Per-round bit LER_round (black lines, distinct styles, blue Wilson CI band)
    for label, ser, marker, ls, mfc in (
        ("qldpc-rs X (BP+OSD-0)", qx, "o", "-", THEME["blue"]),
        ("qldpc-rs Z (BP+OSD-0)", qz, "s", "--", THEME["sky_blue"]),
    ):
        if not ser:
            continue
        p = np.array([r["p"] for r in ser])
        y = np.array([r["ler_round"] for r in ser])
        lo = np.array([r["ler_round_ci_lo"] for r in ser])
        hi = np.array([r["ler_round_ci_hi"] for r in ser])
        yerr_lo = np.maximum(0.0, y - lo)
        yerr_hi = np.maximum(0.0, hi - y)
        ax1.fill_between(p, np.maximum(lo, 1e-6), np.maximum(hi, 1e-6), color=mfc, alpha=0.18, linewidth=0)
        ax1.errorbar(
            p,
            y,
            yerr=[yerr_lo, yerr_hi],
            fmt=marker + ls,
            color=THEME["black"],
            markerfacecolor=mfc,
            markeredgecolor=THEME["black"],
            linewidth=1.9,
            markersize=5.6,
            capsize=3,
            label=label,
        )

    if lx_b0:
        pos = [r for r in lx_b0 if r["ler_round"] > 0]
        if pos:
            ax1.plot(
                [r["p"] for r in pos],
                [r["ler_round"] for r in pos],
                "^:",
                color=THEME["black"],
                markerfacecolor="white",
                markeredgecolor=THEME["black"],
                linewidth=1.5,
                markersize=5.6,
                label="C++ ldpc X (OSD-0)",
            )
    if lx_cs:
        pos = [r for r in lx_cs if r["ler_round"] > 0]
        if pos:
            ax1.plot(
                [r["p"] for r in pos],
                [r["ler_round"] for r in pos],
                "D-.",
                color=THEME["black"],
                markerfacecolor=THEME["navy"],
                markeredgecolor=THEME["black"],
                linewidth=1.6,
                markersize=5.0,
                label="C++ ldpc X (OSD-CS-10)",
            )

    if qx:
        p_b = np.array([r["p"] for r in qx])
        y_b = np.array([r["base_ler_round"] for r in qx])
        ax1.plot(
            p_b,
            y_b,
            "x:",
            color=THEME["black"],
            linewidth=1.5,
            markersize=6.0,
            label="All-Zeros Baseline (X)",
        )

    ax1.axvline(0.002, color=THEME["black"], linestyle=":", linewidth=1.0, alpha=0.6, label="Nominal p = 0.002")
    configure_log_p_axis(ax1)
    ax1.set_yscale("log")
    ax1.set_xlabel("Physical Error Probability p (SI1000)")
    ax1.set_ylabel("Per-Round Bit Error Rate LER_round")
    ax1.set_title("(a) Per-Round Bit LER vs. Physical Noise p")
    ax1.grid(True, which="both")
    ax1.legend(loc="lower right", fontsize=8.0)

    # Panel (b): 5-round Block Error Rate (BLER)
    for label, ser, marker, ls, mfc in (
        ("qldpc-rs X (BP+OSD-0)", qx, "o", "-", THEME["blue"]),
        ("qldpc-rs Z (BP+OSD-0)", qz, "s", "--", THEME["sky_blue"]),
    ):
        if not ser:
            continue
        p = np.array([r["p"] for r in ser])
        y = np.array([r["bler"] for r in ser])
        lo = np.array([r["bler_ci_lo"] for r in ser])
        hi = np.array([r["bler_ci_hi"] for r in ser])
        yerr_lo = np.maximum(0.0, y - lo)
        yerr_hi = np.maximum(0.0, hi - y)
        ax2.fill_between(p, np.maximum(lo, 1e-6), np.maximum(hi, 1e-6), color=mfc, alpha=0.18, linewidth=0)
        ax2.errorbar(
            p,
            y,
            yerr=[yerr_lo, yerr_hi],
            fmt=marker + ls,
            color=THEME["black"],
            markerfacecolor=mfc,
            markeredgecolor=THEME["black"],
            linewidth=1.9,
            markersize=5.6,
            capsize=3,
            label=label,
        )

    if lx_cs:
        pos = [r for r in lx_cs if r["bler"] > 0]
        if pos:
            ax2.plot(
                [r["p"] for r in pos],
                [r["bler"] for r in pos],
                "D-.",
                color=THEME["black"],
                markerfacecolor=THEME["navy"],
                markeredgecolor=THEME["black"],
                linewidth=1.6,
                markersize=5.0,
                label="C++ ldpc X (OSD-CS-10)",
            )

    if qx:
        p_b = np.array([r["p"] for r in qx])
        y_b = np.array([r["base_bler"] for r in qx])
        ax2.plot(
            p_b,
            y_b,
            "x:",
            color=THEME["black"],
            linewidth=1.5,
            markersize=6.0,
            label="All-Zeros Baseline (X)",
        )

    ax2.axvline(0.002, color=THEME["black"], linestyle=":", linewidth=1.0, alpha=0.6)
    configure_log_p_axis(ax2)
    ax2.set_yscale("log")
    ax2.set_xlabel("Physical Error Probability p (SI1000)")
    ax2.set_ylabel("5-Round Block Error Rate (BLER)")
    ax2.set_title("(b) 5-Round Block Error Rate vs. Physical Noise p")
    ax2.grid(True, which="both")
    ax2.legend(loc="lower right", fontsize=8.0)

    shots_range = f"adaptive {min(r['shots'] for r in qx)}-{max(r['shots'] for r in qx)} shots/pt" if qx else ""
    footer = format_footer(manifest, extra=f"95% Wilson CIs | {shots_range}")
    save_figure(fig, out_dir, "ler_vs_noise", footer, no_save)

    # Also update ler_benchmark.png from exact p=0.002 rows
    p002_x = [r for r in qx if abs(r["p"] - 0.002) < 1e-9]
    p002_z = [r for r in qz if abs(r["p"] - 0.002) < 1e-9]
    if p002_x and p002_z:
        rx, rz = p002_x[0], p002_z[0]
        base_ler = 0.5 * (rx["base_ler"] + rz["base_ler"])
        dec_ler = 0.5 * (rx["ler"] + rz["ler"])
        base_bler = 0.5 * (rx["base_bler"] + rz["base_bler"])
        dec_bler = 0.5 * (rx["bler"] + rz["bler"])
        red_ler = (base_ler - dec_ler) / base_ler * 100.0
        red_bler = (base_bler - dec_bler) / base_bler * 100.0

        fig_b, ax_b = plt.subplots(figsize=(8.6, 5.1), dpi=300)
        labels = ["All-Zeros\n(Bit LER)", "qldpc-rs\n(Bit LER)", "All-Zeros\n(Block BLER)", "qldpc-rs\n(Block BLER)"]
        vals = [base_ler, dec_ler, base_bler, dec_bler]
        cols = [THEME["pale_blue"], THEME["blue"], THEME["sky_blue"], THEME["navy"]]
        bars = ax_b.bar(labels, vals, color=cols, width=0.5, edgecolor=THEME["black"], linewidth=1.1)
        for bar, val in zip(bars, vals):
            ax_b.text(
                bar.get_x() + bar.get_width() / 2.0,
                bar.get_height() + 0.015,
                f"{val * 100:.2f}%",
                ha="center",
                va="bottom",
                fontweight="bold",
                color=THEME["black"],
                fontsize=10,
            )
        ax_b.annotate(
            f"-{red_ler:.1f}% Bit Error",
            xy=(1, dec_ler + 0.058),
            xytext=(0.55, max(dec_ler + 0.16, 0.22)),
            arrowprops=dict(arrowstyle="->", color=THEME["black"], lw=1.5),
            fontweight="bold",
            color=THEME["black"],
            bbox=dict(boxstyle="round,pad=0.25", facecolor=THEME["pale_blue"], edgecolor=THEME["black"]),
        )
        ax_b.annotate(
            f"-{red_bler:.1f}% Block Error",
            xy=(3, dec_bler + 0.058),
            xytext=(2.35, max(dec_bler + 0.20, 0.38)),
            arrowprops=dict(arrowstyle="->", color=THEME["black"], lw=1.5),
            fontweight="bold",
            color=THEME["black"],
            bbox=dict(boxstyle="round,pad=0.25", facecolor=THEME["pale_blue"], edgecolor=THEME["black"]),
        )
        ax_b.set_ylim(0, max(vals) * 1.24)
        ax_b.set_ylabel("Error Rate (Lower is Better)")
        ax_b.set_title("X+Z Mean Logical Error Rates at Nominal SI1000 Noise (p = 0.002)")
        ax_b.grid(axis="y")
        footer_b = format_footer(manifest, extra=f"X={rx['shots']}, Z={rz['shots']} shots", two_line=True)
        save_figure(fig_b, out_dir, "ler_benchmark", footer_b, no_save)


def plot_latency_cdf(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 2: Empirical CDF + histogram of 1-thread streaming latency per tier."""
    tel = _load_json(os.path.join(results_dir, "latency_telemetry.json"))
    npz = np.load(os.path.join(results_dir, "latency_samples.npz"))

    lat_us = npz["X_lat_ns"].astype(np.float64) / 1000.0
    tier = npz["X_tier"]
    x_ov = tel["bases"]["X"]["overall_streaming"]
    shots = tel["shots_per_basis"]

    fig, (ax_cdf, ax_hist) = plt.subplots(2, 1, figsize=(9.6, 6.8), dpi=300, sharex=True, gridspec_kw={"height_ratios": [1.3, 1.0]})

    tier_defs = (
        (0, "Tier 1: Zero-syndrome bypass", THEME["pale_blue"], "-."),
        (1, "Tier 2: BP early exit", THEME["sky_blue"], "--"),
        (2, "Tier 3: OSD-0 fallback", THEME["blue"], ":"),
    )

    # Overall eCDF
    sorted_all = np.sort(np.maximum(lat_us, 0.05))
    ecdf_all = np.arange(1, len(sorted_all) + 1) / len(sorted_all)
    ax_cdf.plot(sorted_all, ecdf_all, color=THEME["black"], linewidth=2.3, label="All shots (1-thread streaming)")

    # Per-tier conditional eCDFs (black lines distinguished by dash pattern)
    for t_id, t_label, t_fill, t_ls in tier_defs:
        vals = np.sort(np.maximum(lat_us[tier == t_id], 0.05))
        if vals.size == 0:
            continue
        frac = vals.size / len(lat_us)
        ax_cdf.plot(vals, np.arange(1, vals.size + 1) / vals.size, color=THEME["black"], linestyle=t_ls, linewidth=1.6, label=f"{t_label} ({frac:.1%})")

    # Percentile reference markers placed cleanly with leader lines (no overlap)
    marker_specs = (
        ("p50", "p50_us", 0.50, (-72, -4)),
        ("p95", "p95_us", 0.95, (-95, -24)),
        ("p99", "p99_us", 0.99, (-95, -4)),
        ("p99.9", "p99_9_us", 0.999, (10, -2)),
        ("max", "max_us", 1.0, (10, -14)),
    )
    for p_name, p_key, y_pos, ofs in marker_specs:
        vx = x_ov[p_key]
        ax_cdf.plot(vx, y_pos, "o", color=THEME["black"], markerfacecolor=THEME["blue"], markersize=5.0, zorder=5)
        ax_cdf.annotate(
            f"{p_name}: {vx:.0f} µs",
            xy=(vx, y_pos),
            xytext=ofs,
            textcoords="offset points",
            arrowprops=dict(arrowstyle="-", color=THEME["black"], lw=0.7),
            fontsize=7.8,
            color=THEME["black"],
            bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none", alpha=0.88),
        )

    ax_cdf.axvline(1.0, color=THEME["black"], linestyle=(0, (2, 2)), linewidth=1.1, alpha=0.65, label="T_round ≈ 1 µs (SC cycle scale)")
    ax_cdf.set_xscale("log")
    ax_cdf.set_xlim(0.03, max(lat_us.max() * 4.5, 1.5e4))
    ax_cdf.set_ylim(0, 1.06)
    ax_cdf.set_ylabel("Empirical CDF")
    ax_cdf.set_title("Single-Shot Streaming Core Latency Distribution (X-circuit, p = 0.002)")
    ax_cdf.grid(True, which="both")
    ax_cdf.legend(loc="center left", fontsize=8.0)

    # Bottom histogram on log-spaced bins (blue fills + black borders)
    bins = np.logspace(np.log10(0.04), np.log10(max(lat_us.max() * 1.3, 6000.0)), 45)
    for t_id, t_label, t_fill, _ in tier_defs:
        vals = np.maximum(lat_us[tier == t_id], 0.05)
        if vals.size:
            ax_hist.hist(vals, bins=bins, alpha=0.85, color=t_fill, label=t_label, edgecolor=THEME["black"], linewidth=0.55)
    ax_hist.axvline(1.0, color=THEME["black"], linestyle=(0, (2, 2)), linewidth=1.1, alpha=0.65)
    ax_hist.legend(loc="upper left", fontsize=8.0)
    ax_hist.set_xscale("log")
    ax_hist.set_xlabel("Per-Shot Latency (µs, log scale; 1-thread Rust streaming core)")
    ax_hist.set_ylabel("Shot Count")
    ax_hist.grid(True, which="both")

    footer = format_footer(
        manifest,
        extra=f"{shots} shots | Py single-shot={tel['bases']['X']['python_single_shot_call_us']:.0f} us | Batch={tel['bases']['X']['multicore_amortized_us']:.0f} us/shot",
        two_line=True,
    )
    save_figure(fig, out_dir, "latency_cdf", footer, no_save)


def plot_tier_breakdown(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 3: Two-panel tier breakdown & conditional OSD-0 latency vs p."""
    rows = _load_json(os.path.join(results_dir, "trapping_sets.json"))["rows"]
    rx = sorted([r for r in rows if r["basis"] == "X"], key=lambda x: x["p"])
    rz = sorted([r for r in rows if r["basis"] == "Z"], key=lambda x: x["p"])
    if not rx:
        return

    p_vals = np.array([r["p"] for r in rx])
    f0 = np.array([r["frac_zero_syndrome"] for r in rx]) * 100.0
    f1 = np.array([r["frac_bp_converged"] for r in rx]) * 100.0
    f2 = np.array([r["frac_osd0_fallback"] for r in rx]) * 100.0

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    ax1.stackplot(
        p_vals,
        f0,
        f1,
        f2,
        labels=["Tier 1: Zero syndrome", "Tier 2: BP early exit", "Tier 3: OSD-0 fallback"],
        colors=[THEME["pale_blue"], THEME["sky_blue"], THEME["blue"]],
        edgecolor=THEME["black"],
        linewidth=0.6,
        alpha=0.92,
    )
    if rz:
        p_z = np.array([r["p"] for r in rz])
        f0_z = np.array([r["frac_zero_syndrome"] for r in rz]) * 100.0
        f1_z = np.array([r["frac_bp_converged"] for r in rz]) * 100.0
        ax1.plot(p_z, f0_z + f1_z, "k--", linewidth=1.6, label="Z-circuit BP+Zero boundary")

    configure_log_p_axis(ax1)
    ax1.set_ylim(0, 100)
    ax1.set_xlabel("Physical Error Probability p (SI1000)")
    ax1.set_ylabel("Fraction of Shots (%)")
    ax1.set_title("(a) Exit-Tier Breakdown vs. Noise p (X-circuit)")
    ax1.grid(True, which="both")
    ax1.legend(loc="lower left", fontsize=8.0)

    # Panel (b): Mean BP iterations (converged) + conditional OSD-0 latency (black lines, blue markers)
    it_x = [r["mean_bp_iters_converged"] for r in rx]
    it_z = [r["mean_bp_iters_converged"] for r in rz]
    osd_p50_x = [r["osd0_cond_p50_us"] for r in rx]
    osd_p50_z = [r["osd0_cond_p50_us"] for r in rz]

    l1 = ax2.plot(p_vals, it_x, "o-", color=THEME["black"], markerfacecolor=THEME["blue"], markeredgecolor=THEME["black"], linewidth=1.9, label="Mean BP iters (X, conv.)")
    if rz:
        l2 = ax2.plot([r["p"] for r in rz], it_z, "s--", color=THEME["black"], markerfacecolor=THEME["sky_blue"], markeredgecolor=THEME["black"], linewidth=1.6, label="Mean BP iters (Z, conv.)")
    else:
        l2 = []
    configure_log_p_axis(ax2)
    ax2.set_xlabel("Physical Error Probability p (SI1000)")
    ax2.set_ylabel("Mean BP Iterations (Converged Shots)", color=THEME["black"])
    ax2.tick_params(axis="y", labelcolor=THEME["black"])
    ax2.grid(True, which="both")

    ax2_r = ax2.twinx()
    l3 = ax2_r.plot(p_vals, osd_p50_x, "^-.", color=THEME["black"], markerfacecolor=THEME["navy"], markeredgecolor=THEME["black"], linewidth=1.8, label="Cond. OSD-0 p50 latency (X, µs)")
    if rz:
        l4 = ax2_r.plot([r["p"] for r in rz], osd_p50_z, "v:", color=THEME["black"], markerfacecolor="white", markeredgecolor=THEME["black"], linewidth=1.5, label="Cond. OSD-0 p50 latency (Z, µs)")
    else:
        l4 = []
    ax2_r.set_ylabel("Conditional OSD-0 p50 Latency (µs)", color=THEME["black"])
    ax2_r.tick_params(axis="y", labelcolor=THEME["black"])
    ax2_r.set_ylim(0, max(max(osd_p50_x), max(osd_p50_z) if osd_p50_z else 0) * 1.35 + 100)

    lines = l1 + l2 + l3 + l4
    ax2.legend(lines, [ln.get_label() for ln in lines], loc="upper left", fontsize=7.6)
    ax2.set_title("(b) BP Iterations & Conditional OSD-0 Latency vs. p")

    footer = format_footer(manifest, extra=f"{rx[0]['shots']} shots/pt")
    save_figure(fig, out_dir, "tier_breakdown_vs_p", footer, no_save)


def plot_pareto_max_iters(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 4: Speed-vs-accuracy Pareto sweep across max_iters at p=0.002."""
    rows = _load_json(os.path.join(results_dir, "pareto_max_iters.json"))["rows"]
    rx = sorted([r for r in rows if r["basis"] == "X"], key=lambda x: x["max_bp_iters"])
    rz = sorted([r for r in rows if r["basis"] == "Z"], key=lambda x: x["max_bp_iters"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    for ser, label, ls, marker, mfc in (
        (rx, "X-circuit", "-", "o", THEME["blue"]),
        (rz, "Z-circuit", "--", "s", THEME["sky_blue"]),
    ):
        if not ser:
            continue
        x_mean = [r["mean_us"] for r in ser]
        x_p99 = [r["p99_us"] for r in ser]
        y_ler = [r["ler"] for r in ser]
        ax1.plot(x_mean, y_ler, marker + ls, color=THEME["black"], markerfacecolor=mfc, markeredgecolor=THEME["black"], linewidth=1.8, markersize=6, label=label)
        ax2.plot(x_p99, y_ler, marker + ls, color=THEME["black"], markerfacecolor=mfc, markeredgecolor=THEME["black"], linewidth=1.8, markersize=6, label=label)

        for r in ser:
            lbl = f"{r['max_bp_iters']}"
            dy = 5 if r["basis"] == "X" else -11
            ax1.annotate(lbl, (r["mean_us"], r["ler"]), xytext=(4, dy), textcoords="offset points", fontsize=7.6, color=THEME["black"])
            ax2.annotate(lbl, (r["p99_us"], r["ler"]), xytext=(4, dy), textcoords="offset points", fontsize=7.6, color=THEME["black"])

    ax1.set_xlabel("Mean Single-Shot Streaming Latency (µs)")
    ax1.set_ylabel("Per-Observable Bit LER (p = 0.002)")
    ax1.set_title("(a) LER vs. Mean Latency (labeled by max_iters)")
    ax1.set_xlim(right=max(r["mean_us"] for r in rx) * 1.12 if rx else None)
    ax1.grid(True)
    ax1.legend(loc="lower right")

    ax2.set_xlabel("p99 Single-Shot Streaming Latency (µs)")
    ax2.set_ylabel("Per-Observable Bit LER (p = 0.002)")
    ax2.set_title("(b) LER vs. p99 Latency (odd vs. even BP oscillation)")
    ax2.set_xlim(right=max(r["p99_us"] for r in rx) * 1.12 if rx else None)
    ax2.grid(True)
    ax2.legend(loc="lower right")

    shots = rx[0]["shots"] if rx else "?"
    footer = format_footer(manifest, extra=f"p=0.002, {shots} shots/pt | Labels = max_bp_iters")
    save_figure(fig, out_dir, "pareto_max_iters", footer, no_save)


def plot_thread_scaling(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 5: Multi-core Rayon throughput (shots/s + rounds/s) and parallel speedup."""
    data = _load_json(os.path.join(results_dir, "thread_scaling.json"))
    rows = data["rows"]
    batch_size = data["batch_size"]
    rounds = manifest.get("circuits", {}).get("rounds", 5)

    threads = np.array([r["threads"] for r in rows])
    tps = np.array([r["shots_per_s"] for r in rows])
    rps = np.array([r["rounds_per_s"] for r in rows])
    speedup = np.array([r["speedup"] for r in rows])
    ideal_tps = tps[0] * threads

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    ax1.fill_between(threads, 0, tps, color=THEME["pale_blue"], alpha=0.55)
    ax1.plot(threads, ideal_tps, "--", color=THEME["black"], linewidth=1.5, alpha=0.7, label="Ideal linear scaling")
    ax1.plot(threads, tps, "o-", color=THEME["black"], markerfacecolor=THEME["blue"], markeredgecolor=THEME["black"], linewidth=2.1, markersize=6.5, label="Measured throughput")
    for idx_t, (t_val, y_val, r_val) in enumerate(zip(threads, tps, rps)):
        if t_val == 1:
            ofs, ha_val = (-12, 16), "left"
        elif t_val in (2, 4):
            ofs, ha_val = (4, -24), "center"
        else:
            ofs, ha_val = (0, 9), "center"
        ax1.annotate(f"{y_val:.0f}\n({r_val / 1000:.1f}k r/s)", (t_val, y_val), xytext=ofs, textcoords="offset points", ha=ha_val, fontsize=7.4)
    ax1.set_xlabel("Rayon Worker Threads")
    ax1.set_ylabel("Throughput (shots/s)")
    ax1.set_xlim(0.2, threads.max() + 0.9)
    ax1.set_ylim(0, max(ideal_tps.max(), tps.max()) * 1.15)
    ax1.set_title(f"(a) Batch Throughput (batch={batch_size}, R={rounds} rounds)")
    ax1.grid(True)
    ax1.legend(loc="upper left")

    ax1_r = ax1.twinx()
    lo, hi = ax1.get_ylim()
    ax1_r.set_ylim(lo * rounds, hi * rounds)
    ax1_r.set_ylabel("Syndrome Rounds / s")

    ax2.fill_between(threads, 0, speedup, color=THEME["pale_blue"], alpha=0.55)
    ax2.plot(threads, threads, "--", color=THEME["black"], linewidth=1.5, alpha=0.7, label="Ideal linear speedup")
    ax2.plot(threads, speedup, "s-", color=THEME["black"], markerfacecolor=THEME["blue"], markeredgecolor=THEME["black"], linewidth=2.1, markersize=6.5, label="Measured speedup")
    for idx_t, (t_val, sp_val, row) in enumerate(zip(threads, speedup, rows)):
        eff = row["parallel_efficiency"] * 100.0
        if t_val == 1:
            ofs, ha_val = (-10, 16), "left"
        elif t_val in (2, 4):
            ofs, ha_val = (4, -24), "center"
        else:
            ofs, ha_val = (0, 9), "center"
        ax2.annotate(f"{sp_val:.2f}x\n({eff:.0f}%)", (t_val, sp_val), xytext=ofs, textcoords="offset points", ha=ha_val, fontsize=7.4)
    ax2.set_xlabel("Rayon Worker Threads")
    ax2.set_ylabel("Speedup vs. 1 Thread")
    ax2.set_xlim(0.2, threads.max() + 0.9)
    ax2.set_ylim(0, threads.max() * 1.15)
    ax2.set_title("(b) Parallel Speedup & Efficiency")
    ax2.grid(True)
    ax2.legend(loc="upper left")

    footer = format_footer(manifest, extra=f"batch={batch_size} shots")
    save_figure(fig, out_dir, "thread_scaling", footer, no_save)


def plot_trapping_sets(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 6: BP iteration histogram (low p vs nominal p) & non-convergence diagnostics."""
    trap_rows = _load_json(os.path.join(results_dir, "trapping_sets.json"))["rows"]
    hist_rows = _load_csv(os.path.join(results_dir, "bp_iter_histograms.csv"))

    rx = sorted([r for r in trap_rows if r["basis"] == "X"], key=lambda x: x["p"])
    rz = sorted([r for r in trap_rows if r["basis"] == "Z"], key=lambda x: x["p"])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    # Panel (a): Iteration histogram at lowest p vs p=0.002 on X basis
    p_low = min(float(r["p"]) for r in rx)
    p_nom = 0.002
    max_it = manifest.get("decoder", {}).get("benchmark_max_bp_iters", 25)
    iters = np.arange(1, max_it + 1)

    def _hist_vec(p_target: float) -> np.ndarray:
        vec = np.zeros(max_it, dtype=np.float64)
        tot = 0
        for row in hist_rows:
            if row["basis"] == "X" and abs(float(row["p"]) - p_target) < 1e-9:
                it = int(row["bp_iters"])
                c = int(row["bp_converged_count"]) + int(row["osd0_fallback_count"])
                z = int(row["zero_syndrome_count"])
                tot += c + z
                if 1 <= it <= max_it:
                    vec[it - 1] += c
        return (vec / max(tot, 1)) * 100.0

    w = 0.42
    ax1.bar(iters - w / 2, _hist_vec(p_low), width=w, color=THEME["pale_blue"], edgecolor=THEME["black"], linewidth=0.55, label=f"p = {p_low:.4f} (low noise)")
    ax1.bar(iters + w / 2, _hist_vec(p_nom), width=w, color=THEME["blue"], edgecolor=THEME["black"], linewidth=0.55, label=f"p = {p_nom:.4f} (nominal)")
    ax1.set_xlabel(f"BP Iterations (bar at {max_it} includes OSD-0 fallback)")
    ax1.set_ylabel("Share of Non-Zero Shots (%)")
    ax1.set_title("(a) BP Iteration Distribution (Low-p vs. Nominal p)")
    ax1.grid(axis="y")
    ax1.legend(loc="upper center")

    # Panel (b): Non-convergence fraction & conditional BLER across p (black lines, blue markers)
    p_arr = np.array([r["p"] for r in rx])
    ax2.plot(p_arr, np.array([r["frac_osd0_fallback"] for r in rx]) * 100.0, "o-", color=THEME["black"], markerfacecolor=THEME["blue"], markeredgecolor=THEME["black"], linewidth=1.9, label="X: BP non-conv. rate (%)")
    if rz:
        ax2.plot([r["p"] for r in rz], np.array([r["frac_osd0_fallback"] for r in rz]) * 100.0, "s--", color=THEME["black"], markerfacecolor=THEME["sky_blue"], markeredgecolor=THEME["black"], linewidth=1.7, label="Z: BP non-conv. rate (%)")
    ax2.plot(p_arr, np.array([r["bler_given_osd0_fallback"] for r in rx]) * 100.0, "^-.", color=THEME["black"], markerfacecolor=THEME["navy"], markeredgecolor=THEME["black"], linewidth=1.8, label="X: BLER | OSD-0 fallback (%)")
    ax2.plot(p_arr, np.array([r["bler_given_bp_converged"] for r in rx]) * 100.0, "v:", color=THEME["black"], markerfacecolor="white", markeredgecolor=THEME["black"], linewidth=1.7, label="X: BLER | BP converged (%)")

    configure_log_p_axis(ax2)
    ax2.set_xlabel("Physical Error Probability p (SI1000)")
    ax2.set_ylabel("Rate (%)")
    ax2.set_ylim(0, 102)
    ax2.set_title("(b) BP Non-Convergence & Conditional BLER vs. p")
    ax2.grid(True, which="both")
    ax2.legend(loc="upper left", fontsize=8.0)

    footer = format_footer(manifest, extra=f"{rx[0]['shots']} shots/pt")
    save_figure(fig, out_dir, "error_floor_trapping_sets", footer, no_save)


def plot_differential_audit(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 7: Differential agreement vs C++ ldpc OSD-0 and OSD-CS-10."""
    diff = _load_json(os.path.join(results_dir, "differential_audit.json"))
    if not diff.get("available"):
        return

    bases = diff["bases"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.6), dpi=300)

    names = [b["basis"] for b in bases]
    agrees = [b["agreement_osd0_pct"] for b in bases]
    bar_cols1 = [THEME["blue"], THEME["sky_blue"]][: len(bases)]
    bars1 = ax1.bar(names, agrees, color=bar_cols1, width=0.45, edgecolor=THEME["black"], linewidth=1.1)
    for idx_b, (bar, b) in enumerate(zip(bars1, bases)):
        txt_col = "white" if idx_b == 0 else THEME["black"]
        ax1.text(
            bar.get_x() + bar.get_width() / 2.0,
            bar.get_height() - 4.5,
            f"{b['matches_osd0']}/{b['shots_osd0']}\n({b['agreement_osd0_pct']:.2f}%)",
            ha="center",
            va="top",
            color=txt_col,
            fontweight="bold",
            fontsize=9.5,
        )
    ax1.set_ylim(0, 105)
    ax1.set_ylabel("Exact Observable Agreement (%)")
    ax1.set_title("(a) qldpc-rs vs. C++ ldpc (BP+OSD-0)")
    ax1.grid(axis="y")

    x_idx = np.arange(len(names))
    w = 0.34
    q_blers = [b["qldpc_bler_on_cs_subset"] * 100.0 for b in bases]
    cs_blers = [b["ldpc_osd_cs10_bler"] * 100.0 for b in bases]
    b_q = ax2.bar(x_idx - w / 2, q_blers, width=w, color=THEME["pale_blue"], edgecolor=THEME["black"], linewidth=1.0, label="qldpc-rs (OSD-0)")
    b_cs = ax2.bar(x_idx + w / 2, cs_blers, width=w, color=THEME["blue"], edgecolor=THEME["black"], linewidth=1.0, label="C++ ldpc (OSD-CS-10)")
    for bars in (b_q, b_cs):
        for bar in bars:
            ax2.text(bar.get_x() + bar.get_width() / 2.0, bar.get_height() + 0.3, f"{bar.get_height():.2f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold")
    ax2.set_xticks(x_idx)
    ax2.set_xticklabels(names)
    ax2.set_ylim(0, max(q_blers + cs_blers) * 1.25 + 1.0)
    ax2.set_ylabel("Block Error Rate BLER (%)")
    ax2.set_title("(b) OSD-0 vs. Higher-Order OSD-CS-10 BLER")
    ax2.grid(axis="y")
    ax2.legend(loc="upper right")

    footer = format_footer(
        manifest,
        extra=f"OSD-0={diff['total_matches_osd0']}/{diff['total_shots_osd0']} match | OSD-CS-10 subset={bases[0]['shots_osd_cs10']} shots",
    )
    save_figure(fig, out_dir, "differential_audit", footer, no_save)


def plot_code_size_scaling(results_dir: str, out_dir: str, manifest: dict[str, Any], no_save: bool) -> None:
    """Plot 8: Multi-word M > 128 runtime (p50/p99) and peak RSS scaling."""
    data = _load_json(os.path.join(results_dir, "code_size_scaling.json"))
    rows = data.get("rows", [])
    if not rows:
        return
    m_vals = np.array([r["M"] for r in rows])
    p50 = np.array([r["p50_us"] for r in rows])
    p99 = np.array([r["p99_us"] for r in rows])
    osd_p50 = np.array([r.get("osd0_p50_us", 0.0) for r in rows])
    scalar = np.array([r["scalar_numpy_gf2_us"] for r in rows])
    ws_kb = np.array([r.get("graph_ws_kb", 0.0) for r in rows])
    rss = np.array([r["peak_rss_mb"] or 0.0 for r in rows])

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.5, 4.8), dpi=300)

    ax1.plot(m_vals, p50, "o-", color=THEME["black"], markerfacecolor=THEME["blue"], markeredgecolor=THEME["black"], linewidth=1.8, label="qldpc-rs overall p50 (µs)")
    ax1.plot(m_vals, p99, "s--", color=THEME["black"], markerfacecolor=THEME["sky_blue"], markeredgecolor=THEME["black"], linewidth=1.8, label="qldpc-rs overall p99 (µs)")
    if np.any(osd_p50 > 0):
        ax1.plot(m_vals, osd_p50, "D-.", color=THEME["black"], markerfacecolor=THEME["navy"], markeredgecolor=THEME["black"], linewidth=1.9, label="Forced OSD-0 p50 (µs)")
    ax1.plot(m_vals, scalar, "^:", color=THEME["black"], markerfacecolor="white", markeredgecolor=THEME["black"], linewidth=1.6, label="Scalar NumPy GF(2) (µs)")
    for r in rows:
        y_ann = max(r["p99_us"], r.get("osd0_p50_us", 0.0))
        ax1.annotate(f"W={r['words_per_check']}", (r["M"], y_ann), xytext=(0, 7), textcoords="offset points", ha="center", fontsize=7.5, color=THEME["black"])
    ax1.set_yscale("log")
    ax1.set_xlim(15, max(m_vals) + 25)
    ax1.set_xlabel("Detector / Check Count M (W = ceil(M/64) u64 words)")
    ax1.set_ylabel("Single-Shot Latency (µs, log scale)")
    ax1.set_title("(a) Multi-Word Scaling Across BB Codes (M = 35..330)")
    ax1.grid(True, which="both")
    ax1.legend(loc="lower right", fontsize=7.8)

    ax2.fill_between(m_vals, 0, rss, color=THEME["pale_blue"], alpha=0.45)
    l_rss = ax2.plot(m_vals, rss, "o-", color=THEME["black"], markerfacecolor=THEME["blue"], markeredgecolor=THEME["black"], linewidth=2.0, label="Isolated Process RSS (MB)")
    for idx_r, r in enumerate(rows):
        if r["M"] == 70:
            ax2.annotate(
                r["label"].replace(" ", "\n"),
                (r["M"], r["peak_rss_mb"] or 0.0),
                xytext=(36, 18),
                textcoords="offset points",
                ha="center",
                fontsize=6.9,
                color=THEME["black"],
                arrowprops=dict(arrowstyle="-", color=THEME["black"], lw=0.6),
            )
        else:
            ax2.annotate(r["label"].replace(" ", "\n"), (r["M"], r["peak_rss_mb"] or 0.0), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=6.9, color=THEME["black"])
    ax2.set_xlim(15, max(m_vals) + 25)
    ax2.set_xlabel("Detector / Check Count M")
    ax2.set_ylabel("Isolated Process Peak RSS (MB)", color=THEME["black"])
    ax2.tick_params(axis="y", labelcolor=THEME["black"])
    ax2.set_ylim(0, max(rss.max(), 10.0) * 1.40)
    ax2.grid(True)
    if np.any(ws_kb > 0):
        ax2_r = ax2.twinx()
        l_ws = ax2_r.plot(m_vals, ws_kb, "s--", color=THEME["black"], markerfacecolor=THEME["sky_blue"], markeredgecolor=THEME["black"], linewidth=1.8, label="Graph + 1 Workspace (KB)")
        ax2_r.set_ylabel("Graph + 1 Workspace Footprint (KB)", color=THEME["black"])
        ax2_r.tick_params(axis="y", labelcolor=THEME["black"])
        ax2_r.set_ylim(0, ws_kb.max() * 1.30)
        lines = l_rss + l_ws
        ax2.legend(lines, [ln.get_label() for ln in lines], loc="upper left", fontsize=7.8)
    ax2.set_title("(b) Memory Footprint vs. Code Size")

    footer = format_footer(manifest, extra=f"W=1..6 u64 words | {rows[0]['shots']} shots/code")
    save_figure(fig, out_dir, "code_size_scaling", footer, no_save)


def generate_all_from_results(results_dir: str, out_dir: str, no_save: bool) -> None:
    """Regenerate all publication figures deterministically from saved JSON/CSV results."""
    apply_academic_style()
    manifest = _load_json(os.path.join(results_dir, "manifest.json"))
    print(f"[+] Generating figures from saved results: {results_dir}")

    plot_ler_vs_noise(results_dir, out_dir, manifest, no_save)
    plot_latency_cdf(results_dir, out_dir, manifest, no_save)
    plot_tier_breakdown(results_dir, out_dir, manifest, no_save)
    plot_pareto_max_iters(results_dir, out_dir, manifest, no_save)
    plot_thread_scaling(results_dir, out_dir, manifest, no_save)
    plot_trapping_sets(results_dir, out_dir, manifest, no_save)
    plot_differential_audit(results_dir, out_dir, manifest, no_save)
    plot_code_size_scaling(results_dir, out_dir, manifest, no_save)


def run_ci_smoke_benchmark(out_dir: str, no_save: bool) -> None:
    """Fast self-contained smoke benchmark used by CI (`python benchmark_plots.py --no-save`)."""
    import tempfile
    import stim
    from benchmarks.run_benchmarks import (
        DEFAULT_ALPHA,
        DEFAULT_BP_ITERS,
        NOMINAL_P,
        ROUNDS,
        run_latency_telemetry,
        run_noise_sweep,
        run_pareto_max_iters,
        run_thread_scaling,
        run_trapping_sets,
    )
    from benchmarks.common import collect_manifest, save_json
    from scripts.dem_utils import extract_dem_info

    circ_dir = os.path.join(REPO_ROOT, "circuits")
    cx = stim.Circuit.from_file(os.path.join(circ_dir, "X_circuit.stim"))
    cz = stim.Circuit.from_file(os.path.join(circ_dir, "Z_circuit.stim"))
    hx, lx, _ = extract_dem_info(cx)
    hz, lz, _ = extract_dem_info(cz)

    manifest = collect_manifest(
        mode="ci_smoke",
        seed=42,
        circuit_meta={
            "code_family": "Bivariate Bicycle",
            "code_params": "[[18, 4, 4]]",
            "rounds": ROUNDS,
            "noise_model": "SI1000",
            "nominal_p": NOMINAL_P,
            "X_circuit": {"M": int(hx.shape[0]), "N": int(hx.shape[1]), "k": int(lx.shape[0])},
            "Z_circuit": {"M": int(hz.shape[0]), "N": int(hz.shape[1]), "k": int(lz.shape[0])},
        },
        decoder_meta={"benchmark_max_bp_iters": DEFAULT_BP_ITERS, "bp_alpha": DEFAULT_ALPHA},
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        save_json(os.path.join(tmpdir, "manifest.json"), manifest)
        run_noise_sweep(cx, cz, "quick", 42, tmpdir)
        run_latency_telemetry(cx, cz, "quick", 42, tmpdir)
        run_pareto_max_iters(cx, cz, "quick", 42, tmpdir)
        run_trapping_sets(cx, cz, "quick", 42, tmpdir)
        run_thread_scaling("quick", 42, tmpdir)
        apply_academic_style()
        plot_ler_vs_noise(tmpdir, out_dir, manifest, no_save)
        plot_latency_cdf(tmpdir, out_dir, manifest, no_save)
        plot_tier_breakdown(tmpdir, out_dir, manifest, no_save)
        plot_pareto_max_iters(tmpdir, out_dir, manifest, no_save)
        plot_thread_scaling(tmpdir, out_dir, manifest, no_save)
        plot_trapping_sets(tmpdir, out_dir, manifest, no_save)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate publication benchmark figures for qldpc-rs.")
    parser.add_argument(
        "--from-results",
        type=str,
        default=None,
        help="Path to saved benchmark results directory (e.g. benchmarks/results/quick)",
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default=os.path.join(REPO_ROOT, "figures"),
        help="Directory for output PNG and PDF figures",
    )
    parser.add_argument("--no-save", action="store_true", help="Render plots without overwriting figures on disk")
    args = parser.parse_args()

    if args.from_results:
        generate_all_from_results(args.from_results, args.out_dir, args.no_save)
    else:
        default_quick = os.path.join(REPO_ROOT, "benchmarks", "results", "quick")
        if args.no_save:
            run_ci_smoke_benchmark(args.out_dir, no_save=True)
        elif os.path.exists(os.path.join(default_quick, "manifest.json")):
            generate_all_from_results(default_quick, args.out_dir, no_save=False)
        else:
            run_ci_smoke_benchmark(args.out_dir, no_save=False)

    if args.no_save:
        print("\n[+] Benchmark plotting smoke test completed (--no-save). Figures left untouched.")
    else:
        print(f"\n[+] All publication figures saved (300-DPI PNG + vector PDF) to {args.out_dir}")


if __name__ == "__main__":
    main()
