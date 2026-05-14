// Standard normal samples via Box–Muller. Replaces numpy.random.randn for
// noisy-latent initialization in the flow-matching denoiser.

export function randn(n: number): Float32Array {
  const out = new Float32Array(n);
  for (let i = 0; i < n; i += 2) {
    let u1 = Math.random();
    const u2 = Math.random();
    if (u1 < 1e-12) u1 = 1e-12;
    const mag = Math.sqrt(-2.0 * Math.log(u1));
    const z0 = mag * Math.cos(2.0 * Math.PI * u2);
    out[i] = z0;
    if (i + 1 < n) {
      const z1 = mag * Math.sin(2.0 * Math.PI * u2);
      out[i + 1] = z1;
    }
  }
  return out;
}
