"""Verify the separate candidate cache through PianoPerform."""
from pulse import *
from regress import run,engine,out
from printed import printed
from corpus import root

def check(n):
    clean=n.isdigit()
    pdf=root/f'{n}.pdf' if clean else Path('C:/Real/Piano/sheets')/(n+'.pdf')
    with pdf.open('rb') as f:
        dest=ROOT/'Saved/PdfScores'/(hashlib.file_digest(f,'md5').hexdigest()+'_pulse')
    refine(source(n),dest,pickup=True)
    label='pickup-'+n
    notes,events,_=run(engine,pdf,out,label,['-PulseScore'])
    print(n,len(notes.splitlines()),len(events.splitlines()),flush=True)
    if n!='s137':
        print(bench.line(n,bench.compare(printed(n),bench.load(out/(label+'.notes')),n=='op25no5')[0]))

if __name__=='__main__':
    for n in sys.argv[1:]: check(n)
