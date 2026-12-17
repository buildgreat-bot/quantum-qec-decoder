"""Generate publication-grade system workflow diagram for qldpc-rs.

Outputs:
  - figures/system_workflow.png (300 DPI high-resolution)
  - figures/system_workflow.svg (Scalable vector graphic)
"""

import os
import matplotlib.pyplot as plt
import matplotlib.patches as patches

def build_workflow_diagram(output_png: str, output_svg: str):
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial", "Helvetica"]
    plt.rcParams["mathtext.fontset"] = "dejavusans"

    fig = plt.figure(figsize=(16, 11), dpi=300)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    # Background canvas
    bg = patches.Rectangle((0, 0), 100, 100, facecolor="#f8fafc", edgecolor="none", zorder=0)
    ax.add_patch(bg)

    # 1. Header Banner
    header = patches.FancyBboxPatch(
        (2.5, 92.2), 95.0, 6.6,
        boxstyle="round,pad=0.0,rounding_size=0.7",
        facecolor="#0b2545", edgecolor="#134074", linewidth=1.8, zorder=1
    )
    ax.add_patch(header)
    ax.text(4.5, 96.3, r"$\mathbf{qldpc\text{-}rs}$: Tiered Decoding Decision Workflow", fontsize=15.5, fontweight="bold", color="#ffffff", va="center", zorder=2)
    ax.text(4.5, 93.9, "Three-Tiered Fast Cascade: Zero-Syndrome Bypass (<1 µs) → Normalized Min-Sum BP (~216 µs) → Bit-Parallel OSD-0 (~1.7 ms)", fontsize=9.2, color="#93c5fd", va="center", zorder=2)

    # Helper function for card boxes
    def draw_box(x, y, w, h, title, subtitle, header_col, bg_col, border_col):
        box = patches.FancyBboxPatch(
            (x, y), w, h,
            boxstyle="round,pad=0.0,rounding_size=0.6",
            facecolor=bg_col, edgecolor=border_col, linewidth=1.4, zorder=1
        )
        ax.add_patch(box)
        band = patches.FancyBboxPatch(
            (x, y + h - 2.5), w, 2.5,
            boxstyle="round,pad=0.0,rounding_size=0.6",
            facecolor=header_col, edgecolor=border_col, linewidth=1.4, zorder=2
        )
        ax.add_patch(band)
        band_sq = patches.Rectangle((x, y + h - 2.5), w, 1.0, facecolor=header_col, edgecolor="none", zorder=2)
        ax.add_patch(band_sq)
        ax.text(x + 1.5, y + h - 1.25, title, fontsize=9.3, fontweight="bold", color="#ffffff", va="center", zorder=3)
        if subtitle:
            ax.text(x + w - 1.5, y + h - 1.25, subtitle, fontsize=7.9, color="#e0f2fe", ha="right", va="center", zorder=3)

    # =========================================================================
    # LEFT COLUMN: WATERFALL CASCADE (x = 2.5 to 64.5, corridor x = 56.5..64.5)
    # =========================================================================

    # --- Step 0: Input Syndrome ---
    draw_box(2.5, 83.2, 62.0, 7.4, "Stage 0: Input Parity-Check Syndrome s", "M = 70 bits • Stim DEM detectors", "#0284c7", "#f0f9ff", "#38bdf8")
    ax.text(4.2, 86.5, "• Syndrome Extraction: Binary detector measurements s ∈ {0, 1}⁷⁰ from circuit DEM graph", fontsize=8.1, color="#0f172a", va="center", zorder=3)
    ax.text(4.2, 84.6, "• Memory Ingestion: Read via C-contiguous NumPy slice view (zero copy, zero heap allocation)", fontsize=8.0, color="#475569", va="center", zorder=3)

    # --- Decision 1: s == 0? ---
    d1 = patches.RegularPolygon((20.0, 76.8), numVertices=4, radius=3.3, facecolor="#fef3c7", edgecolor="#f59e0b", linewidth=1.4, zorder=3)
    ax.add_patch(d1)
    ax.text(20.0, 77.6, "Syndrome", fontsize=7.7, fontweight="bold", color="#92400e", ha="center", va="center", zorder=4)
    ax.text(20.0, 76.0, "s == 0?", fontsize=7.7, fontweight="bold", color="#92400e", ha="center", va="center", zorder=4)

    # Arrow from Stage 0 down to Decision 1
    ax.annotate("", xy=(20.0, 80.1), xytext=(20.0, 83.2),
                arrowprops=dict(arrowstyle="-|>", color="#0284c7", lw=2.0, mutation_scale=14), zorder=5)

    # Tier 1 Bypass Box (wide enough so title and subtitle never collide)
    draw_box(33.5, 72.8, 31.0, 8.0, "Tier 1: Zero-Syndrome Fast Path", "< 1 µs (~3%)", "#059669", "#ecfdf5", "#34d399")
    ax.text(35.0, 76.9, "• All syndrome bits s = 0", fontsize=7.8, color="#065f46", va="center", zorder=3)
    ax.text(35.0, 75.2, "• Output: ŷ = [0, 0, 0, 0]", fontsize=7.9, fontweight="bold", color="#047857", va="center", zorder=3)
    ax.text(35.0, 73.6, "• 0 BP/OSD iterations", fontsize=7.6, color="#475569", va="center", zorder=3)

    # Arrow from Decision 1 to Tier 1
    ax.annotate("", xy=(33.5, 76.8), xytext=(23.3, 76.8),
                arrowprops=dict(arrowstyle="-|>", color="#059669", lw=1.8, mutation_scale=13), zorder=5)
    ax.text(28.4, 77.7, "Yes (~3%)", fontsize=7.5, fontweight="bold", color="#059669", ha="center", va="bottom", zorder=5)

    # --- Step 1 / Tier 2: Normalized Min-Sum BP ---
    draw_box(2.5, 43.0, 54.0, 27.0, "Tier 2: Normalized Min-Sum Belief Propagation (BP)", "default 30; benchmark 25 iters", "#2563eb", "#eff6ff", "#60a5fa")

    # Straight arrow from Decision 1 down to Tier 2 (label offset cleanly to left)
    ax.annotate("", xy=(20.0, 70.0), xytext=(20.0, 73.5),
                arrowprops=dict(arrowstyle="-|>", color="#2563eb", lw=2.0, mutation_scale=14), zorder=5)
    ax.text(18.8, 71.75, "No: s ≠ 0", fontsize=7.5, fontweight="bold", color="#1d4ed8", ha="right", va="center", zorder=5)

    bp_content = [
        ("Sparse Tanner Graph Architecture:", "#1d4ed8", 8.2, True),
        ("  • Dual CSR (checks) & CSC (vars): 70 × 2,470 (X) / 2,465 (Z), ~10.6k edges", "#0f172a", 7.6, False),
        ("Step 1: Check-to-Variable Message Update (Two-Minima O(d_c)):", "#1d4ed8", 8.2, True),
        ("  • Check Sign Parity: sgn_c = (-1)^{s_c} · ∏_{v ∈ N(c)} sgn(m_{v→c})", "#0f172a", 7.6, False),
        ("  • Two Running Minima: min1 = min |m|,  min2 = second min |m|", "#0f172a", 7.6, False),
        ("  • Normalization Dampening: α = 0.625 (exact 5/8 dampens overconfident beliefs)", "#1e3a8a", 7.7, True),
        ("  • Check Message: m_{c→v} = sgn · min(α · magnitude, 20.0)", "#1e3a8a", 7.6, True),
        ("Step 2: Variable-to-Check Message Update & Belief Accumulation:", "#1d4ed8", 8.2, True),
        ("  • Posterior LLR: γ_v = λ_v + ∑_{c ∈ N(v)} m_{c→v}  (prior λ_v = ln((1-p)/p))", "#0f172a", 7.6, False),
        ("  • Hard Decision Candidate: ê_v = 1 if γ_v < 0 else 0", "#0f172a", 7.6, False),
        ("  • Variable Message: m_{v→c} = clamp(γ_v - m_{c→v}, ±20.0)", "#0f172a", 7.6, False),
        ("Step 3: Early Syndrome Parity Check:", "#1d4ed8", 8.2, True),
        ("  • Early Stopping: If H ê ≡ s (mod 2), valid correction found; exit immediately", "#0f172a", 7.6, True),
    ]
    cury = 66.1
    for text, col, fsz, bold in bp_content:
        ax.text(4.0, cury, text, fontsize=fsz, color=col, fontweight="bold" if bold else "normal", va="center", zorder=3)
        cury -= 1.82

    # --- Decision 2: H ê == s? (Converged?) ---
    d2 = patches.RegularPolygon((18.0, 36.1), numVertices=4, radius=3.3, facecolor="#fef3c7", edgecolor="#f59e0b", linewidth=1.4, zorder=3)
    ax.add_patch(d2)
    ax.text(18.0, 36.9, "H ê == s?", fontsize=7.7, fontweight="bold", color="#92400e", ha="center", va="center", zorder=4)
    ax.text(18.0, 35.3, "Converged?", fontsize=7.3, color="#92400e", ha="center", va="center", zorder=4)

    # Arrow from Tier 2 down to Decision 2
    ax.annotate("", xy=(18.0, 39.4), xytext=(18.0, 43.0),
                arrowprops=dict(arrowstyle="-|>", color="#2563eb", lw=2.0, mutation_scale=14), zorder=5)

    # BP Early Exit Box (stops at x = 56.5, leaving right corridor open)
    draw_box(28.5, 32.0, 28.0, 8.2, "BP Early Exit", "~216 µs (~42% of shots)", "#2563eb", "#eff6ff", "#60a5fa")
    ax.text(29.9, 36.2, "• Valid ê found; satisfies syndrome", fontsize=7.5, color="#1e3a8a", va="center", zorder=3)
    ax.text(29.9, 34.5, "• Projection: ŷ_k = L_k · ê (mod 2)", fontsize=7.6, fontweight="bold", color="#1d4ed8", va="center", zorder=3)
    ax.text(29.9, 32.9, "• Skips remaining BP & OSD-0", fontsize=7.4, color="#15803d", va="center", zorder=3)

    # Arrow from Decision 2 to BP Early Exit
    ax.annotate("", xy=(28.5, 36.1), xytext=(21.3, 36.1),
                arrowprops=dict(arrowstyle="-|>", color="#2563eb", lw=1.8, mutation_scale=13), zorder=5)
    ax.text(24.9, 37.0, "Yes (42%)", fontsize=7.4, fontweight="bold", color="#1d4ed8", ha="center", va="bottom", zorder=5)

    # --- Step 2 / Tier 3: Bit-Parallel GF(2) OSD-0 Fallback ---
    draw_box(2.5, 13.0, 54.0, 16.4, "Tier 3: Bit-Parallel GF(2) OSD-0 Fallback", "~1.7 ms (~54% of shots)", "#e11d48", "#fff1f2", "#fb7185")

    # Straight arrow from Decision 2 down to Tier 3 (label offset cleanly to left)
    ax.annotate("", xy=(18.0, 29.4), xytext=(18.0, 32.8),
                arrowprops=dict(arrowstyle="-|>", color="#e11d48", lw=2.0, mutation_scale=14), zorder=5)
    ax.text(16.8, 31.1, "No: Max iters (~54%)", fontsize=7.4, fontweight="bold", color="#be123c", ha="right", va="center", zorder=5)

    osd_content = [
        ("1. Most Reliable Basis (MRB): Sort variables by posterior LLR γ_v ascending", "#be123c", 7.8, True),
        ("2. 64-Bit Word Packing: M = 70 check rows packed into W = 2 u64 words", "#0f172a", 7.7, False),
        ("3. Hardware Bit-Scan Pivoting: Find pivot row via word.trailing_zeros() (TZCNT/BSF)", "#9f1239", 7.8, True),
        ("4. Bit-Parallel GF(2) Elimination: Reduce pivot & transform rows via word XOR", "#0f172a", 7.7, False),
        ("5. Direct Observable Projection: ŷ_k = ⊕_{j ∈ MRB} 1_{basis[j] ∈ obs[k]} (no full e alloc)", "#9f1239", 7.7, True),
    ]
    cury = 25.1
    for text, col, fsz, bold in osd_content:
        ax.text(4.0, cury, text, fontsize=fsz, color=col, fontweight="bold" if bold else "normal", va="center", zorder=3)
        cury -= 2.4

    # --- Step 3 / Output: Decoded Observable View ---
    draw_box(2.5, 2.5, 62.0, 8.2, "Decoded Output View: Predicted Observables ŷ", "ŷ ∈ {0, 1}⁴ • k = 4 logical observables", "#0f766e", "#f0fdfa", "#2dd4bf")
    ax.text(4.2, 6.9, "• Return Format: 2D NumPy uint8 array of shape (shots, k) (or (y_pred, status))", fontsize=7.9, color="#0f766e", fontweight="bold", va="center", zorder=3)
    ax.text(4.2, 5.1, "• Zero Hot-Loop Allocation: Pre-allocated thread-local DecoderWorkspace per worker", fontsize=7.7, color="#065f46", va="center", zorder=3)
    ax.text(4.2, 3.4, "• Parity Verification: Observable flips XOR-accumulated over incident variables", fontsize=7.7, color="#475569", va="center", zorder=3)

    # Connections into Output View (routed cleanly through dedicated corridor x = 57.0..64.5):
    # 1. From OSD-0 straight down into Output View
    ax.annotate("", xy=(29.5, 10.7), xytext=(29.5, 13.0),
                arrowprops=dict(arrowstyle="-|>", color="#e11d48", lw=2.0, mutation_scale=14), zorder=5)

    # 2. From BP Early Exit right edge -> corridor x = 59.0 -> straight down into Output View
    ax.plot([56.5, 59.0], [36.1, 36.1], color="#2563eb", lw=1.9, zorder=5)
    ax.annotate("", xy=(59.0, 10.7), xytext=(59.0, 36.1),
                arrowprops=dict(arrowstyle="-|>", color="#2563eb", lw=1.9, mutation_scale=13), zorder=5)
    ax.text(59.0, 22.0, "ê → ŷ", fontsize=7.2, fontweight="bold", color="#1d4ed8", ha="center", va="center", zorder=6,
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#ffffff", edgecolor="#60a5fa", lw=0.8, alpha=0.98))

    # 3. From Tier 1 Fast Path bottom -> straight down open corridor x = 62.8 into Output View
    ax.annotate("", xy=(62.8, 10.7), xytext=(62.8, 72.8),
                arrowprops=dict(arrowstyle="-|>", color="#059669", lw=1.9, mutation_scale=13, linestyle="dashed"), zorder=5)
    ax.text(62.8, 52.0, "Bypass s = 0\n(< 1 µs)", fontsize=7.0, fontweight="bold", color="#059669", ha="center", va="center", zorder=6,
            bbox=dict(boxstyle="round,pad=0.22", facecolor="#ffffff", edgecolor="#34d399", lw=0.8, alpha=0.98))

    # =========================================================================
    # RIGHT COLUMN: CONTEXT, ARCHITECTURE & VERIFIED METRICS (x = 66.5 to 97.5)
    # =========================================================================

    # Box R1: Target Quantum Code & Noise
    draw_box(66.5, 70.6, 31.0, 20.0, "Quantum Code & Noise Model", "[[18, 4, 4]] Bivariate Bicycle", "#475569", "#f8fafc", "#94a3b8")
    code_info = [
        ("Paper:", "Wang et al., Nature Physics (2026)"),
        ("Physical Qubits:", "32 total (18 data, 14 ancilla)"),
        ("Parity Checks:", "M = 70 detectors (full GF(2) rank)"),
        ("Error Mechanisms:", "N = 2,470 (X) / 2,465 (Z)"),
        ("Target Observables:", "k = 4 logical qubits"),
        ("Code Distance:", "d = 4 (circuit d_eff = 3)"),
        ("DEM Density (H_X):", "10,654 non-zeros (6.16%)"),
        ("Circuit Noise:", "SI1000 depolarizing (p = 0.002, 5 rounds)"),
        ("Input Format:", "Stim Detector Error Model (DEM)"),
    ]
    cury = 86.5
    for label, val in code_info:
        ax.text(67.7, cury, f"• {label}", fontsize=7.5, fontweight="bold", color="#1e293b", va="center", zorder=3)
        ax.text(96.3, cury, val, fontsize=7.4, color="#0f766e" if "p = 0.002" in val or "k = 4" in val else "#475569", ha="right", va="center", zorder=3)
        cury -= 1.82

    # Box R2: Hardware & Systems Architecture
    draw_box(66.5, 42.2, 31.0, 26.8, "Hardware & Systems Architecture", "Rayon • PyO3 0.29", "#334155", "#f8fafc", "#94a3b8")
    sys_info = [
        ("Language Core:", "Pure Rust 2021 (zero unsafe)"),
        ("Python Bridge:", "PyO3 0.29 (abi3-py310)"),
        ("Multi-Core Pool:", "Rayon work-stealing thread pool"),
        ("Batch Parallelism:", "GIL released via py.detach(...)"),
        ("Synchronization:", "0 mutexes / locks in decode path"),
        ("Memory Layout:", "Contiguous CSR/CSC flat arrays"),
        ("Hot-Loop Alloc:", "0 heap bytes / shot (steady state)"),
        ("Batch Allocation:", "2 output buffers per decode_batch"),
        ("Multi-Core Scaling:", "~5.0–5.6x across 12 threads"),
        ("Batch Throughput:", "~6,800–7,750 shots/s (i5-13420H)"),
        ("Amortized Latency:", "~130–150 µs/shot (12 threads)"),
        ("Single-Core Latency:", "~0.7–1.7 ms/shot (load dependent)"),
    ]
    cury = 65.0
    for label, val in sys_info:
        ax.text(67.7, cury, f"• {label}", fontsize=7.5, fontweight="bold", color="#1e293b", va="center", zorder=3)
        ax.text(96.3, cury, val, fontsize=7.4, color="#0f766e" if "shots/s" in val or "0 heap" in val else "#475569", ha="right", va="center", zorder=3)
        cury -= 1.92

    # Box R3: Audited Benchmarks & Empirical Verification
    draw_box(66.5, 2.5, 31.0, 38.2, "Audited Verification & Accuracy", "p = 0.002 • Simulated (Stim)", "#0f766e", "#f0fdfa", "#2dd4bf")

    # Metric Row 1: Bit LER
    ax.text(67.7, 36.8, "Per-Observable Bit LER:", fontsize=8.0, fontweight="bold", color="#1e293b", va="center", zorder=3)
    ax.text(67.7, 35.1, "All-Zeros Baseline: ~28.8%", fontsize=7.6, color="#64748b", va="center", zorder=3)
    ax.text(67.7, 33.4, "qldpc-rs Decoded:    ~5.8%", fontsize=7.8, fontweight="bold", color="#0f766e", va="center", zorder=3)
    ler_pill = patches.FancyBboxPatch((88.5, 33.0), 7.6, 3.6, boxstyle="round,pad=0.0,rounding_size=0.4", facecolor="#dcfce7", edgecolor="#22c55e", linewidth=1.0, zorder=3)
    ax.add_patch(ler_pill)
    ax.text(92.3, 34.8, "~79.8%", fontsize=8.3, fontweight="bold", color="#15803d", ha="center", va="center", zorder=4)

    # Metric Row 2: Block BLER
    ax.text(67.7, 30.3, "Block Error Rate (BLER):", fontsize=8.0, fontweight="bold", color="#1e293b", va="center", zorder=3)
    ax.text(67.7, 28.6, "All-Zeros Baseline: ~57.6%", fontsize=7.6, color="#64748b", va="center", zorder=3)
    ax.text(67.7, 26.9, "qldpc-rs Decoded:   ~10.8%", fontsize=7.8, fontweight="bold", color="#0f766e", va="center", zorder=3)
    bler_pill = patches.FancyBboxPatch((88.5, 26.5), 7.6, 3.6, boxstyle="round,pad=0.0,rounding_size=0.4", facecolor="#dcfce7", edgecolor="#22c55e", linewidth=1.0, zorder=3)
    ax.add_patch(bler_pill)
    ax.text(92.3, 28.3, "~81.4%", fontsize=8.3, fontweight="bold", color="#15803d", ha="center", va="center", zorder=4)

    # Metric Row 3: Reference ldpc Agreement & Invariants (fits comfortably inside Box R3)
    verif_items = [
        ("Reference ldpc Agreement:", "5,998–5,999 / 6,000 (99.97–99.98%)", "#1e3a8a", True),
        ("Discrepancy Cause:", "f32 vs f64 precision on non-converged BP", "#475569", False),
        ("Deterministic Output:", "Identical across 1, 2, 5, 12 threads & CI OSes", "#0f766e", False),
        ("Early Exit Ratio:", "~42% shots exit BP early (~216 µs)", "#1d4ed8", False),
        ("Fallback OSD Ratio:", "~54% shots invoke bit-parallel OSD-0", "#be123c", False),
        ("Zero-Syndrome Bypass:", "~3% shots bypass BP/OSD (< 1 µs)", "#059669", False),
        ("Single-Core Benchmark:", "~0.7–1.7 ms/shot (author-measured)", "#475569", False),
    ]
    cury = 24.0
    for title, val, col, bold in verif_items:
        ax.text(67.7, cury, f"• {title}", fontsize=7.4, fontweight="bold", color="#1e293b", va="center", zorder=3)
        cury -= 1.45
        ax.text(69.5, cury, val, fontsize=7.2, fontweight="bold" if bold else "normal", color=col, va="center", zorder=3)
        cury -= 1.65

    # Save outputs
    fig.savefig(output_png, dpi=300, facecolor=fig.get_facecolor(), edgecolor="none")
    fig.savefig(output_svg, format="svg", facecolor=fig.get_facecolor(), edgecolor="none")
    plt.close(fig)
    print(f"Generated PNG: {output_png} (300 DPI)")
    print(f"Generated SVG: {output_svg} (Vector)")

if __name__ == "__main__":
    base_dir = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(base_dir) == "scripts":
        repo_root = os.path.dirname(base_dir)
    else:
        repo_root = base_dir
    figures_dir = os.path.join(repo_root, "figures")
    os.makedirs(figures_dir, exist_ok=True)

    png_path = os.path.join(figures_dir, "system_workflow.png")
    svg_path = os.path.join(figures_dir, "system_workflow.svg")

    build_workflow_diagram(png_path, svg_path)
