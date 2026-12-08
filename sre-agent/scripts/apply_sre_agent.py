#!/usr/bin/env python3
"""
Configure an existing (or demo-lab) Azure SRE Agent from parameterized templates in `sre-agent/`.

Resolves @@...@@ placeholders in memory from (highest to lowest priority):
  1) CLI arguments (--sre-endpoint, --resource-group, --location, --workspace-name,
     --workspace-id, --mysql-server, --peak-vm, --idle-vm, --action-group)
  2) Environment variables & repository `.env`
  3) Optional `demo-lab/outputs.json` (only if demo-lab was deployed)

Never mutates tracked template files. Validates zero unresolved placeholders,
explicit deny rules in `tool-access-policy.json`, and Python syntax of `stop-validation-hook.py`.

Usage:
  python3 sre-agent/scripts/apply_sre_agent.py --dry-run \
      --sre-endpoint https://my-sre.eastus2.azuresre.ai \
      --resource-group rg-prod-ops \
      --workspace-name law-prod-01 \
      --workspace-id 11111111-2222-3333-4444-555555555555

  python3 sre-agent/scripts/apply_sre_agent.py  # reads .env or demo-lab/outputs.json and applies
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

AZ_BIN = shutil.which("az") or "az"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PLACEHOLDER_PATTERN = re.compile(r"@@[A-Z0-9_]+@@")

TOOL_METADATA: list[dict[str, Any]] = [
    {
        "name": "query-log-analytics",
        "description": "Returns Log Analytics Workspace ID, single-aggregation KQL queries for MySqlSlowLogs, VM Perf, and AzureMetrics, plus composite index DDL hints (<=1.2KB).",
        "params": [
            {"name": "query_category", "type": "string", "description": "Category: slow_query, slow_query_summary, vm_perf, or mysql_metrics", "required": True, "value": None},
            {"name": "lookback_hours", "type": "string", "description": "Lookback hours (default 24, max 720)", "required": False, "value": None},
        ],
        "test_args": {"query_category": "slow_query_summary", "lookback_hours": "24"},
    },
    {
        "name": "analyze-server-scaling",
        "description": "Calculates Scale-up and Scale-down SKU recommendations, monthly USD cost deltas, and Review-only Azure CLI resize commands for VMs and MySQL Flexible Server (<=1.2KB).",
        "params": [
            {"name": "peak_vm_p95_cpu", "type": "string", "description": "Observed P95 CPU % for peak application VM", "required": False, "value": None},
            {"name": "idle_vm_p95_cpu", "type": "string", "description": "Observed P95 CPU % for idle batch VM", "required": False, "value": None},
            {"name": "mysql_p95_cpu", "type": "string", "description": "Observed P95 CPU % for MySQL Flexible Server", "required": False, "value": None},
        ],
        "test_args": {"peak_vm_p95_cpu": "91.5", "idle_vm_p95_cpu": "1.8", "mysql_p95_cpu": "67.2"},
    },
    {
        "name": "convert-alert-to-azure-monitor",
        "description": "Converts a legacy Grafana/Slack alert definition into Azure Monitor Metric Alert Bicep and SRE Agent integration guidance (<=1.2KB).",
        "params": [
            {"name": "alert_name", "type": "string", "description": "Legacy alert slug name", "required": True, "value": None},
            {"name": "metric_name", "type": "string", "description": "Azure Monitor metric name (e.g., Percentage CPU, cpu_percent)", "required": True, "value": None},
            {"name": "threshold", "type": "string", "description": "Numeric threshold", "required": True, "value": None},
            {"name": "target_type", "type": "string", "description": "Azure resource type", "required": False, "value": None},
        ],
        "test_args": {"alert_name": "app-worker-cpu-high", "metric_name": "Percentage CPU", "threshold": "75", "target_type": "Microsoft.Compute/virtualMachines"},
    },
]

SKILL_METADATA: list[dict[str, Any]] = [
    {
        "name": "alert-rca",
        "description": "Investigates fired Azure Monitor alerts for application VMs and MySQL Flexible Server, correlates Log Analytics MySqlSlowLogs and VM Perf metrics, and produces Korean RCA and remediation commands.",
        "tools": ["query-log-analytics", "analyze-server-scaling"],
    },
    {
        "name": "weekly-slow-query-report",
        "description": "Generates the weekly MySQL Slow Query Report from Log Analytics AzureDiagnostics(MySqlSlowLogs) with query fingerprints, P95 latency, rows examined, and CREATE INDEX DDL.",
        "tools": ["query-log-analytics"],
    },
    {
        "name": "monthly-scale-advisor",
        "description": "Generates the monthly server Scale-up and Scale-down report comparing peak VMs/MySQL against idle batch servers with SKU changes, USD cost deltas, and Azure CLI commands.",
        "tools": ["query-log-analytics", "analyze-server-scaling"],
    },
    {
        "name": "slack-to-azure-monitor-migrator",
        "description": "Migrates legacy Grafana/Slack alert rules into Azure Monitor Metric/Scheduled Query Alert Bicep templates integrated with Azure SRE Agent.",
        "tools": ["convert-alert-to-azure-monitor"],
    },
]

SUBAGENT_NAMES = [
    "alert_rca_responder",
    "kql_slowquery_analyst",
    "capacity_scale_advisor",
]

SCHEDULED_TASK_NAMES = [
    "weekly-slow-query-report",
    "monthly-scale-recommendation",
]

HTTP_TRIGGER_NAME = "alert-rca-http-trigger"


def load_dotenv(env_path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not env_path.exists():
        return values
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        values[k.strip()] = v.strip().strip('"').strip("'")
    return values


def pick(cli_val: str | None, env_key: str, env_vars: dict[str, str], outputs: dict[str, Any], out_key: str | None, default: str | None) -> str | None:
    if cli_val:
        return cli_val
    if os.environ.get(env_key):
        return os.environ[env_key]
    if env_vars.get(env_key):
        return env_vars[env_key]
    if out_key and out_key in outputs and isinstance(outputs[out_key], dict):
        val = outputs[out_key].get("value")
        if val:
            return str(val)
    return default


def load_runtime_context(repo_root: Path, args: argparse.Namespace) -> tuple[dict[str, str], dict[str, str]]:
    env_vars = load_dotenv(repo_root / ".env")
    outputs: dict[str, Any] = {}
    for candidate in (repo_root / "demo-lab" / "outputs.json", repo_root / "outputs.json"):
        if candidate.exists():
            outputs = json.loads(candidate.read_text(encoding="utf-8"))
            break

    rg = pick(args.resource_group, "RG_NAME", env_vars, outputs, None, "rg-sre-ops-lab" if args.dry_run else None)
    location = pick(args.location, "LOCATION", env_vars, outputs, "location", "eastus2")
    ws_name = pick(args.workspace_name, "WORKSPACE_NAME", env_vars, outputs, "workspaceName", "law-ops-000000" if args.dry_run else None)
    ws_id = pick(args.workspace_id, "WORKSPACE_CUSTOMER_ID", env_vars, outputs, "workspaceCustomerId", "00000000-0000-0000-0000-000000000000" if args.dry_run else None)
    mysql = pick(args.mysql_server, "MYSQL_SERVER_NAME", env_vars, outputs, "mysqlServerName", "mysql-ops-000000")
    peak_vm = pick(args.peak_vm, "PEAK_VM_NAME", env_vars, outputs, "peakVmName", "vm-app-peak-01")
    idle_vm = pick(args.idle_vm, "IDLE_VM_NAME", env_vars, outputs, "idleVmName", "vm-batch-idle-01")
    endpoint = pick(args.sre_endpoint, "SRE_AGENT_ENDPOINT", env_vars, outputs, "sreAgentEndpoint", "https://sre-ops-sample.eastus2.azuresre.ai" if args.dry_run else None)
    action_group = pick(args.action_group, "ACTION_GROUP_NAME", env_vars, outputs, "actionGroupName", "")

    missing = [
        name for name, val in (
            ("--sre-endpoint / SRE_AGENT_ENDPOINT", endpoint),
            ("--resource-group / RG_NAME", rg),
            ("--workspace-name / WORKSPACE_NAME", ws_name),
            ("--workspace-id / WORKSPACE_CUSTOMER_ID", ws_id),
        )
        if not val
    ]
    if missing:
        raise ValueError(
            "Missing required target parameters: "
            + ", ".join(missing)
            + ". Pass CLI flags, create .env from .env.example, or run with --dry-run."
        )

    placeholders = {
        "@@RESOURCE_GROUP@@": str(rg),
        "@@LOCATION@@": str(location),
        "@@WORKSPACE_NAME@@": str(ws_name),
        "@@WORKSPACE_CUSTOMER_ID@@": str(ws_id),
        "@@MYSQL_SERVER_NAME@@": str(mysql),
        "@@PEAK_VM_NAME@@": str(peak_vm),
        "@@IDLE_VM_NAME@@": str(idle_vm),
    }
    runtime = {
        "rg": str(rg),
        "endpoint": str(endpoint),
        "action_group": str(action_group or ""),
    }
    return placeholders, runtime


def render_text(raw: str, placeholders: dict[str, str], source_label: str) -> str:
    rendered = raw
    for token, value in placeholders.items():
        rendered = rendered.replace(token, value)
    leftover = sorted(set(PLACEHOLDER_PATTERN.findall(rendered)))
    if leftover:
        raise ValueError(f"Unresolved placeholders in {source_label}: {leftover}")
    return rendered


def get_sre_token() -> str:
    return subprocess.check_output(
        [AZ_BIN, "account", "get-access-token", "--resource", "https://azuresre.dev", "--query", "accessToken", "-o", "tsv"],
        text=True,
    ).strip()


def api_req(base: str, method: str, path: str, token: str, body: Any = None) -> tuple[int, Any]:
    url = f"{base.rstrip('/')}{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", errors="replace")


def build_rendered_bundle(sre_dir: Path, placeholders: dict[str, str]) -> dict[str, Any]:
    tools = []
    for meta in TOOL_METADATA:
        src = sre_dir / "tools" / f"{meta['name']}.py"
        code = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        tools.append({**meta, "code": code})

    skills = []
    for meta in SKILL_METADATA:
        src = sre_dir / "skills" / f"{meta['name']}.md"
        content = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        skills.append({**meta, "skillContent": content})

    ci_src = sre_dir / "custom-instructions.md"
    custom_instructions = render_text(ci_src.read_text(encoding="utf-8"), placeholders, str(ci_src))

    subagents = []
    for name in SUBAGENT_NAMES:
        src = sre_dir / "subagents" / f"{name}.json"
        rendered = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        subagents.append(json.loads(rendered))

    ht_src = sre_dir / "automations" / f"{HTTP_TRIGGER_NAME}.json"
    http_trigger = json.loads(render_text(ht_src.read_text(encoding="utf-8"), placeholders, str(ht_src)))

    scheduled_tasks = []
    for name in SCHEDULED_TASK_NAMES:
        src = sre_dir / "automations" / f"{name}.json"
        rendered = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        scheduled_tasks.append(json.loads(rendered))

    knowledge_files = []
    kb_dir = sre_dir / "knowledge"
    if kb_dir.exists():
        for src in sorted(kb_dir.glob("*.md")):
            rendered = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
            knowledge_files.append({"name": src.name, "content": rendered})

    policy_src = sre_dir / "tool-access-policy.json"
    tool_policy = json.loads(render_text(policy_src.read_text(encoding="utf-8"), placeholders, str(policy_src)))
    if not tool_policy.get("deny"):
        raise ValueError("sre-agent/tool-access-policy.json must define explicit deny rules.")

    hook_src = sre_dir / "hooks" / "stop-validation-hook.py"
    stop_hook_code = render_text(hook_src.read_text(encoding="utf-8"), placeholders, str(hook_src))
    compile(stop_hook_code, str(hook_src), "exec")

    return {
        "tools": tools,
        "skills": skills,
        "customInstructions": custom_instructions,
        "subagents": subagents,
        "httpTrigger": http_trigger,
        "scheduledTasks": scheduled_tasks,
        "knowledgeFiles": knowledge_files,
        "toolAccessPolicy": tool_policy,
        "stopHook": {"name": hook_src.name, "bytes": len(stop_hook_code.encode("utf-8"))},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Apply parameterized SRE Agent config from sre-agent/ templates.")
    parser.add_argument("--dry-run", action="store_true", help="Render and validate locally without calling Azure APIs.")
    parser.add_argument("--sre-endpoint", help="Existing Azure SRE Agent endpoint URL (https://<name>.<region>.azuresre.ai)")
    parser.add_argument("--resource-group", help="Target Azure resource group name")
    parser.add_argument("--location", help="Target Azure region (default: eastus2)")
    parser.add_argument("--workspace-name", help="Log Analytics Workspace name")
    parser.add_argument("--workspace-id", help="Log Analytics Workspace Customer ID (GUID)")
    parser.add_argument("--mysql-server", help="MySQL Flexible Server name")
    parser.add_argument("--peak-vm", help="High-load application VM name")
    parser.add_argument("--idle-vm", help="Idle batch VM name")
    parser.add_argument("--action-group", help="Optional Azure Monitor Action Group name to wire HTTP Trigger")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    sre_dir = Path(__file__).resolve().parent.parent
    repo_root = sre_dir.parent

    placeholders, runtime = load_runtime_context(repo_root, args)
    bundle = build_rendered_bundle(sre_dir, placeholders)

    if args.dry_run:
        summary = {
            "mode": "dry-run",
            "placeholdersResolved": placeholders,
            "endpoint": runtime["endpoint"],
            "counts": {
                "tools": len(bundle["tools"]),
                "skills": len(bundle["skills"]),
                "subagents": len(bundle["subagents"]),
                "httpTriggers": 1,
                "scheduledTasks": len(bundle["scheduledTasks"]),
                "knowledgeFiles": len(bundle["knowledgeFiles"]),
                "policyAllow": len(bundle["toolAccessPolicy"].get("allow", [])),
                "policyDeny": len(bundle["toolAccessPolicy"].get("deny", [])),
                "stopHookValidated": True,
                "customInstructionsLines": len(bundle["customInstructions"].splitlines()),
            },
            "unresolvedPlaceholders": 0,
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    base = runtime["endpoint"]
    rg = runtime["rg"]
    ag_name = runtime["action_group"]

    print(f"[sre] Configuring SRE Agent at {base}")
    token = get_sre_token()
    state: dict[str, Any] = {"endpoint": base, "tools": {}, "skills": {}, "agents": {}, "httpTriggers": [], "scheduledTasks": []}

    for t in bundle["tools"]:
        payload = {
            "name": t["name"],
            "type": "ExtendedAgentTool",
            "properties": {
                "type": "PythonFunctionTool",
                "description": t["description"],
                "functionCode": t["code"],
                "timeoutSeconds": 60,
                "dependencies": [],
                "authEnabled": False,
                "authScopes": None,
                "connector": None,
                "parameters": t["params"],
                "attributes": [],
                "toolMode": "Auto",
            },
        }
        st, _ = api_req(base, "PUT", f"/api/v2/extendedAgent/tools/{t['name']}", token, payload)
        tst, tresp = api_req(base, "POST", "/api/v1/extendedAgent/tools/python/test", token, {
            "functionCode": t["code"],
            "parameters": t["test_args"],
            "dependencies": [],
            "timeoutSeconds": 30,
        })
        print(f"[sre] Tool {t['name']}: PUT={st}, TEST={tst} (success={isinstance(tresp, dict) and tresp.get('success')})")
        state["tools"][t["name"]] = {"putStatus": st, "testStatus": tst, "testSuccess": isinstance(tresp, dict) and tresp.get("success")}

    for s in bundle["skills"]:
        payload = {
            "name": s["name"],
            "type": "Skill",
            "properties": {
                "description": s["description"],
                "tools": s["tools"],
                "skillContent": s["skillContent"],
                "additionalFiles": [],
            },
        }
        st, _ = api_req(base, "PUT", f"/api/v2/extendedAgent/skills/{s['name']}", token, payload)
        print(f"[sre] Skill {s['name']}: PUT={st}")
        state["skills"][s["name"]] = {"putStatus": st}

    ci_st, _ = api_req(base, "PUT", "/api/v2/agent/customInstructions", token, {"instructions": bundle["customInstructions"]})
    print(f"[sre] CustomInstructions: PUT={ci_st}")

    for subagent in bundle["subagents"]:
        name = subagent["name"]
        st, _ = api_req(base, "PUT", f"/api/v2/extendedAgent/agents/{name}", token, subagent)
        print(f"[sre] Subagent {name}: PUT={st}")
        state["agents"][name] = {"putStatus": st}

    _, existing_ht = api_req(base, "GET", "/api/v1/httptriggers", token)
    ht_by_name = {item["name"]: item for item in (existing_ht if isinstance(existing_ht, list) else [])}
    ht_spec = bundle["httpTrigger"]
    if ht_spec["name"] in ht_by_name:
        ht_item = ht_by_name[ht_spec["name"]]
        print(f"[sre] HTTP Trigger exists: {ht_item['name']} ({ht_item['id']})")
    else:
        st, ht_item = api_req(base, "POST", "/api/v1/httptriggers/create", token, ht_spec)
        print(f"[sre] HTTP Trigger created: {ht_spec['name']} -> HTTP {st}")
    state["httpTriggers"].append(ht_item)

    trigger_url = ht_item.get("triggerUrl") if isinstance(ht_item, dict) else None
    if trigger_url and ag_name:
        print(f"[sre] Wiring Action Group {ag_name} -> {trigger_url}")
        sub_id = subprocess.check_output([AZ_BIN, "account", "show", "--query", "id", "-o", "tsv"], text=True).strip()
        ag_body = json.dumps({
            "location": "Global",
            "properties": {
                "groupShortName": "sreopsag",
                "enabled": True,
                "webhookReceivers": [{
                    "name": "sre-agent-http-trigger",
                    "serviceUri": trigger_url,
                    "useCommonAlertSchema": True,
                }],
            },
        })
        subprocess.run(
            [
                AZ_BIN, "rest", "--method", "PUT",
                "--uri", f"/subscriptions/{sub_id}/resourceGroups/{rg}/providers/Microsoft.Insights/actionGroups/{ag_name}?api-version=2023-01-01",
                "--body", ag_body,
                "--output", "none",
            ],
            check=False,
        )

    _, existing_st = api_req(base, "GET", "/api/v1/scheduledtasks", token)
    st_by_name = {item["name"]: item for item in (existing_st if isinstance(existing_st, list) else [])}
    for spec in bundle["scheduledTasks"]:
        if spec["name"] in st_by_name:
            item = st_by_name[spec["name"]]
            print(f"[sre] Scheduled Task exists: {item['name']} ({item['id']})")
        else:
            st, item = api_req(base, "POST", "/api/v1/scheduledtasks", token, spec)
            print(f"[sre] Scheduled Task created: {spec['name']} -> HTTP {st}")
        state["scheduledTasks"].append(item)

    state_dir = repo_root / ".sre-state"
    state_dir.mkdir(exist_ok=True)
    (state_dir / "sre_config_state.json").write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[sre] Saved .sre-state/sre_config_state.json successfully.")


if __name__ == "__main__":
    main()
