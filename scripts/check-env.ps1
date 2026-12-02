# check-env.ps1 - checks that the development environment is ready.
# Prints PASS or FAIL per item, with a plain-language hint for each failure.
# Usage (from the repo root):  .\scripts\check-env.ps1
# It reads only RPC_URL from backend\.env (if present). It never prints secrets.

$ErrorActionPreference = 'Continue'
$root = Split-Path -Parent $PSScriptRoot
$failures = 0

function Write-Result([string]$name, [bool]$ok, [string]$detail, [string]$hint) {
    if ($ok) {
        Write-Host ("PASS  {0,-34} {1}" -f $name, $detail)
    } else {
        Write-Host ("FAIL  {0,-34} {1}" -f $name, $detail) -ForegroundColor Red
        Write-Host ("      hint: {0}" -f $hint) -ForegroundColor Yellow
        $script:failures++
    }
}

function Invoke-Rpc([string]$url, [string]$method, $params) {
    $body = @{ jsonrpc = '2.0'; id = 1; method = $method; params = $params } | ConvertTo-Json -Compress
    $r = Invoke-RestMethod -Uri $url -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 5
    return $r.result
}

# 1. Node.js >= 22.13 (Hardhat 3 requirement)
try {
    $nodeVer = (& node --version).Trim().TrimStart('v')
    $v = [version]$nodeVer
    Write-Result 'Node.js >= 22.13' ($v -ge [version]'22.13.0') "v$nodeVer" 'Install the current Node.js LTS from https://nodejs.org and reopen PowerShell.'
} catch {
    Write-Result 'Node.js >= 22.13' $false 'not found' 'Install the current Node.js LTS from https://nodejs.org and reopen PowerShell.'
}

# 2. npm
try {
    $npmVer = (& npm --version).Trim()
    Write-Result 'npm' $true "v$npmVer" ''
} catch {
    Write-Result 'npm' $false 'not found' 'npm ships with Node.js; reinstall Node.js.'
}

# 3. Python virtual environment >= 3.11
$py = Join-Path $root '.venv\Scripts\python.exe'
if (Test-Path $py) {
    $pyVer = (& $py -c "import sys; print('.'.join(map(str, sys.version_info[:3])))").Trim()
    Write-Result 'Python (.venv) >= 3.11' ([version]$pyVer -ge [version]'3.11.0') "v$pyVer" 'Recreate the venv with Python 3.11+: py -3 -m venv .venv'
} else {
    Write-Result 'Python (.venv) >= 3.11' $false 'no .venv' 'Run: py -3 -m venv .venv ; .\.venv\Scripts\Activate.ps1 ; pip install -r backend\requirements.txt'
}

# 4. Python packages import
if (Test-Path $py) {
    $out = & $py -c "import flask, web3, eth_account, jcs, dotenv, pytest, requests; print('web3', web3.__version__)" 2>&1
    Write-Result 'Python packages import' ($LASTEXITCODE -eq 0) ("$out".Trim()) 'Run: .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt'
}

# 5. RPC_URL (from backend\.env if present, else the default)
$rpc = 'http://127.0.0.1:8545'
$envFile = Join-Path $root 'backend\.env'
if (Test-Path $envFile) {
    $line = Get-Content $envFile | Where-Object { $_ -match '^\s*RPC_URL\s*=' } | Select-Object -First 1
    if ($line) { $rpc = ($line -split '=', 2)[1].Trim() }
}
Write-Result 'backend\.env present' (Test-Path $envFile) '' 'Run: npx hardhat run scripts/new-dev-env.ts  (creates local test values)'

# 6. Node answers, chain ID 31337, accounts funded
try {
    $chainHex = Invoke-Rpc $rpc 'eth_chainId' @()
    Write-Result 'Chain answers at RPC_URL' $true $rpc ''
    $chainId = [Convert]::ToInt64($chainHex.Substring(2), 16)
    Write-Result 'Chain ID is 31337' ($chainId -eq 31337) "$chainId" 'You are connected to the wrong chain. Use the local Hardhat node.'
    $accounts = @(Invoke-Rpc $rpc 'eth_accounts' @())
    if ($accounts.Count -ge 2) {
        $funded = 0
        foreach ($a in $accounts[0..1]) {
            $bal = Invoke-Rpc $rpc 'eth_getBalance' @($a, 'latest')
            if ($bal -ne '0x0') { $funded++ }
        }
        Write-Result 'Accounts #0 and #1 have balance' ($funded -eq 2) "$($accounts.Count) accounts" 'Restart the local node: npx hardhat node'
    } else {
        Write-Result 'Accounts #0 and #1 have balance' $false 'no accounts' 'Restart the local node: npx hardhat node'
    }
} catch {
    Write-Result 'Chain answers at RPC_URL' $false $rpc 'Start the local chain in another window: npx hardhat node'
}

Write-Host ''
if ($failures -eq 0) { Write-Host 'ALL PASS' -ForegroundColor Green; exit 0 }
else { Write-Host "$failures check(s) FAILED" -ForegroundColor Red; exit 1 }
