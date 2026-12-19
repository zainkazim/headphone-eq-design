"""core: shared facts and helpers for the HpTF -> HpEQ pipeline (Stages 3 onward).

WHY THIS FILE EXISTS
--------------------
Every stage of the headphone-EQ pipeline needs the same handful of things: the sampling
rate the lab recorded at, the list of the 7 headphones, which recorded channel is which
ear, and two small routines (read-a-wav-and-check-its-rate, and turn-an-IR-into-a-dB-
spectrum). Rather than copy those into every stage script - where they could silently
drift out of sync (e.g. one stage using FS=44100 by mistake) - they live here once, and
each stage imports them. This is the "one source of truth" that keeps the pipeline
consistent and lets it grow toward a small reusable library as more stages are added.

Only things that are genuinely shared live here. Stage-specific parameters (the sweep
length and peak-search window in Stage 3, the quality thresholds in Stage 4) stay in
their own stage, because they are decisions belonging to that stage alone, not facts the
whole pipeline agrees on.

HOW A STAGE USES IT
-------------------
A stage script sitting in HpEQ_Filters/Maths/<stage>/ imports this by adding its parent
(the Maths/ folder) to the import path:

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import core

    ir, _ = core.load_wav(some_path)
    spectrum = core.magnitude_spectrum_db(ir)
"""

from pathlib import Path

import numpy as np
import soundfile as sf


# --- Measurement facts. These describe how the lab actually recorded the data on
# 2026-07-01/02 (see SESSION_SUMMARY_2026-07-01_UPDATED_2026-07-05.md and channel_mapping.txt). They are
# NOT free parameters - changing one here without re-measuring would silently misalign
# every calculation downstream, so they are fixed in one place for the whole pipeline. ---

FS = 48000  # sampling rate of every sweep, recording, and IR in this project

# recorded mic channel 1 = right ear, channel 2 = left ear (confirmed empirically, NOT
# assumed symmetric). Index 0/1 because sf.read returns zero-indexed numpy columns.
MIC_CHANNEL_RIGHT = 0
MIC_CHANNEL_LEFT = 1

# Each reseat has two takes: the left driver plays, then the right driver plays. For a
# given driver, the "ipsilateral" mic is the one on the same side (the direct path we
# want to EQ); the "contralateral" mic is the opposite ear (crosstalk/leakage, kept only
# as a diagnostic - conventional headphone EQ corrects each ear independently).
DRIVER_TAKES = {
    "leftdriver": {"ipsi_channel": MIC_CHANNEL_LEFT, "contra_channel": MIC_CHANNEL_RIGHT},
    "rightdriver": {"ipsi_channel": MIC_CHANNEL_RIGHT, "contra_channel": MIC_CHANNEL_LEFT},
}

# Which driver's ipsilateral response defines each ear's HpTF (used from Stage 5 on).
EAR_TO_DRIVER = {"Left": "leftdriver", "Right": "rightdriver"}

# The seven headphones measured in the lab session. They are seven fully separate,
# independent devices with different physical characteristics - none is a variant or
# relative of another, even where names look similar (AKG_K702_ref_H3522 and AKG_K1000
# are two distinct, unrelated AKG headphones; K1000's open-baffle design needed 6 reseats
# instead of 3 due to its own thin SNR margin, a decision specific to that device alone).
# All 7 were measured under identical room conditions specifically so they are directly
# comparable to each other, with none treated as more authoritative or "central".
ALL_HEADPHONES = [
    "AKG_K702_ref_H3522",
    "Mushroom",
    "Ultrasone_SLogic3",
    "DT990_Pro",
    "AKG_K1000",
    "DT770_LE_16ohm",
    "BK211",
]


# --- Shared directory anchors. Individual stages still define their own local output/
# and plots/ folders (those belong to each stage), but the cross-stage locations - where
# raw data lives, where the shared assets live, where Stage 3 wrote its IRs that later
# stages read - are defined once here so every stage agrees on them. ---

MATHS_DIR = Path(__file__).resolve().parent          # .../HpEQ_Filters/Maths
HPEQ_FILTERS_DIR = MATHS_DIR.parent                  # .../HpEQ_Filters
ASSETS_DIR = MATHS_DIR / "assets"                    # shared sweep + inverse-sweep signals
RAW_HPTF_DIR = HPEQ_FILTERS_DIR / "raw_hptf"         # raw HpTF recordings (NOT transparency)

# Where each stage that produces wav output writes it. Defined once here (not locally in
# each stage) so a stage reading an earlier stage's output always looks in the same place
# the producing stage wrote to - one definition, no chance of the two drifting apart.
# Stage 4 has no entry: it produces a report and plots, not wav files.
STAGE3_OUTPUT_DIR = MATHS_DIR / "stage3_deconvolution" / "output"   # IRs, consumed by Stage 4/5
STAGE5_OUTPUT_DIR = MATHS_DIR / "stage5_averaging" / "output"       # Final_HpTF, consumed by Stage 6
STAGE6_OUTPUT_DIR = MATHS_DIR / "stage6_hpeq_design" / "output"     # HpEQ filters, consumed by Stage 7+


def load_wav(path: Path) -> tuple:
    """Read a wav file and confirm it is at the pipeline sample rate, returning (data, fs).

    Every stage reads wavs and must guard against a file at the wrong rate slipping in
    (which would misalign every time/frequency calculation). Centralising that check here
    means no stage can forget it. Returns the raw soundfile output so callers can use the
    data as-is (mono IRs come back 1-D, multi-channel recordings come back 2-D).
    """
    data, fs = sf.read(path)
    if fs != FS:
        raise ValueError(f"{path} sample rate {fs} does not match expected {FS}")
    return data, fs


def magnitude_spectrum_db(ir: np.ndarray) -> np.ndarray:
    """Convert a time-domain impulse response into its magnitude spectrum in dB.

    Used by every stage that looks at frequency response (quality checks, averaging plots,
    and the EQ inversion to come). The tiny +1e-12 floor avoids log10(0) at frequencies
    with no energy.
    """
    spectrum = np.fft.rfft(ir)
    return 20 * np.log10(np.abs(spectrum) + 1e-12)
