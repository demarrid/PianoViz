"""Prepare a selected reading from visual symbols and an independent timing proposal."""
import argparse
import tempfile
import numpy as np
from hybrid import model, candidates_from
from read_score import ROOT, WORK, document, publish, recognize
from pathlib import Path
from setup_reader import TARGET
import pymupdf
import sys
import json


def choose(pages, stock, folder):
    for mode in ('dp','equal','values'):
        document(pages,folder/mode,mode)
    weights = np.array(json.loads(model.read_text())['weights'])
    result = []
    from meter_probe import consensus
    data = list(candidates_from(folder,stock))
    voted = consensus(data)
    # A single crowded measure cannot change the meter. Keep one length
    # throughout a run where more than one bar supports the longer reading.
    i = 0
    while i < len(data):
        end = i+1
        while end<len(data) and voted[end]==voted[i] and abs(data[end][2]-data[i][2])<.001:
            end += 1
        old = data[i][2]
        if voted[i]<=old or sum(any(old<=z.on<voted[i] for z in data[j][0][3]) for j in range(i,end))<2:
            voted[i:end] = [old]*(end-i)
        i = end
    for (opts,features,length),length_vote in zip(data,voted):
        length = length_vote
        k = int(np.argmax(features@weights))
        # The experiment scores candidates before serialization. Reject invalid
        # bar endpoints and crossed assignments for the actual import.
        selected = opts[k]
        transfer = {}
        if k==3:
            # Keep valid monotone anchors. Interpolate skipped columns
            # rather than rejecting an entire bar for a single crossing.
            seq = sorted(set(h.on for h in opts[0]))
            by_time = {h.on:z for h,z in zip(opts[0],selected)}
            anchor = []
            for i,t in enumerate(seq):
                u = by_time[t].on
                if 0 <= u < length and (not anchor or u>anchor[-1][1]):
                    anchor.append((i,u))
            if anchor:
                if anchor[0][0]>0 and anchor[0][1]>0:
                    anchor.insert(0,(0,0))
                anchor.append((len(seq),length))
                indices,times = zip(*anchor)
                mapped = dict(zip(seq,np.interp(range(len(seq)),indices,times)))
                for h,z in zip(opts[0],selected):
                    u = float(mapped[h.on])
                    transfer[round(h.on*10080),h.pitch] = (u,min(length-u,z.dur))
        result.append((['dp','equal','values','dp'][k],transfer,length))
    return result


def prepare(pdf,pages,stock):
    if len(stock)!=len(pages):
        raise ValueError('Expected one timing proposal per page')
    with tempfile.TemporaryDirectory(dir=ROOT/'Saved') as tmp:
        schedule = choose(pages,stock,Path(tmp))
        publish(pdf,pages,schedule)


def from_pdf(pdf):
    """Create both proposals in a fresh directory. Limit inference to one page at a time."""
    import torch
    torch.set_num_threads(3)
    sys.path.insert(0,str(TARGET/'src'))
    from copisteria import read, pipeline
    from copisteria.paths import EVIDENCE
    device = 'cuda' if torch.cuda.is_available() else 'cpu'
    model = read.load_model(EVIDENCE, device)
    pages = list(recognize(pdf,device=device))
    with tempfile.TemporaryDirectory(dir=ROOT/'Saved') as tmp, pymupdf.open(pdf) as doc:
        files = []
        for i,page in enumerate(doc,1):
            z = 3508/max(page.rect.width,page.rect.height)
            png = Path(tmp)/f'{i:03}.png'
            page.get_pixmap(matrix=pymupdf.Matrix(z,z),colorspace=pymupdf.csGRAY).save(str(png))
            xml = png.with_suffix('.musicxml')
            xml.write_text(pipeline.transcribe(png,model,device=device),encoding='utf8')
            files.append(xml)
        prepare(pdf,pages,files)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf',type=Path)
    parser.add_argument('stock',nargs='?',type=Path,help='matching Copisteria MusicXML directory')
    parser.add_argument('--cached',type=Path)
    args = parser.parse_args()
    if args.stock:
        prepare(args.pdf,list(recognize(args.pdf,args.cached)),sorted(args.stock.glob('*.musicxml')))
    else:
        from_pdf(args.pdf)

