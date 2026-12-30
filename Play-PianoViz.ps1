param(
    [ValidateSet('Lumen','ReSTIR','SSGI','SSAO')]
    [string]$RenderMode = 'Lumen',
    [switch]$Sky,
    [switch]$Cascades,
    [switch]$NoRibbonBounce
)

$ErrorActionPreference = 'Stop'
$project = Join-Path $PSScriptRoot 'PianoViz.uproject'
$engine = Join-Path $HOME 'Epic Games\UE_5.9\Engine'
& "$engine\Build\BatchFiles\Build.bat" PianoVizEditor Win64 Development "-Project=$project" -WaitMutex -NoHotReloadFromIDE
if ($LASTEXITCODE -ne 0) { throw 'Build failed. Close any open PianoViz session and check the build log.' }
$gameArgs = '"{0}" -game -fullscreen -UseDesktopResolutionForFullscreen -NoSplash' -f $project
if ($PSBoundParameters.ContainsKey('RenderMode')) { $gameArgs += " -PianoRender=$RenderMode" }
if ($Sky) { $gameArgs += ' -PianoSky' }
if ($Cascades) { $gameArgs += ' -PianoCSM' }
if ($NoRibbonBounce) { $gameArgs += ' -NoRibbonBounce' }
Start-Process -FilePath "$engine\Binaries\Win64\UnrealEditor.exe" -ArgumentList $gameArgs -WindowStyle Normal
