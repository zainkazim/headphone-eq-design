# Stage 13 - Broad Low-Order HpEQ

This folder is a separated redesign track after Stage 12 and Stage 12b failed
the runtime perceptual plausibility check.

Stage 12/12b are preserved as evidence. Stage 13 does not edit those scripts or
outputs.

## Design Aim

Stage 13 tests whether a much simpler headphone correction is more perceptually
stable in BinSim:

- broad coloration correction only;
- one-octave smoothing;
- no sharp notch/detail correction;
- no phase or complex inverse;
- narrower correction band;
- lower boost/cut limits;
- shorter FIR than Stage 12;
- explicit runtime level/peak reports across speech, sax, and drums.

This is not a maximum-flatness inverse. It is a conservative broad EQ condition
that can be defended as a reduced-scope HpEQ after the more detailed correction
was not perceptually plausible.

## Files

- `design_stage13_broad_low_order_hpeq.py` generates the Stage 13 filters,
  plots, and reports.
- `inject_stage13_broad_low_order_hpeq.m` injects the filters into a new
  SeminarRoom-front runtime database.
- `validate_stage13_injection.m` checks the injected database against the WAV
  filters.

## Runtime Rule

Test identity first. Then select one headphone id at controller startup and use
`m` only for that selected HpEQ target.

Suggested first test:

- Run reason: `stage13_broad_low_order_first_runtime`
- Run name: `DT990_broad_low_order_no_cycle`
- HP id: `4` for `DT990_Pro`
