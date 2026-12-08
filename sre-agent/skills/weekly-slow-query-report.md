---
name: weekly-slow-query-report
description: Weekly MySQL Slow Query KQL analysis and index tuning report.
---
# Weekly MySQL Slow Query Report Playbook

1. Consult `infra-inventory.md` and call `query-log-analytics` with `query_category='slow_query_summary'` for `@@WORKSPACE_NAME@@` (`@@WORKSPACE_CUSTOMER_ID@@`).
2. Execute `QueryLogAnalyticsByWorkspaceId` on `@@WORKSPACE_CUSTOMER_ID@@` for `AzureDiagnostics | where Category == 'MySqlSlowLogs'`.
3. If 0 rows are returned, classify the cause using **G1–G5** (G1 수집 지연, G2 리소스 중지, G3 Diagnostic Settings/slow_query_log 중단, G4 미지원 카테고리, G5 조회·평가 구간 불일치) and report `0건` explicitly.
4. Rank Top Slow Queries by P95 duration, execution count, and `rows_examined_d`, then provide copy-pasteable `CREATE INDEX` DDL (Review 승인 대상) while clearly separating live observed data from estimates.
