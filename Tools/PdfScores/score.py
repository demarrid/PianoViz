"""Compare written piano note onsets in PianoPerform -Notes output with local MusicXML."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

# 16 steps per quarter, with a one-step tolerance, as in the initial benchmark.
STEPS = 16
PITCH = dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)


def bars(path):
    """Sets of (pitch, time) per bar. Count unisons once, skip grace and tied continuations."""
    result = []

    def add(index, pitch, onset):
        while len(result) <= index:
            result.append(set())
        result[index].add((pitch, round(onset * STEPS)))

    if path.suffix.lower() == ".notes":
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            index, onset, duration, pitch = line.split()
            if int(index) < 0 or float(duration) <= 0:
                raise ValueError(f"Invalid note in {path}")
            add(int(index), int(pitch), float(onset))
        return result

    root = ET.parse(path).getroot()
    if root.tag != "score-partwise":
        raise ValueError(f"Expected partwise MusicXML in {path}")
    for part in root.findall("part"):
        divisions = 1
        for index, measure in enumerate(part.findall("measure")):
            if len(result) <= index:
                result.append(set())
            position = start = 0.0
            for item in measure:
                if item.tag == "attributes":
                    divisions = float(item.findtext("divisions", divisions))
                elif item.tag in ("backup", "forward"):
                    delta = float(item.findtext("duration")) / divisions
                    position = max(0.0, position + (-delta if item.tag == "backup" else delta))
                elif item.tag == "note" and item.find("grace") is None:
                    if item.find("chord") is None:
                        start = position
                        position += float(item.findtext("duration", "0")) / divisions
                    pitch = item.find("pitch")
                    if pitch is None or any(t.get("type") == "stop" for t in
                                            item.findall("tie") + item.findall("notations/tied")):
                        continue
                    key = PITCH[pitch.findtext("step").strip()]
                    key += 12 * (int(pitch.findtext("octave")) + 1)
                    add(index, key + round(float(pitch.findtext("alter", "0"))), start)
    return result


def aligned(reference, read):
    """Order-preserving bar alignment by pitch counts alone, independent of timing."""
    a, b = ([Counter(p for p, _ in bar) for bar in score] for score in (reference, read))
    n, m = len(a), len(b)
    back = [bytearray(m + 1) for _ in range(n + 1)]
    prev = [0.] * (m + 1)
    for i, left in enumerate(a, 1):
        row = [0.] * (m + 1)
        for j, right in enumerate(b, 1):
            overlap = sum(min(count, right.get(key, 0)) for key, count in left.items())
            union = len(reference[i-1]) + len(read[j-1]) - overlap
            match = prev[j-1] + overlap ** 2 / union if overlap else -1
            row[j] = max(prev[j], row[j-1], match)
            back[i][j] = 2 if match == row[j] else int(prev[j] == row[j])
        prev = row
    i, j = n, m
    while i and j:
        direction = back[i][j]
        if direction == 2:
            yield i-1, j-1
        i -= direction != 0
        j -= direction != 1


def compare(reference, read):
    hits = timed = 0
    size = sum(map(len, reference)) + sum(map(len, read))
    if not any(reference):
        raise ValueError("Empty reference")
    for i, j in aligned(reference, read):
        # Match each onset at most once, even for very fast repeated notes.
        available = defaultdict(list)
        for pitch, tick in sorted(read[j], reverse=True):
            available[pitch].append(tick)
        hits += sum((Counter(p for p, _ in reference[i]) & Counter(p for p, _ in read[j])).values())
        for pitch, tick in sorted(reference[i]):
            choices = available[pitch]
            while choices and choices[-1] < tick - 1:
                choices.pop()
            if choices and choices[-1] <= tick + 1:
                choices.pop()
                timed += 1
    return 200 * hits / size, 200 * timed / size


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="PianoPerform .notes or raw partwise MusicXML")
    parser.add_argument("reference", nargs="+", type=Path, help="MusicXML movements in score order")
    args = parser.parse_args()
    ref = [bar for path in args.reference for bar in bars(path)]
    hyp = bars(args.input)
    pitch, beat = compare(ref, hyp)
    print(f"{args.input.name}  bars {len(hyp)}/{len(ref)}  pitch F1 {pitch:.1f}%  pitch + beat F1 {beat:.1f}%")
