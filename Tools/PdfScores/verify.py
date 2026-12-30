"""Exercise the local PianoViz importer and check written notes and playback events."""
import argparse
import math
from pathlib import Path
import subprocess
import tempfile


PROJECT = Path(__file__).resolve().parents[2]


def check_events(data):
    held = {}
    pedal = {}
    previous = 0.0
    count = 0
    for line in data.splitlines():
        stamp, status, pitch, value = line.split()
        t, s, a, b = float(stamp), int(status), int(pitch), int(value)
        if not (math.isfinite(t) and t >= previous and 0 <= a <= 127 and 0 <= b <= 127):
            raise ValueError(f"Invalid playback event {line!r}")
        previous = t
        key = s & 15, a
        if s >> 4 == 9 and b:
            if key in held:
                raise ValueError(f"Overlapping note at {line!r}")
            held[key] = t
            count += 1
        elif s >> 4 in (8, 9):
            if key not in held or held.pop(key) >= t:
                raise ValueError(f"Unpaired note release at {line!r}")
        elif s >> 4 == 11 and a == 64:
            pedal[s] = b >= 64
    if not count or held or any(pedal.values()):
        raise ValueError("Empty playback or unreleased keys or pedal")


def run(engine, source, directory, label, extra=()):
    events = directory / f"{label}.ev"
    notes = directory / f"{label}.notes"
    log = directory / f"{label}.log"
    result = subprocess.run([
        engine / "Binaries/Win64/UnrealEditor-Cmd.exe", PROJECT / "PianoViz.uproject",
        "-run=PianoPerform", f"-Score={source}", f"-Out={events}", f"-Notes={notes}",
        *extra, "-Seed=1", "-nullrhi", "-unattended", "-nosound", "-nosplash", f"-abslog={log}",
    ], cwd=PROJECT, creationflags=subprocess.CREATE_NO_WINDOW, stdout=subprocess.DEVNULL)
    messages = log.read_text(encoding="utf-8-sig", errors="replace")
    warnings = [line.split("LogTemp: Warning: ", 1)[1] for line in messages.splitlines()
                if "LogTemp: Warning: " in line and "LogInit:" not in line]
    for warning in warnings:
        print(f"  {source.name}  {warning}", flush=True)
    if result.returncode or any("Incomplete page" in w or "could not read page" in w for w in warnings):
        raise RuntimeError(f"Import failed or lost music in {source.name}. See {log}")

    written = notes.read_bytes()
    if not written:
        raise ValueError(f"No notes in {notes}")
    for line in written.splitlines():
        bar, offset, duration, pitch = line.split()
        if not (int(bar) >= 0 and 0 <= int(pitch) <= 127 and float(offset) >= -.001
                and math.isfinite(float(offset)) and 0 < float(duration) < math.inf):
            raise ValueError(f"Invalid written note in {notes.name} at {line!r}")
    playback = events.read_bytes()
    if source.suffix.lower() not in (".mid", ".midi"):
        check_events(playback)
    return written, playback, "Recognizing PDF page " in messages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=Path)
    parser.add_argument("--engine", type=Path, default=Path.home() / "Epic Games/UE_5.9/Engine")
    parser.add_argument("--repeat", action="store_true", help="verify deterministic cache hits")
    args = parser.parse_args()
    base = PROJECT / "Saved/PdfChecks"
    base.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="verify-", dir=base))
    print(f"Saving diagnostics to {out}", flush=True)
    for index, path in enumerate(args.sources, 1):
        source = path.resolve(strict=True)
        label = f"{index:02}-{source.stem}"
        notes, events, _ = run(args.engine, source, out, label)
        if args.repeat:
            again, replay, recognized = run(args.engine, source, out, label + "-repeat")
            if recognized or (notes, events) != (again, replay):
                raise RuntimeError(f"Cache miss or changed output for {source.name}")
        print(f"{source.name}  {len(notes.splitlines())} notes  {len(events.splitlines())} events", flush=True)


if __name__ == "__main__":
    main()
