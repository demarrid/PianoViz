"""Make Felt's local acoustic bank from isolated CC0 notes by Versilian Studios.
Requires Python 3.10+, numpy, scipy and requests. No network access at run time.
"""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import json
import re
import struct
import time
import urllib.parse

import numpy as np
import requests
from scipy import signal
from scipy.io import wavfile

SOURCES = {
    "VCSL": "7f9e4b50cf48d03092cbcb8091c77bc67cd81409",
    "VSCO-2-CE": "52ceb8232052f43e60090dbdccc6eff7d0252ac2",
}
FOLDERS = {
    "Chordophones/Zithers/Grand Piano, Steinway B/NoSus": 0,
    "Strings/Solo Violin/Arco Vib": 40,
    "Strings/Viola Section/susvib": 41,
    "Strings/Cello Section/susvib": 42,
    "Strings/Solo Contrabass/SusNV": 43,
    "Strings/Violin Section/susVib": 48,
    "Brass/Trumpet/sus": 56,
    "Brass/Tenor Trombone/sus": 57,
    "Brass/Tuba/sus": 58,
    "Brass/F Horn/sus": 60,
    "Woodwinds/Oboe/Sus": 68,
    "Woodwinds/Bassoon/sus": 70,
    "Woodwinds/Clarinet/susLong": 71,
    "Woodwinds/Flute/susNV": 73,
}
RATE = 32000

def notes(cache):
    for repo, rev in SOURCES.items():
        index = cache / (repo + ".json")
        if not index.exists():
            response = requests.get(f"https://api.github.com/repos/sgossner/{repo}/git/trees/{rev}?recursive=1", timeout=60)
            response.raise_for_status()
            index.write_bytes(response.content)
        data = json.loads(index.read_bytes())
        if data["sha"] != rev or data["truncated"]:
            raise ValueError("Unexpected library revision")
        for item in data["tree"]:
            path = item["path"]
            folder, _, name = path.rpartition("/")
            if folder not in FOLDERS or not name.endswith(".wav"):
                continue
            program = FOLDERS[folder]
            if name.endswith("_2.wav") or (program in (57,58,60,70,71) and "_v2_" in name):
                continue
            url = f"https://raw.githubusercontent.com/sgossner/{repo}/{rev}/" + urllib.parse.quote(path)
            yield program, name, url, cache / (item["sha"] + ".wav"), item["size"]

def fetch(note):
    _, name, url, file, size = note
    if file.exists() and file.stat().st_size == size:
        return
    for attempt in range(5):
        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            body = response.content
            if len(body) != size or hashlib.sha1(f"blob {size}\0".encode() + body).hexdigest() != file.stem:
                raise ValueError("Invalid download for " + name)
            file.write_bytes(body)
            return
        except (requests.RequestException, ValueError):
            if attempt == 4:
                raise
            time.sleep(2**attempt)


def identify(program, name):
    letter, sharp, octave = re.search(r"_([A-G])(#?)(\d)_", name).groups()
    # The Steinway and solo violin label middle C as C4. Other folders use C3.
    key = 12 * (int(octave) + (1 if program in (0, 40) else 2))
    key += "C D EF G A B".index(letter) + bool(sharp)
    if program == 0:
        layer = int(re.search(r"_vl(\d)", name)[1]) - 2
    else:
        layer = int("_f.wav" in name or re.search(r"_v[234]", name) is not None)
    return key, layer

def sustain_loop(x):
    # Match the phase of a steady part of the note to the end, then bake a
    # 220 ms equal-power splice, compensating for correlated recordings.
    n = int(.22 * RATE)
    start = int(.64 * RATE)
    mono = x.mean(axis=1)
    tail = mono[-n:]
    ref = mono[start:start+n+RATE//4]
    corr = signal.correlate(ref, tail, mode="valid", method="fft")
    energy = np.cumsum(np.r_[0., ref**2])
    corr /= np.sqrt((energy[n:] - energy[:-n]) * (tail**2).sum() + 1e-18)
    offset = np.argmax(corr)
    start += offset
    t = np.linspace(0, np.pi/2, n)[:, None]
    a, b = np.cos(t), np.sin(t)
    x[-n:] = (x[-n:] * a + x[start:start+n] * b) / np.sqrt(1 + 2 * a * b * max(0., corr[offset]))
    return start + n

def bake(job):
    program, name, _, file, _ = job
    key, layer = identify(program, name)
    rate, raw = wavfile.read(file)
    raw = raw[:rate * (14 if program == 0 else 6)]
    x = raw.astype(np.float64) / (1 << (raw.itemsize*8 - 1))
    if x.ndim == 1:
        x = np.column_stack([x, x])
    x = signal.resample_poly(x, RATE, rate, axis=0)
    hz = 440 * 2**((key - 69)/12)
    hp = signal.butter(3, min(100, hz*.48), "highpass", fs=RATE, output="sos")
    x = signal.sosfilt(hp, x, axis=0)
    if not program:
        # Let each hammer and its natural double decay through without a loop.
        x = x[:int(RATE * np.clip(19 - key*.17, 3, 13))]
        n = min(RATE, len(x)//3)
        x[-n:] *= np.linspace(1, 0, n)[:, None]
        x[:24] *= np.linspace(0, 1, 24)[:, None]
        loop = 0
        rms = np.sqrt((x[:RATE//6]**2).mean())
    else:
        frame = RATE//100
        rms10 = np.sqrt((x[:len(x)//frame*frame].reshape(-1, frame*2)**2).mean(axis=1))
        level = np.percentile(rms10, 65)
        # Keep the bow/breath onset, shorten the pre-roll of slow section samples.
        lead = max(0, np.argmax(rms10 > level*.53) - (8 if program < 50 else 4))
        x = x[min(lead, 75)*frame:]
        x = x[:min(RATE*4, int(len(x)*.80))]
        if len(x) < RATE*1.5:
            raise ValueError(name + " too short for sustain loop")
        x[:256] *= np.linspace(0, 1, 256)[:, None]
        loop = sustain_loop(x)
        rms = np.sqrt((x[RATE//5:]**2).mean())
    peak = np.max(abs(x))
    scale = .94 / peak
    pcm = np.rint(x * (32767 * scale)).astype("<i2")
    # Store the trim rather than clipping the transient during RMS matching.
    header = struct.pack("<BBBBIIf", program, key, layer, 0, len(x), loop, 1 / (scale*rms))
    return header + pcm.tobytes()

def pack(out, jobs):
    tmp = out.with_suffix(".partial")
    with tmp.open("wb") as f, ThreadPoolExecutor(4) as pool:
        f.write(struct.pack("<8sII", b"FELTPCM1", RATE, len(jobs)))
        for block in pool.map(bake, jobs):
            f.write(block)
    tmp.replace(out)
    print(out, out.stat().st_size)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("Felt.bank"))
    parser.add_argument("--fetch-only", action="store_true")
    args = parser.parse_args()
    args.cache.mkdir(parents=True, exist_ok=True)
    jobs = list(notes(args.cache))
    print(len(jobs), "notes,", sum(x[4] for x in jobs)//1000000, "MB unprocessed", flush=True)
    with ThreadPoolExecutor(6) as pool:
        for i, _ in enumerate(pool.map(fetch, jobs)):
            if i % 25 == 0:
                print(f"{i+1}/{len(jobs)}", flush=True)
    if not args.fetch_only:
        pack(args.out, jobs)

if __name__ == "__main__":
    main()
