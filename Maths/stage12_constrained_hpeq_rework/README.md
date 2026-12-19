# Stage 12 - Constrained HpEQ Rework

This folder is the separated redesign track for HpEQ after the Stage 6 and
Stage 11 listening evidence showed that the previous inverse-filter approach
was too aggressive for runtime use.

## Kept separate

The earlier pipeline scripts were left unchanged for this redesign:

- `stage3_deconvolution`
- `stage5_averaging`
- `stage6_hpeq_design`
- `stage7_validation`
- `stage11_safe_hpeq_variants`

Those folders are preserved as evidence and comparison baselines. Logic reused from an earlier stage was
copied here and renamed explicitly.

## Current Starting Point

`design_stage12_constrained_hpeq.py` was copied from:

`stage6_hpeq_design\design_hpeq.py`

The copied file now writes only to this folder's `output` and `plots`
directories. Stage 6 output is not touched.

Additional copied reference files are kept here so this rework can be audited
without editing earlier stages:

- `reference_stage3_deconvolve_hptf_COPY.py`
- `reference_stage5_average_reseats_COPY.py`
- `reference_stage11_safe_hpeq_variants_COPY.py`
- `validate_stage12_constrained_hpeq.py`

## Design Direction

Stage 12 should be a constrained, perceptually defensible HpEQ redesign, not a
maximum-flatness inverse.

Use the research notes and papers in:

`..\..\..\Research_hpEQ_clarity_3_dcs`

Working constraints to implement and test here:

- use the seven measured headphone HpTF recordings through Stage 5 outputs;
- keep open-ear recordings only as contextual listening/measurement reference,
  not as a passive transparency ranking task;
- smooth the measured HpTF before inversion;
- avoid correcting narrow/deep notches as if they were stable targets;
- use a narrower reliable correction band before considering full-band EQ;
- increase regularization at low SNR, sharp notches, and high frequencies;
- enforce a real post-normalization boost limit;
- loudness-match the corrected path against identity;
- report residual error instead of forcing perfectly flat curves.

## Output Rule

All generated Stage 12 filters, metrics, and plots must stay under this folder:

- `output\`
- `plots\`
- `reports\`

Do not inject Stage 12 filters into BinSim runtime databases until the generated
metrics and plots have been reviewed.

## Current Stage 12 Implementation

The first Stage 12 design has been generated offline from the existing Stage 5
`Final_HpTF` files.

Current method:

- smoothed magnitude-only correction;
- no complex/phase inversion;
- correction band `100-8000 Hz`;
- loudness normalization over `200-4000 Hz`;
- post-normalization boost cap `6 dB`;
- residual error is reported explicitly.

Current generated artifacts:

- `output\` contains 14 WAV filters, one per headphone/ear;
- `plots\` contains 14 validation plots;
- `reports\stage12_constrained_hpeq_metrics.csv`;
- `reports\stage12_constrained_hpeq_summary.md`;
- `reports\stage12_validation_metrics.csv`.
- `reports\stage12_vs_prior_comparison.csv`;
- `reports\stage12_vs_prior_comparison.md`.
- `reports\stage12_runtime_speech_simulation.csv`;
- `reports\stage12_runtime_speech_simulation.md`.

## Injected Runtime Artifact

The Stage 12 constrained filters were injected into a new SeminarRoom-front
database without modifying the fixed base database or earlier HpEQ artifacts.

Generated database:

`..\..\..\..\..\binsim_rs\generated_databases\mat\filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12_constrained_all.mat`

Generated sidecars:

- `filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12_constrained_all_keys.mat`
- `filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12_constrained_all_hpmap.json`

Generated renderer config:

`..\..\..\..\..\binsim_rs\config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12_constrained_all.txt`

Read-only validation passed:

- 4058 total entries;
- 4050 DS entries;
- 8 HP entries: identity plus 7 headphones;
- HP filters are 1024 samples and stereo;
- injected HP filters match the regenerated Stage 12 WAV files;
- config points to the Stage 12 database.

Preflight runtime audit:

`reports\stage12_preflight_runtime_audit.md`

Current gate result:

- finite/length/boost/loudness checks passed for all 14 filters;
- worst boost over `100-8000 Hz` is `6.00 dB`;
- largest impulse peak is `1.1024`;
- largest filter peak delay is about `10.67 ms`;
- worst residual is `Ultrasone_SLogic3 Left`, `17.35 dB` max abs residual.

Interpretation: Stage 12 is suitable for a controlled first runtime check, not
yet a final participant-ready HpEQ method. The centred 1024-tap FIR delay must
be noted, and Ultrasone_SLogic3 should not be the first listening condition.

## Runtime Test Rule

Do not start with a headphone EQ slot. First test identity.

Controller update after the first Stage 12 runtime test:

- `m` no longer cycles through all headphone filters;
- startup asks for one target headphone EQ id;
- `n` always selects identity id `0`;
- `m` selects only the startup target id.

This avoids transiently switching through unrelated headphone filters and makes
the test cleaner for detecting whether BinSim switching itself is part of the
problem.

Suggested controller prompts:

- Run reason: `stage12_constrained_hpeq_first_runtime`
- Run name: `identity_then_dt990_asio_motu_512`

Runtime order:

1. Start BinSim with
   `config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12_constrained_all.txt`.
2. Start the controller with
   `AAR_FILTER_MAT=filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12_constrained_all.mat`.
3. Confirm the controller log path contains the Stage 12 run name.
4. Press `1` and confirm identity/no-EQ audio is audible and clean.
5. Set target HP id `4` for `DT990_Pro` at startup.
6. Only then switch identity -> DT990_Pro with `m`.
7. If identity is silent or distorted, stop and debug audio routing before judging Stage 12.

Runtime speech simulation notes:

- `DT990_Pro` does not digitally clip the speech, but it produces a large
  left/right runtime RMS mismatch: left `+3.08 dB`, right `-1.21 dB`, about
  `4.29 dB` L-R.
- `Mushroom` can peak above full scale on the speech in this simulation, so it
  should not be passed through during a DT990 test.

## Stage 12b Runtime-Balanced Variant

Stage 12b keeps the Stage 12 spectral correction shape, then adds a stable
playback calibration layer. In this context, stable playback calibration means
that enabling HpEQ should not introduce a large loudness jump, stereo image
shift, peak overload, or unrelated headphone transition before we judge the
spectral correction itself.

Generated script:

`make_stage12b_runtime_balanced_hpeq.py`

Current Stage 12b rules:

- use the actual demo speech stimulus as a runtime guard signal;
- scale each headphone ear so speech RMS matches identity;
- remove left/right runtime RMS mismatch;
- apply pair-level peak safety if needed;
- keep all gain decisions in reports.

Generated Stage 12b reports:

- `reports\stage12b_runtime_balanced_metrics.csv`
- `reports\stage12b_runtime_balanced_summary.md`

Stage 12b result on the demo speech:

- DT990_Pro left/right mismatch is reduced from about `4.29 dB` to `0.00 dB`;
- Mushroom no longer clips in the speech simulation;
- all seven headphone pairs are level-balanced against identity for this guard
  signal.

Generated Stage 12b runtime database:

`..\..\..\..\..\binsim_rs\generated_databases\mat\filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12b_runtime_balanced_all.mat`

Generated Stage 12b config:

`..\..\..\..\..\binsim_rs\config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12b_runtime_balanced_all.txt`

Read-only Stage 12b injection validation passed:

- 4058 total entries;
- 4050 DS entries;
- 8 HP entries;
- HP filters are 1024-sample stereo;
- injected HP filters match the Stage 12b WAV files;
- config points to the Stage 12b database.

Next controlled runtime test:

1. Use the Stage 12b config above in BinSim.
2. Start the controller with
   `AAR_FILTER_MAT=filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12b_runtime_balanced_all.mat`.
3. Run reason: `stage12b_runtime_balanced_first_runtime`.
4. Run name: `DT990_no_cycle_balanced`.
5. Select target HP id `4` at startup.
6. Test identity with `n`, then DT990 with `m`.

## Stage 12b Multi-Stimulus Runtime-Balanced Variant

The speech-only Stage 12b variant is preserved as an audit checkpoint, but the
preferred next runtime test is the multi-stimulus Stage 12b variant because the
demo can switch between speech, sax, and drums.

Generated script:

`make_stage12b_multistim_balanced_hpeq.py`

Current multi-stimulus Stage 12b rules:

- start from the original Stage 12 constrained filters, not the speech-only
  Stage 12b output;
- use all current demo stimuli: speech, sax, and drums;
- choose left/right gains from average RMS error across the stimuli;
- apply pair-level peak safety from the worst peak across the stimuli;
- keep the Stage 12 spectral shape and report all gain decisions.

Generated multi-stimulus reports:

- `reports\stage12b_multistim_balanced_metrics.csv`
- `reports\stage12b_multistim_balanced_summary.md`

Multi-stimulus result summary:

- no tested headphone/stimulus pair clips after calibration;
- worst-case peak is limited to `0.80`;
- DT990_Pro has a remaining worst RMS level error of about `4.34 dB`, mainly
  because the sax/drums worst-case peak safety forces the pair gain down;
- DT990_Pro worst left/right error is about `1.14 dB`, much lower than the
  Stage 12 speech mismatch of about `4.29 dB`.

Generated multi-stimulus runtime database:

`..\..\..\..\..\binsim_rs\generated_databases\mat\filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12b_multistim_balanced_all.mat`

Generated multi-stimulus config:

`..\..\..\..\..\binsim_rs\config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12b_multistim_balanced_all.txt`

Read-only multi-stimulus injection validation passed:

- 4058 total entries;
- 4050 DS entries;
- 8 HP entries;
- HP filters are 1024-sample stereo;
- injected HP filters match the multi-stimulus Stage 12b WAV files;
- config points to the multi-stimulus Stage 12b database.

Preferred next controlled runtime test:

1. Use the multi-stimulus Stage 12b config above in BinSim.
2. Start the controller with
   `AAR_FILTER_MAT=filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_stage12b_multistim_balanced_all.mat`.
3. Run reason: `stage12b_multistim_balanced_first_runtime`.
4. Run name: `DT990_multistim_no_cycle`.
5. Select target HP id `4` at startup.
6. Test identity with `n`, then DT990 with `m`.
7. If sax or drums are used, compare identity and HpEQ at the same virtual gain
   before judging the spectral correction, because peak safety can make the EQ
   path quieter for some headphones.
