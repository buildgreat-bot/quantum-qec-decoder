//! Top-level hybrid BP-OSD Decoder combining Belief Propagation with OSD-0 fallback.
//!
//! Truly zero-allocation in the hot loop: all operations write into pre-allocated slices.

use crate::bp::{BpDecoder, BpStatus};
use crate::osd::Osd0Decoder;
use crate::tanner::{DecoderWorkspace, TannerGraph};
use rayon::prelude::*;
use std::cell::RefCell;
use std::time::Instant;

/// Exit tier codes for per-shot telemetry.
pub const TIER_ZERO_SYNDROME: u8 = 0;
pub const TIER_BP_EARLY_EXIT: u8 = 1;
pub const TIER_OSD0_FALLBACK: u8 = 2;

/// Per-shot telemetry recorded by [`QldpcDecoder::decode_shot_instrumented`].
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub struct ShotTelemetry {
    pub status: bool,
    pub tier: u8,
    pub bp_iters: usize,
    pub bp_converged: bool,
}

pub struct QldpcDecoder {
    pub graph: TannerGraph,
    pub bp: BpDecoder,
}

impl QldpcDecoder {
    /// Fallible constructor enforcing dimensions, binary entries, and BP parameter bounds.
    pub fn try_new(
        num_checks: usize,
        num_vars: usize,
        h_matrix: &[u8],
        num_obs: usize,
        l_matrix: &[u8],
        priors: &[f32],
        max_bp_iters: usize,
        bp_alpha: f32,
    ) -> Result<Self, String> {
        if num_checks == 0 {
            return Err("h_matrix must have at least 1 row (checks > 0)".to_string());
        }
        if num_vars == 0 {
            return Err("h_matrix must have at least 1 column (variables > 0)".to_string());
        }
        if num_obs == 0 {
            return Err("l_matrix must have at least 1 row (observables k > 0)".to_string());
        }
        if h_matrix.len() != num_checks * num_vars {
            return Err(format!(
                "Dimension mismatch: H expected {} elements ({}x{}), got {}",
                num_checks * num_vars,
                num_checks,
                num_vars,
                h_matrix.len()
            ));
        }
        if l_matrix.len() != num_obs * num_vars {
            return Err(format!(
                "Dimension mismatch: L expected {} elements ({}x{}), got {}",
                num_obs * num_vars,
                num_obs,
                num_vars,
                l_matrix.len()
            ));
        }
        if priors.len() != num_vars {
            return Err(format!(
                "Dimension mismatch: priors has {} elements, but code has {} variables",
                priors.len(),
                num_vars
            ));
        }
        if !(1..=10_000).contains(&max_bp_iters) {
            return Err(format!(
                "Invalid max_bp_iters: {}. max_bp_iters must be between 1 and 10,000",
                max_bp_iters
            ));
        }
        if !bp_alpha.is_finite() || bp_alpha <= 0.0 || bp_alpha > 1.0 {
            return Err(format!(
                "Invalid bp_alpha: {}. bp_alpha must be finite and in the interval (0, 1]",
                bp_alpha
            ));
        }
        for &p in priors {
            if !p.is_finite() || p <= 0.0 || p >= 1.0 {
                return Err(format!(
                    "Invalid prior probability: {}. Priors must be finite and in the open interval (0, 1)",
                    p
                ));
            }
        }
        for &val in h_matrix {
            if val > 1 {
                return Err(format!(
                    "Invalid H matrix entry: {}. Parity check matrix entries must be binary (0 or 1)",
                    val
                ));
            }
        }
        for &val in l_matrix {
            if val > 1 {
                return Err(format!(
                    "Invalid L matrix entry: {}. Observable matrix entries must be binary (0 or 1)",
                    val
                ));
            }
        }

        let graph = TannerGraph::new(num_checks, num_vars, h_matrix, num_obs, l_matrix, priors);
        let bp = BpDecoder::new(max_bp_iters, bp_alpha);
        Ok(Self { graph, bp })
    }

    pub fn new(
        num_checks: usize,
        num_vars: usize,
        h_matrix: &[u8],
        num_obs: usize,
        l_matrix: &[u8],
        priors: &[f32],
        max_bp_iters: usize,
        bp_alpha: f32,
    ) -> Self {
        Self::try_new(
            num_checks,
            num_vars,
            h_matrix,
            num_obs,
            l_matrix,
            priors,
            max_bp_iters,
            bp_alpha,
        )
        .unwrap_or_else(|e| panic!("{e}"))
    }

    #[inline]
    fn project_bp_observables(&self, ws: &DecoderWorkspace, out: &mut [u8]) {
        for (k, obs_vars) in self.graph.obs_incident_vars.iter().enumerate() {
            let mut parity = 0u8;
            for &v in obs_vars {
                parity ^= ws.hard_decisions[v];
            }
            out[k] = parity;
        }
    }

    /// Decodes a single syndrome shot into a pre-allocated output buffer `out`.
    ///
    /// Performs ZERO heap allocations.
    pub fn decode_shot(&self, syndrome: &[u8], ws: &mut DecoderWorkspace, out: &mut [u8]) -> bool {
        assert_eq!(out.len(), self.graph.num_obs);
        out.fill(0);

        // 1. Instant Fast Path: zero syndrome
        if syndrome.iter().all(|&s| s == 0) {
            return true;
        }

        // 2. Step 1: Run Normalized Min-Sum Belief Propagation
        let bp_status = self.bp.decode(&self.graph, syndrome, ws);

        if bp_status == BpStatus::Converged {
            // BP found an exact valid error pattern matching the syndrome
            self.project_bp_observables(ws, out);
            return true;
        }

        // 3. Step 2: BP did not converge -> OSD-0 Bit-Parallel Fallback
        Osd0Decoder::decode(&self.graph, syndrome, ws, out)
    }

    /// Decodes a single syndrome shot and returns exit tier and BP iteration telemetry.
    ///
    /// Performs ZERO heap allocations.
    pub fn decode_shot_instrumented(
        &self,
        syndrome: &[u8],
        ws: &mut DecoderWorkspace,
        out: &mut [u8],
    ) -> ShotTelemetry {
        assert_eq!(out.len(), self.graph.num_obs);
        out.fill(0);

        if syndrome.iter().all(|&s| s == 0) {
            return ShotTelemetry {
                status: true,
                tier: TIER_ZERO_SYNDROME,
                bp_iters: 0,
                bp_converged: false,
            };
        }

        let (bp_status, bp_iters) = self.bp.decode_with_iters(&self.graph, syndrome, ws);
        if bp_status == BpStatus::Converged {
            self.project_bp_observables(ws, out);
            return ShotTelemetry {
                status: true,
                tier: TIER_BP_EARLY_EXIT,
                bp_iters,
                bp_converged: true,
            };
        }

        let status = Osd0Decoder::decode(&self.graph, syndrome, ws, out);
        ShotTelemetry {
            status,
            tier: TIER_OSD0_FALLBACK,
            bp_iters,
            bp_converged: false,
        }
    }

    /// Sequentially profiles each shot on a single thread with one pre-allocated workspace.
    ///
    /// Executes `warmup_shots` unmeasured shots first, then records `(predictions, telemetry, latencies_ns)`.
    pub fn decode_batch_streaming_profiled(
        &self,
        syndromes: &[u8],
        shots: usize,
        warmup_shots: usize,
    ) -> (Vec<u8>, Vec<ShotTelemetry>, Vec<u64>) {
        assert_eq!(syndromes.len(), shots * self.graph.num_checks);

        let m = self.graph.num_checks;
        let k = self.graph.num_obs;

        let mut results = vec![0u8; shots * k];
        let mut telemetry = Vec::with_capacity(shots);
        let mut latencies_ns = Vec::with_capacity(shots);

        let mut ws = self.graph.create_workspace();
        let mut warmup_out = vec![0u8; k];
        for i in 0..warmup_shots.min(shots) {
            let syn = &syndromes[i * m..(i + 1) * m];
            let _ = self.decode_shot_instrumented(syn, &mut ws, &mut warmup_out);
        }

        for shot_idx in 0..shots {
            let syn = &syndromes[shot_idx * m..(shot_idx + 1) * m];
            let out_shot = &mut results[shot_idx * k..(shot_idx + 1) * k];
            let t0 = Instant::now();
            let tel = self.decode_shot_instrumented(syn, &mut ws, out_shot);
            let elapsed_ns = t0.elapsed().as_nanos().min(u64::MAX as u128) as u64;
            telemetry.push(tel);
            latencies_ns.push(elapsed_ns);
        }

        (results, telemetry, latencies_ns)
    }

    /// Decodes a batch of shots in parallel across all available CPU threads using Rayon.
    ///
    /// Pre-allocates a single contiguous output buffer and writes directly into it in parallel.
    /// Internal decoding threads perform ZERO heap allocations.
    /// Safely handles different circuit sizes across consecutive calls on the same thread pool.
    pub fn decode_batch(&self, syndromes: &[u8], shots: usize) -> Vec<u8> {
        self.decode_batch_with_status(syndromes, shots).0
    }

    /// Decodes a batch of shots returning both the observable predictions and a success flag per shot.
    pub fn decode_batch_with_status(&self, syndromes: &[u8], shots: usize) -> (Vec<u8>, Vec<bool>) {
        assert_eq!(syndromes.len(), shots * self.graph.num_checks);

        thread_local! {
            static THREAD_WS: RefCell<Option<DecoderWorkspace>> = const { RefCell::new(None) };
        }

        let m = self.graph.num_checks;
        let k = self.graph.num_obs;

        let mut results = vec![0u8; shots * k];
        let mut statuses = vec![false; shots];

        results
            .par_chunks_exact_mut(k)
            .zip(statuses.par_iter_mut())
            .enumerate()
            .for_each(|(shot_idx, (out_shot, out_status))| {
                let syn = &syndromes[shot_idx * m..(shot_idx + 1) * m];
                THREAD_WS.with(|cell| {
                    let mut opt = cell.borrow_mut();
                    let needs_realloc = match opt.as_ref() {
                        None => true,
                        Some(ws) => {
                            ws.posterior_llrs.len() != self.graph.num_vars
                                || ws.msg_c_to_v.len() != self.graph.num_edges
                                || ws.osd_pivot_assigned.len() != self.graph.num_checks
                        }
                    };
                    if needs_realloc {
                        *opt = Some(self.graph.create_workspace());
                    }
                    let ws = opt.as_mut().unwrap();
                    *out_status = self.decode_shot(syn, ws, out_shot);
                });
            });

        (results, statuses)
    }
}
