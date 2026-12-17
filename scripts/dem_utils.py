"""Shared Stim Detector Error Model (DEM) matrix extraction helper."""

import numpy as np


def extract_dem_info(circuit, prior_dtype=np.float32):
    """Extract binary H, L matrices and merged prior probabilities from a Stim circuit.

    Duplicate `(detectors, observables)` hyperedge columns in the flattened DEM are
    merged assuming independent occurrence (`q * (1 - p) + p * (1 - q)`).

    Parameters
    ----------
    circuit : stim.Circuit
        Simulated noisy quantum circuit.
    prior_dtype : numpy.dtype, default np.float32
        Floating-point dtype for the returned prior probability vector.

    Returns
    -------
    tuple[np.ndarray, np.ndarray, np.ndarray]
        H (M x N uint8), L (k x N uint8), and priors (N,) arrays.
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
        if key in columns:
            q = priors[columns[key]]
            priors[columns[key]] = q * (1 - p) + p * (1 - q)
        else:
            columns[key] = len(priors)
            priors.append(p)
    H = np.zeros((dem.num_detectors, len(priors)), dtype=np.uint8)
    L = np.zeros((dem.num_observables, len(priors)), dtype=np.uint8)
    for (detectors, observables), j in columns.items():
        H[list(detectors), j] = 1
        L[list(observables), j] = 1
    return H, L, np.asarray(priors, dtype=prior_dtype)
