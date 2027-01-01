"""Pin every Python package of the optional downloads: its exact address, size and SHA-256.

    python Tools/Release/lock_extras.py matcher
    python Tools/Release/lock_extras.py accurate-pdf      needs download.pytorch.org

Writes Launcher/Extras/<name>.lock, which Vision hands to pip with --require-hashes, so nothing else can be installed.
Commit the result. An extra without its lock file is not offered to players. Works on any system with pip 23 or newer.
"""
import hashlib
import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXTRAS = {
    # The accurate reader shares the numbers of Tools/PdfScores/Reader/requirements.txt, and reads pages with PDFium, not PyMuPDF.
    'accurate-pdf': (['torch==2.14.1+cu126', 'torchvision==0.29.1+cu126', 'numpy==2.5.5', 'pillow==13.0.0', 'opencv-python-headless==5.1.0.95',
                      'scipy==1.18.1', 'numba==0.68.1', 'pypdfium2==5.16.1'], ['--extra-index-url', 'https://download.pytorch.org/whl/cu126']),
    'matcher': (['numpy==2.5.5', 'scipy==1.18.1', 'imageio-ffmpeg==0.8.2'], []),
}


def lock(name):
    wanted, more = EXTRAS[name]
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp)/'report.json'
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--dry-run', '--ignore-installed', '--quiet', '--report', str(report), '--target', tmp,
                        '--only-binary=:all:', '--platform', 'win_amd64', '--python-version', '3.12', '--implementation', 'cp', *more, *wanted], check=True)
        found = json.loads(report.read_text(encoding='utf-8'))['install']
    rows, total = [], 0
    for item in sorted(found, key=lambda i: i['metadata']['name'].lower()):
        url = item['download_info']['url'].split('#')[0]
        digest = item['download_info']['archive_info'].get('hashes', {}).get('sha256')
        if not url.startswith('https://'):
            sys.exit(f'Not a safe address: {url}')
        # Some wheel indexes supply metadata without an archive digest.
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD' if digest else 'GET')) as response:
            if digest:
                total += int(response.headers['Content-Length'])
            else:
                sha = hashlib.sha256()
                for chunk in iter(lambda: response.read(1 << 20), b''):
                    total += len(chunk)
                    sha.update(chunk)
                digest = sha.hexdigest()
        rows.append(f'{item["metadata"]["name"]} @ {url} --hash=sha256:{digest}')
    out = ROOT/'Launcher/Extras'/f'{name}.lock'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f'# Written by Tools/Release/lock_extras.py. Do not edit.\n# bytes {total}\n'+'\n'.join(rows)+'\n', encoding='utf-8', newline='\n')
    print(f'{out}: {len(rows)} packages, {total/1e6:.0f} MB')


if __name__ == '__main__':
    if len(sys.argv) < 2 or any(name not in EXTRAS for name in sys.argv[1:]):
        sys.exit(__doc__)
    for name in sys.argv[1:]:
        lock(name)
