param(
    [Parameter(Mandatory=$true)][string]$Updater,
    [Parameter(Mandatory=$true)][string]$Repository,
    [switch]$Squadron
)
$ErrorActionPreference = 'Stop'
$realGit = (Get-Command git.exe -ErrorAction Stop).Source
$originalLocation = Get-Location
$tmp = Join-Path ([IO.Path]::GetTempPath()) ('portfolio-source-' + [guid]::NewGuid().ToString('N'))
$remoteDir = Join-Path $tmp 'origin.git'
$producer = Join-Path $tmp 'producer'
$global:PortfolioFixtureState = @{
    fixtureCheckout = Join-Path $tmp 'checkout'
    origin = "https://github.com/$Repository.git"
    answer = 'n'
    simulateMove = $false
    advertisements = 0
    asked = 0
    merged = 0
    fakePythonLog = Join-Path $tmp 'python.log'
    oldLogEnv = $env:PORTFOLIO_FIXTURE_PYTHON_LOG
    realGit = $realGit
}
$relative = if ($Squadron) { 'update.ps1' } elseif ($Repository -eq 'test3457890/Project-Ridgeline') { 'tools/update-source.ps1' } else { 'scripts/update-source.ps1' }
function RealGit {
    $output = & $realGit @args
    if ($LASTEXITCODE -ne 0) { throw "Fixture git failed: $args" }
    return $output
}
function git {
    # All invoked operations stay inside the disposable clone and local bare origin.
    if ($args.Count -lt 3 -or $args[0] -ne '-C' -or -not [string]::Equals([IO.Path]::GetFullPath([string]$args[1]), [IO.Path]::GetFullPath($global:PortfolioFixtureState.fixtureCheckout), [StringComparison]::OrdinalIgnoreCase)) {
        throw "Unexpected git invocation: $args"
    }
    if ($args[2] -eq 'remote' -and $args[3] -eq 'get-url') {
        $global:LASTEXITCODE = 0
        return $global:PortfolioFixtureState.origin
    }
    if ($args[2] -eq 'ls-remote') {
        $global:PortfolioFixtureState.advertisements++
        if ($global:PortfolioFixtureState.simulateMove -and $global:PortfolioFixtureState.advertisements -ge 2) {
            $global:LASTEXITCODE = 0
            return ('a' * 40 + " refs/heads/main")
        }
    }
    if ($args[2] -eq 'merge') { $global:PortfolioFixtureState.merged++ }
    $output = & $global:PortfolioFixtureState.realGit @args
    $global:LASTEXITCODE = $LASTEXITCODE
    return $output
}
function Read-Host {
    $global:PortfolioFixtureState.asked++
    return $global:PortfolioFixtureState.answer
}
function Assert-Equal($Expected, $Actual, [string]$Message) {
    if ($Expected -ne $Actual) { throw "$Message (expected $Expected; got $Actual)" }
}
function Invoke-Scenario([bool]$CheckOnly=$false, [string]$ErrorPattern='') {
    $global:PortfolioFixtureState.advertisements=0
    $failure=$null
    try {
        if ($Squadron) {
            if ($CheckOnly) { & $fixtureScript -CheckOnly } else { & $fixtureScript }
        } else {
            if ($CheckOnly) { & $fixtureScript } else { & $fixtureScript -Apply }
        }
    } catch { $failure = $_.Exception.Message }
    if ($ErrorPattern) {
        if (-not $failure -or $failure -notmatch $ErrorPattern) { throw "Expected $ErrorPattern; actual: $failure" }
    } elseif ($failure) { throw $failure }
}
try {
    [void][IO.Directory]::CreateDirectory($tmp)
    $inputScript = (Resolve-Path -LiteralPath $Updater).Path
    RealGit init --bare --initial-branch=main $remoteDir | Out-Null
    RealGit init --initial-branch=main $producer | Out-Null
    RealGit -C $producer config user.name 'Portfolio fixture'
    RealGit -C $producer config user.email 'fixture@example.invalid'
    $committedScript = Join-Path $producer $relative
    [void][IO.Directory]::CreateDirectory((Split-Path -Parent $committedScript))
    Copy-Item -LiteralPath $inputScript -Destination $committedScript
    Set-Content -LiteralPath (Join-Path $producer '.gitignore') -Value '/.venv/'
    Set-Content -LiteralPath (Join-Path $producer 'fixture.txt') -Value 'old'
    if ($Squadron) {
        Set-Content -LiteralPath (Join-Path $producer 'requirements.txt') -Value '# no actual dependencies'
        [void][IO.Directory]::CreateDirectory((Join-Path $producer 'tests'))
        Set-Content -LiteralPath (Join-Path $producer 'tests/fixture.txt') -Value 'no member data'
    }
    RealGit -C $producer add --all
    RealGit -C $producer commit -m 'Base fixture' | Out-Null
    RealGit -C $producer remote add origin $remoteDir
    RealGit -C $producer push origin main | Out-Null
    RealGit clone $remoteDir $global:PortfolioFixtureState.fixtureCheckout | Out-Null
    $fixtureScript = Join-Path $global:PortfolioFixtureState.fixtureCheckout $relative
    $initial = RealGit -C $global:PortfolioFixtureState.fixtureCheckout rev-parse HEAD
    Set-Content -LiteralPath (Join-Path $producer 'fixture.txt') -Value 'updated'
    RealGit -C $producer commit -am 'New fixture revision' | Out-Null
    RealGit -C $producer push origin main | Out-Null
    $latest = RealGit -C $producer rev-parse HEAD

    if ($Squadron) {
        # Fake interpreter logs the requested commands and never installs dependencies.
        $scripts = Join-Path $global:PortfolioFixtureState.fixtureCheckout '.venv/Scripts'
        [void][IO.Directory]::CreateDirectory($scripts)
        $env:PORTFOLIO_FIXTURE_PYTHON_LOG = $global:PortfolioFixtureState.fakePythonLog
        Add-Type -TypeDefinition 'using System; using System.IO; public static class PortfolioPythonFixture { public static int Main(string[] args) { File.AppendAllText(Environment.GetEnvironmentVariable("PORTFOLIO_FIXTURE_PYTHON_LOG"), String.Join(" ", args) + Environment.NewLine); return 0; } }' -OutputAssembly (Join-Path $scripts 'python.exe') -OutputType ConsoleApplication
    }
    Invoke-Scenario $true
    Assert-Equal 0 $global:PortfolioFixtureState.asked 'Check only must not ask to install'
    Assert-Equal $initial (RealGit -C $global:PortfolioFixtureState.fixtureCheckout rev-parse HEAD) 'Check only preserves HEAD'
    Invoke-Scenario
    Assert-Equal 1 $global:PortfolioFixtureState.asked 'Decline prompts exactly once'
    Assert-Equal 0 $global:PortfolioFixtureState.merged 'Decline never merges'
    Assert-Equal $initial (RealGit -C $global:PortfolioFixtureState.fixtureCheckout rev-parse HEAD) 'Decline preserves HEAD'
    $dirty = Join-Path $global:PortfolioFixtureState.fixtureCheckout 'untracked.txt'
    Set-Content -LiteralPath $dirty -Value 'preserve'
    Invoke-Scenario $false 'local changes|local files changed'
    Assert-Equal 'preserve' (Get-Content -LiteralPath $dirty) 'Dirty file preserved'
    Remove-Item -LiteralPath $dirty
    RealGit -C $global:PortfolioFixtureState.fixtureCheckout switch -c fixture-other | Out-Null
    Invoke-Scenario $false 'Switch to main|Checkout, branch'
    RealGit -C $global:PortfolioFixtureState.fixtureCheckout switch main | Out-Null
    $global:PortfolioFixtureState.origin='https://example.invalid/other.git'
    Invoke-Scenario $false 'official|Unofficial'
    $global:PortfolioFixtureState.origin="https://github.com/$Repository.git"
    $global:PortfolioFixtureState.answer='y'
    $global:PortfolioFixtureState.simulateMove=$true
    Invoke-Scenario $false 'moved'
    Assert-Equal $initial (RealGit -C $global:PortfolioFixtureState.fixtureCheckout rev-parse HEAD) 'Remote movement preserves HEAD'
    $global:PortfolioFixtureState.simulateMove=$false
    Invoke-Scenario
    Assert-Equal 1 $global:PortfolioFixtureState.merged 'Exactly one merge'
    Assert-Equal $latest (RealGit -C $global:PortfolioFixtureState.fixtureCheckout rev-parse HEAD) 'Accepted exact revision'
    Assert-Equal 'updated' (Get-Content -LiteralPath (Join-Path $global:PortfolioFixtureState.fixtureCheckout 'fixture.txt')) 'Updated fixture file'
    if ($Squadron) {
        $calls=@(Get-Content -LiteralPath $global:PortfolioFixtureState.fakePythonLog)
        Assert-Equal 3 $calls.Count 'Only three approved environment calls'
        if ($calls[0] -notmatch '^-m pip install -r ' -or $calls[1] -ne '-m ai314 doctor' -or $calls[2] -ne '-m pytest -q') { throw 'Unexpected environment operation' }
    }
    Invoke-Scenario $true
    Assert-Equal 1 $global:PortfolioFixtureState.merged 'Up-to-date never reinstalls'
    Write-Host 'PASS: check, decline, dirty checkout, wrong branch, wrong origin, remote movement, exact fast-forward and current revision.'
} finally {
    Set-Location $originalLocation
    $env:PORTFOLIO_FIXTURE_PYTHON_LOG = $global:PortfolioFixtureState.oldLogEnv
    Remove-Variable -Scope Global -Name PortfolioFixtureState -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
}
exit 0
