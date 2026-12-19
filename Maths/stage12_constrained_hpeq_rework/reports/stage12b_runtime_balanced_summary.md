# Stage 12b Runtime-Balanced HpEQ Summary

Stage 12b starts from Stage 12 filters and applies runtime speech-based channel balance plus peak safety.

Target peak after balancing: `0.80`

| headphone | after L dB | after R dB | after L-R dB | peak L | peak R | limiter dB |
|---|---:|---:|---:|---:|---:|---:|
| AKG_K702_ref_H3522 | 0.00 | 0.00 | 0.00 | 0.519 | 0.523 | 0.00 |
| Mushroom | 0.00 | 0.00 | 0.00 | 0.539 | 0.534 | 0.00 |
| Ultrasone_SLogic3 | 0.00 | 0.00 | 0.00 | 0.526 | 0.551 | 0.00 |
| DT990_Pro | 0.00 | -0.00 | 0.00 | 0.577 | 0.626 | 0.00 |
| AKG_K1000 | 0.00 | 0.00 | 0.00 | 0.530 | 0.528 | 0.00 |
| DT770_LE_16ohm | -0.00 | -0.00 | 0.00 | 0.543 | 0.567 | 0.00 |
| BK211 | 0.00 | 0.00 | 0.00 | 0.529 | 0.526 | 0.00 |

## Interpretation

- Stage 12b is not a new spectral inverse. It is a runtime playback calibration layer on Stage 12.
- It directly addresses loudness jumps, stereo imbalance, and peak overload on the actual demo speech stimulus.
- If Stage 12b still sounds unstable, the issue is less likely to be simple level/peak mismatch and more likely to involve FIR delay, renderer switching, or the remaining spectral target.
