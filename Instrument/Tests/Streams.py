"""The sound must never change the playing: the game plays a score offscreen with several sounds, in Straight and in ML, and
everything it tells the instrument about notes, strength, time and pedal has to be the same, byte for byte.

  python Streams.py SCORE [SECONDS=14]        Unreal Editor closed. Writes to Saved/Sound/streams"""
import os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GAME = Path.home()/'Epic Games/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe'
OUT = ROOT/'Saved/Sound/streams'
TONE = {71, 72, 73, 74, 75, 76, 77, 78, 79, 91}              # the tone controllers of a style, which a chosen sound replaces
SOUNDS = {'nothing chosen': None, 'Neutral': 'neutral', 'church': 'church', 'worn out': '1 age=1 lid=0 room=0 distance=0.6 era=1'}


def run(job):
    ml, name, seconds, score = job
    wire = OUT/f"{'ml' if ml else 'straight'}-{name.replace(' ', '-')}.txt"
    wire.unlink(missing_ok=True)
    line = [str(GAME), str(ROOT/'PianoViz.uproject'), '-game', '-RenderOffscreen', '-PreviewFrame', f'-PreviewAt={seconds}', '-nosound', '-NoMIDI', '-unattended', '-nosplash',
            '-windowed', '-ResX=640', '-ResY=360', '-UseFixedTimeStep', '-FPS=60', f'-ProbeScore={score}', '-ProbePlayback', f'-ProbeUseML={ml}', f'-ProbeWire={wire}', f'-log=Streams{ml}{name.replace(" ", "")}.log']
    if SOUNDS[name]: line.append(f'-ProbeSound={SOUNDS[name]}')
    subprocess.run(line, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=170)
    return wire


def read(wire):
    """What was said about the playing, and what was said about the sound. Times are counted from the start of the music."""
    play, tone, voice, origin = [], [], [], None
    for row in wire.read_text('utf8').splitlines():
        t, kind, *rest = row.split(None, 2)
        rest = rest[0] if rest else ''
        if kind == 'V': voice.append(rest); continue
        if kind == 'S' and origin is None: origin = float(t)
        if kind == 'E':
            at, status, a, b = rest.split()
            if int(status) >> 4 == 11 and int(a) in TONE: tone.append(rest); continue
        play.append((kind, rest))
    return play, tone, voice


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    score = os.path.abspath(sys.argv[1]); seconds = sys.argv[2] if len(sys.argv) > 2 else '14'
    jobs = [(ml, n, seconds, score) for ml in (0, 1) for n in SOUNDS]
    with ThreadPoolExecutor(3) as pool: wires = list(pool.map(run, jobs))
    bad = 0
    for ml in (0, 1):
        mine = [(j[1], read(w)) for j, w in zip(jobs, wires) if j[0] == ml]
        base = mine[0][1][0]
        # How long a run went on differs by a frame or two. What both heard must agree.
        for name, (play, tone, voice) in mine:
            n = min(len(play), len(base)); same = play[:n] == base[:n]
            notes = sum(k == 'E' and r.split()[1].startswith('14') for k, r in play)
            good = same and notes > 20 and (not SOUNDS[name] or all(r.split()[3] in ('64', '50') for r in tone)); bad += not good
            print(f"{'ML' if ml else 'Straight':9}{name:16}{n:5} events, {notes} notes, {'identical' if same else 'DIFFERENT'}; {len(tone)} tone controllers; sound told: {voice[-1] if voice else 'nothing'}{'' if good else '   FAILED'}")
    print('PASS' if not bad else f'{bad} FAILED')
    sys.exit(bad > 0)
