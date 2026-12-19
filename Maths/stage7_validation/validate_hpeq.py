"""Stage 7 of the HpTF -> HpEQ pipeline: validate the designed filters two ways.

WHERE THIS FITS
---------------
Stage 6 produced an HpEQ filter per headphone/ear and a plot showing the corrected response
looks flat. Stage 7 asks two harder questions that a single plot cannot answer on its own.

PART A - does the correction actually meet a numeric target, for every headphone?
Eyeballing 14 plots is not an acceptance test. Here we measure the flatness of the corrected
response as a single number per filter: the standard deviation (in dB) of the corrected
magnitude across the mid-band where full correction is expected. A well-designed filter
should leave only a small residual ripple. We report the mid-band (100 Hz-8 kHz) deliberately:
the deep low end and the extreme top are intentionally NOT flattened (the MAX_BOOST_DB cap
declines to chase the LF rolloff, and high-frequency notches are left alone by design), so
including those edges would penalise the filter for doing the right thing.

PART B - does our result agree with an independent published reference?
This is the real external check. The Zenodo dataset we took the room BRIRs from also ships a
separately measured HpEQ for the AKG K1000 (hpir = their measured headphone response, hpirEQ
= their designed EQ filter, 6 reseats). AKG_K1000 is one of our 7 headphones, so we can
overlay our independently measured-and-designed result against theirs. If the broad spectral
shape agrees - the same regions boosted, the same cut - that validates the entire pipeline
(measurement in Stages 3-5, design in Stage 6), because two separate labs, dummy heads, and
processing chains arrived at the same headphone correction.

IMPORTANT: agreement is expected only up to roughly 7-8 kHz. Above that, a headphone's
measured response depends heavily on the exact ear/cup coupling of the specific unit and
dummy head, so fine notch positions legitimately differ between their measurement and ours.
Divergence at the very top is not a pipeline failure; broad-shape agreement lower down is
what counts.

USAGE
-----
    python validate_hpeq.py
"""

import sys
from pathlib import Path

import numpy as np
import scipy.io as sio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# shared foundations, plus Stage 6 itself: Stage 7 must judge the design against the SAME
# definition of "measured response" that the design used, so it imports Stage 6 rather than
# re-deriving it (which could drift and make the validation meaningless).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "stage6_hpeq_design"))
import core
import design_hpeq as s6

FS = core.FS

# Mid-band over which we expect (and therefore measure) flatness. The edges outside this are
# intentionally uncorrected, see PART A above.
FLATNESS_LO = 100.0
FLATNESS_HI = 8000.0

# The one headphone we have an external published reference for.
REFERENCE_HEADPHONE = "AKG_K1000"
REFERENCE_DIR = core.HPEQ_FILTERS_DIR.parent.parent / "Ref - HPEQfilter_AKG_K1000" / "HPEQfilter"

PLOTS_DIR = Path(__file__).resolve().parent / "plots"


def corrected_flatness_db(hptf_ir: np.ndarray, hpeq_ir: np.ndarray) -> tuple:
    """Return (std_db, max_dev_db) of the corrected response over the flatness mid-band.

    Uses Stage 6's own measured_response so the measured spectrum here is identical to the
    one the filter was designed against. The corrected magnitude is measured relative to its
    own mid-band mean, so this reports ripple (shape error), not absolute level.
    """
    freqs, _, H = s6.measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=s6.NFFT)
    corrected_db = 20 * np.log10(np.abs(H * H_eq) + 1e-12)

    band = (freqs >= FLATNESS_LO) & (freqs <= FLATNESS_HI)
    inband = corrected_db[band]
    inband = inband - np.mean(inband)
    return float(np.std(inband)), float(np.max(np.abs(inband)))


def validate_flatness() -> None:
    """Part A: print a flatness acceptance table for all 7 headphones, both ears."""
    print(f"\nPart A - corrected-response flatness over {FLATNESS_LO:.0f}-{FLATNESS_HI:.0f} Hz")
    print(f"{'headphone':<22}{'ear':<7}{'std (dB)':<11}{'max dev (dB)'}")
    for headphone in core.ALL_HEADPHONES:
        for ear in ("Left", "Right"):
            hptf_ir, _ = core.load_wav(core.STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav")
            hpeq_ir, _ = core.load_wav(core.STAGE6_OUTPUT_DIR / headphone / f"{headphone}_HpEQ_{ear}.wav")
            std_db, max_db = corrected_flatness_db(hptf_ir, hpeq_ir)
            print(f"{headphone:<22}{ear:<7}{std_db:<11.2f}{max_db:.2f}")


def normalised_magnitude_db(ir: np.ndarray) -> tuple:
    """Return (freqs, magnitude_db) with the in-band mean removed, for shape comparison.

    Removing the in-band mean puts every curve at 0 dB average in the audio band, so curves
    from different sources (ours vs the reference, at different absolute levels and lengths)
    can be overlaid and compared by shape alone.
    """
    freqs = np.fft.rfftfreq(s6.NFFT, d=1 / FS)
    mag_db = 20 * np.log10(np.abs(np.fft.rfft(ir, n=s6.NFFT)) + 1e-12)
    band = (freqs >= s6.F_LO) & (freqs <= s6.F_HI)
    return freqs, mag_db - np.mean(mag_db[band])


def load_reference_average(prefix: str, channel: int) -> np.ndarray:
    """Average the 6 reseats of a reference variable (prefix = 'hpir' or 'hpirEQ') for one channel.

    Each reference .mat holds one array named like its file (hpir1.mat -> variable 'hpir').
    Averaging the 6 reseats matches what we did to our own data in Stage 5, so we compare
    like with like (a reseat-averaged reference against our reseat-averaged result).
    """
    reseats = []
    for i in range(1, 7):
        mat = sio.loadmat(REFERENCE_DIR / f"{prefix}{i}.mat")
        reseats.append(np.asarray(mat[prefix])[:, channel])
    length = min(len(r) for r in reseats)          # guard against off-by-one length differences
    return np.mean(np.stack([r[:length] for r in reseats]), axis=0)


def crosscheck_reference() -> None:
    """Part B: overlay our AKG_K1000 measurement and EQ against the Zenodo reference."""
    if not REFERENCE_DIR.exists():
        print(f"\nPart B skipped - reference folder not found at {REFERENCE_DIR}")
        return

    fig, (ax_meas, ax_eq) = plt.subplots(1, 2, figsize=(12, 4))

    for ch, ear in enumerate(("Left", "Right")):
        # measurement: our Final_HpTF vs their hpir (validates Stages 3-5)
        our_hptf, _ = core.load_wav(core.STAGE5_OUTPUT_DIR / REFERENCE_HEADPHONE / f"{REFERENCE_HEADPHONE}_Final_HpTF_{ear}.wav")
        freqs, our_meas_db = normalised_magnitude_db(our_hptf)
        _, ref_meas_db = normalised_magnitude_db(load_reference_average("hpir", ch))
        ax_meas.semilogx(freqs, our_meas_db, label=f"ours {ear}", alpha=0.8)
        ax_meas.semilogx(freqs, ref_meas_db, label=f"Zenodo {ear}", alpha=0.8, linestyle="--")

        # design: our HpEQ vs their hpirEQ (validates Stage 6)
        our_eq, _ = core.load_wav(core.STAGE6_OUTPUT_DIR / REFERENCE_HEADPHONE / f"{REFERENCE_HEADPHONE}_HpEQ_{ear}.wav")
        _, our_eq_db = normalised_magnitude_db(our_eq)
        _, ref_eq_db = normalised_magnitude_db(load_reference_average("hpirEQ", ch))
        ax_eq.semilogx(freqs, our_eq_db, label=f"ours {ear}", alpha=0.8)
        ax_eq.semilogx(freqs, ref_eq_db, label=f"Zenodo {ear}", alpha=0.8, linestyle="--")

    for ax, title in ((ax_meas, "measured HpTF: ours vs Zenodo"), (ax_eq, "HpEQ filter: ours vs Zenodo")):
        ax.axvspan(FLATNESS_LO, FLATNESS_HI, color="grey", alpha=0.08)
        ax.set_xlim(20, 20000)
        ax.set_ylim(-25, 25)
        ax.set_title(f"{REFERENCE_HEADPHONE} - {title}")
        ax.set_xlabel("Frequency (Hz)")
        ax.set_ylabel("Magnitude (dB, in-band mean removed)")
        ax.legend(fontsize=8)

    fig.tight_layout()
    save_path = PLOTS_DIR / f"{REFERENCE_HEADPHONE}_vs_zenodo_reference.png"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)
    print(f"\nPart B - cross-check plot saved: {save_path}")


if __name__ == "__main__":
    validate_flatness()
    crosscheck_reference()
