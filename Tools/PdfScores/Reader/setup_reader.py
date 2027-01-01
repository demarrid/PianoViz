"""Restore the exact local Apache-2.0 Copisteria runtime without network access."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import os
import shutil

BASE = Path(__file__).resolve().parent
TARGET = Path(os.environ.get('VISION_HOME') or BASE.parents[2])/'Saved/Omr/runtime-9d7583f'
FILES = {
    'small/v7_obj-recall-30m_best.pt': '9f1db282271fb1064461387da4a2e15de14b099c49b619c21429cdc45be85cfe',
    'evidence-2m.pt': '7a3eb0362b44016e941680c5df1e133239576592ab134057c3dbac8e9f3b8838',
}


def install():
    with ZipFile(BASE/'copisteria-9d7583f.zip') as z:
        z.extractall(TARGET)
    for name,digest in FILES.items():
        path = TARGET/'models'/name
        path.parent.mkdir(parents=True,exist_ok=True)
        tmp = path.with_suffix('.partial')
        with tmp.open('wb') as out:
            for part in sorted((BASE/'weights').glob(path.name+'.part*')):
                with part.open('rb') as src:
                    shutil.copyfileobj(src,out)
        with tmp.open('rb') as check:
            if hashlib.file_digest(check,'sha256').hexdigest()!=digest:
                raise ValueError('Invalid model '+name)
        tmp.replace(path)


if __name__=='__main__':
    install()
    print(TARGET)

