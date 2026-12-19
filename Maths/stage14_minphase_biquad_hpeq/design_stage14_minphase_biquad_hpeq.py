"""Stage 14 HpEQ: minimum-phase broad biquad correction.

This script is intentionally self-contained and separated from earlier HpEQ
stages. It reads the Stage 5 averaged HpTF measurements, fits only broad
low-order EQ sections, then renders those sections to short FIR WAV files for
BinSim's headphone-filter database format.
"""

from __future__ import annotations

import csv
import math
import os
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy import signal

STAGE_DIR = Path(__file__).resolve().parent
os.environ.setdefault("MPLCONFIGDIR", str(STAGE_DIR / ".matplotlib_cache"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

PROJECT_ROOT = STAGE_DIR.parents[4]  # .../Binsim_Test
MATHS_DIR = STAGE_DIR.parent
STAGE5_OUTPUT_DIR = MATHS_DIR / "stage5_averaging" / "output"
BINSIM_DIR = PROJECT_ROOT / "binsim_rs"
SIGNALS_DIR = BINSIM_DIR / "signals"

FS = 48000
NFFT = 8192
SEG_LEN = 4096
FIR_LENGTH = 256
TAIL_FADE_SAMPLES = 32

CORR_LO_HZ = 120.0
CORR_HI_HZ = 8000.0
LOUDNESS_LO_HZ = 250.0
LOUDNESS_HI_HZ = 3500.0
SMOOTH_OCTAVES = 1.25
CORRECTION_DEPTH = 0.45
MAX_BAND_GAIN_DB = 3.0
RUNTIME_PEAK_TARGET = 0.85

HEADPHONES = [
    "AKG_K702_ref_H3522",
    "Mushroom",
    "Ultrasone_SLogic3",
    "DT990_Pro",
    "AKG_K1000",
    "DT770_LE_16ohm",
    "BK211",
]

STIMULI = {
    "speech": SIGNALS_DIR / "SherlockHolmesCUT48kHz_mono.wav",
    "sax": SIGNALS_DIR / "Sax48_mono.wav",
    "drums": SIGNALS_DIR / "drums.wav",
}

BANDS = [
    {"name": "low_shelf_250", "kind": "low_shelf", "f0": 250.0, "q": 0.70},
    {"name": "peak_700", "kind": "peak", "f0": 700.0, "q": 0.65},
    {"name": "peak_1800", "kind": "peak", "f0": 1800.0, "q": 0.65},
    {"name": "high_shelf_5000", "kind": "high_shelf", "f0": 5000.0, "q": 0.70},
]

OUTPUT_DIR = STAGE_DIR / "output"
PLOTS_DIR = STAGE_DIR / "plots"
REPORTS_DIR = STAGE_DIR / "reports"


def load_wav(path: Path) -> np.ndarray:
    data, fs = sf.read(path)
    if fs != FS:
        raise ValueError(f"{path} has sample rate {fs}, expected {FS}")
    if data.ndim > 1:
        data = np.mean(data, axis=1)
    return data.astype(float)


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


def measured_response(hptf_ir: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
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
    raw_db = 20.0 * np.log10(np.abs(H) + 1e-12)
    smooth_db = smooth_log_magnitude_db(freqs, raw_db)
    smooth_db -= np.mean(smooth_db[loud])
    return freqs, H, smooth_db


def rbj_peak(f0: float, q: float, gain_db: float) -> np.ndarray:
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / FS
    alpha = np.sin(w0) / (2.0 * q)
    c = np.cos(w0)
    b0, b1, b2 = 1.0 + alpha * A, -2.0 * c, 1.0 - alpha * A
    a0, a1, a2 = 1.0 + alpha / A, -2.0 * c, 1.0 - alpha / A
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0])


def rbj_shelf(f0: float, q: float, gain_db: float, high: bool) -> np.ndarray:
    A = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * f0 / FS
    c = np.cos(w0)
    alpha = np.sin(w0) / (2.0 * q)
    beta = 2.0 * np.sqrt(A) * alpha

    if high:
        b0 = A * ((A + 1) + (A - 1) * c + beta)
        b1 = -2 * A * ((A - 1) + (A + 1) * c)
        b2 = A * ((A + 1) + (A - 1) * c - beta)
        a0 = (A + 1) - (A - 1) * c + beta
        a1 = 2 * ((A - 1) - (A + 1) * c)
        a2 = (A + 1) - (A - 1) * c - beta
    else:
        b0 = A * ((A + 1) - (A - 1) * c + beta)
        b1 = 2 * A * ((A - 1) - (A + 1) * c)
        b2 = A * ((A + 1) - (A - 1) * c - beta)
        a0 = (A + 1) + (A - 1) * c + beta
        a1 = -2 * ((A - 1) + (A + 1) * c)
        a2 = (A + 1) + (A - 1) * c - beta
    return np.array([b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0])


def band_sos(band: dict[str, object], gain_db: float) -> np.ndarray:
    kind = str(band["kind"])
    f0 = float(band["f0"])
    q = float(band["q"])
    if kind == "peak":
        return rbj_peak(f0, q, gain_db)
    if kind == "low_shelf":
        return rbj_shelf(f0, q, gain_db, high=False)
    if kind == "high_shelf":
        return rbj_shelf(f0, q, gain_db, high=True)
    raise ValueError(f"Unknown band type {kind}")


def sos_response_db(sos: np.ndarray, freqs: np.ndarray) -> np.ndarray:
    _, h = signal.sosfreqz(sos, worN=2.0 * np.pi * freqs / FS)
    return 20.0 * np.log10(np.abs(h) + 1e-12)


def fit_band_gains(freqs: np.ndarray, smooth_db: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    corr = (freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)
    target = -CORRECTION_DEPTH * smooth_db
    target = np.clip(target, -MAX_BAND_GAIN_DB, MAX_BAND_GAIN_DB)

    basis = []
    for band in BANDS:
        sos = band_sos(band, 1.0)[None, :]
        basis.append(sos_response_db(sos, freqs))
    A = np.vstack([b[corr] for b in basis]).T
    y = target[corr]

    ridge = 0.15 * np.eye(len(BANDS))
    gains = np.linalg.solve(A.T @ A + ridge, A.T @ y)
    gains = np.clip(gains, -MAX_BAND_GAIN_DB, MAX_BAND_GAIN_DB)
    return gains, target


def render_biquad_fir(gains_db: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    sos = np.vstack([band_sos(band, float(gain)) for band, gain in zip(BANDS, gains_db)])
    impulse = np.zeros(FIR_LENGTH * 4)
    impulse[0] = 1.0
    full = signal.sosfilt(sos, impulse)
    fir = full[:FIR_LENGTH].copy()
    fade = np.linspace(1.0, 0.0, TAIL_FADE_SAMPLES + 2)[1:-1]
    fir[-TAIL_FADE_SAMPLES:] *= fade
    return fir.astype(np.float32), sos


def runtime_pair_calibration(left: np.ndarray, right: np.ndarray) -> tuple[float, dict[str, float]]:
    level_ratios = []
    worst_pre_peak = 0.0
    for stim_path in STIMULI.values():
        stim = load_wav(stim_path)
        ref_rms = np.sqrt(np.mean(stim ** 2)) + 1e-12
        out_l = np.convolve(stim, left, mode="same")
        out_r = np.convolve(stim, right, mode="same")
        pair_rms = np.sqrt(0.5 * (np.mean(out_l ** 2) + np.mean(out_r ** 2))) + 1e-12
        level_ratios.append(ref_rms / pair_rms)
        worst_pre_peak = max(worst_pre_peak, float(np.max(np.abs(out_l))), float(np.max(np.abs(out_r))))

    level_gain = float(np.median(level_ratios))
    worst_after_level = worst_pre_peak * level_gain
    peak_gain = 1.0
    if worst_after_level > RUNTIME_PEAK_TARGET:
        peak_gain = RUNTIME_PEAK_TARGET / worst_after_level
    total_gain = level_gain * peak_gain
    return total_gain, {
        "runtime_level_gain_db": 20.0 * math.log10(level_gain + 1e-12),
        "runtime_peak_gain_db": 20.0 * math.log10(peak_gain + 1e-12),
        "runtime_total_gain_db": 20.0 * math.log10(total_gain + 1e-12),
        "runtime_worst_pre_peak": worst_pre_peak,
        "runtime_worst_after_peak": worst_pre_peak * total_gain,
    }


def metrics_for(hptf_ir: np.ndarray, hpeq_ir: np.ndarray, sos: np.ndarray, target_db: np.ndarray) -> dict[str, float]:
    freqs, H, smooth_db = measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=NFFT)
    corrected = H * H_eq
    corr = (freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)

    eq_db = 20.0 * np.log10(np.abs(H_eq) + 1e-12)
    corrected_db = 20.0 * np.log10(np.abs(corrected) + 1e-12)
    corrected_db -= np.mean(corrected_db[loud])
    iir_db = sos_response_db(sos, freqs)

    return {
        "fir_max_gain_db_120_8000": float(np.max(eq_db[corr])),
        "fir_min_gain_db_120_8000": float(np.min(eq_db[corr])),
        "iir_max_gain_db_120_8000": float(np.max(iir_db[corr])),
        "iir_min_gain_db_120_8000": float(np.min(iir_db[corr])),
        "target_max_abs_db_120_8000": float(np.max(np.abs(target_db[corr]))),
        "corrected_std_db_120_8000": float(np.std(corrected_db[corr])),
        "corrected_max_abs_db_120_8000": float(np.max(np.abs(corrected_db[corr]))),
        "impulse_peak_abs": float(np.max(np.abs(hpeq_ir))),
        "impulse_peak_delay_ms": float(np.argmax(np.abs(hpeq_ir)) / FS * 1000.0),
        "residual_trend_std_db_120_8000": float(np.std(smooth_db[corr] + eq_db[corr])),
    }


def plot_filter(headphone: str, ear: str, hptf_ir: np.ndarray, fir: np.ndarray, sos: np.ndarray, target_db: np.ndarray) -> None:
    freqs, H, smooth_db = measured_response(hptf_ir)
    H_eq = np.fft.rfft(fir, n=NFFT)
    corr = (freqs >= CORR_LO_HZ) & (freqs <= CORR_HI_HZ)
    loud = (freqs >= LOUDNESS_LO_HZ) & (freqs <= LOUDNESS_HI_HZ)

    h_db = 20.0 * np.log10(np.abs(H) + 1e-12)
    h_db -= np.mean(h_db[loud])
    eq_db = 20.0 * np.log10(np.abs(H_eq) + 1e-12)
    iir_db = sos_response_db(sos, freqs)
    corrected_db = 20.0 * np.log10(np.abs(H * H_eq) + 1e-12)
    corrected_db -= np.mean(corrected_db[loud])

    fig, (ax_t, ax_f) = plt.subplots(1, 2, figsize=(12, 4))
    ax_t.plot(np.arange(len(fir)) / FS * 1000.0, fir)
    ax_t.set_title(f"{headphone} {ear} - HpEQ filter (impulse response)")
    ax_t.set_xlabel("Time (ms)")
    ax_t.set_ylabel("Amplitude")

    ax_f.semilogx(freqs, h_db, label="measured HpTF", alpha=0.25)
    ax_f.semilogx(freqs, smooth_db, label="1.25-oct trend", alpha=0.75)
    ax_f.semilogx(freqs, target_db, label="limited target", alpha=0.75)
    ax_f.semilogx(freqs, iir_db, label="biquad response", alpha=0.85)
    ax_f.semilogx(freqs, eq_db, label="rendered FIR", alpha=0.70)
    ax_f.semilogx(freqs, corrected_db, label="corrected residual", color="black", linewidth=1.8)
    ax_f.axvspan(CORR_LO_HZ, CORR_HI_HZ, color="grey", alpha=0.08)
    ax_f.set_xlim(20, 20000)
    ax_f.set_ylim(-24, 24)
    ax_f.set_title("Broad minimum-phase biquad HpEQ")
    ax_f.set_xlabel("Frequency (Hz)")
    ax_f.set_ylabel("Magnitude (dB)")
    ax_f.legend(fontsize=7)
    fig.tight_layout()

    out = PLOTS_DIR / headphone / f"{headphone}_Stage14_MinPhaseBiquad_HpEQ_{ear}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str) -> list[dict[str, object]]:
    per_ear: dict[str, dict[str, object]] = {}
    for ear in ("Left", "Right"):
        hptf_path = STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
        hptf_ir = load_wav(hptf_path)
        freqs, _, smooth_db = measured_response(hptf_ir)
        gains, target_db = fit_band_gains(freqs, smooth_db)
        fir, sos = render_biquad_fir(gains)
        per_ear[ear] = {
            "hptf_ir": hptf_ir,
            "gains": gains,
            "target_db": target_db,
            "fir": fir,
            "sos": sos,
        }

    pair_gain, pair_metrics = runtime_pair_calibration(
        per_ear["Left"]["fir"], per_ear["Right"]["fir"]
    )

    rows = []
    for ear in ("Left", "Right"):
        fir = (per_ear[ear]["fir"] * pair_gain).astype(np.float32)
        out_dir = OUTPUT_DIR / headphone
        out_dir.mkdir(parents=True, exist_ok=True)
        wav_path = out_dir / f"{headphone}_Stage14_MinPhaseBiquad_HpEQ_{ear}.wav"
        sf.write(wav_path, fir, FS, subtype="FLOAT")

        plot_filter(
            headphone,
            ear,
            per_ear[ear]["hptf_ir"],
            fir,
            per_ear[ear]["sos"],
            per_ear[ear]["target_db"],
        )

        row = {
            "headphone": headphone,
            "ear": ear,
            "wav": str(wav_path),
        }
        for band, gain in zip(BANDS, per_ear[ear]["gains"]):
            row[f"gain_{band['name']}_db"] = float(gain)
        row.update(metrics_for(per_ear[ear]["hptf_ir"], fir, per_ear[ear]["sos"], per_ear[ear]["target_db"]))
        row.update(pair_metrics)
        rows.append(row)
    return rows


def write_reports(rows: list[dict[str, object]]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage14_minphase_biquad_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_path = REPORTS_DIR / "stage14_minphase_biquad_summary.md"
    grouped = {hp: [r for r in rows if r["headphone"] == hp] for hp in HEADPHONES}
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 14 Minimum-Phase Biquad HpEQ Summary\n\n")
        f.write("Fresh isolated design: 4 broad biquad bands, +/-3 dB max per band, ")
        f.write("45% correction depth, 256-sample rendered impulse for BinSim.\n\n")
        f.write("| headphone | max FIR gain dB | min FIR gain dB | max residual dB | peak delay ms | runtime gain dB | worst peak |\n")
        f.write("|---|---:|---:|---:|---:|---:|---:|\n")
        for hp, hp_rows in grouped.items():
            f.write(
                f"| {hp} | "
                f"{max(r['fir_max_gain_db_120_8000'] for r in hp_rows):.2f} | "
                f"{min(r['fir_min_gain_db_120_8000'] for r in hp_rows):.2f} | "
                f"{max(r['corrected_max_abs_db_120_8000'] for r in hp_rows):.2f} | "
                f"{max(r['impulse_peak_delay_ms'] for r in hp_rows):.2f} | "
                f"{hp_rows[0]['runtime_total_gain_db']:.2f} | "
                f"{hp_rows[0]['runtime_worst_after_peak']:.3f} |\n"
            )
        f.write("\nInterpretation: this is a conservative tone-control condition, not an inverse filter. ")
        f.write("If runtime speech is still implausible, the failure is strong evidence against active HpEQ in this path.\n")


def main() -> None:
    rows: list[dict[str, object]] = []
    for headphone in HEADPHONES:
        rows.extend(process_headphone(headphone))
    write_reports(rows)
    print(f"Stage 14 generated {len(rows)} filters")
    print(f"Reports: {REPORTS_DIR}")


if __name__ == "__main__":
    main()
