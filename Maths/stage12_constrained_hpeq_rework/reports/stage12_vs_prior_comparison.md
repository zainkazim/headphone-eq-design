# Stage 12 vs Prior HpEQ Comparison

Earlier stage files were read only. This report is written inside Stage 12.

| stage | worst boost dB | worst impulse peak | worst residual std dB | worst residual max abs dB |
|---|---:|---:|---:|---:|
| stage6_original | 17.04 | 2.4152 | 0.42 | 5.11 |
| stage11_maxboost_06dB | 6.00 | 0.9728 | 2.82 | 15.98 |
| stage11_maxboost_09dB | 9.00 | 1.2115 | 1.82 | 11.95 |
| stage11_maxboost_12dB | 12.00 | 1.4758 | 1.09 | 8.82 |
| stage12_constrained | 6.00 | 1.1024 | 3.07 | 17.35 |

## Interpretation

- Stage 6 is the original aggressive inverse baseline.
- Stage 11 tests boost caps while keeping the earlier inverse design logic.
- Stage 12 changes the design target: smoothed magnitude-only correction, no phase inversion, and a 100-8000 Hz correction band.
- Stage 12 should be accepted only if its boost/headroom risk is low and the residual errors are plausible rather than artificially flattened.
