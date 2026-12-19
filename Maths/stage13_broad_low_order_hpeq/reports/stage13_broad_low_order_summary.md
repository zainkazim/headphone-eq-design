# Stage 13 Broad Low-Order HpEQ Summary

Design: 1-octave smoothed magnitude correction, 150-6000 Hz, 60% correction depth, +3/-6 dB limits, 256 taps.

Runtime peak guard uses speech, sax, and drums with target peak 0.80.

| headphone | max boost dB | min gain dB | max residual dB | peak delay ms | pair gain dB |
|---|---:|---:|---:|---:|---:|
| AKG_K702_ref_H3522 | -0.14 | -8.10 | 12.15 | 2.67 | -3.14 |
| Mushroom | -0.19 | -8.12 | 11.27 | 2.67 | -3.19 |
| Ultrasone_SLogic3 | -0.29 | -5.19 | 18.88 | 2.67 | -2.68 |
| DT990_Pro | -0.89 | -9.16 | 14.03 | 2.67 | -3.18 |
| AKG_K1000 | -0.36 | -6.15 | 10.52 | 2.67 | -3.01 |
| DT770_LE_16ohm | 0.09 | -5.20 | 13.01 | 2.67 | -1.57 |
| BK211 | -0.69 | -9.02 | 12.28 | 2.67 | -3.69 |

Interpretation: Stage 13 is intentionally less exact than Stage 12. If this still fails perceptually, the problem is unlikely to be solved by more detailed inverse filtering in this runtime path.
