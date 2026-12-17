"""Profile qldpc-rs decoding path distribution and per-path mean latency on Rust native code."""

import os
import struct
import subprocess
import sys
import tempfile
import numpy as np
import stim

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from scripts.dem_utils import extract_dem_info


def main():
    circuit_path = os.path.join(REPO_ROOT, "circuits", "X_circuit.stim")
    syndromes_path = os.path.join(REPO_ROOT, "tests", "data", "x_syndromes.npy")

    circuit = stim.Circuit.from_file(circuit_path)
    h, l, priors = extract_dem_info(circuit, prior_dtype=np.float32)
    syndromes = np.load(syndromes_path).astype(np.uint8)
    syndromes = np.ascontiguousarray(syndromes)

    num_checks, num_vars = h.shape
    num_obs = l.shape[0]
    shots = syndromes.shape[0]

    with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as tmp:
        tmp.write(struct.pack("<IIII", num_checks, num_vars, num_obs, shots))
        tmp.write(np.ascontiguousarray(h, dtype=np.uint8).tobytes())
        tmp.write(np.ascontiguousarray(l, dtype=np.uint8).tobytes())
        tmp.write(np.ascontiguousarray(priors, dtype="<f4").tobytes())
        tmp.write(syndromes.tobytes())
        tmp_path = tmp.name

    try:
        res = subprocess.run(
            [
                "cargo",
                "run",
                "--release",
                "--no-default-features",
                "--example",
                "profile_paths",
                "--",
                tmp_path,
            ],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        print("Path distribution on 2,000 golden X_circuit.stim shots (single-thread):")
        print(res.stdout.strip())
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


if __name__ == "__main__":
    main()
