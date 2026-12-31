"""Keep listener verdicts separate from the legacy exact-match benchmark."""
import json,hashlib
from collections import Counter
from pathlib import Path

def report():
    folder=Path(__file__).parent
    o=folder.parents[2]/'Saved/Omr'
    data=json.loads((o/'joint/ue.json').read_text())
    ledger=json.loads((folder/'historical_review.json').read_text())
    reviews={(r['work'],r['reference_bar']):r for r in ledger['reviews']}
    assert len(reviews)==len(ledger['reviews'])
    counts=Counter()
    results=[]
    for n,row in data.items():
        pdf=Path('C:/Real/Piano/sheets')/(n+'.pdf')
        notes=o/f'regression/joint-{n}.notes'
        same=all(hashlib.sha256(p.read_bytes()).hexdigest()==ledger['pins'][n][key]
                 for key,p in [('pdf',pdf),('notes',notes)])
        for bar,kind in enumerate(row['primary'],1):
            if kind=='exact': continue
            review=reviews.get((n,bar))
            status='unreviewed'
            if same and review and review['discrepancy']==kind:
                status=review['verdict']
            counts[status]+=1
            results.append(dict(work=n,bar=bar,comparison=kind,status=status))
    (o/'joint/review-status.json').write_text(json.dumps(results,indent=1))
    print('Reference discrepancies',len(results),dict(counts))
    return counts

if __name__=='__main__': report()
