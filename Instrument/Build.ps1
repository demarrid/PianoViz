param([Parameter(Mandatory)][string]$JuceRoot, [string]$CMake = 'cmake')
$ErrorActionPreference = 'Stop'
$out = Join-Path $PSScriptRoot 'Build'
$bin = Join-Path $PSScriptRoot 'Bin'
& $CMake -S $PSScriptRoot -B $out -A x64 "-DJUCE_ROOT=$JuceRoot"
if ($LASTEXITCODE) {throw 'Configure failed'}
& $CMake --build $out --config Release --target Felt_VST3 PianoHost --parallel 3
if ($LASTEXITCODE) {throw 'Compile failed'}
New-Item -ItemType Directory -Force -Path $bin | Out-Null
Copy-Item "$out\PianoHost_artefacts\Release\PianoHost.exe" $bin
Copy-Item "$out\Felt_artefacts\Release\VST3\Felt.vst3" $bin -Recurse -Force
$bank = Join-Path $PSScriptRoot 'Felt.bank'
if (Test-Path -LiteralPath $bank) {
    Copy-Item -LiteralPath $bank -Destination "$bin\Felt.vst3\Contents\Resources\Felt.bank" -Force
} else {
    Write-Warning 'Felt.bank missing. See Instrument/README.md to build the acoustic bank.'
}
& "$bin\PianoHost.exe" --check
if ($LASTEXITCODE) {throw 'Felt offline render failed'}
