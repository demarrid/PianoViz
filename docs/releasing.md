# Releasing

How a version gets from the source code to a player. The real build needs the maintainer's Windows PC, because GitHub has no Unreal Engine. Nothing here publishes by itself: the last step is always a person pressing **Publish**.

## Use the launcher with a local developer build

Open **Settings → Updates & extras → Launch source (Developer)** in Vision.
- **Choose packaged build**: select the package root that contains the built Vision game. The next start from the launcher opens that location directly.
- On Windows, **Choose source project**: select the folder containing `Vision.uproject`, then the Unreal installation folder (for example `C:\Users\yourname\Epic Games\UE_5.9`). Compile the `VisionEditor` Development target first. The launcher runs the existing compiled game target in fullscreen mode, without opening the editor.
- **Restart local build** saves the current settings, waits for Vision to close, and starts the currently selected local compiled files.
- **Use release mode** clears the preference. If you are running a local session, close it or choose **Restart installed release** to return to the installed build.

The choice is opt-in and is remembered in the per-user Vision Launcher preferences, outside the installation. Building again in the same local directory is your local update: the launcher uses those files on the next start. It does not compile, run an arbitrary build script, fetch GitHub releases, install over the checkout or copy saved work between the two locations. Source runs keep using the project's own Saved folder; an installed build keeps its existing data folder. The installed releases and extras remain independent.

The same options can be set from the launcher executable (build it once with `Launcher\Build.ps1` if using a source copy):

```powershell
# Choose the project from an existing installed launcher
& "$env:LOCALAPPDATA\demarrid.Vision\current\Vision.exe" --local-project "C:\Repositories\Vision" "$HOME\Epic Games\UE_5.9"
# Or point it at a packaged build
& "$env:LOCALAPPDATA\demarrid.Vision\current\Vision.exe" --local-package "C:\Repositories\Vision\Release\Stage\Windows"
# Clear the choice, restoring normal GitHub release updates
& "$env:LOCALAPPDATA\demarrid.Vision\current\Vision.exe" --local-clear
```

`--local-status` describes the active selection. If a selected build is moved or removed, Vision asks before opening the installed release as a one-time fallback on Windows. On any platform, `--installed` explicitly launches the installed release once without changing the remembered choice; use `--local-clear` to re-enable its release updater.

## How it fits together

| Part | Does |
| --- | --- |
| `Config/DefaultGame.ini`, `ProjectVersion` | The version number, in this one place |
| `CHANGELOG.md` | What is new, as players read it before they update |
| `Tools/Release/Package.ps1` | Sound program, launcher and game, in `Release/Stage/Windows`, then a check of every file |
| `Tools/Release/Release.ps1` | Clean commit, tag, tests, package, installer, checksums. With `-Upload`, a draft on GitHub |
| `Launcher/` | `Vision.exe`. Installs, updates, fetches extras, checks the PC, and starts the game |
| `.github/workflows/checks.yml` | Python tests, launcher tests and links on GitHub, for every pull request |

**Why Velopack.** One tool makes the installer and the updates for Windows, macOS and Linux, its updates hold only what changed, it needs no administrator, and GitHub Releases is all the server it needs. It wants to run first in the program it updates, which Unreal does not allow, so the launcher stands in front of the game. In a test on Linux on 1 January 2027, version 0.9.0 of a small stand-in found 0.9.1, fetched 12 KB instead of 6.5 MB, waited for the game to close, replaced itself and started again, and the player's folder was untouched (`Launcher/Tests`). On Windows, `Launcher/Tests/Windows.ps1` installs the stand-in, updates it, removes it and checks that the saved work stays, on every pull request. The real game still has to go through it on a PC, below.

**Where things lie on a player's PC.**

| Folder | Holds | Update | Uninstall |
| --- | --- | --- | --- |
| `%LOCALAPPDATA%\demarrid.Vision` | The program | Replaced | Removed |
| `%LOCALAPPDATA%\Vision\Saved` | The player's work | Untouched | Asked, and kept unless they say Yes |
| `%LOCALAPPDATA%\Vision\Extras` | Downloads | Untouched | Removed |

## Once, before the first release

Windows PowerShell in the project folder, with the editor and Vision closed. **Do step 1 before you pull this change.** It takes the files learned from recordings out of Git, and a pull deletes files that leave Git.

1. Keep your private files. They go to `Private`, which Git ignores, and your own build goes on using them.

   ```powershell
   git fetch origin
   git show origin/release-1.0:Tools/Private/Keep-Private.ps1 | Out-File $env:TEMP\Keep-Private.ps1 -Encoding ascii
   powershell -ExecutionPolicy Bypass -File $env:TEMP\Keep-Private.ps1
   ```

   It copies 22 files, compares each with what Git has, and stops with a message if one is wrong.

2. Get the branch, build it and play it as you always do.

   ```powershell
   git switch release-1.0
   .\Play-Vision.ps1
   ```

   Look at: your styles and sounds, the Recordings tab, fonts and icons, a PDF, **Settings, Updates & extras**, and a PDF export.

3. Build the public game without your private files, by moving the switch away for a moment.

   ```powershell
   Rename-Item Private\ENABLED OFF
   .\Play-Vision.ps1
   Rename-Item Private\OFF ENABLED
   ```

   The Recordings tab must be gone, and a saved style that followed a recording must say that it plays as Natural.

4. Pin the packages of the accurate PDF reader. Needs Python and the internet.

   ```powershell
   python Tools\Release\lock_extras.py accurate-pdf
   git add Launcher\Extras\accurate-pdf.lock; git commit -m "Pin the packages of the accurate PDF reader"
   ```

5. Make the package. Use the folder where your JUCE 8.0.6 is.

   ```powershell
   .\Tools\Release\Package.ps1 -JuceRoot C:\Libraries\JUCE-8.0.6
   .\Release\Stage\Windows\Vision.exe
   ```

   The check at the end may name files of the engine that `Tools/Release/shipped.txt` does not know yet. Look at each one, and add a row only for what belongs there.

6. Test installing and updating with two versions on this PC, before anything goes online.

   ```powershell
   cmake -S Launcher -B Launcher\Build\test -A x64 "-DVELOPACK_ROOT=$($PWD.Path -replace '\\','/')/Launcher/Velopack/1.2.161" "-DVISION_RELEASES=C:/VisionFeed"
   cmake --build Launcher\Build\test --config Release
   Copy-Item Launcher\Build\test\Release\Vision.exe Release\Stage\Windows -Force
   dotnet tool install vpk --version 1.2.161 --tool-path Release\Tools\vpk-1.2.161
   foreach ($v in '0.9.0', '0.9.1') {
       .\Release\Tools\vpk-1.2.161\vpk.exe pack --packId demarrid.Vision --packVersion $v --packDir Release\Stage\Windows --mainExe Vision.exe --packTitle Vision --runtime win10-x64 --channel win --shortcuts StartMenuRoot --icon Build\Windows\Application.ico --outputDir C:\VisionFeed
       if ($v -eq '0.9.0') { Copy-Item C:\VisionFeed\*Setup.exe C:\VisionFeed\Setup-0.9.0.exe; Read-Host 'Run C:\VisionFeed\Setup-0.9.0.exe, play, record a take, then press Enter here' }
   }
   ```

   Then, in the installed Vision:

   - [ ] It installed without an administrator and is in the Start menu with its icon.
   - [ ] **Check for updates** offers 0.9.1. **Update and restart** brings it back by itself, with your take, settings and extras there. No `PianoHost.exe` of the old version is left in Task Manager.
   - [ ] While a piece plays or a take is recorded, nothing about an update appears.
   - [ ] With the network off, checking says so and the game goes on.
   - [ ] End `Vision.exe` in Task Manager in the middle of an update download. The game still starts.
   - [ ] Each extra: get it, cancel it half way, get it again, use it, remove it.
   - [ ] Uninstall with **No**: `%LOCALAPPDATA%\Vision\Saved` is still there. Install, uninstall with **Yes**: it is gone.
   - [ ] The same on a second PC that has no Unreal, Python or Office, and on one without ray tracing.

   Run `Package.ps1 -KeepSound` afterwards, so that the package holds the real launcher again.

7. Put real screenshots and a short video where [docs/images](images/README.md) says, and write the measured sizes and the PCs you tried into the README.

## The public repository

The plan is a new, clean public repository, and this one private with its history and experiments. These steps are the maintainer's to do:

1. On GitHub, rename this repository to `Vision-private` and make it private (**Settings, General**). Do it as soon as you like: until then, everyone can download the files learned from recordings.
2. Create an empty public repository called `Vision`, with no README.
3. Fill it with one first commit from the finished state, without this history:

   ```powershell
   .\Tools\Release\New-Public.ps1 -Into C:\Repositories\Vision-public
   ```

   It exports the tracked files of this commit to a new folder, leaves out what belongs only here, searches the rest for private files and names, and makes the first commit. It sends nothing. The commands to push are printed at the end.
4. In the new repository, turn on **Private vulnerability reporting**. The [website](site/README.md) waits until you turn on Pages.

## Every release

1. Set `ProjectVersion` and write the part in `CHANGELOG.md`. Use `1.1.0` for everyone, and `1.1.0-preview.1` for people who chose previews.
2. Commit, then:

   ```powershell
   git tag v1.0.0
   .\Tools\Release\Release.ps1 -JuceRoot C:\Libraries\JUCE-8.0.6
   ```

3. Install `Release\Out\demarrid.Vision-win-Setup.exe` and try it.
4. Push the commit and the tag to the public repository, then make the draft:

   ```powershell
   git push; git push origin v1.0.0
   $env:GITHUB_TOKEN = Read-Host 'Token'
   .\Tools\Release\Release.ps1 -KeepPackage -Upload
   ```

   The token is a fine-grained one for the public repository alone, with **Contents: read and write**, and a short life.
5. Read the draft on GitHub and press **Publish release**. Installed copies find it within a day.

**If a release is bad**, delete it on GitHub, so that nobody else gets it, and publish a higher version with the fix. People who have it go back by hand ([guide](guide.md#go-back-to-an-earlier-version)).

**Each file must stay under 2 GiB.** `Release.ps1` stops otherwise.

## Signing

The installer is not signed at first. Windows then shows "Windows protected your PC", and the README tells players what to do. What was looked at on 1 January 2027:

| Way | Cost | Fits? |
| --- | --- | --- |
| None | Free | Chosen for now. The warning fades as more people download, and starts again with each new file |
| SignPath Foundation | Free | No. It wants every part to be open source, and Unreal is not |
| Azure Artifact Signing | About $10 a month | Yes, later. For one person it is offered only in the USA and Canada, and needs an identity check |

With a certificate, pass the `signtool` options to `Release.ps1 -SignParams`. Keys never go in this repository.

## Runners

GitHub's own computers cannot build the game. A runner on your PC could, but this is a public repository: a stranger's pull request could then run programs on your PC. Keep building by hand.
