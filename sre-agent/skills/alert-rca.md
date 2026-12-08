---
name: alert-rca
description: Automated RCA playbook for Azure Monitor Metric and Log Alerts.
---
# Server Metric & Slow Query Alert RCA Playbook

1. Consult `infra-inventory.md` and call `query-log-analytics` for workspace `@@WORKSPACE_NAME@@` (`@@WORKSPACE_CUSTOMER_ID@@`).
2. Run `QueryLogAnalyticsByWorkspaceId` against `@@WORKSPACE_CUSTOMER_ID@@` for `Perf`, `AzureMetrics`, and `AzureDiagnostics | where Category == 'MySqlSlowLogs'`.
3. Correlate the fired alert with live root cause evidence and invoke `analyze-server-scaling` when saturation is observed.
4. If any query returns 0 rows or empty metrics, classify the absence using **G1–G5** instead of guessing:
   - **G1 수집 지연**: 최근 3~5분 내 수집 지연 가능성 (조회 구간 확장 확인)
   - **G2 리소스 중지**: 대상 VM/DB가 Deallocated/Stopped 상태
   - **G3 DCR/수집 중단**: AMA 확장 또는 Diagnostic Settings 비활성화
   - **G4 미지원 메트릭**: 리소스 유형 또는 Linux AMA에서 미제공 카운터
   - **G5 알럿 평가 구간 오류**: 경보 윈도우와 KQL 조회 시각 불일치
5. Output concise Korean markdown tables (KST): 1) Alert & Impact Summary, 2) Root Cause Evidence (실측 vs 추정 구분), 3) Immediate Remediation (CLI/SQL, Review/OBO 승인 대상).
