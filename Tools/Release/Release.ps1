<#
Turns a clean, tagged commit into a DRAFT release on GitHub. You publish the draft yourself, by hand, after trying the installer.

    git tag v1.0.0
    Tools\Release\Release.ps1 -JuceRoot C:\Libraries\JUCE-8.0.6                 makes everything in Release\Out, uploads nothing
    Tools\Release\Release.ps1 -JuceRoot C:\Libraries\JUCE-8.0.6 -Upload         the same, then the draft

The version comes from Config\DefaultGame.ini and must match the tag. One like 1.1.0-preview.1 goes to the people who chose previews.
docs\releasing.md has every step. -Upload needs GITHUB_TOKEN in the environment: a fine-grained token for the public repository
with "Contents: read and write". Never write it in a file here. -SignParams passes a code signing command on to signtool, if you ever have one.
#>
param(
    [string]$JuceRoot,
    [string]$Repository = 'demarrid/Vision',
    [string]$Python = 'python',
    [string]$SignParams,
    [switch]$KeepPackage,
    [switch]$Upload
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$release = Join-Path $root 'Release'
$app = Join-Path $release 'Stage\Windows'
$out = Join-Path $release 'Out'
$vpkVersion = '1.2.161'      # the same as in Launcher\Build.ps1
function Stop-Unless($Good, [string]$Why) { if (!$Good) { throw $Why } }

$match = Select-String -LiteralPath (Join-Path $root 'Config\DefaultGame.ini') -Pattern '^ProjectVersion=(\d+\.\d+\.\d+(-preview\.\d+)?)\s*$'
Stop-Unless $match 'Config\DefaultGame.ini has no ProjectVersion such as 1.0.0 or 1.1.0-preview.1'
$version = $match.Matches[0].Groups[1].Value
$preview = $version.Contains('-')
$tag = "v$version"

Write-Host "== Version $version" -ForegroundColor Cyan
Push-Location $root
try {
    Stop-Unless (!(git status --porcelain)) 'There are changes that are not committed. A release comes from a clean commit.'
    Stop-Unless ((git tag --points-at HEAD) -contains $tag) "This commit has no tag $tag. Run: git tag $tag"
    $notes = Join-Path $release 'notes.md'
    New-Item -ItemType Directory -Force -Path $release, $out | Out-Null
    & $Python Tools\Release\notes.py $version $notes
    Stop-Unless ($LASTEXITCODE -eq 0) "CHANGELOG.md has no part for $version"
    Write-Host '== Tests' -ForegroundColor Cyan
    & $Python Tools\Release\run_tests.py
    Stop-Unless ($LASTEXITCODE -eq 0) 'A test failed'
    if (!$KeepPackage) { & (Join-Path $PSScriptRoot 'Package.ps1') -JuceRoot $JuceRoot -Python $Python }
    Stop-Unless (Test-Path -LiteralPath "$app\Vision.exe") 'There is no package. Run without -KeepPackage.'
    & $Python (Join-Path $PSScriptRoot 'check_package.py') $app
    Stop-Unless ($LASTEXITCODE -eq 0) 'The package check failed'

    Write-Host '== Installer' -ForegroundColor Cyan
    $vpk = Join-Path $release "Tools\vpk-$vpkVersion"
    if (!(Test-Path -LiteralPath "$vpk\vpk.exe")) {
        dotnet tool install vpk --version $vpkVersion --tool-path $vpk
        Stop-Unless ($LASTEXITCODE -eq 0) 'Could not get vpk. It needs the .NET SDK 8 or newer.'
    }
    # The last releases must be here, or the small "delta" update cannot be made. The first release has none.
    $channels = if ($preview) { @('win-preview') } else { @('win') }
    foreach ($channel in $channels) {
        $more = if ($preview) { @('--pre') } else { @() }
        & "$vpk\vpk.exe" download github --repoUrl "https://github.com/$Repository" --channel $channel --outputDir $out @more
        if ($LASTEXITCODE) { Write-Warning 'No earlier release was fetched. That is right for the first one. Otherwise this update will be a full download.' }
        $pack = @('pack', '--packId', 'demarrid.Vision', '--packVersion', $version, '--packDir', $app, '--mainExe', 'Vision.exe',
            '--packTitle', 'Vision', '--packAuthors', 'demarrid', '--runtime', 'win10-x64', '--channel', $channel, '--releaseNotes', $notes,
            '--icon', (Join-Path $root 'Build\Windows\Application.ico'), '--shortcuts', 'StartMenuRoot', '--outputDir', $out)
        if ($SignParams) { $pack += @('--signParams', $SignParams) }
        & "$vpk\vpk.exe" @pack
        Stop-Unless ($LASTEXITCODE -eq 0) 'vpk could not make the installer'
    }
    $made = Get-ChildItem -LiteralPath $out -File | Where-Object { $_.Name -match [regex]::Escape($version) -or $_.Name -match '(Setup\.exe|Portable\.zip|^releases\.|^assets\.|^RELEASES)' }
    $large = $made | Where-Object Length -ge 2GB
    Stop-Unless (!$large) "GitHub takes files below 2 GiB. Too large: $($large.Name -join ', ')"
    $made | Where-Object Name -ne 'SHA256SUMS.txt' | ForEach-Object { '{0}  {1}' -f (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLower(), $_.Name } |
        Set-Content -LiteralPath (Join-Path $out 'SHA256SUMS.txt') -Encoding ascii
    $made | Sort-Object Length -Descending | ForEach-Object { '{0,10:N1} MB  {1}' -f ($_.Length / 1MB), $_.Name }
    if (!$SignParams) { Write-Warning 'The installer is not signed. Windows will warn players; the README tells them what to do.' }

    if (!$Upload) { Write-Host "Made in $out. Nothing was uploaded. Try the installer, then run again with -KeepPackage -Upload." -ForegroundColor Green; return }
    Write-Host '== Draft on GitHub' -ForegroundColor Cyan
    & $Python (Join-Path $PSScriptRoot 'draft.py') $Repository $tag $out $notes
    Stop-Unless ($LASTEXITCODE -eq 0) 'The draft was not finished. What to do is above.'
    Write-Host "The draft is at https://github.com/$Repository/releases. Check it, then press Publish yourself." -ForegroundColor Green
} finally { Pop-Location }
