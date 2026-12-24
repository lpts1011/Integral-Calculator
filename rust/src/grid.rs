//! Execute a short postfix program in blocks. Dispatch once per operation
//! per block, not once per pixel. Refinements still use the scalar formula.
const WIDTH: usize = 64;
const DEPTH: usize = 16;

#[link(wasm_import_module = "canvas")]
extern "C" {
    fn sin(x: f64) -> f64;
    fn cos(x: f64) -> f64;
}

#[derive(Default)]
pub struct Grid {
    pub code: Vec<f64>,
}

impl Grid {
    // Code consists of pairs (opcode, literal), with <= 64 instructions.
    pub fn valid(&self) -> bool {
        let mut depth = 0;
        for op in self.code.chunks_exact(2) {
            match op[0] as u8 {
                0..=2 if depth < DEPTH => depth += 1,
                3..=6 if depth >= 2 => depth -= 1,
                7..=11 if depth >= 1 => {}
                _ => return false,
            }
        }
        depth == 1
    }

    pub fn row(&self, xs: &[f64], y: f64, out: &mut [f64]) {
        let mut stack = [[0.0; WIDTH]; DEPTH];
        for (x, dest) in xs.chunks(WIDTH).zip(out.chunks_mut(WIDTH)) {
            let n = x.len();
            let mut sp = 0;
            for op in self.code.chunks_exact(2) {
                let id = op[0] as u8;
                match id {
                    0..=2 => {
                        let top = &mut stack[sp][..n];
                        if id == 0 {
                            top.copy_from_slice(x);
                        } else {
                            top.fill(if id == 1 { y } else { op[1] });
                        }
                        sp += 1;
                    }
                    3..=6 => {
                        sp -= 1;
                        let (lower, upper) = stack.split_at_mut(sp);
                        let a = &mut lower[sp - 1];
                        let b = &upper[0];
                        match id {
                            3 => {
                                for i in 0..n {
                                    a[i] += b[i];
                                }
                            }
                            4 => {
                                for i in 0..n {
                                    a[i] *= b[i];
                                }
                            }
                            5 => {
                                for i in 0..n {
                                    a[i] /= b[i];
                                }
                            }
                            _ => {
                                for i in 0..n {
                                    // Match special.js: suppress roundoff on coincident sides.
                                    let diff = a[i] - b[i];
                                    let limit = 8e-16 * (a[i].abs() + b[i].abs());
                                    a[i] = if diff.abs() <= limit { 0.0 } else { diff };
                                }
                            }
                        }
                    }
                    _ => {
                        let top = &mut stack[sp - 1][..n];
                        match id {
                            7 => {
                                for v in top {
                                    *v *= *v;
                                }
                            }
                            8 => {
                                for v in top {
                                    *v = v.sqrt();
                                }
                            }
                            9 => {
                                for v in top {
                                    *v = v.abs();
                                }
                            }
                            // Use the same transcendental functions as the scalar
                            // reader to keep near-zero decisions identical.
                            10 => {
                                for v in top {
                                    *v = unsafe { sin(*v) };
                                }
                            }
                            11 => {
                                for v in top {
                                    *v = unsafe { cos(*v) };
                                }
                            }
                            _ => unreachable!(),
                        }
                    }
                }
            }
            dest.copy_from_slice(&stack[0][..n]);
        }
    }
}
