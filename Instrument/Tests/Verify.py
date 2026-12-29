"""Regression checks for the Unreal commandlet and the JUCE VST3. No audio device."""
import argparse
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
    if events.stem == "replay":
        assert rows == [(0,176,64,127),(0,144,60,37),(.5,128,60,0),
                        (.5,144,64,99),(1.5,128,64,0),(1.5,176,64,0)]
    if events.stem == "marks":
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
        for src in scores:
            events = Path(temp) / (src.stem + ".txt")
            wav = events.with_suffix(".wav")
            run(args.engine / "Binaries/Win64/UnrealEditor-Cmd.exe", project / "PianoViz.uproject",
                "-run=PianoPerform", "-Score=" + str(src), "-Out=" + str(events), "-Seed=1",
                "-nullrhi", "-unattended", "-nosound", "-nosplash")
            run(host, "--render", events, wav)
            check(events, wav)


if __name__ == "__main__":
    main()
