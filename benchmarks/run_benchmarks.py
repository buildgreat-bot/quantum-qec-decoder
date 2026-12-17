"""Comprehensive reproducible benchmarking suite for qldpc-rs.

Supports `--mode quick` (fast verification) and `--mode full` (publication runs),
persisting structured JSON/CSV telemetry and metadata manifests under `benchmarks/results/`.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from typing import Any

import numpy as np
import stim

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from benchmarks.common import (  # noqa: E402
    apply_si1000_noise,
    bb_code_matrices,
    build_phenom_memory_matrix,
    collect_manifest,
    detect_optional_packages,
    percentiles_us,
    per_round_rate_with_ci,
    save_csv,
    save_json,
    wilson_ci,
)
from qldpc_rs import QldpcDecoder  # noqa: E402
from scripts.dem_utils import extract_dem_info  # noqa: E402

try:
    from ldpc import BpOsdDecoder

    HAS_LDPC = True
except ImportError:
    HAS_LDPC = False


ROUNDS = 5
NOMINAL_P = 0.002
DEFAULT_BP_ITERS = 25
DEFAULT_ALPHA = 0.625


def _load_circuits() -> tuple[stim.Circuit, stim.Circuit]:
    circ_dir = os.path.join(REPO_ROOT, "circuits")
    cx = stim.Circuit.from_file(os.path.join(circ_dir, "X_circuit.stim"))
    cz = stim.Circuit.from_file(os.path.join(circ_dir, "Z_circuit.stim"))
    return cx, cz


def _adaptive_eval_circuit(
    circuit: stim.Circuit,
    p_val: float,
    seed: int,
    min_shots: int,
    max_shots: int,
    target_block_errors: int,
    chunk_size: int,
    max_bp_iters: int = DEFAULT_BP_ITERS,
    bp_alpha: float = DEFAULT_ALPHA,
) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    """Sample shots adaptively until `target_block_errors` or `max_shots` is reached."""
    h, l, priors = extract_dem_info(circuit, prior_dtype=np.float32)
    dec = QldpcDecoder(h, l, priors, max_bp_iters=max_bp_iters, bp_alpha=bp_alpha)
    sampler = circuit.compile_detector_sampler(seed=seed)

    shots_done = 0
    bit_errors = 0
    total_bits = 0
    block_errors = 0
    base_bit_errors = 0
    base_block_errors = 0

    all_dets = []
    all_obs = []

    while shots_done < max_shots:
        take = min(chunk_size, max_shots - shots_done)
        dets, y_true = sampler.sample(take, separate_observables=True)
        dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)
        y_true_u8 = np.asarray(y_true, dtype=np.uint8)
        y_pred = dec.decode_batch(dets_u8)

        diff = y_pred != y_true_u8
        bit_errors += int(np.sum(diff))
        total_bits += int(diff.size)
        block_errors += int(np.sum(np.any(diff, axis=1)))

        base_nonzero = y_true_u8 != 0
        base_bit_errors += int(np.sum(base_nonzero))
        base_block_errors += int(np.sum(np.any(base_nonzero, axis=1)))

        shots_done += take
        all_dets.append(dets_u8)
        all_obs.append(y_true_u8)

        if shots_done >= min_shots and block_errors >= target_block_errors:
            break

    ler, ler_lo, ler_hi = wilson_ci(bit_errors, total_bits)
    bler, bler_lo, bler_hi = wilson_ci(block_errors, shots_done)
    ler_r, ler_r_lo, ler_r_hi = per_round_rate_with_ci(ler, ler_lo, ler_hi, ROUNDS)
    bler_r, bler_r_lo, bler_r_hi = per_round_rate_with_ci(bler, bler_lo, bler_hi, ROUNDS)

    base_ler, base_ler_lo, base_ler_hi = wilson_ci(base_bit_errors, total_bits)
    base_bler, base_bler_lo, base_bler_hi = wilson_ci(base_block_errors, shots_done)
    base_ler_r, _, _ = per_round_rate_with_ci(base_ler, base_ler_lo, base_ler_hi, ROUNDS)
    base_bler_r, _, _ = per_round_rate_with_ci(base_bler, base_bler_lo, base_bler_hi, ROUNDS)

    row = {
        "p": p_val,
        "shots": shots_done,
        "total_obs_bits": total_bits,
        "bit_errors": bit_errors,
        "block_errors": block_errors,
        "ler": ler,
        "ler_ci_lo": ler_lo,
        "ler_ci_hi": ler_hi,
        "ler_round": ler_r,
        "ler_round_ci_lo": ler_r_lo,
        "ler_round_ci_hi": ler_r_hi,
        "bler": bler,
        "bler_ci_lo": bler_lo,
        "bler_ci_hi": bler_hi,
        "bler_round": bler_r,
        "bler_round_ci_lo": bler_r_lo,
        "bler_round_ci_hi": bler_r_hi,
        "base_ler": base_ler,
        "base_ler_round": base_ler_r,
        "base_bler": base_bler,
        "base_bler_round": base_bler_r,
    }
    return row, np.vstack(all_dets), np.vstack(all_obs)


def run_noise_sweep(
    cx: stim.Circuit, cz: stim.Circuit, mode: str, seed: int, out_dir: str
) -> dict[str, Any]:
    """Experiment 1: Circuit-level SI1000 sweep across p + separate code-capacity check."""
    print("\n[1/8] Running error-rate sweep vs p (circuit-level SI1000 + code-capacity)...")
    if mode == "quick":
        p_values = [0.0005, 0.001, 0.0015, 0.002, 0.003, 0.005, 0.008]
        min_shots, max_shots, target_errs, chunk = 1000, 4000, 40, 1000
        ldpc_cap, osdcs_cap = 1000, 300
    else:
        p_values = [0.0004, 0.0006, 0.001, 0.0015, 0.002, 0.003, 0.004, 0.006, 0.008]
        min_shots, max_shots, target_errs, chunk = 2000, 40000, 100, 2000
        ldpc_cap, osdcs_cap = 2000, 1000

    cx_clean = cx.without_noise()
    cz_clean = cz.without_noise()

    rows: list[dict[str, Any]] = []
    for idx, p_val in enumerate(p_values):
        for basis, base_clean, raw_circ in (("X", cx_clean, cx), ("Z", cz_clean, cz)):
            circ = raw_circ if abs(p_val - NOMINAL_P) < 1e-12 else apply_si1000_noise(base_clean, p_val)
            point_seed = seed + idx * 100 + (0 if basis == "X" else 1)
            row, dets_all, obs_all = _adaptive_eval_circuit(
                circ,
                p_val=p_val,
                seed=point_seed,
                min_shots=min_shots,
                max_shots=max_shots,
                target_block_errors=target_errs,
                chunk_size=chunk,
            )
            row["basis"] = basis
            row["solver"] = "qldpc_rs"
            rows.append(row)
            print(
                f"  * {basis} p={p_val:.4f} (shots={row['shots']:5d}): "
                f"LER={row['ler']:.4f}, LER_round={row['ler_round']:.5f}, BLER={row['bler']:.4f}"
            )

            # Optional C++ ldpc baselines on X basis
            if HAS_LDPC and basis == "X":
                h, l, priors_f64 = extract_dem_info(circ, prior_dtype=np.float64)
                priors_list = list(priors_f64)

                n_ldpc = min(len(dets_all), ldpc_cap)
                dec_b0 = BpOsdDecoder(
                    h,
                    error_channel=priors_list,
                    bp_method="minimum_sum",
                    ms_scaling_factor=DEFAULT_ALPHA,
                    max_iter=DEFAULT_BP_ITERS,
                    osd_method="osd_0",
                )
                preds_b0 = np.array([l @ dec_b0.decode(s) % 2 for s in dets_all[:n_ldpc]], dtype=np.uint8)
                diff_b0 = preds_b0 != obs_all[:n_ldpc]
                b0_ler, b0_lo, b0_hi = wilson_ci(int(np.sum(diff_b0)), int(diff_b0.size))
                b0_bler, b0_blo, b0_bhi = wilson_ci(int(np.sum(np.any(diff_b0, axis=1))), n_ldpc)
                b0_lr, b0_lr_lo, b0_lr_hi = per_round_rate_with_ci(b0_ler, b0_lo, b0_hi, ROUNDS)
                b0_br, b0_br_lo, b0_br_hi = per_round_rate_with_ci(b0_bler, b0_blo, b0_bhi, ROUNDS)
                rows.append(
                    {
                        "p": p_val,
                        "shots": n_ldpc,
                        "total_obs_bits": int(diff_b0.size),
                        "bit_errors": int(np.sum(diff_b0)),
                        "block_errors": int(np.sum(np.any(diff_b0, axis=1))),
                        "ler": b0_ler,
                        "ler_ci_lo": b0_lo,
                        "ler_ci_hi": b0_hi,
                        "ler_round": b0_lr,
                        "ler_round_ci_lo": b0_lr_lo,
                        "ler_round_ci_hi": b0_lr_hi,
                        "bler": b0_bler,
                        "bler_ci_lo": b0_blo,
                        "bler_ci_hi": b0_bhi,
                        "bler_round": b0_br,
                        "bler_round_ci_lo": b0_br_lo,
                        "bler_round_ci_hi": b0_br_hi,
                        "base_ler": row["base_ler"],
                        "base_ler_round": row["base_ler_round"],
                        "base_bler": row["base_bler"],
                        "base_bler_round": row["base_bler_round"],
                        "basis": "X",
                        "solver": "ldpc_osd0",
                    }
                )

                n_cs = min(len(dets_all), osdcs_cap)
                dec_cs = BpOsdDecoder(
                    h,
                    error_channel=priors_list,
                    bp_method="minimum_sum",
                    ms_scaling_factor=DEFAULT_ALPHA,
                    max_iter=DEFAULT_BP_ITERS,
                    osd_method="osd_cs",
                    osd_order=10,
                )
                preds_cs = np.array([l @ dec_cs.decode(s) % 2 for s in dets_all[:n_cs]], dtype=np.uint8)
                diff_cs = preds_cs != obs_all[:n_cs]
                cs_ler, cs_lo, cs_hi = wilson_ci(int(np.sum(diff_cs)), int(diff_cs.size))
                cs_bler, cs_blo, cs_bhi = wilson_ci(int(np.sum(np.any(diff_cs, axis=1))), n_cs)
                cs_lr, cs_lr_lo, cs_lr_hi = per_round_rate_with_ci(cs_ler, cs_lo, cs_hi, ROUNDS)
                cs_br, cs_br_lo, cs_br_hi = per_round_rate_with_ci(cs_bler, cs_blo, cs_bhi, ROUNDS)
                rows.append(
                    {
                        "p": p_val,
                        "shots": n_cs,
                        "total_obs_bits": int(diff_cs.size),
                        "bit_errors": int(np.sum(diff_cs)),
                        "block_errors": int(np.sum(np.any(diff_cs, axis=1))),
                        "ler": cs_ler,
                        "ler_ci_lo": cs_lo,
                        "ler_ci_hi": cs_hi,
                        "ler_round": cs_lr,
                        "ler_round_ci_lo": cs_lr_lo,
                        "ler_round_ci_hi": cs_lr_hi,
                        "bler": cs_bler,
                        "bler_ci_lo": cs_blo,
                        "bler_ci_hi": cs_bhi,
                        "bler_round": cs_br,
                        "bler_round_ci_lo": cs_br_lo,
                        "bler_round_ci_hi": cs_br_hi,
                        "base_ler": row["base_ler"],
                        "base_ler_round": row["base_ler_round"],
                        "base_bler": row["base_bler"],
                        "base_bler_round": row["base_bler_round"],
                        "basis": "X",
                        "solver": "ldpc_osd_cs10",
                    }
                )

    save_csv(os.path.join(out_dir, "noise_sweep.csv"), rows)
    save_json(os.path.join(out_dir, "noise_sweep.json"), {"rows": rows})

    # Separately labeled code-capacity sanity check on algebraic [[18,4,4]]
    hz_ind, lx, _ = bb_code_matrices(3, 3, [(1, 0), (0, 2), (0, 0)], [(2, 0), (0, 1), (0, 0)])
    cc_shots = 2000 if mode == "quick" else 5000
    rng = np.random.default_rng(seed + 777)
    cc_rows = []
    for p_cc in (0.01, 0.02, 0.03, 0.05):
        priors_cc = np.full(hz_ind.shape[1], p_cc, dtype=np.float32)
        dec_cc = QldpcDecoder(hz_ind, lx, priors_cc, max_bp_iters=DEFAULT_BP_ITERS, bp_alpha=DEFAULT_ALPHA)
        errs = (rng.random((cc_shots, hz_ind.shape[1])) < p_cc).astype(np.uint8)
        syns = np.ascontiguousarray((errs @ hz_ind.T) % 2, dtype=np.uint8)
        y_true = (errs @ lx.T) % 2
        y_pred = dec_cc.decode_batch(syns)
        diff = y_pred != y_true
        ler, ler_lo, ler_hi = wilson_ci(int(np.sum(diff)), int(diff.size))
        bler, bler_lo, bler_hi = wilson_ci(int(np.sum(np.any(diff, axis=1))), cc_shots)
        cc_rows.append(
            {
                "noise_model": "code_capacity_bit_flip",
                "p": p_cc,
                "shots": cc_shots,
                "M": int(hz_ind.shape[0]),
                "N": int(hz_ind.shape[1]),
                "k": int(lx.shape[0]),
                "ler": ler,
                "ler_ci_lo": ler_lo,
                "ler_ci_hi": ler_hi,
                "bler": bler,
                "bler_ci_lo": bler_lo,
                "bler_ci_hi": bler_hi,
            }
        )
    save_json(os.path.join(out_dir, "code_capacity.json"), {"rows": cc_rows})
    return {"noise_sweep_rows": len(rows), "code_capacity": cc_rows}


def run_latency_telemetry(
    cx: stim.Circuit, cz: stim.Circuit, mode: str, seed: int, out_dir: str
) -> dict[str, Any]:
    """Experiment 2: Per-shot streaming latency, tier telemetry, and batch throughput."""
    print("\n[2/8] Running per-shot latency & tier telemetry...")
    shots = 2000 if mode == "quick" else 5000
    py_single_shots = 200

    summary: dict[str, Any] = {"shots_per_basis": shots, "bases": {}}
    npz_payload: dict[str, np.ndarray] = {}

    for basis, circ, b_seed in (("X", cx, seed + 10), ("Z", cz, seed + 11)):
        h, l, priors = extract_dem_info(circ, prior_dtype=np.float32)
        dec = QldpcDecoder(h, l, priors, max_bp_iters=DEFAULT_BP_ITERS, bp_alpha=DEFAULT_ALPHA)
        sampler = circ.compile_detector_sampler(seed=b_seed)
        dets, y_true = sampler.sample(shots, separate_observables=True)
        dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)

        # 1. Pure-Rust 1-thread streaming profiled latency (zero Python FFI per-shot overhead)
        y_pred, status, tier, bp_iters, lat_ns = dec.decode_batch_profiled(dets_u8, warmup_shots=100)

        # 2. Python API single-shot call timing (includes PyO3 + Rayon 1-shot dispatch)
        _ = dec.decode_batch(dets_u8[:5])
        t0_py = time.perf_counter()
        for i in range(py_single_shots):
            _ = dec.decode_batch(dets_u8[i : i + 1])
        py_single_us = ((time.perf_counter() - t0_py) / py_single_shots) * 1e6

        # 3. Amortized multi-core batch throughput
        _ = dec.decode_batch(dets_u8[:100])
        t0_mc = time.perf_counter()
        _ = dec.decode_batch(dets_u8)
        dt_mc = time.perf_counter() - t0_mc

        tier_stats = {}
        for t_id, t_name in (
            (0, "zero_syndrome_bypass"),
            (1, "bp_early_exit"),
            (2, "osd0_fallback"),
        ):
            mask = tier == t_id
            tier_stats[t_name] = {
                "fraction": float(np.mean(mask)),
                **percentiles_us(lat_ns[mask]),
                "mean_bp_iters": float(np.mean(bp_iters[mask])) if np.any(mask) else 0.0,
            }

        basis_summary = {
            "overall_streaming": percentiles_us(lat_ns),
            "tiers": tier_stats,
            "python_single_shot_call_us": float(py_single_us),
            "python_single_shot_samples": py_single_shots,
            "multicore_batch_wall_s": float(dt_mc),
            "multicore_shots_per_s": float(shots / dt_mc),
            "multicore_amortized_us": float((dt_mc / shots) * 1e6),
            "status_true_fraction": float(np.mean(status)),
            "ler": float(np.mean(y_pred != y_true)),
            "bler": float(np.mean(np.any(y_pred != y_true, axis=1))),
        }
        summary["bases"][basis] = basis_summary
        npz_payload[f"{basis}_lat_ns"] = lat_ns
        npz_payload[f"{basis}_tier"] = tier
        npz_payload[f"{basis}_bp_iters"] = bp_iters
        npz_payload[f"{basis}_status"] = status

        ov = basis_summary["overall_streaming"]
        print(
            f"  * {basis}: p50={ov['p50_us']:.1f} us, p95={ov['p95_us']:.1f} us, "
            f"p99={ov['p99_us']:.1f} us, max={ov['max_us']:.1f} us | "
            f"OSD-0 p50={tier_stats['osd0_fallback']['p50_us']:.1f} us"
        )

    np.savez_compressed(os.path.join(out_dir, "latency_samples.npz"), **npz_payload)
    save_json(os.path.join(out_dir, "latency_telemetry.json"), summary)
    return summary


def run_pareto_max_iters(
    cx: stim.Circuit, cz: stim.Circuit, mode: str, seed: int, out_dir: str
) -> dict[str, Any]:
    """Experiment 3: Speed-vs-accuracy Pareto sweep across max_bp_iters at p=0.002."""
    print("\n[3/8] Running max_iters Pareto sweep at p=0.002...")
    iters_list = [5, 10, 15, 20, 25, 30, 50]
    shots = 2000 if mode == "quick" else 5000

    rows = []
    for basis, circ, b_seed in (("X", cx, seed + 20), ("Z", cz, seed + 21)):
        h, l, priors = extract_dem_info(circ, prior_dtype=np.float32)
        sampler = circ.compile_detector_sampler(seed=b_seed)
        dets, y_true = sampler.sample(shots, separate_observables=True)
        dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)
        y_true_u8 = np.asarray(y_true, dtype=np.uint8)

        for max_it in iters_list:
            dec = QldpcDecoder(h, l, priors, max_bp_iters=max_it, bp_alpha=DEFAULT_ALPHA)
            y_pred, _, tier, bp_iters, lat_ns = dec.decode_batch_profiled(dets_u8, warmup_shots=50)
            diff = y_pred != y_true_u8
            ler, ler_lo, ler_hi = wilson_ci(int(np.sum(diff)), int(diff.size))
            bler, bler_lo, bler_hi = wilson_ci(int(np.sum(np.any(diff, axis=1))), shots)
            ler_r, ler_r_lo, ler_r_hi = per_round_rate_with_ci(ler, ler_lo, ler_hi, ROUNDS)
            lat_stats = percentiles_us(lat_ns)
            rows.append(
                {
                    "basis": basis,
                    "max_bp_iters": max_it,
                    "shots": shots,
                    "ler": ler,
                    "ler_ci_lo": ler_lo,
                    "ler_ci_hi": ler_hi,
                    "ler_round": ler_r,
                    "ler_round_ci_lo": ler_r_lo,
                    "ler_round_ci_hi": ler_r_hi,
                    "bler": bler,
                    "bler_ci_lo": bler_lo,
                    "bler_ci_hi": bler_hi,
                    "mean_bp_iters": float(np.mean(bp_iters)),
                    "bp_convergence_rate": float(np.mean(tier == 1)),
                    "osd0_fallback_rate": float(np.mean(tier == 2)),
                    **lat_stats,
                }
            )
            print(
                f"  * {basis} max_iters={max_it:2d}: LER={ler:.4f}, BLER={bler:.4f}, "
                f"mean_lat={lat_stats['mean_us']:.1f} us, p99={lat_stats['p99_us']:.1f} us"
            )

    save_csv(os.path.join(out_dir, "pareto_max_iters.csv"), rows)
    save_json(os.path.join(out_dir, "pareto_max_iters.json"), {"rows": rows})
    return {"pareto_rows": len(rows)}


def run_trapping_sets(
    cx: stim.Circuit, cz: stim.Circuit, mode: str, seed: int, out_dir: str
) -> dict[str, Any]:
    """Experiment 4: Low-p error-floor & trapping-set diagnostics + BP iteration histograms."""
    print("\n[4/8] Running trapping-set & tier-breakdown diagnostics across p...")
    p_values = (
        [0.0005, 0.001, 0.0015, 0.002, 0.003, 0.005, 0.008]
        if mode == "quick"
        else [0.0004, 0.0006, 0.001, 0.0015, 0.002, 0.003, 0.004, 0.006, 0.008]
    )
    shots = 2000 if mode == "quick" else 4000
    cx_clean = cx.without_noise()
    cz_clean = cz.without_noise()

    summary_rows = []
    hist_rows = []

    for idx, p_val in enumerate(p_values):
        for basis, base_clean, raw_circ in (("X", cx_clean, cx), ("Z", cz_clean, cz)):
            circ = raw_circ if abs(p_val - NOMINAL_P) < 1e-12 else apply_si1000_noise(base_clean, p_val)
            h, l, priors = extract_dem_info(circ, prior_dtype=np.float32)
            dec = QldpcDecoder(h, l, priors, max_bp_iters=DEFAULT_BP_ITERS, bp_alpha=DEFAULT_ALPHA)
            sampler = circ.compile_detector_sampler(seed=seed + 300 + idx * 10 + (0 if basis == "X" else 1))
            dets, y_true = sampler.sample(shots, separate_observables=True)
            dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)

            y_pred, _, tier, bp_iters, lat_ns = dec.decode_batch_profiled(dets_u8, warmup_shots=50)
            block_err = np.any(y_pred != np.asarray(y_true, dtype=np.uint8), axis=1)

            m_zero = tier == 0
            m_bp = tier == 1
            m_osd = tier == 2

            osd_stats = percentiles_us(lat_ns[m_osd])
            summary_rows.append(
                {
                    "basis": basis,
                    "p": p_val,
                    "shots": shots,
                    "frac_zero_syndrome": float(np.mean(m_zero)),
                    "frac_bp_converged": float(np.mean(m_bp)),
                    "frac_osd0_fallback": float(np.mean(m_osd)),
                    "mean_bp_iters_converged": float(np.mean(bp_iters[m_bp])) if np.any(m_bp) else 0.0,
                    "osd0_cond_mean_us": osd_stats["mean_us"],
                    "osd0_cond_p50_us": osd_stats["p50_us"],
                    "osd0_cond_p99_us": osd_stats["p99_us"],
                    "bler_given_bp_converged": float(np.mean(block_err[m_bp])) if np.any(m_bp) else 0.0,
                    "bler_given_osd0_fallback": float(np.mean(block_err[m_osd])) if np.any(m_osd) else 0.0,
                }
            )

            for it in range(0, DEFAULT_BP_ITERS + 1):
                cnt_conv = int(np.sum(m_bp & (bp_iters == it)))
                cnt_fail = int(np.sum(m_osd & (bp_iters == it)))
                cnt_zero = int(np.sum(m_zero & (bp_iters == it)))
                if cnt_conv or cnt_fail or cnt_zero:
                    hist_rows.append(
                        {
                            "basis": basis,
                            "p": p_val,
                            "bp_iters": it,
                            "zero_syndrome_count": cnt_zero,
                            "bp_converged_count": cnt_conv,
                            "osd0_fallback_count": cnt_fail,
                        }
                    )

    save_csv(os.path.join(out_dir, "trapping_sets.csv"), summary_rows)
    save_json(os.path.join(out_dir, "trapping_sets.json"), {"rows": summary_rows})
    save_csv(os.path.join(out_dir, "bp_iter_histograms.csv"), hist_rows)
    return {"trapping_rows": len(summary_rows)}


def run_thread_scaling(mode: str, seed: int, out_dir: str) -> dict[str, Any]:
    """Experiment 5: Multi-core Rayon thread scaling & peak RSS memory."""
    print("\n[5/8] Running multi-core thread scaling & RSS memory sweep...")
    max_cpus = os.cpu_count() or 1
    candidates = [1, 2, 4, 6, 8, 12]
    threads_list = [t for t in candidates if t <= max_cpus]
    if max_cpus not in threads_list:
        threads_list.append(max_cpus)
        threads_list.sort()

    batch_size = 5000 if mode == "quick" else 10000
    sub_code = f"""
import json, os, sys, time
import numpy as np
import stim
from qldpc_rs import QldpcDecoder
from scripts.dem_utils import extract_dem_info

cx = stim.Circuit.from_file(os.path.join({REPO_ROOT!r}, "circuits", "X_circuit.stim"))
h, l, p = extract_dem_info(cx, prior_dtype=np.float32)
dec = QldpcDecoder(h, l, p, max_bp_iters={DEFAULT_BP_ITERS}, bp_alpha={DEFAULT_ALPHA})
dets, _ = cx.compile_detector_sampler(seed={seed + 400}).sample({batch_size}, separate_observables=True)
dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)

_ = dec.decode_batch(dets_u8[:100])
t0 = time.perf_counter()
_ = dec.decode_batch(dets_u8)
dt = time.perf_counter() - t0

peak_rss_mb = None
try:
    import psutil
    mi = psutil.Process().memory_info()
    peak_bytes = getattr(mi, "peak_wset", None) or mi.rss
    peak_rss_mb = float(peak_bytes) / (1024.0 * 1024.0)
except Exception:
    try:
        import resource
        ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_rss_mb = float(ru) / (1024.0 * 1024.0 if sys.platform == "darwin" else 1024.0)
    except Exception:
        pass

print("JSON:" + json.dumps({{"wall_s": dt, "peak_rss_mb": peak_rss_mb}}))
"""

    rows = []
    wall_1t = None
    for t in threads_list:
        env = os.environ.copy()
        env["RAYON_NUM_THREADS"] = str(t)
        res = subprocess.run(
            [sys.executable, "-c", sub_code],
            cwd=REPO_ROOT,
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        payload = {}
        for line in res.stdout.splitlines():
            if line.startswith("JSON:"):
                payload = eval_json_line(line[5:])
        wall_s = float(payload["wall_s"])
        if wall_1t is None:
            wall_1t = wall_s
        shots_per_s = batch_size / wall_s
        rounds_per_s = shots_per_s * ROUNDS
        amortized_us = (wall_s / batch_size) * 1e6
        speedup = wall_1t / wall_s
        efficiency = speedup / t
        rows.append(
            {
                "threads": t,
                "batch_size": batch_size,
                "wall_s": wall_s,
                "shots_per_s": shots_per_s,
                "rounds_per_s": rounds_per_s,
                "amortized_us": amortized_us,
                "speedup": speedup,
                "ideal_linear_speedup": float(t),
                "parallel_efficiency": efficiency,
                "peak_rss_mb": payload.get("peak_rss_mb"),
            }
        )
        rss_val = payload.get("peak_rss_mb")
        rss_str = f"{rss_val:.1f} MB" if rss_val is not None else "n/a"
        print(
            f"  * threads={t:2d}: {shots_per_s:7.0f} shots/s ({rounds_per_s:8.0f} rounds/s), "
            f"{amortized_us:6.1f} us/shot, speedup={speedup:.2f}x, rss={rss_str}"
        )

    save_csv(os.path.join(out_dir, "thread_scaling.csv"), rows)
    save_json(os.path.join(out_dir, "thread_scaling.json"), {"batch_size": batch_size, "rows": rows})
    return {"batch_size": batch_size, "rows": rows}


def eval_json_line(raw: str) -> dict[str, Any]:
    import json

    return json.loads(raw)


def run_differential_audit(
    cx: stim.Circuit, cz: stim.Circuit, mode: str, seed: int, out_dir: str
) -> dict[str, Any]:
    """Experiment 6: Shot-by-shot differential agreement audit vs C++ ldpc."""
    print("\n[6/8] Running differential agreement audit vs reference solvers...")
    optional = detect_optional_packages()
    if not HAS_LDPC:
        payload = {
            "available": False,
            "optional_packages": optional,
            "reason": "Optional 'ldpc' package not installed.",
        }
        save_json(os.path.join(out_dir, "differential_audit.json"), payload)
        save_csv(os.path.join(out_dir, "differential_mismatches.csv"), [])
        return payload

    shots = 1500 if mode == "quick" else 3000
    cs_shots = 500 if mode == "quick" else 1500

    summary_rows = []
    mismatch_rows = []

    for basis, circ, b_seed in (("X", cx, seed), ("Z", cz, seed)):
        h, l, priors_f64 = extract_dem_info(circ, prior_dtype=np.float64)
        q_dec = QldpcDecoder(h, l, priors_f64.astype(np.float32), max_bp_iters=DEFAULT_BP_ITERS, bp_alpha=DEFAULT_ALPHA)
        l_dec0 = BpOsdDecoder(
            h,
            channel_probs=priors_f64,
            max_iter=DEFAULT_BP_ITERS,
            bp_method="minimum_sum",
            ms_scaling_factor=DEFAULT_ALPHA,
            osd_method="osd_0",
        )
        l_dec_cs = BpOsdDecoder(
            h,
            channel_probs=priors_f64,
            max_iter=DEFAULT_BP_ITERS,
            bp_method="minimum_sum",
            ms_scaling_factor=DEFAULT_ALPHA,
            osd_method="osd_cs",
            osd_order=10,
        )

        dets, y_true = circ.compile_detector_sampler(seed=b_seed).sample(shots, separate_observables=True)
        dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)
        y_true_u8 = np.asarray(y_true, dtype=np.uint8)

        q_pred, q_stat, q_tier, q_iters, _ = q_dec.decode_batch_profiled(dets_u8, warmup_shots=20)

        matches_osd0 = 0
        cat_counts: dict[str, int] = {}
        for i in range(shots):
            s = dets_u8[i]
            corr0 = l_dec0.decode(s)
            l_pred0 = (l @ corr0) % 2
            if np.array_equal(q_pred[i], l_pred0):
                matches_osd0 += 1
            else:
                l_syn_ok = bool(np.array_equal((h @ corr0) % 2, s))
                tier_val = int(q_tier[i])
                q_ok = bool(np.array_equal(q_pred[i], y_true_u8[i]))
                l_ok = bool(np.array_equal(l_pred0, y_true_u8[i]))
                if tier_val == 2 and bool(q_stat[i]) and l_syn_ok:
                    category = "osd0_tie_break_f32_vs_f64"
                elif tier_val == 1 and bool(q_stat[i]) and l_syn_ok:
                    category = "bp_converged_tie_or_schedule"
                else:
                    category = "syndrome_or_other_divergence"
                cat_counts[category] = cat_counts.get(category, 0) + 1
                mismatch_rows.append(
                    {
                        "basis": basis,
                        "shot_idx": i,
                        "qldpc_tier": tier_val,
                        "qldpc_bp_iters": int(q_iters[i]),
                        "qldpc_status": bool(q_stat[i]),
                        "ldpc_syn_satisfied": l_syn_ok,
                        "qldpc_correct": q_ok,
                        "ldpc_correct": l_ok,
                        "category": category,
                    }
                )

        # Also evaluate OSD-CS-10 subset for higher-order comparison
        cs_preds = np.array([(l @ l_dec_cs.decode(dets_u8[i])) % 2 for i in range(cs_shots)], dtype=np.uint8)
        cs_agree = int(np.sum([np.array_equal(q_pred[i], cs_preds[i]) for i in range(cs_shots)]))
        cs_bler = float(np.mean(np.any(cs_preds != y_true_u8[:cs_shots], axis=1)))
        q_bler_sub = float(np.mean(np.any(q_pred[:cs_shots] != y_true_u8[:cs_shots], axis=1)))

        summary_rows.append(
            {
                "basis": basis,
                "shots_osd0": shots,
                "matches_osd0": matches_osd0,
                "mismatches_osd0": shots - matches_osd0,
                "agreement_osd0_pct": 100.0 * matches_osd0 / shots,
                "mismatch_categories": cat_counts,
                "shots_osd_cs10": cs_shots,
                "agreement_osd_cs10_pct": 100.0 * cs_agree / cs_shots,
                "qldpc_bler_on_cs_subset": q_bler_sub,
                "ldpc_osd_cs10_bler": cs_bler,
            }
        )
        print(
            f"  * {basis}: ldpc OSD-0 agreement = {matches_osd0}/{shots} ({100.0 * matches_osd0 / shots:.2f}%), "
            f"OSD-CS-10 BLER={cs_bler:.4f} vs qldpc-rs={q_bler_sub:.4f}"
        )

    payload = {
        "available": True,
        "optional_packages": optional,
        "bases": summary_rows,
        "total_shots_osd0": sum(r["shots_osd0"] for r in summary_rows),
        "total_matches_osd0": sum(r["matches_osd0"] for r in summary_rows),
        "total_mismatches_osd0": sum(r["mismatches_osd0"] for r in summary_rows),
    }
    save_json(os.path.join(out_dir, "differential_audit.json"), payload)
    save_csv(os.path.join(out_dir, "differential_mismatches.csv"), mismatch_rows)
    return payload


def run_noise_robustness(
    cx: stim.Circuit, cz: stim.Circuit, mode: str, seed: int, out_dir: str
) -> dict[str, Any]:
    """Experiment 7: Miscalibrated-prior robustness at true p=0.002."""
    print("\n[7/8] Running miscalibrated-prior robustness check (0.5x, 1x, 2x)...")
    shots = 2000 if mode == "quick" else 5000
    multipliers = [0.5, 1.0, 2.0]
    rows = []

    for basis, circ, b_seed in (("X", cx, seed + 500), ("Z", cz, seed + 501)):
        h, l, priors_true = extract_dem_info(circ, prior_dtype=np.float32)
        dets, y_true = circ.compile_detector_sampler(seed=b_seed).sample(shots, separate_observables=True)
        dets_u8 = np.ascontiguousarray(dets, dtype=np.uint8)
        y_true_u8 = np.asarray(y_true, dtype=np.uint8)

        for mult in multipliers:
            priors_pert = np.clip(priors_true * mult, 1e-6, 0.499).astype(np.float32)
            dec = QldpcDecoder(h, l, priors_pert, max_bp_iters=DEFAULT_BP_ITERS, bp_alpha=DEFAULT_ALPHA)
            y_pred, _, tier, bp_iters, lat_ns = dec.decode_batch_profiled(dets_u8, warmup_shots=50)
            diff = y_pred != y_true_u8
            ler, ler_lo, ler_hi = wilson_ci(int(np.sum(diff)), int(diff.size))
            bler, bler_lo, bler_hi = wilson_ci(int(np.sum(np.any(diff, axis=1))), shots)
            rows.append(
                {
                    "basis": basis,
                    "prior_multiplier": mult,
                    "shots": shots,
                    "ler": ler,
                    "ler_ci_lo": ler_lo,
                    "ler_ci_hi": ler_hi,
                    "bler": bler,
                    "bler_ci_lo": bler_lo,
                    "bler_ci_hi": bler_hi,
                    "bp_convergence_rate": float(np.mean(tier == 1)),
                    "mean_bp_iters": float(np.mean(bp_iters)),
                    "mean_latency_us": float(np.mean(lat_ns) / 1000.0),
                }
            )
            print(f"  * {basis} prior={mult:.1f}x: LER={ler:.4f}, BLER={bler:.4f}")

    save_csv(os.path.join(out_dir, "noise_robustness.csv"), rows)
    save_json(os.path.join(out_dir, "noise_robustness.json"), {"rows": rows})
    return {"noise_robustness_rows": len(rows)}


def _scalar_gf2_solve_time_us(h: np.ndarray, syndromes: np.ndarray) -> float:
    """Pure-Python/NumPy row-by-row GF(2) echelon check baseline on small sample."""
    m, n = h.shape
    t0 = time.perf_counter()
    for s in syndromes:
        mat = h.copy()
        rhs = s.copy()
        row = 0
        for col in range(n):
            piv = None
            for r in range(row, m):
                if mat[r, col]:
                    piv = r
                    break
            if piv is None:
                continue
            if piv != row:
                mat[[row, piv]] = mat[[piv, row]]
                rhs[row], rhs[piv] = rhs[piv], rhs[row]
            for r in range(m):
                if r != row and mat[r, col]:
                    mat[r] ^= mat[row]
                    rhs[r] ^= rhs[row]
            row += 1
            if row == m:
                break
    return ((time.perf_counter() - t0) / len(syndromes)) * 1e6


def run_code_size_scaling(cx: stim.Circuit, mode: str, seed: int, out_dir: str) -> dict[str, Any]:
    """Experiment 8: Multi-word M > 128 code-size scaling across [[18,4,4]], [[72,12,6]], [[144,12,12]]."""
    print("\n[8/8] Running code-size scaling check (M=35..330, W=1..6 u64 words)...")
    shots = 250 if mode == "quick" else 600
    rng = np.random.default_rng(seed + 600)

    configs: list[dict[str, Any]] = []

    # 1) [[18,4,4]] 5-round phenom (M=35, W=1)
    hz18, lx18, _ = bb_code_matrices(3, 3, [(1, 0), (0, 2), (0, 0)], [(2, 0), (0, 1), (0, 0)])
    h18p, l18p, p18p = build_phenom_memory_matrix(hz18, lx18, rounds=5, p=0.005)
    configs.append({"label": "[[18,4,4]] phenom (5r)", "H": h18p, "L": l18p, "priors": p18p, "p": 0.005, "stim_cx": False})

    # 2) [[18,4,4]] SI1000 circuit (M=70, W=2)
    h18c, l18c, p18c = extract_dem_info(cx, prior_dtype=np.float32)
    configs.append({"label": "[[18,4,4]] SI1000 (5r)", "H": h18c, "L": l18c, "priors": p18c, "p": NOMINAL_P, "stim_cx": True})

    # 3) [[72,12,6]] 5-round phenom (M=150, W=3)
    hz72, lx72, _ = bb_code_matrices(6, 6, [(3, 0), (0, 1), (0, 2)], [(0, 3), (1, 0), (2, 0)])
    h72p, l72p, p72p = build_phenom_memory_matrix(hz72, lx72, rounds=5, p=0.005)
    configs.append({"label": "[[72,12,6]] phenom (5r)", "H": h72p, "L": l72p, "priors": p72p, "p": 0.005, "stim_cx": False})

    # 4) [[144,12,12]] 3-round phenom (M=198, W=4)
    hz144, lx144, _ = bb_code_matrices(12, 6, [(3, 0), (0, 1), (0, 2)], [(0, 3), (1, 0), (2, 0)])
    h144_3, l144_3, p144_3 = build_phenom_memory_matrix(hz144, lx144, rounds=3, p=0.005)
    configs.append({"label": "[[144,12,12]] phenom (3r)", "H": h144_3, "L": l144_3, "priors": p144_3, "p": 0.005, "stim_cx": False})

    # 5) [[144,12,12]] 5-round phenom (M=330, W=6)
    h144_5, l144_5, p144_5 = build_phenom_memory_matrix(hz144, lx144, rounds=5, p=0.005)
    configs.append({"label": "[[144,12,12]] phenom (5r)", "H": h144_5, "L": l144_5, "priors": p144_5, "p": 0.005, "stim_cx": False})

    rows = []
    for cfg in configs:
        h = cfg["H"]
        l = cfg["L"]
        priors = cfg["priors"]
        m, n = h.shape
        k = l.shape[0]
        w_words = (m + 63) // 64

        if cfg["stim_cx"]:
            dets, _ = cx.compile_detector_sampler(seed=seed + 610).sample(shots, separate_observables=True)
            syns = np.ascontiguousarray(dets, dtype=np.uint8)
        else:
            errs = (rng.random((shots, n)) < cfg["p"]).astype(np.uint8)
            syns = np.ascontiguousarray((errs @ h.T) % 2, dtype=np.uint8)

        dec = QldpcDecoder(h, l, priors, max_bp_iters=DEFAULT_BP_ITERS, bp_alpha=DEFAULT_ALPHA)
        _, status, tier, _, lat_ns = dec.decode_batch_profiled(syns, warmup_shots=25)
        lat_all = percentiles_us(lat_ns)

        # Force OSD-0 on non-zero syndromes (max_bp_iters=1) to benchmark pure W-word bit-packed OSD-0 latency
        nz_all = syns[np.any(syns != 0, axis=1)][: min(100, shots)]
        if len(nz_all):
            dec_osd = QldpcDecoder(h, l, priors, max_bp_iters=1, bp_alpha=DEFAULT_ALPHA)
            _, _, _, _, osd_ns = dec_osd.decode_batch_profiled(nz_all, warmup_shots=5)
            lat_osd = percentiles_us(osd_ns)
        else:
            lat_osd = percentiles_us(lat_ns[tier == 2])

        # Scalar NumPy baseline on up to 5 non-zero syndromes
        nz_syns = nz_all[:5]
        scalar_us = _scalar_gf2_solve_time_us(h, nz_syns) if len(nz_syns) else 0.0

        # Analytical TannerGraph + 1 DecoderWorkspace footprint in KB
        nnz = int(np.sum(h))
        graph_ws_kb = (
            nnz * 3 * 8  # edge indices + neighbors
            + (m + n + 2) * 8
            + nnz * 2 * 4  # msg_c_to_v + msg_v_to_c
            + n * 16  # priors + posterior + hard + sorted
            + 2 * m * w_words * 8  # osd_pivot_vectors + osd_transform
        ) / 1024.0

        # Measure isolated-process peak RSS for this code size alone
        rss_mb = None
        try:
            import tempfile
            npz_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".npz")
            npz_tmp.close()
            np.savez(npz_tmp.name, H=h, L=l, priors=priors, syns=syns)
            sub_rss = (
                "import json, numpy as np, psutil; "
                "from qldpc_rs import QldpcDecoder; "
                f"d = np.load({npz_tmp.name!r}); "
                f"dec = QldpcDecoder(d['H'], d['L'], d['priors'], max_bp_iters={DEFAULT_BP_ITERS}, bp_alpha={DEFAULT_ALPHA}); "
                "dec.decode_batch(d['syns']); "
                "mi = psutil.Process().memory_info(); "
                "print(float(getattr(mi, 'peak_wset', None) or mi.rss) / (1024.0 * 1024.0))"
            )
            res_rss = subprocess.run([sys.executable, "-c", sub_rss], cwd=REPO_ROOT, capture_output=True, text=True, check=False)
            os.remove(npz_tmp.name)
            if res_rss.returncode == 0 and res_rss.stdout.strip():
                rss_mb = float(res_rss.stdout.strip().splitlines()[-1])
        except Exception:
            pass

        rows.append(
            {
                "label": cfg["label"],
                "M": m,
                "N": n,
                "k": k,
                "words_per_check": w_words,
                "shots": shots,
                "status_true_pct": float(np.mean(status) * 100.0),
                "osd0_fallback_pct": float(np.mean(tier == 2) * 100.0),
                "p50_us": lat_all["p50_us"],
                "p99_us": lat_all["p99_us"],
                "mean_us": lat_all["mean_us"],
                "osd0_p50_us": lat_osd["p50_us"],
                "osd0_p99_us": lat_osd["p99_us"],
                "scalar_numpy_gf2_us": scalar_us,
                "graph_ws_kb": graph_ws_kb,
                "peak_rss_mb": rss_mb,
            }
        )
        print(
            f"  * {cfg['label']:<25} M={m:3d} N={n:4d} W={w_words}: "
            f"p50={lat_all['p50_us']:7.1f} us, p99={lat_all['p99_us']:7.1f} us, "
            f"status=100%? {np.all(status)}"
        )

    save_csv(os.path.join(out_dir, "code_size_scaling.csv"), rows)
    save_json(os.path.join(out_dir, "code_size_scaling.json"), {"supported": True, "rows": rows})
    return {"supported": True, "rows": rows}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run reproducible qldpc-rs benchmarks and save raw JSON/CSV telemetry.")
    parser.add_argument("--mode", choices=("quick", "full"), default="quick", help="quick (~30s) or full (publication)")
    parser.add_argument("--seed", type=int, default=42, help="Base RNG seed")
    parser.add_argument("--out-dir", type=str, default=None, help="Output directory (defaults to benchmarks/results/<mode>)")
    args = parser.parse_args()

    out_dir = args.out_dir or os.path.join(REPO_ROOT, "benchmarks", "results", args.mode)
    os.makedirs(out_dir, exist_ok=True)

    cx, cz = _load_circuits()
    hx, lx, _ = extract_dem_info(cx, prior_dtype=np.float32)
    hz, lz, _ = extract_dem_info(cz, prior_dtype=np.float32)

    circuit_meta = {
        "code_family": "Bivariate Bicycle",
        "code_params": "[[18, 4, 4]]",
        "reference": "Wang et al., Nature Physics (2026)",
        "rounds": ROUNDS,
        "noise_model": "SI1000",
        "nominal_p": NOMINAL_P,
        "X_circuit": {"M": int(hx.shape[0]), "N": int(hx.shape[1]), "k": int(lx.shape[0]), "nnz": int(np.sum(hx))},
        "Z_circuit": {"M": int(hz.shape[0]), "N": int(hz.shape[1]), "k": int(lz.shape[0]), "nnz": int(np.sum(hz))},
    }
    decoder_meta = {
        "algorithm": "Normalized Min-Sum BP + Bit-Parallel GF(2) OSD-0",
        "schedule": "flooding",
        "default_max_bp_iters": 30,
        "benchmark_max_bp_iters": DEFAULT_BP_ITERS,
        "bp_alpha": DEFAULT_ALPHA,
        "max_llr_clip": 20.0,
    }
    manifest = collect_manifest(mode=args.mode, seed=args.seed, circuit_meta=circuit_meta, decoder_meta=decoder_meta)
    save_json(os.path.join(out_dir, "manifest.json"), manifest)

    t_start = time.perf_counter()
    summary = {
        "manifest": manifest,
        "noise_sweep": run_noise_sweep(cx, cz, args.mode, args.seed, out_dir),
        "latency_telemetry": run_latency_telemetry(cx, cz, args.mode, args.seed, out_dir),
        "pareto_max_iters": run_pareto_max_iters(cx, cz, args.mode, args.seed, out_dir),
        "trapping_sets": run_trapping_sets(cx, cz, args.mode, args.seed, out_dir),
        "thread_scaling": run_thread_scaling(args.mode, args.seed, out_dir),
        "differential_audit": run_differential_audit(cx, cz, args.mode, args.seed, out_dir),
        "noise_robustness": run_noise_robustness(cx, cz, args.mode, args.seed, out_dir),
        "code_size_scaling": run_code_size_scaling(cx, args.mode, args.seed, out_dir),
        "total_wall_s": time.perf_counter() - t_start,
    }
    save_json(os.path.join(out_dir, "summary.json"), summary)
    print(f"\n[+] Benchmark suite ({args.mode}) complete in {summary['total_wall_s']:.2f}s -> {out_dir}")


if __name__ == "__main__":
    main()
