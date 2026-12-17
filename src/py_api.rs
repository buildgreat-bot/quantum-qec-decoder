//! PyO3 Python bindings for qldpc-rs with strict layout, shape, and value validation.

use crate::decoder::QldpcDecoder;
use numpy::{PyArray1, PyArrayMethods, PyReadonlyArray1, PyReadonlyArray2, PyUntypedArrayMethods};
use pyo3::exceptions::{PyTypeError, PyValueError};
use pyo3::prelude::*;
use pyo3::types::PyTuple;

#[pyclass(name = "QldpcDecoder")]
pub struct PyQldpcDecoder {
    inner: QldpcDecoder,
}

#[pymethods]
impl PyQldpcDecoder {
    #[new]
    #[pyo3(signature = (h_matrix, l_matrix, priors, max_bp_iters=30, bp_alpha=0.625))]
    pub fn new(
        h_matrix: &Bound<'_, PyAny>,
        l_matrix: &Bound<'_, PyAny>,
        priors: &Bound<'_, PyAny>,
        max_bp_iters: isize,
        bp_alpha: f32,
    ) -> PyResult<Self> {
        let h_matrix: PyReadonlyArray2<u8> = h_matrix.extract().map_err(|_| {
            PyTypeError::new_err(
                "h_matrix must be a 2D numpy.ndarray with dtype=uint8 (e.g. np.asarray(h_matrix, dtype=np.uint8))",
            )
        })?;
        let l_matrix: PyReadonlyArray2<u8> = l_matrix.extract().map_err(|_| {
            PyTypeError::new_err(
                "l_matrix must be a 2D numpy.ndarray with dtype=uint8 (e.g. np.asarray(l_matrix, dtype=np.uint8))",
            )
        })?;
        let priors: PyReadonlyArray1<f32> = priors.extract().map_err(|_| {
            PyTypeError::new_err(
                "priors must be a 1D numpy.ndarray with dtype=float32 (e.g. np.asarray(priors, dtype=np.float32))",
            )
        })?;

        if max_bp_iters < 0 {
            return Err(PyValueError::new_err(format!(
                "Invalid max_bp_iters: {}. max_bp_iters must be between 1 and 10,000",
                max_bp_iters
            )));
        }

        // Enforce C-contiguous memory layout before taking flat slices
        let arr_h = h_matrix.as_array();
        if !arr_h.is_standard_layout() {
            return Err(PyValueError::new_err(
                "h_matrix must be C-contiguous (standard row-major layout)",
            ));
        }

        let arr_l = l_matrix.as_array();
        if !arr_l.is_standard_layout() {
            return Err(PyValueError::new_err(
                "l_matrix must be C-contiguous (standard row-major layout)",
            ));
        }

        let shape_h = h_matrix.shape();
        let num_checks = shape_h[0];
        let num_vars = shape_h[1];

        let shape_l = l_matrix.shape();
        let num_obs = shape_l[0];
        let l_vars = shape_l[1];

        if num_vars != l_vars {
            return Err(PyValueError::new_err(format!(
                "Dimension mismatch: H has {} columns, but L has {} columns",
                num_vars, l_vars
            )));
        }

        let h_slice = h_matrix.as_slice()?;
        let l_slice = l_matrix.as_slice()?;
        let p_slice = priors.as_slice()?;

        let inner = QldpcDecoder::try_new(
            num_checks,
            num_vars,
            h_slice,
            num_obs,
            l_slice,
            p_slice,
            max_bp_iters as usize,
            bp_alpha,
        )
        .map_err(PyValueError::new_err)?;

        Ok(Self { inner })
    }

    /// Decodes a 2D numpy array of syndromes of shape (shots, num_checks) -> (shots, num_obs).
    ///
    /// If `return_status=True`, returns a tuple `(y_pred, status)` where `status` is a 1D boolean
    /// array indicating per-shot decoding success (BP convergence or exact OSD-0 solution).
    /// Validates C-contiguity, dimensions, and binary values {0, 1}.
    /// Releases the Python GIL during decoding to allow multi-threaded Rayon execution.
    #[pyo3(signature = (syndromes, return_status=false))]
    pub fn decode_batch<'py>(
        &self,
        py: Python<'py>,
        syndromes: &Bound<'_, PyAny>,
        return_status: bool,
    ) -> PyResult<Py<PyAny>> {
        let syndromes: PyReadonlyArray2<u8> = syndromes.extract().map_err(|_| {
            PyTypeError::new_err(
                "syndromes must be a 2D numpy.ndarray with dtype=uint8 (e.g. np.asarray(syndromes, dtype=np.uint8))",
            )
        })?;
        let arr_syn = syndromes.as_array();
        if !arr_syn.is_standard_layout() {
            return Err(PyValueError::new_err(
                "Syndrome array must be C-contiguous (standard row-major layout, e.g. np.ascontiguousarray)",
            ));
        }

        let shape = syndromes.shape();
        let shots = shape[0];
        let num_checks = shape[1];

        if num_checks != self.inner.graph.num_checks {
            return Err(PyValueError::new_err(format!(
                "Dimension mismatch: Expected syndrome array with {} check columns, got {}",
                self.inner.graph.num_checks, num_checks
            )));
        }

        let syn_slice = syndromes.as_slice()?;

        // Validate that syndrome values are binary {0, 1}
        for &val in syn_slice {
            if val > 1 {
                return Err(PyValueError::new_err(format!(
                    "Invalid syndrome value: {}. Syndrome entries must be 0 or 1",
                    val
                )));
            }
        }

        // Release the Python GIL so Rayon can use all CPU cores at 100% speed
        let (flat_results, statuses) =
            py.detach(|| self.inner.decode_batch_with_status(syn_slice, shots));

        let num_obs = self.inner.graph.num_obs;
        let py_flat = PyArray1::from_vec(py, flat_results);
        let py_2d = py_flat.reshape([shots, num_obs])?;

        if return_status {
            let py_status = PyArray1::from_vec(py, statuses);
            let tuple = PyTuple::new(py, &[py_2d.into_any(), py_status.into_any()])?;
            Ok(tuple.into_any().unbind())
        } else {
            Ok(py_2d.into_any().unbind())
        }
    }
}
