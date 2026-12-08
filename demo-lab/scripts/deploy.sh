#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
REPO_ROOT="$(cd "${LAB_DIR}/.." && pwd)"

RG_NAME="${RG_NAME:-rg-sre-ops-lab}"
LOCATION="${LOCATION:-eastus2}"
ADMIN_USER="${ADMIN_USER:-sreops}"
ADMIN_PASSWORD="${ADMIN_PASSWORD:-}"

if [[ -z "$ADMIN_PASSWORD" && -f "${REPO_ROOT}/.env" ]]; then
  # shellcheck disable=SC1091
  source "${REPO_ROOT}/.env"
fi

if [[ -z "${ADMIN_PASSWORD:-}" ]]; then
  ADMIN_PASSWORD="SreOps!$(openssl rand -hex 6)9"
  cat > "${REPO_ROOT}/.env" <<EOF
RG_NAME=${RG_NAME}
LOCATION=${LOCATION}
ADMIN_USER=${ADMIN_USER}
ADMIN_PASSWORD=${ADMIN_PASSWORD}
EOF
  chmod 600 "${REPO_ROOT}/.env"
  echo "[deploy] Generated credentials in .env (gitignored)."
fi

DEPLOYER_OID=$(az ad signed-in-user show --query id -o tsv)
CLIENT_IP=$(curl -s https://api.ipify.org || echo "0.0.0.0")

echo "[deploy] Creating resource group ${RG_NAME} in ${LOCATION}..."
az group create --name "$RG_NAME" --location "$LOCATION" --output none

DEPLOY_NAME="sre-ops-lab-$(date +%Y%m%d%H%M%S)"
echo "[deploy] Deploying demo-lab/infra/main.bicep (${DEPLOY_NAME}, deployer=${DEPLOYER_OID}, clientIp=${CLIENT_IP})..."
az deployment group create \
  --resource-group "$RG_NAME" \
  --name "$DEPLOY_NAME" \
  --template-file "${LAB_DIR}/infra/main.bicep" \
  --parameters \
    location="$LOCATION" \
    adminUsername="$ADMIN_USER" \
    adminPassword="$ADMIN_PASSWORD" \
    deployerObjectId="$DEPLOYER_OID" \
    clientIpAddress="$CLIENT_IP" \
  --query properties.outputs \
  -o json > "${LAB_DIR}/outputs.json"

echo "[deploy] Deployment succeeded. Outputs saved to demo-lab/outputs.json."
cat "${LAB_DIR}/outputs.json"
