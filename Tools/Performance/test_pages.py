"""Speeds read from the page: what counts as a metronome mark, what a word means, and the scores that once went wrong."""
import sys
import cv2
import numpy as np
import pages, score as sc

failed = 0


def check(name, good, more=''):
    global failed
    failed += not good
    print('ok   ' if good else 'FAIL ', name, more)


# Page numbers and fingerings as text recognition returns them. "72 (104)" once made S.137 No. 8 four times too slow.
for text in ('6 (38)', '72 (104)', '(63) 31', '3 [51', '(n) 39', 'a (150)', 'too (132)', '2 (164', '(178)', '8(42)', '80'):
    check(f'no speed in {text!r}', pages.metronome(text) is None)
for text, want in (('Presto. (J = 88.)', 88), ('= 140', 140), ('(J -108)', 108), ('Allegro. (J 176.)', 176), ('[J=841', 84), ('Presto [J-1601', 160), ('Allegro [J -112-1161', 114), ('Lento 76 1', 76)):
    check(f'speed in {text!r}', pages.metronome(text) == want, str(pages.metronome(text)))

# The equals sign in the ink, for a number that came back without it.
page = np.full((120, 300), 255, np.uint8)
cv2.putText(page, '80', (120, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.4, 0, 3)
word = ('80', 120, 48, 56, 34)
check('a number alone', pages.equals(page, word, 1.) is None)
page[58:61, 92:112] = 0
check('one line is a dash', pages.equals(page, word, 1.) is None)
page[67:70, 92:112] = 0
check('two lines are an equals sign', pages.equals(page, word, 1.) is not None)

# Words: meter, how many notes there are, and what weakens them.
check('presto in 6/8 with few notes counts dotted quarters', pages.pace(168, (6, 8), 3) == 252)
check('presto in 6/8 full of notes counts quarters', pages.pace(168, (6, 8), 6) == 168)
check('non troppo presto is slower', pages.pace(168, (2, 4), 4, 'Non troppo presto') == 126)
check('no hand plays faster than 17 a second', pages.pace(168, (2, 4), 8)*8/60 < 17.01)

# The scores themselves, where they are at hand.
wanted = {'s137musikalische': {8: (150, 185), 11: (45, 60)}, 's137': {8: (150, 185)}, 's139': {8: (165, 180), 12: (45, 55)}, 'op10no1': {1: (170, 180)}, 'finalproject': {1: (78, 82)}}
for name, numbers in wanted.items():
    pdf = sc.SHEETS/f'{name}.pdf'
    if not pdf.exists() or not pages.OUT.joinpath(f'{sc.digest(pdf)}.json').exists():
        continue
    key = sc.digest(pdf); s = sc.load(key); pngs = pages.images(pdf, key, name)
    lines, places = pages.lines_of(pages.recognise(pngs, key), pngs, s), pages.Places(s)
    words, signs = pages.tempos(s, lines, pngs, places), pages.marks(s, sc.evidence(key, name), places, pages.ties(s))
    pieces = pages.structure(s, lines, signs, words, places, name)[0]['pieces']
    for n, (lo, hi) in numbers.items():
        got = pieces[n-1]['tempo'] if n <= len(pieces) else 0
        check(f'{name} piece {n}', lo <= got <= hi, f'{got:.0f}')
print('all passed' if not failed else f'{failed} failed')
sys.exit(bool(failed))
