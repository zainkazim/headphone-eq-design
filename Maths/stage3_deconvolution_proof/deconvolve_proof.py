import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

FS = 48000
SWEEP_DURATION = 10.0

inverse, inv_fs = sf.read("../assets/inverse_sweep_20-20k_10s_-18dBFS.wav")
assert inv_fs == FS
inverse_mono = inverse[:, 0]

rec, rec_fs = sf.read("../measurements/Mushroom/raw/reseat1_leftdriver_rec.wav")
assert rec_fs == FS

# ch2 = left ear mic (ipsilateral for left driver), confirmed mapping
rec_left_mic = rec[:, 1]
rec_right_mic = rec[:, 0]

ir_left = fftconvolve(rec_left_mic, inverse_mono, mode="full")
ir_right = fftconvolve(rec_right_mic, inverse_mono, mode="full")

# For a Farina exponential sweep deconvolution, the linear impulse response appears
# at a time offset equal to the sweep duration (T), not at t=0.
expected_peak_sample = int(SWEEP_DURATION * FS)
search_window = int(0.05 * FS)  # search +/- 50ms around expected location

search_start = expected_peak_sample - search_window
search_end = expected_peak_sample + search_window
peak_idx_local = np.argmax(np.abs(ir_left[search_start:search_end]))
peak_idx = search_start + peak_idx_local
peak_time_ms = (peak_idx - expected_peak_sample) / FS * 1000

print(f"Expected IR peak location: sample {expected_peak_sample} (t = {SWEEP_DURATION}s)")
print(f"Actual IR peak location (left mic, left driver): sample {peak_idx}")
print(f"Offset from expected: {peak_time_ms:.3f} ms")
print(f"Peak amplitude: {np.abs(ir_left[peak_idx]):.6f}")

# Extract a usable IR window: 10ms pre-peak, 500ms post-peak (generous, will trim later)
win_start = peak_idx - int(0.01 * FS)
win_end = peak_idx + int(0.5 * FS)
ir_trimmed = ir_left[win_start:win_end]

sf.write("mushroom_reseat1_IR_left_proof.wav", ir_trimmed.astype(np.float32), FS, subtype="FLOAT")

# Simple decay sanity check: amplitude 1ms, 10ms, 100ms after peak, should be decreasing
peak_val = np.abs(ir_left[peak_idx])
for ms in [1, 5, 10, 50, 100]:
    idx = peak_idx + int(ms / 1000 * FS)
    val = np.abs(ir_left[idx])
    print(f"  +{ms}ms: {val:.6f} ({20*np.log10(val/peak_val + 1e-12):.1f} dB relative to peak)")

print("\nSaved mushroom_reseat1_IR_left_proof.wav for inspection.")
