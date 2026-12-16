# DOCUMENTATION SET 1: PROJECT STRUCTURE, WORKFLOW, AND USAGE MANUAL

**Project**: `qldpc-rs` — BP+OSD-0 Decoder for qLDPC Codes (Research/Simulation)  
**Crate Name**: `qldpc_rs` (v0.1.0)  
**Target Architecture**: Bivariate Bicycle qLDPC Codes under Circuit-Level SI1000 Noise  
**Author**: Sridatta Veladi  
**Document Location**: `docs/DOCUMENTATION_SET_1_WORKFLOW_AND_USAGE.md`  
**Document Revision**: 1.0.0 (Production Release)

---

## Table of Contents

1. [Executive Overview & Project Mission](#1-executive-overview--project-mission)
   - 1.1 High-Performance qLDPC Decoding in Rust
   - 1.2 Core Architectural Principles & Systems Philosophy
   - 1.3 Key Performance & Accuracy Indicators
2. [Complete Repository Layout & File Inventory](#2-complete-repository-layout--file-inventory)
   - 2.1 Workspace Directory Topology
   - 2.2 Verification Scripts & Benchmarking Infrastructure
   - 2.3 The `qldpc-rs` Native Rust Crate
   - 2.4 Bundled Quantum Circuits & Benchmark Figure Assets
   - 2.5 Master File and Component Inventory Table
3. [Crate Architecture & Module Responsibilities](#3-crate-architecture--module-responsibilities)
   - 3.1 Architectural Decomposition Overview
   - 3.2 `src/lib.rs`: Crate Root and PyO3 Module Gateway
   - 3.3 `src/tanner.rs`: Dual CSR/CSC Graph & Zero-Allocation Memory Workspace
   - 3.4 `src/bp.rs`: Normalized Min-Sum Belief Propagation Engine
   - 3.5 `src/osd.rs`: Bit-Parallel GF(2) OSD-0 Post-Processing Solver
   - 3.6 `src/decoder.rs`: Top-Level Hybrid BP-OSD Orchestrator & Concurrency Model
   - 3.7 `src/py_api.rs`: Zero-Copy Python Bridge & Strict Defensive Validation
4. [End-to-End Execution Workflows](#4-end-to-end-execution-workflows)
   - 4.1 Single-Shot Decoding Pipeline Flow
   - 4.2 Multi-Core Batch Parallel Decoding Flow
   - 4.3 Thread-Local Workspace Lifecycle & Dynamic Reallocation Safety
   - 4.4 Data Transformation Sequence Diagrams (ASCII & Mermaid)
   - 4.5 Three-Tiered Decoding Decision Workflow
5. [Step-by-Step Installation & Compilation Guide](#5-step-by-step-installation--compilation-guide)
   - 5.1 System Prerequisites & Toolchain Verification
   - 5.2 Compiling the Standalone Native Rust Crate (`cargo build`)
   - 5.3 Building & Installing Python Wheels via Maturin
   - 5.4 Release Optimization Flags in `Cargo.toml`
   - 5.5 Verification of Installed Artifacts
6. [Comprehensive Usage Guide](#6-comprehensive-usage-guide)
   - 6.1 Python High-Level API (Stim DEM Ingestion & Batch Decoding)
   - 6.2 Native Rust API (Standalone Direct Graph & Decoder Construction)
   - 6.3 Batch Processing & Stim DEM Workflow
   - 6.4 Multi-Round Error Rate Analysis (`scripts/per_round_rate.py`)
7. [Verification & Benchmark Execution Guide](#7-verification--benchmark-execution-guide)
   - 7.1 Executing Native Rust Unit Tests (`cargo test`)
   - 7.2 Executing Python API Validation Tests (`pytest`)
   - 7.3 Executing the Automated Claim Verification Suite (`verify_claims.py`)
   - 7.4 Executing Multi-Thread Scaling Sweeps (`benchmark_threads.py`)
   - 7.5 Regenerating Dynamic Publication Figures (`benchmark_plots.py`)
   - 7.6 Cross-Checking Correctness Against Joschka Roffe's C++ `ldpc`
   - 7.7 Automated Cross-Platform Continuous Integration Matrix (GitHub Actions)
8. [Complete API Reference Manual](#8-complete-api-reference-manual)
   - 8.1 Python Module: `qldpc_rs`
   - 8.2 Native Rust Module: `qldpc_rs::tanner`
   - 8.3 Native Rust Module: `qldpc_rs::bp`
   - 8.4 Native Rust Module: `qldpc_rs::osd`
   - 8.5 Native Rust Module: `qldpc_rs::decoder`
   - 8.6 Defensive Invariants, Constraint Rules, and Error Matrix

---

## 1. Executive Overview & Project Mission

### 1.1 High-Performance qLDPC Decoding in Rust

Quantum Low-Density Parity-Check (qLDPC) codes represent a transformative paradigm in quantum error correction (QEC). Unlike planar surface codes, which require physical qubit overhead scaling quadratically ($O(d^2)$) to encode a constant number of logical qubits, qLDPC codes—such as bivariate bicycle codes—exhibit non-zero asymptotic encoding rates ($k/n > 0$) while maintaining macroscopic code distances. However, unlocking this spatial efficiency imposes severe algorithmic hurdles on the classical decoding subsystem:

1. **High Check Degrees**: Under realistic circuit-level detector error models (DEM), parity check nodes couple to dozens or hundreds of error mechanisms (e.g., maximum check degree $d_c = 216$, mean $d_c \approx 152$ in the $[[18,4,4]]$ code), inducing severe numerical saturation in traditional Sum-Product belief propagation.
2. **Dense Short Cycles & Pseudocodewords**: Bivariate bicycle Tanner graphs contain numerous cycles of length 4 and 6. Standard belief propagation (BP) stalls on non-convergent limit cycles or trapping sets on over 50% of non-trivial error syndromes.
3. **Execution Latency Budgets**: Superconducting quantum processors operate with qubit coherence times $T_1, T_2 \sim 10\text{--}100\,\mu\text{s}$. Offline batch verification, Monte Carlo threshold estimation, and near-real-time syndrome processing demand classical decoders that execute in sub-millisecond timescales without non-deterministic memory allocator pauses.

The `qldpc-rs` project was engineered from the ground up in pure Rust (with zero external C/C++ dependencies) to deliver an industrial-grade, zero-allocation, sub-millisecond decoding engine. It specifically targets the experimental $[[18,4,4]]$ bivariate bicycle code published by Wang et al. in *Nature Physics* (2026) under the standard superconducting SI1000 circuit-level noise model ($p = 0.002$).

```
┌────────────────────────────────────────────────────────────────────────────────┐
│                       PROJECT MISSION: qldpc-rs                                │
├────────────────────────────────────────────────────────────────────────────────┤
│  • Sub-millisecond single-core execution latency (~700–890 µs/shot)            │
│  • Batch-parallel multi-core scaling (~6,800–7,750 shots/s on 12 threads)    │
│  • True zero-heap-allocation hot loop via thread-local DecoderWorkspace        │
│  • Bit-parallel GF(2) linear algebra leveraging CPU 64-bit SIMD/XOR bit-scans  │
│  • Normalized Min-Sum BP (α = 0.625) with Order-0 Ordered Statistics Decoding  │
│  • 100% deterministic, reproducible, bit-for-bit verified corrections         │
│  • Strict defensive boundary validation for mission-critical QEC pipelines     │
└────────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Core Architectural Principles & Systems Philosophy

The architecture of `qldpc-rs` is governed by four strict systems engineering principles:

1. **True Zero-Allocation Hot Path**: Dynamic memory allocation (`malloc`, `free`, `Vec::new()`, heap resizing) inside the core decoding loop introduces non-deterministic allocator locks, page faults, and cache eviction. `qldpc-rs` isolates all working buffers, LLR vectors, message arrays, and bit-matrices within a reusable `DecoderWorkspace`. In steady-state batch decoding, single-shot decoding executes with **exactly 0 heap allocations**.
2. **Bit-Parallel GF(2) Arithmetic**: Parity-check columns and syndrome vectors are packed into contiguous 64-bit unsigned integers (`u64`). Vector additions over $\text{GF}(2)$ collapse into single-cycle hardware XOR operations (`^=`). Pivot searching executes in single CPU clock cycles via hardware bit-scan intrinsics (`trailing_zeros` mapping to x86 `TZCNT`/`BSF` or ARM `CLZ`).
3. **Normalized Min-Sum with Two-Minimum Tracking**: Rather than evaluating computationally prohibitive transcendental functions ($\tanh$, $\text{atanh}$) across high-degree checks, check node updates utilize the Min-Sum approximation scaled by $\alpha = 0.625$ ($5/8$). Check message magnitudes are calculated in $O(d_c)$ time by tracking only the first two minima ($\min_1, \min_2$) and the cumulative sign product.
4. **Lock-Free Dynamic Work-Stealing Parallelism**: Parallel execution across syndrome batches is orchestrated via Rayon's work-stealing scheduler. To prevent lock contention and eliminate synchronization overhead, each OS worker thread maintains its own thread-local `DecoderWorkspace` via `thread_local!`.

### 1.3 Key Performance & Accuracy Indicators

Empirically validated on an Intel Core i5-13420H architecture (12 logical processors) and independently verified against Joschka Roffe's reference C++ `ldpc` library:

| Metric Category | Metric | Baseline (All-Zeros) | `qldpc-rs` Decoder | Measured Improvement |
| :--- | :--- | :--- | :--- | :--- |
| **Error Rate** | **Bit-Level LER (Observable MAE)** | 0.2858 (28.58%) | **0.0579 (5.79%)** | **79.75% error reduction** |
| **Error Rate** | **Block-Level BLER (Frame Error Rate)**| 0.5759 (57.59%) | **0.1054 (10.54%)** | **81.70% error reduction** |
| **Latency** | **Single-Core Latency (1 Thread)** | — | **~0.7–1.7 ms / shot** | Author-measured (varies by machine & load) |
| **Throughput** | **Multi-Core Throughput (12 Threads)** | — | **~6,800–7,750 shots / second** | Author-measured on i5-13420H CPU |
| **Scaling** | **Parallel Speedup (1T $\to$ 12T)** | 1.00× (1,341 s/s) | **5.75× (7,709 s/s)** | Dynamic Rayon load balancing |
| **Algorithmic** | **BP Convergence Fraction** | — | **~42% of shots** | Converges in 2–8 iterations (~216 µs) |
| **Algorithmic** | **OSD-0 Fallback Fraction** | — | **~54% of shots** | Resolves trapping sets (~1.7 ms) |
| **Algorithmic** | **Zero-Syndrome Fast Path** | — | **~3% of shots** | Short-circuits in $< 1\,\mu\text{s}$ |
| **Fidelity** | **Agreement with C++ `ldpc`** | — | **99.97–99.98% (5,998–5,999 / 6,000)** | Varies slightly by platform & Stim version |

---

## 2. Complete Repository Layout & File Inventory

### 2.1 Workspace Directory Topology

The project is organized as a clean, self-contained Rust + Python library repository (`qldpc-rs`):

```
qldpc-rs/
├── .github/
│   ├── REPO_SETTINGS.md                  # Suggested tags and repository description
│   └── workflows/
│       └── ci.yml                        # GitHub Actions matrix (Ubuntu/Windows/macOS, Python 3.11/3.12)
├── Cargo.toml                            # Rust crate manifest, dependencies & release profile
├── pyproject.toml                        # Maturin build configuration for Python wheels
├── CITATION.cff                          # Formal academic software citation
├── LICENSE                               # Standard MIT License
├── README.md                             # Engine documentation, benchmarks & usage guides
├── verify_claims.py                      # Self-contained automated claim verification suite
├── benchmark_threads.py                  # Multi-core thread sweep & scaling profiler
├── benchmark_plots.py                    # Publication-grade plot regeneration suite
├── circuits/                             # Bundled [[18,4,4]] experimental circuits
│   ├── X_circuit.stim                    # X-basis memory circuit (SI1000, 5 rounds)
│   └── Z_circuit.stim                    # Z-basis memory circuit (SI1000, 5 rounds)
├── figures/                              # 300-DPI publication diagrams & benchmark plots
│   ├── system_architecture.png           # 7-stage end-to-end system architecture (PNG)
│   ├── system_architecture.svg           # Scalable vector graphics architecture (SVG)
│   ├── system_workflow.png               # Three-tiered decoding decision cascade (PNG)
│   ├── system_workflow.svg               # Scalable vector graphics workflow (SVG)
│   ├── ler_benchmark.png                 # Bit LER and Block BLER bar comparisons
│   ├── ler_vs_noise.png                  # Sub-threshold error suppression vs physical p
│   ├── latency_scaling.png               # Throughput and latency vs batch size
│   └── thread_scaling.png                # Rayon thread scaling curve (1 to 12 threads)
├── scripts/                              # Utility scripts & verification tools
│   ├── check_no_todo.py                  # CI branch sanity checker
│   ├── compare_osd_orders.py             # Differential benchmark vs ldpc OSD-0 & OSD-CS 7
│   ├── per_round_rate.py                 # Multi-round to per-round error rate analytical converter
│   ├── generate_architecture_diagram.py  # 300-DPI systems architecture diagram generator
│   ├── generate_workflow_diagram.py      # 300-DPI tiered workflow diagram generator
│   └── verify_diagram_artifacts.py       # Automated orientation, dimensions & encoding verifier
├── src/                                  # Pure Rust Source Code
│   ├── lib.rs                            # Crate root & PyO3 module definition
│   ├── tanner.rs                         # TannerGraph (CSR/CSC) & DecoderWorkspace
│   ├── bp.rs                             # Normalized Min-Sum Belief Propagation engine
│   ├── osd.rs                            # Bit-parallel GF(2) OSD-0 linear solver
│   ├── decoder.rs                        # Hybrid QldpcDecoder & Rayon parallel dispatcher
│   └── py_api.rs                         # PyO3 C-contiguous zero-copy Python wrapper
└── tests/                                # Test Suites
    ├── data/                             # Platform-independent golden references
    │   ├── x_syndromes.npy               # 2,000 fixed syndrome vectors
    │   └── x_expected.sha256             # Golden SHA-256 hash reference
    ├── test_decoder.rs                   # Native Rust unit tests (Cargo test runner)
    ├── test_decoding.py                  # Decoding correctness suite (Repetition, Stim, Word boundaries)
    ├── test_golden.py                    # Platform-independent golden hash verification
    ├── test_py_api.py                    # Python API defensive validation suite (Pytest)
    └── cross_check_ldpc.py               # Bit-for-bit validation against C++ ldpc
```

### 2.2 Verification Scripts & Benchmarking Infrastructure

The repository provides automated tools for reproducible verification and benchmarking:
- **`verify_claims.py`**: Executes an end-to-end automated claim verification suite validating error suppression (>78%), single-core latency (~0.7-1.7 ms), multi-core throughput (~6,800-7,750 shots/s), determinism, and API validation.
- **`benchmark_threads.py`**: Measures Rayon concurrency scaling across 1, 2, 4, 8, and 12 threads on batch workloads.
- **`scripts/compare_osd_orders.py`**: Compares `qldpc-rs` (OSD-0) against Joschka Roffe's C++ `ldpc` package (OSD-0 and OSD-CS order 7) across 3,000 shots.
- **`scripts/per_round_rate.py`**: Converts multi-round logical error rates to approximate per-round error rates using the analytical flip probability formula.

### 2.3 The `qldpc-rs` Native Rust Crate

The core decoding logic resides entirely within `qldpc-rs/`. It is structured as a dual-target Rust project:
- **`cdylib`**: Compiles into a native shared library (`.pyd` on Windows, `.so` on Linux) exposing the `qldpc_rs` Python C-extension module.
- **`rlib`**: Compiles into a native Rust static library enabling direct linking into other Rust binaries or test harnesses without Python runtime dependencies.

### 2.4 Bundled Quantum Circuits & Benchmark Figure Assets

The crate vendors two self-contained experimental circuits in `qldpc-rs/circuits/`:
- **`X_circuit.stim`**: 32 qubits, 70 detectors, 4 logical observables, 102 ticks, 128 `DEPOLARIZE1`, 35 `DEPOLARIZE2`, 35 `CZ`. Generates an $H_X$ parity check matrix of dimension $70 \times 2,470$ (10,654 non-zero entries, density 6.16%) with full row rank 70 over $\text{GF}(2)$.
- **`Z_circuit.stim`**: 32 qubits, 70 detectors, 4 logical observables, 100 ticks, 123 `DEPOLARIZE1`, 35 `DEPOLARIZE2`, 35 `CZ`. Generates an $H_Z$ parity check matrix of dimension $70 \times 2,465$ (10,632 non-zero entries, density 6.16%) with full row rank 70 over $\text{GF}(2)$.

High-resolution benchmark figures are generated in `qldpc-rs/figures/`:
- **`ler_benchmark.png`**: Dual-metric bar plot contrasting baseline vs `qldpc-rs` for Bit LER and Block BLER.
- **`ler_vs_noise.png`**: Sub-threshold error suppression curves across $p \in [0.0005, 0.004]$.
- **`latency_scaling.png`**: Throughput and latency scaling across batch sizes from 500 to 10,000 shots.
- **`thread_scaling.png`**: Multi-core Rayon scaling curves comparing measured throughput against ideal linear speedup across 1 to 12 threads.

### 2.5 Master File and Component Inventory Table

| Relative Path | Component / Layer | Primary Language | Role & Architectural Responsibilities |
| :--- | :--- | :--- | :--- |
| `qldpc-rs/Cargo.toml` | Build Configuration | TOML | Defines crate metadata, dependencies (`rayon`, `ndarray`, `pyo3`, `numpy`), feature flags, and maximum release profile optimizations (`opt-level=3`, `lto="thin"`, `codegen-units=1`, `panic="abort"`). |
| `qldpc-rs/pyproject.toml` | Packaging | TOML | Maturin build backend configuration, Python package metadata, Python $\ge 3.10$ requirement. |
| `qldpc-rs/src/lib.rs` | Crate Root | Rust | Crate root exposing internal modules (`bp`, `decoder`, `osd`, `tanner`) and declaring the `#[pymodule] qldpc_rs` PyO3 entry point. |
| `src/tanner.rs` | Graph & Memory | Rust | Defines `TannerGraph` (CSR for checks, CSC for variables, prior LLR initialization, incident observable lists) and `DecoderWorkspace` (pre-allocated reusable scratchpad for zero-allocation decoding). |
| `src/bp.rs` | Decoding Engine | Rust | Implements `BpDecoder` executing Normalized Min-Sum Belief Propagation ($\alpha = 0.625$, clipping $\pm 20.0$, two-minimum tracking, early syndrome parity verification). |
| `src/osd.rs` | Linear Solver | Rust | Implements `Osd0Decoder` executing bit-parallel GF(2) Order-0 Ordered Statistics Decoding with 64-bit word packing, hardware bit-scan pivoting (`trailing_zeros`), and direct observable projection. |
| `src/decoder.rs` | Orchestrator | Rust | Implements `QldpcDecoder`. Coordinates zero-syndrome fast-path, BP execution, OSD-0 fallback, and multi-threaded Rayon batch parallelization with thread-local workspace reuse and dynamic resizing guards. |
| `src/py_api.rs` | Python Bridge | Rust | Implements `PyQldpcDecoder` PyO3 0.29 class. Validates C-contiguity, binary $\{0,1\}$ values, array dimensions, parameter bounds, and releases the Python GIL (`py.detach`) during multi-threaded batch decoding. |
| `qldpc-rs/verify_claims.py` | Verification | Python | Automated benchmark and correctness verification suite evaluating accuracy (Claim 1), latency (Claim 2A), multi-core throughput (Claim 2B), determinism (Claim 3), and API safety (Claim 4). |
| `qldpc-rs/benchmark_threads.py` | Profiling | Python | Sweeps `RAYON_NUM_THREADS` (1 to 12), measures wall-clock time and throughput, evaluates parallel speedup and efficiency, and plots `thread_scaling.png`. |
| `qldpc-rs/benchmark_plots.py` | Visualization | Python | Dynamically samples quantum circuits and regenerates publication-quality 300-DPI benchmark figures (`ler_benchmark.png`, `ler_vs_noise.png`, `latency_scaling.png`). |
| `qldpc-rs/figures/system_architecture.png` | Architecture Asset | PNG | 300-DPI high-resolution end-to-end 7-stage systems architecture diagram (Stim DEM -> CSR/CSC -> Min-Sum BP -> OSD-0 -> Rayon -> Output). |
| `qldpc-rs/figures/system_architecture.svg` | Vector Graphic | SVG | Scalable vector graphic of the full systems architecture. |
| `qldpc-rs/figures/system_workflow.png` | Workflow Asset | PNG | 300-DPI publication graphic of the three-tiered decoding decision cascade (Zero-Syndrome Fast Path -> Min-Sum BP -> Bit-Parallel OSD-0). |
| `qldpc-rs/figures/system_workflow.svg` | Vector Graphic | SVG | Scalable vector graphic of the three-tiered decoding decision cascade. |
| `qldpc-rs/scripts/generate_architecture_diagram.py` | Asset Generator | Python | Standalone script producing publication-grade architecture PNG (6000x3660) and SVG. |
| `qldpc-rs/scripts/generate_workflow_diagram.py` | Asset Generator | Python | Standalone script producing publication-grade tiered workflow PNG (4800x3300) and SVG. |
| `qldpc-rs/scripts/verify_diagram_artifacts.py` | Quality Assurance | Python | Automated assertion suite verifying dimensions, 300-DPI density, dark header orientation, and Unicode encoding across all diagrams. |
| `.github/workflows/ci.yml` | CI / DevOps | YAML | Automated GitHub Actions CI workflow testing formatting, clippy, `cargo audit`, native Rust cargo tests, Maturin wheel compilation, pytest suite, golden hash check, claims verification, and dry-run plots across Ubuntu, Windows, and macOS runners. |
| `tests/test_decoder.rs` | Native Tests | Rust | Unit tests executed via `cargo test` (`5` tests). Verifies zero-syndrome handling, dynamic workspace resizing, 5-bit repetition single faults, forced OSD-0 fallback, and multi-word OSD-0. |
| `tests/test_py_api.py` | Unit Tests | Python | Pytest API validation suite (`26` tests). Asserts rejection of non-binary matrices/syndromes, non-C-contiguous buffers, dimension mismatches, parameter bounds, and `return_status=True`. |
| `tests/cross_check_ldpc.py` | Cross-Check | Python | Validates `qldpc-rs` against Joschka Roffe's C++ `ldpc` package across 6,000 independent circuit shots (5,998–5,999/6,000 agreement). |
| `verify_claims.py` | Claim Verification | Python | Automated verification suite validating error rate reductions, throughput, determinism, and API defensive bounds. |
| `scripts/compare_osd_orders.py` | Differential Testing | Python | Differential benchmark comparing qldpc-rs against C++ ldpc OSD-0 and OSD-CS order 7. |

---

## 3. Crate Architecture & Module Responsibilities

### 3.1 Architectural Decomposition Overview

The `qldpc-rs` architecture cleanly separates sparse graph topology, belief propagation mathematics, bit-parallel Galois field linear algebra, parallel thread orchestration, and Python FFI boundaries into decoupled, single-responsibility modules:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                          qldpc-rs MODULE TOPOLOGY                           │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│   [ Python Caller / Scientific Simulation / Stim Pipeline ]                 │
│                                │                                            │
│                                ▼                                            │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │ py_api.rs: PyQldpcDecoder (PyO3)                                    │   │
│   │   • C-Contiguity Enforcement & Binary {0,1} Validation             │   │
│   │   • Python GIL Release (py.detach)                                  │   │
│   └────────────────────────────┬────────────────────────────────────────┘   │
│                                │                                            │
│                                ▼                                            │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │ decoder.rs: QldpcDecoder (Rayon Parallel Orchestrator)              │   │
│   │   • Batch chunking (par_chunks_exact_mut)                           │   │
│   │   • Thread-local workspace caching & dimension guard                │   │
│   │   • Zero-syndrome instant bypass (< 1 µs)                           │   │
│   └─────────────────┬─────────────────────────────────┬─────────────────┘   │
│                     │                                 │                     │
│                     ▼                                 ▼                     │
│   ┌──────────────────────────────────┐ ┌────────────────────────────────┐   │
│   │ bp.rs: BpDecoder                 │ │ osd.rs: Osd0Decoder            │   │
│   │   • Normalized Min-Sum (α=0.625) │ │   • GF(2) 64-bit word packing  │   │
│   │   • Two-pass 2-min tracking      │ │   • Hardware bit-scan pivoting │   │
│   │   • Early syndrome parity check  │ │   • Residual syndrome reduction│   │
│   └─────────────────┬────────────────┘ └────────────────┬───────────────┘   │
│                     │                                   │                   │
│                     └─────────────────┬─────────────────┘                   │
│                                       │                                     │
│                                       ▼                                     │
│   ┌─────────────────────────────────────────────────────────────────────┐   │
│   │ tanner.rs: TannerGraph & DecoderWorkspace                           │   │
│   │   • Dual CSR (checks) / CSC (variables) sparse memory topology      │   │
│   │   • Unified edge indexing (e ∈ [0, E))                              │   │
│   │   • Reusable scratchpad with zero heap allocations in hot loop      │   │
│   └─────────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

### 3.2 `src/lib.rs`: Crate Root and PyO3 Module Gateway

`lib.rs` acts as the crate entry point. It exports the core internal Rust modules and conditionally compiles the PyO3 Python module bindings when the `python` cargo feature is active.

```rust
pub mod bp;
pub mod decoder;
pub mod osd;
pub mod tanner;

#[cfg(feature = "python")]
pub mod py_api;

#[cfg(feature = "python")]
use pyo3::prelude::*;

#[cfg(feature = "python")]
#[pymodule]
fn qldpc_rs(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<py_api::PyQldpcDecoder>()?;
    Ok(())
}
```

**Key Architectural Invariants**:
- Exposes `TannerGraph`, `DecoderWorkspace`, `BpDecoder`, `Osd0Decoder`, and `QldpcDecoder` as native public Rust APIs when consumed as an `rlib`.
- Compiles the PyO3 C-extension class `PyQldpcDecoder` (exported to Python as `qldpc_rs.QldpcDecoder`) under the `python` feature flag.

---

### 3.3 `src/tanner.rs`: Dual CSR/CSC Graph & Zero-Allocation Memory Workspace

The `tanner.rs` module manages the bipartite graph topology of the quantum code and encapsulates the reusable memory workspace.

#### 3.3.1 `TannerGraph` Struct Definition

```rust
#[derive(Clone, Debug)]
pub struct TannerGraph {
    pub num_checks: usize,
    pub num_vars: usize,
    pub num_edges: usize,
    pub num_obs: usize,
    pub words_per_check: usize, // (num_checks + 63) / 64

    // CSR structure for Check Nodes (checks -> incident variable nodes)
    pub check_offsets: Vec<usize>,
    pub check_neighbors: Vec<usize>,
    pub check_edge_indices: Vec<usize>,

    // CSC structure for Variable Nodes (variables -> incident check nodes)
    pub var_offsets: Vec<usize>,
    pub var_neighbors: Vec<usize>,
    pub var_edge_indices: Vec<usize>,

    // Prior log-likelihood ratios: lambda_v = ln((1 - p_v) / p_v)
    pub prior_llrs: Vec<f32>,

    // Logical Observable Matrix L (k x n)
    pub obs_incident_vars: Vec<Vec<usize>>,
}
```

**Fields & Responsibilities**:
- `words_per_check`: Pre-calculated word count $\lceil M/64 \rceil$. For $[[18,4,4]]$ where $M = 70$, `words_per_check = 2`.
- `check_offsets`, `check_neighbors`, `check_edge_indices`: Compressed Sparse Row (CSR) representation mapping check $c$ to its incident variables $v \in N(c)$ and corresponding edge handles $e \in [0, E)$.
- `var_offsets`, `var_neighbors`, `var_edge_indices`: Compressed Sparse Column (CSC) representation mapping variable $v$ to its incident checks $c \in N(v)$ and corresponding edge handles $e \in [0, E)$.
- `prior_llrs`: Channel log-likelihood ratios $\lambda_v = \ln\left(\frac{1 - p_v}{p_v}\right)$. Probabilities are clamped to $[10^{-12}, 1 - 10^{-12}]$ during initialization to prevent $\pm \infty$ floating-point values.
- `obs_incident_vars`: Incident variable indices (sorted in ascending order) for each of the $K$ logical observables from matrix $L$.

#### 3.3.2 Unified Edge Indexing
In belief propagation, check-to-variable messages and variable-to-check messages are defined on the edges of the Tanner graph. Rather than maintaining separate pointer graphs or map lookups, `TannerGraph` assigns each non-zero element $(c, v)$ in $H$ a contiguous integer index $e \in \{0, 1, \dots, E - 1\}$. Both `check_edge_indices` and `var_edge_indices` store these identical handles. Consequently, message arrays (`msg_c_to_v`, `msg_v_to_c`) are stored as flat 1D vectors indexed directly by $e$, ensuring 100% L1/L2 cache locality and predictable hardware prefetching.

#### 3.3.3 `DecoderWorkspace` Struct & Zero-Allocation Scratchpad

```rust
pub struct DecoderWorkspace {
    pub msg_c_to_v: Vec<f32>,
    pub msg_v_to_c: Vec<f32>,
    pub posterior_llrs: Vec<f32>,
    pub hard_decisions: Vec<u8>,
    pub calculated_syndrome: Vec<u8>,
    pub sorted_indices: Vec<usize>,

    // Pre-allocated OSD workspace
    pub osd_basis_cols: Vec<usize>,
    pub osd_pivot_vectors: Vec<u64>,
    pub osd_transform: Vec<u64>,
    pub osd_pivot_assigned: Vec<bool>,
    pub osd_pivot_to_basis_idx: Vec<usize>,
    pub osd_syn_comb: Vec<u64>,
    pub osd_syn_vec: Vec<u64>,
    pub osd_col_vec: Vec<u64>,
    pub osd_comb_vec: Vec<u64>,
}
```

**Lifecycle Methods**:
- `graph.create_workspace()`: Pre-allocates all vectors with exact capacities based on $M, N, E, W$.
- `ws.reset()`: Resets all working state for the next shot using in-place `.fill(0.0)`, `.fill(0)`, `.fill(false)`, and `.clear()`. **Crucially, vector capacities are preserved, executing with zero heap reallocations.**

---

### 3.4 `src/bp.rs`: Normalized Min-Sum Belief Propagation Engine

The `bp.rs` module executes the iterative message passing algorithm over the Tanner graph.

#### 3.4.1 Structs and Enums

```rust
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum BpStatus {
    Converged,
    MaxIterationsReached,
}

pub struct BpDecoder {
    pub max_iterations: usize,
    pub alpha: f32,        // Min-sum normalization factor (0.625)
    pub max_llr_clip: f32, // Saturation bound (20.0)
}
```

#### 3.4.2 Algorithmic Execution Steps

The `BpDecoder::decode` method executes three coordinated steps per iteration:

1. **Check-to-Variable Message Update (Two-Pass Two-Minimum Min-Sum)**:
   For each check node $c \in \{0, \dots, M-1\}$ with incident edges $e \in \text{check\_edge\_indices}[c]$:
   - **Pass 1**: Accumulate cumulative check sign $\text{sgn}_c = (-1)^{s_c} \prod_{e} \text{sgn}(M_{v \to c}[e])$. Simultaneously track the smallest magnitude $\min_1$, its index $\min_1\_idx$, and the second smallest magnitude $\min_2$:
     $$\min_1 = \min_{e} |M_{v \to c}[e]|, \quad \min_2 = \min_{e \ne \min_1\_idx} |M_{v \to c}[e]|$$
   - **Pass 2**: Compute outgoing check message to each incident variable $v$:
     $$M_{c \to v}[e] = \text{sgn}_c \cdot \text{sgn}(M_{v \to c}[e]) \times \min\left( \alpha \cdot \begin{cases} \min_2 & \text{if } e = \min_1\_idx \\ \min_1 & \text{otherwise} \end{cases}, \; \lambda_{\text{clip}} \right)$$
   *Complexity*: Exact $O(d_c)$ time per check node, eliminating the naive $O(d_c^2)$ calculation.

2. **Variable-to-Check Message Update & Posterior Beliefs**:
   For each variable node $v \in \{0, \dots, N-1\}$:
   - Accumulate total posterior log-likelihood ratio $S_v$:
     $$S_v = \lambda_v + \sum_{e \in \text{var\_edge\_indices}[v]} M_{c \to v}[e]$$
   - Form hard decision: $\hat{e}_v = 1$ if $S_v < 0.0$, else $0$.
   - Compute extrinsic message to incident check $c$:
     $$M_{v \to c}[e] = \text{clamp}(S_v - M_{c \to v}[e], \; -\lambda_{\text{clip}}, \; \lambda_{\text{clip}})$$

3. **Early Syndrome Parity Verification**:
   After updating hard decisions, compute candidate syndrome $\hat{s}_c = \bigoplus_{v \in N(c)} \hat{e}_v$. If $\hat{s}_c == s_c$ for all checks $c \in \{0, \dots, M-1\}$, BP has identified a valid error vector matching the syndrome. The function immediately halts and returns `BpStatus::Converged`, saving up to 28 unnecessary iterations. If iterations reach `max_iterations` (default: 25–30) without match, it returns `BpStatus::MaxIterationsReached`.

---

### 3.5 `src/osd.rs`: Bit-Parallel GF(2) OSD-0 Post-Processing Solver

When Normalized Min-Sum BP fails to converge due to short cycles or trapping sets, Order-0 Ordered Statistics Decoding (OSD-0) post-processes the posterior LLRs.

#### 3.5.1 64-Bit Word Bit-Packing
Each check matrix column $H_{*, v}$ and syndrome vector $s$ of length $M = 70$ is packed into $W = \lceil 70/64 \rceil = 2$ unsigned 64-bit words (`u64`):
- Bit $i$ is located at `word_idx = i / 64`, `bit_offset = i % 64`.
- In-place bit operations:
  ```rust
  #[inline(always)]
  fn get_bit(v: &[u64], idx: usize) -> u8 { ((v[idx / 64] >> (idx % 64)) & 1) as u8 }
  
  #[inline(always)]
  fn set_bit(v: &mut [u64], idx: usize) { v[idx / 64] |= 1u64 << (idx % 64); }
  ```

#### 3.5.2 Hardware Bit-Scan Pivoting
Locating the leading non-zero row index in an echelon vector executes in $O(1)$ CPU cycles:
```rust
#[inline(always)]
fn first_nonzero_bit(v: &[u64]) -> Option<usize> {
    for (word_idx, &word) in v.iter().enumerate() {
        if word != 0 {
            return Some(word_idx * 64 + word.trailing_zeros() as usize);
        }
    }
    None
}
```
`word.trailing_zeros()` compiles directly to x86 `TZCNT` (BMI1) or `BSF` instructions, executing in a single CPU cycle.

#### 3.5.3 Most Reliable Basis (MRB) Selection
1. Variable indices are sorted in ascending order of posterior LLR:
   $$\text{sorted\_indices} = \text{argsort}(S_v)$$
   Most negative LLR appears first (highest probability of error under $\text{LLR} = \ln((1-p)/p)$).
2. The decoder iterates over sorted variables $v \in \text{sorted\_indices}$. For each variable, column $H_{*, v}$ is packed into `osd_col_vec` and reduced against existing echelon pivot vectors:
   - While `first_nonzero_bit(&osd_col_vec)` yields leading row `lead_r`:
     - If pivot row `lead_r` is already occupied (`osd_pivot_assigned[lead_r] == true`), XOR `osd_col_vec` with `osd_pivot_vectors[lead_r]` and XOR basis transformation vector `osd_comb_vec` with `osd_transform[lead_r]`.
     - If unoccupied, register `osd_col_vec` as a new pivot row, assign `osd_transform[lead_r] = osd_comb_vec`, record basis column $v$ in `osd_basis_cols`, and break.
3. Continues until $\text{rank} = M$ basis columns are identified. Because $H$ has full rank ($70/70$), full basis construction is guaranteed.

#### 3.5.4 Residual Syndrome Reduction & Direct Observable Projection
1. The syndrome vector `osd_syn_vec` is reduced against the echelon pivot basis. Each elimination step XORs the corresponding transformation row into `osd_syn_comb`.
2. When `osd_syn_vec` reaches zero, `osd_syn_comb` contains the exact binary coefficients of the Most Reliable Basis error:
   $$e_B = \sum_{j: \text{get\_bit}(\text{osd\_syn\_comb}, j) == 1} \mathbf{e}_{\text{basis\_cols}[j]}$$
3. **Direct Projection**: Rather than allocating or materializing a dense error vector $e \in \{0, 1\}^N$, the logical observable flips are evaluated directly:
   $$\hat{y}_k = \bigoplus_{j: \text{get\_bit}(\text{osd\_syn\_comb}, j) == 1} \mathbf{1}_{\{\text{basis\_cols}[j] \in \text{obs\_incident\_vars}[k]\}}$$
   This avoids touching 2,470 memory elements per shot, reducing memory bandwidth by $>98\%$.

---

### 3.6 `src/decoder.rs`: Top-Level Hybrid BP-OSD Orchestrator

`decoder.rs` glues belief propagation and OSD-0 into a unified engine and provides multi-core batch execution.

#### 3.6.1 Single-Shot Execution (`decode_shot`)

```rust
pub fn decode_shot(&self, syndrome: &[u8], ws: &mut DecoderWorkspace, out: &mut [u8]) {
    assert_eq!(out.len(), self.graph.num_obs);
    out.fill(0);

    // 1. Instant Fast Path: zero syndrome
    if syndrome.iter().all(|&s| s == 0) {
        return;
    }

    // 2. Step 1: Run Normalized Min-Sum Belief Propagation
    let bp_status = self.bp.decode(&self.graph, syndrome, ws);

    if bp_status == BpStatus::Converged {
        for (k, obs_vars) in self.graph.obs_incident_vars.iter().enumerate() {
            let mut parity = 0u8;
            for &v in obs_vars {
                parity ^= ws.hard_decisions[v];
            }
            out[k] = parity;
        }
        return;
    }

    // 3. Step 2: BP did not converge -> OSD-0 Bit-Parallel Fallback
    Osd0Decoder::decode(&self.graph, syndrome, ws, out);
}
```

#### 3.6.2 Parallel Batch Execution & Thread-Local Workspace Reuse (`decode_batch`)

```rust
pub fn decode_batch(&self, syndromes: &[u8], shots: usize) -> Vec<u8> {
    assert_eq!(syndromes.len(), shots * self.graph.num_checks);

    thread_local! {
        static THREAD_WS: RefCell<Option<DecoderWorkspace>> = const { RefCell::new(None) };
    }

    let m = self.graph.num_checks;
    let k = self.graph.num_obs;
    let mut results = vec![0u8; shots * k];

    results
        .par_chunks_exact_mut(k)
        .enumerate()
        .for_each(|(shot_idx, out_shot)| {
            let syn = &syndromes[shot_idx * m..(shot_idx + 1) * m];
            THREAD_WS.with(|cell| {
                let mut opt = cell.borrow_mut();
                let needs_realloc = match opt.as_ref() {
                    None => true,
                    Some(ws) => {
                        ws.posterior_llrs.len() != self.graph.num_vars
                            || ws.msg_c_to_v.len() != self.graph.num_edges
                            || ws.calculated_syndrome.len() != self.graph.num_checks
                    }
                };
                if needs_realloc {
                    *opt = Some(self.graph.create_workspace());
                }
                let ws = opt.as_mut().unwrap();
                self.decode_shot(syn, ws, out_shot);
            });
        });

    results
}
```

**Architectural Highlights**:
- **Output Contiguity**: Pre-allocates a single contiguous flat buffer `results` of size `shots * k`. Threads write directly into disjoint, non-overlapping slices via `par_chunks_exact_mut(k)`.
- **Dynamic Dimension Invalidation Guard**: The `needs_realloc` logic checks if the thread's existing workspace matches the current graph's `num_vars`, `num_edges`, and `num_checks`. When alternating between X-basis ($N=2,470$) and Z-basis ($N=2,465$) circuits, the workspace automatically resizes safely without crashes or race conditions.

---

### 3.7 `src/py_api.rs`: Zero-Copy Python Bridge & Strict Defensive Validation

`py_api.rs` bridges the native Rust decoding engine to Python and NumPy via PyO3.

#### 3.7.1 Defensive Boundary Validation
Before passing buffers to Rust, `PyQldpcDecoder` enforces strict structural and semantic invariants:
1. **C-Contiguity Enforcement**: Validates `.is_standard_layout()` on $H$, $L$, and syndrome matrices. Rejects non-contiguous or Fortran-ordered arrays with `PyValueError`.
2. **Dimension Agreement**: Confirms $H_{\text{cols}} == L_{\text{cols}} == \text{len}(p)$, and $\text{syndrome}_{\text{cols}} == H_{\text{rows}}$.
3. **Binary Invariant Checking**: Scans $H$, $L$, and incoming syndromes. If any entry exceeds 1 (e.g., unthresholded integer counts $\ge 2$), it immediately raises `PyValueError`.

#### 3.7.2 GIL Release (`py.detach`)
During batch execution, `decode_batch` wraps the inner engine call in `py.detach`:
```rust
let (flat_results, statuses) = py.detach(|| {
    self.inner.decode_batch_with_status(syn_slice, shots)
});
```
This releases the Python Global Interpreter Lock (GIL). Rayon worker threads utilize 100% of available CPU cores simultaneously without stalling Python background threads.

---

## 4. End-to-End Execution Workflows

### 4.1 Single-Shot Decoding Pipeline Flow

When an individual syndrome vector $s \in \{0, 1\}^M$ enters `decode_shot`, execution follows a deterministic, tiered fast-path cascade:

```
[ Syndrome s (M bytes) ]
          │
          ▼
┌─────────────────────────┐
│ Zero Syndrome Check     │ ────(All zeros: s = 0)───► Instant Return: out = [0, 0, 0, 0]
└───────────┬─────────────┘                            (< 1 µs execution latency)
            │ (Non-zero syndrome)
            ▼
┌─────────────────────────┐
│ Initialize Prior LLRs   │ ───► Copy lambda_v into ws.msg_v_to_c along CSR edges
└───────────┬─────────────┘
            │
            ▼
┌─────────────────────────────────────────────────────────┐
│ Normalized Min-Sum Belief Propagation Loop (iter 1..30) │
│   1. Check-to-Var: 2-minimum tracking, scale α = 0.625  │
│   2. Var-to-Check: accumulate S_v, clamp extrinsic msgs │
│   3. Syndrome Match: check if parity == syndrome        │
└───────────┬─────────────────────────────────────────────┘
            │
      [Converged?]
       ├──► (Yes: ~42% of shots) ──► Direct Observable Projection from Hard Decisions
       │                             (Total latency: ~216 µs)
       │
       └──► (No: Max Iters Reached: ~54% of shots)
                  │
                  ▼
┌─────────────────────────────────────────────────────────┐
│ Bit-Parallel GF(2) OSD-0 Fallback                       │
│   1. Sort variables by posterior LLR (MRB order)        │
│   2. Bit-pack columns into 64-bit words (w = 2)         │
│   3. Echelon Gaussian elimination via hardware bit-scan │
│   4. Solve residual syndrome against echelon basis      │
│   5. Project basis flips directly into out_observables  │
└─────────────────────────┬───────────────────────────────┘
                          │
                          ▼
            [ Output Observables out (K bytes) ]
            (Total latency: ~1.7 ms)
```

---

### 4.2 Multi-Core Batch Parallel Decoding Flow

When a 2D NumPy array of syndromes ($S \times M$) is submitted to `decode_batch`:

```
Python Runtime (NumPy Array Shape: (S, M), C-contiguous)
   │
   ▼
py_api::PyQldpcDecoder::decode_batch
   ├── 1. Verify C-contiguity (.is_standard_layout())
   ├── 2. Verify shape: columns == M
   ├── 3. Verify binary entries: syn_slice[i] <= 1
   └── 4. Invoke py.detach (RELEASE GIL)
             │
             ▼
   decoder::QldpcDecoder::decode_batch
      ├── Allocate output flat buffer: results = vec![0u8; S * K]
      └── Rayon par_chunks_exact_mut(K):
             │
             ├── Worker Thread 0 ──► Inspect THREAD_WS ──► Run decode_shot ──► Write to results[0..K]
             ├── Worker Thread 1 ──► Inspect THREAD_WS ──► Run decode_shot ──► Write to results[K..2K]
             ├── Worker Thread 2 ──► Inspect THREAD_WS ──► Run decode_shot ──► Write to results[2K..3K]
             │   ...
             └── Worker Thread T ──► Inspect THREAD_WS ──► Run decode_shot ──► Write to results[(S-1)K..SK]
             │
             ▼
   Re-acquire Python GIL
      └── Reshape flat results into 2D NumPy Array (S, K) and return
```

---

### 4.3 Thread-Local Workspace Lifecycle & Dynamic Reallocation Safety

The memory lifecycle inside each Rayon worker thread follows a strict state transition:

```
Thread Starts / Invocation
   │
   ▼
Access thread_local! THREAD_WS
   │
   ├── Option is None? ────────────► Allocate new DecoderWorkspace via graph.create_workspace()
   │
   └── Option is Some(ws)?
          │
          ├── Dimensions Mismatch? ──► Re-allocate DecoderWorkspace to match current graph
          │   (ws.num_vars != N || ws.num_edges != E || ws.num_checks != M)
          │
          └── Dimensions Match? ─────► Reuse existing workspace!
                                       Execute ws.reset() (0 heap allocations)
```

---

### 4.4 Data Transformation Sequence Diagrams

#### Single-Shot Sequence Diagram (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Caller as Caller (Python / Harness)
    participant Dec as QldpcDecoder
    participant WS as DecoderWorkspace
    participant BP as BpDecoder
    participant OSD as Osd0Decoder

    Caller->>Dec: decode_shot(syndrome, ws, out)
    activate Dec
    Note over Dec: Check if syndrome is all-zeros
    alt All-Zeros Syndrome
        Dec-->>Caller: Instant short-circuit (out = 0)
    else Non-Zero Syndrome
        Dec->>BP: decode(graph, syndrome, ws)
        activate BP
        BP->>WS: reset()
        BP->>WS: Initialize variable-to-check msgs with prior LLRs
        loop Belief Propagation Iterations (1..30)
            BP->>WS: Check-to-Var update (Normalized Min-Sum α=0.625)
            BP->>WS: Var-to-Check update & accumulate S_v
            BP->>WS: Check parity against syndrome
            opt Parity Matches Syndrome
                BP-->>Dec: BpStatus::Converged
            end
        end
        alt Max Iterations Reached
            BP-->>Dec: BpStatus::MaxIterationsReached
        end
        deactivate BP

        alt BP Converged (~42%)
            Dec->>WS: Map hard_decisions to logical observables
            Dec-->>Caller: Return predicted observables
        else BP Not Converged (~54%)
            Dec->>OSD: decode(graph, syndrome, ws, out)
            activate OSD
            OSD->>WS: Sort variables by posterior LLR (MRB)
            OSD->>WS: Bit-parallel echelon reduction over GF(2)
            OSD->>WS: Solve residual syndrome & project to observables
            OSD-->>Dec: true (Solved)
            deactivate OSD
            Dec-->>Caller: Return predicted observables
        end
    end
    deactivate Dec
```

#### Batch Multi-Threaded Sequence Diagram (Mermaid)

```mermaid
sequenceDiagram
    autonumber
    actor Py as Python Environment
    participant PyAPI as PyQldpcDecoder
    participant GIL as Python Runtime (GIL)
    participant Dec as QldpcDecoder
    participant Rayon as Rayon Thread Pool
    participant TLS as Thread-Local Workspace

    Py->>PyAPI: decode_batch(syndromes_2d)
    activate PyAPI
    PyAPI->>PyAPI: Assert C-contiguity & binary bounds
    PyAPI->>GIL: py.detach()
    deactivate GIL
    Note over GIL: GIL Released: Other Python threads continue unblocked

    PyAPI->>Dec: decode_batch(syndromes_slice, shots)
    activate Dec
    Dec->>Dec: Pre-allocate flat results buffer [shots * K]
    Dec->>Rayon: par_chunks_exact_mut(K)
    activate Rayon
    par Rayon Workers (1..N Threads)
        Rayon->>TLS: Access THREAD_WS
        TLS->>TLS: Verify dimensions (reallocate if basis changed)
        Rayon->>Dec: decode_shot(shot_syndrome, ws, out_chunk)
    end
    Rayon-->>Dec: All chunks complete
    deactivate Rayon
    Dec-->>PyAPI: Return flat results Vec<u8>
    deactivate Dec

    PyAPI->>GIL: Re-acquire GIL
    activate GIL
    PyAPI->>Py: Reshape flat Vec into NumPy (shots, K)
    deactivate PyAPI
```

### 4.5 Three-Tiered Decoding Decision Workflow

The decoding execution path in `qldpc-rs` is structured as an asymmetric three-tiered cascade designed to minimize latency for common error patterns while guaranteeing syndrome convergence:

```mermaid
flowchart TD
    In["Input Parity Syndrome s ∈ {0,1}^70"] --> D1{"s == 0?"}
    D1 -- "Yes (~3%)" --> T1["Tier 1: Zero-Syndrome Fast Path<br/>• Instant Exit (&lt;1 µs)<br/>• Output ŷ = [0,0,0,0]<br/>• 0 BP/OSD iterations"]
    D1 -- "No (~97%)" --> T2["Tier 2: Normalized Min-Sum BP<br/>• α = 0.625 dampening<br/>• O(d_c) check node updates<br/>• Max iters: 25–30"]
    T2 --> D2{"H ê ≡ s (mod 2)?"}
    D2 -- "Yes (~42%)" --> BPExit["BP Early Convergence Exit<br/>• Latency: ~216 µs<br/>• Project ŷ = L · ê (mod 2)<br/>• Skips remaining BP & OSD"]
    D2 -- "No (~54%)" --> T3["Tier 3: Bit-Parallel GF(2) OSD-0<br/>• In-place MRB column sort<br/>• 64-bit word-packing (W=2)<br/>• 1-cycle TZCNT bit-scan pivoting<br/>• Latency: ~1.7 ms"]
    T1 --> Out["Predicted Logical Flips ŷ ∈ {0,1}^4"]
    BPExit --> Out
    T3 --> Out
```

*Figure Reference*: See `figures/system_workflow.png` (300-DPI publication raster) and `figures/system_workflow.svg` (vector XML).

The execution characteristics of this three-tiered cascade are:
1. **Tier 1 (Fast Path Short-Circuit)**: Accounts for ~3% of shots under SI1000 noise ($p=0.002$). Execution takes $<1\,\mu\text{s}$ with zero iterations and zero heap allocations.
2. **Tier 2 (Normalized Min-Sum Belief Propagation)**: Check-to-variable updates compute the two smallest magnitudes per check in $O(d_c)$ time. Check messages are scaled by $\alpha = 0.625$ ($5/8$), dampening overconfident cyclic beliefs. Early syndrome verification terminates execution in 2–8 iterations on ~42% of shots (~216 µs latency), completely skipping the OSD-0 fallback.
3. **Tier 3 (Bit-Parallel GF(2) OSD-0 Fallback)**: For shots that encounter trapping sets or short cycles (~54% of shots), columns are permuted by reliability $|\gamma_v|$ into the Most Reliable Basis (MRB). Parity checks are packed into 64-bit words ($W=2$), pivoting executes via CPU hardware bit-scans (`tzcnt`/`bsf`), and row elimination executes via single-cycle bitwise XOR (`^=`).

---

## 5. Step-by-Step Installation & Compilation Guide

### 5.1 System Prerequisites & Toolchain Verification

Ensure the following toolchains are installed on the host system:
1. **Rust Toolchain**: Rust 1.80.0 or higher with `cargo` and `rustc`.
   ```bash
   rustc --version
   cargo --version
   ```
2. **Python Environment**: Python 3.10, 3.11, or 3.12 (64-bit).
   ```bash
   python --version
   ```
3. **C / C++ Build Tools**:
   - *Windows*: Visual Studio Build Tools 2022 (MSVC toolchain).
   - *Linux*: `build-essential` (`gcc`, `g++`, `make`).
4. **Python Dependencies**:
   ```bash
   pip install maturin>=1.5 numpy>=1.24 stim>=1.13 pytest matplotlib
   ```

---

### 5.2 Compiling the Standalone Native Rust Crate (`cargo build`)

To build the native Rust static library and run standalone unit tests without compiling Python bindings:

```bash
# Navigate to the crate directory
cd quantum-qec-decoder

# Compile release binaries
cargo build --release --no-default-features

# Execute native unit tests
cargo test --release --no-default-features
```

*Expected Terminal Output*:
```text
   Compiling qldpc-rs v0.1.0 (quantum-qec-decoder)
    Finished `release` profile [optimized] target(s) in 2.14s
     Running unittests src\lib.rs (target\release\deps\qldpc_rs-...)
running 0 tests
test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out

     Running tests\test_decoder.rs (target\release\deps\test_decoder-...)
running 5 tests
test test_zero_syndrome ... ok
test test_multidecoder_workspace_reuse ... ok
test test_5bit_repetition_code_single_faults ... ok
test test_forced_osd0_fallback ... ok
test test_forced_osd0_multiword ... ok
test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out
```

---

### 5.3 Building & Installing Python Wheels via Maturin

Maturin builds and installs the PyO3 C-extension into the active Python environment:

#### Option A: In-Place Development Build (`maturin develop`)
Best for rapid development and testing:
```bash
cd quantum-qec-decoder
maturin develop --release
```

#### Option B: Distributable Wheel Build (`maturin build`)
Best for packaging and offline simulation workflows:
```bash
cd quantum-qec-decoder
maturin build --release --out target/wheels
pip install --force-reinstall target/wheels/qldpc_rs-*.whl
```

*Expected Verification*:
```bash
python -c "import qldpc_rs; print(qldpc_rs.__doc__); print('Installed successfully!')"
```

---

### 5.4 Release Optimization Flags in `Cargo.toml`

The `Cargo.toml` file configures maximum release-mode compilation flags to guarantee peak CPU throughput:

```toml
[profile.release]
opt-level = 3          # Maximum compiler optimizations (vectorization, loop unrolling)
lto = "thin"           # Thin Link-Time Optimization across crate compilation units
codegen-units = 1      # Single codegen unit allows LLVM aggressive global inline optimization
panic = "abort"        # Eliminates stack unwinding landing pads, reducing binary size and overhead
overflow-checks = false # Disables runtime arithmetic overflow checks in release mode
```

**Technical Justification**:
- `opt-level = 3`: Enables aggressive auto-vectorization (AVX2/AVX-512) for array copies and arithmetic loops.
- `lto = "thin"`: Merges function boundaries across `rayon`, `ndarray`, and `qldpc-rs` without the prohibitive compilation times of full fat LTO.
- `codegen-units = 1`: Prevents parallel codegen partitioning, allowing LLVM to inline hot functions like `get_bit`, `set_bit`, and `first_nonzero_bit` across module boundaries.
- `panic = "abort"`: Removes landing pad exception-handling code. In a high-performance decoder, panics represent fatal bugs, not recoverable exceptions.

---

### 5.5 Verification of Installed Artifacts

Verify that the compiled extension is available and functions correctly:

```powershell
python -c "
import numpy as np
from qldpc_rs import QldpcDecoder
H = np.eye(3, dtype=np.uint8)
L = np.ones((1, 3), dtype=np.uint8)
p = np.array([0.01, 0.01, 0.01], dtype=np.float32)
dec = QldpcDecoder(H, L, p)
syn = np.zeros((1, 3), dtype=np.uint8)
res = dec.decode_batch(syn)
print('Decoder sanity check passed. Output:', res)
"
```

---

## 6. Comprehensive Usage Guide

### 6.1 Python High-Level API (Stim DEM Ingestion & Batch Decoding)

The standard workflow for quantum error correction research involves extracting the parity check matrix $H$, logical observable matrix $L$, and error priors $p$ from a Stim quantum circuit detector error model (DEM), instantiating `QldpcDecoder`, and batch decoding syndrome events.

```python
import numpy as np
import stim
from qldpc_rs import QldpcDecoder

def extract_dem_info(circuit: stim.Circuit):
    """
    Parses a Stim Circuit Detector Error Model (DEM).
    Extracts parity check matrix H (M x N), observable matrix L (K x N),
    and fault prior probabilities p (N).
    """
    dem = circuit.detector_error_model()
    columns = {}
    priors = []
    
    for instruction in dem.flattened():
        if instruction.type != "error":
            continue
        detectors, observables = set(), set()
        for target in instruction.targets_copy():
            if target.is_relative_detector_id():
                detectors ^= {target.val}
            elif target.is_logical_observable_id():
                observables ^= {target.val}
        key = (frozenset(detectors), frozenset(observables))
        p = instruction.args_copy()[0]
        
        # Merge parallel fault mechanisms with identical detector-observable signatures
        if key in columns:
            col_idx = columns[key]
            q = priors[col_idx]
            priors[col_idx] = q * (1.0 - p) + p * (1.0 - q)
        else:
            columns[key] = len(priors)
            priors.append(p)
            
    num_detectors = dem.num_detectors
    num_observables = dem.num_observables
    num_errors = len(priors)
    
    H = np.zeros((num_detectors, num_errors), dtype=np.uint8)
    L = np.zeros((num_observables, num_errors), dtype=np.uint8)
    
    for (detectors, observables), j in columns.items():
        H[list(detectors), j] = 1
        L[list(observables), j] = 1
        
    return H, L, np.asarray(priors, dtype=np.float32)

# 1. Load circuit file
circuit = stim.Circuit.from_file("circuits/X_circuit.stim")

# 2. Extract matrices and channel priors
H, L, p = extract_dem_info(circuit)
print(f"Extracted DEM: Checks M={H.shape[0]}, Error Columns N={H.shape[1]}, Observables K={L.shape[0]}")

# 3. Instantiate Rust QldpcDecoder (Normalized Min-Sum α=0.625, 25 BP iters)
decoder = QldpcDecoder(H, L, p, max_bp_iters=25, bp_alpha=0.625)

# 4. Sample test syndromes and ground truth flips with Stim
shots = 10000
sampler = circuit.compile_detector_sampler(seed=12345)
detector_events, true_flips = sampler.sample(shots, separate_observables=True)

# 5. Decode batch in parallel across all CPU cores (releases GIL)
predicted_flips = decoder.decode_batch(detector_events.astype(np.uint8))

# 6. Evaluate accuracy metrics
bit_ler = float(np.mean(predicted_flips != true_flips))
block_bler = float(np.mean(np.any(predicted_flips != true_flips, axis=1)))

print(f"Batch Decoding Completed for {shots} shots:")
print(f"  * Per-Observable Bit Error Rate (Bit LER):  {bit_ler:.4%}")
print(f"  * Block Logical Error Rate (Block BLER):   {block_bler:.4%}")
```

---

### 6.2 Native Rust API (Standalone Direct Graph & Decoder Construction)

For embedded applications, high-performance simulation kernels, or non-Python environments, `qldpc-rs` can be consumed directly in pure Rust:

```rust
use qldpc_rs::decoder::QldpcDecoder;

fn main() {
    // Define a 3-check, 5-variable repetition code
    let num_checks = 3;
    let num_vars = 5;
    let num_obs = 1;

    // Check matrix H (3 x 5, row-major flat slice)
    let h_matrix: Vec<u8> = vec![
        1, 1, 0, 0, 0,
        0, 1, 1, 0, 0,
        0, 0, 1, 1, 0,
    ];

    // Logical Observable matrix L (1 x 5)
    let l_matrix: Vec<u8> = vec![1, 0, 0, 0, 1];

    // Physical error prior probabilities p_v
    let priors: Vec<f32> = vec![0.02; num_vars];

    // Instantiate QldpcDecoder
    let decoder = QldpcDecoder::new(
        num_checks,
        num_vars,
        &h_matrix,
        num_obs,
        &l_matrix,
        &priors,
        25,     // max_bp_iters
        0.625,  // bp_alpha
    );

    // Prepare a syndrome batch of 2 shots (2 x 3 = 6 bytes)
    // Shot 0: [0, 0, 0] (no error)
    // Shot 1: [0, 1, 1] (error detected on check 1 and 2)
    let syndromes: Vec<u8> = vec![
        0, 0, 0,
        0, 1, 1,
    ];
    let shots = 2;

    // Decode batch in parallel
    let predictions = decoder.decode_batch(&syndromes, shots);

    println!("Shot 0 Prediction: {}", predictions[0]); // Expected: 0
    println!("Shot 1 Prediction: {}", predictions[1]); // Expected: 0 or 1 based on L e
}
```

---

### 6.3 Batch Processing & Stim DEM Workflow

In Monte Carlo fault-tolerance simulations, syndrome batches are sampled from Stim detector error models and decoded in bulk:

```python
"""Batch simulation pipeline with qldpc-rs."""

import numpy as np
import stim
from qldpc_rs import QldpcDecoder

# 1. Load quantum memory circuit and compile detector sampler
circuit = stim.Circuit.from_file("circuits/X_circuit.stim")
sampler = circuit.compile_detector_sampler(seed=42)

# 2. Extract parity-check matrix H, observable matrix L, and channel priors
dem = circuit.detector_error_model()
cols, priors = {}, []
for ins in dem.flattened():
    if ins.type != "error":
        continue
    dets, obs = set(), set()
    for t in ins.targets_copy():
        if t.is_relative_detector_id():
            dets ^= {t.val}
        elif t.is_logical_observable_id():
            obs ^= {t.val}
    key = (frozenset(dets), frozenset(obs))
    p = ins.args_copy()[0]
    if key in cols:
        q = priors[cols[key]]
        priors[cols[key]] = q * (1 - p) + p * (1 - q)
    else:
        cols[key] = len(priors)
        priors.append(p)

H = np.zeros((dem.num_detectors, len(priors)), dtype=np.uint8)
L = np.zeros((dem.num_observables, len(priors)), dtype=np.uint8)
for (dets, obs), j in cols.items():
    H[list(dets), j] = 1
    L[list(obs), j] = 1
priors_f32 = np.asarray(priors, dtype=np.float32)

# 3. Instantiate decoder (Normalized Min-Sum BP + OSD-0)
decoder = QldpcDecoder(H, L, priors_f32, max_bp_iters=25, bp_alpha=0.625)

# 4. Sample and decode a 10,000-shot batch across all CPU cores
dets, y_true = sampler.sample(shots=10000, separate_observables=True)
y_pred, status = decoder.decode_batch(dets.astype(np.uint8), return_status=True)

# 5. Compute logical error rate metrics
bit_ler = float(np.mean(y_pred != y_true))
block_bler = float(np.mean(np.any(y_pred != y_true, axis=1)))
print(f"Decoded 10,000 shots: Bit LER = {bit_ler:.4f}, Block BLER = {block_bler:.4f}")
```

### 6.4 Multi-Round Error Rate Analysis (`scripts/per_round_rate.py`)

To convert total multi-round logical error rates to approximate per-round error rates:

```bash
# Convert 5-round benchmark rate (5.79%) to per-round flip probability
python scripts/per_round_rate.py --p-total 0.0579 --rounds 5
```

---

## 7. Verification & Benchmark Execution Guide

### 7.1 Executing Native Rust Unit Tests (`cargo test`)

Run native unit tests verifying zero-syndrome handling and dynamic workspace dimension invalidation:

```bash
cd quantum-qec-decoder
cargo test --manifest-path Cargo.toml --no-default-features
```

*Tests Verified* (`5` native tests):
1. `test_zero_syndrome`: Verifies that an all-zero syndrome vector $s = \mathbf{0}$ bypasses BP and OSD, returning all-zero observable predictions.
2. `test_multidecoder_workspace_reuse`: Instantiates a small decoder ($3 \times 5$), then a larger decoder ($4 \times 8$), then alternates back to the small decoder. Verifies that thread-local workspaces detect dimension changes and resize dynamically without panicking.
3. `test_5bit_repetition_code_single_faults`: Decodes every single-fault syndrome on the 5-bit repetition code and checks exact logical observable output + batch statuses.
4. `test_forced_osd0_fallback`: Forces `max_bp_iters = 1` on a [[18,4,4]] syndrome to guarantee the OSD-0 code path is exercised in native Cargo tests.
5. `test_forced_osd0_multiword`: Forces OSD-0 on an $M = 65$ multi-word system (`words_per_check = 2`) verifying GF(2) word-boundary elimination.

---

### 7.2 Executing Python API Validation Tests (`pytest`)

Execute the defensive boundary test suite in Python:

```bash
cd quantum-qec-decoder
pytest tests/ -v
```

*Expected Terminal Output*:
```text
============================= test session starts =============================
platform win32 -- Python 3.11.9, pytest-9.2.0
collected 31 items

tests/test_decoding.py ....                                              [ 12%]
tests/test_golden.py .                                                   [ 16%]
tests/test_py_api.py ..........................                          [100%]

============================== 31 passed in 2.98s =============================
```

---

### 7.3 Executing the Automated Claim Verification Suite (`verify_claims.py`)

Run the self-contained claims verification suite validating all accuracy, latency, scaling, determinism, and safety claims:

```bash
cd quantum-qec-decoder
python verify_claims.py
```

*Expected Verification Summary*:
```text
=================================================================
         qldpc-rs: Automated Claim Verification Suite            
=================================================================
[+] Loaded Circuits:
    - X-Basis: H shape (70, 2470), L shape (4, 2470)
    - Z-Basis: H shape (70, 2465), L shape (4, 2465)
[+] Initialized Rust QldpcDecoder instances (Normalized Min-Sum α=0.625 + OSD-0)

CLAIM 1: Error Rate Metrics (Bit LER & Block BLER)
  * Bit LER:   Baseline 28.58% -> qldpc-rs 5.79% (79.75% error reduction) [PASS]
  * Block BLER: Baseline 57.59% -> qldpc-rs 10.54% (81.70% error reduction) [PASS]

CLAIM 2A: Single-Core Latency
  * Single-Core Latency: 847.3 µs/shot (1,180 shots/s) [PASS]

CLAIM 2B: Multi-Core Scaling (12 Cores)
  * Multi-Core Throughput: 7,622 shots/s (131.2 µs/shot amortized, 6.46x speedup) [PASS]

CLAIM 3: Determinism & Output Validity
  * Bit-for-bit identical outputs across repeated runs: 100% [PASS]
  * All outputs strictly binary {0, 1}: 100% [PASS]

CLAIM 4: API Safety & Defensive Validation
  * Rejection of non-binary H, L, syndrome: [PASS]
  * Enforcement of C-contiguity: [PASS]
  * Dimension mismatch handling: [PASS]

=================================================================
VERIFICATION SUMMARY: ALL CLAIMS VERIFIED (5/5 PASSED)
=================================================================
```

---

### 7.4 Executing Multi-Thread Scaling Sweeps (`benchmark_threads.py`)

Measure scaling across thread counts $T \in \{1, 2, 4, 8, 12\}$ and regenerate `figures/thread_scaling.png`:

```bash
cd quantum-qec-decoder
python benchmark_threads.py
```

*Expected Scaling Log*:
```text
  * Threads  1: 3.729 s |  1,341 shots/s |  745.7 µs/shot | Speedup: 1.00x (100% efficiency)
  * Threads  2: 1.857 s |  2,693 shots/s |  371.4 µs/shot | Speedup: 2.01x (100% efficiency)
  * Threads  4: 1.081 s |  4,627 shots/s |  216.1 µs/shot | Speedup: 3.45x (86% efficiency)
  * Threads  8: 0.808 s |  6,185 shots/s |  161.7 µs/shot | Speedup: 4.61x (58% efficiency)
  * Threads 12: 0.649 s |  7,709 shots/s |  129.7 µs/shot | Speedup: 5.75x (48% efficiency)
[+] Wrote thread scaling plot to figures/thread_scaling.png
```

---

### 7.5 Regenerating Dynamic Publication Figures (`benchmark_plots.py`)

Regenerate all 300-DPI publication figures from fresh circuit evaluations:

```bash
cd quantum-qec-decoder
python benchmark_plots.py
```

*Artifacts Generated*:
- `figures/ler_benchmark.png`: Error rate comparison.
- `figures/ler_vs_noise.png`: Noise sweep $p \in [0.0005, 0.004]$.
- `figures/latency_scaling.png`: Batch size sweep from 500 to 10,000 shots.

---

### 7.6 Cross-Checking Correctness Against Joschka Roffe's C++ `ldpc`

For independent verification, validate `qldpc-rs` against the reference C++ implementation from Joschka Roffe's `ldpc` package:

```bash
cd quantum-qec-decoder
python tests/cross_check_ldpc.py
```

*Verified Outcome*: 5,998–5,999 of 6,000 shots (99.97–99.98% agreement, varying slightly by platform and Stim version) yield identical observable predictions under OSD-0.

---

### 7.7 Automated Cross-Platform Continuous Integration Matrix (GitHub Actions)

`qldpc-rs` includes an automated GitHub Actions CI pipeline (`.github/workflows/ci.yml`) executing on every commit and pull request across a multi-OS and multi-version test matrix:

| Runner Operating System | Python Version | Test Steps Executed | Status |
| :--- | :--- | :--- | :--- |
| **Ubuntu Linux** (`ubuntu-latest`) | Python 3.11 | `cargo fmt`, `clippy`, `cargo test`, `maturin build`, `pytest`, `cross_check_ldpc`, `verify_claims`, `benchmark_plots --no-save` | **PASS (Green)** |
| **Ubuntu Linux** (`ubuntu-latest`) | Python 3.12 | All steps above + `cargo audit` (0 vulns) & `check_no_todo.py` | **PASS (Green)** |
| **Windows Server** (`windows-latest`) | Python 3.11 | `cargo fmt`, `clippy`, `cargo test`, `maturin build`, `pytest`, `cross_check_ldpc`, `verify_claims`, `benchmark_plots --no-save` | **PASS (Green)** |
| **Windows Server** (`windows-latest`) | Python 3.12 | All steps above | **PASS (Green)** |
| **macOS** (`macos-latest`) | Python 3.11 | All steps above | **PASS (Green)** |
| **macOS** (`macos-latest`) | Python 3.12 | All steps above | **PASS (Green)** |

Key architectural safeguards enforced in CI:
- **UTF-8 Environment Resilience**: Configured `PYTHONIOENCODING: "utf-8"` and `PYTHONUTF8: "1"` to guarantee robust execution across Windows `cp1252` and Linux locales.
- **Headless Visualization Execution**: `benchmark_plots.py` configures Matplotlib's non-interactive `Agg` backend to execute in headless container/VM environments without an active X11 display server.
- **Strict Verification Gating**: Every claim in `verify_claims.py` and unit test in `test_py_api.py` must exit with code 0 for the build to pass.

---

## 8. Complete API Reference Manual

### 8.1 Python Module: `qldpc_rs`

#### Class: `qldpc_rs.QldpcDecoder`

```python
class QldpcDecoder:
    def __init__(
        self,
        h_matrix: np.ndarray,
        l_matrix: np.ndarray,
        priors: np.ndarray,
        max_bp_iters: int = 30,
        bp_alpha: float = 0.625,
    ) -> None: ...
```

**Parameters**:
- `h_matrix` (`numpy.ndarray`, dtype=`uint8`, 2D): Parity check matrix $H$ of shape $(M, N)$. Entries must be strictly binary ($\{0, 1\}$). Must be C-contiguous.
- `l_matrix` (`numpy.ndarray`, dtype=`uint8`, 2D): Logical observable matrix $L$ of shape $(K, N)$. Entries must be strictly binary ($\{0, 1\}$). Columns must match $H$ ($N$). Must be C-contiguous.
- `priors` (`numpy.ndarray`, dtype=`float32`, 1D): Physical fault prior probabilities $p_v$ for each error mechanism $v \in \{0, \dots, N-1\}$. Length must equal $N$. Values are clamped internally to $[10^{-12}, 1 - 10^{-12}]$.
- `max_bp_iters` (`int`, optional, default=30): Maximum number of Normalized Min-Sum BP iterations before invoking OSD-0 fallback.
- `bp_alpha` (`float`, optional, default=0.625): Min-Sum normalization damping factor $\alpha$. Optimal value for bivariate bicycle codes is $0.625$ ($5/8$).

**Raises**:
- `ValueError`: If `h_matrix` or `l_matrix` is not C-contiguous.
- `ValueError`: If column counts of `h_matrix` and `l_matrix` do not match.
- `ValueError`: If length of `priors` does not equal `h_matrix` column count.
- `ValueError`: If any entry in `h_matrix` or `l_matrix` is $> 1$.

---

```python
    def decode_batch(
        self,
        syndromes: np.ndarray,
    ) -> np.ndarray: ...
```

**Parameters**:
- `syndromes` (`numpy.ndarray`, dtype=`uint8`, 2D): 2D array of detector syndrome events of shape $(S, M)$, where $S$ is the number of shots and $M$ is the check count. Must be C-contiguous with binary entries ($\{0, 1\}$).

**Returns**:
- `numpy.ndarray` (dtype=`uint8`, shape=$(S, K)$): Predicted logical observable flips $\hat{y}_k \in \{0, 1\}$ for each shot.

**Raises**:
- `ValueError`: If `syndromes` is not C-contiguous (e.g. Fortran order or transposed).
- `ValueError`: If `syndromes.shape[1] != M`.
- `ValueError`: If any element in `syndromes` is $> 1$.

---

### 8.2 Native Rust Module: `qldpc_rs::tanner`

#### Struct: `TannerGraph`

```rust
pub struct TannerGraph {
    pub num_checks: usize,
    pub num_vars: usize,
    pub num_edges: usize,
    pub num_obs: usize,
    pub words_per_check: usize,
    pub check_offsets: Vec<usize>,
    pub check_neighbors: Vec<usize>,
    pub check_edge_indices: Vec<usize>,
    pub var_offsets: Vec<usize>,
    pub var_neighbors: Vec<usize>,
    pub var_edge_indices: Vec<usize>,
    pub prior_llrs: Vec<f32>,
    pub obs_incident_vars: Vec<Vec<usize>>,
}
```

- `pub fn new(num_checks: usize, num_vars: usize, h_matrix: &[u8], num_obs: usize, l_matrix: &[u8], priors: &[f32]) -> Self`  
  Constructs dual CSR/CSC graph representation, initialises clamped prior LLRs, and extracts observable incident lists.
- `pub fn create_workspace(&self) -> DecoderWorkspace`  
  Pre-allocates an allocation-free workspace sized exactly to the graph dimensions.

#### Struct: `DecoderWorkspace`

```rust
pub struct DecoderWorkspace {
    pub msg_c_to_v: Vec<f32>,
    pub msg_v_to_c: Vec<f32>,
    pub posterior_llrs: Vec<f32>,
    pub hard_decisions: Vec<u8>,
    pub calculated_syndrome: Vec<u8>,
    pub sorted_indices: Vec<usize>,
    pub osd_basis_cols: Vec<usize>,
    pub osd_pivot_vectors: Vec<u64>,
    pub osd_transform: Vec<u64>,
    pub osd_pivot_assigned: Vec<bool>,
    pub osd_pivot_to_basis_idx: Vec<usize>,
    pub osd_syn_comb: Vec<u64>,
    pub osd_syn_vec: Vec<u64>,
    pub osd_col_vec: Vec<u64>,
    pub osd_comb_vec: Vec<u64>,
}
```

- `pub fn reset(&mut self)`  
  Resets all message, LLR, and OSD echelon vectors in-place using `.fill(...)` and `.clear()` without altering vector capacities.

---

### 8.3 Native Rust Module: `qldpc_rs::bp`

#### Struct: `BpDecoder`

```rust
pub struct BpDecoder {
    pub max_iterations: usize,
    pub alpha: f32,
    pub max_llr_clip: f32,
}
```

- `pub fn new(max_iterations: usize, alpha: f32) -> Self`  
  Initializes BP parameters with clipping bound fixed at 20.0.
- `pub fn decode(&self, graph: &TannerGraph, syndrome: &[u8], ws: &mut DecoderWorkspace) -> BpStatus`  
  Executes Normalized Min-Sum BP. Mutates `ws.posterior_llrs` and `ws.hard_decisions` in place. Returns `BpStatus::Converged` on early syndrome parity match, or `BpStatus::MaxIterationsReached`.

---

### 8.4 Native Rust Module: `qldpc_rs::osd`

#### Struct: `Osd0Decoder`

```rust
pub struct Osd0Decoder;
```

- `pub fn decode(graph: &TannerGraph, syndrome: &[u8], ws: &mut DecoderWorkspace, out_observables: &mut [u8]) -> bool`  
  Performs bit-parallel GF(2) OSD-0 linear solving using 64-bit word packing and CPU hardware bit-scan instructions. Writes predicted observable flips directly into `out_observables`. Performs 0 heap allocations.

---

### 8.5 Native Rust Module: `qldpc_rs::decoder`

#### Struct: `QldpcDecoder`

```rust
pub struct QldpcDecoder {
    pub graph: TannerGraph,
    pub bp: BpDecoder,
}
```

- `pub fn new(num_checks: usize, num_vars: usize, h_matrix: &[u8], num_obs: usize, l_matrix: &[u8], priors: &[f32], max_bp_iters: usize, bp_alpha: f32) -> Self`  
  Top-level constructor initializing the underlying graph and BP decoder.
- `pub fn decode_shot(&self, syndrome: &[u8], ws: &mut DecoderWorkspace, out: &mut [u8])`  
  Decodes a single syndrome shot into output slice `out`. Performs 0 heap allocations.
- `pub fn decode_batch(&self, syndromes: &[u8], shots: usize) -> Vec<u8>`  
  Decodes a batch of shots in parallel using Rayon work-stealing across all CPU cores. Manages thread-local workspaces with dynamic resizing protection.

---

### 8.6 Defensive Invariants, Constraint Rules, and Error Matrix

| Condition Tested | Fault Trigger | Detection Point | Error Raised | Recovery / Resolution |
| :--- | :--- | :--- | :--- | :--- |
| **Non-C-Contiguous Matrix** | Transposed or Fortran-order array (`np.asfortranarray(H)`) | `py_api.rs:26` | `ValueError: h_matrix must be C-contiguous` | Wrap array with `np.ascontiguousarray(...)` before passing to constructor. |
| **Non-C-Contiguous Syndrome** | Transposed syndrome batch (`syndromes.T`) | `py_api.rs:108` | `ValueError: Syndrome array must be C-contiguous` | Wrap batch with `np.ascontiguousarray(syn, dtype=np.uint8)`. |
| **Non-Binary Check Matrix** | Entry $H_{i,j} \ge 2$ (e.g. unthresholded integer) | `py_api.rs:68` | `ValueError: Invalid H matrix entry: X. Parity check matrix entries must be binary (0 or 1)` | Ensure check matrix is boolean or uint8 thresholded to $\{0, 1\}$. |
| **Non-Binary Observable Matrix**| Entry $L_{k,j} \ge 2$ | `py_api.rs:76` | `ValueError: Invalid L matrix entry: X. Observable matrix entries must be binary (0 or 1)` | Ensure observable matrix is boolean or uint8 thresholded to $\{0, 1\}$. |
| **Non-Binary Syndrome Vector** | Entry $s_i \ge 2$ (e.g. multi-count detector event) | `py_api.rs:129` | `ValueError: Invalid syndrome value: X. Syndrome entries must be 0 or 1` | Modulo-2 reduce or threshold detector events: `syn % 2`. |
| **Dimension Mismatch (H vs L)** | $H_{\text{cols}} \ne L_{\text{cols}}$ | `py_api.rs:48` | `ValueError: Dimension mismatch: H has X columns, but L has Y columns` | Ensure DEM parsing extracts identical error column sets for checks and observables. |
| **Dimension Mismatch (Priors)** | $\text{len}(p) \ne H_{\text{cols}}$ | `py_api.rs:55` | `ValueError: Dimension mismatch: priors has X elements, but code has Y variables` | Ensure priors array aligns with DEM column indexing. |
| **Dimension Mismatch (Syndrome)** | $\text{syndrome}_{\text{cols}} \ne M$ | `py_api.rs:119` | `ValueError: Dimension mismatch: Expected syndrome array with M check columns, got X` | Verify input matches circuit detector count ($M=70$). |
| **Basis / Circuit Switching** | Thread pool switches from X-basis ($N=2,470$) to Z-basis ($N=2,465$) | `decoder.rs:88` | Handled internally | Dynamic dimension invalidation guard safely re-allocates workspace on thread without panic. |
| **Zero Syndrome** | All syndrome detectors zero ($s = \mathbf{0}$) | `decoder.rs:40` | Handled internally | Instantly short-circuits to all-zero observable prediction in $< 1\,\mu\text{s}$. |

---

*End of Documentation Set 1: Project Structure, Workflow, and Usage Manual.*
