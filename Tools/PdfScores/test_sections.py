"""Check that part of a score plays exactly what those bars of the whole file hold."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import tempfile


PROJECT = Path(__file__).resolve().parents[2]


def variable(n):
    out = [n & 127]
    while n := n >> 7:
        out.insert(0, n & 127 | 128)
    return bytes(out)


def midi():
    """Six bars of 4/4. The tempo changes in bar 3 and the pedal is held from bar 2 to 5."""
    q = 480
    events = [(0, b"\xff\x51\x03" + (500000).to_bytes(3, "big")), (0, b"\xff\x58\x04\x04\x02\x18\x08"),
              (0, b"\xc0\x05"), (0, b"\xb0\x07\x50"), (9 * q, b"\xff\x51\x03" + (750000).to_bytes(3, "big")),
              (5 * q, b"\xb0\x40\x7f"), (18 * q, b"\xb0\x40\x00")]
    for beat in range(24):
        events += [(beat * q, bytes([0x90, 60 + beat % 12, 80])), (beat * q + q // 2, bytes([0x80, 60 + beat % 12, 0]))]
    events += [(6 * q, b"\x90\x24\x5a"), (14 * q, b"\x80\x24\x00")]      # rings over two bar lines
    events.sort(key=lambda e: (e[0], e[1][0] >> 4 == 9))
    track, last = b"", 0
    for tick, data in events:
        track += variable(tick - last) + data
        last = tick
    track += b"\x00\xff\x2f\x00"
    return b"MThd" + bytes([0, 0, 0, 6, 0, 0, 0, 1]) + q.to_bytes(2, "big") + b"MTrk" + len(track).to_bytes(4, "big") + track


def musicxml():
    """Four bars. The key and tempo are written once, and a note is tied from bar 2 into bar 3."""
    def note(step, octave, length, tie=""):
        ties = "".join(f'<tie type="{t}"/>' for t in tie.split())
        tied = "".join(f'<tied type="{t}"/>' for t in tie.split())
        return (f"<note><pitch><step>{step}</step><octave>{octave}</octave></pitch><duration>{length}</duration>{ties}"
                f"<voice>1</voice><type>{'half' if length == 2 else 'quarter'}</type><staff>1</staff>"
                f"{'<notations>' + tied + '</notations>' if tied else ''}</note>")
    first = ("<attributes><divisions>1</divisions><key><fifths>-2</fifths></key><time><beats>4</beats><beat-type>4</beat-type></time></attributes>"
             '<direction><direction-type><dynamics><ff/></dynamics></direction-type><sound tempo="90"/></direction>')
    bars = [first + note("C", 5, 2) + note("D", 5, 2), note("E", 5, 2) + note("G", 5, 2, "start"),
            note("G", 5, 2, "stop") + note("A", 5, 2), note("F", 5, 2) + note("C", 5, 2)]
    return ('<?xml version="1.0" encoding="UTF-8"?><score-partwise version="4.0"><part-list><score-part id="P1"><part-name>Piano</part-name></score-part></part-list>'
            '<part id="P1">' + "".join(f'<measure number="{i}">{b}</measure>' for i, b in enumerate(bars, 1)) + "</part></score-partwise>").replace("><", ">\n<").encode()   # the reader wants line breaks


def run(engine, folder, source, label, *section):
    notes, events, log = (folder / f"{label}.{end}" for end in ("notes", "ev", "log"))
    code = subprocess.run([
        engine / "Binaries/Win64/UnrealEditor-Cmd.exe", PROJECT / "PianoViz.uproject", "-run=PianoPerform",
        f"-Score={source}", f"-Out={events}", f"-Notes={notes}", "-Straight", "-nullrhi", "-unattended", "-nosound",
        "-nosplash", f"-abslog={log}", *section], cwd=PROJECT, creationflags=subprocess.CREATE_NO_WINDOW,
        stdout=subprocess.DEVNULL).returncode
    if code:
        return code, [], []
    read = lambda path: [tuple(map(float, line.split())) for line in path.read_text().splitlines()]
    return 0, read(notes), read(events)


def on(event):
    return int(event[1]) >> 4 == 9 and event[3] > 0


def released(events):
    held, pedal = set(), 0
    for _, status, pitch, value in events:
        if on((0, status, pitch, value)):
            held.add(pitch)
        elif int(status) >> 4 in (8, 9):
            held.discard(pitch)
        elif int(status) >> 4 == 11 and pitch == 64:
            pedal = value
    return not held and pedal < 64


def near(a, b):
    return len(a) == len(b) and all(abs(x - y) < 2e-3 for p, q in zip(a, b) for x, y in zip(p, q))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=Path.home() / "Epic Games/UE_5.9/Engine")
    args = parser.parse_args()
    base = PROJECT / "Saved/PdfChecks"
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="sections-", dir=base))
    (folder / "study.mid").write_bytes(midi())
    (folder / "study.musicxml").write_bytes(musicxml())
    jobs = {"mid": ("study.mid",), "mid-all": ("study.mid", "-Bars=1-99"), "mid-1-2": ("study.mid", "-Bars=1-2"),
            "mid-3-4": ("study.mid", "-Bars=3-4"), "mid-5-6": ("study.mid", "-Bars=5-6"), "mid-none": ("study.mid", "-Bars=40-50"),
            "xml": ("study.musicxml",), "xml-1-2": ("study.musicxml", "-Bars=1-2"), "xml-3-4": ("study.musicxml", "-Bars=3-4")}
    with ThreadPoolExecutor(3) as pool:
        started = {name: pool.submit(run, args.engine, folder, folder / job[0], name, *job[1:]) for name, job in jobs.items()}
        done = {name: job.result() for name, job in started.items()}

    failed = []

    def check(name, passed):
        print(("ok    " if passed else "FAIL  ") + name, flush=True)
        if not passed:
            failed.append(name)

    _, whole, played = done["mid"]
    check("whole MIDI has every note", len(whole) == 25 and sum(map(on, played)) == 25)
    check("a range past the end is the whole file", done["mid-all"][1:] == (whole, played))
    check("a range outside the file is refused", done["mid-none"][0] != 0)
    attacks = 0
    # Bar 3 starts at 4 s. Bar 5 starts after one beat at 120 and seven at 80.
    for first, last, start in ((1, 2, 0.), (3, 4, 4.), (5, 6, 4.5 + 7 * .75)):
        code, notes, events = done[f"mid-{first}-{last}"]
        name = f"MIDI bars {first}-{last}"
        check(f"{name}: written notes", near([(n[0], n[1], n[3]) for n in notes],
              [(n[0] - first + 1, n[1], n[3]) for n in whole if first <= n[0] + 1 <= last]))
        length = {1: 4., 3: 5.75, 5: 6.}[first]
        check(f"{name}: attacks keep their timing", near([(e[0], e[2], e[3]) for e in events if on(e)],
              [(e[0] - start, e[2], e[3]) for e in played if on(e) and start - 1e-3 <= e[0] < start + length - 1e-3]))
        check(f"{name}: everything is released in time", released(events) and events[-1][0] <= length + 1e-3)
        check(f"{name}: program and volume are set", any(e[0] == 0 and int(e[1]) >> 4 == 12 and e[2] == 5 for e in events)
              and any(e[0] == 0 and int(e[1]) >> 4 == 11 and e[2] == 7 and e[3] == 80 for e in events))
        attacks += sum(map(on, events))
    check("the sections together play every attack once", attacks == 25)
    check("a pedal held over the cut stays down", any(e[0] == 0 and int(e[1]) >> 4 == 11 and e[2] == 64 and e[3] == 127 for e in done["mid-3-4"][2]))

    _, whole, played = done["xml"]
    check("whole MusicXML joins the tie", len(whole) == 7)
    _, first, events = done["xml-1-2"]
    check("MusicXML bars 1-2: the tie stops at the cut", near(first, [(0, 0, 2, 72), (0, 2, 2, 74), (1, 0, 2, 76), (1, 2, 2, 79)]))
    check("MusicXML bars 1-2: everything is released", released(events))
    _, second, events = done["xml-3-4"]
    check("MusicXML bars 3-4: the tied note is struck", near(second, [(0, 0, 2, 79), (0, 2, 2, 81), (1, 0, 2, 77), (1, 2, 2, 72)]))
    times = [e[0] for e in events if on(e)]
    loud = [e[3] for e in events if on(e)]
    check("MusicXML bars 3-4: the tempo carries over", len(times) == 4 and abs(times[1] - times[0] - 120 / 90) < 2e-3)
    check("MusicXML bars 3-4: the dynamic carries over", loud and max(e[3] for e in played if on(e)) - max(loud) <= 3)
    print(f"Diagnostics are in {folder}")
    if failed:
        raise SystemExit(f"{len(failed)} checks failed")


if __name__ == "__main__":
    main()
