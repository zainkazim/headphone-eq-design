import numpy as np
import soundfile as sf

FS = 48000
DURATION = 10.0
F1 = 20.0
F2 = 20000.0
PEAK_DBFS = -18.0

peak_lin = 10 ** (PEAK_DBFS / 20.0)

t = np.arange(0, int(DURATION * FS)) / FS
T = DURATION
K = T * F1 / np.log(F2 / F1)
L = np.log(F2 / F1) / T

sweep = np.sin(2 * np.pi * K * (np.exp(t / (T / np.log(F2 / F1))) - 1))
sweep = sweep / np.max(np.abs(sweep)) * peak_lin

fade_len = int(0.02 * FS)
fade = np.linspace(0.0, 1.0, fade_len)
sweep[:fade_len] *= fade
sweep[-fade_len:] *= fade[::-1]

envelope = np.exp(-t * L)
inverse = sweep[::-1] * envelope
inverse = inverse / np.max(np.abs(inverse)) * peak_lin

sweep_stereo = np.column_stack([sweep, sweep]).astype(np.float32)
inverse_stereo = np.column_stack([inverse, inverse]).astype(np.float32)

sf.write("sweep_20-20k_10s_-18dBFS.wav", sweep_stereo, FS, subtype="FLOAT")
sf.write("inverse_sweep_20-20k_10s_-18dBFS.wav", inverse_stereo, FS, subtype="FLOAT")

print("Sweep peak (dBFS):", 20 * np.log10(np.max(np.abs(sweep))))
print("Inverse peak (dBFS):", 20 * np.log10(np.max(np.abs(inverse))))
print("Sweep duration (s):", len(sweep) / FS)
print("Saved sweep_20-20k_10s_-18dBFS.wav and inverse_sweep_20-20k_10s_-18dBFS.wav")
