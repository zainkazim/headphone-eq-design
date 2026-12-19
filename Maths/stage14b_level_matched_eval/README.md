# Stage 14b - Level-Matched HpEQ Evaluation

Stage 14 removed the main runtime artifacts heard in earlier HpEQ attempts, but
the DT990 test showed a new evaluation problem: the EQ condition was quieter
than identity. That means naturalness, externalization, and timbre cannot be
judged fairly from `n/m` switching unless the identity reference is level
matched to the selected EQ filter.

Stage 14b does not redesign the EQ. It re-packages the validated Stage 14
filters into paired evaluation slots:

- one universal unity identity slot;
- for each headphone, one level-matched identity slot;
- for each headphone, one Stage 14 EQ slot.

For traceability, Stage 14b keeps its own `output\` copy of the Stage 14 EQ
WAVs used for injection. The filters are intentionally identical to Stage 14,
but the files used by the Stage 14b injector live inside the Stage 14b folder.

The controller reads the `_hpmatch.json` sidecar and uses it so:

- `m` selects the chosen Stage 14 EQ slot;
- `n` selects that headphone's paired level-matched identity slot.

This isolates the real question:

> Does the Stage 14 tone correction improve perceived sound quality compared
> with an equally loud identity/reference condition?

## What This Fixes

- Removes the loudness bias between identity and EQ.
- Keeps `virtual_gain` fixed while switching.
- Keeps the EQ filter unchanged from Stage 14.
- Preserves Stage 14 as the artifact-free candidate and tests it fairly.

## What This Does Not Prove

Stage 14b does not prove that HpEQ improves naturalness or externalization.
It only makes the listening comparison valid enough to answer that question.

## Expected HP Slots

Slot 0 is a unity identity fallback. The actual test pairs are:

- AKG K702: `n=1`, `m=2`
- Mushroom: `n=3`, `m=4`
- Ultrasone SLogic3: `n=5`, `m=6`
- DT990 Pro: `n=7`, `m=8`
- AKG K1000: `n=9`, `m=10`
- DT770 LE 16ohm: `n=11`, `m=12`
- BK211: `n=13`, `m=14`

The startup prompt shows this mapping automatically when the Stage 14b database
is loaded.
