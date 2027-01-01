"""The table of all fitted sounds, and the small files the game offers.

  python ship.py            Neutral against fitted on the half of each recording that the search never heard
  python ship.py -write     also writes Content/Performance/Sounds/<recording>.json for those that are clearly better

A file holds numbers only, never sound. The lid cannot be measured from a recording, so it is marked as a guess."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from scipy import signal
import audition, bench, listen, match, replay, sounds

OUT = bench.ROOT/'Content/Performance/Sounds'
HOST = bench.ROOT/'Instrument/Bin/PianoHost.exe'
SHORT = dict(op10no1ashekenazy='Étude Op. 10 No. 1', op10no1nobuyuki='Étude Op. 10 No. 1', op10no4pollini='Étude Op. 10 No. 4', op23no5wang='Prelude Op. 23 No. 5', op25no5him='Étude Op. 25 No. 5', op35book1oppitz='Paganini, Book 1', op35book2oppitz='Paganini, Book 2',
             op39no6rousseau='Op. 39 No. 6', s139no12lim='Liszt, S. 139 No. 12', s139no4lim='Liszt, S. 139 No. 4', s139no7lim='Liszt, S. 139 No. 7', s139no8lim='Liszt, S. 139 No. 8', s139no8pogolerich='Liszt, S. 139 No. 8', s144no6lubantsyev='Liszt, S. 141 No. 6', v331volodos='Turkish March')


def loudness(path):
    """Of the recording, and of Felt as Neutral playing the same notes, so that the game can compare them fairly."""
    notes, _ = replay.heard(path)
    a = float(notes['event_time'].min()); b = float(min(notes['event_time'].max(), a+150))
    ev = replay.write(replay.events(notes, a, b, 0.), bench.HOME/f'replays/loud-{path.stem}.txt')
    e = bench.Bench('loud-'+path.stem); felt = e.render(ev, '1'); e.close()
    return audition.lufs(listen.samples(path, 48000, 2)[:, int(a*48000):int(b*48000)]), audition.lufs(felt)


def main():
    done = [json.loads(p.read_text('utf8')) for p in sorted(sounds.FITS.glob('*.json'))]
    print(f"{'recording':22}{'Neutral':>9}{'fitted':>8}{'share':>7}   {'pedal heard, Neutral, fitted':30} room")
    for r in done:
        n, f = r['error']['neutral unseen']['total'], r['error']['fitted unseen']['total']
        p = r['pedal']; rooms = ', '.join(f"{h['length']} s" for h in r['room'])
        print(f"{r['name']:22}{n:9.2f}{f:8.2f}{f/n:7.0%}   {p['recording']:.2f} {p['neutral']:.2f} {p['fitted']:.2f}{'':16}{rooms:18}{'' if sounds.better(r) else 'NOT A MATCH: '+', '.join(sounds.faults(r))}")
    if '-write' not in sys.argv:
        return
    good = [r for r in done if sounds.better(r)]
    for r in done:
        (OUT/f"{r['name']}.json").unlink(missing_ok=True)
    weighed = subprocess.check_output([str(HOST), '--weigh']+[r['sound'] for r in good], text=True).split()
    paths = {p.stem: p for p in match.AUDIO.glob('*.m4a')}
    with ThreadPoolExecutor(4) as pool: loud = list(pool.map(loudness, [paths[r['name']] for r in good]))
    for i, (r, w, (theirs, felt)) in enumerate(zip(good, weighed, loud)):
        n, f = r['error']['neutral unseen']['total'], r['error']['fitted unseen']['total']
        out = dict(name=f"{r['who']}, {SHORT[r['name']]}", note=f"{1-f/n:.0%} closer than Neutral. The lid is a guess", recording=r['name'], order=100+i, guessed='the lid',
                   recording_loudness=round(theirs, 2), felt_loudness=round(felt, 2), sound=f"{r['sound']} trim={np.clip(-float(w), -12, 12):.2f}")
        (OUT/f"{r['name']}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False)+'\n', 'utf8')
        print('wrote', out['name'], f"Neutral was {-float(w):+.1f} LU from it, recording {theirs:.1f} LUFS, Felt {felt:.1f}")


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf8', errors='replace')
    main()
