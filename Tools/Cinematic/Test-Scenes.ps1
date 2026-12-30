# Run from a Development Editor build with the editor closed.
$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$exe = Join-Path $HOME 'Epic Games/UE_5.9/Engine/Binaries/Win64/UnrealEditor.exe'
$shots = Join-Path $root 'Saved/Screenshots/WindowsEditor'
foreach ($i in 1..4) {
    $start = Get-Date
    $line = '"{0}\PianoViz.uproject" -game -RenderOffscreen -nosplash -unattended -nosound -NoScreenMessages -windowed -ResX=1920 -ResY=1080 -PianoDiagnostic -UseFixedTimeStep -FPS=60 -ProbeScene={1} -log=PVScene{1}.log' -f $root,$i
    $p = Start-Process -WindowStyle Hidden -FilePath $exe -WorkingDirectory $root -ArgumentList $line -PassThru
    if (!$p.WaitForExit(240000)) { throw "Scene $i timed out. Check PID $($p.Id)." }
    $log = Get-Content (Join-Path $root "Saved/Logs/PVScene$i.log") -Raw
    if ($p.ExitCode -or $log -match 'Fatal error|Assertion failed|LogWindows: Error:|Could not load recital|\[PianoViz\] Ribbon ') {
        throw "Inspect Saved/Logs/PVScene$i.log"
    }
    foreach ($frame in 45,118,240) {
        $shot = Get-Item (Join-Path $shots "Recital_$($i)_$frame.png")
        if ($shot.LastWriteTime -lt $start) { throw "Stale capture $shot" }
    }
    Write-Output "Scene $i captured"
}
python (Join-Path $PSScriptRoot 'verify_scenes.py') --shots $shots
if ($LASTEXITCODE) { throw 'Rendered scene regression failed.' }
