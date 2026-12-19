# Stage 14 - Minimum-Phase Broad Biquad HpEQ

This is a fresh, isolated HpEQ approach after the FIR inverse family failed
perceptual plausibility in runtime testing.

## Hypothesis

The previous approaches may have sounded wrong because they still behaved like
measured-response inverse filters. Stage 14 instead tests a practical
tone-control style correction:

- 4 broad biquad sections per ear;
- minimum-phase / causal behavior;
- no linear-phase FIR inverse;
- no narrow notch correction;
- no high-detail seating correction;
- max per-band gain limited to `+/-3 dB`;
- rendered to short 256-sample FIR WAVs only because BinSim stores headphone
  filters as FIR arrays.

## Research Basis

This stage is based on the local notes and papers in
`Binsim_Test\Experiment\Research_hpEQ_clarity_3_dcs`:

- Schepker, Denk, Kollmeier, Doclo (2021), robust equalization for hearing
  devices: use robust/regularized equalization instead of directly inverting
  unstable measured transfer-function detail; explicitly consider
  non-minimum-phase behavior, delay, and robustness.
- Jin, Schoof, Schepker (2021/2022), individualized hear-through acoustic
  transparency: the open-ear sound should be the perceptual reference, and
  sound quality must be checked instead of accepting curve flattening alone.
- Guezenoc, Seguier (2020), HRTF individualization survey: binaural filters
  need perceptual validation because technically improved spectra can still
  harm naturalness, timbre, or externalization.

The practical interpretation here is deliberately conservative: fit only the
smoothed trend that can plausibly be defended perceptually, leave narrow
residual structure uncorrected, and make identity/level-matched playback the
runtime reference.

## Design Bands

- low shelf around 250 Hz;
- broad peaking band around 700 Hz;
- broad peaking band around 1800 Hz;
- high shelf around 5000 Hz.

The band gains are fitted only to a heavily smoothed HpTF trend. The resulting
filter is intentionally allowed to leave residual coloration if correcting that
coloration would require sharp or strong filtering.

## Output

- `output\`: rendered 256-tap FIR WAVs for BinSim injection;
- `plots\`: response plots for audit;
- `reports\`: CSV and Markdown reports.

Do not treat this as proof of a final participant condition until the runtime
test is clean against identity.
