"""Every reading the networks offer for a page, kept as distributions. Nothing is decided here.

The detector runs at several scales. The evidence network then reads each pass on its own, so a symbol
ends up with up to four independent opinions of its onset, tuplet, voice, chord and tie."""
import gzip, json, os, pickle, sys, time
from pathlib import Path
import numpy as np
from fuse import fuse, SCALES
from layout import Ink, staff_space
from setup_reader import TARGET

ROOT = Path(os.environ.get('VISION_HOME') or Path(__file__).resolve().parents[3])        # the folder that holds Saved. The installed game says where it is
KEEP = ('voice', 'chord', 'tie', 'tup_p', 'onset_beat_p', 'onset_frac_p', 'alter', 'grace', 'dots')


class Engine:
    def __init__(self, device=None):
        import torch
        torch.set_num_threads(3)
        sys.path.insert(0, str(TARGET/'src'))
        from copisteria import read
        from copisteria.detect import Detector, imgsz_for
        from copisteria.paths import EVIDENCE
        self.device = device or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.torch, self.reader, self.size = torch, read, imgsz_for
        if self.device == 'cuda':                      # page sizes vary, unused blocks must not pile up
            torch.cuda.set_per_process_memory_fraction(.2)
        self.detector = Detector(device=self.device)
        self.model = read.load_model(EVIDENCE, self.device)
        self.tell = lambda share: None                       # how much of the page is done

    def passes(self, gray):
        from PIL import Image
        im = Image.fromarray(gray)
        size = self.size(staff_space(Ink(gray)) or 21, max(gray.shape))
        out = []
        for scale in SCALES:
            a, q = self.detector.prepare(im, round(size*scale/32)*32)
            out.append(self.detector.run_array(a, q, .05))
            self.tell(.5*len(out)/len(SCALES))
        return out

    def tokens(self, gray, passes):
        """[[(box, family, real, readings)] per pass]"""
        from PIL import Image
        im = Image.fromarray(gray)
        result = []
        for dets in passes:
            rows = []
            try:
                rd = self.reader.read(dets, im.width, im.height, self.model, self.device, attention=False, image=im)
            except (ValueError, IndexError, RuntimeError) as e:
                print('evidence pass skipped', type(e).__name__, e, flush=True)
                result.append(rows)
                continue
            for i, r in rd.tok.items():
                s = rd.layout.syms[i]
                if s.fam not in ('note', 'rest'):
                    continue
                keep = {k: (r[k]['v'] if isinstance(r[k], dict) else r[k]) for k in KEEP if k in r}
                for k in ('tup_p', 'onset_beat_p', 'onset_frac_p'):
                    if k in keep:
                        keep[k] = np.asarray(keep[k], np.float32)
                rows.append((tuple(s.box), s.fam, r['real']['p'], keep))
            result.append(rows)
            self.tell(.5+.5*len(result)/len(passes))
        return result

    def page(self, gray, passes=None):
        passes = passes or self.passes(gray)
        if self.device == 'cuda' and self.torch.cuda.memory_reserved() > 1.5*2**30:
            self.torch.cuda.empty_cache()
        return dict(shape=gray.shape, dets=fuse(passes), tokens=self.tokens(gray, passes))


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.partial')
    with gzip.open(tmp, 'wb', 3) as f:
        pickle.dump(data, f)
    tmp.replace(path)


def load(path):
    with gzip.open(path, 'rb') as f:
        return pickle.load(f)


CACHE = ROOT/'Saved/Omr/clock/evidence'
OLIMPIC = ROOT/'Saved/Omr/olimpic/x/olimpic-1.0-scanned'


def local_pages(name):
    """Pages with stored multi-scale passes, keyed by piece."""
    from experiments import ranges, dev
    src = 's139' if name in dev else name
    folder = ROOT/'Saved/Omr/work/omr/pages'/src
    numbers = range(ranges[int(name[5:])][0], ranges[int(name[5:])][1]+1) if name in dev else range(1, len(list(folder.glob('???.png')))+1)
    return [folder/f'{i:03}.png' for i in numbers]


def run(kind, part=0, parts=1):
    import cv2
    engine = Engine()
    t = time.monotonic()
    if kind.startswith('olimpic'):
        split = kind.split('-')[1]
        jobs = [(OLIMPIC/(s+'.png'), CACHE/'olimpic'/(s+'.pkl')) for s in (OLIMPIC/f'samples.{split}.txt').read_text().split()]
    else:
        jobs = [(p, CACHE/p.parent.name/(p.stem+'.pkl')) for n in kind.split(',') for p in local_pages(n)]
    done = 0
    for src, dst in jobs[part::parts]:
        if dst.exists():
            continue
        gray = cv2.imread(str(src), 0)
        stored = src.with_suffix('.multi.json')
        save(dst, engine.page(gray, json.loads(stored.read_text()) if stored.exists() else None))
        done += 1
        if done % 50 == 0:
            print(done, round(time.monotonic()-t), flush=True)
    print(kind, part, done, round(time.monotonic()-t), 'seconds', flush=True)


if __name__ == '__main__':
    run(sys.argv[1], *map(int, sys.argv[2:4]))
