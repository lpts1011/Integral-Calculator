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
