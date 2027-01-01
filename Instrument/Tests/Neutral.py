"""Neutral must stay exactly the sound Felt had before it could change its sound.

  python Neutral.py -save BIN_FOLDER    render with an earlier build and keep it under Saved/Sound/Reference/wav
  python Neutral.py                     render with Instrument/Bin and compare every sample

The passages use pedals, every old controller, sweeps, dense chords and other instruments. They are made here, not read from recordings."""
import random, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy.io import wavfile

ROOT = Path(__file__).resolve().parents[2]
KEEP = ROOT/'Saved/Sound/Reference/wav'


def piece(seed, seconds, channel=1, density=6, low=28, high=100):
    """Something like piano music: runs, chords, a foot that changes with the harmony."""
    r, rows, t = random.Random(seed), [], .3
    while t < seconds:
        for p in r.sample(range(low, high), r.choice((1, 1, 1, 2, 4, 6))):
            rows += [(t, 0x90 | channel, p, r.randint(18, 120)), (t+r.uniform(.08, 1.4), 0x80 | channel, p, 0)]
        t += r.choice((.5, 1, 1, 2))/density
    for k in range(int(seconds)):
        rows += [(k+.35, 0xb0 | channel, 64, r.choice((127, 90, 60, 40))), (k+1.25, 0xb0 | channel, 64, 0)]
    return rows


def passages():
    out = {'plain': piece(1, 20), 'dense': piece(2, 15, density=14), 'quiet': [(t, s, a, min(b, 45) if s >> 4 == 9 else b) for t, s, a, b in piece(3, 15, density=3)]}
    for cc in (71, 72, 73, 74, 75, 76, 77, 78, 79, 91, 102, 109, 67):
        rows = piece(cc, 8)+[(0, 0xb1, cc, 100)]+[(3+i*.02, 0xb1, cc, abs(127-2*i) if i < 127 else 64) for i in range(128)]
        out[f'cc{cc}'] = rows
    out['centred'] = piece(1, 20)+[(0, 0xb1, cc, 64) for cc in range(71, 80)]
    band = piece(5, 12, density=3)
    for c, program in enumerate((40, 48, 73, 6, 11), 2):
        band += [(0, 0xc0 | c, program, 0)]+piece(20+c, 12, c, 2, 50, 80)
    out['band'] = band+piece(40, 12, 9, 4, 36, 50)+[(5, 0xe1, 0, 80), (6, 0xe1, 0, 64), (7, 0xb1, 121, 0)]
    return {k: sorted(v, key=lambda e: e[0]) for k, v in out.items()}


def render(host, rows, wav, *more):
    txt = wav.with_suffix('.txt')
    txt.write_text(''.join(f'{t:.6f} {s} {a} {b}\n' for t, s, a, b in rows))
    subprocess.run([str(host), '--render', str(txt), str(wav), *map(str, more)], check=True, capture_output=True)
    return wavfile.read(wav)[1]


def main():
    keep = '-save' in sys.argv
    host = (Path(sys.argv[sys.argv.index('-save')+1]) if keep else ROOT/'Instrument/Bin')/'PianoHost.exe'
    folder = KEEP if keep else ROOT/'Saved/Sound/now'
    folder.mkdir(parents=True, exist_ok=True)
    jobs = passages()
    with ThreadPoolExecutor(6) as pool:
        done = dict(zip(jobs, pool.map(lambda kv: render(host, kv[1], folder/f'{kv[0]}.wav'), jobs.items())))
    if keep:
        print(f'kept {len(done)} passages in {folder}'); return 0
    bad = 0
    for name, x in done.items():
        old = wavfile.read(KEEP/f'{name}.wav')[1]
        same = old.shape == x.shape and np.array_equal(old, x)
        bad += not same
        if not same:
            n = min(len(old), len(x)); d = np.abs(old[:n].astype('f8')-x[:n])/2**31
            print(f'{name}: DIFFERENT, {np.count_nonzero(d)} samples, at most {20*np.log10(d.max()+1e-12):.0f} dBFS, first at {np.flatnonzero(d.max(1))[:1]/48000}')
    print(f'{len(done)-bad} of {len(done)} passages identical, {sum(x.size for x in done.values())} samples')
    return bad > 0


if __name__ == '__main__':
    sys.exit(main())
