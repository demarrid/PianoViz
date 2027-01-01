"""Put what Release.ps1 made into a DRAFT release on GitHub. It can never publish one.

    GITHUB_TOKEN=... python Tools/Release/draft.py demarrid/Vision v1.0.0 Release/Out Release/notes.md

The token is read from the environment, sent only to github.com, and never printed."""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

LIMIT = 2 << 30


def files_for(folder, version, preview):
    """The files of this version. Older packages that were fetched to make the delta stay out."""
    channel = 'win-preview' if preview else 'win'
    keep = [f for f in sorted(folder.iterdir()) if f.is_file() and (
        f.name == 'SHA256SUMS.txt' or f.name == f'releases.{channel}.json' or f.name.endswith((f'{channel}-Setup.exe', f'{channel}-Portable.zip'))
        or f.suffix == '.nupkg' and f'-{version}-' in f.name)]
    names = [f.name for f in keep]
    for needed in (f'releases.{channel}.json', f'{channel}-Setup.exe', '-full.nupkg'):
        if not any(name.endswith(needed) for name in names):
            sys.exit(f'{folder} has no file ending in {needed}')
    for f in keep:
        if f.stat().st_size >= LIMIT:
            sys.exit(f'{f.name} is over the 2 GiB that GitHub takes')
    return keep


def ask(url, token, data=None, kind='application/json', length=None):
    headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json', 'User-Agent': 'vision-release', 'Content-Type': kind}
    if length is not None:
        headers['Content-Length'] = str(length)
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers)) as reply:
        return json.load(reply)


def main(repository, tag, folder, notes):
    token = os.environ.get('GITHUB_TOKEN')
    if not token:
        sys.exit('Set GITHUB_TOKEN for this window first. In PowerShell: $env:GITHUB_TOKEN = Read-Host')
    version, preview = tag[1:], '-' in tag
    files = files_for(Path(folder), version, preview)
    api = f'https://api.github.com/repos/{repository}'
    try:
        ask(f'{api}/git/ref/tags/{tag}', token)
    except urllib.error.HTTPError as problem:
        sys.exit(f'The tag {tag} is not in {repository}, or the token cannot read it ({problem.code}). Push the tag first.')
    try:
        if any(r['tag_name'] == tag for r in ask(f'{api}/releases?per_page=100', token)):
            sys.exit(f'{repository} already has a release or a draft for {tag}. Delete an unfinished draft on GitHub, then run this again.')
        made = ask(f'{api}/releases', token, json.dumps({'tag_name': tag, 'name': f'Vision {version}', 'body': Path(notes).read_text(encoding='utf-8'),
                                                       'draft': True, 'prerelease': preview}).encode())
        where = made['upload_url'].split('{')[0]
        if urllib.parse.urlsplit(where).hostname != 'uploads.github.com':
            sys.exit('GitHub answered with an unexpected address, so nothing was sent.')
        for f in files:
            print(f'{f.stat().st_size/1e6:10.1f} MB  {f.name}', flush=True)
            with f.open('rb') as data:
                ask(f'{where}?name={urllib.parse.quote(f.name)}', token, data, 'application/octet-stream', f.stat().st_size)
    except urllib.error.HTTPError as problem:
        sys.exit(f'GitHub refused ({problem.code}). If a draft was started, delete it on GitHub and run this again.')
    print('Draft made. Only you can see it until you press Publish.')


if __name__ == '__main__':
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
