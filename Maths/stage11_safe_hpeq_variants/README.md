# Stage 11 - Safe HpEQ Diagnostic Variants

This folder is separated from Stage 6 on purpose. These filters are diagnostic
A/B variants, not final replacements for the HpEQ method.

## Why this exists

The controlled listening check on 2026-07-09 showed:

- identity/no-EQ sounded normal;
- artifacts appeared immediately when switching into any active HpEQ slot;
- artifacts disappeared immediately when returning to identity;
- lowering virtual gain made the artifact quieter but did not remove it.

Stage 10 found that the original Stage 6 filters were wired correctly but could
apply very large boosts. Stage 11 tests that specific hypothesis by generating
lower-boost variants while keeping all files separate.

## Files

- `design_safe_hpeq_variants.py`
  Generates diagnostic WAV filters from Stage 5 `Final_HpTF` files.

- `inject_safe_hpeq_variants.m`
  Injects the diagnostic WAVs into new BinSim MAT databases.

- `output\maxboost_06dB\`
  Actual in-band EQ boost capped at 6 dB.

- `output\maxboost_09dB\`
  Actual in-band EQ boost capped at 9 dB.

- `output\maxboost_12dB\`
  Actual in-band EQ boost capped at 12 dB.

- `reports\safe_hpeq_variant_metrics.csv`
  Per-headphone/per-ear metrics.

- `reports\safe_hpeq_variant_summary.md`
  Short summary table.

## Generated BinSim Databases

Created under `Binsim_Test\binsim_rs\generated_databases\mat`:

- `filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB06_all.mat`
- `filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB09_all.mat`
- `filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB12_all.mat`

Each has matching `_keys.mat` and `_hpmap.json`.

Created under `Binsim_Test\binsim_rs`:

- `config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB06_all.txt`
- `config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB09_all.txt`
- `config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB12_all.txt`

## Test Rule

Do not mix renderer config and controller database.

For `safeMB06`, run BinSim with:

`config_mat_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB06_all.txt`

and run the controller with:

`AAR_FILTER_MAT=filters_rt_Sem_line_front_FIXED_nominal_base_20260630_HpEQ_safeMB06_all.mat`

Use the same rule for `safeMB09` and `safeMB12`.

## Interpretation

If the artifact clearly reduces as 12 dB -> 9 dB -> 6 dB, aggressive inverse
boost/headroom is strongly implicated.

If the artifact remains unchanged even at 6 dB, the next suspects are not just
level: phase/ringing, measurement mismatch, or renderer headphone-filter
behavior need separate checks.
