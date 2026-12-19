"""Stage 12 HpEQ redesign: constrained, research-guided equalization.

This stage is deliberately separated from Stage 6 and Stage 11. Those earlier
folders are preserved as evidence. Stage 12 starts from the same Stage 5
Final_HpTF files, but changes the design objective:

- correct broad headphone-response coloration, not every measured detail;
- do not invert non-minimum-phase/delay behaviour;
- do not chase narrow notches or high-frequency seating detail;
- keep loudness close to identity;
- report residual error instead of forcing perfect flatness.

The resulting filter is a smoothed magnitude correction converted to a compact
FIR. It is still suitable for BinSim's headphone-filter path, but it is a
constrained control filter rather than an exact inverse.

Usage:
    python design_stage12_constrained_hpeq.py
"""

import csv
import os
import sys
from pathlib import Path

STAGE_DIR = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(STAGE_DIR / ".matplotlib_cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import soundfile as sf

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

FS = core.FS

NFFT = 8192
FILTER_LENGTH = 1024
SEG_LEN = 4096

# Reliable correction target for this redesign. The previous full-band inverse
# was too aggressive in listening, especially in unstable high-frequency detail.
CORR_LO_HZ = 100.0
CORR_HI_HZ = 8000.0
LOUDNESS_LO_HZ = 200.0
LOUDNESS_HI_HZ = 4000.0
ANALYSIS_HI_HZ = 12000.0

SMOOTH_OCTAVES = 1.0 / 3.0
MAX_BOOST_DB = 6.0
MAX_CUT_DB = 12.0

OUTPUT_DIR = STAGE_DIR / "output"
PLOTS_DIR = STAGE_DIR / "plots"
REPORTS_DIR = STAGE_DIR / "reports"


def smooth_band_weight(freqs: np.ndarray) -> np.ndarray:
    """Correction weight: one in-band, zero out-of-band, smooth octave tapers."""
    w = np.zeros_like(freqs)
    in_band = (freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)
    w[in_band] = 1.0

    lo0, lo1 = CORR_LO_HZ / np.sqrt(2.0), CORR_LO_HZ
    hi0, hi1 = CORR_HI_HZ, CORR_HI_HZ * np.sqrt(2.0)

    lo = (freqs >= lo0) & (freqs < lo1)
    w[lo] = 0.5 * (1.0 - np.cos(np.pi * (freqs[lo] - lo0) / (lo1 - lo0)))

    hi = (freqs > hi0) & (freqs <= hi1)
    w[hi] = 0.5 * (1.0 + np.cos(np.pi * (freqs[hi] - hi0) / (hi1 - hi0)))
    return w


def measured_response(hptf_ir: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return the isolated, loudness-normalised measured HpTF spectrum."""
    peak = int(np.argmax(np.abs(hptf_ir)))
    start = max(0, peak - int(0.001 * FS))
    seg = hptf_ir[start:start + SEG_LEN].astype(float).copy()
    if len(seg) < SEG_LEN:
        seg = np.pad(seg, (0, SEG_LEN - len(seg)))

    fade = len(seg) // 2
    seg[-fade:] *= 0.5 * (1.0 + np.cos(np.pi * np.arange(fade) / fade))

    freqs = np.fft.rfftfreq(NFFT, d=1.0 / FS)
    H = np.fft.rfft(seg, n=NFFT)
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    H = H / np.sqrt(np.mean(np.abs(H[loud]) ** 2))
    return freqs, H


def smooth_log_magnitude_db(freqs: np.ndarray, mag_db: np.ndarray) -> np.ndarray:
    """Smooth magnitude on a log-frequency grid to suppress narrow notches."""
    valid = freqs >= 20.0
    grid = np.geomspace(20.0, FS / 2.0, 2048)
    interp = np.interp(np.log(grid), np.log(freqs[valid]), mag_db[valid])

    step_oct = np.log2(grid[1] / grid[0])
    sigma_bins = max(1.0, (SMOOTH_OCTAVES / 2.355) / step_oct)
    radius = int(np.ceil(4.0 * sigma_bins))
    x = np.arange(-radius, radius + 1)
    kernel = np.exp(-0.5 * (x / sigma_bins) ** 2)
    kernel /= np.sum(kernel)

    padded = np.pad(interp, (radius, radius), mode="edge")
    smoothed = np.convolve(padded, kernel, mode="valid")
    out = np.interp(np.log(np.maximum(freqs, 20.0)), np.log(grid), smoothed)
    out[freqs < 20.0] = out[np.searchsorted(freqs, 20.0)]
    return out


def desired_eq_magnitude(freqs: np.ndarray, H: np.ndarray) -> np.ndarray:
    """Build the constrained EQ magnitude response, with no phase inversion."""
    mag_db = 20.0 * np.log10(np.abs(H) + 1e-12)
    smooth_db = smooth_log_magnitude_db(freqs, mag_db)

    # Remove average loudness before inversion, so EQ changes shape more than level.
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    smooth_db = smooth_db - np.mean(smooth_db[loud])

    target_db = -smooth_db
    target_db = np.clip(target_db, -MAX_CUT_DB, MAX_BOOST_DB)
    target_db *= smooth_band_weight(freqs)
    return 10.0 ** (target_db / 20.0)


def fir_from_magnitude(eq_mag: np.ndarray) -> np.ndarray:
    """Convert a real, positive magnitude response to a centred FIR filter."""
    full = np.fft.irfft(eq_mag, n=NFFT)
    centred = np.roll(full, NFFT // 2)
    mid, half = NFFT // 2, FILTER_LENGTH // 2
    fir = centred[mid - half: mid + half] * np.hanning(FILTER_LENGTH)
    return fir


def design_hpeq(hptf_ir: np.ndarray) -> np.ndarray:
    """Design one constrained Stage 12 HpEQ FIR."""
    freqs, H = measured_response(hptf_ir)
    eq_mag = desired_eq_magnitude(freqs, H)
    fir = fir_from_magnitude(eq_mag)

    H_eq = np.fft.rfft(fir, n=NFFT)
    corrected = H * H_eq
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    fir = fir / (np.sqrt(np.mean(np.abs(corrected[loud]) ** 2)) + 1e-12)

    H_eq = np.fft.rfft(fir, n=NFFT)
    corr = (freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)
    max_gain_db = 20.0 * np.log10(np.max(np.abs(H_eq[corr])) + 1e-12)
    if max_gain_db > MAX_BOOST_DB:
        fir *= 10.0 ** ((MAX_BOOST_DB - max_gain_db) / 20.0)
    return fir.astype(np.float32)


def metrics_for(hptf_ir: np.ndarray, hpeq_ir: np.ndarray) -> dict[str, float]:
    freqs, H = measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=NFFT)
    corrected = H * H_eq

    corr = (freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    analysis = (freqs >= CORR_LO_HZ) & (freqs <= ANALYSIS_HI_HZ)

    eq_db = 20.0 * np.log10(np.abs(H_eq) + 1e-12)
    corrected_db = 20.0 * np.log10(np.abs(corrected) + 1e-12)
    corrected_db = corrected_db - np.mean(corrected_db[loud])

    return {
        "eq_max_gain_db_100_8000": float(np.max(eq_db[corr])),
        "eq_min_gain_db_100_8000": float(np.min(eq_db[corr])),
        "eq_p95_gain_db_100_8000": float(np.percentile(eq_db[corr], 95)),
        "eq_impulse_peak_abs": float(np.max(np.abs(hpeq_ir))),
        "corrected_std_db_100_8000": float(np.std(corrected_db[corr])),
        "corrected_max_abs_db_100_8000": float(np.max(np.abs(corrected_db[corr]))),
        "corrected_std_db_100_12000": float(np.std(corrected_db[analysis])),
        "corrected_loudness_mean_db_200_4000": float(np.mean(corrected_db[loud])),
    }


def plot_validation(hptf_ir: np.ndarray, hpeq_ir: np.ndarray, title: str, save_path: Path) -> None:
    freqs, H = measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=NFFT)
    corrected = H * H_eq

    h_db = 20.0 * np.log10(np.abs(H) + 1e-12)
    h_smooth_db = smooth_log_magnitude_db(freqs, h_db)
    eq_db = 20.0 * np.log10(np.abs(H_eq) + 1e-12)
    corrected_db = 20.0 * np.log10(np.abs(corrected) + 1e-12)
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    corrected_db = corrected_db - np.mean(corrected_db[loud])

    fig, (ax_t, ax_f) = plt.subplots(1, 2, figsize=(12, 4))

    t_ms = np.arange(len(hpeq_ir)) / FS * 1000.0
    ax_t.plot(t_ms, hpeq_ir)
    ax_t.set_title(f"{title} - Stage 12 FIR")
    ax_t.set_xlabel("Time (ms)")
    ax_t.set_ylabel("Amplitude")

    ax_f.semilogx(freqs, h_db - np.mean(h_db[loud]), label="measured HpTF", alpha=0.35)
    ax_f.semilogx(freqs, h_smooth_db - np.mean(h_smooth_db[loud]), label="smoothed target", alpha=0.8)
    ax_f.semilogx(freqs, eq_db, label="Stage 12 HpEQ", alpha=0.8)
    ax_f.semilogx(freqs, corrected_db, label="corrected residual", color="black", linewidth=2)
    ax_f.axvspan(CORR_LO_HZ, CORR_HI_HZ, color="grey", alpha=0.08)
    ax_f.set_xlim(20, 20000)
    ax_f.set_ylim(-30, 30)
    ax_f.set_title(f"{title} - constrained magnitude design")
    ax_f.set_xlabel("Frequency (Hz)")
    ax_f.set_ylabel("Magnitude (dB)")
    ax_f.legend(fontsize=8)

    fig.tight_layout()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str) -> list[dict[str, object]]:
    rows = []
    for ear in ("Left", "Right"):
        hptf_path = core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
        hptf_ir, _ = core.load_wav(hptf_path)
        hpeq_ir = design_hpeq(hptf_ir)

        out_dir = OUTPUT_DIR / headphone
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"
        sf.write(out_path, hpeq_ir, FS, subtype="FLOAT")

        plot_path = PLOTS_DIR / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.png"
        plot_validation(hptf_ir, hpeq_ir, f"{headphone} {ear}", plot_path)

        row = {
            "headphone": headphone,
            "ear": ear,
            "wav": str(out_path),
            "plot": str(plot_path),
        }
        row.update(metrics_for(hptf_ir, hpeq_ir))
        rows.append(row)
    return rows


def write_reports(rows: list[dict[str, object]]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage12_constrained_hpeq_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_path = REPORTS_DIR / "stage12_constrained_hpeq_summary.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 12 Constrained HpEQ Summary\n\n")
        f.write("Generated from Stage 5 Final_HpTF files. Earlier stages were not edited.\n\n")
        f.write("Design: smoothed magnitude-only correction, 100-8000 Hz correction band, ")
        f.write(f"post-normalization boost cap {MAX_BOOST_DB:.1f} dB, no phase inversion.\n\n")
        f.write("| headphone | worst EQ boost dB | worst residual max abs dB | worst residual std dB |\n")
        f.write("|---|---:|---:|---:|\n")
        for headphone in core.ALL_HEADPHONES:
            subset = [r for r in rows if r["headphone"] == headphone]
            f.write(
                f"| {headphone} | "
                f"{max(float(r['eq_max_gain_db_100_8000']) for r in subset):.2f} | "
                f"{max(float(r['corrected_max_abs_db_100_8000']) for r in subset):.2f} | "
                f"{max(float(r['corrected_std_db_100_8000']) for r in subset):.2f} |\n"
            )
    print(f"Wrote {csv_path}")
    print(f"Wrote {md_path}")


def main() -> None:
    rows = []
    for headphone in core.ALL_HEADPHONES:
        print(f"Designing Stage 12 constrained HpEQ for {headphone} ...")
        rows.extend(process_headphone(headphone))
    write_reports(rows)
    print(f"\nStage 12 filters saved under: {OUTPUT_DIR}")
    print(f"Stage 12 plots saved under: {PLOTS_DIR}")


if __name__ == "__main__":
    main()
