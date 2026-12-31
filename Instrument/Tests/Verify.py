"""Regression checks for the Unreal commandlet and the JUCE VST3. No audio device."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import math
import subprocess
import tempfile
import wave
from pathlib import Path

import numpy as np


def metrics(wav):
    with wave.open(str(wav)) as f:
        assert (f.getnchannels(), f.getsampwidth(), f.getframerate()) == (2, 3, 48000)
        peak = total = frames = 0
        while chunk := f.readframes(48000):
            b = np.frombuffer(chunk, np.uint8).reshape(-1, 3).astype(np.int32)
            raw = (b[:, 2] << 24) | (b[:, 1] << 16) | (b[:, 0] << 8)
            audio = raw / 2147483648.
            peak = max(peak, np.max(np.abs(audio)))
            total += np.dot(audio, audio)
            frames += len(audio) // 2
    assert .0001 < peak < .901, (wav, peak)
    return f"{frames/48000:.2f} s, peak {20*math.log10(peak):.2f} dBFS, RMS {10*math.log10(total/frames/2):.2f} dBFS"


def check(events, wav):
    rows = []
    for line in Path(events).read_text().splitlines():
        t, status, a, b = line.split()
        rows.append((float(t), int(status), int(a), int(b)))
    keys, pedal, played = {}, {}, []
    prev = 0
    for t, status, a, b in rows:
        assert prev <= t and math.isfinite(t) and 0 <= a <= 127 and 0 <= b <= 127
        prev = t
        key = (status & 15, a)
        if status >> 4 == 9:
            assert key not in keys and b, (t, key)
            keys[key] = t
            played.append((t, status, a, b))
        elif status >> 4 == 8:
            assert key in keys and t > keys.pop(key), (t, key)
        elif status >> 4 == 11 and a == 64:
            pedal[status] = b >= 64
    assert not keys and not any(pedal.values()) and played
    vel = [r[3] for r in played]
    if events.stem == "replay-Straight":
        assert rows == [(0,176,64,127),(0,144,60,37),(.5,128,60,0),
                        (.5,144,64,99),(1.5,128,64,0),(1.5,176,64,0)]
    if events.stem == "marks-Straight":
        piano = [r for r in played if r[1] == 145]
        # 33 written attacks including grace. The ornaments add 34 strokes in even 32nds, and the turn starts a step higher.
        strokes = lambda a, b: [(round(r[0]*76/60, 3), r[2]) for r in piano if a <= round(r[0]*76/60, 3) < b]
        assert strokes(8, 10) == [(8 + k/8, 81 if k % 2 else 79) for k in range(15)]       # trill
        assert strokes(10, 11) == [(10, 81), (10.125, 79), (10.25, 81)]                    # mordent
        assert strokes(11, 11.8) == [(11, 84), (11.125, 83), (11.25, 81), (11.375, 83)]    # turn
        assert strokes(20, 22) == [(20 + k/8, 76) for k in range(16)]                      # tremolo
        assert len(played) == 33 + 14 + 2 + 3 + 15
        assert all(abs(piano[i][0] - i*60/76) < 1e-7 for i in range(4))
        assert [r[3] for r in piano[:4]] == [49]*4
        assert not any(s == 178 and a == 1 for t,s,a,b in rows)
    if events.stem == "marks-ML":
        assert (0,193,0,0) in rows and (0,194,40,0) in rows
        piano = [r for r in played if r[1] == 145]
        releases = [r for r in rows if r[1] == 129]
        assert releases[0][0]-piano[0][0] < .6*(releases[1][0]-piano[1][0])
        assert piano[3][3] > piano[0][3] and piano[7][3] > piano[4][3]
        assert sum(s == 178 and a == 1 for t,s,a,b in rows) > 12
        assert sum(s == 177 and a == 64 and b > 0 for t,s,a,b in rows) == 2
        assert len(piano) >= 40
        assert [a for t,s,a,b in rows if s == 194] == [40, 45, 40]
        assert [b for t,s,a,b in rows if s == 177 and a == 67] == [127, 0]
        assert [b for t,s,a,b in rows if s == 178 and a == 105] == [1, 0]
    print(events.stem, len(played), "notes, velocity", min(vel), "to", max(vel), metrics(wav), flush=True)
    return rows


def block_chords(path):
    # A timing exercise. Exactly aligned chord attacks, then a pedal between strikes.
    track = bytearray()
    for i in range(8):
        track.extend(bytes((0, 176, 64, 127)))
        for pitch in (48, 60, 67, 72):
            track.extend(bytes((0, 144, pitch, 76)))
        for pitch in (48, 60, 67, 72):
            track.extend(bytes((96 if pitch == 48 else 0, 128, pitch, 0)))
        track.extend(bytes((0, 176, 64, 0)))
    track.extend(bytes((0, 255, 47, 0)))
    path.write_bytes(b"MThd\0\0\0\6\0\0\0\1\0\x60MTrk" + len(track).to_bytes(4, "big") + track)


def compare(src, straight, ml):
    if src.suffix != ".mid":
        return
    # The same keys come up and every controller goes through the same values. The foot may lag behind the hand.
    for key in {(s,a) for t,s,a,b in straight+ml if s != 144}:
        assert [b for t,s,a,b in straight if (s,a) == key] == [b for t,s,a,b in ml if (s,a) == key], key
    raw = [(t,a,b) for t,s,a,b in straight if s == 144]
    played = [(t,a,b) for t,s,a,b in ml if s == 144]
    assert sorted(a for t,a,b in raw) == sorted(a for t,a,b in played)
    assert [t for t,a,b in raw] != [t for t,a,b in played]
    assert [b for t,a,b in raw] != [b for t,a,b in played]
    if src.stem == "chords":
        assert len(raw) == 32 and all(t == (i//4)*.5 and b == 76 for i,(t,a,b) in enumerate(raw))
        for i in range(0, len(played), 4):
            group = played[i:i+4]
            assert 0 < group[-1][0] - group[0][0] < .03
            touch = {p:v for t,p,v in group}
            assert touch[72] > touch[60]
        assert len(set(b for t,a,b in played if a == 72)) >= 3


def main():
    here = Path(__file__).resolve().parent
    project = here.parent.parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=Path.home() / "Epic Games/UE_5.9/Engine")
    parser.add_argument("--cached", action="store_true", help="also check recognized PDF scores")
    args = parser.parse_args()
    host = project / "Instrument/Bin/PianoHost.exe"
    bank = host.parent / "Felt.vst3/Contents/Resources/Felt.bank"
    assert bank.is_file() and bank.stat().st_size > 1000000, "Acoustic bank missing"
    def run(*cmd):
        subprocess.run(cmd, check=True, creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL)
    run(host, "--check")
    scores = [here / "marks.musicxml", here / "replay.mid"]
    if args.cached:
        scores.extend(sorted((project / "Saved/PdfScores").glob("*.musicxml")))
    with tempfile.TemporaryDirectory() as temp:
        chords = Path(temp) / "chords.mid"
        block_chords(chords)
        scores.insert(2, chords)
        def verify(src):
            def perform(name, *options):
                events = Path(temp) / (src.stem + "-" + name + ".txt")
                run(args.engine / "Binaries/Win64/UnrealEditor-Cmd.exe", project / "PianoViz.uproject",
                    "-run=PianoPerform", "-Score=" + str(src), "-Out=" + str(events), "-Seed=1",
                    "-nullrhi", "-unattended", "-nosound", "-nosplash", "-DisablePython", *options)
                return events

            performances = {}
            for mode in ("Straight", "ML"):
                events = perform(mode, "-" + mode)
                wav = events.with_suffix(".wav")
                run(host, "--render", events, wav)
                performances[mode] = check(events, wav)
            compare(src, performances["Straight"], performances["ML"])
            if src.stem in ("marks", "replay"):
                mode = "ML" if src.stem == "marks" else "Straight"
                assert perform("default").read_bytes() == (Path(temp) / (src.stem + "-" + mode + ".txt")).read_bytes()
            if src == chords:
                neutral = perform("neutral", "-ML", "-Humanize=0", "-Expression=0")
                assert neutral.read_bytes() == (Path(temp) / "chords-Straight.txt").read_bytes()
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(verify, scores))


if __name__ == "__main__":
    main()
