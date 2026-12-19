"""Stage 5 of the HpTF -> HpEQ pipeline: average reseats into one Final_HpTF per ear.

WHERE THIS FITS
---------------
Stage 3 gave one impulse response per (headphone, reseat, driver, mic-channel). Stage 4
checked that those reseats broadly agree with each other and flagged anything suspicious
(clipping, an outlier reseat, high-frequency notches from one particular seating). This
stage combines the reseats into a single "best estimate" per ear: Final_HpTF_Left and
Final_HpTF_Right. This is the file Stage 6 (Kirkeby-Nelson regularized inverse) will
actually invert to build the HpEQ filter - not any individual reseat.

Only the IPSILATERAL responses are averaged here (left driver -> left mic, right driver
-> right mic). The contralateral (crosstalk) responses measured in Stage 3 are diagnostic
only: conventional headphone EQ design assumes each ear channel is driven and corrected
independently, because - unlike loudspeakers - a headphone driver's leakage into the
opposite ear is small and not something a stereo EQ filter is designed to cancel anyway.

WHY TIME-DOMAIN AVERAGING IS VALID HERE (and not just "simple/lazy")
---------------------------------------------------------------------
Averaging waveforms directly only produces a meaningful result if the waveforms are
time-aligned - otherwise the peaks partially cancel instead of reinforcing (this is
exactly the failure mode already seen and avoided in the transparency-experiment raw
data, see SESSION_SUMMARY_2026-07-01_UPDATED_2026-07-05.md: "averaging raw waveforms directly made this
WORSE"). That failure happened there because the transparency recordings were never
reliably time-aligned in the first place (the unresolved WDM-KS sync issue). Here, that
problem does not apply: every Stage 3 output IR was already re-centred on its own
individually-detected peak sample (see PRE_PEAK_S in stage3_deconvolution/deconvolve_hptf.py),
so every reseat's impulse response starts at the same relative sample index. Averaging
these aligned waveforms directly is equivalent to complex (phase-preserving) averaging in
the frequency domain, and is the standard way multiple sweep measurements of the same
headphone are combined (Møller-style HpTF averaging).

USAGE
-----
Run directly to average every headphone already processed by Stage 3:

    python average_reseats.py
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# shared measurement facts + helpers (FS, headphone list, ear/driver map, load_wav,
# magnitude_spectrum_db)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

FS = core.FS

# Cross-stage locations come from core; only this stage's own output/plots folders are local.
STAGE3_OUTPUT_DIR = core.STAGE3_OUTPUT_DIR
OUTPUT_DIR = core.STAGE5_OUTPUT_DIR
PLOTS_DIR = Path(__file__).resolve().parent / "plots"


def average_ear(headphone: str, ear: str) -> np.ndarray:
    """Average every reseat's ipsilateral impulse response for one ear into one waveform.

    All input IRs are already the same length and already peak-aligned by Stage 3 (see
    module docstring), so a plain sample-by-sample mean is the correct operation - no
    additional re-alignment step is needed here.
    """
    driver_label = core.EAR_TO_DRIVER[ear]
    ir_dir = STAGE3_OUTPUT_DIR / headphone
    ir_paths = sorted(ir_dir.glob(f"{headphone}_reseat*_{driver_label}_ipsi_IR.wav"))
    if not ir_paths:
        raise FileNotFoundError(f"No Stage 3 IR outputs found for {headphone} {driver_label}")

    irs = []
    for ir_path in ir_paths:
        ir, _ = core.load_wav(ir_path)
        irs.append(ir)

    return np.mean(np.stack(irs), axis=0)


def plot_averaging_result(headphone: str, ear: str, individual_irs: list, averaged_ir: np.ndarray,
                           save_path: Path) -> None:
    """Overlay each reseat's frequency response (thin) against the final average (bold).

    This is the Stage 5 validation check: the bold averaged curve should sit roughly in
    the middle of the individual reseat curves, and should look smoother than any single
    reseat (that smoothing-out of one-off idiosyncrasies, like the Ultrasone_SLogic3
    high-frequency notch found in Stage 4, is the actual point of averaging).
    """
    fig, ax = plt.subplots(figsize=(7, 4))
    for i, ir in enumerate(individual_irs, start=1):
        freqs = np.fft.rfftfreq(len(ir), d=1 / FS)
        ax.semilogx(freqs, core.magnitude_spectrum_db(ir), alpha=0.4, linewidth=1, label=f"reseat {i}")

    freqs = np.fft.rfftfreq(len(averaged_ir), d=1 / FS)
    ax.semilogx(freqs, core.magnitude_spectrum_db(averaged_ir), color="black", linewidth=2, label="Final (averaged)")

    ax.set_xlim(20, 20000)
    ax.set_title(f"{headphone} - {ear} ear - reseat average")
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("Magnitude (dB)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str) -> None:
    """Average both ears for one headphone, saving Final_HpTF_{Left,Right}.wav and a plot."""
    for ear in ("Left", "Right"):
        driver_label = core.EAR_TO_DRIVER[ear]
        ir_dir = STAGE3_OUTPUT_DIR / headphone
        ir_paths = sorted(ir_dir.glob(f"{headphone}_reseat*_{driver_label}_ipsi_IR.wav"))
        individual_irs = [core.load_wav(p)[0] for p in ir_paths]

        averaged_ir = average_ear(headphone, ear)

        out_path = OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(out_path, averaged_ir.astype(np.float32), FS, subtype="FLOAT")

        plot_path = PLOTS_DIR / headphone / f"{headphone}_Final_HpTF_{ear}_averaging.png"
        plot_averaging_result(headphone, ear, individual_irs, averaged_ir, plot_path)


if __name__ == "__main__":
    for headphone in core.ALL_HEADPHONES:
        print(f"Averaging {headphone} ...")
        process_headphone(headphone)

    print(f"\nFinal_HpTF wav files saved under: {OUTPUT_DIR}")
    print(f"Averaging validation plots saved under: {PLOTS_DIR}")
