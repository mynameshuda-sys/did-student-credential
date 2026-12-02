# dev-up.ps1 - brings the whole demo up with one command:
#   1. creates backend\.env with local test values if it is missing
#   2. starts `npx hardhat node` in a new window (unless one is already answering)
#   3. deploys IdentityRegistry if the chain has no contract at the recorded address
#   4. seeds "Demo University" as a trusted issuer
#   5. starts Flask on http://127.0.0.1:5000 (debug OFF) in this window
# Restarting the chain wipes it; just run this script again.
# Usage (from anywhere):  .\scripts\dev-up.ps1  [-NoFlask]
param([switch]$NoFlask)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$rpc = 'http://127.0.0.1:8545'
$py = Join-Path $root '.venv\Scripts\python.exe'

function Invoke-Rpc([string]$method, $params) {
    $body = @{ jsonrpc = '2.0'; id = 1; method = $method; params = $params } | ConvertTo-Json -Compress
    return (Invoke-RestMethod -Uri $rpc -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 3).result
}
function Test-Chain { try { $null = Invoke-Rpc 'eth_chainId' @(); return $true } catch { return $false } }
function Step([string]$text) { Write-Host "==> $text" -ForegroundColor Cyan }

if (-not (Test-Path $py)) { throw "No .venv found. Run: py -3 -m venv .venv ; .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt" }
if (-not (Test-Path (Join-Path $root 'node_modules'))) { Step 'Installing Node packages'; npm install }

Step 'Checking backend\.env'
if (-not (Test-Path (Join-Path $root 'backend\.env'))) {
    npx hardhat run scripts/new-dev-env.ts
    if ($LASTEXITCODE -ne 0) { throw 'Could not create backend\.env' }
} else { Write-Host '    backend\.env present (not modified)' }

Step 'Starting the local chain'
if (Test-Chain) {
    Write-Host "    a node is already answering at $rpc"
} else {
    Start-Process -FilePath 'powershell.exe' -WorkingDirectory $root -ArgumentList @('-NoExit', '-Command', 'Write-Host "Hardhat node - close this window to stop the chain"; npx hardhat node')
    $deadline = (Get-Date).AddSeconds(90)
    while (-not (Test-Chain)) {
        if ((Get-Date) -gt $deadline) { throw "The chain did not start within 90 s. Check the Hardhat node window." }
        Start-Sleep -Milliseconds 500
    }
    Write-Host "    chain is up at $rpc"
}

Step 'Deploying the contract (if needed)'
$needDeploy = $true
$depFile = Join-Path $root 'deployments\localhost.json'
if (Test-Path $depFile) {
    $dep = Get-Content $depFile -Raw | ConvertFrom-Json
    $code = Invoke-Rpc 'eth_getCode' @($dep.address, 'latest')
    if ($code -and $code -ne '0x') { $needDeploy = $false; Write-Host "    contract already deployed at $($dep.address)" }
}
if ($needDeploy) {
    npx hardhat run scripts/deploy.ts --network localhost
    if ($LASTEXITCODE -ne 0) { throw 'Deployment failed' }
    # A fresh contract means the old app database (offers, issued index, requests) refers to a
    # chain that no longer exists. Keep it, renamed, instead of mixing old and new data.
    $db = Join-Path $root 'backend\instance\app.db'
    if (Test-Path $db) {
        $old = Join-Path $root ('backend\instance\app-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.db.old')
        Move-Item $db $old
        Write-Host "    previous app database kept as $(Split-Path -Leaf $old)"
    }
}

Step 'Seeding Demo University as a trusted issuer'
npx hardhat run scripts/seed-demo.ts --network localhost
if ($LASTEXITCODE -ne 0) { throw 'Seeding failed' }

if ($NoFlask) { Step 'Done (Flask not started because of -NoFlask)'; exit 0 }

Step 'Starting Flask on http://127.0.0.1:5000  (Ctrl+C to stop)'
Write-Host '    Admin and Issuer pages need the tokens from backend\.env (ADMIN_API_TOKEN, ISSUER_API_TOKEN).'
& $py -m flask --app backend.app run --host 127.0.0.1 --port 5000
