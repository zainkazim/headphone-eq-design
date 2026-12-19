# Stage 12 Runtime Speech Simulation

This checks Stage 12 filters on the demo speech signal before runtime listening.

| headphone | L rms vs identity dB | R rms vs identity dB | L-R dB | peak L | peak R | clip |
|---|---:|---:|---:|---:|---:|---|
| AKG_K702_ref_H3522 | 5.42 | 5.33 | 0.10 | 0.969 | 0.966 | False |
| Mushroom | 5.63 | 5.60 | 0.03 | 1.031 | 1.017 | True |
| Ultrasone_SLogic3 | 4.50 | 3.01 | 1.49 | 0.884 | 0.779 | False |
| DT990_Pro | 3.08 | -1.21 | 4.29 | 0.823 | 0.544 | False |
| AKG_K1000 | 4.06 | 3.99 | 0.07 | 0.846 | 0.836 | False |
| DT770_LE_16ohm | -0.11 | -0.36 | 0.25 | 0.536 | 0.544 | False |
| BK211 | 4.74 | 4.48 | 0.26 | 0.913 | 0.880 | False |

## Note

This is not a perceptual model and does not include room BRIR convolution. It is a practical guard for peak and stereo-level problems.
