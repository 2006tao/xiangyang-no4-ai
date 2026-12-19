#!/usr/bin/env python3
"""Generate 4 warm, relaxing, loop-friendly campus soundtrack MP3s using numpy + ffmpeg."""
from pathlib import Path
import json
import subprocess
import wave
import numpy as np

SR = 44100
OUT_DIR = Path(__file__).resolve().parent


def midi_to_hz(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def one_pole_lowpass(x: np.ndarray, cutoff_hz: float) -> np.ndarray:
    rc = 1.0 / (2.0 * np.pi * max(cutoff_hz, 20.0))
    dt = 1.0 / SR
    alpha = dt / (rc + dt)
    out = np.empty_like(x)
    if x.ndim == 1:
        y = 0.0
        for i in range(x.shape[0]):
            y += alpha * (x[i] - y)
            out[i] = y
        return out
    y = np.zeros(x.shape[1], dtype=np.float32)
    for i in range(x.shape[0]):
        y += alpha * (x[i] - y)
        out[i] = y
    return out


def fft_lowpass(x: np.ndarray, cutoff_hz: float, slope: float = 2.0) -> np.ndarray:
    n = x.shape[0]
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    resp = 1.0 / np.sqrt(1.0 + (freqs / max(cutoff_hz, 20.0)) ** (2.0 * slope))
    if x.ndim == 1:
        return np.fft.irfft(np.fft.rfft(x) * resp, n=n).astype(np.float32)
    out = np.empty_like(x)
    for ch in range(x.shape[1]):
        out[:, ch] = np.fft.irfft(np.fft.rfft(x[:, ch]) * resp, n=n)
    return out.astype(np.float32)


def fft_bandpass(x: np.ndarray, low_hz: float, high_hz: float) -> np.ndarray:
    n = x.shape[0]
    freqs = np.fft.rfftfreq(n, 1.0 / SR)
    lp = 1.0 / np.sqrt(1.0 + (freqs / max(high_hz, 40.0)) ** 4)
    hp = 1.0 - 1.0 / np.sqrt(1.0 + (freqs / max(low_hz, 10.0)) ** 4)
    resp = lp * hp
    if x.ndim == 1:
        return np.fft.irfft(np.fft.rfft(x) * resp, n=n).astype(np.float32)
    out = np.empty_like(x)
    for ch in range(x.shape[1]):
        out[:, ch] = np.fft.irfft(np.fft.rfft(x[:, ch]) * resp, n=n)
    return out.astype(np.float32)


def add_stereo(mix: np.ndarray, sig: np.ndarray, start_s: float, pan: float = 0.0, gain: float = 1.0):
    i0 = int(start_s * SR)
    if i0 >= mix.shape[0] or i0 < -sig.shape[0]:
        return
    s0 = max(0, -i0)
    i0 = max(0, i0)
    length = min(sig.shape[0] - s0, mix.shape[0] - i0)
    if length <= 0:
        return
    pan = float(np.clip(pan, -1.0, 1.0))
    theta = (pan + 1.0) * 0.25 * np.pi
    gl = np.cos(theta) * gain
    gr = np.sin(theta) * gain
    seg = sig[s0:s0 + length]
    mix[i0:i0 + length, 0] += seg * gl
    mix[i0:i0 + length, 1] += seg * gr


def lush_reverb(stereo: np.ndarray, wet: float = 0.28, decay_s: float = 2.4, seed: int = 7) -> np.ndarray:
    """Stereo convolution-style lush algorithmic hall reverb via FFT."""
    rng = np.random.default_rng(seed)
    ir_len = int(SR * decay_s)
    t = np.arange(ir_len, dtype=np.float32) / SR
    env = np.exp(-t * 2.65) * (1.0 - np.exp(-t * 55.0))
    ir_l = rng.standard_normal(ir_len).astype(np.float32) * env
    ir_r = rng.standard_normal(ir_len).astype(np.float32) * env
    # Soften tail naturally (dark warm hall)
    ir_l = fft_lowpass(ir_l, 3200.0, slope=1.8)
    ir_r = fft_lowpass(ir_r, 3000.0, slope=1.8)
    # Add subtle early reflections
    for delay_ms, amp in [(18, 0.35), (31, 0.24), (47, 0.20), (69, 0.14), (96, 0.10)]:
        idx = int(delay_ms * 0.001 * SR)
        if idx < ir_len:
            ir_l[idx] += amp
            ir_r[min(idx + 53, ir_len - 1)] += amp * 0.92
    ir_l /= (np.sqrt(np.sum(ir_l ** 2)) + 1e-6)
    ir_r /= (np.sqrt(np.sum(ir_r ** 2)) + 1e-6)

    n_fft = 1 << int(np.ceil(np.log2(stereo.shape[0] + ir_len)))
    out_l = np.fft.irfft(np.fft.rfft(stereo[:, 0], n_fft) * np.fft.rfft(ir_l, n_fft), n_fft)[:stereo.shape[0]]
    out_r = np.fft.irfft(np.fft.rfft(stereo[:, 1], n_fft) * np.fft.rfft(ir_r, n_fft), n_fft)[:stereo.shape[0]]
    wet_sig = np.stack([out_l, out_r], axis=1).astype(np.float32)
    return stereo * (1.0 - wet * 0.45) + wet_sig * wet


def master_finalize(stereo: np.ndarray, fade_in_s: float = 0.6, fade_out_s: float = 1.8) -> np.ndarray:
    n = stereo.shape[0]
    fi = int(fade_in_s * SR)
    fo = int(fade_out_s * SR)
    env = np.ones(n, dtype=np.float32)
    if fi > 0:
        env[:fi] = np.sin(np.linspace(0, 0.5 * np.pi, fi, dtype=np.float32)) ** 2
    if fo > 0:
        env[-fo:] = np.cos(np.linspace(0, 0.5 * np.pi, fo, dtype=np.float32)) ** 2
    stereo = stereo * env[:, None]
    # Remove tiny DC offset
    stereo = stereo - np.mean(stereo, axis=0, keepdims=True)
    # Soft saturation + loudness normalize to ~ -1.2 dBFS peak
    peak = float(np.max(np.abs(stereo))) + 1e-6
    stereo = stereo / peak * 1.12
    stereo = np.tanh(stereo * 0.92) / np.tanh(0.92)
    stereo = np.clip(stereo * 0.87, -0.98, 0.98)
    return stereo.astype(np.float32)


def export_mp3(stereo: np.ndarray, mp3_path: Path, title: str, artist: str, album: str):
    wav_path = mp3_path.with_suffix(".tmp.wav")
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error",
        "-i", str(wav_path),
        "-codec:a", "libmp3lame",
        "-b:a", "192k",
        "-metadata", f"title={title}",
        "-metadata", f"artist={artist}",
        "-metadata", f"album={album}",
        str(mp3_path),
    ]
    subprocess.run(cmd, check=True)
    wav_path.unlink(missing_ok=True)
    print(f"[audio] Exported {mp3_path.name} ({mp3_path.stat().st_size / 1024:.0f} KB)")


# ---------------------------------------------------------------------------
# Instrument synthesizers
# ---------------------------------------------------------------------------

def synth_felt_piano(midi: int, dur_s: float = 3.2, vel: float = 0.7, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed + midi * 17)
    f0 = midi_to_hz(midi)
    n = int(SR * dur_s)
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    # Warm felt-piano harmonic profile (slightly stretched, fast decay on high partials)
    B = 0.00028 if midi < 60 else 0.00045
    partial_amps = [1.0, 0.42, 0.19, 0.095, 0.052, 0.025, 0.012]
    detune_cents = [-0.9, 0.0, 1.1] if midi >= 48 else [0.0]
    for k, amp in enumerate(partial_amps, start=1):
        fk = f0 * k * np.sqrt(1.0 + B * k * k)
        if fk > SR * 0.42:
            break
        decay = (0.75 + 0.028 * max(0, midi - 45)) * (k ** 1.35)
        env = np.exp(-t * decay)
        for dc in detune_cents:
            ratio = 2.0 ** (dc / 1200.0)
            phase = rng.uniform(0, 2 * np.pi)
            sig += (amp / len(detune_cents)) * env * np.sin(2.0 * np.pi * fk * ratio * t + phase)
    # Gentle felt hammer thump
    h_len = min(int(SR * 0.045), n)
    hammer = rng.standard_normal(h_len).astype(np.float32) * np.exp(-np.arange(h_len) / (SR * 0.009))
    hammer = fft_lowpass(hammer, 1100.0 + vel * 900.0, slope=2.0) * 0.09
    sig[:h_len] += hammer
    # Smooth attack & tail
    att = int(SR * 0.0065)
    sig[:att] *= np.linspace(0.0, 1.0, att, dtype=np.float32)
    rel = min(int(SR * 0.25), n)
    sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return fft_lowpass(sig, 2600.0 + vel * 1500.0, slope=1.5) * vel * 0.42


def synth_acoustic_guitar(midi: int, dur_s: float = 2.8, vel: float = 0.72, seed: int = 0) -> np.ndarray:
    """Karplus-Strong plucked acoustic string with body warmth."""
    rng = np.random.default_rng(seed + midi * 31)
    f0 = midi_to_hz(midi)
    n = int(SR * dur_s)
    period = max(4, int(round(SR / f0)))
    buf = rng.uniform(-1.0, 1.0, period).astype(np.float32)
    # Warm fingerpick smoothing (soft flesh attack)
    buf = np.convolve(np.pad(buf, 2, mode="wrap"), np.array([0.1, 0.2, 0.4, 0.2, 0.1], dtype=np.float32), mode="valid")
    buf -= np.mean(buf)
    decay = 0.9968 if midi < 55 else 0.9958
    out = np.zeros(n, dtype=np.float32)
    for i in range(n):
        idx = i % period
        nxt = (idx + 1) % period
        val = buf[idx]
        out[i] = val
        buf[idx] = decay * (0.52 * val + 0.48 * buf[nxt])
    # Exact pitch subtle fundamental reinforcement for warmth
    t = np.arange(n, dtype=np.float32) / SR
    body = 0.22 * np.sin(2.0 * np.pi * f0 * t) * np.exp(-t * 1.45)
    out = out * 0.72 + body
    # Acoustic body tone shaping
    out = fft_bandpass(out, 85.0, 3400.0)
    att = int(SR * 0.004)
    out[:att] *= np.linspace(0.0, 1.0, att, dtype=np.float32)
    rel = min(int(SR * 0.18), n)
    out[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return out * vel * 0.50


def synth_music_box(midi: int, dur_s: float = 3.4, vel: float = 0.65, seed: int = 0) -> np.ndarray:
    """Crystalline celesta / winter music-box tine."""
    f0 = midi_to_hz(midi)
    n = int(SR * dur_s)
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    # Classic soft music-box tine ratios
    partials = [(1.0, 1.0, 1.25), (2.0, 0.16, 2.6), (2.756, 0.22, 3.8), (4.0, 0.06, 5.2), (5.404, 0.08, 6.8)]
    for ratio, amp, dec in partials:
        fk = f0 * ratio
        if fk > SR * 0.42:
            continue
        sig += amp * np.exp(-t * dec) * np.sin(2.0 * np.pi * fk * t)
    att = int(SR * 0.003)
    sig[:att] *= np.linspace(0.0, 1.0, att, dtype=np.float32)
    return fft_lowpass(sig, 6800.0, slope=1.5) * vel * 0.30


def synth_warm_pad(midis, dur_s: float, gain: float = 0.16, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(SR * dur_s)
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    for m in midis:
        f0 = midi_to_hz(m)
        for dc in (-4.5, 0.0, 4.8):
            f = f0 * (2.0 ** (dc / 1200.0))
            ph = rng.uniform(0, 2 * np.pi)
            sig += (np.sin(2 * np.pi * f * t + ph) + 0.18 * np.sin(4 * np.pi * f * t + ph)) / (3.0 * len(midis))
    # Slow breathing envelope
    fade = min(int(SR * 1.15), n // 3)
    env = np.ones(n, dtype=np.float32)
    env[:fade] = np.sin(np.linspace(0, 0.5 * np.pi, fade, dtype=np.float32)) ** 2
    env[-fade:] = np.cos(np.linspace(0, 0.5 * np.pi, fade, dtype=np.float32)) ** 2
    # Gentle low-frequency swell
    env *= 0.88 + 0.12 * np.sin(2.0 * np.pi * 0.25 * t)
    return fft_lowpass(sig * env, 1150.0, slope=2.2) * gain


def synth_rhodes(midis, dur_s: float, vel: float = 0.65, tremolo_hz: float = 2.4) -> np.ndarray:
    n = int(SR * dur_s)
    t = np.arange(n, dtype=np.float32) / SR
    sig = np.zeros(n, dtype=np.float32)
    for m in midis:
        f0 = midi_to_hz(m)
        # Warm electric piano body + soft bell tine transient
        tone = (
            1.00 * np.sin(2 * np.pi * f0 * t) * np.exp(-t * 0.68)
            + 0.24 * np.sin(4 * np.pi * f0 * t) * np.exp(-t * 1.55)
            + 0.08 * np.sin(6 * np.pi * f0 * t) * np.exp(-t * 2.9)
            + 0.14 * np.sin(2 * np.pi * (f0 * 4.0) * t) * np.exp(-t * 11.5)
        )
        sig += tone / max(1, len(midis))
    trem = 0.86 + 0.14 * np.sin(2 * np.pi * tremolo_hz * t)
    att = int(SR * 0.014)
    sig[:att] *= np.linspace(0.0, 1.0, att, dtype=np.float32)
    rel = min(int(SR * 0.35), n)
    sig[-rel:] *= np.linspace(1.0, 0.0, rel, dtype=np.float32)
    return fft_lowpass(sig * trem, 2200.0, slope=1.8) * vel * 0.42


# ---------------------------------------------------------------------------
# Track builders
# ---------------------------------------------------------------------------

def build_track_1_piano():
    """01_襄阳四中·晴日课间钢琴曲 (C major felt piano arpeggio, ~38s)."""
    bpm = 76
    beat = 60.0 / bpm
    bar = beat * 4
    chords = [
        # (bass, arp[4], melody_notes[(offset_beats, midi, vel)])
        (48, [55, 60, 64, 67], [(0.0, 72, 0.62), (2.0, 74, 0.56), (3.0, 76, 0.64)]),          # C
        (45, [52, 57, 60, 64], [(0.0, 76, 0.58), (1.5, 72, 0.52), (2.5, 71, 0.50)]),          # Am7
        (41, [53, 57, 60, 64], [(0.0, 69, 0.60), (2.0, 72, 0.62), (3.5, 74, 0.55)]),          # Fmaj7
        (43, [50, 55, 59, 64], [(0.0, 76, 0.64), (2.0, 74, 0.58), (3.0, 71, 0.50)]),          # G6
        (40, [52, 55, 59, 62], [(0.0, 72, 0.56), (2.0, 71, 0.52), (3.0, 67, 0.48)]),          # Em7
        (45, [52, 57, 60, 67], [(0.0, 69, 0.58), (1.5, 72, 0.60), (3.0, 76, 0.62)]),          # Am7
        (38, [50, 53, 57, 60], [(0.0, 74, 0.60), (2.0, 72, 0.55), (3.0, 69, 0.52)]),          # Dm7
        (43, [50, 55, 60, 62], [(0.0, 71, 0.58), (2.0, 74, 0.60), (3.5, 72, 0.62)]),          # G7sus4
        # Repeat cycle with lifted upper register for musical variation
        (48, [55, 60, 64, 67], [(0.0, 79, 0.66), (1.5, 76, 0.58), (2.5, 74, 0.54), (3.5, 72, 0.52)]),
        (45, [52, 57, 60, 64], [(0.0, 76, 0.62), (2.0, 79, 0.65), (3.0, 76, 0.56)]),
        (41, [53, 57, 60, 64], [(0.0, 77, 0.63), (1.5, 76, 0.55), (2.5, 72, 0.52)]),
        (43, [50, 55, 59, 62], [(0.0, 74, 0.60), (2.0, 72, 0.54), (3.0, 71, 0.50), (3.5, 72, 0.56)]),
    ]
    total_s = len(chords) * bar + 2.2
    mix = np.zeros((int(SR * total_s), 2), dtype=np.float32)

    for b_idx, (bass, arp, mel) in enumerate(chords):
        t0 = b_idx * bar + 0.2
        add_stereo(mix, synth_felt_piano(bass, dur_s=4.0, vel=0.58, seed=b_idx), t0, pan=-0.25)
        add_stereo(mix, synth_felt_piano(bass + 12, dur_s=3.4, vel=0.38, seed=b_idx + 100), t0 + beat * 0.02, pan=-0.18)
        for i in range(8):
            note = arp[i % len(arp)] + (12 if i >= 4 else 0)
            vel = 0.36 + (0.06 if i % 4 == 0 else 0.0) + (i % 3) * 0.018
            pan = -0.20 + (i / 7.0) * 0.45
            add_stereo(mix, synth_felt_piano(note, dur_s=2.4, vel=vel, seed=b_idx * 10 + i), t0 + i * (beat * 0.5) + (0.012 if i % 2 else 0.0), pan=pan)
        for ob, mn, mv in mel:
            add_stereo(mix, synth_felt_piano(mn, dur_s=2.9, vel=mv, seed=b_idx * 20 + mn), t0 + ob * beat, pan=0.22)
        # Whisper soft pad underneath for warmth
        pad_notes = [bass + 12] + arp[:3]
        add_stereo(mix, synth_warm_pad(pad_notes, dur_s=bar + 0.8, gain=0.075, seed=b_idx), t0, pan=0.0)

    # Final gentle resolving Cmaj9 chord tail
    t_end = len(chords) * bar + 0.2
    for idx, mn in enumerate([48, 55, 64, 67, 72]):
        add_stereo(mix, synth_felt_piano(mn, dur_s=2.6, vel=0.38, seed=900 + idx), t_end + idx * 0.08, pan=-0.2 + idx * 0.1)

    mix = lush_reverb(mix, wet=0.32, decay_s=2.8, seed=11)
    return master_finalize(mix, fade_in_s=0.45, fade_out_s=2.0)


def build_track_2_guitar():
    """02_至善广场·傍晚微风吉他 (G major plucked acoustic guitar, ~38s)."""
    bpm = 84
    beat = 60.0 / bpm
    bar = beat * 4
    # Classic fingerpicking pattern indices across chord strings
    pattern = [(0.0, 0, 0.78), (0.5, 2, 0.52), (1.0, 1, 0.58), (1.5, 3, 0.56),
               (2.0, 0, 0.68), (2.5, 2, 0.50), (3.0, 4, 0.62), (3.5, 3, 0.52)]
    chords = [
        [43, 50, 55, 59, 67],  # G
        [40, 47, 52, 55, 62],  # Em7
        [48, 55, 60, 62, 67],  # Cadd9
        [50, 54, 57, 62, 64],  # Dadd9
        [47, 54, 59, 62, 66],  # Bm7
        [40, 47, 52, 55, 64],  # Em7
        [45, 52, 55, 60, 64],  # Am7
        [50, 54, 57, 60, 66],  # D7
        [43, 50, 55, 59, 67],  # G
        [40, 47, 52, 59, 67],  # Em
        [48, 55, 59, 62, 67],  # Cmaj9
        [50, 54, 57, 62, 67],  # Dsus4/D
        [43, 50, 55, 59, 62],  # G resolution
    ]
    total_s = len(chords) * bar + 2.4
    mix = np.zeros((int(SR * total_s), 2), dtype=np.float32)

    for b_idx, notes in enumerate(chords):
        t0 = b_idx * bar + 0.18
        if b_idx == len(chords) - 1:
            # Gentle strummed ending chord
            for s_i, mn in enumerate(notes):
                add_stereo(mix, synth_acoustic_guitar(mn, dur_s=3.4, vel=0.56 - s_i * 0.04, seed=500 + s_i), t0 + s_i * 0.055, pan=-0.18 + s_i * 0.10)
            break
        for ob, s_idx, vel in pattern:
            mn = notes[s_idx]
            pan = -0.25 + s_idx * 0.13
            add_stereo(mix, synth_acoustic_guitar(mn, dur_s=2.6, vel=vel, seed=b_idx * 12 + s_idx), t0 + ob * beat, pan=pan)
        # Occasional delicate top melody harmonic pluck
        mel_map = {1: (2.0, 67), 3: (2.5, 69), 5: (1.5, 71), 7: (3.0, 67), 9: (2.0, 74), 11: (1.0, 71)}
        if b_idx in mel_map:
            ob, mn = mel_map[b_idx]
            add_stereo(mix, synth_acoustic_guitar(mn, dur_s=2.5, vel=0.46, seed=700 + b_idx), t0 + ob * beat, pan=0.28)
        # Warm soft cello-like pad base
        add_stereo(mix, synth_warm_pad([notes[0] + 12, notes[2]], dur_s=bar + 0.4, gain=0.068, seed=b_idx + 20), t0, pan=-0.05)

    # Very subtle evening breeze bed
    rng = np.random.default_rng(42)
    breeze = rng.standard_normal(mix.shape[0]).astype(np.float32)
    breeze = fft_bandpass(breeze, 180.0, 720.0)
    t = np.arange(mix.shape[0], dtype=np.float32) / SR
    breeze_env = 0.55 + 0.45 * np.sin(2.0 * np.pi * 0.08 * t + 0.5) * np.sin(2.0 * np.pi * 0.03 * t)
    breeze *= breeze_env * 0.018
    mix[:, 0] += breeze * 0.9
    mix[:, 1] += np.roll(breeze, 1800) * 0.9

    mix = lush_reverb(mix, wet=0.28, decay_s=2.3, seed=23)
    return master_finalize(mix, fade_in_s=0.5, fade_out_s=2.1)


def build_track_3_musicbox():
    """03_雪落学海·冬日静谧八音盒 (D major delicate music box + soft winter pad, ~38s)."""
    bpm = 68
    beat = 60.0 / bpm
    bar = beat * 4
    chords = [
        ([50, 57, 62, 66], [(0.0, 78), (0.5, 81), (1.0, 85), (1.5, 86), (2.0, 81), (2.5, 78), (3.0, 76), (3.5, 78)]),   # Dmaj7
        ([47, 54, 59, 62], [(0.0, 74), (0.5, 78), (1.0, 81), (1.5, 83), (2.0, 81), (2.5, 78), (3.0, 74), (3.5, 73)]),   # Bm7
        ([43, 50, 55, 59], [(0.0, 71), (0.5, 74), (1.0, 78), (1.5, 81), (2.0, 79), (2.5, 74), (3.0, 71), (3.5, 74)]),   # Gmaj9
        ([45, 52, 57, 62], [(0.0, 73), (0.5, 76), (1.0, 81), (1.5, 83), (2.0, 81), (3.0, 76), (3.5, 74)]),              # A6sus4
        ([50, 57, 62, 66], [(0.0, 86), (0.5, 85), (1.0, 81), (1.5, 78), (2.0, 76), (2.5, 78), (3.0, 81), (3.5, 85)]),   # Dmaj9
        ([47, 54, 59, 66], [(0.0, 83), (0.5, 81), (1.0, 78), (1.5, 74), (2.0, 78), (2.5, 81), (3.0, 83), (3.5, 86)]),   # Bm9
        ([43, 50, 55, 62], [(0.0, 86), (0.5, 83), (1.0, 81), (1.5, 79), (2.0, 78), (2.5, 74), (3.0, 78), (3.5, 81)]),   # Gmaj7
        ([45, 52, 57, 61], [(0.0, 81), (0.5, 76), (1.0, 73), (1.5, 76), (2.0, 81), (3.0, 85)]),                          # A
        ([50, 57, 62, 66], [(0.0, 86), (1.0, 81), (2.0, 78), (3.0, 85)]),                                                # Dmaj7 resolve
        ([50, 57, 62, 69], [(0.0, 86)]),
    ]
    total_s = len(chords) * bar + 2.8
    mix = np.zeros((int(SR * total_s), 2), dtype=np.float32)

    for b_idx, (pad, chimes) in enumerate(chords):
        t0 = b_idx * bar + 0.25
        add_stereo(mix, synth_warm_pad(pad, dur_s=bar + 1.8, gain=0.14, seed=300 + b_idx), t0, pan=0.0)
        # Soft bass felt piano anchor
        add_stereo(mix, synth_felt_piano(pad[0], dur_s=3.8, vel=0.38, seed=400 + b_idx), t0, pan=-0.12)
        for idx, (ob, mn) in enumerate(chimes):
            pan = float(np.sin(idx * 0.9 + b_idx) * 0.42)
            vel = 0.56 if idx % 2 == 0 else 0.42
            add_stereo(mix, synth_music_box(mn, dur_s=3.5, vel=vel, seed=b_idx * 10 + idx), t0 + ob * beat, pan=pan)
            if b_idx in (4, 5, 6) and idx in (0, 4):
                add_stereo(mix, synth_music_box(mn + 12, dur_s=2.8, vel=0.20, seed=900 + idx), t0 + ob * beat + 0.04, pan=-pan * 0.8)

    mix = lush_reverb(mix, wet=0.44, decay_s=3.4, seed=37)
    return master_finalize(mix, fade_in_s=0.8, fade_out_s=2.4)


def build_track_4_lofi():
    """04_高三晚自习·温柔LoFi伴读 (Warm Rhodes chords + soft brushed beat + gentle rain, ~41s)."""
    bpm = 72
    beat = 60.0 / bpm
    bar = beat * 4
    chords = [
        (41, [53, 57, 60, 64, 67]),  # Fmaj9
        (40, [52, 55, 59, 62, 67]),  # Em7
        (38, [50, 53, 57, 60, 64]),  # Dm9
        (36, [48, 52, 55, 59, 62]),  # Cmaj9
        (41, [53, 57, 60, 64, 69]),  # Fmaj9
        (40, [52, 55, 59, 64, 67]),  # Em7
        (38, [50, 53, 57, 60, 64]),  # Dm9
        (43, [50, 55, 59, 62, 65]),  # G9
        (41, [53, 57, 60, 64, 67]),  # Fmaj9
        (40, [52, 55, 59, 62, 64]),  # Em7
        (38, [50, 53, 57, 60, 64]),  # Dm9
        (36, [48, 52, 55, 59, 64]),  # Cmaj7
    ]
    total_s = len(chords) * bar + 1.8
    mix = np.zeros((int(SR * total_s), 2), dtype=np.float32)

    # Prebuild soft lo-fi kick & brushed snare/hat
    n_k = int(SR * 0.24)
    tk = np.arange(n_k, dtype=np.float32) / SR
    kick = np.sin(2 * np.pi * (48.0 + 78.0 * np.exp(-tk * 26.0)) * tk) * np.exp(-tk * 14.0)
    kick = fft_lowpass(kick, 180.0, slope=2.0) * 0.26

    rng = np.random.default_rng(77)
    n_s = int(SR * 0.14)
    ts = np.arange(n_s, dtype=np.float32) / SR
    snare = fft_bandpass(rng.standard_normal(n_s).astype(np.float32), 650.0, 2600.0) * np.exp(-ts * 22.0) * 0.08
    n_h = int(SR * 0.05)
    th = np.arange(n_h, dtype=np.float32) / SR
    hat = fft_bandpass(rng.standard_normal(n_h).astype(np.float32), 3200.0, 7500.0) * np.exp(-th * 65.0) * 0.042

    for b_idx, (bass, notes) in enumerate(chords):
        t0 = b_idx * bar + 0.15
        # Soft Rhodes chords (on beat 1 and gentle re-voicing on beat 3.5)
        add_stereo(mix, synth_rhodes(notes, dur_s=bar * 0.92, vel=0.68, tremolo_hz=2.1), t0, pan=0.05)
        add_stereo(mix, synth_rhodes(notes[1:], dur_s=beat * 1.4, vel=0.34, tremolo_hz=2.5), t0 + beat * 2.52, pan=-0.12)
        # Warm muted bass
        t_b = np.arange(int(SR * bar * 0.9), dtype=np.float32) / SR
        f_b = midi_to_hz(bass)
        bass_sig = (np.sin(2 * np.pi * f_b * t_b) + 0.25 * np.sin(4 * np.pi * f_b * t_b)) * np.exp(-t_b * 0.72)
        bass_sig[:int(SR * 0.02)] *= np.linspace(0, 1, int(SR * 0.02), dtype=np.float32)
        add_stereo(mix, fft_lowpass(bass_sig, 260.0) * 0.28, t0, pan=0.0)

        # Gentle lazy lo-fi swing groove
        if b_idx < len(chords) - 1:
            add_stereo(mix, kick, t0, pan=0.0)
            add_stereo(mix, kick, t0 + beat * 2.54, pan=0.0, gain=0.72)
            add_stereo(mix, snare, t0 + beat * 1.01, pan=-0.06)
            add_stereo(mix, snare, t0 + beat * 3.01, pan=-0.06, gain=0.92)
            for h_i in range(8):
                swing = 0.045 * beat if (h_i % 2 == 1) else 0.0
                add_stereo(mix, hat, t0 + h_i * 0.5 * beat + swing, pan=0.16, gain=0.75 if h_i % 2 else 1.0)

        # Sparse cozy top melody notes
        mel_seq = [(0.5, 76), (2.0, 74), (3.5, 72)] if b_idx % 2 == 0 else [(1.0, 72), (2.5, 69), (3.5, 71)]
        for ob, mn in mel_seq:
            add_stereo(mix, synth_felt_piano(mn, dur_s=2.0, vel=0.34, seed=600 + b_idx * 5 + mn), t0 + ob * beat, pan=0.22)

    # Cozy late-night distant rain & gentle vinyl warmth
    rain_l = fft_bandpass(rng.standard_normal(mix.shape[0]).astype(np.float32), 450.0, 2900.0) * 0.022
    rain_r = fft_bandpass(rng.standard_normal(mix.shape[0]).astype(np.float32), 420.0, 2800.0) * 0.022
    # Very sparse warm crackle ticks
    for _ in range(int(total_s * 5.5)):
        idx = int(rng.integers(0, mix.shape[0] - 40))
        amp = float(rng.uniform(0.012, 0.036))
        rain_l[idx:idx + 3] += amp
        rain_r[idx:idx + 3] += amp * 0.65
    mix[:, 0] += rain_l
    mix[:, 1] += rain_r

    # Tape-warm master rolloff
    mix = fft_lowpass(mix, 4800.0, slope=1.6)
    mix = lush_reverb(mix, wet=0.26, decay_s=2.1, seed=55)
    return master_finalize(mix, fade_in_s=0.6, fade_out_s=2.0)


def main():
    tracks = [
        (
            "01_襄阳四中·晴日课间钢琴曲.mp3",
            "晴日课间钢琴曲",
            "襄阳四中校园原声",
            "至善四季 · 校园轻音乐",
            "C大调温暖毡音钢琴琶音",
            build_track_1_piano,
            "#f5b963",
        ),
        (
            "02_至善广场·傍晚微风吉他.mp3",
            "至善广场·傍晚微风吉他",
            "襄阳四中校园原声",
            "至善四季 · 校园轻音乐",
            "G大调指弹木吉他与晚风",
            build_track_2_guitar,
            "#e87a4a",
        ),
        (
            "03_雪落学海·冬日静谧八音盒.mp3",
            "雪落学海·冬日静谧八音盒",
            "襄阳四中校园原声",
            "至善四季 · 校园轻音乐",
            "D大调雪夜八音盒与暖弦铺底",
            build_track_3_musicbox,
            "#7cb8f7",
        ),
        (
            "04_高三晚自习·温柔LoFi伴读.mp3",
            "高三晚自习·温柔LoFi伴读",
            "襄阳四中校园原声",
            "至善四季 · 校园轻音乐",
            "Rhodes电钢琴与细雨黑胶伴读",
            build_track_4_lofi,
            "#9b8afb",
        ),
    ]

    manifest = []
    for filename, title, artist, album, mood, builder, accent in tracks:
        print(f"[audio] Synthesizing {filename} ...")
        stereo = builder()
        dur_s = round(stereo.shape[0] / SR, 2)
        out_path = OUT_DIR / filename
        export_mp3(stereo, out_path, title, artist, album)
        manifest.append({
            "id": f"local-{len(manifest) + 1}",
            "title": title,
            "artist": artist,
            "album": album,
            "mood": mood,
            "duration": dur_s,
            "filename": filename,
            "url": f"../audio/{filename}",
            "accent": accent,
            "source": "offline",
        })

    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps({"tracks": manifest}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[audio] Wrote {manifest_path}")


if __name__ == "__main__":
    main()
