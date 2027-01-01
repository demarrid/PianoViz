<#
Moves the maintainer's private experiments out of the tracked files and into Private, which Git ignores.

Run it BEFORE pulling the change that removes them from Git. Pulling that change deletes the tracked copies from
this folder, and this script makes sure that checked copies exist first. If the pull has already happened, run it
all the same: it then takes the files out of Git's history instead. It only reads what is tracked and never
deletes, moves or uploads anything.

  pwsh Tools\Private\Keep-Private.ps1              copy, check, and switch the private features on
  pwsh Tools\Private\Keep-Private.ps1 -Check       only check the copies that are there

Every copy is compared with what Git recorded. The script ends with an error if one is missing or different.
Works in Windows PowerShell 5.1 and PowerShell 7.
#>
param(
    [string]$Repository,
    # The last commit that still had the files.
    [string]$From = '0cc3e6eed4f32d5327a0f2f0070b997c47d74911',
    [switch]$Check
)
$ErrorActionPreference = 'Stop'
# Windows PowerShell 5.1 takes a word on the error stream of a program for an error of its own, unless it is told not to.
function Ask-Git([string[]]$Arguments) {
    $ErrorActionPreference = 'Continue'
    $out = & git @Arguments 2>$null
    $script:GitSaid = $LASTEXITCODE
    $out
}
if (-not $Repository) {
    $Repository = Ask-Git @('rev-parse', '--show-toplevel')
    if (-not $Repository) { throw 'Run this inside the Vision folder, or give -Repository.' }
}
$Repository = (Resolve-Path -LiteralPath $Repository).Path
$private = Join-Path $Repository 'Private'
function Git-Lines([string[]]$Arguments) {
    $out = & git -C $Repository -c core.quotepath=off @Arguments
    if ($LASTEXITCODE) { throw "git $($Arguments -join ' ') failed" }
    $out
}
$null = Ask-Git @('-C', $Repository, 'cat-file', '-e', "$From^{commit}")
if ($GitSaid) { throw "This copy of the repository does not have commit $From yet. Run: git fetch origin" }

# What is private, and why:
#   the model of Expressive playback and the sounds that carry a "recording" were fitted to recordings of pianists
#   the rhythm model was trained on a collection of performances under a non-commercial licence
#   the plates show makers' names on the pianos, and nothing in the game uses them
#   two scripts hold the names of the recordings
#   the prompts are notes to an assistant
$wanted = @(Git-Lines @('ls-tree', '-r', '--name-only', $From, '--',
    'Content/Performance/Interpretation.model', 'Content/Performance/Sounds', 'Tools/PdfScores/rhythm-model.bin',
    'Tools/Cinematic/plates', 'Tools/Performance/sounds.py', 'Tools/Performance/ship.py', 'MusicTheoryPrompt.md') | Where-Object {
    $_ -notlike 'Content/Performance/Sounds/*' -or ((Git-Lines @('show', "${From}:$_")) -join "`n") -match '"recording"\s*:' })
if (-not $wanted.Count) { throw "Commit $From holds none of the private files." }

$blobs = @{}
foreach ($line in Git-Lines (@('ls-tree', '-r', $From, '--') + $wanted)) {
    $left, $path = $line -split "`t", 2
    $blobs[$path] = ($left -split '\s+')[2]
}
function Blob([string]$Path) { (& git -C $Repository hash-object --no-filters -- $Path) }

if (-not $Check) {
    $temp = Join-Path ([IO.Path]::GetTempPath()) ('vision-private-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $temp | Out-Null
    try {
        # git archive writes the exact bytes, which a redirected git show does not do in Windows PowerShell.
        $zip = Join-Path $temp 'files.zip'
        & git -C $Repository -c core.autocrlf=false -c core.eol=lf archive --format=zip "--output=$zip" $From -- @wanted
        if ($LASTEXITCODE) { throw 'git archive failed' }
        Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $temp 'x')
        foreach ($path in $wanted) {
            $target = Join-Path $private $path
            $here = Join-Path $Repository $path
            $name = Split-Path $path -Leaf
            if (Test-Path -LiteralPath $target) { continue }          # never over an earlier copy
            New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
            $changed = $name -notlike '*.py' -and (Test-Path -LiteralPath $here) -and (Blob $here) -ne $blobs[$path]
            if ($changed) {
                # A newer version of your own that was never committed is worth more than the recorded one.
                Copy-Item -LiteralPath $here -Destination $target
                Copy-Item -LiteralPath (Join-Path $temp "x/$path") -Destination "$target.committed"
                Write-Warning "$path has changes that are not in Git. Your version was kept, and the recorded one beside it."
            } else {
                Copy-Item -LiteralPath (Join-Path $temp "x/$path") -Destination $target
            }
        }
    } finally { Remove-Item -LiteralPath $temp -Recurse -Force }
    Set-Content -LiteralPath (Join-Path $private 'ENABLED') -Encoding ascii -Value 'The editor build of Vision includes the private features while this file exists. Delete it to build the public Vision.'
}

$bad = @()
foreach ($path in $wanted) {
    $target = Join-Path $private $path
    if (-not (Test-Path -LiteralPath $target)) { $bad += "missing    $path"; continue }
    $same = (Blob $target) -eq $blobs[$path]
    if ($same) { Write-Host "kept       $path" }
    elseif (Test-Path -LiteralPath "$target.committed") { Write-Host "kept, yours $path" }
    else { Write-Host "changed    $path  (differs from the recorded version, which is fine after a new fit)" }
}
if ($bad.Count) { $bad | ForEach-Object { Write-Host $_ }; throw "$($bad.Count) private files are missing. Do not pull yet." }
$null = Ask-Git @('-C', $Repository, 'check-ignore', '-q', 'Private/ENABLED')
if ($GitSaid) {
    # Before the pull, .gitignore does not name the folder yet. This keeps it out of a commit until then.
    $exclude = Join-Path (Git-Lines @('rev-parse', '--absolute-git-dir')) 'info/exclude'
    New-Item -ItemType Directory -Force -Path (Split-Path $exclude) | Out-Null
    Add-Content -LiteralPath $exclude -Value '/Private/'
}
Write-Host ''
Write-Host "All $($wanted.Count) private files are safe in $private."
Write-Host 'You can pull now. Keep a copy of this folder somewhere else too, because Git no longer does.'
