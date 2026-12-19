# Stage 12b Multi-Stimulus Balanced HpEQ Summary

Balanced against speech, sax, and drums. Stage 12 spectral shape is preserved.

Target worst-case peak: `0.80`

| headphone | worst after peak | worst abs RMS error dB | worst L-R error dB | clip |
|---|---:|---:|---:|---|
| AKG_K702_ref_H3522 | 0.800 | 1.95 | 0.06 | False |
| Mushroom | 0.800 | 2.28 | 0.06 | False |
| Ultrasone_SLogic3 | 0.800 | 2.26 | 0.46 | False |
| DT990_Pro | 0.800 | 4.34 | 1.14 | False |
| AKG_K1000 | 0.800 | 2.39 | 0.03 | False |
| DT770_LE_16ohm | 0.800 | 4.09 | 0.59 | False |
| BK211 | 0.800 | 2.13 | 0.20 | False |

## Interpretation

- This variant is safer for demo use than speech-only balancing because it includes all selectable stimuli.
- It still is not a new spectral inverse; it is a runtime calibration layer over Stage 12.
- If this still sounds unstable, the remaining suspects are FIR delay, renderer HP switching, or the spectral target itself.
