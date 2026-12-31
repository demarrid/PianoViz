"""Recordings as features. The files themselves are only ever read."""
import hashlib, json, os, subprocess
from pathlib import Path
import numpy as np
from scipy import fft, signal
import score as sc

RATE, HOP = 16000, 160                                    # 10 ms
LOW, KEYS = 21, 88
VERSION = 1


def identity(path):
    """Contents name a recording, so moving or renaming it loses nothing."""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()[:20]


def samples(path, rate=RATE, channels=1):
    out = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-i', str(path), '-map', '0:a:0',
                          '-af', 'aresample=async=1:first_pts=0', '-ac', str(channels), '-ar', str(rate), '-f', 'f32le', 'pipe:1'], capture_output=True)
    if out.returncode:
        raise ValueError(f'No readable sound in {Path(path).name}')
    x = np.frombuffer(out.stdout, '<f4')
    return x.reshape(-1, channels).T if channels > 1 else x


def tags(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration:format_tags=title,artist,album', '-of', 'json', str(path)], capture_output=True)
    f = json.loads(out.stdout or b'{}').get('format', {})
    return {**{k.lower(): v for k, v in f.get('tags', {}).items()}, 'duration': float(f.get('duration', 0))}


def _filters(size, detune=0.):
    hz = np.arange(size//2+1)*RATE/size
    centres = 440*2**((np.arange(LOW, LOW+KEYS)-69+detune)/12)
    # Triangles one semitone to each side, never narrower than the window can resolve.
    wide = np.maximum(centres*(2**(1/12)-1), 1.6*RATE/4096)
    f = np.maximum(0, 1-abs(hz-centres[:, None])/wide[:, None])
    return (f/np.maximum(1e-6, f.sum(1, keepdims=True))).astype('f')


def spectrum(x, size=4096, detune=0.):
    """Loudness of each semitone, 100 times a second."""
    pad = np.pad(x, size//2)
    frames = np.lib.stride_tricks.sliding_window_view(pad, size)[::HOP]
    w = signal.windows.hann(size).astype('f')
    F = _filters(size, detune).T
    out = np.empty((len(frames), KEYS), 'f')
    for i in range(0, len(frames), 1024):
        out[i:i+1024] = abs(fft.rfft(frames[i:i+1024]*w, workers=4))@F
    return out


def tuning(x):
    """How far the piano stands from A = 440, in semitones."""
    size = 16384
    n = min(240, max(1, len(x)//size))
    at = np.linspace(0, max(1, len(x)-size), n).astype(int)
    s = np.zeros(size//2+1)
    for a in at:
        block = x[a:a+size]
        if len(block) == size:
            s += np.log1p(100*abs(fft.rfft(block*np.hanning(size)))/(np.abs(block).max()+1e-4)/size*50)
    hz = np.arange(len(s))*RATE/size
    peaks, _ = signal.find_peaks(s, prominence=np.std(s)*.3)
    peaks = peaks[(hz[peaks] > 180) & (hz[peaks] < 2200)]
    if not len(peaks):
        return 0.
    k = s[peaks]
    p = 69+12*np.log2(hz[peaks]/440)
    mean = np.angle(np.sum(k*np.exp(2j*np.pi*p)))/(2*np.pi)
    return float(np.clip(mean, -.5, .5))


def features(path):
    """dict(level (frames, 88), loud (frames,), detune), computed once."""
    key = identity(path)
    cache = sc.HOME/'audio'/f'{key}.v{VERSION}.npz'
    if cache.exists():
        with np.load(cache) as f:
            return {k: f[k] for k in f.files}, key
    x = samples(path)
    if len(x) < RATE or np.abs(x).max() < 1e-4:
        raise ValueError(f'{Path(path).name} is silent')
    d = tuning(x)
    level = spectrum(x, detune=d)
    short = np.sqrt(np.add.reduceat(x.astype('f8')**2, np.arange(0, len(x), HOP))/HOP)[:len(level)]
    out = dict(level=level.astype(np.float16) if level.max() < 6e4 else level, loud=short.astype('f'), detune=np.float32(d))
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix('.tmp.npz')
    np.savez_compressed(tmp, **out)
    os.replace(tmp, cache)
    return out, key


def outline(level, stride=10):
    """Compressed, attack-weighted pitch picture at a coarser rate, unit length per frame. Also how much sounds."""
    e = level.astype('f')
    gate = np.percentile(np.linalg.norm(e, axis=1), 95)
    e = np.log1p(30*e/max(gate, 1e-9))
    rise = np.maximum(0, e-np.pad(e, ((5, 0), (0, 0)), mode='edge')[:-5])
    n = len(e)//stride
    take = lambda a: a[:n*stride].reshape(n, stride, -1)
    a = take(e).mean(1)+1.5*take(rise).max(1)
    a = np.maximum(0, a-.6*a.mean(1, keepdims=True))      # broadband sound carries no pitch
    size = np.linalg.norm(a, axis=1)
    return a/np.maximum(.15*np.percentile(size, 90)+1e-9, size)[:, None], size


def partials():
    """What a struck key adds at each semitone of `spectrum`: rows are keys."""
    out = np.zeros((KEYS, KEYS), 'f')
    for k in range(KEYS):
        for h in range(1, 9):
            p = k+12*np.log2(h)+.0001*h*h*12
            for q in (int(np.floor(p)), int(np.floor(p))+1):
                if q < KEYS:
                    out[k, q] += max(0, 1-abs(p-q))/h**.9*(.55 if h == 1 and k < 20 else 1)
    return out
