"""Map a Vision take to a local performance. Only timestamps return to Unreal."""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import numpy as np
from scipy import ndimage, signal, fft

RATE, HOP = 12000, 120           # one observation every 10 ms
KEYS = np.arange(21, 109)


def features(samples):
    """Piano fundamentals with harmonic support, plus broadband attack strength."""
    if len(samples) < RATE // 2 or not np.isfinite(samples).all() or np.max(abs(samples)) < 1e-5:
        raise ValueError("No usable audio. Choose a performance with piano sound.")
    size = 1536
    frames = np.lib.stride_tricks.sliding_window_view(
        np.pad(samples, size // 2), size)[::HOP]
    window = signal.windows.hann(size).astype("f")
    bins = np.arange(2049) * RATE / 4096
    frequencies = 440 * 2 ** ((KEYS - 69) / 12)
    # Soft triangular filters retain slightly detuned notes, including the low register.
    filters = np.zeros((len(KEYS), len(bins)), dtype="f")
    for harmonic, weight in [(1, 1), (2, .45), (3, .24)]:
        hz = frequencies[:, None] * harmonic
        shape = np.maximum(0, 1 - abs(bins - hz) / np.maximum(9, hz * .045))
        filters += weight * shape / np.maximum(1, shape.sum(axis=1, keepdims=True))
    energy = np.empty((len(frames), len(KEYS)), dtype="f")
    for i in range(0, len(frames), 512):
        spectrum = abs(fft.rfft(frames[i:i+512] * window, n=4096))
        energy[i:i+512] = spectrum @ filters.T
    level = np.linalg.norm(energy, axis=1)
    gate = np.percentile(level, 98)
    if gate < .0001:
        raise ValueError("Audio is mostly silent.")
    energy = np.log1p(25 * energy / gate)
    rise = np.maximum(0, energy - np.pad(energy, ((4, 0), (0, 0)), mode="edge")[:-4])
    attack = np.linalg.norm(rise, axis=1)
    attack /= max(.01, np.percentile(attack, 95))
    # Reject silence while leaving short introductions for the subsequence search.
    active = np.flatnonzero(level > gate * .04)
    start, end = max(0, active[0] - 30), active[-1] + 30
    pitches = energy + rise * 1.8
    pitches /= np.maximum(.25, np.linalg.norm(pitches, axis=1, keepdims=True))
    return pitches[start:end], attack[start:end], start


def analyse(path, directory):
    info = path.stat()
    key = hashlib.sha256(f"v1|{path.resolve()}|{info.st_size}|{info.st_mtime_ns}".encode()).hexdigest()
    cache = directory / (key + ".npz")
    if cache.exists():
        try:
            with np.load(cache, allow_pickle=False) as f:
                return f["pitches"], f["attack"], int(f["start"])
        except (OSError, ValueError, KeyError):
            pass
    # Preserve the audio offset in a video container. Never open network inputs.
    cmd = [os.environ.get("VISION_FFMPEG") or "ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file,pipe",
           "-i", str(path), "-map", "0:a:0", "-af", "aresample=async=1:first_pts=0",
           "-ac", "1", "-ar", str(RATE), "-f", "f32le", "pipe:1"]
    data = subprocess.run(cmd, capture_output=True)
    if data.returncode:
        raise ValueError("No readable soundtrack. Use Background for silent video.")
    pitches, attack, start = features(np.frombuffer(data.stdout, "<f4"))
    with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
        np.savez_compressed(tmp, pitches=pitches, attack=attack, start=start)
    os.replace(tmp.name, cache)
    return pitches, attack, start


def groups(notes):
    times, chords = [], []
    for t, pitch in notes:
        if not 21 <= pitch <= 108:
            continue
        if not times or t - times[-1] > .032:
            times.append(t)
            chords.append(np.zeros(len(KEYS), dtype="f"))
        chords[-1][int(pitch) - 21] = 1.
    if len(times) < 3:
        raise ValueError("Match needs at least three separate piano attacks.")
    return np.array(times), np.array(chords)


def coarse(times, chords, audio):
    """Subsequence DTW. Each path step spans 1:1, 1:2 or 2:1 frames."""
    span = times[-1] - times[0]
    # Bound matrix size even for a long movement. Use similar frame counts at
    # different tempi, but don't stretch the score to fill long intros or applause.
    stride = max(5, (len(audio) + 1999) // 2000)
    m = (len(audio) + stride - 1) // stride
    n = int(np.clip(span * 100 / stride + 1, max(3, .55*m), min(2200, 1.5*m)))
    if m < 4 or n < 3:
        raise ValueError("The recording is too short to match.")
    reference = np.zeros((n, len(KEYS)), dtype="f")
    idx = np.rint((times - times[0]) * (n-1) / span).astype(int)
    np.maximum.at(reference, idx, chords)
    # Let a struck pitch influence the following frames, just like a ringing key.
    reference = signal.lfilter([1.], [1., np.exp(-stride / 20) * -1], reference, axis=0)
    reference /= np.maximum(.02, np.linalg.norm(reference, axis=1, keepdims=True))
    sampled = ndimage.uniform_filter1d(audio, stride, axis=0)[::stride]
    sampled /= np.maximum(.1, np.linalg.norm(sampled, axis=1, keepdims=True))
    similarity = reference.astype("f") @ sampled.T
    costs = np.full((n+2, m+2), np.inf, dtype="f")
    costs[1, 1:] = np.arange(m+1) * .035
    back = np.zeros((n, m), dtype="b")
    for i, row in enumerate(similarity):
        local = 1 - row
        choices = np.array([costs[i+1, 1:-1] + local,
                            costs[i+1, :-2] + local + .08,
                            costs[i, 1:-1] + 2*local + .12])
        costs[i+2, 2:] = choices.min(axis=0)
        back[i] = choices.argmin(axis=0)
    i, j = n-1, int(np.argmin(costs[-1, 2:] + np.arange(m)[::-1]*.025))
    path = []
    while i >= 0 and j >= 0:
        path.append((i, j))
        step = back[i, j]
        i, j = i - (2 if step == 2 else 1), j - (2 if step == 1 else 1)
    x, y = np.array(path[::-1]).T
    return np.interp((times-times[0]) * (n-1)/span, x, y*stride)


def match(notes, audio, attack, start):
    times, chords = groups(notes)
    guess = coarse(times, chords, audio)
    # Estimate the local tempo over multiple attacks. A repeated note often
    # blurs into the previous chord in the coarse alignment.
    smoothed = ndimage.gaussian_filter1d(np.diff(guess), 2)
    local_tempo = smoothed / ndimage.gaussian_filter1d(np.diff(times), 2)
    # Snap each chord to a nearby attack using its own pitches. A second path
    # search penalizes sudden local tempo changes and disallows reversed attacks.
    radius = max(25, min(120, len(audio)//1000))
    offsets = np.arange(-radius, radius+1)
    candidates = np.rint(guess).astype(int)[:, None] + offsets
    chords /= np.linalg.norm(chords, axis=1, keepdims=True)
    back = np.empty(candidates.shape, dtype=np.int16)
    support = np.empty(candidates.shape, dtype="f")
    for i, row in enumerate(candidates):
        at = row.clip(0, len(audio)-1)
        pitch = audio[(at + 3).clip(max=len(audio)-1)] @ chords[i]
        support[i] = pitch
        score = 2*pitch + 1.15*attack[at].clip(max=1.3) - .42*(offsets/radius)**2
        score[(row < 0) | (row >= len(audio))] = -np.inf
        if i:
            delta = row[:, None] - candidates[i-1]
            expected = max(2, local_tempo[i-1] * (times[i] - times[i-1]))
            transition = prev - .42 * abs(delta-expected) / (expected+6)
            transition[delta < 2] = -np.inf
            back[i] = transition.argmax(axis=1)
            score += transition.max(axis=1)
        prev = score
    if not np.isfinite(prev.max()):
        raise ValueError("Timing mismatch. Check the score and the performance.")
    chosen = [prev.argmax()]
    for row in back[:0:-1]:
        chosen.append(row[chosen[-1]])
    indices = np.arange(len(times)), chosen[::-1]
    confidence = np.median(support[indices])
    if confidence < .20:
        raise ValueError("Weak pitch match. Check the piece, tuning and repeats.")
    return np.column_stack([times, (start + candidates[indices]) / 100.])


if __name__ == "__main__":
    media, source, output = map(Path, sys.argv[1:])
    try:
        notes = np.loadtxt(source, ndmin=2)
        points = match(notes, *analyse(media, output.parent))
        np.savetxt(output, points, fmt="%.8f")
    except FileNotFoundError:
        sys.exit("Check FFmpeg and the selected file.")
    except (ValueError, OSError) as error:
        sys.exit(str(error))
