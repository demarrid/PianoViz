"""Import clock readings through the built PianoViz editor. Labels are new, pinned outputs stay as they are.

  python check_clock.py PIECE ...      publish the reading, run the import, count what arrived"""
import sys
from pathlib import Path
import bench, clock_score
from regress import engine, out, run


def through(name):
    folder = clock_score.publish(name)
    label = 'clock-'+name
    notes, events, _ = run(engine, clock_score.SHEETS/(name+'.pdf'), out, label, ['-ClockScore'])
    ours = bench.load(sorted(folder.glob('*.musicxml')), True)
    theirs = bench.load(out/(label+'.notes'))
    c, why, _ = bench.compare(ours, theirs)
    theirs[0].extend([] for _ in range(len(ours[0])-len(theirs[0])))
    silent = sum(not x and not y for x, y in zip(ours[0], theirs[0]))
    print(name, len(notes.splitlines()), 'notes', len(events.splitlines()), 'events; import equals reading in', c['exact'], 'of', c['bars'], 'bars,', silent, 'more without a new note in either', dict(why), flush=True)


if __name__ == '__main__':
    for name in sys.argv[1:]:
        through(name)
