import os
import json
import time
import datetime
import numpy as np
import soundfile as sf
import sounddevice as sd


FS = 48000

INPUT_DEVICE = 1
OUTPUT_DEVICE = 5
INPUT_GAIN_DB = 0
HEADPHONE_NAME = "BK211"
N_RESEATS = 5


SWEEP_FILE = "sweep_20-20k_10s_-18dBFS.wav"

ASSETS_DIR = os.path.join("assets")
OUT_DIR = os.path.join("measurements", HEADPHONE_NAME, "raw")
LOG_PATH = os.path.join("measurements", HEADPHONE_NAME, "recording_log.json")

sweep, sweep_fs = sf.read(os.path.join(ASSETS_DIR, SWEEP_FILE))
assert sweep_fs == FS, f"Sweep samplerate {sweep_fs} does not match FS {FS}"

log_entries = []

sweep_mono = sweep[:, 0]
silence = np.zeros_like(sweep_mono)

left_only = np.column_stack([sweep_mono, silence]).astype(np.float32)
right_only = np.column_stack([silence, sweep_mono]).astype(np.float32)

record_len = len(sweep_mono) + int(1.0 * FS)


def play_and_record(signal, label):
    print(f"  Playing + recording: {label}")
    rec = sd.playrec(
        np.pad(signal, ((0, record_len - len(signal)), (0, 0))),
        samplerate=FS,
        channels=2,
        device=(INPUT_DEVICE, OUTPUT_DEVICE),
        dtype="float32",
    )
    sd.wait()
    peak = np.max(np.abs(rec), axis=0)
    print(f"    Peak ch1: {peak[0]:.4f}  Peak ch2: {peak[1]:.4f}")
    return rec, peak


for reseat in range(1, N_RESEATS + 1):
    input(f"\nReseat {reseat}/{N_RESEATS}: reposition the {HEADPHONE_NAME} headphone now, then press Enter when ready...")

    rec_left, peak_left = play_and_record(left_only, "LEFT driver only")
    rec_right, peak_right = play_and_record(right_only, "RIGHT driver only")

    left_path = os.path.join(OUT_DIR, f"reseat{reseat}_leftdriver_rec.wav")
    right_path = os.path.join(OUT_DIR, f"reseat{reseat}_rightdriver_rec.wav")

    sf.write(left_path, rec_left, FS, subtype="FLOAT")
    sf.write(right_path, rec_right, FS, subtype="FLOAT")

    print(f"  Saved {left_path}")
    print(f"  Saved {right_path}")

    log_entries.append({
        "reseat": reseat,
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        "headphone": HEADPHONE_NAME,
        "sweep_file": SWEEP_FILE,
        "fs": FS,
        "input_device_index": INPUT_DEVICE,
        "output_device_index": OUTPUT_DEVICE,
        "input_gain_db": INPUT_GAIN_DB,
        "channel_mapping": {"ch1": "right_ear_mic", "ch2": "left_ear_mic"},
        "output_mapping": {"out1": "left_driver", "out2": "right_driver"},
        "leftdriver_rec_file": left_path,
        "leftdriver_rec_peak_ch1": float(peak_left[0]),
        "leftdriver_rec_peak_ch2": float(peak_left[1]),
        "rightdriver_rec_file": right_path,
        "rightdriver_rec_peak_ch1": float(peak_right[0]),
        "rightdriver_rec_peak_ch2": float(peak_right[1]),
    })

    with open(LOG_PATH, "w") as f:
        json.dump(log_entries, f, indent=2)

print(f"\nAll reseats complete. Log saved to {LOG_PATH}")
