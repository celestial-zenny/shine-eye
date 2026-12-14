// Punycode decoder (RFC 3492), for "xn--" labels: browsers report internationalised domains in this
// form, and a Cyrillic "і" in "іnecnigeria.org" is only visible once decoded.

const BASE = 36, TMIN = 1, TMAX = 26, SKEW = 38, DAMP = 700, INITIAL_BIAS = 72, INITIAL_N = 128;

function adapt(delta, numPoints, firstTime) {
  delta = firstTime ? Math.floor(delta / DAMP) : delta >> 1;
  delta += Math.floor(delta / numPoints);
  let k = 0;
  while (delta > ((BASE - TMIN) * TMAX) >> 1) {
    delta = Math.floor(delta / (BASE - TMIN));
    k += BASE;
  }
  return k + Math.floor(((BASE - TMIN + 1) * delta) / (delta + SKEW));
}

function digit(code) {
  if (code >= 48 && code <= 57) return code - 22;   // 0-9 -> 26-35
  if (code >= 65 && code <= 90) return code - 65;   // A-Z
  if (code >= 97 && code <= 122) return code - 97;  // a-z
  throw new RangeError("bad punycode digit");
}

export function decodePunycode(input) {
  const output = [];
  const dash = input.lastIndexOf("-");
  for (let j = 0; j < Math.max(dash, 0); j++) {
    if (input.charCodeAt(j) >= 0x80) throw new RangeError("not basic");
    output.push(input.charCodeAt(j));
  }
  let n = INITIAL_N, bias = INITIAL_BIAS, i = 0;
  for (let index = dash > 0 ? dash + 1 : 0; index < input.length;) {
    const oldi = i;
    for (let w = 1, k = BASE; ; k += BASE) {
      if (index >= input.length) throw new RangeError("truncated punycode");
      const d = digit(input.charCodeAt(index++));
      i += d * w;
      const t = k <= bias ? TMIN : k >= bias + TMAX ? TMAX : k - bias;
      if (d < t) break;
      w *= BASE - t;
      if (w > 0x7fffffff) throw new RangeError("punycode overflow");
    }
    bias = adapt(i - oldi, output.length + 1, oldi === 0);
    n += Math.floor(i / (output.length + 1));
    if (n > 0x10ffff) throw new RangeError("punycode overflow");
    i %= output.length + 1;
    output.splice(i++, 0, n);
  }
  return String.fromCodePoint(...output);
}
