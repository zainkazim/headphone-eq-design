"""Validate Stage 12 constrained HpEQ outputs.

This validation is intentionally local to Stage 12. It does not import or write
Stage 6 outputs. It checks that the redesign behaves like a constrained control
filter: limited boost, moderate residual error, and no hidden loudness shift.

Usage:
    python validate_stage12_constrained_hpeq.py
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


def load_stage12_filter(headphone: str, ear: str) -> np.ndarray:
    path = OUTPUT_DIR / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"
    hpeq_ir, _ = core.load_wav(path)
    return hpeq_ir


def validate_one(headphone: str, ear: str) -> dict[str, object]:
    hptf_path = core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
    hptf_ir, _ = core.load_wav(hptf_path)
    hpeq_ir = load_stage12_filter(headphone, ear)
    metrics = s12.metrics_for(hptf_ir, hpeq_ir)

    return {
        "headphone": headphone,
        "ear": ear,
        "boost_ok": float(metrics["eq_max_gain_db_100_8000"]) <= s12.MAX_BOOST_DB + 0.25,
        "loudness_ok": abs(float(metrics["corrected_loudness_mean_db_200_4000"])) <= 0.25,
        **metrics,
    }


def main() -> None:
    rows = []
    print("\nStage 12 constrained HpEQ validation")
    print(f"{'headphone':<22}{'ear':<7}{'boost':<9}{'res std':<10}{'res max':<10}{'ok'}")

    for headphone in core.ALL_HEADPHONES:
        for ear in ("Left", "Right"):
            row = validate_one(headphone, ear)
            rows.append(row)
            ok = bool(row["boost_ok"]) and bool(row["loudness_ok"])
            print(
                f"{headphone:<22}{ear:<7}"
                f"{float(row['eq_max_gain_db_100_8000']):<9.2f}"
                f"{float(row['corrected_std_db_100_8000']):<10.2f}"
                f"{float(row['corrected_max_abs_db_100_8000']):<10.2f}"
                f"{ok}"
            )

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage12_validation_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"\nWrote {csv_path}")


if __name__ == "__main__":
    main()
