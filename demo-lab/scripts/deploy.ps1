#Requires -Version 5.1
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LabDir = Split-Path -Parent $ScriptDir
$RepoRoot = Split-Path -Parent $LabDir

$RgName = if ($env:RG_NAME) { $env:RG_NAME } else { "rg-sre-ops-lab" }
$Location = if ($env:LOCATION) { $env:LOCATION } else { "eastus2" }
$AdminUser = if ($env:ADMIN_USER) { $env:ADMIN_USER } else { "sreops" }
$AdminPassword = if ($env:ADMIN_PASSWORD) { $env:ADMIN_PASSWORD } else { "" }

$EnvPath = Join-Path $RepoRoot ".env"
if (-not $AdminPassword -and (Test-Path $EnvPath)) {
    foreach ($line in Get-Content $EnvPath) {
        if ($line -match '^\s*([^#=\s]+)\s*=\s*(.+?)\s*$') {
            switch ($Matches[1]) {
                "RG_NAME" { if (-not $env:RG_NAME) { $RgName = $Matches[2].Trim('"', "'") } }
                "LOCATION" { if (-not $env:LOCATION) { $Location = $Matches[2].Trim('"', "'") } }
                "ADMIN_USER" { if (-not $env:ADMIN_USER) { $AdminUser = $Matches[2].Trim('"', "'") } }
                "ADMIN_PASSWORD" { $AdminPassword = $Matches[2].Trim('"', "'") }
            }
        }
    }
}

if (-not $AdminPassword) {
    $randBytes = New-Object byte[] 6
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($randBytes)
    $hex = ($randBytes | ForEach-Object { $_.ToString("x2") }) -join ""
    $AdminPassword = "SreOps!${hex}9"
    @(
        "RG_NAME=$RgName"
        "LOCATION=$Location"
        "ADMIN_USER=$AdminUser"
        "ADMIN_PASSWORD=$AdminPassword"
    ) | Set-Content -Path $EnvPath -Encoding UTF8
    Write-Host "[deploy] Generated credentials in .env (gitignored)."
}

$DeployerOid = (az ad signed-in-user show --query id -o tsv).Trim()
try {
    $ClientIp = (Invoke-RestMethod -Uri "https://api.ipify.org" -TimeoutSec 10).Trim()
} catch {
    $ClientIp = "0.0.0.0"
}

Write-Host "[deploy] Creating resource group $RgName in $Location..."
az group create --name $RgName --location $Location --output none

$DeployName = "sre-ops-lab-" + (Get-Date -Format "yyyyMMddHHmmss")
$TemplateFile = Join-Path $LabDir "infra\main.bicep"
$OutputsFile = Join-Path $LabDir "outputs.json"

Write-Host "[deploy] Deploying demo-lab/infra/main.bicep ($DeployName, deployer=$DeployerOid, clientIp=$ClientIp)..."
$outputs = az deployment group create `
    --resource-group $RgName `
    --name $DeployName `
    --template-file $TemplateFile `
    --parameters `
        location=$Location `
        adminUsername=$AdminUser `
        adminPassword=$AdminPassword `
        deployerObjectId=$DeployerOid `
        clientIpAddress=$ClientIp `
    --query properties.outputs `
    -o json

$outputs | Set-Content -Path $OutputsFile -Encoding UTF8
Write-Host "[deploy] Deployment succeeded. Outputs saved to demo-lab/outputs.json."
Get-Content $OutputsFile
