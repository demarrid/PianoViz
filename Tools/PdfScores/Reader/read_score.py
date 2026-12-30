"""PDF to isolated PianoViz page cache. No references used during decoding."""
import argparse
from collections import Counter
from pathlib import Path
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
import cv2
import numpy as np
import pymupdf
from pitch import read_page, name_all
from rhythm import symbols, decode, ties
from layout import Ink, staff_space
from fuse import fuse, SCALES
from setup_reader import TARGET

ROOT = Path(__file__).resolve().parents[3]
WORK = ROOT/'Saved/Omr/work'
DIV = 10080


def tag(parent, name, value=None, **attrs):
    node = ET.SubElement(parent, name, attrs)
    if value is not None:
        node.text = str(value)
    return node


def write_bar(m, items, length):
    cursor = 0
    last = None
    for s in sorted(items, key=lambda a: (a.on, not (a.head and a.head.grace), a.row, a.voice, -a.duration, a.x)):
        h = s.head
        if not h or not 0 <= h.midi <= 127:
            continue
        at = round(s.on*DIV)
        duration = max(1, round((s.on+s.duration)*DIV)-at)
        key = (at, s.row, s.voice, duration)
        chord = not h.grace and last == key
        if not chord and at != cursor:
            tag(tag(m, 'forward' if at > cursor else 'backup'), 'duration', abs(cursor-at))
        note = tag(m, 'note', **{'default-x':str(round(s.x,2))})
        if h.grace:
            tag(note, 'grace')
        if chord:
            tag(note, 'chord')
        pitch = tag(note, 'pitch')
        tag(pitch, 'step', 'CDEFGAB'[h.step%7])
        if h.alter:
            tag(pitch, 'alter', h.alter)
        tag(pitch, 'octave', h.step//7+h.shift)
        if not h.grace:
            tag(note, 'duration', duration)
        for kind, enabled in [('stop',s.stop), ('start',s.start)]:
            if enabled:
                tag(note, 'tie', type=kind)
        tag(note, 'voice', 8*s.row+s.voice)
        if h.kind != 'x':
            tag(note, 'type', h.kind)
        for _ in range(h.dots):
            tag(note, 'dot')
        if h.stem in ('up','down'):
            tag(note, 'stem', h.stem)
        tag(note, 'staff', s.row+1)
        last = None if h.grace else key
        cursor = at if h.grace else at+duration
    if cursor < length:
        tag(tag(m, 'forward'), 'duration', length-cursor)


def document(pages, output, mode='dp', curves=True, schedule=None):
    name_all(pages)
    output.mkdir(parents=True, exist_ok=True)
    meter = (4,4)
    number = 0
    for index, page in enumerate(pages,1):
        root = ET.Element('score-partwise', version='4.0')
        layout = tag(tag(root,'defaults'),'page-layout')
        tag(layout,'page-height',page.height)
        tag(layout,'page-width',page.width)
        tag(tag(tag(root,'part-list'),'score-part',id='P1'),'part-name','Piano')
        part = tag(root,'part',id='P1')
        bars = symbols(page)
        if curves:
            ties(page,[s for bar in bars.values() for s in bar])
        bottom = 0
        evidence = []
        for i, sy in enumerate(page.systems):
            sp = sy.staves[0].space
            for j,(left,right) in enumerate(zip(sy.bars, sy.bars[1:])):
                signs = Counter((a,b) for x,a,b,_ in page.meters.get(i,[]) if left-sp <= x < right-sp)
                if signs:
                    meter = signs.most_common(1)[0][0]
                length = 4*meter[0]/meter[1]
                printed = meter
                if schedule and schedule[number][2] > length+.001:
                    length = schedule[number][2]
                    printed = (int(length),4) if length.is_integer() else (int(2*length),8)
                items = bars[i,j]
                strategy, changes = schedule[number][:2] if schedule else (mode,{})
                # Transfers are indexed by the original visual onsets.
                decode(items, sp, 4*meter[0]/meter[1] if changes else length, strategy)
                for s in items:
                    if s.head and not s.head.grace and not s.stop:
                        key = (round(s.on*DIV),s.head.midi)
                        s.on,s.duration = changes.get(key,(s.on,s.duration))
                number += 1
                m = tag(part,'measure',number=str(number))
                if j == 0:
                    pr = tag(m,'print', **{'new-system':'yes'})
                    top = sy.staves[0].mid()-2*sp
                    tag(tag(pr,'system-layout'),'system-distance' if i else 'top-system-distance',round(top-bottom))
                    bottom = sy.staves[-1].mid()+2*sp
                    if len(sy.staves)>1:
                        tag(tag(pr,'staff-layout',number='2'),'staff-distance',round(bottom-top-40*len(sy.staves)))
                a = tag(m,'attributes')
                tag(a,'divisions',DIV)
                fifths = [v for x,v in page.keys[i] if x < right][-1]
                tag(tag(a,'key'),'fifths',fifths)
                ts = tag(a,'time')
                tag(ts,'beats',printed[0])
                tag(ts,'beat-type',printed[1])
                tag(a,'staves',len(sy.staves))
                write_bar(m, items, round(length*DIV))
                evidence.append([dict(x=h.x,y=h.y,midi=h.midi,on=s.on,dur=s.duration,
                    conf=h.conf,values=h.dist,slots=h.slot,staff=h.staff,other=h.others,
                    shift=h.shift,clef=h.clef,grace=h.grace,stop=s.stop,system=i,bar=j)
                    for s in items if (h:=s.head)])
        ET.indent(root)
        ET.ElementTree(root).write(output/f'{index:03}.musicxml', encoding='utf-8', xml_declaration=True)
        (output/f'{index:03}.json').write_text(json.dumps(evidence,default=float))
        print(index,len(evidence),sum(map(len,evidence)),flush=True)


def recognize(pdf, cached=None, device=None):
    if not cached:
        from PIL import Image
        import torch
        torch.set_num_threads(3)
        sys.path.insert(0,str(TARGET/'src'))
        from copisteria.detect import Detector, imgsz_for
        detector = Detector(device=device)
    with pymupdf.open(pdf) as doc:
        for i,p in enumerate(doc,1):
            if cached:
                gray = cv2.imread(str(cached/f'{i:03}.png'),0)
                dets = json.loads((cached/f'{i:03}.fused.json').read_text())
            else:
                z = 3508/max(p.rect.width,p.rect.height)
                pix = p.get_pixmap(matrix=pymupdf.Matrix(z,z),colorspace=pymupdf.csGRAY)
                gray = np.frombuffer(pix.samples,np.uint8).reshape(pix.height,pix.width)
                size = imgsz_for(staff_space(Ink(gray)) or 21,max(gray.shape))
                passes = []
                for scale in SCALES:
                    a,q = detector.prepare(Image.fromarray(gray),round(size*scale/32)*32)
                    passes.append(detector.run_array(a,q,.05))
                dets = fuse(passes)
            yield read_page(gray,dets,supported=True)


def publish(pdf, pages, schedule=None):
    with pdf.open('rb') as f:
        digest = hashlib.file_digest(f,'md5').hexdigest()
    out = ROOT/'Saved/PdfScores'/(digest+'_visual')
    marker = out/'count.txt'
    marker.unlink(missing_ok=True)
    document(pages,out,schedule=schedule)
    if not all(p.heads for p in pages):
        raise ValueError('Empty page, inspect diagnostics before import')
    marker.write_text(str(len(pages)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--cached',type=Path,help='trusted matching page PNG and fused JSON directory')
    parser.add_argument('--device',choices=['cpu','cuda'])
    args = parser.parse_args()
    publish(args.pdf,list(recognize(args.pdf,args.cached,args.device)))

