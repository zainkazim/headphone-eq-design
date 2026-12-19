"""Stage 12b multi-stimulus runtime-balanced HpEQ.

This variant preserves the Stage 12 spectral correction and balances it against
all demo stimuli, not speech only. It is meant for demo/runtime use where the
operator may switch between speech, sax, and drums.

Rules:
- left/right gains are chosen from the average RMS error across all stimuli;
- peak safety is chosen from the worst peak across all stimuli;
- every gain and per-stimulus result is reported.

Usage:
    python make_stage12b_multistim_balanced_hpeq.py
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
OUTPUT_DIR = STAGE_DIR / "output_stage12b_multistim_balanced"
REPORTS_DIR = STAGE_DIR / "reports"
PROJECT_ROOT = STAGE_DIR.parents[4]
SIGNALS_DIR = PROJECT_ROOT / "binsim_rs" / "signals"

STIMULI = {
    "speech": SIGNALS_DIR / "SherlockHolmesCUT48kHz_mono.wav",
    "sax": SIGNALS_DIR / "Sax48_mono.wav",
    "drums": SIGNALS_DIR / "drums.wav",
}

TARGET_PEAK = 0.80
MAX_CHANNEL_GAIN_DB = 6.0


def load_signal(path: Path) -> np.ndarray:
    signal, fs = sf.read(path)
    if fs != core.FS:
        raise ValueError(f"{path} sample rate {fs} does not match {core.FS}")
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


def stimulus_metrics(signals: dict[str, np.ndarray], h: np.ndarray) -> dict[str, dict[str, float]]:
    rows = {}
    for name, signal in signals.items():
        peak, rms = simulate(signal, h)
        identity_rms = float(np.sqrt(np.mean(signal ** 2)))
        rows[name] = {
            "peak": peak,
            "rms": rms,
            "rms_vs_identity_db": 20.0 * np.log10((rms + 1e-12) / (identity_rms + 1e-12)),
        }
    return rows


def process_headphone(headphone: str, signals: dict[str, np.ndarray]) -> list[dict[str, object]]:
    pair = load_stage12_pair(headphone)
    before = {ear: stimulus_metrics(signals, h) for ear, h in pair.items()}

    channel_gain_db = {}
    for ear in ("Left", "Right"):
        mean_error_db = float(np.mean([m["rms_vs_identity_db"] for m in before[ear].values()]))
        channel_gain_db[ear] = float(np.clip(-mean_error_db, -MAX_CHANNEL_GAIN_DB, MAX_CHANNEL_GAIN_DB))

    balanced = {
        ear: pair[ear] * (10.0 ** (channel_gain_db[ear] / 20.0))
        for ear in ("Left", "Right")
    }

    worst_peak = 0.0
    for h in balanced.values():
        for signal in signals.values():
            peak, _ = simulate(signal, h)
            worst_peak = max(worst_peak, peak)
    peak_limit_db = 0.0
    if worst_peak > TARGET_PEAK:
        peak_limit_db = 20.0 * np.log10(TARGET_PEAK / worst_peak)
        limiter = 10.0 ** (peak_limit_db / 20.0)
        balanced = {ear: h * limiter for ear, h in balanced.items()}

    out_dir = OUTPUT_DIR / headphone
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for ear, h in balanced.items():
        out_path = out_dir / f"{headphone}_Stage12b_MultiStimBalanced_HpEQ_{ear}.wav"
        sf.write(out_path, h.astype(np.float32), core.FS, subtype="FLOAT")
        after = stimulus_metrics(signals, h)
        for stim_name in STIMULI:
            before_row = before[ear][stim_name]
            after_row = after[stim_name]
            rows.append({
                "headphone": headphone,
                "ear": ear,
                "stimulus": stim_name,
                "stage12b_wav": str(out_path),
                "before_peak": before_row["peak"],
                "before_rms_vs_identity_db": before_row["rms_vs_identity_db"],
                "applied_channel_gain_db": channel_gain_db[ear],
                "pair_peak_limit_db": peak_limit_db,
                "total_applied_gain_db": channel_gain_db[ear] + peak_limit_db,
                "after_peak": after_row["peak"],
                "after_rms_vs_identity_db": after_row["rms_vs_identity_db"],
                "clip_after": after_row["peak"] >= 1.0,
            })
    return rows


def write_reports(rows: list[dict[str, object]]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = REPORTS_DIR / "stage12b_multistim_balanced_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)

    md_path = REPORTS_DIR / "stage12b_multistim_balanced_summary.md"
    with md_path.open("w", encoding="utf-8") as f:
        f.write("# Stage 12b Multi-Stimulus Balanced HpEQ Summary\n\n")
        f.write("Balanced against speech, sax, and drums. Stage 12 spectral shape is preserved.\n\n")
        f.write(f"Target worst-case peak: `{TARGET_PEAK:.2f}`\n\n")
        f.write("| headphone | worst after peak | worst abs RMS error dB | worst L-R error dB | clip |\n")
        f.write("|---|---:|---:|---:|---|\n")
        for headphone in core.ALL_HEADPHONES:
            hp_rows = [r for r in rows if r["headphone"] == headphone]
            worst_peak = max(float(r["after_peak"]) for r in hp_rows)
            worst_abs_rms = max(abs(float(r["after_rms_vs_identity_db"])) for r in hp_rows)
            worst_lr = 0.0
            for stim in STIMULI:
                left = [r for r in hp_rows if r["stimulus"] == stim and r["ear"] == "Left"][0]
                right = [r for r in hp_rows if r["stimulus"] == stim and r["ear"] == "Right"][0]
                worst_lr = max(
                    worst_lr,
                    abs(float(left["after_rms_vs_identity_db"]) - float(right["after_rms_vs_identity_db"])),
                )
            clip = any(str(r["clip_after"]) == "True" or r["clip_after"] is True for r in hp_rows)
            f.write(f"| {headphone} | {worst_peak:.3f} | {worst_abs_rms:.2f} | {worst_lr:.2f} | {clip} |\n")

        f.write("\n## Interpretation\n\n")
        f.write("- This variant is safer for demo use than speech-only balancing because it includes all selectable stimuli.\n")
        f.write("- It still is not a new spectral inverse; it is a runtime calibration layer over Stage 12.\n")
        f.write("- If this still sounds unstable, the remaining suspects are FIR delay, renderer HP switching, or the spectral target itself.\n")

    print(f"Wrote {csv_path}")
    print(f"Wrote {md_path}")


def main() -> None:
    signals = {name: load_signal(path) for name, path in STIMULI.items()}
    rows = []
    for headphone in core.ALL_HEADPHONES:
        print(f"Balancing multi-stim Stage 12b for {headphone} ...")
        rows.extend(process_headphone(headphone, signals))
    write_reports(rows)
    print(f"Stage 12b multi-stim filters saved under: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
