# Builds Launcher/Bin/Vision.exe, the small program in front of the game that installs updates and fetches extras.
# Needs Visual Studio with C++ and CMake. Velopack's library is fetched once and checked.
param([string]$CMake = 'cmake', [string]$Version = '1.0.0')
$ErrorActionPreference = 'Stop'
$velopack = '1.2.161'
$sum = '31de8f2cf05a47bd5328a9f98b0c41aec1582156f6075f1058b26941f7f17c20'
$root = Join-Path $PSScriptRoot "Velopack\$velopack"
if (!(Test-Path -LiteralPath "$root\include\Velopack.hpp")) {
    New-Item -ItemType Directory -Force -Path $root | Out-Null
    $zip = Join-Path $PSScriptRoot "Velopack\velopack_libc_$velopack.zip"
    & "$env:SystemRoot\System32\curl.exe" -fL -sS --proto '=https' "https://github.com/velopack/velopack/releases/download/$velopack/velopack_libc_$velopack.zip" -o $zip
    if ($LASTEXITCODE) {throw 'Could not download Velopack'}
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $sum) {Remove-Item -LiteralPath $zip; throw 'The Velopack download is not the expected file'}
    Expand-Archive -LiteralPath $zip -DestinationPath $root -Force
}
$build = Join-Path $PSScriptRoot 'Build'
$numbers = (($Version -split '-')[0] -split '\.') + '0' -join ','
& $CMake -S $PSScriptRoot -B $build -A x64 "-DVELOPACK_ROOT=$($root -replace '\\','/')" "-DCMAKE_RC_FLAGS=/DVISION_VERSION=$numbers"
if ($LASTEXITCODE) {throw 'Configure failed'}
& $CMake --build $build --config Release --parallel
if ($LASTEXITCODE) {throw 'Compile failed'}
$bin = Join-Path $PSScriptRoot 'Bin'
New-Item -ItemType Directory -Force -Path $bin | Out-Null
Copy-Item -LiteralPath "$build\Release\Vision.exe" -Destination $bin -Force
Write-Host "Built $bin\Vision.exe"
