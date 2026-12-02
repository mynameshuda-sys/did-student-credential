# run-all-tests.ps1 - runs every test and writes docs/test-report.md from the real output.
#   1. Contract tests        (npx hardhat test)                -> docs/evidence/contract-tests.txt
#   2. Backend tests         (pytest: unit, verification, T1-T15 matrix, browser e2e)
#                                                              -> docs/evidence/backend-tests.txt
#   3. PII scan on the dev stack (chain + Flask; started if needed) -> docs/evidence/pii-scan.txt
#   4. docs/test-report.md
# Usage: .\scripts\run-all-tests.ps1 [-SkipE2E]
param([switch]$SkipE2E)

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$py = Join-Path $root '.venv\Scripts\python.exe'
$evidence = Join-Path $root 'docs\evidence'
$work = Join-Path $root 'backend\instance'
New-Item -ItemType Directory -Force $evidence, $work | Out-Null
$ansi = [regex]'\x1b\[[0-9;]*m'
function Step([string]$text) { Write-Host "==> $text" -ForegroundColor Cyan }
function Save-Text([string]$path, [string[]]$lines) { [IO.File]::WriteAllLines($path, [string[]]($lines | ForEach-Object { $ansi.Replace("$_", '') }), (New-Object Text.UTF8Encoding $false)) }

# 1. Contract tests
Step 'Contract tests (npx hardhat test)'
$contractOut = & npx hardhat test 2>&1 | ForEach-Object { "$_" }
$contractExit = $LASTEXITCODE
Save-Text (Join-Path $evidence 'contract-tests.txt') $contractOut
$contractOut | Select-Object -Last 3 | ForEach-Object { Write-Host "    $_" }

# 2. Backend tests (+ JUnit XML for the report)
Step 'Backend tests (pytest)'
$junit = Join-Path $work 'backend-junit.xml'
$pytestArgs = @('-m', 'pytest', 'backend/tests', '-v', "--junitxml=$junit", '-o', 'junit_family=xunit1')
if ($SkipE2E) { $pytestArgs += @('-m', 'not e2e') }
$backendOut = & $py @pytestArgs 2>&1 | ForEach-Object { "$_" }
$backendExit = $LASTEXITCODE
Save-Text (Join-Path $evidence 'backend-tests.txt') ($backendOut | Where-Object { $_ -match 'PASSED|FAILED|ERROR|SKIPPED|passed|failed|error' })
$backendOut | Select-Object -Last 1 | ForEach-Object { Write-Host "    $_" }

# 3. PII scan against the dev stack
Step 'PII scan (dev chain + backend)'
& (Join-Path $PSScriptRoot 'dev-up.ps1') -NoFlask | Out-Null
$startedFlask = $null
try { $null = Invoke-RestMethod 'http://127.0.0.1:5000/api/health' -TimeoutSec 3 } catch {
    $startedFlask = Start-Process -FilePath $py -ArgumentList @('-m', 'flask', '--app', 'backend.app', 'run', '--host', '127.0.0.1', '--port', '5000') `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $work 'flask-tests.out.log') -RedirectStandardError (Join-Path $work 'flask-tests.err.log')
    $deadline = (Get-Date).AddSeconds(30)
    while ((Get-Date) -lt $deadline) { try { $null = Invoke-RestMethod 'http://127.0.0.1:5000/api/health' -TimeoutSec 2; break } catch { Start-Sleep -Milliseconds 500 } }
}
$piiOut = & npx hardhat run scripts/pii-scan.ts --network localhost 2>&1 | ForEach-Object { "$_" } | Where-Object { $_ -notmatch 'ExperimentalWarning|--trace-warnings' }
$piiExit = $LASTEXITCODE
Save-Text (Join-Path $evidence 'pii-scan.txt') $piiOut
$piiOut | Select-Object -Last 1 | ForEach-Object { Write-Host "    $_" }
if ($startedFlask) { Stop-Process -Id $startedFlask.Id -Force -ErrorAction SilentlyContinue }

# 3b. Secret scan (git history, static/, templates/)
Step 'Secret scan'
$secretOut = & $py scripts/secret_scan.py 2>&1 | ForEach-Object { "$_" }
$secretExit = $LASTEXITCODE
Save-Text (Join-Path $evidence 'secret-scan.txt') $secretOut
$secretOut | Select-Object -Last 1 | ForEach-Object { Write-Host "    $_" }

# 4. Report
Step 'Writing docs/test-report.md'
& $py scripts/make_test_report.py --contract (Join-Path $evidence 'contract-tests.txt') --junit $junit `
    --pii (Join-Path $evidence 'pii-scan.txt') --pii-exit $piiExit --secret (Join-Path $evidence 'secret-scan.txt') --secret-exit $secretExit --out (Join-Path $root 'docs\test-report.md')
$reportExit = $LASTEXITCODE

Write-Host ''
if ($contractExit -eq 0 -and $backendExit -eq 0 -and $piiExit -eq 0 -and $secretExit -eq 0 -and $reportExit -eq 0) {
    Write-Host 'ALL PASS' -ForegroundColor Green; exit 0
} else {
    Write-Host "FAILURES: contract=$contractExit backend=$backendExit pii=$piiExit secrets=$secretExit report=$reportExit" -ForegroundColor Red; exit 1
}
