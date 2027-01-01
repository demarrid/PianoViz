<#
Makes the first commit of the public repository from this commit, without its history and without anything private.

    Tools\Release\New-Public.ps1 -Into C:\Repositories\Vision-public

Writes only to the new folder, sends nothing, and prints the commands to push. Delete the folder to start over.
#>
param([Parameter(Mandatory)][string]$Into, [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
if (Test-Path -LiteralPath $Into) { throw "$Into exists already. Choose a new folder." }

# Only for the maintainer, or of an origin that is not settled (docs\origins.md).
$leave = 'Tools/Private', 'docs/experiments.md',
    'Tools/PdfScores/Reader/jumps.npz', 'Tools/PdfScores/Reader/segno.npz', 'Tools/PdfScores/Reader/turns.npz',
    'Tools/PdfScores/Reader/pulse.npz', 'Tools/PdfScores/Reader/selector.json', 'Tools/PdfScores/Reader/calibration.json'

Push-Location $root
try {
    if (git status --porcelain) { throw 'There are changes that are not committed. Commit them first.' }
    New-Item -ItemType Directory -Path $Into | Out-Null
    $tar = Join-Path ([IO.Path]::GetTempPath()) "vision-$PID.tar"
    git archive --format=tar -o $tar HEAD
    if ($LASTEXITCODE) { throw 'git archive failed' }
    tar -xf $tar -C $Into
    if ($LASTEXITCODE) { throw 'Could not unpack the files' }
    Remove-Item -LiteralPath $tar
} finally { Pop-Location }
foreach ($item in $leave) { $path = Join-Path $Into $item; if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path -Recurse -Force } }

# The private files, under any name, and the names of the recordings.
$bad = @()
$private = Join-Path $root 'Private'
$sums = @{}
$names = @()
if (Test-Path -LiteralPath $private) {
    Get-ChildItem -LiteralPath $private -Recurse -File | Where-Object Length -gt 64 | ForEach-Object { $sums[(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash] = $_.Name }
    $sounds = Join-Path $private 'Content/Performance/Sounds'
    if (Test-Path -LiteralPath $sounds) { $names = Get-ChildItem -LiteralPath $sounds -Filter *.json | ForEach-Object BaseName }
} else { Write-Warning 'There is no Private folder here, so the search for private files is only by name. Run this on the PC that has it.' }
foreach ($file in Get-ChildItem -LiteralPath $Into -Recurse -File) {
    $name = $file.FullName.Substring((Resolve-Path $Into).Path.Length + 1)
    if ($name -match 'interpretation\.model$|rhythm-model\.bin$|[\\/]plates[\\/]') { $bad += "$name must not be public" }
    if ($sums.ContainsKey((Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash)) { $bad += "$name is a private file" }
    if ($names -and $file.Extension -in '.md', '.py', '.json', '.cpp', '.h', '.ps1', '.txt', '.yml', '.html') {
        $hit = Select-String -LiteralPath $file.FullName -Pattern $names -SimpleMatch -List
        if ($hit) { $bad += "$name names a recording: $($hit.Pattern)" }
    }
}
if ($bad) { $bad | ForEach-Object { Write-Warning $_ }; throw "Nothing was committed. Fix these here, commit, delete $Into and run this again." }

Push-Location $Into
try {
    git init -q -b main
    & $Python Tools/Release/check_links.py
    if ($LASTEXITCODE) { Write-Warning 'Some links lead to files that stay private. Fix them before you push.' }
    git add -A
    git -c core.safecrlf=false commit -q -m 'Vision'
    if ($LASTEXITCODE) { throw 'The commit failed' }
    Write-Host "$((git ls-files | Measure-Object).Count) files in one commit in $Into. Look through them, then:" -ForegroundColor Green
    Write-Host "  cd $Into`n  git remote add origin https://github.com/demarrid/Vision.git`n  git push -u origin main"
} finally { Pop-Location }
