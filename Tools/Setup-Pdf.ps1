$ErrorActionPreference='Stop'
$dest=Join-Path $PSScriptRoot 'Audiveris'
$msi=Join-Path $PSScriptRoot 'Audiveris-5.11.0.msi'
curl.exe -fL -sS https://github.com/Audiveris/audiveris/releases/download/5.11.0/Audiveris-5.11.0-windowsConsole-x86_64.msi -o $msi
if ((Get-FileHash $msi).Hash -ne '5f1b4e96a12c53c7da426814b76e599363c4181e291855996e0a6878dda95f71') {throw 'Audiveris download verification failed'}
$p=Start-Process msiexec.exe -WindowStyle Hidden -ArgumentList "/a `"$msi`" /qn TARGETDIR=`"$dest`"" -Wait -PassThru
if ($p.ExitCode) {throw "Extraction failed $($p.ExitCode)"}
Get-ChildItem $dest -Recurse -Filter Audiveris.exe | ForEach-Object FullName
