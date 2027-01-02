<# Test Keep-Private in an isolated, synthetic Git repository.
The original private commit is deliberately absent from remotely available history.
Do not fetch or restore it to make CI pass. All fixture bytes here are arbitrary test data.
Run in both Windows PowerShell 5.1 and PowerShell 7.
#>
$ErrorActionPreference = 'Stop'
$subject = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\Keep-Private.ps1')).Path
$root = Join-Path ([IO.Path]::GetTempPath()) ('vision-keep-private-test-' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null
$root = (Resolve-Path -LiteralPath $root).Path
$before = Join-Path $root 'before'
$after = Join-Path $root 'after'
$wanted = @(
    'Content/Performance/Interpretation.model',
    'Content/Performance/Sounds/recorded.json',
    'Tools/PdfScores/rhythm-model.bin',
    'Tools/Cinematic/plates/example.dat',
    'Tools/Performance/sounds.py',
    'Tools/Performance/ship.py',
    'MusicTheoryPrompt.md'
)
$public = 'Content/Performance/Sounds/modelled.json'
function Fixture-Git([string]$Repository,[string[]]$Args_) {
    $out = & git -C $Repository @Args_
    if ($LASTEXITCODE) { throw "fixture git $($Args_ -join ' ') failed" }
    $out
}
function Put([string]$Repository,[string]$Rel,[byte[]]$Bytes) {
    $path = Join-Path $Repository $Rel
    New-Item -ItemType Directory -Force -Path (Split-Path $path) | Out-Null
    [IO.File]::WriteAllBytes($path,$Bytes)
}
function Digest([string]$Path) {
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "missing expected fixture file: $Path" }
    (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash
}
function Equal([string]$A,[string]$B) {
    if ((Digest $A) -ne (Digest $B)) { throw "fixture bytes differ: $A $B" }
}
function Run-Subject([string]$Repo,[string]$From,[switch]$Check,[switch]$ExpectFailure) {
    $args_ = @('-NoProfile','-ExecutionPolicy','Bypass','-File',$subject,'-Repository',$Repo,'-From',$From)
    if ($Check) { $args_ += '-Check' }
    # Invoke the legacy executable itself, not a pwsh-only replacement. Native
    # error output is allowed in deliberately negative test arms.
    $ErrorActionPreference = 'Continue'
    $output = & powershell @args_ 2>&1
    $exitCode = $LASTEXITCODE
    $output | ForEach-Object { Write-Host $_ }
    if ($ExpectFailure) {
        if ($exitCode -eq 0) { throw 'Expected the private-file check to fail' }
    } elseif ($exitCode -ne 0) { throw "Keep-Private fixture failed ($exitCode)" }
}
function Check-Ignored([string]$Repo) {
    & git -C $Repo check-ignore -q Private/ENABLED
    if ($LASTEXITCODE) { throw 'private folder is not ignored' }
}
try {
    # The fixture contains a deliberately binary dummy model with NUL and 0xff,
    # non-ASCII text, a dummy archive entry and modelled/recorded JSON to exercise
    # the production script's file selection and byte preservation.
    New-Item -ItemType Directory -Path $before | Out-Null
    Fixture-Git $before @('init','-q') | Out-Null
    Fixture-Git $before @('config','user.email','vision-fixture@invalid.example')
    Fixture-Git $before @('config','user.name','Vision fixture')
    Fixture-Git $before @('config','core.autocrlf','false')
    $utf8 = New-Object Text.UTF8Encoding($false)
    foreach ($path in $wanted) {
        if ($path -eq 'Content/Performance/Sounds/recorded.json') {
            Put $before $path ($utf8.GetBytes('{"recording":"synthetic dummy"}' + [char]10))
        } elseif ($path -like '*.model' -or $path -like '*.bin') {
            Put $before $path ([byte[]](0,1,7,13,10,255,129,0))
        } else {
            Put $before $path ($utf8.GetBytes("dummy fixture only: $path " + [char]0x00e9 + [char]10))
        }
    }
    Put $before $public ($utf8.GetBytes('{"modelled":true}' + [char]10))
    Fixture-Git $before @('add','--all')
    Fixture-Git $before @('commit','-q','-m','Synthetic legacy private-file fixture')
    $legacy = (Fixture-Git $before @('rev-parse','HEAD')).Trim()
    & git clone -q -c core.autocrlf=false --no-hardlinks -- $before $after
    if ($LASTEXITCODE) { throw 'fixture clone failed' }
    Fixture-Git $after @('config','user.email','vision-fixture@invalid.example')
    Fixture-Git $after @('config','user.name','Vision fixture')
    Fixture-Git $after @('config','core.autocrlf','false')

    # PRE-removal: preserve the user's newer non-script binary and its recorded
    # original; scripts use the archived bytes. Re-running never overwrites.
    $model = $wanted[0]
    $script = 'Tools/Performance/sounds.py'
    Put $before $model ([byte[]](20,21,0,13,10,240))
    Put $before $script ($utf8.GetBytes('local changed script' + [char]10))
    Run-Subject $before $legacy
    foreach ($p in $wanted) {
        if ($p -eq $model) {
            Equal (Join-Path $before ("Private/" + $p)) (Join-Path $before $p)
            Equal (Join-Path $before ("Private/" + $p + '.committed')) (Join-Path $after $p)
        } else {
            Equal (Join-Path $before ("Private/" + $p)) (Join-Path $after $p)
        }
    }
    if (Test-Path -LiteralPath (Join-Path $before ("Private/" + $public))) { throw 'public sound was copied' }
    Check-Ignored $before
    Run-Subject $before $legacy -Check
    $userPath = Join-Path $before ("Private/" + $model)
    [IO.File]::WriteAllBytes($userPath,[byte[]](111,222,0,13,10))
    $userHash = Digest $userPath
    Run-Subject $before $legacy
    if ((Digest $userPath) -ne $userHash) { throw 're-run overwrote prior private file' }

    # POST-removal: remote clones still have the requested legacy commit in this
    # synthetic repo. Delete the tracked dummy files via a normal fixture
    # commit and recover exact blobs from Git archive.
    $expected = @{}
    foreach ($p in $wanted) { $expected[$p] = Digest (Join-Path $after $p) }
    Fixture-Git $after (@('rm','-q','--') + $wanted) | Out-Null
    Put $after '.gitignore' ($utf8.GetBytes('/Private/' + [char]10))
    Fixture-Git $after @('add','.gitignore')
    Fixture-Git $after @('commit','-q','-m','Remove synthetic private files')
    # Missing history must still fail closed rather than silently pretend saved.
    Run-Subject $after '0000000000000000000000000000000000000000' -ExpectFailure
    if (Test-Path -LiteralPath (Join-Path $after 'Private')) { throw 'missing legacy history created a partial backup' }
    Run-Subject $after $legacy
    foreach ($p in $wanted) {
        if ((Digest (Join-Path $after ("Private/" + $p))) -ne $expected[$p]) { throw "post-removal archived bytes differ: $p" }
        if (Test-Path -LiteralPath (Join-Path $after $p)) { throw "removed tracked file reappeared: $p" }
    }
    if (Test-Path -LiteralPath (Join-Path $after ("Private/" + $public))) { throw 'public sound was copied' }
    if (!(Test-Path -LiteralPath (Join-Path $after $public))) { throw 'public sound was removed' }
    Check-Ignored $after
    Run-Subject $after $legacy -Check
    $missing = Join-Path $after ("Private/" + $wanted[1])
    Move-Item -LiteralPath $missing -Destination ($missing + '.fixture-held')
    Run-Subject $after $legacy -Check -ExpectFailure
    Move-Item -LiteralPath ($missing + '.fixture-held') -Destination $missing
    Run-Subject $after $legacy -Check
    if (Fixture-Git $after @('status','--porcelain')) { throw 'Git sees private fixture files or other changes' }
    Write-Host 'Private fixture passed: before/after removal, binary preservation, selection, no overwrite, missing-history and missing-copy negative checks, ignored working tree.'
} finally {
    $tmp = [IO.Path]::GetFullPath([IO.Path]::GetTempPath()).TrimEnd('\') + '\'
    if (!$root.StartsWith($tmp,[StringComparison]::OrdinalIgnoreCase) -or (Split-Path $root -Leaf) -notlike 'vision-keep-private-test-*') {
        throw "Unexpected fixture path: $root"
    }
    Remove-Item -LiteralPath $root -Recurse -Force
}
