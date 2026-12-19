"""Preflight audit for Stage 12 constrained HpEQ before runtime listening.

This script checks the generated Stage 12 WAV filters and reports the issues
that matter before a BinSim listening test. It does not modify any database.

Usage:
    python preflight_stage12_runtime_audit.py
"""

import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import core
import design_stage12_constrained_hpeq as s12

STAGE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = STAGE_DIR / "output"
REPORTS_DIR = STAGE_DIR / "reports"


def audit_filter(headphone: str, ear: str) -> dict[str, object]:
    wav_path = OUTPUT_DIR / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"
    hpeq, fs = core.load_wav(wav_path)
    hptf_path = core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
    hptf, _ = core.load_wav(hptf_path)
    metrics = s12.metrics_for(hptf, hpeq)

    peak_index = int(np.argmax(np.abs(hpeq)))
    peak_delay_ms = 1000.0 * peak_index / fs
    return {
        "headphone": headphone,
        "ear": ear,
        "wav": str(wav_path),
        "fs": fs,
        "samples": int(len(hpeq)),
        "peak_index": peak_index,
        "peak_delay_ms": peak_delay_ms,
        "peak_abs": float(np.max(np.abs(hpeq))),
        "rms": float(np.sqrt(np.mean(hpeq ** 2))),
        "dc_sum": float(np.sum(hpeq)),
        "finite_ok": bool(np.all(np.isfinite(hpeq))),
        "length_ok": int(len(hpeq)) == s12.FILTER_LENGTH,
        "boost_ok": float(metrics["eq_max_gain_db_100_8000"]) <= s12.MAX_BOOST_DB + 0.25,
        "loudness_ok": abs(float(metrics["corrected_loudness_mean_db_200_4000"])) <= 0.25,
        **metrics,
    }


def write_report(rows: list[dict[str, object]]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    csv_path = REPORTS_DIR / "stage12_preflight_runtime_audit.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    worst = max(rows, key=lambda r: float(r["corrected_max_abs_db_100_8000"]))
    max_boost = max(float(r["eq_max_gain_db_100_8000"]) for r in rows)
    max_peak = max(float(r["peak_abs"]) for r in rows)
    max_delay = max(float(r["peak_delay_ms"]) for r in rows)
    all_ok = all(bool(r["finite_ok"] and r["length_ok"] and r["boost_ok"] and r["loudness_ok"]) for r in rows)

    md_path = REPORTS_DIR / "stage12_preflight_runtime_audit.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 12 Runtime Preflight Audit\n\n")
        f.write("Scope: generated Stage 12 WAV filters before runtime listening.\n\n")
        f.write("## Summary\n\n")
        f.write(f"- Filters checked: {len(rows)}\n")
        f.write(f"- All finite/length/boost/loudness checks passed: `{all_ok}`\n")
        f.write(f"- Worst Stage 12 EQ boost over 100-8000 Hz: `{max_boost:.2f} dB`\n")
        f.write(f"- Largest impulse peak: `{max_peak:.4f}`\n")
        f.write(f"- Largest filter peak delay: `{max_delay:.2f} ms`\n")
        f.write(
            f"- Worst residual: `{worst['headphone']} {worst['ear']}` at "
            f"`{float(worst['corrected_max_abs_db_100_8000']):.2f} dB` max abs residual\n\n"
        )
        f.write("## Interpretation\n\n")
        f.write("- The filters are constrained and do not repeat the Stage 6 high-boost behaviour.\n")
        f.write("- The design does not invert measured phase, but the current 1024-tap FIR is centred and therefore has about 10.7 ms filter delay.\n")
        f.write("- That delay is acceptable for a controlled first runtime check, but it should be noted before treating Stage 12 as final participant-ready HpEQ.\n")
        f.write("- Ultrasone_SLogic3 remains the difficult device; its large residual is expected because Stage 12 refuses to over-correct unstable structure.\n\n")
        f.write("## Runtime Gate\n\n")
        if all_ok:
            f.write("Proceed only to a controlled runtime check: identity first, then DT990_Pro. Do not test all devices before the first DT990 result is judged.\n")
        else:
            f.write("Do not proceed to runtime. Fix failed preflight checks first.\n")

    print(f"Wrote {csv_path}")
    print(f"Wrote {md_path}")
    print(f"Preflight all_ok={all_ok}")


def main() -> None:
    rows = []
    for headphone in core.ALL_HEADPHONES:
        for ear in ("Left", "Right"):
            rows.append(audit_filter(headphone, ear))
    write_report(rows)


if __name__ == "__main__":
    main()
