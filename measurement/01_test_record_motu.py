import time
import sounddevice as sd
import soundfile as sf
import numpy as np

FS = 48000
DURATION = 18
INPUT_DEVICE = 1

CUES = [
    (0, "Stay silent..."),
    (3, "CLAP LEFT ear now"),
    (5, "Stop, stay silent, wait..."),
    (11, "CLAP RIGHT ear now"),
    (13, "Stop, stay silent..."),
    (18, "Done."),
]

print(f"Recording {DURATION} seconds from MOTU In 1-2...")
print("Get ready. Recording starts in 3 seconds.")
for n in (3, 2, 1):
    print(n)
    time.sleep(1)

rec = sd.rec(
    int(DURATION * FS),
    samplerate=FS,
    channels=2,
    dtype="float32",
    device=INPUT_DEVICE
)
start = time.time()
for t, msg in CUES:
    wait = t - (time.time() - start)
    if wait > 0:
        time.sleep(wait)
    print(f"[{t}s] {msg}")

sd.wait()

peak = np.max(np.abs(rec), axis=0)
print("Peak ch1:", peak[0])
print("Peak ch2:", peak[1])

sf.write("test_record_motu_in12.wav", rec, FS)
print("Saved test_record_motu_in12.wav")
