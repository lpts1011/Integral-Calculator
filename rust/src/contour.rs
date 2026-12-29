//! Adaptive contours. Keep the same traversal, thresholds and rounding as
//! implicit.js so dragging a line does not change its topology.
type Point = [f64; 2];
type Corners = [f64; 4];

struct Plot<'a> {
    output: &'a mut [Vec<f64>; 3],
    quick: bool,
    tolerance: f64,
    calls: usize,
}

impl Plot<'_> {
    #[inline]
    fn at(&mut self, x: f64, y: f64) -> f64 {
        self.calls += 1;
        let f = super::value(x, y);
        if f.abs() <= self.tolerance {
            0.0
        } else {
            f
        }
    }

    // A sign change counts only when the residual actually approaches zero.
    fn crossing(&mut self, a: Point, fa: f64, b: Point, fb: f64) -> Option<Point> {
        let small = (if self.quick { 0.05 } else { 0.002 }) * (fa.abs() + fb.abs());
        let start = fa.abs().min(fb.abs());
        let (mut lo, mut hi, mut below, mut above) = (0.0, 1.0, fa, fb);
        for n in 0..40 {
            let t = if n % 3 == 2 {
                (lo + hi) / 2.0
            } else {
                lo + (hi - lo) * (below / (below - above))
            };
            let p = between(a, b, t);
            let f = self.at(p[0], p[1]);
            if f.abs() <= small {
                return Some(p);
            }
            if !f.is_finite() || (n == 14 && f.abs() > start / 2.0) {
                return None;
            }
            if (f < 0.0) == (below < 0.0) {
                lo = t;
                below = f;
            } else {
                hi = t;
                above = f;
            }
        }
        None
    }

    fn ending(&mut self, a: Point, fa: f64, b: Point) -> Option<Point> {
        let (mut inside, mut outside, mut value) = (0.0, 1.0, fa);
        for n in 0..50 {
            let t = (inside + outside) / 2.0;
            let p = between(a, b, t);
            let f = self.at(p[0], p[1]);
            if f.is_finite() {
                inside = t;
                value = f;
            } else {
                outside = t;
            }
            if (value < 0.0) != (fa < 0.0) {
                return self.crossing(a, fa, between(a, b, inside), value);
            }
            if n == 12 && value.abs() > fa.abs() / 4.0 {
                return None;
            }
        }
        (value.abs() <= 1e-6 * fa.abs()).then(|| between(a, b, inside))
    }

    // A local quadratic model distinguishes crossing branches from a saddle.
    fn level(&mut self, x: f64, y: f64, h: f64) -> (Point, f64, f64) {
        let f = self.at(x, y);
        let (e, w, n, s) = (
            self.at(x + h, y),
            self.at(x - h, y),
            self.at(x, y + h),
            self.at(x, y - h),
        );
        let twist = (self.at(x + h, y + h) - self.at(x - h, y + h) - self.at(x + h, y - h)
            + self.at(x - h, y - h))
            / 4.0;
        let (gx, gy, xx, yy) = (
            (e - w) / 2.0,
            (n - s) / 2.0,
            e + w - 2.0 * f,
            n + s - 2.0 * f,
        );
        let det = xx * yy - twist * twist;
        let (dx, dy) = ((twist * gy - yy * gx) / det, (twist * gx - xx * gy) / det);
        if !(dx.abs() <= 1.5 && dy.abs() <= 1.5) {
            return ([x, y], f, 0.0);
        }
        let p = [x + dx * h, y + dy * h];
        (p, self.at(p[0], p[1]), det.abs().sqrt())
    }

    fn emit(&mut self, x: f64, y: f64, s: f64, f: Corners) -> bool {
        let corners = [[x, y], [x + s, y], [x + s, y + s], [x, y + s]];
        let mut points = [[0.0; 2]; 4];
        let mut count = 0;
        for i in 0..4 {
            let j = (i + 1) % 4;
            let (a, b, fa, fb) = (corners[i], corners[j], f[i], f[j]);
            let p = match (fa.is_finite(), fb.is_finite()) {
                (true, true) if (fa < 0.0) != (fb < 0.0) => self.crossing(a, fa, b, fb),
                (true, false) => self.ending(a, fa, b),
                (false, true) => self.ending(b, fb, a),
                _ => None,
            };
            if let Some(p) = p {
                points[count] = p;
                count += 1;
            }
        }
        match count {
            2 => {
                self.output[0].extend(points[0]);
                self.output[0].extend(points[1]);
            }
            4 => {
                let (centre, value, room) = self.level(x + s / 2.0, y + s / 2.0, s / 2.0);
                if value.abs() < 0.02 * room {
                    for p in points {
                        self.output[0].extend(p);
                        self.output[0].extend(centre);
                    }
                } else {
                    if (value < 0.0) != (f[0] < 0.0) {
                        points.rotate_right(1);
                    }
                    for p in points {
                        self.output[0].extend(p);
                    }
                }
            }
            _ => return false,
        }
        true
    }

    fn cover(&mut self, x: f64, y: f64, s: f64) {
        let areas = &mut self.output[2];
        if let Some(n) = areas.len().checked_sub(4) {
            if areas[n + 1] == y
                && areas[n + 3] == s
                && (areas[n] + areas[n + 2] - x).abs() < 1e-6 * s
            {
                areas[n + 2] = x + s - areas[n];
                return;
            }
        }
        areas.extend([x, y, s, s]);
    }

    fn cell(&mut self, x: f64, y: f64, s: f64, f: Corners, depth: u8) -> bool {
        let mut count = 0;
        let mut zeros = 0;
        let mut negative = 0;
        let mut least = f64::INFINITY;
        for v in f {
            if !v.is_finite() {
                continue;
            }
            count += 1;
            zeros += (v == 0.0) as u8;
            negative += (v < 0.0) as u8;
            least = least.min(v.abs());
        }
        if count == 0 {
            return false;
        }
        if zeros == 4 {
            self.cover(x, y, s);
            return true;
        }
        let whole = count == 4;
        let mixed = negative > 0 && negative < count;
        if whole && !mixed && least > spread(f) {
            return false;
        }
        if depth == 0 {
            if whole && zeros >= 2 {
                self.cover(x, y, s);
                return true;
            }
            return self.emit(x, y, s, f);
        }
        let [a, b, c, d] = f;
        let h = s / 2.0;
        let mid = self.at(x + h, y + h);
        let bend = (mid - (a + b + c + d) / 4.0).abs();
        if whole && !mixed && zeros == 0 && least > 2.0 * bend {
            return false;
        }
        let saddle = (a < 0.0) == (c < 0.0) && (b < 0.0) == (d < 0.0);
        if whole
            && mixed
            && zeros < 2
            && !saddle
            && bend < 0.05 * spread(f)
            && self.emit(x, y, s, f)
        {
            return true;
        }

        let south = self.at(x + h, y);
        let east = self.at(x + s, y + h);
        let north = self.at(x + h, y + s);
        let west = self.at(x, y + h);
        // All four children contribute geometry, even after the first hit.
        self.cell(x, y, h, [a, south, mid, west], depth - 1)
            | self.cell(x + h, y, h, [south, b, east, mid], depth - 1)
            | self.cell(x + h, y + h, h, [mid, east, c, north], depth - 1)
            | self.cell(x, y + h, h, [west, mid, north, d], depth - 1)
    }

    // A double root may touch zero without changing sign.
    fn fall(&mut self, x: f64, y: f64, s: f64, mut px: f64, mut py: f64) -> Option<Point> {
        let h = s * 1e-3;
        let start = self.at(px, py).abs();
        let mut value = start;
        for _ in 0..12 {
            if value <= 1e-9 * start {
                return Some([px, py]);
            }
            let gx = (self.at(px + h, py) - self.at(px - h, py)) / (2.0 * h);
            let gy = (self.at(px, py + h) - self.at(px, py - h)) / (2.0 * h);
            let f = self.at(px, py);
            let steep = gx * gx + gy * gy;
            px -= 2.0 * f * gx / steep;
            py -= 2.0 * f * gy / steep;
            let next = self.at(px, py).abs();
            if !((px - x - s / 2.0).abs() <= s
                && (py - y - s / 2.0).abs() <= s
                && next < value / 2.0)
            {
                return None;
            }
            value = next;
        }
        None
    }

    fn touch(&mut self, x: f64, y: f64, s: f64) {
        if self.fall(x, y, s, x + s / 2.0, y + s / 2.0).is_none() {
            return;
        }
        for i in 0..16 {
            let px = x + ((i % 4) as f64 + 0.5) * s / 4.0;
            let py = y + ((i / 4) as f64 + 0.5) * s / 4.0;
            if let Some(p) = self.fall(x, y, s, px, py) {
                self.output[1].extend(p);
            }
        }
    }
}

fn between(a: Point, b: Point, t: f64) -> Point {
    [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t]
}

fn spread([a, b, c, d]: Corners) -> f64 {
    a.max(b).max(c.max(d)) - a.min(b).min(c.min(d))
}

pub fn pass(
    grid: &super::grid::Grid,
    stretch: f64,
    output: &mut [Vec<f64>; 3],
    left: f64,
    bottom: f64,
    across: usize,
    up: usize,
    size: f64,
    quick: bool,
    tolerance: f64,
) -> usize {
    let mut plot = Plot {
        output,
        quick,
        tolerance,
        calls: 0,
    };
    let x_at = |i: usize| (left + i as f64 + 0.1371) * size;
    let y_at = |j: usize| (bottom + j as f64 + 0.2913) * size;
    let stride = across + 1;
    let mut values = vec![0.0; stride * (up + 1)];
    if grid.valid() {
        let xs: Vec<_> = (0..stride).map(x_at).collect();
        for (j, row) in values.chunks_mut(stride).enumerate() {
            grid.row(&xs, y_at(j) / stretch, row);
        }
        plot.calls = values.len();
        if tolerance >= 0.0 {
            for v in &mut values {
                if v.abs() <= tolerance {
                    *v = 0.0;
                }
            }
        }
    } else {
        for (j, row) in values.chunks_mut(stride).enumerate() {
            let y = y_at(j);
            for (i, v) in row.iter_mut().enumerate() {
                *v = plot.at(x_at(i), y);
            }
        }
    }
    let corners = |n: usize| {
        [
            values[n],
            values[n + 1],
            values[n + stride + 1],
            values[n + stride],
        ]
    };
    let mut near = Vec::new();
    let mut active = 0;
    for j in 0..up {
        for i in 0..across {
            let n = j * stride + i;
            let f = corners(n);
            let whole = f.iter().all(|v| v.is_finite()) && spread(f).is_finite();
            if whole && f.iter().all(|v| v.abs() > spread(f)) {
                continue;
            }
            if f.iter().any(|v| !v.is_nan() && *v != 0.0) {
                active += 1;
            }
            near.push((n, whole));
        }
    }
    let depth = if quick || active >= 20_000 {
        0
    } else if active >= 12_000 {
        1
    } else {
        2
    };
    for (n, whole) in near {
        let x = x_at(n % stride);
        let y = y_at(n / stride);
        if !plot.cell(x, y, size, corners(n), depth) && !quick && whole {
            plot.touch(x, y, size);
        }
    }
    plot.calls
}
