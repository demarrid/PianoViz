"""Exercise only an isolated launcher and local stand-ins; never installs or updates real Vision.

    python Launcher/Tests/test_local_build.py path-to-launcher-built-with-VISION_TEST=ON
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

LAUNCHER = None

WINDOWS_STANDIN = r'''
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
class VisionProbe {
    static void Main(string[] args) {
        var rows = new List<string>();
        rows.Add("MODE=" + (Environment.GetEnvironmentVariable("VISION_LOCAL_BUILD") ?? ""));
        rows.Add("LAUNCHER=" + (Environment.GetEnvironmentVariable("VISION_LOCAL_LAUNCHER") ?? ""));
        rows.Add("EXEC=" + System.Reflection.Assembly.GetExecutingAssembly().Location);
        rows.AddRange(args);
        string output = Environment.GetEnvironmentVariable("VISION_LOCAL_TEST_OUTPUT");
        File.WriteAllLines(output, rows.ToArray(), new UTF8Encoding(false));
    }
}'''

class LocalLaunch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='vision-local-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.profile = self.root/'fake profile'
        self.profile.mkdir()
        self.output = self.root/'launched.txt'
        self.env = {**os.environ, 'HOME': str(self.profile), 'LOCALAPPDATA': str(self.profile),
                    'VISION_LOCAL_TEST_OUTPUT': str(self.output)}
        self.env.pop('VISION_LOCAL_BUILD', None)
        self.env.pop('VISION_LOCAL_LAUNCHER', None)
        self.installed = self.root/'installed'
        self.installed.mkdir()
        self.launcher = self.installed/('Vision.exe' if sys.platform == 'win32' else 'VisionStart')
        shutil.copy2(LAUNCHER, self.launcher)
        self.launcher.chmod(0o755)
        self.package = self.root/'local & space é'
        self.local_exe = self.package_game(self.package)
        self.release_exe = self.package_game(self.installed, installed=True)
        self.write_standin(self.local_exe)
        self.write_standin(self.release_exe)

    def package_game(self, folder, installed=False):
        if sys.platform == 'win32':
            return folder/'Vision/Binaries/Win64/Vision-Win64-Shipping.exe'
        if sys.platform == 'darwin':
            return folder/('Vision-Mac-Shipping' if installed else 'Vision.app/Contents/MacOS/Vision-Mac-Shipping')
        return folder/'Vision/Binaries/Linux/Vision-Linux-Shipping'

    def write_standin(self, exe):
        exe.parent.mkdir(parents=True, exist_ok=True)
        if sys.platform == 'win32':
            src = self.root/'fixture.cs'
            src.write_text(WINDOWS_STANDIN, encoding='utf-8')
            compiler = Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
            if not compiler.exists():
                self.skipTest('Windows fixture needs the .NET Framework compiler')
            subprocess.run([str(compiler), '/nologo', '/target:winexe', f'/out:{exe}', str(src)],
                           check=True, capture_output=True)
        else:
            exe.write_text('''#!/bin/sh
{ printf 'MODE=%s\\nLAUNCHER=%s\\nEXEC=%s\\n' "$VISION_LOCAL_BUILD" "$VISION_LOCAL_LAUNCHER" "$0"; printf '%s\\n' "$@"; } > "$VISION_LOCAL_TEST_OUTPUT"
''', encoding='utf-8')
            exe.chmod(0o755)

    def call(self, *args):
        return subprocess.run([str(self.launcher), *map(str,args)], env=self.env,
                              capture_output=True, text=True, encoding='utf-8', timeout=30)

    def choice(self, *args):
        result=self.call(*args)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        return result.stdout.splitlines()

    def launch(self,*args):
        self.output.unlink(missing_ok=True)
        self.choice(*args)
        for _ in range(100):
            if self.output.exists():
                time.sleep(.1)
                return self.output.read_text(encoding='utf-8').splitlines()
            time.sleep(.05)
        self.fail('the chosen build was not started')

    def test_select_packaged_build_and_return_to_release(self):
        self.assertEqual(self.choice('--local-status'),['release'])
        self.assertEqual(self.choice('--local-package',self.package),['done'])
        status=self.choice('--local-status')
        self.assertEqual(status[0],'local package')
        self.assertEqual(Path(status[1].removeprefix('folder ')), self.package)
        self.assertEqual(Path(status[2].removeprefix('program ')), self.local_exe)
        for command in [('--check','stable'),('--download','preview'),('--apply','stable',str(os.getpid()))]:
            r=self.call(*command)
            self.assertEqual(r.returncode,1)
            self.assertIn('Local build mode',r.stdout)
        rows=self.launch('one argument with spaces','literal & stuff')
        self.assertEqual(rows[:1],['MODE=1'])
        self.assertEqual(Path(rows[1].removeprefix('LAUNCHER=')), self.launcher)
        self.assertEqual(Path(rows[2].removeprefix('EXEC=')),self.local_exe)
        self.assertEqual(rows[3:],['one argument with spaces','literal & stuff'])
        # The explicit one-shot escape never changes the saved folder.
        rows=self.launch('--installed','one argument')
        self.assertEqual(rows[:2],['MODE=','LAUNCHER='])
        self.assertEqual(Path(rows[2].removeprefix('EXEC=')),self.release_exe)
        self.assertEqual(self.choice('--local-status')[0],'local package')
        self.assertEqual(self.choice('--local-clear'),['done'])
        self.assertEqual(self.choice('--local-status'),['release'])
        self.assertEqual(Path(self.launch()[2].removeprefix('EXEC=')),self.release_exe)

    def test_invalid_replacement_keeps_previous_and_missing_build_never_falls_back(self):
        self.choice('--local-package',self.package)
        for path in ('not-an-absolute-path', self.root/'not-built'):
            self.assertEqual(self.call('--local-package',path).returncode,1)
            self.assertEqual(self.choice('--local-status')[0],'local package')
        self.local_exe.unlink()
        self.output.unlink(missing_ok=True)
        status=self.call('--local-status')
        self.assertEqual(status.returncode,1)
        self.assertIn('No packaged Vision executable',status.stdout)
        self.assertEqual(self.call('--check','stable').returncode,1)
        failed=self.call()
        self.assertEqual(failed.returncode,1)
        self.assertFalse(self.output.exists())
        self.choice('--local-clear')
        self.assertEqual(self.choice('--local-status'),['release'])

    def test_restart_waits_for_the_current_process(self):
        import threading
        self.choice('--local-package', self.package)
        child = subprocess.Popen([sys.executable, '-c', 'import time;time.sleep(1.2)'])
        waiter=threading.Thread(target=child.wait)
        waiter.start()
        self.output.unlink(missing_ok=True)
        try:
            start=time.monotonic()
            rows=self.launch('--local-restart', str(child.pid))
            self.assertGreater(time.monotonic()-start, .8)
            self.assertEqual(Path(rows[2].removeprefix('EXEC=')), self.local_exe)
        finally:
            waiter.join(10)
            if child.poll() is None:
                child.terminate()
                child.wait(10)

    @unittest.skipUnless(sys.platform == 'win32', 'source project launch is a Windows feature')
    def test_source_project_uses_its_compiled_target_and_no_arbitrary_arguments(self):
        checkout=self.root/'Vision checkout'
        checkout.mkdir()
        project=checkout/'Vision.uproject'
        project.write_text('{}')
        engine=self.root/'UE test'
        editor=engine/'Engine/Binaries/Win64/UnrealEditor.exe'
        self.write_standin(editor)
        self.assertEqual(self.call('--local-project',checkout,engine).returncode,1)
        module=checkout/'Binaries/Win64/UnrealEditor-Vision.dll'
        module.parent.mkdir(parents=True)
        module.write_bytes(b'stand-in module')
        self.assertEqual(self.choice('--local-project',checkout,engine),['done'])
        self.assertEqual(self.choice('--local-validate')[0],'local project')
        rows=self.launch('do not forward arbitrary commands')
        self.assertEqual(rows[:1],['MODE=1'])
        self.assertEqual(Path(rows[2].removeprefix('EXEC=')),editor)
        self.assertEqual(Path(rows[3]),project)
        self.assertEqual(rows[4:],['-game','-fullscreen','-UseDesktopResolutionForFullscreen','-NoSplash'])

if __name__=='__main__':
    if len(sys.argv)<2:
        sys.exit(__doc__)
    LAUNCHER=Path(sys.argv[1]).resolve()
    unittest.main(argv=sys.argv[:1])
