#Requires -Version 5.1
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RgName = if ($env:RG_NAME) { $env:RG_NAME } else { "rg-sre-ops-lab" }
Write-Host "[cleanup] Deleting resource group $RgName (--no-wait)..."
az group delete --name $RgName --yes --no-wait
Write-Host "[cleanup] Deletion initiated. Verify with: az group exists -n $RgName"
