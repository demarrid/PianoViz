"""The launcher's downloads and updates, with files on this computer instead of the internet.

    python Launcher/Tests/test_launcher.py <launcher built with -DVISION_TEST=ON -DVISION_RELEASES=folder> <that folder> [vpk]

Works on Linux, where the release runner runs it. Without vpk the update is skipped. docs/releasing.md has the same test for Windows.
"""
import hashlib
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from pathlib import Path

LAUNCHER, FEED, VPK = None, None, None


def lines(*words, **more):
    done = subprocess.run([str(w) for w in words], capture_output=True, text=True, timeout=120, **more)
    return done.returncode, done.stdout.splitlines()


class Extras(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='visión '))      # a space and an accent, as in many names
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp/'src/tool').mkdir(parents=True)
        (self.tmp/'src/tool/run').write_text('#!/bin/sh\necho "$@" > "$VISION_HOME/ran"\nexit ${FAILS:-0}\n')
        (self.tmp/'src/tool/run').chmod(0o755)
        self.pack = Path(tempfile.mkdtemp())/'pack.tar.gz'
        with tarfile.open(self.pack, 'w:gz') as tar:
            tar.add(self.tmp/'src/tool', 'tool')
        self.addCleanup(shutil.rmtree, self.pack.parent, ignore_errors=True)
        self.list(hashlib.sha256(self.pack.read_bytes()).hexdigest())

    def list(self, digest, more='run tool/run {app}/x hello', disk=1000):
        (self.tmp/'Extras.txt').write_text(f'# comment\nextra one\nname One\ndisk {disk}\nget {digest} {self.pack.stat().st_size} file://{self.pack} pack.tar.gz\n'
                                           f'unpack pack.tar.gz .\n{more}\nalso Saved/Omr/model\n\nextra two\nrun tool/run\n')

    def ask(self, verb, name='one', **more):
        return lines(LAUNCHER, '--extra', verb, name, self.tmp/'Extras.txt', self.tmp/'Extras', self.tmp, self.tmp/'App', **more)

    def test_get_then_remove(self):
        code, said = self.ask('get')
        self.assertEqual((code, said[-1]), (0, 'done'), said)
        self.assertTrue((self.tmp/'Extras/one/tool/run').exists())
        self.assertFalse((self.tmp/'Extras/one/pack.tar.gz').exists())
        self.assertFalse((self.tmp/'Extras/one.partial').exists())
        self.assertEqual((self.tmp/'ran').read_text().strip(), f'{self.tmp}/App/x hello')
        (self.tmp/'Saved/Omr/model').mkdir(parents=True)
        (self.tmp/'Saved/Vision').mkdir()
        self.assertEqual(self.ask('remove'), (0, ['done']))
        self.assertFalse((self.tmp/'Extras/one').exists())
        self.assertFalse((self.tmp/'Saved/Omr/model').exists())
        self.assertTrue((self.tmp/'Saved/Vision').exists())

    def test_wrong_sum_is_deleted_and_never_used(self):
        self.list('0'*64)
        code, said = self.ask('get')
        self.assertEqual(code, 1)
        self.assertTrue(said[-1].startswith('error '), said)
        self.assertFalse((self.tmp/'ran').exists())
        self.assertFalse((self.tmp/'Extras/one').exists())
        self.assertEqual([p.name for p in (self.tmp/'Extras/one.partial').iterdir()], [])

    def test_carries_on_after_a_stop(self):
        part = self.tmp/'Extras/one.partial'
        part.mkdir(parents=True)
        (part/'pack.tar.gz.half').write_bytes(self.pack.read_bytes()[:100])
        self.assertEqual(self.ask('get')[0], 0)

    def test_failed_check_keeps_an_older_copy(self):
        self.assertEqual(self.ask('get')[0], 0)
        code, said = self.ask('get', env={**os.environ, 'FAILS': '3'})
        self.assertEqual(code, 1, said)
        self.assertTrue((self.tmp/'Extras/one/tool/run').exists())

    def test_places_stay_inside(self):
        for bad in ('unpack pack.tar.gz ../out', 'copy tool/run /etc/x', 'run {app}/../x', 'copy tool/run C:/x'):
            self.list(hashlib.sha256(self.pack.read_bytes()).hexdigest(), bad)
            self.assertEqual(self.ask('get')[0], 1, bad)
        self.assertEqual(self.ask('get', '../one')[0], 1)
        self.assertEqual(self.ask('remove', '..')[0], 1)
        self.assertTrue((self.tmp/'src').exists())

    def test_not_enough_room(self):
        self.list(hashlib.sha256(self.pack.read_bytes()).hexdigest(), disk=10**18)
        self.assertIn('GB free', self.ask('get')[1][-1])


class Updates(unittest.TestCase):
    """0.9.0 finds 0.9.1, fetches it, waits for the game, replaces itself and starts again. The player's folder is not touched."""

    def pack(self, tmp, version, notes, channel='linux'):
        app = tmp/f'app-{version}'
        game = app/'Vision/Binaries/Linux/Vision-Linux-Shipping'
        game.parent.mkdir(parents=True)
        shutil.copy(LAUNCHER, app/'VisionStart')
        game.write_text(f'#!/bin/sh\necho {version} >> "$HOME/started"\nsleep 1\n')
        game.chmod(0o755)
        (tmp/'notes.md').write_text(notes)
        subprocess.run([VPK, 'pack', '-u', 'demarrid.Vision', '-v', version, '-p', str(app), '-e', 'VisionStart', '--packTitle', 'Vision', '-o', str(FEED),
                        '--channel', channel, '--releaseNotes', str(tmp/'notes.md'), '-i', str(Path(__file__).parents[2]/'docs/site/icon.png')], check=True, capture_output=True)

    def test_from_one_version_to_the_next(self):
        if not VPK or sys.platform != 'linux':
            self.skipTest('needs vpk, on Linux')
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        shutil.rmtree(FEED, ignore_errors=True)
        FEED.mkdir(parents=True)
        self.pack(tmp, '0.9.0', '* First')
        image = next(FEED.glob('*.AppImage'))
        mine = tmp/'Vision.AppImage'
        shutil.copy(image, mine)
        env = {**os.environ, 'HOME': str(tmp), 'APPIMAGE_EXTRACT_AND_RUN': '1'}
        (tmp/'.config/Epic/Vision/Saved').mkdir(parents=True)
        (tmp/'.config/Epic/Vision/Saved/take.mid').write_text('mine')
        self.assertEqual(lines(mine, '--check', 'stable', env=env), (0, ['current']))
        self.pack(tmp, '0.9.1', '* Opens faster\n* Fixes a crash')
        self.assertEqual(lines(mine, '--check', 'stable', env=env), (0, ['update 0.9.1', 'note * Opens faster', 'note * Fixes a crash']))
        code, said = lines(mine, '--download', 'stable', env=env)
        self.assertEqual((code, said[-1]), (0, 'ready 0.9.1'), said)
        # Starting again without being asked keeps the old version.
        subprocess.run([str(mine)], env=env, timeout=60)
        time.sleep(2)
        self.assertEqual((tmp/'started').read_text().split(), ['0.9.0'])
        game = subprocess.Popen(['sleep', '3'])
        apply = subprocess.Popen([str(mine), '--apply', 'stable', str(game.pid)], env=env)
        game.wait()
        apply.wait(60)
        for _ in range(60):
            if (tmp/'started').read_text().split()[-1] == '0.9.1':
                break
            time.sleep(.5)
        self.assertEqual((tmp/'started').read_text().split(), ['0.9.0', '0.9.1'])
        self.assertEqual(lines(mine, '--check', 'stable', env=env), (0, ['current']))
        self.assertEqual((tmp/'.config/Epic/Vision/Saved/take.mid').read_text(), 'mine')


if __name__ == '__main__':
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    LAUNCHER, FEED = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    VPK = sys.argv[3] if len(sys.argv) > 3 else None
    unittest.main(argv=sys.argv[:1])
