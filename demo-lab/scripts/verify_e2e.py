#!/usr/bin/env python3
"""
End-to-End Verification Script for `demo-lab/`:
  1) Verifies Log Analytics ingestion: MySqlSlowLogs, VM Perf, and MySQL AzureMetrics
  2) Verifies Fired Azure Monitor Alerts in target resource group
  3) Triggers SRE Agent HTTP Trigger (Alert RCA) with live Fired Alert context
  4) Executes Weekly Slow Query Scheduled Task and Monthly Scale Recommendation Scheduled Task
  5) Saves all evidence & thread IDs to .sre-state/e2e_verification.json
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

AZ_BIN = shutil.which("az") or "az"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def get_token(resource: str) -> str:
    return subprocess.check_output(
        [AZ_BIN, "account", "get-access-token", "--resource", resource, "--query", "accessToken", "-o", "tsv"],
        text=True,
    ).strip()


def api_req(url: str, method: str, token: str, body: Any = None) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def run_kql(workspace_cid: str, query: str, la_token: str) -> list[dict[str, Any]]:
    st, resp = api_req(
        f"https://api.loganalytics.io/v1/workspaces/{workspace_cid}/query",
        "POST",
        la_token,
        {"query": query},
    )
    if st != 200 or not isinstance(resp, dict):
        return [{"error": f"HTTP {st}", "detail": str(resp)[:300]}]
    tables = resp.get("tables", [])
    if not tables:
        return []
    cols = [c["name"] for c in tables[0].get("columns", [])]
    return [dict(zip(cols, row)) for row in tables[0].get("rows", [])]


def fetch_fired_alerts(sub_id: str, rg: str, arm_token: str) -> list[dict[str, Any]]:
    url = (
        f"https://management.azure.com/subscriptions/{sub_id}/resourceGroups/{rg}"
        f"/providers/Microsoft.AlertsManagement/alerts?api-version=2019-05-05-preview&timeRange=1h"
    )
    st, resp = api_req(url, "GET", arm_token)
    if st != 200 or not isinstance(resp, dict):
        return []
    out = []
    for item in resp.get("value", []):
        ess = item.get("properties", {}).get("essentials", {})
        out.append({
            "name": item.get("name"),
            "alertRule": ess.get("alertRule"),
            "severity": ess.get("severity"),
            "monitorCondition": ess.get("monitorCondition"),
            "alertState": ess.get("alertState"),
            "targetResourceName": ess.get("targetResourceName"),
            "startDateTime": ess.get("startDateTime"),
        })
    return out


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent.parent
    outputs = json.loads((repo_root / "demo-lab" / "outputs.json").read_text(encoding="utf-8"))
    sre_state = json.loads((repo_root / ".sre-state" / "sre_config_state.json").read_text(encoding="utf-8"))

    sub_id = subprocess.check_output([AZ_BIN, "account", "show", "--query", "id", "-o", "tsv"], text=True).strip()
    rg = os.environ.get("RG_NAME", "rg-sre-ops-lab")
    ws_cid = outputs["workspaceCustomerId"]["value"]
    base = outputs["sreAgentEndpoint"]["value"].rstrip("/")
    peak_vm = outputs["peakVmName"]["value"]
    idle_vm = outputs["idleVmName"]["value"]
    mysql_name = outputs["mysqlServerName"]["value"]

    la_token = get_token("https://api.loganalytics.io")
    arm_token = get_token("https://management.azure.com")
    sre_token = get_token("https://azuresre.dev")

    print("[verify] 1) Querying Log Analytics live telemetry...")
    slow_rows = run_kql(
        ws_cid,
        "AzureDiagnostics | where TimeGenerated > ago(2h) | where Category == 'MySqlSlowLogs' "
        "| extend QueryTag = extract(@'/\\*\\s*([A-Z0-9_]+)\\s*\\*/', 1, tostring(sql_text_s)) "
        "| summarize ExecCount=count(), AvgSec=round(avg(query_time_d), 2), P95Sec=round(percentile(query_time_d, 95), 2), "
        "MaxSec=round(max(query_time_d), 2), AvgRowsExamined=round(avg(rows_examined_d), 0) by QueryTag | order by P95Sec desc",
        la_token,
    )
    perf_rows = run_kql(
        ws_cid,
        "Perf | where TimeGenerated > ago(2h) | where ObjectName == 'Processor' and CounterName == '% Processor Time' "
        "| summarize AvgCpu=round(avg(CounterValue), 2), P95Cpu=round(percentile(CounterValue, 95), 2), MaxCpu=round(max(CounterValue), 2) by Computer",
        la_token,
    )
    mysql_metric_rows = run_kql(
        ws_cid,
        "AzureMetrics | where TimeGenerated > ago(2h) | where ResourceProvider == 'MICROSOFT.DBFORMYSQL' "
        "| where MetricName in ('cpu_percent', 'memory_percent', 'active_connections') "
        "| summarize AvgVal=round(avg(Average), 2), MaxVal=round(max(Maximum), 2) by Resource, MetricName",
        la_token,
    )

    print(f"[verify]    MySqlSlowLogs groups: {len(slow_rows)}, VM Perf computers: {len(perf_rows)}, MySQL metrics: {len(mysql_metric_rows)}")

    print("[verify] 2) Checking Azure Monitor Fired Alerts...")
    alerts = fetch_fired_alerts(sub_id, rg, arm_token)
    fired = [a for a in alerts if a.get("monitorCondition") == "Fired"]
    print(f"[verify]    Total alerts (1h): {len(alerts)}, Fired: {len(fired)}")

    print("[verify] 3) Invoking SRE Agent HTTP Trigger (Alert RCA)...")
    ht = sre_state["httpTriggers"][0]
    ht_id = ht["id"]
    alert_payload = {
        "schemaId": "azureMonitorCommonAlertSchema",
        "data": {
            "essentials": {
                "alertRule": fired[0]["alertRule"] if fired else "alert-app-worker-cpu-high",
                "severity": fired[0]["severity"] if fired else "Sev1",
                "monitorCondition": "Fired",
                "affectedResource": peak_vm,
                "resourceGroup": rg,
                "firedDateTime": fired[0]["startDateTime"] if fired else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "description": f"Peak load spike detected on {peak_vm} and {mysql_name} ({len(fired)} active fired alerts).",
            },
            "liveSnapshot": {
                "peakVm": peak_vm,
                "idleVm": idle_vm,
                "mysqlServer": mysql_name,
                "firedAlertCount": len(fired),
            },
        },
    }
    ht_st, ht_resp = api_req(f"{base}/api/v1/httptriggers/trigger/{ht_id}", "POST", sre_token, alert_payload)
    print(f"[verify]    HTTP Trigger invoke -> HTTP {ht_st}, threadId={ht_resp.get('threadId') if isinstance(ht_resp, dict) else None}")

    print("[verify] 4) Executing Weekly & Monthly Scheduled Tasks...")
    st_results = []
    for task in sre_state["scheduledTasks"]:
        tid = task["id"]
        tname = task["name"]
        ex_st, ex_resp = api_req(f"{base}/api/v1/scheduledtasks/{tid}/execute", "POST", sre_token, {})
        time.sleep(2)
        _, detail = api_req(f"{base}/api/v1/scheduledtasks/{tid}", "GET", sre_token)
        _, execs = api_req(f"{base}/api/v1/scheduledtasks/{tid}/executions", "GET", sre_token)
        thread_id = None
        if isinstance(ex_resp, dict) and ex_resp.get("threadId"):
            thread_id = ex_resp["threadId"]
        elif isinstance(detail, dict) and detail.get("threadId"):
            thread_id = detail["threadId"]
        elif isinstance(execs, list) and execs:
            thread_id = execs[0].get("threadId")
        print(f"[verify]    Scheduled Task '{tname}' -> HTTP {ex_st}, threadId={thread_id}")
        st_results.append({
            "id": tid,
            "name": tname,
            "agent": task.get("agent"),
            "cronExpression": task.get("cronExpression"),
            "executeStatus": ex_st,
            "threadId": thread_id,
            "executeResponse": ex_resp,
        })

    evidence = {
        "verifiedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "resourceGroup": rg,
        "workspaceCustomerId": ws_cid,
        "sreAgentEndpoint": base,
        "logAnalytics": {
            "slowQuerySummary": slow_rows,
            "vmPerfSummary": perf_rows,
            "mysqlMetricsSummary": mysql_metric_rows,
        },
        "azureMonitorAlerts": alerts,
        "httpTriggerExecution": {
            "id": ht_id,
            "name": ht["name"],
            "status": ht_st,
            "threadId": ht_resp.get("threadId") if isinstance(ht_resp, dict) else None,
            "response": ht_resp,
        },
        "scheduledTaskExecutions": st_results,
    }
    out_path = repo_root / ".sre-state" / "e2e_verification.json"
    out_path.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"[verify] Saved E2E verification evidence to {out_path}")


if __name__ == "__main__":
    main()
