# Starts everything: local blockchain (new window), contract deploy + Demo University, web app.
# Usage (PowerShell, in this folder):  .\run.ps1      then open http://127.0.0.1:5000
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Test-Chain {
    try {
        $body = '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}'
        Invoke-RestMethod http://127.0.0.1:8545 -Method Post -ContentType 'application/json' -Body $body -TimeoutSec 2 | Out-Null
        return $true
    } catch { return $false }
}

if (-not (Test-Chain)) {
    Start-Process powershell -WorkingDirectory $PSScriptRoot -ArgumentList '-NoExit', '-Command', 'npx hardhat node'
    while (-not (Test-Chain)) { Start-Sleep -Milliseconds 500 }
}
npx hardhat run scripts/deploy.ts --network localhost
if ($LASTEXITCODE -ne 0) { throw 'Deployment failed' }
.\.venv\Scripts\python.exe -m flask --app backend/app.py run --host 127.0.0.1 --port 5000
