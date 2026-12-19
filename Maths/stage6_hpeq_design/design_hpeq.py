"""Stage 6 of the HpTF -> HpEQ pipeline: design the equalization filter per headphone/ear.

WHERE THIS FITS
---------------
Stage 5 gave one measured transfer function per ear, Final_HpTF_Left/Right - the colour the
headphone imposes on anything played through it, measured on the dummy head. Stage 6 designs
the filter that cancels that colour: the headphone-EQ (HpEQ) filter. When the AAR renderer
convolves its room signal with this filter before sending it to the headphone, the
headphone's own peaks and dips are flattened, so a listener judging reverberation-time
mismatch reacts to the room, not to the headphone.

WHY A PLAIN INVERSE (1/H) IS THE WRONG TOOL, AND WHAT WE DO INSTEAD
-------------------------------------------------------------------
The obvious idea - "just divide by H" - fails badly on real headphones. A measured HpTF has
deep, narrow notches (the Stage 4 plots showed one near 15 kHz on Ultrasone_SLogic3, from
ear-cup coupling). Where H is nearly zero, 1/H explodes toward infinity, so a naive inverse
would demand enormous boosts at exactly the frequencies where the measurement is least
reliable. That amplifies noise, can overload the headphone, and "corrects" a notch that was
partly a measurement artefact anyway.

The Kirkeby-Nelson / Tikhonov regularized inverse fixes this by adding a small term beta in
the denominator:

    HpEQ(f) = conj(H(f)) / ( |H(f)|^2 + beta(f) )

When |H| is large (a peak we can trust), beta is negligible and this behaves like the true
inverse 1/H, correctly pulling the peak down. When |H| is tiny (a notch), the beta term
dominates and the response rolls off toward zero instead of exploding - so the filter simply
declines to chase an un-invertible null. The maximum boost the filter can ever apply is
1 / (2*sqrt(beta)), which is why beta is set from an intuitive "maximum boost in dB" knob.

beta is also made frequency-dependent: small inside the trustworthy audio band (20 Hz-20 kHz,
which is also the sweep's own measured range - outside it there is no real data to invert)
and large outside, so the filter never tries to boost inaudible sub-/ultrasonic regions.

FILTER LENGTH AND LATENCY (a real trade-off, documented not hidden)
-------------------------------------------------------------------
The designed filter is linear-phase and centred, which adds a bulk delay of FILTER_LENGTH/2
samples when convolved in the renderer. That latency matters here because the AAR demo is
head-tracked in real time. FILTER_LENGTH = 1024 gives ~10.7 ms of added delay, a deliberate
compromise: long enough for ample frequency resolution (~47 Hz/bin), short enough to keep the
added latency modest. Because the regularization already keeps the correction smooth (it does
not invert the sharp notches), a short filter captures it well. If the latency budget ever
needs to shrink further, the standard refinement is a minimum-phase version of this same
filter (near-zero bulk delay) - noted here as the next step, not done now to keep the method
simple and easy to reason about.

USAGE
-----
    python design_hpeq.py
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# shared measurement facts + helpers (FS, headphone list, ear map, load_wav, magnitude_spectrum_db)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

FS = core.FS

# --- Stage-6-specific design parameters (decisions belonging to the EQ design alone). ---
NFFT = 8192              # FFT size for the design; fine frequency resolution before windowing
FILTER_LENGTH = 1024    # taps in the final filter; see "FILTER LENGTH AND LATENCY" above
SEG_LEN = 4096          # samples of the measured HpTF kept for design (isolates the response
                        # from its long, mostly-noise decay tail before inverting)
F_LO = 20.0             # lower edge of the trustworthy/correction band (Hz) = sweep low limit
F_HI = 20000.0          # upper edge (Hz) = sweep high limit
MAX_BOOST_DB = 18.0     # cap on how much the filter may ever boost; sets in-band beta
BETA_OUT = 1.0          # large out-of-band regularization -> no sub-/ultrasonic boosting

STAGE5_OUTPUT_DIR = core.STAGE5_OUTPUT_DIR
OUTPUT_DIR = core.STAGE6_OUTPUT_DIR
PLOTS_DIR = Path(__file__).resolve().parent / "plots"


def band_weight(freqs: np.ndarray) -> np.ndarray:
    """Return 1 inside the correction band, 0 outside, with a smooth half-octave taper.

    A hard on/off edge in the regularization would ring in the time domain; tapering the
    band edges over a half-octave (a cosine ramp) keeps the resulting filter well-behaved.
    """
    lo1, lo2 = F_LO / np.sqrt(2), F_LO          # lower transition: lo1 (w=0) -> lo2 (w=1)
    hi1, hi2 = F_HI, F_HI * np.sqrt(2)          # upper transition: hi1 (w=1) -> hi2 (w=0)

    w = np.ones_like(freqs)
    w[freqs < lo1] = 0.0
    w[freqs > hi2] = 0.0

    lo_ramp = (freqs >= lo1) & (freqs < lo2)
    w[lo_ramp] = 0.5 * (1 - np.cos(np.pi * (freqs[lo_ramp] - lo1) / (lo2 - lo1)))

    hi_ramp = (freqs > hi1) & (freqs <= hi2)
    w[hi_ramp] = 0.5 * (1 + np.cos(np.pi * (freqs[hi_ramp] - hi1) / (hi2 - hi1)))
    return w


def regularization_profile(freqs: np.ndarray) -> np.ndarray:
    """Build beta(f): small in-band (allowing correction up to MAX_BOOST_DB), large outside.

    In-band beta is derived from the maximum-boost cap: the filter's peak gain is
    1/(2*sqrt(beta)), so beta_in = (1 / (2 * 10^(MAX_BOOST_DB/20)))^2 makes that peak exactly
    MAX_BOOST_DB. Out of band, beta rises to BETA_OUT so the inverse rolls off to near zero.
    """
    beta_in = (1.0 / (2.0 * 10 ** (MAX_BOOST_DB / 20.0))) ** 2
    w = band_weight(freqs)
    return BETA_OUT + (beta_in - BETA_OUT) * w


def measured_response(hptf_ir: np.ndarray) -> tuple:
    """Return (freqs, band_mask, H): the isolated, normalised HpTF spectrum used everywhere.

    Two things happen before the FFT. First, the headphone response is isolated: the long
    Final_HpTF file is mostly silence/noise after the first few ms, so we keep only a
    SEG_LEN window starting just before the measured peak and fade its tail to zero. Feeding
    the whole noisy tail into the inverse would let measurement noise, not the headphone,
    shape the filter. Second, the spectrum is normalised to unit in-band RMS magnitude, so
    the EQ corrects the response *shape* without adding broadband gain (0 dB average in band),
    which also makes beta / MAX_BOOST_DB meaningful as absolute numbers.

    Defined once and shared by both design and plotting so the two can never disagree about
    what "the measured response" is.
    """
    peak = int(np.argmax(np.abs(hptf_ir)))
    start = max(0, peak - int(0.001 * FS))          # keep 1 ms before the peak
    seg = hptf_ir[start:start + SEG_LEN].astype(float).copy()

    fade = len(seg) // 2                             # fade the tail (not the onset) to zero
    seg[-fade:] *= 0.5 * (1 + np.cos(np.pi * np.arange(fade) / fade))

    freqs = np.fft.rfftfreq(NFFT, d=1 / FS)
    band = (freqs >= F_LO) & (freqs <= F_HI)
    H = np.fft.rfft(seg, n=NFFT)
    H = H / np.sqrt(np.mean(np.abs(H[band]) ** 2))
    return freqs, band, H


def design_hpeq(hptf_ir: np.ndarray) -> np.ndarray:
    """Design one HpEQ filter from one measured Final_HpTF impulse response.

    Steps: get the isolated normalised spectrum, apply the regularized inverse, return to
    time, centre on the filter's own peak (its delay is not known in advance, so we find it
    rather than assume it), window to FILTER_LENGTH taps, and rescale so the corrected
    in-band level is exactly 0 dB (turning the EQ on must not change loudness).
    """
    freqs, band, H = measured_response(hptf_ir)

    beta = regularization_profile(freqs)
    H_inv = np.conj(H) / (np.abs(H) ** 2 + beta)

    # back to time domain, then centre on the filter's actual peak. The inverse of a
    # delayed response is time-advanced and wraps around the FFT block, so its peak is NOT
    # at a fixed location - find it and roll it to the middle before windowing.
    ir_full = np.fft.irfft(H_inv, n=NFFT)
    peak = int(np.argmax(np.abs(ir_full)))
    ir_centered = np.roll(ir_full, NFFT // 2 - peak)
    mid, half = NFFT // 2, FILTER_LENGTH // 2
    ir = ir_centered[mid - half: mid + half] * np.hanning(FILTER_LENGTH)

    corrected = H * np.fft.rfft(ir, n=NFFT)
    ir = ir / np.sqrt(np.mean(np.abs(corrected[band]) ** 2))
    return ir


def plot_validation(hptf_ir: np.ndarray, hpeq_ir: np.ndarray, title: str, save_path: Path) -> None:
    """Save the Stage 6 money plot: measured HpTF, the EQ filter, and the corrected result.

    The corrected curve (measured * EQ) should be flat near 0 dB across the correction band
    and roll off smoothly outside it - that flatness is the whole objective of the stage. The
    time-domain panel confirms the filter is a sensible, compact, centred impulse.
    """
    freqs, _, H = measured_response(hptf_ir)
    H_eq = np.fft.rfft(hpeq_ir, n=NFFT)
    corrected = H * H_eq

    to_db = lambda x: 20 * np.log10(np.abs(x) + 1e-12)

    fig, (ax_t, ax_f) = plt.subplots(1, 2, figsize=(12, 4))

    t_ms = np.arange(len(hpeq_ir)) / FS * 1000
    ax_t.plot(t_ms, hpeq_ir)
    ax_t.set_title(f"{title} - HpEQ filter (impulse response)")
    ax_t.set_xlabel("Time (ms)")
    ax_t.set_ylabel("Amplitude")

    ax_f.semilogx(freqs, to_db(H), label="measured HpTF", alpha=0.7)
    ax_f.semilogx(freqs, to_db(H_eq), label="HpEQ filter", alpha=0.7)
    ax_f.semilogx(freqs, to_db(corrected), label="corrected (should be flat)", color="black", linewidth=2)
    ax_f.axvspan(F_LO, F_HI, color="grey", alpha=0.08)
    ax_f.set_xlim(20, 20000)
    ax_f.set_ylim(-30, 30)
    ax_f.set_title(f"{title} - magnitude")
    ax_f.set_xlabel("Frequency (Hz)")
    ax_f.set_ylabel("Magnitude (dB)")
    ax_f.legend(fontsize=8)

    fig.tight_layout()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str) -> None:
    """Design and save the HpEQ filter for both ears of one headphone, with a validation plot."""
    for ear in ("Left", "Right"):
        hptf_path = STAGE5_OUTPUT_DIR / headphone / f"{headphone}_Final_HpTF_{ear}.wav"
        hptf_ir, _ = core.load_wav(hptf_path)

        hpeq_ir = design_hpeq(hptf_ir)

        out_path = OUTPUT_DIR / headphone / f"{headphone}_HpEQ_{ear}.wav"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        sf.write(out_path, hpeq_ir.astype(np.float32), FS, subtype="FLOAT")

        plot_path = PLOTS_DIR / headphone / f"{headphone}_HpEQ_{ear}.png"
        plot_validation(hptf_ir, hpeq_ir, f"{headphone} {ear}", plot_path)


if __name__ == "__main__":
    for headphone in core.ALL_HEADPHONES:
        print(f"Designing HpEQ for {headphone} ...")
        process_headphone(headphone)

    print(f"\nHpEQ filters saved under: {OUTPUT_DIR}")
    print(f"Validation plots saved under: {PLOTS_DIR}")
