"""Simulate Stage 12 HpEQ on the runtime speech stimulus.

This does not model the full BinSim room convolution. It answers a narrower
preflight question: does a Stage 12 headphone filter create obvious peak, RMS,
or left/right level problems on the actual speech file used in the demo?

Usage:
    python simulate_stage12_runtime_signal.py
"""

import csv
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

STAGE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = STAGE_DIR / "output"
REPORTS_DIR = STAGE_DIR / "reports"
PROJECT_ROOT = STAGE_DIR.parents[4]
SPEECH_PATH = PROJECT_ROOT / "binsim_rs" / "signals" / "SherlockHolmesCUT48kHz_mono.wav"


def load_speech() -> np.ndarray:
    signal, fs = sf.read(SPEECH_PATH)
    if fs != core.FS:
        raise ValueError(f"{SPEECH_PATH} sample rate {fs} does not match {core.FS}")
    if signal.ndim > 1:
        signal = signal[:, 0]
    return signal.astype(np.float64)


def simulate(signal: np.ndarray, h: np.ndarray) -> tuple[float, float]:
    y = fftconvolve(signal, h.astype(np.float64), mode="same")
    return float(np.max(np.abs(y))), float(np.sqrt(np.mean(y ** 2)))


def main() -> None:
    signal = load_speech()
    identity_peak = float(np.max(np.abs(signal)))
    identity_rms = float(np.sqrt(np.mean(signal ** 2)))

    rows = []
    for headphone in core.ALL_HEADPHONES:
        values = {}
        for ear in ("Left", "Right"):
            h_path = OUTPUT_DIR / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"
            h, fs = sf.read(h_path)
            if fs != core.FS:
                raise ValueError(f"{h_path} sample rate {fs} does not match {core.FS}")
            peak, rms = simulate(signal, h)
            values[ear] = {
                "peak": peak,
                "rms": rms,
                "rms_vs_identity_db": 20.0 * np.log10((rms + 1e-12) / (identity_rms + 1e-12)),
                "filter_peak_abs": float(np.max(np.abs(h))),
            }

        row = {
            "headphone": headphone,
            "speech_identity_peak": identity_peak,
            "speech_identity_rms": identity_rms,
            "left_peak": values["Left"]["peak"],
            "right_peak": values["Right"]["peak"],
            "left_rms_vs_identity_db": values["Left"]["rms_vs_identity_db"],
            "right_rms_vs_identity_db": values["Right"]["rms_vs_identity_db"],
            "runtime_L_minus_R_db": (
                values["Left"]["rms_vs_identity_db"] - values["Right"]["rms_vs_identity_db"]
            ),
            "left_filter_peak_abs": values["Left"]["filter_peak_abs"],
            "right_filter_peak_abs": values["Right"]["filter_peak_abs"],
            "any_clip": values["Left"]["peak"] >= 1.0 or values["Right"]["peak"] >= 1.0,
        }
        rows.append(row)

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage12_runtime_speech_simulation.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_path = REPORTS_DIR / "stage12_runtime_speech_simulation.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 12 Runtime Speech Simulation\n\n")
        f.write("This checks Stage 12 filters on the demo speech signal before runtime listening.\n\n")
        f.write("| headphone | L rms vs identity dB | R rms vs identity dB | L-R dB | peak L | peak R | clip |\n")
        f.write("|---|---:|---:|---:|---:|---:|---|\n")
        for r in rows:
            f.write(
                f"| {r['headphone']} | "
                f"{r['left_rms_vs_identity_db']:.2f} | "
                f"{r['right_rms_vs_identity_db']:.2f} | "
                f"{r['runtime_L_minus_R_db']:.2f} | "
                f"{r['left_peak']:.3f} | "
                f"{r['right_peak']:.3f} | "
                f"{r['any_clip']} |\n"
            )
        f.write("\n## Note\n\n")
        f.write("This is not a perceptual model and does not include room BRIR convolution. It is a practical guard for peak and stereo-level problems.\n")

    print(f"Wrote {csv_path}")
    print(f"Wrote {md_path}")


if __name__ == "__main__":
    main()
