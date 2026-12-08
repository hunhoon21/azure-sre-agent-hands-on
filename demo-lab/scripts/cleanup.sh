#!/usr/bin/env bash
set -euo pipefail

RG_NAME="${RG_NAME:-rg-sre-ops-lab}"
echo "[cleanup] Deleting resource group ${RG_NAME} (--no-wait)..."
az group delete --name "$RG_NAME" --yes --no-wait
echo "[cleanup] Deletion initiated. Verify with: az group exists -n ${RG_NAME}"
