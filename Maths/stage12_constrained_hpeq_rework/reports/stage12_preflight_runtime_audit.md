# Stage 12 Runtime Preflight Audit

Scope: generated Stage 12 WAV filters before runtime listening.

## Summary

- Filters checked: 14
- All finite/length/boost/loudness checks passed: `True`
- Worst Stage 12 EQ boost over 100-8000 Hz: `6.00 dB`
- Largest impulse peak: `1.1024`
- Largest filter peak delay: `10.67 ms`
- Worst residual: `Ultrasone_SLogic3 Left` at `17.35 dB` max abs residual

## Interpretation

- The filters are constrained and do not repeat the Stage 6 high-boost behaviour.
- The design does not invert measured phase, but the current 1024-tap FIR is centred and therefore has about 10.7 ms filter delay.
- That delay is acceptable for a controlled first runtime check, but it should be noted before treating Stage 12 as final participant-ready HpEQ.
- Ultrasone_SLogic3 remains the difficult device; its large residual is expected because Stage 12 refuses to over-correct unstable structure.

## Runtime Gate

Proceed only to a controlled runtime check: identity first, then DT990_Pro. Do not test all devices before the first DT990 result is judged.
