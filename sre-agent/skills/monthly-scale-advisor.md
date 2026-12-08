---
name: monthly-scale-advisor
description: Monthly server Scale-up and Scale-down capacity advisor.
---
# Monthly Server Scale-up / Scale-down Report Playbook

1. Query live VM `Perf` and MySQL `AzureMetrics` from `@@WORKSPACE_NAME@@` (`@@WORKSPACE_CUSTOMER_ID@@`) via `QueryLogAnalyticsByWorkspaceId` (and `RunAzCliReadCommands` if needed for current SKUs).
2. If any target returns empty metrics, classify with **G1–G5** (G1 수집 지연, G2 리소스 중지, G3 DCR/Diagnostic Settings 중단, G4 미지원 카운터, G5 구간 불일치) instead of assuming values.
3. Pass observed P95 CPU values for `@@PEAK_VM_NAME@@`, `@@IDLE_VM_NAME@@`, and `@@MYSQL_SERVER_NAME@@` into `analyze-server-scaling`.
4. Present a clear Korean comparison table showing Scale-up candidates (`@@PEAK_VM_NAME@@`, `@@MYSQL_SERVER_NAME@@`) vs Scale-down candidate (`@@IDLE_VM_NAME@@`), monthly cost delta (추정), and exact `az vm resize` / `az mysql flexible-server update` commands (Review/OBO 승인 대상).
