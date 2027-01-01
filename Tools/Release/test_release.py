"""The scripts around a release. python -m unittest test_release"""
import json
import re
import tempfile
import unittest
from pathlib import Path

import check_package
import draft
import notes

ROOT = Path(__file__).resolve().parents[2]


class Package(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Path(folder.name)
        for pattern, _, needed in check_package.rows():
            if needed:
                self.put(pattern.replace('**', 'x/y').replace('*', 'x'))

    def put(self, name, data=b'x'):
        (self.app/name).parent.mkdir(parents=True, exist_ok=True)
        (self.app/name).write_bytes(data)

    def found(self):
        return check_package.check(self.app)[0]

    def test_a_complete_package_passes(self):
        self.assertEqual(self.found(), [])

    def test_a_missing_file_fails(self):
        (self.app/'Vision/Instrument/Bin/Felt.vst3/Contents/Resources/Felt.bank').unlink()
        self.assertIn('missing', self.found()[0])

    def test_private_and_unknown_files_fail(self):
        for name in ('Vision/Content/Performance/Interpretation.model', 'Vision/Tools/PdfScores/rhythm-model.bin', 'Vision/Private/ENABLED', 'Vision/Tools/PdfScores/Reader/jumps.npz',
                     'Vision/Binaries/Win64/Vision-Win64-Shipping.pdb', 'Vision/Tools/PdfScores/Reader/test_clock.py', 'Vision/Content/Performance/Sounds/someone.json', 'notes.txt',
                     'Vision/Saved/Vision/take.mid', 'Vision/Tools/PdfScores/Reader/deeper/x.py'):
            with self.subTest(name):
                self.put(name)
                self.assertEqual(len(self.found()), 1)
                (self.app/name).unlink()

    def test_a_fitted_sound_fails_under_an_allowed_name(self):
        self.put('Vision/Content/Performance/Sounds/studio.json', b'{"recording": {}}')
        self.assertIn('fitted', self.found()[0])

    def test_a_private_build_fails(self):
        self.put('Vision/Binaries/Win64/Vision-Win64-Shipping.exe', b'MZ'+'Private/ENABLED'.encode('utf-16-le'))
        self.assertIn('private experiments', self.found()[0])


class Words(unittest.TestCase):
    def test_notes_of_one_version(self):
        text = '# Changes\n\n## 1.1.0, 2 May 2027\n\n* New\n\n## 1.0.0, 1 April 2027\n\n* First\n'
        self.assertEqual(notes.notes(text, '1.1.0'), '* New')
        self.assertEqual(notes.notes(text, '1.0.0'), '* First')
        self.assertEqual(notes.notes(text, '1.0'), '')

    def test_the_version_has_notes_and_one_home(self):
        version = re.search(r'^ProjectVersion=(\S+)', (ROOT/'Config/DefaultGame.ini').read_text(encoding='utf-8'), re.M).group(1)
        self.assertRegex(version, r'^\d+\.\d+\.\d+(-preview\.\d+)?$')
        self.assertTrue(notes.notes((ROOT/'CHANGELOG.md').read_text(encoding='utf-8'), version), f'CHANGELOG.md has no part for {version}')
        self.assertNotIn('ProjectVersion', (ROOT/'Config/DefaultEngine.ini').read_text(encoding='utf-8'))

    def test_a_draft_takes_only_this_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            for name in ('releases.win.json', 'assets.win.json', 'RELEASES', 'demarrid.Vision-win-Setup.exe', 'demarrid.Vision-win-Portable.zip', 'SHA256SUMS.txt',
                         'demarrid.Vision-1.0.0-full.nupkg', 'demarrid.Vision-1.1.0-full.nupkg', 'demarrid.Vision-1.1.0-delta.nupkg'):
                (tmp/name).write_text('x')
            self.assertEqual({f.name for f in draft.files_for(tmp, '1.1.0', False)}, {'releases.win.json', 'demarrid.Vision-win-Setup.exe', 'demarrid.Vision-win-Portable.zip',
                             'SHA256SUMS.txt', 'demarrid.Vision-1.1.0-full.nupkg', 'demarrid.Vision-1.1.0-delta.nupkg'})
            with self.assertRaises(SystemExit):
                draft.files_for(tmp, '1.2.0', False)


class Origins(unittest.TestCase):
    def test_every_part_that_ships_is_in_the_notices(self):
        text = (ROOT/'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        ours = {'Launcher', "Vision's own licence", 'Notices', 'Terms for players', 'The game', "The game's cooked content", 'List of files, written by Unreal', 'Accurate PDF reader',
                'Recording matcher', 'Libraries that come with Unreal Engine'}
        for _, what, _ in check_package.rows():
            if what not in ours:
                self.assertIn(what.split(',')[0].lower(), text.lower(), what)

    def test_extras_are_pinned(self):
        for row in (ROOT/'Launcher/Extras.txt').read_text(encoding='utf-8').splitlines():
            if row.startswith('get '):
                self.assertRegex(row, r'^get [0-9a-f]{64} \d+ https://\S+ [\w.]+$')
        for lock in (ROOT/'Launcher/Extras').glob('*.lock'):
            for row in lock.read_text(encoding='utf-8').splitlines():
                if not row.startswith('#'):
                    self.assertRegex(row, r'^[\w.-]+ @ https://\S+\.whl --hash=sha256:[0-9a-f]{64}$')

    def test_sounds_are_set_by_hand(self):
        for file in (ROOT/'Content/Performance/Sounds').glob('*.json'):
            self.assertNotIn('recording', json.loads(file.read_text(encoding='utf-8')), file.name)


if __name__ == '__main__':
    unittest.main()
