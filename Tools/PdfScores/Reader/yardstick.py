"""Round-two benchmark policy, not reader logic. Never consulted by the application."""
import bench


def expanded_bars(reading):
    """Offer the actual playback of detected tremolos as an alternative to their written events."""
    import clock
    import clock_score
    out = []
    for written, events in zip(reading['bars'], reading['info']['events']):
        pairs = list(clock_score.tremolos(events))
        if not pairs:
            out.append(written)
            continue
        removed, notes = set(), []
        for a, b, strokes in pairs:
            if a.staff != b.staff:
                continue
            for q in (a, b):
                removed.update((round(q.on/clock.Q*48), h.midi) for h in q.heads)
            for at, duration, chord in strokes:
                q = (a, b)[chord]
                notes.extend(bench.Note(at/clock.Q, duration/clock.Q, h.midi, (q.staff, str(q.voice)),
                                        (0, str(q.staff))) for h in q.heads)
        notes += [n for n in written if (round(n.on*48), n.pitch) not in removed]
        unique = {}
        for n in notes:
            k = round(n.on*48), n.pitch
            if k not in unique or n.dur > unique[k].dur:
                unique[k] = n
        bar = bench.Bar(sorted(unique.values()))
        bar.small = getattr(written, 'small', ())
        out.append(bar)
    if len(out) != len(reading['bars']):
        raise ValueError('Tremolo alternatives must cover exactly the written bars')
    return out


def compare(ref, hyp, alternatives, scope=False):
    """One order-preserving alignment. Select a full-bar representation only if it improves exactness.

    An expanded bar may not be pieced together with its written alternative. Silent reference measures
    are ineligible for exact-bar coverage; extra attacks still count in the ordinary note metrics.
    """
    R, _ = ref
    H, HL = hyp
    if len(H) != len(alternatives):
        raise ValueError('Inconsistent alternative coverage')
    alignment = bench.align(R, H, alternatives) if any(a != b for a, b in zip(H, alternatives)) else bench.align(R, H)
    selected = list(H)
    for i, a, j, b in alignment:
        if (a, b) != (1, 1) or H[j] == alternatives[j]:
            continue
        # Evaluate with exactly this bar pairing; do not let a new alignment hide extra notes.
        aligned = [(0, 1, 0, 1)]
        C, _, _ = bench.compare(([R[i]], [1]), ([H[j]], [1]), aligned=aligned)
        A, _, _ = bench.compare(([R[i]], [1]), ([alternatives[j]], [1]), aligned=aligned)
        if A['exact'] > C['exact']:
            selected[j] = alternatives[j]
    C, why, per = bench.compare(ref, (selected, HL), scope, aligned=alignment)
    silent = {i for i, bar in enumerate(R) if not bar}
    C['silent_ref'] = len(silent)
    C['bars'] -= len(silent)
    C['exact'] -= sum(i in silent and a == b == 1 and notes == read == tight
                      for i, a, j, b, notes, read, _, tight in per)
    return C, why, per
