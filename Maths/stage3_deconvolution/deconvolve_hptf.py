"""Stage 3 of the HpTF -> HpEQ pipeline: deconvolve raw sweep recordings into impulse responses.

WHERE THIS FITS IN THE THESIS PROJECT
--------------------------------------
The AAR (Augmented Acoustic Reality) experiment compares a "correct" reverberation-time
condition (matching the physical Seminar Room) against "wrong" RT conditions, rendered
over headphones via the binsim_rs / pyBinSim renderer while the listener walks a measured
line (125cm to 325cm from a front loudspeaker). That renderer convolves BRIRs (room
responses) with the dry signal and plays the result over one specific headphone (HWD).

For that comparison to be valid, the headphone itself must not add its own frequency
coloration on top of the room signal. If the headphone has a resonance/dip, the listener
could confuse "the room sounds different" with "this headphone sounds different" -
contaminating the RT-mismatch judgment with a device artifact instead of a genuine
room-acoustic perception. HpEQ (headphone equalization) exists to cancel that coloration:
we measure each headphone's own transfer function (HpTF) on a dummy head, invert it, and
that inverse filter gets applied to the binaural signal before it reaches the headphone.

This script is the FIRST computational step toward that HpEQ filter: it turns the raw
sweep recordings from the audio lab (Stage 2, already done for all 7 headphones) into
impulse responses (Stage 3). Later stages (not in this script) average reseats, design
the regularized-inverse EQ filter, validate it, and export it into the pyBinSim filter
list so the renderer can apply it per headphone.

METHOD (already proven in stage3_deconvolution_proof/deconvolve_proof.py on Mushroom;
this script batches the same math across all 7 headphones and adds plotting/QC)
--------------------------------------------------------------------------------
Each raw recording is one channel of dummy-head microphone audio captured while a
Farina exponential sine sweep (20Hz-20kHz, 10s) was played through one headphone driver.
A sine sweep is used instead of a single impulse because spreading the excitation energy
over 10 seconds keeps the signal well above the noise floor at every frequency, while a
single impulse would need dangerously high peak amplitude to get the same SNR.

The measured system response (headphone driver -> ear canal -> microphone) is recovered
by convolving the recording with a specially time-reversed, amplitude-shaped "inverse
sweep" (already generated and saved in assets/). For an exponential sweep, convolving
with this inverse collapses the swept excitation back down into a single impulse
response, but that impulse appears at time offset T (the sweep duration), not at t=0,
because the inverse filter itself is T seconds long. Any pre-ringing/harmonic distortion
products land at negative time offsets before that main peak and get excluded by trimming.

LAYOUT (as of the 2026-07-05 reorganization)
---------------------------------------------
This script and all later HpEQ pipeline stages live under HpEQ_Filters/Maths/, kept as
its own clearly-bounded area (mirroring how the AAR renderer/binsim work lives in its own
separate cloned repo, not mixed into the lab notes). Raw HpTF recordings live in the
sibling tree HpEQ_Filters/raw_hptf/<Headphone>/raw/. The transparency/HePTF experiment's
raw data lives in a fully separate tree, Transparency_Experiment/, one level up in
AudioLab/ - this script never reads from there, by design, since that experiment is
sidelined until this HpEQ filter work is finished.

USAGE
-----
Run directly to batch-process every headphone under HpEQ_Filters/raw_hptf/:

    python deconvolve_hptf.py

Or import and call `process_headphone("AKG_K702_ref_H3522")` for a single device -
this is how the pilot run was done first, before batching the rest, to catch any
per-headphone surprise (e.g. crosstalk, low SNR) before trusting the whole batch.
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve
import matplotlib
matplotlib.use("Agg")  # no display in this environment; only save PNGs
import matplotlib.pyplot as plt

# shared measurement facts + helpers live one level up in Maths/core.py (FS, the headphone
# list, channel mapping, load_wav, magnitude_spectrum_db) - see that file for why they are
# centralised rather than copied into every stage.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

FS = core.FS

# --- Stage-3-specific parameters: these are decisions belonging to the deconvolution
# step alone, not facts the whole pipeline shares, so they stay here rather than in core. ---
SWEEP_DURATION_S = 10.0
# The impulse response does NOT appear exactly at SWEEP_DURATION_S - every recording
# chain (sound card driver, OS audio stack, USB/analog conversion, WDM-KS vs MME mode)
# adds its own extra latency. Measured directly on this lab's own recordings: even the
# standard MME chain (AKG_K702_ref_H3522) showed the true global peak ~182ms after the
# theoretical sample, and BK211 (WDM-KS device pairing 32/34, the same pairing flagged
# for the transparency-recording sync problem in SESSION_SUMMARY_2026-07-01_UPDATED_2026-07-05.md) showed
# ~367ms. A narrow +/-50ms search window (an earlier version of this script) missed the
# true peak for every headphone and silently locked onto some other local maximum
# instead - it looked deceptively clean in a plot but was measuring the wrong thing.
# +/-2s comfortably covers the observed range for every device measured so far while
# still excluding most of the ~20s deconvolved output, so a stray late-session noise
# burst elsewhere in the recording is unlikely to be mistaken for the impulse.
SEARCH_WINDOW_S = 2.0
PRE_PEAK_S = 0.01        # keep 10ms of signal before the peak (captures any pre-ringing)
POST_PEAK_S = 0.5        # keep 500ms after the peak (captures the decay tail)

# Cross-stage locations come from core; only this stage's own output/plots folders are
# local (they belong to Stage 3). Raw HpTF recordings sit in core.RAW_HPTF_DIR, physically
# separate from the transparency data under Transparency_Experiment/, so this script cannot
# accidentally read the wrong dataset.
MEASUREMENTS_DIR = core.RAW_HPTF_DIR
OUTPUT_DIR = core.STAGE3_OUTPUT_DIR
PLOTS_DIR = Path(__file__).resolve().parent / "plots"


def load_inverse_sweep() -> np.ndarray:
    """Load the pre-generated inverse sweep and return it as a single mono channel.

    The inverse sweep was written as a stereo file (both channels identical) by
    assets/generate_sweep.py, so channel 0 and 1 carry the same signal; we only need one.
    """
    inverse, _ = core.load_wav(core.ASSETS_DIR / "inverse_sweep_20-20k_10s_-18dBFS.wav")
    return inverse[:, 0]


def deconvolve(recording_channel: np.ndarray, inverse_sweep: np.ndarray) -> np.ndarray:
    """Convolve a recorded mic channel with the inverse sweep to recover the impulse response.

    `fftconvolve` computes this in the frequency domain (multiply, then inverse FFT),
    which is far faster than a direct time-domain convolution for a 10s signal, and gives
    numerically identical results for this use case.
    """
    return fftconvolve(recording_channel, inverse_sweep, mode="full")


def find_ir_peak(ir: np.ndarray) -> int:
    """Locate the true impulse response peak near the theoretical expected sample index.

    The peak is expected at sample `SWEEP_DURATION_S * FS` (see module docstring for why).
    We only search a small window around that point, rather than the whole array, so that
    an unrelated loud artifact elsewhere in the recording (e.g. a door, a cough) cannot be
    mistaken for the actual impulse response peak.
    """
    expected_peak_sample = int(SWEEP_DURATION_S * FS)
    window = int(SEARCH_WINDOW_S * FS)
    search_start = expected_peak_sample - window
    search_end = expected_peak_sample + window
    local_peak_idx = np.argmax(np.abs(ir[search_start:search_end]))
    return search_start + local_peak_idx


def trim_ir(ir: np.ndarray, peak_idx: int) -> np.ndarray:
    """Cut a short window of samples around the peak, discarding the rest of the deconvolved signal.

    The full `fftconvolve` output is almost as long as the original 10s recording, but the
    actual impulse response only lives in a tiny window around the peak; everything else
    is deconvolution artifact/silence. Trimming keeps file sizes small and keeps later
    stages (averaging, EQ design) from being biased by near-silent noise far from the peak.
    """
    win_start = peak_idx - int(PRE_PEAK_S * FS)
    win_end = peak_idx + int(POST_PEAK_S * FS)
    return ir[win_start:win_end]


def decay_check(ir_trimmed: np.ndarray, peak_local_idx: int) -> dict:
    """Report the impulse response amplitude at a few fixed delays after the peak, in dB.

    A physically real impulse response must decay after its peak (energy dissipates into
    the ear canal / cushion over time). Unlike a room BRIR, a headphone-worn HpTF has no
    reflective path back to the source, so its decay is expected to be very fast - visually
    confirmed here to finish within about 1-2ms, not tens of milliseconds. Checking too far
    past the peak (e.g. +50/+100ms) just compares two noise-floor samples and produces
    meaningless near-0dB "no decay" readings; this checks only the window where genuine
    decay actually happens. If amplitude at +2ms is NOT lower than at +0.2ms, that is a
    strong signal something is wrong (wrong peak found, corrupted recording, aliased noise).
    """
    peak_val = np.abs(ir_trimmed[peak_local_idx])
    result = {}
    for ms in (0.2, 0.5, 1, 2, 5):
        idx = peak_local_idx + int(ms / 1000 * FS)
        if idx >= len(ir_trimmed):
            continue
        val = np.abs(ir_trimmed[idx])
        db_relative = 20 * np.log10(val / peak_val + 1e-12)
        result[f"+{ms}ms_dB"] = round(float(db_relative), 1)
    return result


def estimate_snr_db(ir_trimmed: np.ndarray, peak_local_idx: int) -> float:
    """Rough SNR estimate: peak amplitude vs. the noise floor in the last 100ms of the window.

    The tail end of the trimmed window (well after the decay has finished) should contain
    mostly measurement noise rather than genuine signal, so its RMS level is a reasonable
    stand-in for the noise floor. This is not a rigorous SNR definition, but it is enough to
    flag headphones with a thin margin (the lab session already flagged AKG_K1000, the
    open-baffle design, as the thinnest-margin device - this check should reproduce that).
    """
    peak_val = np.abs(ir_trimmed[peak_local_idx])
    noise_segment = ir_trimmed[-int(0.1 * FS):]
    noise_rms = np.sqrt(np.mean(noise_segment ** 2)) + 1e-12
    return float(20 * np.log10(peak_val / noise_rms))


def plot_ir(ir_trimmed: np.ndarray, peak_local_idx: int, title: str, save_path: Path) -> None:
    """Save a two-panel plot: the time-domain impulse response and its frequency response.

    Plotting is the actual "does this look sane" check a human can do in seconds - a
    healthy HpTF impulse response should show one sharp peak followed by a smooth decay,
    and a frequency response that is a plausible headphone curve (no obviously nonsensical
    infinite spikes or exact-zero flat regions, which would indicate clipping or a broken
    channel instead of a real acoustic measurement).
    """
    time_ms = (np.arange(len(ir_trimmed)) - peak_local_idx) / FS * 1000

    freq_response = np.fft.rfft(ir_trimmed)
    freqs = np.fft.rfftfreq(len(ir_trimmed), d=1 / FS)
    magnitude_db = 20 * np.log10(np.abs(freq_response) + 1e-12)

    fig, (ax_time, ax_freq) = plt.subplots(1, 2, figsize=(11, 4))

    ax_time.plot(time_ms, ir_trimmed)
    ax_time.set_title(f"{title} - impulse response")
    ax_time.set_xlabel("Time relative to peak (ms)")
    ax_time.set_ylabel("Amplitude")

    ax_freq.semilogx(freqs, magnitude_db)
    ax_freq.set_xlim(20, 20000)
    ax_freq.set_title(f"{title} - frequency response")
    ax_freq.set_xlabel("Frequency (Hz)")
    ax_freq.set_ylabel("Magnitude (dB)")

    fig.tight_layout()
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=120)
    plt.close(fig)


def process_headphone(headphone: str, inverse_sweep: np.ndarray) -> list:
    """Run Stage 3 deconvolution for every reseat/driver/mic-channel of one headphone.

    Returns a list of per-recording QC dicts so the batch runner can print a summary
    table at the end instead of only scrolling console output.
    """
    raw_dir = MEASUREMENTS_DIR / headphone / "raw"
    if not raw_dir.exists():
        raise FileNotFoundError(f"No raw/ folder for {headphone} at {raw_dir}")

    wav_files = sorted(raw_dir.glob("reseat*_*driver_rec.wav"))
    if not wav_files:
        raise FileNotFoundError(f"No reseat recordings found in {raw_dir}")

    qc_rows = []
    for wav_path in wav_files:
        # filenames look like "reseat1_leftdriver_rec.wav" -> reseat="reseat1", driver="leftdriver"
        stem_parts = wav_path.stem.split("_")
        reseat_label = stem_parts[0]
        driver_label = stem_parts[1]

        recording, _ = core.load_wav(wav_path)

        driver_info = core.DRIVER_TAKES[driver_label]
        for side, mic_channel in (("ipsi", driver_info["ipsi_channel"]),
                                   ("contra", driver_info["contra_channel"])):
            ir_full = deconvolve(recording[:, mic_channel], inverse_sweep)
            peak_idx = find_ir_peak(ir_full)
            ir_trimmed = trim_ir(ir_full, peak_idx)
            peak_local_idx = int(PRE_PEAK_S * FS)  # peak's position inside the trimmed window

            label = f"{headphone}_{reseat_label}_{driver_label}_{side}"

            out_path = OUTPUT_DIR / headphone / f"{label}_IR.wav"
            out_path.parent.mkdir(parents=True, exist_ok=True)
            sf.write(out_path, ir_trimmed.astype(np.float32), FS, subtype="FLOAT")

            plot_path = PLOTS_DIR / headphone / f"{label}.png"
            plot_ir(ir_trimmed, peak_local_idx, label, plot_path)

            qc_rows.append({
                "headphone": headphone,
                "reseat": reseat_label,
                "driver": driver_label,
                "side": side,
                "snr_db": round(estimate_snr_db(ir_trimmed, peak_local_idx), 1),
                **decay_check(ir_trimmed, peak_local_idx),
            })

    return qc_rows


def print_qc_summary(qc_rows: list) -> None:
    """Print one line per processed recording so problems are visible without opening plots."""
    print(f"\n{'headphone':<22}{'reseat':<9}{'driver':<12}{'side':<7}{'SNR(dB)':<9}{'+1ms(dB)':<10}{'+5ms(dB)'}")
    for row in qc_rows:
        print(
            f"{row['headphone']:<22}{row['reseat']:<9}{row['driver']:<12}{row['side']:<7}"
            f"{row['snr_db']:<9}{row.get('+1ms_dB', 'n/a'):<10}{row.get('+5ms_dB', 'n/a')}"
        )


if __name__ == "__main__":
    inverse_sweep = load_inverse_sweep()

    all_qc_rows = []
    for headphone in core.ALL_HEADPHONES:
        print(f"\nProcessing {headphone} ...")
        qc_rows = process_headphone(headphone, inverse_sweep)
        all_qc_rows.extend(qc_rows)
        print(f"  {len(qc_rows)} impulse responses extracted.")

    print_qc_summary(all_qc_rows)
    print(f"\nIR wav files saved under: {OUTPUT_DIR}")
    print(f"Diagnostic plots saved under: {PLOTS_DIR}")
