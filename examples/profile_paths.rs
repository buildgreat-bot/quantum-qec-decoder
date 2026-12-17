//! Measure exact single-thread decoding path distribution and per-path latency
//! on binary syndrome inputs exported by `scripts/profile_paths.py`.
//!
//! Run via:
//!   python scripts/profile_paths.py

use qldpc_rs::bp::BpStatus;
use qldpc_rs::decoder::QldpcDecoder;
use qldpc_rs::osd::Osd0Decoder;
use std::env;
use std::fs::File;
use std::io::Read;
use std::time::Instant;

fn read_u32_le(bytes: &[u8], offset: &mut usize) -> usize {
    let val = u32::from_le_bytes(bytes[*offset..*offset + 4].try_into().unwrap());
    *offset += 4;
    val as usize
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 2 {
        eprintln!("Usage: profile_paths <binary_input_path>");
        std::process::exit(2);
    }

    let mut buf = Vec::new();
    File::open(&args[1])
        .expect("Failed to open binary input")
        .read_to_end(&mut buf)
        .expect("Failed to read binary input");

    let mut off = 0usize;
    let num_checks = read_u32_le(&buf, &mut off);
    let num_vars = read_u32_le(&buf, &mut off);
    let num_obs = read_u32_le(&buf, &mut off);
    let shots = read_u32_le(&buf, &mut off);

    let h_len = num_checks * num_vars;
    let h_matrix = &buf[off..off + h_len];
    off += h_len;

    let l_len = num_obs * num_vars;
    let l_matrix = &buf[off..off + l_len];
    off += l_len;

    let mut priors = Vec::with_capacity(num_vars);
    for _ in 0..num_vars {
        let p = f32::from_le_bytes(buf[off..off + 4].try_into().unwrap());
        off += 4;
        priors.push(p);
    }

    let syn_len = shots * num_checks;
    let syndromes = &buf[off..off + syn_len];

    let dec = QldpcDecoder::try_new(
        num_checks, num_vars, h_matrix, num_obs, l_matrix, &priors, 25, 0.625,
    )
    .expect("Invalid decoder inputs");

    let mut ws = dec.graph.create_workspace();
    let mut out_obs = vec![0u8; num_obs];

    // Warmup
    for s in 0..shots.min(50) {
        let syn = &syndromes[s * num_checks..(s + 1) * num_checks];
        dec.decode_shot(syn, &mut ws, &mut out_obs);
    }

    let mut zero_count = 0usize;
    let mut bp_count = 0usize;
    let mut osd_count = 0usize;

    let mut zero_ns = 0u128;
    let mut bp_ns = 0u128;
    let mut osd_ns = 0u128;

    let total_t0 = Instant::now();
    for s in 0..shots {
        let syn = &syndromes[s * num_checks..(s + 1) * num_checks];
        let t0 = Instant::now();
        if syn.iter().all(|&b| b == 0) {
            zero_ns += t0.elapsed().as_nanos();
            zero_count += 1;
            continue;
        }
        match dec.bp.decode(&dec.graph, syn, &mut ws) {
            BpStatus::Converged => {
                for (o, obs_vars) in dec.graph.obs_incident_vars.iter().enumerate() {
                    let mut parity = 0u8;
                    for &v in obs_vars {
                        parity ^= ws.hard_decisions[v];
                    }
                    out_obs[o] = parity;
                }
                bp_ns += t0.elapsed().as_nanos();
                bp_count += 1;
            }
            BpStatus::MaxIterationsReached => {
                let _ = Osd0Decoder::decode(&dec.graph, syn, &mut ws, &mut out_obs);
                osd_ns += t0.elapsed().as_nanos();
                osd_count += 1;
            }
        }
    }
    let total_ns = total_t0.elapsed().as_nanos();

    let pct = |c: usize| (c as f64) * 100.0 / (shots as f64);
    let us_each = |ns: u128, c: usize| {
        if c == 0 {
            0.0
        } else {
            (ns as f64) / 1000.0 / (c as f64)
        }
    };

    println!(
        "shots={} zero={} ({:.2}%) bp_converged={} ({:.2}%) osd0_fallback={} ({:.2}%)",
        shots,
        zero_count,
        pct(zero_count),
        bp_count,
        pct(bp_count),
        osd_count,
        pct(osd_count)
    );
    println!(
        "mean_us_per_shot: zero={:.3} bp_converged={:.2} osd0_fallback={:.2} overall={:.2}",
        us_each(zero_ns, zero_count),
        us_each(bp_ns, bp_count),
        us_each(osd_ns, osd_count),
        (total_ns as f64) / 1000.0 / (shots as f64)
    );
}
