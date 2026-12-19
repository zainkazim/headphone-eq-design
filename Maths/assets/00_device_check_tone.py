import time
import numpy as np
import sounddevice as sd

FS = 48000
DURATION = 1.5
FREQ = 440.0
PEAK_DBFS = -24.0
OUTPUT_DEVICE = 5

peak_lin = 10 ** (PEAK_DBFS / 20.0)
t = np.arange(int(DURATION * FS)) / FS
tone = np.sin(2 * np.pi * FREQ * t) * peak_lin

fade_len = int(0.02 * FS)
fade = np.linspace(0.0, 1.0, fade_len)
tone[:fade_len] *= fade
tone[-fade_len:] *= fade[::-1]

silence = np.zeros_like(tone)

left_only = np.column_stack([tone, silence]).astype(np.float32)
right_only = np.column_stack([silence, tone]).astype(np.float32)

print("Playing LEFT channel only in 2 seconds...")
time.sleep(2)
sd.play(left_only, samplerate=FS, device=OUTPUT_DEVICE)
sd.wait()

print("Playing RIGHT channel only in 2 seconds...")
time.sleep(2)
sd.play(right_only, samplerate=FS, device=OUTPUT_DEVICE)
sd.wait()

print("Done.")
