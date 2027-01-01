"""The part of CHANGELOG.md for one version, which the update window and the release page show.
python Tools/Release/notes.py 1.0.0 out.md"""
import re
import sys
from pathlib import Path


def notes(text, version):
    part = re.search(rf'^## {re.escape(version)}(?=[,\s])[^\n]*\n(.*?)(?=^## |\Z)', text, re.M | re.S)
    return part.group(1).strip() if part else ''


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    found = notes((Path(__file__).resolve().parents[2]/'CHANGELOG.md').read_text(encoding='utf-8'), sys.argv[1])
    if not found:
        sys.exit(1)
    Path(sys.argv[2]).write_text(found+'\n', encoding='utf-8')
