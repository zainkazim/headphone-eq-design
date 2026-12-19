# Stage 14 Minimum-Phase Biquad HpEQ Summary

Fresh isolated design: 4 broad biquad bands, +/-3 dB max per band, 45% correction depth, 256-sample rendered impulse for BinSim.

| headphone | max FIR gain dB | min FIR gain dB | max residual dB | peak delay ms | runtime gain dB | worst peak |
|---|---:|---:|---:|---:|---:|---:|
| AKG_K702_ref_H3522 | 0.72 | -4.95 | 15.49 | 0.00 | -2.30 | 0.850 |
| Mushroom | 0.60 | -4.49 | 13.92 | 0.00 | -2.29 | 0.850 |
| Ultrasone_SLogic3 | 0.22 | -3.70 | 17.11 | 0.00 | -1.98 | 0.850 |
| DT990_Pro | 0.39 | -4.48 | 18.22 | 0.00 | -1.71 | 0.850 |
| AKG_K1000 | 0.48 | -3.87 | 12.84 | 0.00 | -1.70 | 0.850 |
| DT770_LE_16ohm | 0.19 | -3.52 | 15.79 | 0.00 | -1.44 | 0.850 |
| BK211 | 0.64 | -4.36 | 16.37 | 0.00 | -2.09 | 0.850 |

Interpretation: this is a conservative tone-control condition, not an inverse filter. If runtime speech is still implausible, the failure is strong evidence against active HpEQ in this path.
