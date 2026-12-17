"""Shared metadata, statistical, circuit, and BB code helpers for qldpc-rs benchmarks."""

from __future__ import annotations

import csv
import datetime as dt
import importlib
import json
import math
import os
import platform
import subprocess
import sys
from typing import Any

import numpy as np
import stim

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)


def get_cpu_model() -> str:
    """Return a clean human-readable CPU model string across Windows/Linux/macOS."""
    if sys.platform == "win32":
        try:
            import winreg

            key_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path) as key:
                val, _ = winreg.QueryValueEx(key, "ProcessorNameString")
                if isinstance(val, str) and val.strip():
                    return " ".join(val.strip().split())
        except Exception:
            pass
    elif sys.platform == "linux":
        try:
            with open("/proc/cpuinfo", "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except Exception:
            pass
    elif sys.platform == "darwin":
        try:
            res = subprocess.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    return platform.processor() or platform.machine() or "unknown"


def get_git_info() -> dict[str, Any]:
    """Return git commit SHA, short SHA, branch, and dirty flag."""
    def _run(args: list[str]) -> str:
        res = subprocess.run(
            ["git"] + args,
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        return res.stdout.strip() if res.returncode == 0 else "unknown"

    full_sha = _run(["rev-parse", "HEAD"])
    short_sha = _run(["rev-parse", "--short", "HEAD"])
    branch = _run(["rev-parse", "--abbrev-ref", "HEAD"])
    status = _run(["status", "--porcelain"])
    return {
        "commit": full_sha,
        "short_sha": short_sha,
        "branch": branch,
        "dirty": bool(status) if status != "unknown" else None,
    }


def get_rustc_version() -> str:
    res = subprocess.run(["rustc", "--version"], capture_output=True, text=True, check=False)
    return res.stdout.strip() if res.returncode == 0 else "unknown"


def detect_optional_packages() -> dict[str, str | None]:
    """Check availability and versions of optional comparison/profiling libraries."""
    out: dict[str, str | None] = {}
    for pkg in ("ldpc", "psutil", "bposd", "bp_lsd", "relay_bp"):
        try:
            mod = importlib.import_module(pkg)
            out[pkg] = getattr(mod, "__version__", "installed")
        except ImportError:
            out[pkg] = None
    return out


def get_core_counts() -> tuple[int | None, int]:
    """Return (physical_cores, logical_cores)."""
    logical = os.cpu_count() or 1
    physical = None
    try:
        import psutil

        physical = psutil.cpu_count(logical=False)
    except Exception:
        pass
    return physical, logical


def collect_manifest(
    *,
    mode: str,
    seed: int,
    circuit_meta: dict[str, Any],
    decoder_meta: dict[str, Any],
) -> dict[str, Any]:
    """Build full reproducibility metadata manifest for a benchmark run."""
    git_info = get_git_info()
    physical_cores, logical_cores = get_core_counts()
    rustflags = os.environ.get("RUSTFLAGS", "")
    tzcnt_note = (
        "target-cpu=native active"
        if "target-cpu=native" in rustflags
        else "default baseline (u64::trailing_zeros lowers to tzcnt/bsf per target)"
    )

    return {
        "schema_version": "1.0",
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "mode": mode,
        "rng_seed": seed,
        "git": git_info,
        "hardware": {
            "os": platform.platform(),
            "system": platform.system(),
            "machine": platform.machine(),
            "cpu_model": get_cpu_model(),
            "physical_cores": physical_cores,
            "logical_cores": logical_cores,
        },
        "toolchain": {
            "rustc": get_rustc_version(),
            "rustflags": rustflags if rustflags else None,
            "rustflags_note": tzcnt_note,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "stim": stim.__version__,
            "optional_packages": detect_optional_packages(),
        },
        "circuits": circuit_meta,
        "decoder": decoder_meta,
    }


def wilson_ci(successes: int | float, n: int, z: float = 1.959963984540054) -> tuple[float, float, float]:
    """Return (p_hat, ci_low, ci_high) using the 95% Wilson score interval."""
    if n <= 0:
        return 0.0, 0.0, 0.0
    p = float(successes) / float(n)
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z / denom) * math.sqrt(max(0.0, (p * (1.0 - p)) / n + (z * z) / (4.0 * n * n)))
    lo = max(0.0, center - half)
    hi = min(1.0, center + half)
    return p, lo, hi


def per_round_rate_with_ci(
    p_total: float, lo_total: float, hi_total: float, rounds: int
) -> tuple[float, float, float]:
    """Convert total rate & Wilson CI to per-round LER_round = 1 - (1 - LER)^(1/R)."""
    if rounds <= 0:
        raise ValueError(f"rounds must be >= 1, got {rounds}")

    def _conv(val: float) -> float:
        clipped = min(max(val, 0.0), 1.0)
        if clipped >= 1.0:
            return 1.0
        return 1.0 - (1.0 - clipped) ** (1.0 / rounds)

    return _conv(p_total), _conv(lo_total), _conv(hi_total)


def percentiles_us(latencies_ns: np.ndarray) -> dict[str, float]:
    """Compute summary latency percentiles in microseconds from nanosecond samples."""
    if latencies_ns.size == 0:
        return {"count": 0, "mean_us": 0.0, "p50_us": 0.0, "p95_us": 0.0, "p99_us": 0.0, "p99_9_us": 0.0, "max_us": 0.0}
    us = latencies_ns.astype(np.float64) / 1000.0
    p50, p95, p99, p999 = np.percentile(us, [50.0, 95.0, 99.0, 99.9])
    return {
        "count": int(us.size),
        "mean_us": float(np.mean(us)),
        "p50_us": float(p50),
        "p95_us": float(p95),
        "p99_us": float(p99),
        "p99_9_us": float(p999),
        "max_us": float(np.max(us)),
    }


def apply_si1000_noise(circuit: stim.Circuit, p: float) -> stim.Circuit:
    """Apply SI1000 circuit-level noise model (Gidney et al. 2021) to a noiseless Stim circuit."""
    num_qubits = circuit.num_qubits
    noisy_circuit = stim.Circuit()
    touched: set[int] = set()
    measured_or_reset: set[int] = set()
    in_use = set(range(num_qubits))

    def add_idle() -> None:
        idle = sorted((in_use - touched))
        if touched and idle:
            noisy_circuit.append("DEPOLARIZE1", idle, p / 10.0)
        waiting = sorted((in_use - measured_or_reset))
        if measured_or_reset and waiting:
            noisy_circuit.append("DEPOLARIZE1", waiting, 2.0 * p)

    for instruction in circuit:
        if isinstance(instruction, stim.CircuitRepeatBlock):
            noisy_body = apply_si1000_noise(instruction.body_copy(), p)
            noisy_circuit.append(stim.CircuitRepeatBlock(instruction.repeat_count, noisy_body))
            continue
        qubits = [t.value for t in instruction.targets_copy() if t.is_qubit_target]
        name = instruction.name
        if name == "TICK":
            add_idle()
            noisy_circuit.append(instruction)
            touched.clear()
            measured_or_reset.clear()
            continue
        if name == "CZ":
            noisy_circuit.append(instruction)
            noisy_circuit.append("DEPOLARIZE2", qubits, p)
        elif name in ("X", "Y", "Z", "H"):
            noisy_circuit.append(instruction)
            noisy_circuit.append("DEPOLARIZE1", qubits, p / 10.0)
        elif name == "R":
            noisy_circuit.append(instruction)
            noisy_circuit.append("X_ERROR", qubits, 2.0 * p)
            measured_or_reset.update(qubits)
        elif name == "M":
            noisy_circuit.append("X_ERROR", qubits, 5.0 * p)
            noisy_circuit.append(instruction)
            measured_or_reset.update(qubits)
        elif name in ("QUBIT_COORDS", "SHIFT_COORDS", "DETECTOR", "OBSERVABLE_INCLUDE"):
            noisy_circuit.append(instruction)
            continue
        touched.update(qubits)
    return noisy_circuit


def gf2_rref(matrix: np.ndarray) -> tuple[np.ndarray, list[int]]:
    """Compute reduced row echelon form over GF(2) and return (rref, pivot_cols)."""
    a = (matrix.copy() % 2).astype(np.uint8)
    rows, cols = a.shape
    pivots: list[int] = []
    r = 0
    for c in range(cols):
        piv = None
        for i in range(r, rows):
            if a[i, c]:
                piv = i
                break
        if piv is None:
            continue
        if piv != r:
            a[[r, piv]] = a[[piv, r]]
        for i in range(rows):
            if i != r and a[i, c]:
                a[i] ^= a[r]
        pivots.append(c)
        r += 1
    return a, pivots


def bb_code_matrices(
    l: int,
    m: int,
    a_terms: list[tuple[int, int]],
    b_terms: list[tuple[int, int]],
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Construct independent-row parity check matrix Hz_ind, Hx_ind, and X-logicals Lx."""
    n_half = l * m

    def shift_mat(dx: int, dy: int) -> np.ndarray:
        p = np.zeros((n_half, n_half), dtype=np.uint8)
        for i in range(l):
            for j in range(m):
                row = i * m + j
                col = ((i + dx) % l) * m + ((j + dy) % m)
                p[row, col] = 1
        return p

    a = np.zeros((n_half, n_half), dtype=np.uint8)
    for dx, dy in a_terms:
        a ^= shift_mat(dx, dy)
    b = np.zeros((n_half, n_half), dtype=np.uint8)
    for dx, dy in b_terms:
        b ^= shift_mat(dx, dy)

    hx = np.hstack([a, b]) % 2
    hz = np.hstack([b.T, a.T]) % 2

    # X-type logicals in ker(Hz) \ rowspace(Hx)
    n = hz.shape[1]
    az, piv_z = gf2_rref(hz)
    free_z = [c for c in range(n) if c not in piv_z]
    ker_z = []
    for f in free_z:
        vec = np.zeros(n, dtype=np.uint8)
        vec[f] = 1
        for r_idx, p_col in enumerate(piv_z):
            vec[p_col] = az[r_idx, f]
        ker_z.append(vec)
    ax, piv_x = gf2_rref(hx)
    logicals = []
    for vec in ker_z:
        w = vec.copy()
        for r_idx, p_col in enumerate(piv_x):
            if w[p_col]:
                w ^= ax[r_idx]
        if np.any(w):
            logicals.append(w)
    l_rref, l_piv = gf2_rref(np.array(logicals, dtype=np.uint8))
    lx = np.ascontiguousarray(l_rref[: len(l_piv)], dtype=np.uint8)

    _, piv_rows = gf2_rref(hz.T)
    hz_ind = np.ascontiguousarray(hz[piv_rows], dtype=np.uint8)
    return hz_ind, lx, np.ascontiguousarray(hx, dtype=np.uint8)


def build_phenom_memory_matrix(
    h_ind: np.ndarray, l_mat: np.ndarray, rounds: int, p: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Build multi-round phenomenological memory (H, L, priors) with R*m_ind checks."""
    m_ind, n = h_ind.shape
    k = l_mat.shape[0]
    m_total = rounds * m_ind
    n_data = rounds * n
    n_meas = (rounds - 1) * m_ind
    n_total = n_data + n_meas

    h_full = np.zeros((m_total, n_total), dtype=np.uint8)
    l_full = np.zeros((k, n_total), dtype=np.uint8)
    for r in range(rounds):
        r0, r1 = r * m_ind, (r + 1) * m_ind
        c0, c1 = r * n, (r + 1) * n
        h_full[r0:r1, c0:c1] = h_ind
        l_full[:, c0:c1] = l_mat
    for r in range(rounds - 1):
        col0 = n_data + r * m_ind
        row_a = r * m_ind
        row_b = (r + 1) * m_ind
        idx = np.arange(m_ind)
        h_full[row_a + idx, col0 + idx] = 1
        h_full[row_b + idx, col0 + idx] = 1

    priors = np.full(n_total, p, dtype=np.float32)
    return np.ascontiguousarray(h_full), np.ascontiguousarray(l_full), priors


def save_json(path: str, payload: Any) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)


def save_csv(path: str, rows: list[dict[str, Any]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not rows:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write("")
        return
    fieldnames = list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
