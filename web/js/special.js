// Functions that JavaScript lacks, for real numbers. NaN where there is no real value.

// The base of a power with an odd root may be negative: (-8)^(1/3) is -2.
export function pow(base, exponent) {
  if (!(base < 0) || Number.isInteger(exponent)) return Math.pow(base, exponent);
  for (let q = 3; q < 100; q += 2) {
    const p = Math.round(exponent * q);
    if (p && Math.abs(p / q - exponent) < 1e-15 * Math.max(1, Math.abs(exponent))) {
      const size = Math.pow(-base, exponent);
      return p % 2 ? -size : size;
    }
  }
  return NaN;
}

// A derivative at a point: what its formula gives, if the function itself (and each
// derivative before this one) has a value there. Where one of careful(at) is zero there
// may be a corner or a jump, so both sides must agree: |x| has no slope at 0, x·|x| has.
const NEAR = 1e-10;
const ASIDE = 1e-6;
export function slope(at, formula, parts, careful) {
  if (parts.some((part) => Number.isNaN(part(at)))) return NaN;
  const found = formula(at);
  const size = Math.max(1, Math.abs(at));
  if (!careful(at).some((value) => Math.abs(value) <= NEAR * size)) return found;
  const same = (fn) => {
    const [a, b] = [fn(at - ASIDE * size), fn(at + ASIDE * size)];
    return Math.abs(a - b) <= 1e-3 * (1 + Math.abs(a) + Math.abs(b));
  };
  return parts.every(same) && same(formula) ? found : NaN;
}

// ---- numbers beyond the range of ordinary ones ----
//
// e^x / (e^x + 1) at 800 is Infinity / Infinity, although its value is 1. When
// a formula comes out as not finite, it is worked out again with numbers kept
// as a sign and a logarithm. The names with "wide" work on such pairs.
const NOTHING = [NaN, NaN];
const ZERO = [0, -Infinity];

export const wide = (x) =>
  (Number.isFinite(x) ? (x ? [Math.sign(x), Math.log(Math.abs(x))] : ZERO) : NOTHING);

const narrow = ([sign, size]) => (sign ? sign * Math.exp(size) : sign);

export function finite(value, again) {
  return Number.isFinite(value) ? value : narrow(again());
}

export const wideMul = (...parts) => parts.reduce(([s, a], [t, b]) => {
  if (Number.isNaN(s) || Number.isNaN(t)) return NOTHING;
  return s && t ? [s * t, a + b] : ZERO;
});

export const wideAdd = (...parts) => parts.reduce((a, b) => {
  if (Number.isNaN(a[0]) || Number.isNaN(b[0])) return NOTHING;
  if (!a[0] || !b[0]) return a[0] ? a : b;
  const [large, small] = a[1] >= b[1] ? [a, b] : [b, a];
  const sum = 1 + large[0] * small[0] * Math.exp(small[1] - large[1]);
  return sum ? [large[0], large[1] + Math.log(sum)] : ZERO;
});

export function widePow([sign, size], exponent) {
  if (Number.isNaN(sign) || !Number.isFinite(exponent)) return NOTHING;
  if (!sign) return exponent > 0 ? ZERO : exponent ? NOTHING : [1, 0];
  const result = sign > 0 ? 1 : Math.sign(pow(-1, exponent));
  return Number.isNaN(result) ? NOTHING : [result, size * exponent];
}

export const wideExp = (exponent) => (Number.isFinite(exponent) ? [1, exponent] : NOTHING);
// An ordinary number again, for the inside of sin, sqrt and the like.
export const number = narrow;

// Left side minus right side of an equation. What only rounding keeps apart is
// equal, so that |x| + |y| = |x + y| holds on a whole area.
const ROUNDING = 8e-16;
export function difference(left, right) {
  const apart = left - right;
  return Math.abs(apart) <= ROUNDING * (Math.abs(left) + Math.abs(right)) ? 0 : apart;
}

// Lanczos's approximation with g = 607/128.
const LANCZOS = [
  0.99999999999999709182, 57.156235665862923517, -59.597960355475491248,
  14.136097974741747174, -0.49191381609762019978, 0.33994649984811888699e-4,
  0.46523628927048575665e-4, -0.98374475304879564677e-4, 0.15808870322491248884e-3,
  -0.21026444172410488319e-3, 0.21743961811521264320e-3, -0.16431810653676389022e-3,
  0.84418223983852743293e-4, -0.26190838401581408670e-4, 0.36899182659531622704e-5,
];

export function gamma(x) {
  if (Number.isInteger(x)) {
    if (x <= 0) return NaN;
    if (x < 171) {
      let product = 1;
      for (let n = 2; n < x; n += 1) product *= n;
      return product;
    }
  }
  if (x < 0.5) return Math.PI / (Math.sin(Math.PI * x) * gamma(1 - x));
  const t = x + 607 / 128 - 0.5;
  let sum = LANCZOS[0];
  for (let n = 1; n < LANCZOS.length; n += 1) sum += LANCZOS[n] / (x - 1 + n);
  // In two halves, so that the power does not overflow before the product does.
  const half = Math.pow(t, (x - 0.5) / 2);
  return Math.sqrt(2 * Math.PI) * half * Math.exp(-t) * half * sum;
}

export function erf(x) {
  const size = Math.abs(x);
  if (size > 3) return Math.sign(x) * (1 - erfc(size));
  let term = x;
  let sum = x;
  for (let n = 1; Math.abs(term) > 1e-17 * Math.abs(sum); n += 1) {
    term *= (2 * x * x) / (2 * n + 1);
    sum += term;
  }
  return (2 / Math.sqrt(Math.PI)) * Math.exp(-x * x) * sum;
}

export function erfc(x) {
  if (!(x > 3)) return 1 - erf(x);
  // A continued fraction, from the inside out.
  let tail = x;
  for (let n = 60; n > 0; n -= 1) tail = x + n / 2 / tail;
  return Math.exp(-x * x) / (Math.sqrt(Math.PI) * tail);
}

// B(2k) / (2k)!
const BERNOULLI = [1 / 12, -1 / 720, 1 / 30240, -1 / 1209600, 1 / 47900160, -691 / 1307674368000];

// Riemann's zeta function: the Euler–Maclaurin formula, and reflection below 0.
export function zeta(s) {
  if (s === 1) return NaN;
  if (s < 0) {
    return Math.pow(2, s) * Math.pow(Math.PI, s - 1) * Math.sin((Math.PI * s) / 2)
      * gamma(1 - s) * zeta(1 - s);
  }
  const N = 12;
  let sum = 0;
  for (let n = 1; n < N; n += 1) sum += Math.pow(n, -s);
  sum += Math.pow(N, 1 - s) / (s - 1) + Math.pow(N, -s) / 2;
  let factor = s * Math.pow(N, -s - 1);
  BERNOULLI.forEach((b, k) => {
    sum += b * factor;
    factor *= ((s + 2 * k + 1) * (s + 2 * k + 2)) / (N * N);
  });
  return sum;
}
