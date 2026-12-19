"""Stage 4 of the HpTF -> HpEQ pipeline: quality-check the Stage 3 impulse responses.

WHERE THIS FITS
---------------
Stage 3 already does a basic per-recording sanity check (SNR, decay). Stage 4 asks a
different question that Stage 3 cannot answer on its own: is this headphone's measurement
GOOD ENOUGH, AS A SET, to average and build an EQ filter from? Three checks:

1. Clipping in the raw recording. A clipped microphone signal is not a linear measurement
   of the headphone anymore - it is distorted, and deconvolving it produces a wrong
   impulse response that LOOKS plausible but encodes the wrong transfer function. This
   must be checked on the RAW recording, before deconvolution, because clipping is a
   time-domain amplitude problem invisible in a frequency-domain plot of the final IR.

2. Reseat-to-reseat consistency. Each headphone was worn, removed, and re-worn 3 (or 6,
   for AKG_K1000) times specifically so a bad single seating (headphone sitting crooked,
   cushion not sealed) can be caught by comparing it against the others, rather than
   silently averaged in as if it were normal. If one reseat's spectrum disagrees with the
   rest by more than a few dB across most of the band, that reseat is suspect.

3. Frequency response smoothness. A real headphone frequency response has broad peaks and
   dips (driver resonances, ear-canal coupling) but should not have single-bin spikes many
   dB taller than their neighbours - that pattern usually means numerical noise in the
   deconvolution division, not real acoustics.

USAGE
-----
Run directly to quality-check every headphone already processed by Stage 3:

    python quality_check.py
"""

import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# shared measurement facts + helpers (FS, headphone list, load_wav, magnitude_spectrum_db)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

FS = core.FS

# --- Stage-4-specific thresholds: these are quality-judgement decisions belonging to this
# check alone, not facts the whole pipeline shares, so they stay here rather than in core. ---
CLIPPING_THRESHOLD = 0.99  # a sample this close to +/-1.0 full scale is treated as clipped

# How far (in dB) one reseat's spectrum is allowed to differ from the average of all
# reseats, averaged across the audible band, before it gets flagged as an outlier. This is
# a coarse screen, not a hard rejection rule - a flagged reseat should be looked at, not
# automatically discarded.
RESEAT_CONSISTENCY_THRESHOLD_DB = 6.0

# A single frequency bin standing out from its local neighbourhood by more than this many
# dB is flagged as a possible numerical-noise spike rather than genuine acoustic detail.
SPIKE_THRESHOLD_DB = 15.0
SMOOTHING_WINDOW_BINS = 21  # must be odd; used for the moving-average baseline

# Cross-stage locations come from core; only this stage's own plots folder is local.
RAW_HPTF_DIR = core.RAW_HPTF_DIR
STAGE3_OUTPUT_DIR = core.STAGE3_OUTPUT_DIR
PLOTS_DIR = Path(__file__).resolve().parent / "plots"


def check_clipping(headphone: str) -> list:
    """Scan every raw recording for this headphone and report any sample near full scale.

    This reads the ORIGINAL raw recordings (not the Stage 3 IR outputs), because clipping
    is a property of the raw microphone signal, not of the deconvolved result.
    """
    raw_dir = RAW_HPTF_DIR / headphone / "raw"
    clipping_reports = []
    for wav_path in sorted(raw_dir.glob("reseat*_*driver_rec.wav")):
        recording, _ = core.load_wav(wav_path)
        max_abs = float(np.max(np.abs(recording)))
        if max_abs >= CLIPPING_THRESHOLD:
            clipping_reports.append({"file": wav_path.name, "max_abs": round(max_abs, 4)})
    return clipping_reports


def check_reseat_consistency(headphone: str, driver_label: str, side: str = "ipsi") -> dict:
    """Compare every reseat's frequency response for one driver/side against their mean.

    Returns the per-reseat mean absolute deviation (dB, averaged over frequency) from the
    across-reseat average spectrum, so a human can see at a glance which reseat (if any)
    disagreed with the others most.
    """
    ir_dir = STAGE3_OUTPUT_DIR / headphone
    ir_paths = sorted(ir_dir.glob(f"{headphone}_reseat*_{driver_label}_{side}_IR.wav"))
    if not ir_paths:
        raise FileNotFoundError(f"No Stage 3 IR outputs found for {headphone} {driver_label} {side}")

    spectra = []
    for ir_path in ir_paths:
        ir, _ = core.load_wav(ir_path)
        spectra.append(core.magnitude_spectrum_db(ir))

    spectra = np.array(spectra)  # shape: (n_reseats, n_freq_bins)
    mean_spectrum = np.mean(spectra, axis=0)

    per_reseat_deviation = {}
    for ir_path, spectrum in zip(ir_paths, spectra):
        mean_abs_deviation_db = float(np.mean(np.abs(spectrum - mean_spectrum)))
        per_reseat_deviation[ir_path.stem] = round(mean_abs_deviation_db, 2)

    return per_reseat_deviation


def check_frequency_smoothness(ir: np.ndarray) -> int:
    """Count frequency bins that spike far above their local smoothed neighbourhood.

    Uses a simple centred moving average as the "expected smooth" baseline; any bin whose
    magnitude exceeds that baseline by more than SPIKE_THRESHOLD_DB is counted as a spike.
    This is a coarse screen for numerical artifacts, not a precise peak detector.
    """
    spectrum_db = core.magnitude_spectrum_db(ir)
    kernel = np.ones(SMOOTHING_WINDOW_BINS) / SMOOTHING_WINDOW_BINS
    smoothed = np.convolve(spectrum_db, kernel, mode="same")
    residual = spectrum_db - smoothed
    return int(np.sum(residual > SPIKE_THRESHOLD_DB))


def plot_reseat_overlay(headphone: str, driver_label: str, side: str, save_path: Path) -> None:
    """Overlay every reseat's frequency response for one driver/side on a single plot.

    This is the fastest way for a human to visually confirm "the reseats agree with each
    other" - if one curve visibly diverges from the others, that is the same reseat the
    numeric consistency check should have flagged.
    """
    ir_dir = STAGE3_OUTPUT_DIR / headphone
    ir_paths = sorted(ir_dir.glob(f"{headphone}_reseat*_{driver_label}_{side}_IR.wav"))

    fig, ax = plt.subplots(figsize=(7, 4))
    for ir_path in ir_paths:
        ir, _ = core.load_wav(ir_path)
        spectrum_db = core.magnitude_spectrum_db(ir)
        freqs = np.fft.rfftfreq(len(ir), d=1 / FS)
        ax.semilogx(freqs, spectrum_db, label=ir_path.stem.split("_reseat")[1].split("_")[0], alpha=0.8)

    ax.set_xlim(20, 20000)
    ax.set_title(f"{headphone} {driver_label} {side} - reseat overlay")
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Magnitude (dB)")
    ax.legend(title="reseat")
    fig.tight_layout()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str) -> dict:
    """Run all Stage 4 checks for one headphone and return a summary dict."""
    clipping = check_clipping(headphone)

    consistency = {}
    spike_counts = {}
    for driver_label in ("leftdriver", "rightdriver"):
        consistency[driver_label] = check_reseat_consistency(headphone, driver_label, "ipsi")

        plot_path = PLOTS_DIR / headphone / f"{headphone}_{driver_label}_ipsi_reseat_overlay.png"
        plot_reseat_overlay(headphone, driver_label, "ipsi", plot_path)

        ir_dir = STAGE3_OUTPUT_DIR / headphone
        for ir_path in sorted(ir_dir.glob(f"{headphone}_reseat*_{driver_label}_ipsi_IR.wav")):
            ir, _ = core.load_wav(ir_path)
            spike_counts[ir_path.stem] = check_frequency_smoothness(ir)

    return {"headphone": headphone, "clipping": clipping, "consistency": consistency, "spike_counts": spike_counts}


def print_summary(results: list) -> None:
    """Print a human-readable report: clipping issues, outlier reseats, spike counts."""
    for result in results:
        print(f"\n{result['headphone']}:")

        if result["clipping"]:
            print(f"  CLIPPING DETECTED: {result['clipping']}")
        else:
            print("  No clipping detected in any raw recording.")

        for driver_label, per_reseat in result["consistency"].items():
            flagged = {k: v for k, v in per_reseat.items() if v > RESEAT_CONSISTENCY_THRESHOLD_DB}
            print(f"  {driver_label} reseat consistency (mean |dB| deviation from average): {per_reseat}")
            if flagged:
                print(f"    -> OUTLIER RESEAT(S) (> {RESEAT_CONSISTENCY_THRESHOLD_DB} dB): {flagged}")

        spikes_found = {k: v for k, v in result["spike_counts"].items() if v > 0}
        if spikes_found:
            print(f"  Frequency spikes detected (possible numerical artifacts): {spikes_found}")
        else:
            print("  No frequency-response spikes detected.")


if __name__ == "__main__":
    all_results = [process_headphone(hp) for hp in core.ALL_HEADPHONES]
    print_summary(all_results)
    print(f"\nReseat overlay plots saved under: {PLOTS_DIR}")
