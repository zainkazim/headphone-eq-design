"""Compare Stage 12 constrained HpEQ against preserved Stage 6 and Stage 11 outputs.

This script is read-only with respect to earlier stages. It loads their existing
WAV/CSV outputs and writes comparison reports only inside the Stage 12 folder.

Usage:
    python compare_stage12_against_prior.py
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
REPORTS_DIR = STAGE_DIR / "reports"
STAGE11_METRICS = (
    STAGE_DIR.parent / "stage11_safe_hpeq_variants" / "reports" / "safe_hpeq_variant_metrics.csv"
)


def metrics_for_filter(hptf_ir: np.ndarray, hpeq_path: Path) -> dict[str, float]:
    hpeq_ir, _ = core.load_wav(hpeq_path)
    return s12.metrics_for(hptf_ir, hpeq_ir)


def read_stage11_rows() -> list[dict[str, str]]:
    with STAGE11_METRICS.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def stage11_lookup(rows: list[dict[str, str]], variant: str, headphone: str, ear: str) -> dict[str, float]:
    match = [
        r for r in rows
        if r["variant"] == variant and r["headphone"] == headphone and r["ear"] == ear
    ]
    if not match:
        raise KeyError(f"Missing Stage 11 row for {variant} {headphone} {ear}")
    row = match[0]
    return {
        "eq_max_gain_db_100_8000": float(row["eq_max_gain_db"]),
        "eq_impulse_peak_abs": float(row["eq_peak_abs"]),
        "corrected_std_db_100_8000": float(row["corrected_std_db_100_8000"]),
        "corrected_max_abs_db_100_8000": float(row["corrected_max_abs_db_100_8000"]),
    }


def row_for(stage: str, headphone: str, ear: str, metrics: dict[str, float]) -> dict[str, object]:
    return {
        "stage": stage,
        "headphone": headphone,
        "ear": ear,
        "eq_max_gain_db_100_8000": metrics["eq_max_gain_db_100_8000"],
        "eq_impulse_peak_abs": metrics["eq_impulse_peak_abs"],
        "corrected_std_db_100_8000": metrics["corrected_std_db_100_8000"],
        "corrected_max_abs_db_100_8000": metrics["corrected_max_abs_db_100_8000"],
    }


def main() -> None:
    rows = []
    stage11_rows = read_stage11_rows()

    for headphone in core.ALL_HEADPHONES:
        for ear in ("Left", "Right"):
            hptf_path = core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
            hptf_ir, _ = core.load_wav(hptf_path)

            stage6_path = core.STAGE6_OUTPUT_DIR / headphone / f"{headphone}_HpEQ_{ear}.wav"
            rows.append(row_for("stage6_original", headphone, ear, metrics_for_filter(hptf_ir, stage6_path)))

            for variant in ("maxboost_06dB", "maxboost_09dB", "maxboost_12dB"):
                rows.append(row_for(f"stage11_{variant}", headphone, ear, stage11_lookup(stage11_rows, variant, headphone, ear)))

            stage12_path = (
                STAGE_DIR / "output" / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"
            )
            rows.append(row_for("stage12_constrained", headphone, ear, metrics_for_filter(hptf_ir, stage12_path)))

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage12_vs_prior_comparison.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_path = REPORTS_DIR / "stage12_vs_prior_comparison.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 12 vs Prior HpEQ Comparison\n\n")
        f.write("Earlier stage files were read only. This report is written inside Stage 12.\n\n")
        f.write("| stage | worst boost dB | worst impulse peak | worst residual std dB | worst residual max abs dB |\n")
        f.write("|---|---:|---:|---:|---:|\n")
        for stage in (
            "stage6_original",
            "stage11_maxboost_06dB",
            "stage11_maxboost_09dB",
            "stage11_maxboost_12dB",
            "stage12_constrained",
        ):
            subset = [r for r in rows if r["stage"] == stage]
            f.write(
                f"| {stage} | "
                f"{max(float(r['eq_max_gain_db_100_8000']) for r in subset):.2f} | "
                f"{max(float(r['eq_impulse_peak_abs']) for r in subset):.4f} | "
                f"{max(float(r['corrected_std_db_100_8000']) for r in subset):.2f} | "
                f"{max(float(r['corrected_max_abs_db_100_8000']) for r in subset):.2f} |\n"
            )

        f.write("\n## Interpretation\n\n")
        f.write("- Stage 6 is the original aggressive inverse baseline.\n")
        f.write("- Stage 11 tests boost caps while keeping the earlier inverse design logic.\n")
        f.write("- Stage 12 changes the design target: smoothed magnitude-only correction, no phase inversion, and a 100-8000 Hz correction band.\n")
        f.write("- Stage 12 should be accepted only if its boost/headroom risk is low and the residual errors are plausible rather than artificially flattened.\n")

    print(f"Wrote {csv_path}")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
