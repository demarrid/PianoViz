<#
Makes the Windows game that players get, in Release\Stage\Windows, and checks every file in it.

    Tools\Release\Package.ps1 -JuceRoot C:\Libraries\JUCE-8.0.6

Needs Unreal Engine 5.9, Visual Studio with C++, CMake, and Python 3 with numpy. Close the editor and Vision first.
-KeepSound uses the sound program already in Instrument\Bin. Nothing leaves this PC.
#>
param(
    [string]$JuceRoot,
    [string]$Engine = (Join-Path $HOME 'Epic Games\UE_5.9\Engine'),
    [string]$CMake = 'cmake',
    [string]$Python = 'python',
    [switch]$KeepSound
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$release = Join-Path $root 'Release'
$started = Get-Date

function Stop-Unless($Good, [string]$Why) { if (!$Good) { throw $Why } }
function Invoke-Step([string]$Name, [scriptblock]$Do) {
    Write-Host "== $Name" -ForegroundColor Cyan
    & $Do
}

Stop-Unless (Test-Path -LiteralPath "$Engine\Build\BatchFiles\RunUAT.bat") "Unreal Engine 5.9 is not in $Engine. Pass -Engine."
$match = Select-String -LiteralPath (Join-Path $root 'Config\DefaultGame.ini') -Pattern '^ProjectVersion=(\d+\.\d+\.\d+(-preview\.\d+)?)\s*$'
Stop-Unless $match 'Config\DefaultGame.ini has no ProjectVersion such as 1.0.0 or 1.1.0-preview.1'
$version = $match.Matches[0].Groups[1].Value
Write-Host "Vision $version"
$open = Get-Process -Name 'UnrealEditor', 'PianoHost', 'Vision-Win64-Shipping' -ErrorAction SilentlyContinue
Stop-Unless (!$open) "Close these first: $(($open | ForEach-Object Name | Sort-Object -Unique) -join ', ')"

Invoke-Step 'Sound program' {
    if (!$KeepSound) {
        Stop-Unless $JuceRoot 'Pass -JuceRoot, the folder of JUCE 8.0.6, or -KeepSound to use the built one.'
        & (Join-Path $root 'Instrument\Build.ps1') -JuceRoot $JuceRoot -CMake $CMake
    }
    $bin = Join-Path $root 'Instrument\Bin'
    Stop-Unless (Test-Path -LiteralPath "$bin\PianoHost.exe") 'Instrument\Bin\PianoHost.exe is missing. Run Instrument\Build.ps1.'
    $bank = Get-Item -LiteralPath "$bin\Felt.vst3\Contents\Resources\Felt.bank" -ErrorAction SilentlyContinue
    Stop-Unless ($bank -and $bank.Length -gt 200MB) 'The sample bank is missing or cut short. Make it with Instrument\MakeBank.py and build again.'
    & "$bin\PianoHost.exe" --check
    Stop-Unless ($LASTEXITCODE -eq 0) 'PianoHost.exe --check failed'
}
Invoke-Step 'Launcher' { & (Join-Path $root 'Launcher\Build.ps1') -CMake $CMake -Version $version }
Invoke-Step 'Search of the accurate PDF reader' {
    & $Python (Join-Path $root 'Tools\PdfScores\Reader\build_clock.py')
    Stop-Unless ($LASTEXITCODE -eq 0) 'clocksearch.cpp did not compile'
    Copy-Item -LiteralPath (Join-Path $root 'Saved\Omr\clock\bin\clocksearch.dll') -Destination (Join-Path $root 'Tools\PdfScores\Reader') -Force
}

if (!(Test-Path -LiteralPath (Join-Path $root 'Launcher\Extras\accurate-pdf.lock'))) {
    Write-Warning 'The accurate PDF reader is not offered in this build. Run first: python Tools\Release\lock_extras.py accurate-pdf'
}

$stage = Join-Path $release 'Stage'
Invoke-Step 'Game' {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Recurse -Force }
    # No -prereqs: the runtime files of Visual C++ lie beside the game, so nobody is asked for an administrator.
    # No bootstrap program: the launcher takes its place.
    & "$Engine\Build\BatchFiles\RunUAT.bat" BuildCookRun "-project=$root\Vision.uproject" -target=Vision -platform=Win64 -clientconfig=Shipping `
        -build -cook -stage -pak -iostore -compressed -distribution -nodebuginfo -NoBootstrapExe -nop4 -utf8output -unattended `
        "-stagingdirectory=$stage" "-applocaldirectory=$Engine\Binaries\ThirdParty\AppLocalDependencies"
    Stop-Unless ($LASTEXITCODE -eq 0) 'Unreal could not package the game. The reason is above.'
}
$app = Join-Path $stage 'Windows'
Stop-Unless (Test-Path -LiteralPath "$app\Vision\Binaries\Win64\Vision-Win64-Shipping.exe") "The game is not in $app"

Invoke-Step 'Launcher, licences and symbols' {
    Copy-Item -LiteralPath (Join-Path $root 'Launcher\Bin\Vision.exe') -Destination $app -Force
    foreach ($name in 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'PLAYER_LICENSE.txt') { Copy-Item -LiteralPath (Join-Path $root $name) -Destination $app }
    # These read a crash report. They never ship, so keep them with the version.
    $symbols = Join-Path $release "Symbols\$version"
    New-Item -ItemType Directory -Force -Path $symbols | Out-Null
    Copy-Item -Path (Join-Path $root 'Binaries\Win64\Vision-Win64-Shipping.pdb') -Destination $symbols
}
Invoke-Step 'Check' {
    & $Python (Join-Path $PSScriptRoot 'check_package.py') $app
    Stop-Unless ($LASTEXITCODE -eq 0) 'The package holds something it must not, or lacks something it needs. See above.'
}
$size = (Get-ChildItem -LiteralPath $app -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("Done in {0:N0} minutes. Vision {1}, {2:N2} GB in {3}" -f ((Get-Date) - $started).TotalMinutes, $version, ($size / 1GB), $app) -ForegroundColor Green
Write-Host "Try it: $app\Vision.exe"
