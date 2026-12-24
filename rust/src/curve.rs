//! Adaptive sampling in graph coordinates. An isolated undefined sample
//! may be a removable hole. A jump must end the current path.
type Point = [f64; 2];

struct Sampler {
    scale: f64,
    low: f64,
    high: f64,
    calls: usize,
}

impl Sampler {
    fn at(&mut self, x: f64) -> Point {
        self.calls += 1;
        [x, super::value(x, 0.0)]
    }

    fn apart(&self, a: Point, b: Point) -> bool {
        (a[1] - b[1]).abs() * self.scale > 1.5
    }

    fn edge(&mut self, mut inside: Point, mut outside: Point) -> Point {
        for _ in 0..60 {
            let x = (inside[0] + outside[0]) / 2.0;
            if x == inside[0] || x == outside[0] {
                break;
            }
            let mid = self.at(x);
            if mid[1].is_finite() {
                inside = mid;
            } else {
                outside = mid;
            }
        }
        inside
    }

    fn gap(&mut self, mut a: Point, mut b: Point) -> Option<(Point, Point)> {
        if !self.apart(a, b)
            || self.calls > 60_000
            || (a[1] > self.high && b[1] > self.high)
            || (a[1] < self.low && b[1] < self.low)
        {
            return None;
        }
        for _ in 0..60 {
            let x = (a[0] + b[0]) / 2.0;
            if x == a[0] || x == b[0] {
                break;
            }
            let mid = self.at(x);
            if !mid[1].is_finite() {
                return Some((self.edge(a, mid), self.edge(b, mid)));
            }
            if (mid[1] - a[1]).abs() > (b[1] - mid[1]).abs() {
                b = mid;
            } else {
                a = mid;
            }
            if !self.apart(a, b) {
                return None;
            }
        }
        Some((a, b))
    }
}

fn close(out: &mut Vec<f64>, start: usize, step: f64) {
    if out.len() == start {
        return;
    }
    if out[out.len() - 2] - out[start] > step * 1e-3 {
        out.extend([f64::NAN; 2]);
    } else {
        out.truncate(start);
    }
}

pub fn sample(
    grid: &super::grid::Grid,
    out: &mut Vec<f64>,
    first: f64,
    intervals: usize,
    step: f64,
    scale: f64,
    low: f64,
    high: f64,
) {
    let margin = high - low;
    let mut s = Sampler {
        scale,
        low: low - margin,
        high: high + margin,
        calls: 0,
    };
    let xs = |i| (first + i as f64) * step;
    let mut values = Vec::new();
    if grid.valid() {
        let points: Vec<_> = (0..=intervals).map(xs).collect();
        values.resize(intervals + 1, 0.0);
        grid.row(&points, 0.0, &mut values);
    }
    let at = |s: &mut Sampler, i| {
        if values.is_empty() {
            s.at(xs(i))
        } else {
            s.calls += 1;
            [xs(i), values[i]]
        }
    };
    let mut start = 0;
    let mut a = at(&mut s, 0);
    if a[1].is_finite() {
        out.extend(a);
    }
    for i in 1..=intervals {
        let b = at(&mut s, i);
        match (a[1].is_finite(), b[1].is_finite()) {
            (true, true) => {
                if let Some((p, q)) = s.gap(a, b) {
                    out.extend(p);
                    close(out, start, step);
                    start = out.len();
                    out.extend(q);
                }
                out.extend(b);
            }
            (true, false) => {
                out.extend(s.edge(a, b));
                close(out, start, step);
            }
            (false, true) => {
                let p = s.edge(b, a);
                let n = out.len();
                if n >= 4
                    && p[0] - out[n - 4] < step * 1e-6
                    && !s.apart([out[n - 4], out[n - 3]], p)
                {
                    out.truncate(n - 2);
                } else {
                    start = n;
                }
                out.extend(p);
                out.extend(b);
            }
            _ => {}
        }
        a = b;
    }
    if a[1].is_finite() {
        close(out, start, step);
    }
}
