# Headphone equalization for a binaural listening test

This is the Python headphone measurement and equalization (HpEQ) pipeline I developed while preparing my M.Sc. thesis on audio augmented reality (TU Ilmenau, 2026).
The study compared how listeners judge mismatched virtual reverberation through open and closed headphones. To make that comparison fair, the headphones' own coloration had to be removed first; otherwise listeners might have heard "this headphone sounds different" when the question was about the room.

![Measured response, EQ filter and corrected result for the DT770, left ear](docs/hpeq_dt770_left.png)

## At a glance

```mermaid
flowchart LR
  M[Measure headphone] --> D[Get impulse response]
  D --> Q[Check quality]
  Q --> A[Average]
  A --> E[Design EQ filter]
  E --> V[Check result]
```

**Quick start:** the averages of 7 headphones are included, so you can start at "Design EQ filter" (stage 6), then "Check result" (stage 7). The commands are under “All steps”.

<details><summary><b>All steps and how to run them</b></summary>

I measured each headphone on a KEMAR dummy head with exponential sine sweeps, several times with the headphone reseated, and then:

| Stage | Script | What it does |
|---|---|---|
| measurement | `measurement/02_measure_hptf.py`, `Maths/assets/generate_sweep.py` | Play sweeps through each driver and record the dummy-head microphones (MOTU interface) |
| 3 | `stage3_deconvolution/deconvolve_hptf.py` | Deconvolve the sweep recordings into headphone impulse responses (proof of the method in `stage3_deconvolution_proof/`) |
| 4 | `stage4_quality_check/quality_check.py` | Check every recording for clipping, noise and outliers |
| 5 | `stage5_averaging/average_reseats.py` | Average over reseats into one response per headphone and ear |
| 6 | `stage6_hpeq_design/design_hpeq.py` | Design a regularised inverse filter |
| 7 | `stage7_validation/validate_hpeq.py` | Check how flat the corrected response is |

The repository includes the averaged responses of 7 headphones (`stage5_averaging/output`), so stages 6 and 7 run without the raw recordings:
```
pip install numpy scipy matplotlib soundfile
cd Maths/stage6_hpeq_design && python design_hpeq.py
cd ../stage7_validation && python validate_hpeq.py
```

</details>

<details><summary><b>Why the first filters failed by ear, and what the thesis finally used</b></summary>

The stage 6 filters measured well, but in a controlled listening check they produced audible artefacts that disappeared as soon as the EQ was switched off. The later stages are the redesign that followed. Each one was kept separate, so its evidence is preserved:

| Stage | Idea | Outcome |
|---|---|---|
| 11 | Safer diagnostic variants of the inverse filter | Located the problem in the inverse-filter approach itself |
| 12, 12b | Constrained inverse with limited boost and smoothing; balanced for the runtime signals | Still failed the runtime plausibility check |
| 13 | Broad, low-order correction only | Simpler, still FIR-based |
| 14 | 4 minimum-phase biquad sections per ear, like a tone control | Removed the main runtime artefacts in testing |
| 14b | Level-matched identity reference for each EQ | Made EQ and no-EQ comparable; the EQ version had been quieter, which biases judgments |

**What the thesis finally used:** none of these Python designs. The filters in the listening test were designed with the regularized inversion of the AKtools toolbox in MATLAB (least-squares inverse with frequency-dependent regularization, minimum phase), following a published comparison of equalization methods for binaural reproduction. This repository documents the measurements and the development work that led to that choice.

Each stage has a README and a report in `reports/`. Stages 11 to 14b were written inside the lab project and expect its renderer layout and test signals (`binsim_rs/signals`), which aren't included, so here they're documentation rather than runnable code.

</details>

<details><summary><b>Changing the reverberation time (MATLAB)</b></summary>

`rt_modification/` holds the scripts that built the room conditions of the listening test. They re-synthesise the late reverberation of measured binaural room impulse responses and scale its reverberation time, following the method of Schneiderwind et al. 2026: the measured original, a synthesised original, and four target reverberation times from 0.4 to 1.8 s.
- `modify_brir_rt_RTCORR.m`, `modify_brir_rt_GATE6_RTCORR.m`: the reverberation-time scaling for one impulse response
- `generate_rt_filters_Sem_line_front_RTCORR.m`: builds the filter database for all listening positions and conditions
- `rtcorr_env.m`: resolves the project paths

They call helper functions and a binaural noise asset from the lab's shared code, which aren't included, so they document the method rather than run on their own.

</details>

## Context
- **Thesis:** *Investigating the Influence of Headphone Transparency on Perceptual Mismatch in Audio Augmented Reality*, TU Ilmenau, 2026.
- **Renderer:** the binaural renderer (binsim rs, pyBinSim protocol) and the room impulse responses are existing tools and data, not part of this work. This repository covers the headphone measurement and equalization, and the reverberation-time scripts.

## Copyright
© 2026 Zain Ali. All rights reserved. The code is shared so it can be read. No license is granted to copy, modify or reuse it without written permission.
