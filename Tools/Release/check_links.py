"""Every link between the documents and the website leads to a file, and every #heading is there.
python Tools/Release/check_links.py"""
import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]


def anchors(text):
    """The names GitHub gives to headings."""
    out = set()
    for heading in re.findall(r'^#{1,6} +(.+?)\s*$', re.sub(r'^```.*?^```', '', text, flags=re.S | re.M), re.M):
        plain = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', heading).replace('`', '').replace('*', '').lower()
        out.add(re.sub(r'[^\w\- ]', '', plain).replace(' ', '-'))
    return out


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.links, self.ids, self.silent = [], set(), []
        self.feed(text)

    def handle_starttag(self, tag, attributes):
        have = dict(attributes)
        self.ids.add(have.get('id'))
        self.links += [have[k] for k in ('href', 'src') if have.get(k)]
        if tag == 'img' and 'alt' not in have:
            self.silent.append(have.get('src'))


def main():
    tracked = subprocess.run(['git', 'ls-files', '-co', '--exclude-standard', '*.md', '*.html'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split('\n')
    problems = []
    for name in filter(None, tracked):
        file = ROOT/name
        if not file.exists():
            continue
        text = file.read_text(encoding='utf-8')
        page = Page(text) if name.endswith('.html') else None
        bare = re.sub(r'`[^`\n]*`', '', re.sub(r'^```.*?^```', '', text, flags=re.S | re.M))
        links = page.links if page else re.findall(r'\]\(<?([^)>\s]+)>?\)', bare)
        problems += [f'{name}: picture without words: {src}' for src in (page.silent if page else [])]
        for link in links:
            # Other sites, and pictures that a check leaves on the maintainer's own PC.
            if re.match(r'[a-z]+:', link) or link.startswith('//') or '/Saved/' in link:
                continue
            place, _, mark = unquote(link).partition('#')
            target = (file.parent/place).resolve() if place else file
            if not target.exists():
                problems.append(f'{name}: {link} leads nowhere')
            elif mark and target.suffix == '.md' and mark not in anchors(target.read_text(encoding='utf-8')):
                problems.append(f'{name}: {link} has no such heading')
            elif mark and target.suffix == '.html' and mark not in Page(target.read_text(encoding='utf-8')).ids:
                problems.append(f'{name}: {link} has no such part')
    print('\n'.join(problems) or 'All links lead somewhere.')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
