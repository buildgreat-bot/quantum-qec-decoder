use qldpc_rs::decoder::QldpcDecoder;
use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};

struct CountingAllocator;

static TRACKING: AtomicBool = AtomicBool::new(false);
static ALLOC_COUNT: AtomicUsize = AtomicUsize::new(0);
static ALLOC_BYTES: AtomicUsize = AtomicUsize::new(0);

unsafe impl GlobalAlloc for CountingAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        if TRACKING.load(Ordering::Relaxed) {
            ALLOC_COUNT.fetch_add(1, Ordering::Relaxed);
            ALLOC_BYTES.fetch_add(layout.size(), Ordering::Relaxed);
        }
        unsafe { System.alloc(layout) }
    }

    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        unsafe { System.dealloc(ptr, layout) }
    }
}

#[global_allocator]
static GLOBAL: CountingAllocator = CountingAllocator;

#[test]
fn test_decode_shot_zero_heap_allocations_in_steady_state() {
    // 66-bit multi-word (M=65, W=2) test matrix exercising zero-syndrome, BP, and OSD-0 paths.
    let m = 65;
    let n = 66;
    let mut h = vec![0u8; m * n];
    for i in 0..m {
        h[i * n + i] = 1;
        h[i * n + (i + 1)] = 1;
    }
    let mut l = vec![0u8; n];
    l[0] = 1;
    let priors = vec![0.05f32; n];

    // 1. Decoder with max_bp_iters=20 (converges in BP) and 2. max_bp_iters=1 (forces OSD-0)
    let dec_bp = QldpcDecoder::new(m, n, &h, 1, &l, &priors, 20, 0.625);
    let dec_osd = QldpcDecoder::new(m, n, &h, 1, &l, &priors, 1, 0.625);

    let mut ws = dec_bp.graph.create_workspace();
    let mut out = vec![0u8; 1];

    let syn_zero = vec![0u8; m];
    let mut syn_one = vec![0u8; m];
    syn_one[0] = 1;
    let mut syn_hi = vec![0u8; m];
    syn_hi[64] = 1;

    // Warmup each path once before tracking
    dec_bp.decode_shot(&syn_zero, &mut ws, &mut out);
    dec_bp.decode_shot(&syn_one, &mut ws, &mut out);
    dec_osd.decode_shot(&syn_hi, &mut ws, &mut out);

    ALLOC_COUNT.store(0, Ordering::SeqCst);
    ALLOC_BYTES.store(0, Ordering::SeqCst);
    TRACKING.store(true, Ordering::SeqCst);

    for _ in 0..50 {
        assert!(dec_bp.decode_shot(&syn_zero, &mut ws, &mut out));
        assert!(dec_bp.decode_shot(&syn_one, &mut ws, &mut out));
        assert!(dec_osd.decode_shot(&syn_hi, &mut ws, &mut out));
        let _ = dec_osd.decode_shot_instrumented(&syn_hi, &mut ws, &mut out);
    }

    TRACKING.store(false, Ordering::SeqCst);
    assert_eq!(
        ALLOC_COUNT.load(Ordering::SeqCst),
        0,
        "Expected 0 heap allocations in steady-state decode_shot"
    );
    assert_eq!(
        ALLOC_BYTES.load(Ordering::SeqCst),
        0,
        "Expected 0 heap bytes allocated in steady-state decode_shot"
    );
}
