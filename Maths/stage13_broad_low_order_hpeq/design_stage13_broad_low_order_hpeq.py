"""Stage 13 HpEQ: broad low-order correction only.

Stage 12/12b kept the correction constrained, but runtime listening still
failed perceptual plausibility. Stage 13 deliberately simplifies the correction:
it removes sharp spectral detail, lowers correction strength, and uses a shorter
FIR so this can be judged as a separate broad-EQ condition.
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

sys.path.insert(0, str(STAGE_DIR.parent))
import core

FS = core.FS
NFFT = 8192
SEG_LEN = 4096
FILTER_LENGTH = 256

CORR_LO_HZ = 150.0
CORR_HI_HZ = 6000.0
LOUDNESS_LO_HZ = 250.0
LOUDNESS_HI_HZ = 3500.0
ANALYSIS_HI_HZ = 10000.0

SMOOTH_OCTAVES = 1.0
MAX_BOOST_DB = 3.0
MAX_CUT_DB = 6.0
RUNTIME_PEAK_TARGET = 0.80

OUTPUT_DIR = STAGE_DIR / "output"
PLOTS_DIR = STAGE_DIR / "plots"
REPORTS_DIR = STAGE_DIR / "reports"

STIMULI = {
    "speech": (STAGE_DIR.parents[4] / "binsim_rs" / "signals" / r"SherlockHolmesCUT48kHz_mono.wav"),
    "sax": (STAGE_DIR.parents[4] / "binsim_rs" / "signals" / r"Sax48_mono.wav"),
    "drums": (STAGE_DIR.parents[4] / "binsim_rs" / "signals" / r"drums.wav"),
}


def measured_response(hptf_ir: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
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
    H = H / (np.sqrt(np.mean(np.abs(H[loud]) ** 2)) + 1e-12)
    return freqs, H


def smooth_log_magnitude_db(freqs: np.ndarray, mag_db: np.ndarray) -> np.ndarray:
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


def band_weight(freqs: np.ndarray) -> np.ndarray:
    w = np.zeros_like(freqs)
    w[(freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)] = 1.0
    lo0, lo1 = CORR_LO_HZ / np.sqrt(2.0), CORR_LO_HZ
    hi0, hi1 = CORR_HI_HZ, CORR_HI_HZ * np.sqrt(2.0)
    lo = (freqs >= lo0) & (freqs < lo1)
    hi = (freqs > hi0) & (freqs <= hi1)
    w[lo] = 0.5 * (1.0 - np.cos(np.pi * (freqs[lo] - lo0) / (lo1 - lo0)))
    w[hi] = 0.5 * (1.0 + np.cos(np.pi * (freqs[hi] - hi0) / (hi1 - hi0)))
    return w


def broad_eq_magnitude(freqs: np.ndarray, H: np.ndarray) -> np.ndarray:
    mag_db = 20.0 * np.log10(np.abs(H) + 1e-12)
    smooth_db = smooth_log_magnitude_db(freqs, mag_db)
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    smooth_db = smooth_db - np.mean(smooth_db[loud])
    target_db = -0.60 * smooth_db
    target_db = np.clip(target_db, -MAX_CUT_DB, MAX_BOOST_DB)
    target_db *= band_weight(freqs)
    return 10.0 ** (target_db / 20.0)


def fir_from_magnitude(eq_mag: np.ndarray) -> np.ndarray:
    full = np.fft.irfft(eq_mag, n=NFFT)
    centred = np.roll(full, NFFT // 2)
    mid, half = NFFT // 2, FILTER_LENGTH // 2
    return centred[mid - half: mid + half] * np.hanning(FILTER_LENGTH)


def runtime_calibrate_pair(left: np.ndarray, right: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict[str, float]]:
    worst_peak = 0.0
    for stim_path in STIMULI.values():
        stim, _ = core.load_wav(stim_path)
        if stim.ndim > 1:
            stim = np.mean(stim, axis=1)
        out_l = np.convolve(stim, left, mode="same")
        out_r = np.convolve(stim, right, mode="same")
        worst_peak = max(worst_peak, float(np.max(np.abs(out_l))), float(np.max(np.abs(out_r))))
    pair_gain = 1.0
    if worst_peak > RUNTIME_PEAK_TARGET:
        pair_gain = RUNTIME_PEAK_TARGET / worst_peak
    return left * pair_gain, right * pair_gain, {"pre_peak": worst_peak, "pair_gain_db": 20.0 * np.log10(pair_gain + 1e-12)}


def design_one(hptf_ir: np.ndarray) -> np.ndarray:
    freqs, H = measured_response(hptf_ir)
    eq_mag = broad_eq_magnitude(freqs, H)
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
    corrected_db -= np.mean(corrected_db[loud])
    return {
        "eq_max_gain_db_150_6000": float(np.max(eq_db[corr])),
        "eq_min_gain_db_150_6000": float(np.min(eq_db[corr])),
        "eq_p95_gain_db_150_6000": float(np.percentile(eq_db[corr], 95)),
        "eq_impulse_peak_abs": float(np.max(np.abs(hpeq_ir))),
        "eq_peak_delay_ms": float(np.argmax(np.abs(hpeq_ir)) / FS * 1000.0),
        "corrected_std_db_150_6000": float(np.std(corrected_db[corr])),
        "corrected_max_abs_db_150_6000": float(np.max(np.abs(corrected_db[corr]))),
        "corrected_std_db_150_10000": float(np.std(corrected_db[analysis])),
        "corrected_loudness_mean_db_250_3500": float(np.mean(corrected_db[loud])),
    }


def plot_validation(hptf_ir: np.ndarray, hpeq_ir: np.ndarray, title: str, save_path: Path) -> None:
    freqs, H = measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=NFFT)
    corrected = H * H_eq
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)
    h_db = 20.0 * np.log10(np.abs(H) + 1e-12)
    h_smooth_db = smooth_log_magnitude_db(freqs, h_db)
    eq_db = 20.0 * np.log10(np.abs(H_eq) + 1e-12)
    corrected_db = 20.0 * np.log10(np.abs(corrected) + 1e-12)
    corrected_db -= np.mean(corrected_db[loud])

    fig, (ax_t, ax_f) = plt.subplots(1, 2, figsize=(12, 4))
    ax_t.plot(np.arange(len(hpeq_ir)) / FS * 1000.0, hpeq_ir)
    ax_t.set_title(f"{title} - Stage 13 FIR")
    ax_t.set_xlabel("Time (ms)")
    ax_t.set_ylabel("Amplitude")

    ax_f.semilogx(freqs, h_db - np.mean(h_db[loud]), label="measured HpTF", alpha=0.30)
    ax_f.semilogx(freqs, h_smooth_db - np.mean(h_smooth_db[loud]), label="1-oct smooth", alpha=0.80)
    ax_f.semilogx(freqs, eq_db, label="Stage 13 HpEQ", alpha=0.85)
    ax_f.semilogx(freqs, corrected_db, label="corrected residual", color="black", linewidth=2)
    ax_f.axvspan(CORR_LO_HZ, CORR_HI_HZ, color="grey", alpha=0.08)
    ax_f.set_xlim(20, 20000)
    ax_f.set_ylim(-30, 30)
    ax_f.set_title(f"{title} - broad low-order design")
    ax_f.set_xlabel("Frequency (Hz)")
    ax_f.set_ylabel("Magnitude (dB)")
    ax_f.legend(fontsize=8)
    fig.tight_layout()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str) -> list[dict[str, object]]:
    hptf = {}
    fir = {}
    for ear in ("Left", "Right"):
        hptf_path = core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
        hptf[ear], _ = core.load_wav(hptf_path)
        fir[ear] = design_one(hptf[ear])

    fir["Left"], fir["Right"], cal = runtime_calibrate_pair(fir["Left"], fir["Right"])

    rows = []
    for ear in ("Left", "Right"):
        out_dir = OUTPUT_DIR / headphone
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{headphone}_Stage13_BroadLowOrder_HpEQ_{ear}.wav"
        sf.write(out_path, fir[ear], FS, subtype="FLOAT")
        plot_path = PLOTS_DIR / headphone / f"{headphone}_Stage13_BroadLowOrder_HpEQ_{ear}.png"
        plot_validation(hptf[ear], fir[ear], f"{headphone} {ear}", plot_path)
        row = {"headphone": headphone, "ear": ear, "wav": str(out_path), "plot": str(plot_path)}
        row.update(metrics_for(hptf[ear], fir[ear]))
        row.update(cal)
        rows.append(row)
    return rows


def write_reports(rows: list[dict[str, object]]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage13_broad_low_order_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    by_hp = {}
    for row in rows:
        by_hp.setdefault(row["headphone"], []).append(row)

    md_path = REPORTS_DIR / "stage13_broad_low_order_summary.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 13 Broad Low-Order HpEQ Summary\n\n")
        f.write("Design: 1-octave smoothed magnitude correction, 150-6000 Hz, ")
        f.write("60% correction depth, +3/-6 dB limits, 256 taps.\n\n")
        f.write("Runtime peak guard uses speech, sax, and drums with target peak 0.80.\n\n")
        f.write("| headphone | max boost dB | min gain dB | max residual dB | peak delay ms | pair gain dB |\n")
        f.write("|---|---:|---:|---:|---:|---:|\n")
        for hp, hp_rows in by_hp.items():
            f.write(
                f"| {hp} | "
                f"{max(r['eq_max_gain_db_150_6000'] for r in hp_rows):.2f} | "
                f"{min(r['eq_min_gain_db_150_6000'] for r in hp_rows):.2f} | "
                f"{max(r['corrected_max_abs_db_150_6000'] for r in hp_rows):.2f} | "
                f"{max(r['eq_peak_delay_ms'] for r in hp_rows):.2f} | "
                f"{hp_rows[0]['pair_gain_db']:.2f} |\n"
            )
        f.write("\nInterpretation: Stage 13 is intentionally less exact than Stage 12. ")
        f.write("If this still fails perceptually, the problem is unlikely to be solved ")
        f.write("by more detailed inverse filtering in this runtime path.\n")


def main() -> None:
    rows = []
    for headphone in core.ALL_HEADPHONES:
        rows.extend(process_headphone(headphone))
    write_reports(rows)
    print(f"Stage 13 generated {len(rows)} filters")
    print(f"Reports: {REPORTS_DIR}")


if __name__ == "__main__":
    main()
