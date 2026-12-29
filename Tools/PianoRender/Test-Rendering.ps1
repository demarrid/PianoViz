# Capture all paths after a Development Editor build. No UI, physical MIDI, or host audio.
param([switch]$CheckExisting)

$ErrorActionPreference = 'Stop'
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$exe = Join-Path $HOME 'Epic Games\UE_5.9\Engine\Binaries\Win64\UnrealEditor.exe'
$modes = @('Lumen', 'ReSTIR', 'SSGI', 'SSAO')
foreach ($i in 0..3) {
    $mode = $modes[$i]
    $shadow = if ($i -eq 3) { 'CSM' } else { 'VSM' }
    $argsLine = '"{0}\PianoViz.uproject" -game -RenderOffscreen -nosplash -unattended -nosound -NoScreenMessages -windowed -ResX=1536 -ResY=864 -PianoDiagnostic -UseFixedTimeStep -FPS=60 -PianoRender={1} -log=PV{1}.log' -f $root,$mode
    if ($shadow -eq 'CSM') { $argsLine += ' -PianoCSM' }
    $start = [datetime]::MinValue
    if (!$CheckExisting) {
        $start = Get-Date
        $process = Start-Process -FilePath $exe -WindowStyle Hidden -WorkingDirectory $root -ArgumentList $argsLine -PassThru
        if (!$process.WaitForExit(240000)) { throw "$mode timed out. Check process $($process.Id)." }
    }
    $log = Get-Content (Join-Path $root "Saved\Logs\PV$mode.log") -Raw
    if ($process.ExitCode -or $log -match 'Fatal error|Assertion failed|LogMaterial: Warning:|LogShaderCompilers: Error:|LogWindows: Error:') {
        throw "$mode render failed. Inspect Saved\Logs\PV$mode.log"
    }
    if ($log -notmatch 'Spawned 88 keys' -or ([regex]::Matches($log,'\[PianoViz\] Ribbon ')).Count -ne 6) {
        throw "$mode failed to spawn keyboard or note bars"
    }
    $passes = @('Decals (Relevant: 8','Translucency::OITCombine','ComputeVolumetricFog',
                'VolumetricCloud','SkyAtmosphereLUTs','SubsurfaceScattering(ViewId=0')
    if ($i -lt 3) {
        $passes += 'Nanite::VisBuffer','RenderVirtualShadowMaps','Key Nanite data=1, fallback forced=0'
    } else {
        $passes += 'ShadowDepthPassParallel','fallback forced=1'
        if ($log.Contains('RenderVirtualShadowMaps')) { throw 'Virtual shadow maps still active in CSM test' }
    }
    if ($i -lt 2) {
        $passes += 'ShortRangeAO_HWRT','ReflectionHardwareRayTracingRGS hit-lighting','RayTracedShadow (spp='
    } else {
        $passes += 'SSR RayMarch'
    }
    switch ($mode) {
        'Lumen' { $passes += 'LumenScreenProbeGatherHardwareRayTracing' }
        'ReSTIR' { $passes += 'LumenReSTIRGather','TemporalResampling','SpatialResampling' }
        'SSGI' { $passes += 'SSGI Standalone' }
        'SSAO' { $passes += 'AmbientOcclusionPS' }
    }
    foreach ($pass in $passes) {
        if (!$log.Contains($pass)) { throw "$mode missing $pass in GPU profile or runtime log" }
    }
    foreach ($frame in 45,118,240) {
        $name = "Piano_${i}_${shadow}_$frame.png"
        $file = Get-Item (Join-Path $root "Saved\Screenshots\WindowsEditor\$name")
        if ($file.LastWriteTime -lt $start -or $file.Length -lt 4096) { throw "Missing or stale $name" }
    }
    Write-Output "$mode $shadow passed"
}
