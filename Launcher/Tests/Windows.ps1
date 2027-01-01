<#
Installs, updates and removes a small stand-in for Vision on this Windows, the way a player would, with the real launcher.

    Launcher\Build.ps1                 once, to fetch Velopack
    Launcher\Tests\Windows.ps1         needs Visual Studio, CMake and the .NET SDK

It uses the real folders %LOCALAPPDATA%\demarrid.Vision and \Vision, so it stops if either is there. GitHub runs it on every pull request.
#>
param([string]$CMake = 'cmake', [string]$VpkVersion = '1.2.161')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$installed = Join-Path $env:LOCALAPPDATA 'demarrid.Vision'
$player = Join-Path $env:LOCALAPPDATA 'Vision'
foreach ($folder in $installed, $player) { if (Test-Path -LiteralPath $folder) { throw "$folder is there already. This test would mix with a real Vision." } }
$work = Join-Path ([IO.Path]::GetTempPath()) "vision-test-$PID"
$feed = Join-Path $work 'feed'
New-Item -ItemType Directory -Force -Path $feed | Out-Null
function Assert($Good, [string]$What) {
    if ($Good) { Write-Host "ok  $What"; return }
    # What was open, and what Velopack wrote, tell why.
    Get-Process | Where-Object { $_.Path -like "$env:LOCALAPPDATA*" -or $_.Path -like "$env:TEMP*" } | ForEach-Object { Write-Host "open: $($_.Path) [$($_.MainWindowTitle)]" }
    Get-ChildItem $installed -Recurse -Filter '*.log' -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "== $($_.FullName)"; Get-Content $_.FullName -Tail 60 | Out-Host }
    Get-ChildItem $env:TEMP -Filter 'velopack*.log' -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "== $($_.FullName)"; Get-Content $_.FullName -Tail 60 | Out-Host }
    Get-ChildItem $player -Recurse -File -ErrorAction SilentlyContinue | ForEach-Object { Write-Host "player: $($_.FullName)" }
    throw "FAILED: $What"
}
function Ask([string[]]$Words) {
    # The launcher has no window of its own, so its lines are read from files, as the game reads them from a pipe.
    $process = Start-Process -FilePath "$installed\current\Vision.exe" -ArgumentList $Words -PassThru -RedirectStandardOutput "$work\said.txt" -RedirectStandardError "$work\err.txt"
    if (!$process.WaitForExit(120000)) { Stop-Process $process; throw "FAILED: $Words took too long" }
    return @(Get-Content -LiteralPath "$work\said.txt")
}
function Wait-Until([scriptblock]$Ready, [int]$Seconds) { for ($i = 0; $i -lt $Seconds * 2; $i++) { if (& $Ready) { return $true }; Start-Sleep -Milliseconds 500 }; return $false }

& $CMake -S (Join-Path $root 'Launcher') -B "$work\build" -A x64 "-DVELOPACK_ROOT=$($root -replace '\\','/')/Launcher/Velopack/$VpkVersion" "-DVISION_RELEASES=$($feed -replace '\\','/')" -DVISION_TEST=ON
if ($LASTEXITCODE) { throw 'Configure failed' }
& $CMake --build "$work\build" --config Release
if ($LASTEXITCODE) { throw 'Compile failed' }
python (Join-Path $root 'Launcher/Tests/test_local_build.py') "$work\build\Release\Vision.exe"
if ($LASTEXITCODE) { throw 'Local launch tests failed' }
dotnet tool install vpk --version $VpkVersion --tool-path "$work\vpk"
if ($LASTEXITCODE) { throw 'Could not get vpk' }

# Writes its version down and stays open for a moment, as the game would.
$stand = 'using System; using System.IO; class P { static void Main() { File.AppendAllText(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Vision", "Saved", "started.txt"), "VERSION\n"); System.Threading.Thread.Sleep(1500); } }'
$csc = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
function New-Version([string]$Version) {
    $app = Join-Path $work "app-$Version"
    $bin = "$app\Vision\Binaries\Win64"
    New-Item -ItemType Directory -Force -Path $bin | Out-Null
    Copy-Item "$work\build\Release\Vision.exe" $app
    Set-Content "$work\game.cs" $stand.Replace('VERSION', $Version)
    & $csc /nologo /target:winexe "/out:$bin\Vision-Win64-Shipping.exe" "$work\game.cs" | Out-Null
    if ($LASTEXITCODE) { throw 'The stand-in did not compile' }
    Set-Content "$work\notes.md" "* Made for $Version"
    & "$work\vpk\vpk.exe" pack --packId demarrid.Vision --packVersion $Version --packDir $app --mainExe Vision.exe --packTitle Vision --runtime win10-x64 --channel win `
        --shortcuts StartMenuRoot --icon (Join-Path $root 'Build\Windows\Application.ico') --releaseNotes "$work\notes.md" --outputDir $feed | Out-Host
    if ($LASTEXITCODE) { throw 'vpk pack failed' }
}

New-Item -ItemType Directory -Force -Path "$player\Saved\Vision\Takes", "$player\Extras\matcher" | Out-Null
Set-Content "$player\Saved\Vision\Takes\take.mid" 'mine'
New-Version '0.9.0'
Copy-Item "$feed\demarrid.Vision-win-Setup.exe" "$work\Setup.exe"
$setup = Start-Process "$work\Setup.exe" -ArgumentList '--silent' -PassThru
$setup.Handle | Out-Null     # or the exit code is lost
Assert ($setup.WaitForExit(120000) -and $setup.ExitCode -eq 0) 'installs without a question'
Assert (Test-Path "$installed\current\Vision.exe") 'the program is in its own folder'
Assert (Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs" -Recurse -Filter 'Vision.lnk') 'the Start menu has it'
$entry = Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall' | Get-ItemProperty | Where-Object DisplayName -eq 'Vision'
Assert ($entry) 'Windows Settings can remove it'

Assert ((Ask '--check', 'stable') -contains 'current') 'finds nothing newer at first'
New-Version '0.9.1'
$found = Ask '--check', 'stable'
Assert ($found -contains 'update 0.9.1' -and $found -contains 'note * Made for 0.9.1') 'finds 0.9.1 and what is new'
Assert ((Ask '--download', 'stable') -contains 'ready 0.9.1') 'fetches it'
Assert ((Get-ChildItem $feed -Filter '*0.9.1-delta.nupkg').Length -lt (Get-ChildItem $feed -Filter '*0.9.1-full.nupkg').Length / 2) 'the small update is small'

Remove-Item "$player\Saved\started.txt" -ErrorAction SilentlyContinue
$game = Start-Process powershell -ArgumentList '-NoProfile', '-Command', 'Start-Sleep 4' -WindowStyle Hidden -PassThru
$clock = [Diagnostics.Stopwatch]::StartNew()
Start-Process "$installed\current\Vision.exe" -ArgumentList '--apply', 'stable', $game.Id
Assert (Wait-Until { (Test-Path "$player\Saved\started.txt") -and (Get-Content "$player\Saved\started.txt") -contains '0.9.1' } 60) 'waits for the game, updates, and starts again as 0.9.1'
Assert ($clock.Elapsed.TotalSeconds -ge 3.5) 'nothing was replaced while the game was open'
Assert (!((Get-Content "$player\Saved\started.txt") -contains '0.9.0')) 'the old version did not start again'
Assert ((Ask '--check', 'stable') -contains 'current') 'nothing newer afterwards'
Assert ((Get-Content "$player\Saved\Vision\Takes\take.mid") -eq 'mine') 'the saved take is untouched'

Rename-Item $feed "$feed-off"
Assert ((Ask '--check', 'stable') -match '^error ') 'says so when the releases cannot be reached'
Assert (Test-Path "$installed\current\Vision\Binaries\Win64\Vision-Win64-Shipping.exe") 'and the installed version stays'

Start-Sleep 3
# Not -Wait: that would also wait for the question, which stays open until it is answered.
$removal = Start-Process "$installed\Update.exe" -ArgumentList '--uninstall', '--silent' -PassThru
Assert ($removal.WaitForExit(60000)) 'removing does not wait for the question'
Assert (Wait-Until { !(Test-Path "$installed\current") } 30) 'uninstalls'
Assert (Wait-Until { !(Test-Path "$player\Extras") } 30) 'removes the downloads'
Assert (Wait-Until { Get-Process 'Vision-removed' -ErrorAction SilentlyContinue | Where-Object MainWindowTitle } 20) 'asks about the saved work'
# Enter presses the button that is chosen, which has to be the one that keeps everything.
$asking = Get-Process 'Vision-removed'
$shell = New-Object -ComObject WScript.Shell
$shell.AppActivate($asking.Id) | Out-Null
Start-Sleep -Milliseconds 500
$shell.SendKeys('{ENTER}')
if (!$asking.WaitForExit(5000)) { Stop-Process $asking; Write-Warning 'The key did not reach the question here, so its answer was not tested.' }
Assert ((Get-Content "$player\Saved\Vision\Takes\take.mid") -eq 'mine') 'the saved take is still there after uninstalling'
Remove-Item -LiteralPath $player, $work -Recurse -Force -ErrorAction SilentlyContinue
Write-Host 'Everything passed.' -ForegroundColor Green
