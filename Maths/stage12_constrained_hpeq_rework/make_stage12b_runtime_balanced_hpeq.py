"""Stage 12b: runtime-balanced constrained HpEQ.

Stage 12b does not redesign the spectral EQ curve. It starts from the Stage 12
constrained filters and applies a transparent runtime calibration layer:

- match left and right speech RMS to identity;
- preserve the Stage 12 spectral shape within each ear;
- apply pair-level peak safety after channel matching;
- write every gain decision to reports.

This is scalable across all seven measured headphones and keeps Stage 12 intact.

Usage:
    python make_stage12b_runtime_balanced_hpeq.py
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
STAGE12_OUTPUT_DIR = STAGE_DIR / "output"
OUTPUT_DIR = STAGE_DIR / "output_stage12b_runtime_balanced"
REPORTS_DIR = STAGE_DIR / "reports"
PROJECT_ROOT = STAGE_DIR.parents[4]
SPEECH_PATH = PROJECT_ROOT / "binsim_rs" / "signals" / "SherlockHolmesCUT48kHz_mono.wav"

TARGET_PEAK = 0.80
MAX_CHANNEL_GAIN_DB = 6.0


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


def load_stage12_pair(headphone: str) -> dict[str, np.ndarray]:
    pair = {}
    for ear in ("Left", "Right"):
        path = STAGE12_OUTPUT_DIR / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"
        data, fs = sf.read(path)
        if fs != core.FS:
            raise ValueError(f"{path} sample rate {fs} does not match {core.FS}")
        pair[ear] = np.asarray(data, dtype=np.float64)
    return pair


def process_headphone(headphone: str, signal: np.ndarray, identity_rms: float) -> list[dict[str, object]]:
    pair = load_stage12_pair(headphone)

    before = {}
    channel_gains = {}
    for ear, h in pair.items():
        peak, rms = simulate(signal, h)
        before[ear] = {"peak": peak, "rms": rms}
        raw_gain_db = 20.0 * np.log10((identity_rms + 1e-12) / (rms + 1e-12))
        gain_db = float(np.clip(raw_gain_db, -MAX_CHANNEL_GAIN_DB, MAX_CHANNEL_GAIN_DB))
        channel_gains[ear] = {"raw_gain_db": raw_gain_db, "gain_db": gain_db}

    balanced = {
        ear: pair[ear] * (10.0 ** (channel_gains[ear]["gain_db"] / 20.0))
        for ear in ("Left", "Right")
    }

    balanced_peaks = {ear: simulate(signal, h)[0] for ear, h in balanced.items()}
    peak_limit_db = 0.0
    max_peak = max(balanced_peaks.values())
    if max_peak > TARGET_PEAK:
        peak_limit_db = 20.0 * np.log10(TARGET_PEAK / max_peak)
        limiter = 10.0 ** (peak_limit_db / 20.0)
        balanced = {ear: h * limiter for ear, h in balanced.items()}

    out_dir = OUTPUT_DIR / headphone
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for ear, h in balanced.items():
        out_path = out_dir / f"{headphone}_Stage12b_RuntimeBalanced_HpEQ_{ear}.wav"
        sf.write(out_path, h.astype(np.float32), core.FS, subtype="FLOAT")

        after_peak, after_rms = simulate(signal, h)
        rows.append({
            "headphone": headphone,
            "ear": ear,
            "source_stage12_wav": str(STAGE12_OUTPUT_DIR / headphone / f"{headphone}_Stage12_Constrained_HpEQ_{ear}.wav"),
            "stage12b_wav": str(out_path),
            "before_peak": before[ear]["peak"],
            "before_rms_vs_identity_db": 20.0 * np.log10((before[ear]["rms"] + 1e-12) / (identity_rms + 1e-12)),
            "raw_channel_gain_db": channel_gains[ear]["raw_gain_db"],
            "applied_channel_gain_db": channel_gains[ear]["gain_db"],
            "pair_peak_limit_db": peak_limit_db,
            "total_applied_gain_db": channel_gains[ear]["gain_db"] + peak_limit_db,
            "after_peak": after_peak,
            "after_rms_vs_identity_db": 20.0 * np.log10((after_rms + 1e-12) / (identity_rms + 1e-12)),
            "after_filter_peak_abs": float(np.max(np.abs(h))),
            "clip_after": after_peak >= 1.0,
        })
    return rows


def write_reports(rows: list[dict[str, object]]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage12b_runtime_balanced_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    by_hp = {}
    for row in rows:
        by_hp.setdefault(row["headphone"], []).append(row)

    md_path = REPORTS_DIR / "stage12b_runtime_balanced_summary.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 12b Runtime-Balanced HpEQ Summary\n\n")
        f.write("Stage 12b starts from Stage 12 filters and applies runtime speech-based channel balance plus peak safety.\n\n")
        f.write(f"Target peak after balancing: `{TARGET_PEAK:.2f}`\n\n")
        f.write("| headphone | after L dB | after R dB | after L-R dB | peak L | peak R | limiter dB |\n")
        f.write("|---|---:|---:|---:|---:|---:|---:|\n")
        for headphone in core.ALL_HEADPHONES:
            hp_rows = {r["ear"]: r for r in by_hp[headphone]}
            left = hp_rows["Left"]
            right = hp_rows["Right"]
            l_db = float(left["after_rms_vs_identity_db"])
            r_db = float(right["after_rms_vs_identity_db"])
            f.write(
                f"| {headphone} | {l_db:.2f} | {r_db:.2f} | {l_db - r_db:.2f} | "
                f"{float(left['after_peak']):.3f} | {float(right['after_peak']):.3f} | "
                f"{float(left['pair_peak_limit_db']):.2f} |\n"
            )

        f.write("\n## Interpretation\n\n")
        f.write("- Stage 12b is not a new spectral inverse. It is a runtime playback calibration layer on Stage 12.\n")
        f.write("- It directly addresses loudness jumps, stereo imbalance, and peak overload on the actual demo speech stimulus.\n")
        f.write("- If Stage 12b still sounds unstable, the issue is less likely to be simple level/peak mismatch and more likely to involve FIR delay, renderer switching, or the remaining spectral target.\n")

    print(f"Wrote {csv_path}")
    print(f"Wrote {md_path}")


def main() -> None:
    signal = load_speech()
    identity_rms = float(np.sqrt(np.mean(signal ** 2)))
    rows = []
    for headphone in core.ALL_HEADPHONES:
        print(f"Balancing Stage 12b for {headphone} ...")
        rows.extend(process_headphone(headphone, signal, identity_rms))
    write_reports(rows)
    print(f"Stage 12b filters saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
