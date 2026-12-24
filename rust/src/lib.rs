//! The graph's numerical kernels. One synchronous call per plot. The browser
//! copies the flat result buffers before the next call reuses them.
use std::cell::RefCell;

mod contour;
mod curve;
mod grid;

#[link(wasm_import_module = "canvas")]
extern "C" {
    fn evaluate(x: f64, y: f64) -> f64;
}

#[inline]
fn value(x: f64, y: f64) -> f64 {
    // The host binds a numeric function for the duration of the call.
    unsafe { evaluate(x, y) }
}

#[derive(Default)]
struct Output {
    grid: grid::Grid,
    // Implicit plots: segments, dots and areas. Explicit plots use slot 0
    // for interleaved x,y pairs with a NaN pair separating pieces.
    buffers: [Vec<f64>; 3],
}

thread_local! {
    static OUTPUT: RefCell<Output> = RefCell::new(Output::default());
}

#[no_mangle]
pub extern "C" fn prepare(instructions: usize) -> *mut f64 {
    OUTPUT.with_borrow_mut(|o| {
        o.grid.code.resize(instructions.min(64) * 2, 0.0);
        o.grid.code.as_mut_ptr()
    })
}

#[no_mangle]
pub extern "C" fn pointer(slot: usize) -> *const f64 {
    OUTPUT.with_borrow(|o| o.buffers[slot].as_ptr())
}

#[no_mangle]
pub extern "C" fn length(slot: usize) -> usize {
    OUTPUT.with_borrow(|o| o.buffers[slot].len())
}

#[no_mangle]
pub extern "C" fn contours(
    left: f64,
    bottom: f64,
    across: usize,
    up: usize,
    size: f64,
    quick: bool,
    tolerance: f64,
    stretch: f64,
) -> usize {
    OUTPUT.with_borrow_mut(|o| {
        o.buffers.iter_mut().for_each(Vec::clear);
        contour::pass(
            &o.grid,
            stretch,
            &mut o.buffers,
            left,
            bottom,
            across,
            up,
            size,
            quick,
            tolerance,
        )
    })
}

#[no_mangle]
pub extern "C" fn curve(first: f64, intervals: usize, step: f64, scale: f64, low: f64, high: f64) {
    OUTPUT.with_borrow_mut(|o| {
        let out = &mut o.buffers[0];
        out.clear();
        curve::sample(&o.grid, out, first, intervals, step, scale, low, high);
    });
}
