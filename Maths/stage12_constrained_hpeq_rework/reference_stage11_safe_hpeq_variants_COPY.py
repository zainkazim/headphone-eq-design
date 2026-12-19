"""Stage 11 - separated diagnostic HpEQ variants with lower maximum boost.

This stage does not replace Stage 6. It repeats the same regularized inverse
design from Stage 6, but writes separate diagnostic filters for several lower
maximum-boost limits. The goal is an A/B diagnostic: if the audible corruption
reduces as max boost is reduced, the aggressive inverse/headroom explanation is
strongly supported. If it does not, the fault is likely elsewhere.
"""

import csv
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

FS = core.FS
NFFT = 8192
FILTER_LENGTH = 1024
SEG_LEN = 4096
F_LO = 20.0
F_HI = 20000.0
BETA_OUT = 1.0

MAX_BOOSTS_DB = (6.0, 9.0, 12.0)
STAGE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = STAGE_DIR / "output"
REPORTS_DIR = STAGE_DIR / "reports"


def variant_name(max_boost_db: float) -> str:
    return f"maxboost_{int(max_boost_db):02d}dB"


def band_weight(freqs: np.ndarray) -> np.ndarray:
    lo1, lo2 = F_LO / np.sqrt(2), F_LO
    hi1, hi2 = F_HI, F_HI * np.sqrt(2)

    w = np.ones_like(freqs)
    w[freqs < lo1] = 0.0
    w[freqs > hi2] = 0.0

    lo_ramp = (freqs >= lo1) & (freqs < lo2)
    w[lo_ramp] = 0.5 * (1 - np.cos(np.pi * (freqs[lo_ramp] - lo1) / (lo2 - lo1)))

    hi_ramp = (freqs > hi1) & (freqs <= hi2)
    w[hi_ramp] = 0.5 * (1 + np.cos(np.pi * (freqs[hi_ramp] - hi1) / (hi2 - hi1)))
    return w


def regularization_profile(freqs: np.ndarray, max_boost_db: float) -> np.ndarray:
    beta_in = (1.0 / (2.0 * 10 ** (max_boost_db / 20.0))) ** 2
    w = band_weight(freqs)
    return BETA_OUT + (beta_in - BETA_OUT) * w


def measured_response(hptf_ir: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    peak = int(np.argmax(np.abs(hptf_ir)))
    start = max(0, peak - int(0.001 * FS))
    seg = hptf_ir[start:start + SEG_LEN].astype(float).copy()

    fade = len(seg) // 2
    seg[-fade:] *= 0.5 * (1 + np.cos(np.pi * np.arange(fade) / fade))

    freqs = np.fft.rfftfreq(NFFT, d=1 / FS)
    band = (freqs >= F_LO) & (freqs <= F_HI)
    H = np.fft.rfft(seg, n=NFFT)
    H = H / np.sqrt(np.mean(np.abs(H[band]) ** 2))
    return freqs, band, H


def design_hpeq(hptf_ir: np.ndarray, max_boost_db: float) -> np.ndarray:
    freqs, band, H = measured_response(hptf_ir)
    beta = regularization_profile(freqs, max_boost_db)
    H_inv = np.conj(H) / (np.abs(H) ** 2 + beta)

    ir_full = np.fft.irfft(H_inv, n=NFFT)
    peak = int(np.argmax(np.abs(ir_full)))
    ir_centered = np.roll(ir_full, NFFT // 2 - peak)
    mid, half = NFFT // 2, FILTER_LENGTH // 2
    ir = ir_centered[mid - half: mid + half] * np.hanning(FILTER_LENGTH)

    corrected = H * np.fft.rfft(ir, n=NFFT)
    ir = ir / np.sqrt(np.mean(np.abs(corrected[band]) ** 2))

    # Stage 6 stops at corrected-response normalization. For this diagnostic
    # stage, the file name must mean what it says: after every normalization
    # step, the in-band EQ filter itself is not allowed to exceed the stated
    # boost ceiling. This can under-correct the headphone, but it keeps the
    # diagnostic focused on whether large boosts/headroom caused the artifact.
    H_eq = np.fft.rfft(ir, n=NFFT)
    actual_max_db = 20 * np.log10(np.max(np.abs(H_eq[band])) + 1e-12)
    if actual_max_db > max_boost_db:
        ir = ir * 10 ** ((max_boost_db - actual_max_db) / 20.0)
    return ir.astype(np.float32)


def metrics_for(hptf_ir: np.ndarray, hpeq_ir: np.ndarray) -> dict[str, float]:
    freqs, band, H = measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=NFFT)
    corrected = H * H_eq

    eq_db = 20 * np.log10(np.abs(H_eq[band]) + 1e-12)
    corrected_db = 20 * np.log10(np.abs(corrected[band]) + 1e-12)
    return {
        "eq_max_gain_db": float(np.max(eq_db)),
        "eq_p95_gain_db": float(np.percentile(eq_db, 95)),
        "eq_peak_abs": float(np.max(np.abs(hpeq_ir))),
        "corrected_std_db_100_8000": float(np.std(corrected_db[(freqs[band] >= 100) & (freqs[band] <= 8000)])),
        "corrected_max_abs_db_100_8000": float(np.max(np.abs(corrected_db[(freqs[band] >= 100) & (freqs[band] <= 8000)]))),
    }


def main() -> None:
    rows = []
    for max_boost_db in MAX_BOOSTS_DB:
        variant = variant_name(max_boost_db)
        print(f"\n=== Designing {variant} diagnostic filters ===")
        for headphone in core.ALL_HEADPHONES:
            print(f"  {headphone}")
            for ear in ("Left", "Right"):
                hptf_path = core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
                hptf_ir, _ = core.load_wav(hptf_path)
                hpeq_ir = design_hpeq(hptf_ir, max_boost_db)

                out_dir = OUTPUT_DIR / variant / headphone
                out_dir.mkdir(parents=True, exist_ok=True)
                out_path = out_dir / f"{headphone}_HpEQ_{ear}.wav"
                sf.write(out_path, hpeq_ir, FS, subtype="FLOAT")

                row = {
                    "variant": variant,
                    "max_boost_db": max_boost_db,
                    "headphone": headphone,
                    "ear": ear,
                    "wav": str(out_path),
                }
                row.update(metrics_for(hptf_ir, hpeq_ir))
                rows.append(row)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "safe_hpeq_variant_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_path = REPORTS_DIR / "safe_hpeq_variant_summary.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 11 Safe HpEQ Variant Summary\n\n")
        f.write("Diagnostic variants generated from Stage 5 Final_HpTF files. Stage 6 is unchanged.\n\n")
        f.write("| variant | worst eq max gain dB | worst impulse peak | worst corrected max abs dB 100-8000 |\n")
        f.write("|---|---:|---:|---:|\n")
        for variant in [variant_name(v) for v in MAX_BOOSTS_DB]:
            subset = [r for r in rows if r["variant"] == variant]
            f.write(
                f"| {variant} | "
                f"{max(r['eq_max_gain_db'] for r in subset):.2f} | "
                f"{max(r['eq_peak_abs'] for r in subset):.4f} | "
                f"{max(r['corrected_max_abs_db_100_8000'] for r in subset):.2f} |\n"
            )

    print(f"\nWrote {csv_path}")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
