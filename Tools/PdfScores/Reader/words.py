"""The printed words of a page: headings, tempo, expression.

Windows reads the text (words.ps1, part of the system, nothing leaves the computer). What it finds is kept only when it is
made of words that musicians write, so lyrics, page numbers and misread notes stay out. Without that recognizer a page
simply has no words."""
import difflib, json, os, re, subprocess, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2
import numpy as np
import pdfpages
import sweep

TERMS = set("""
adagietto adagio affettuoso affrettando agitato alla allargando allarg allegramente allegretto allegrezza allegro andante andantino
animando animato animez appassionato apassionato ardito arioso arpeggiando assai attacca ballo battuta bravura brillante brio briosamente
burlesco cadenza calando calmando calmato calme calmo cantabile cantando cantilena canto cantus capriccio capriccioso cede cedez celere
coda col colla comodo corda corde corale crescendo cresc cres crescen deciso declamato decrescendo decresc decres delicatamente delicatissimo delicato destra
devoto diminuendo dimin dim distinto dolce dolcemente dolcissimo dolciss dolente doloroso doppio douce doucement doux drammatico
due elegante eleganza energia energico espansivo espressione espressivo espress espr eroico expressif feroce fine finale flebile
forte fortissimo forza fuoco furioso gaio gavotte giocoso giocosamente gioviale giusto glissando gliss gracioso grandioso grave gravita grazia
grazioso harmonioso impetuoso incalzando innocente intimo intermezzo introduzione introduction istesso lacrimoso lamentando
lamentoso langsam languendo languido largamente larghetto larghissimo largo lebhaft legatissimo legatiss legato legg leggero leggieramente leggierissimo
leggiero leise lent lento lentement lesto liberamente linke loco lontano lugubre lunga lungo lusingando maestoso maestro maggiore majeur mancando
marcatissimo marcato marc marcia martellato massig marziale melodia melodie melodioso meno menuet menuetto mesto mezza mezzo mineur minore minuetto
misterioso misura mit mobile moderato moderement modere molto morendo mormorando mosso moto mouvement mouv naturale nobile nobilmente
non notturno obbligato ossia ostinato ottava parlando passionato passione patetico pathetique pausa pedal pedale pedali perdendo
perdendosi pesante piacere piacevole piangendo pianissimo piano pietoso plus poco poi polacca pomposo portamento portando precipitando
precipitato presque pressez prestissimo presto prima primo principale quasi quieto rallentando rallent rallentare rall rapido rapidamente rapide rasch recitativo recit
religioso repetizione replica retenu ricochet rigore rinforzando rinf rinforz risoluto ritardando ritard ritenendo ritenuto riten rit ritmico robusto rubato ruhig
sanft scherzando scherzo scherz scherzoso schnell sciolto secco seconda secondo segno segue sehr semplice sempre sensibile sentimento
senza serioso sforzando siciliano silenzio simile simili sim sin sinistra slargando slentando smorzando smorz soave solenne solo sonore sonoro sopra
sordino sordini sordina sospirando sostenuto sosten sost sotto spianato spirito spiritoso staccatissimo staccato stacc strepitoso stretto
stringendo string subito suave sul superius tanto tema tempo tempestoso tenerezza teneramente tenero tenute tenuto thema thema tosto tranquillo
tranquillamente tranq traurig tre trem tremolando tremolo trill trio triste tristezza troppo tumultuoso tutta tutte tutti una unis var variation variations variazione veloce velocissimo velociss velocemente vibrato
vigoroso vite vivace vivacissimo vivamente vivo voce volante volta volti wie zart zeitmass etwas langsamer schneller breit bewegt innig massig lebhafter
finale rondo sonata sonate allemande bourree courante sarabande gigue polonaise mazurka valse waltz walzer nocturne etude prelude preludio fuga fugue impromptu ballade barcarolle berceuse
slow slowly fast faster slower lively gently softly smoothly held broadly expressively sustained quietly
""".split())
SMALL = set("""a al ad ed e i il in la le lo l o un uno con de del della delle dell di et en er per più piu ma mio che ben bene fz sf mf mp pp ff p f m g d s
i ii iii iv v vi vii viii ix x xi xii no nr op und nicht zu so the and with un peu au dal ds dc ten t c s hand hd""".split())
SPECIAL = [re.compile(p, re.I) for p in (r'^m\s?[.,]?\s?[dgs]\s?[.,]?$', r'^[lr]\s?[.,]\s?h\s?[.,]?$', r'^d\s?\.\s?[cs]\s?\.?$', r'^ten\.$', r'^ad\s+lib(?:itum)?\.?$', r'^var\s?\.?\s?[ivxl\d]+\s?\.?$')]
PEDAL = re.compile(r'^[pbrfq&£%]{0,3}ed\s?[.,]?$', re.I)


def cleaned(m, staves, sp):
    """(picture, scale): dark on white, without the staves and the large shapes, so that words between the staves stand free."""
    clear = sweep.bare(m, staves, sp)
    n, label, stat, _ = cv2.connectedComponentsWithStats(clear, connectivity=8)
    keep = (stat[:, 2] <= 9*sp) & (stat[:, 3] <= 3.4*sp) & ((stat[:, 3] >= .12*sp) | (stat[:, 2] <= 2*sp))
    keep[0] = False
    a = keep[label]
    down = np.arange(a.shape[0])[:, None]
    for s in staves:
        x = np.arange(int(max(0, s.x0)), int(min(a.shape[1], s.x1)))
        top = np.interp(x, s.x, s.top)
        a[:, x] &= ~((down > top-.25*sp) & (down < top+4.25*sp))
    k = float(np.clip(40/sp, 1, 2.2))
    return cv2.resize(np.uint8(255*(1-a)), None, fx=k, fy=k, interpolation=cv2.INTER_CUBIC), k


def recognize(pngs, pages, cache, ink):
    """[[[(text, l, t, r, b)]]] for each picture: its lines and their words. Read once and kept.

    Every page is read twice, as it is and cleaned. The second reading only adds what the first passed over."""
    pngs = [Path(p) for p in pngs]
    new = [(p, page) for p, page in zip(pngs, pages) if page.systems and not cache(p).exists()] if os.name == 'nt' else []
    script = Path(__file__).with_name('words.ps1')

    def run(part):
        with tempfile.TemporaryDirectory() as temp:
            files, scales = [], []
            for i, (p, page) in enumerate(part):
                staves = [s for sy in page.systems for s in sy.staves]
                im, k = cleaned(ink(p, page), staves, float(np.median([s.space for s in staves])))
                pdfpages.keep(Path(temp)/f'{i}.png', im)
                files += [p, Path(temp)/f'{i}.png']; scales.append(k)
            try:
                r = subprocess.run(['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(script), *map(str, files)],
                                   capture_output=True, timeout=30+10*len(files), creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                rows = [json.loads(q)['lines'] for q in r.stdout.decode('utf-8-sig').splitlines() if q.startswith('{')]
            except (OSError, subprocess.TimeoutExpired, ValueError, KeyError):
                return
            if r.returncode or len(rows) != len(files):
                return
        for i, (p, _) in enumerate(part):
            sized = lambda lines, k: [[[w[0]]+[round(v*k) for v in w[1:]] for w in line] for line in lines]
            first, second = sized(rows[2*i], getattr(part[i][1], 'zoom', 1.) or 1.), sized(rows[2*i+1], 1/scales[i])
            dst = cache(p)
            dst.parent.mkdir(parents=True, exist_ok=True)
            spare = dst.with_suffix(f'.{os.getpid()}.tmp')
            spare.write_text(json.dumps([first, second]), encoding='utf-8')
            spare.replace(dst)
    if new:
        with ThreadPoolExecutor(4) as pool:
            list(pool.map(run, [new[i:i+8] for i in range(0, len(new), 8)]))
    kept = []
    for p in pngs:
        try:
            kept.append(json.loads(cache(p).read_text(encoding='utf-8')))
        except (OSError, ValueError):
            kept.append([[], []])
    return kept


def spelled(token):
    """The musical word a token stands for, with small slips of the recognizer mended, or None."""
    bare = token.strip('.,:;-–—_()[]"„“”\'!*').lower()
    plain = bare.translate(str.maketrans('àáâäèéêëìíòóôöùúûüçß', 'aaaaeeeeiioooouuuucs'))
    if plain in TERMS:
        return token
    if len(plain) >= 5 and plain.isalpha():
        near = difflib.get_close_matches(plain, TERMS, 1, .87)
        if near:
            fixed = near[0]
            lead = token[:len(token)-len(token.lstrip('("„'))]
            tail = token[len(token.rstrip('.,:;)"')):]
            return lead+(fixed.upper() if token.isupper() else fixed.capitalize() if token.lstrip('("„')[:1].isupper() else fixed)+tail
    return None


SHORT = set('cresc cres decresc decres dim dimin rit ritard riten rall rallent accel espress espr scherz sost sosten marc stacc legg smorz rinf rinforz string allarg sim ten trem'.split())


def tidy(text):
    """Small slips at the ends of words: a comma for the full stop of an abbreviation, o tempo."""
    text = re.sub(r'\b[o0]( tempo\b)', r'a\1', text, flags=re.I)
    text = re.sub(r'\ba tem[a-z]\b', 'a tempo', text)
    text = re.sub(r'([A-Za-z]+)[,;.]*[,;][,;.]*(?=\s|$)', lambda m: m[1]+('.' if m[1].lower() in SHORT else ',' if m.end() < len(m.string) else ''), text)
    return re.sub(r'[\s\-–—_]+$', '', text)


def numbered(line):
    """VAR. and its number as one heading, with the letters a recognizer takes for the strokes of a Roman number."""
    out, i = [], 0
    while i < len(line):
        w = line[i]
        m = re.match(r'^(var)([.,\-]?)(.*)$', w[0], re.I)
        if m and (w[0].isupper() or w[0][:4].isupper() or m[3]) and not re.match(r'^(var)i[aeoé]', w[0], re.I):
            rest, box = m[3], w[1:]
            if not rest and i+1 < len(line) and len(line[i+1][0]) < 8:
                i += 1
                rest = line[i][0]
                box = [box[0], min(box[1], line[i][2]), line[i][3], max(box[3], line[i][4])]
            roman = rest.strip('.,:;- ')
            if roman and not roman.isdigit() or roman and set(roman) == {'1'}:
                roman = ''.join({'l': 'I', '1': 'I', '!': 'I', '|': 'I', 'i': 'I', 'v': 'V', 'x': 'X', '*': 'X', 'r': 'I', 'n': 'II', 'u': 'II', 'D': ''}.get(c, c.upper()) for c in roman)
            if re.match(r'^(X{0,3})(IX|IV|V?I{0,3})$|^\d+$', roman):
                out.append([' '.join(q for q in (m[1]+'.', roman+'.' if roman else '') if q), *box])
                i += 1
                continue
        out.append(w); i += 1
    return out


def joined(lines, sp):
    """Pieces of one printed line that the recognizer took for lines of their own."""
    rest, out = sorted((list(line) for line in lines if line), key=lambda q: q[0][1]), []
    for line in rest:
        for q in out:
            a, b = q[-1], line[0]
            if -.3*sp < b[1]-a[3] < 1.5*sp and min(a[4], b[4])-max(a[2], b[2]) > .5*min(a[4]-a[2], b[4]-b[2]):
                q += line
                break
        else:
            out.append(line)
    return out


def printed(both, sp):
    """Phrases of the first reading, and those of the second that stand where the first has none."""
    first, second = (phrases(q, sp) for q in both)
    apart = lambda a, b: all(min(v[3], w[3]) <= max(v[1], w[1]) or min(v[4], w[4]) <= max(v[2], w[2]) for v in a for w in b)
    return first+[q for q in second if all(apart(q[1], o[1]) for o in first)]


def phrases(lines, sp):
    """[(text, box, share of known words)] of neighbours on one line that musicians would write."""
    out = []
    for line in joined(lines, sp):
        runs, run = [], []
        for w in line:
            if run and w[1]-run[-1][3] > 1.7*sp:
                runs.append(run); run = []
            run.append(w)
        for run in runs+[run]:
            run = numbered(run)
            tokens = [w[0] for w in run]
            text = ' '.join(tokens)
            if any(p.match(text) for p in SPECIAL):
                out.append((text, run))
                continue
            known = [spelled(t) for t in tokens]
            low = [t.strip('.,:;-()').lower() for t in tokens]
            fits = [k is not None or q in SMALL for k, q in zip(known, low)]
            while run and not fits[0]:
                run, known, low, fits = run[1:], known[1:], low[1:], fits[1:]
            while run and not fits[-1]:
                run, known, low, fits = run[:-1], known[:-1], low[:-1], fits[:-1]
            # letters of dynamics at the ends are signs of their own
            while run and low[0] in ('p', 'f', 'pp', 'ff', 'mf', 'mp', 'sf', 'fz', 'fp', 'm', 's', 'g', 'd') and known[0] is None and len(run) > 1:
                run, known, low, fits = run[1:], known[1:], low[1:], fits[1:]
            if not run or not any(known) or sum(fits) < .75*len(fits):
                continue
            if all(k is None or q in ('non', 'mit', 'sin', 'wie', 'solo', 'due', 'tre', 'fine', 'held', 'slow', 'alla', 'col', 'fast', 'the', 'poi', 'plus', 'lent', 'vite', 'canto') for k, q in zip(known, low)) \
                    and not (low == ['fine'] or low == ['solo'] or low == ['lent'] or low == ['vite']):
                continue
            out.append((tidy(' '.join(k or t for k, t in zip(known, [w[0] for w in run]))), run))
    return out


def style(mask, box):
    """(italic, bold) from the slant of the letters and the weight of their strokes."""
    l, t, r, b = (int(v) for v in box)
    a = (mask[max(0, t):b, max(0, l):r] > 0).astype(np.uint8)
    if a.shape[0] < 6 or a.shape[1] < 6 or not a.any():
        return False, False
    h, w = a.shape
    best = []
    for lean in (0, .1, .2, .3, .4):
        m = np.float32([[1, lean, 0], [0, 1, 0]])                # a letter that leans right becomes upright
        q = cv2.warpAffine(a*255, m, (w+int(.4*h)+1, h)).astype(np.float32).sum(0)/255
        best.append(float((np.diff(q)**2).sum()))
    inner = cv2.distanceTransform(a, cv2.DIST_L2, 3)
    thick = float(np.percentile(inner[inner > 0], 92))*2/h
    return int(np.argmax(best)) >= 2, thick > .17
