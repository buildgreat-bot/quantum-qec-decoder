import os
import hashlib
import numpy as np
import pytest
import stim

from qldpc_rs import QldpcDecoder
from scripts.dem_utils import extract_dem_info


@pytest.mark.timeout(60)
def test_platform_independent_golden_decoding():
    """Platform-independent golden test verifying bit-identical output.

    Loads 2,000 fixed syndrome vectors from tests/data/x_syndromes.npy and
    asserts that decode_batch produces observables matching the golden SHA256
    hash in tests/data/x_expected.sha256.
    """
    tests_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(tests_dir)

    circuit_path = os.path.join(repo_root, "circuits", "X_circuit.stim")
    syndromes_path = os.path.join(tests_dir, "data", "x_syndromes.npy")
    expected_hash_path = os.path.join(tests_dir, "data", "x_expected.sha256")

    assert os.path.exists(circuit_path), f"Missing circuit: {circuit_path}"
    assert os.path.exists(syndromes_path), f"Missing golden syndromes: {syndromes_path}"
    assert os.path.exists(expected_hash_path), f"Missing expected hash file: {expected_hash_path}"

    with open(expected_hash_path, "r", encoding="utf-8") as f:
        expected_hash = f.read().strip()

    circuit = stim.Circuit.from_file(circuit_path)
    H, L, priors = extract_dem_info(circuit)

    dec = QldpcDecoder(H, L, priors, max_bp_iters=25, bp_alpha=0.625)
    syndromes = np.load(syndromes_path)
    assert syndromes.dtype == np.uint8
    assert syndromes.shape == (2000, 70)

    preds = dec.decode_batch(syndromes)
    actual_hash = hashlib.sha256(preds.tobytes()).hexdigest()

    assert actual_hash == expected_hash, (
        f"Golden hash mismatch!\nExpected: {expected_hash}\nActual:   {actual_hash}"
    )
