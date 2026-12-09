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
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

AZ_BIN = shutil.which("az") or "az"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

PLACEHOLDER_PATTERN = re.compile(r"@@[A-Z0-9_]+@@")
APPEND_START_MARKER = "<!-- sre-hands-on:start -->"
APPEND_END_MARKER = "<!-- sre-hands-on:end -->"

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
    action_group = args.action_group if args.action_group is not None else pick(
        None, "ACTION_GROUP_NAME", env_vars, outputs, "actionGroupName", ""
    )
    if args.no_action_group:
        action_group = ""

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


_LAST_RESPONSE_HEADERS: dict[str, str] = {}


def api_req(
    base: str, method: str, path: str, token: str, body: Any = None,
    content_type: str = "application/json",
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, Any]:
    url = f"{base.rstrip('/')}{path}"
    data = body if isinstance(body, bytes) else (json.dumps(body).encode("utf-8") if body is not None else None)
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Bearer {token}")
    if data is not None:
        req.add_header("Content-Type", content_type)
    if extra_headers:
        for header_name, header_val in extra_headers.items():
            req.add_header(header_name, header_val)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            _LAST_RESPONSE_HEADERS.clear()
            _LAST_RESPONSE_HEADERS.update({k.lower(): v for k, v in resp.headers.items()})
            raw = resp.read().decode("utf-8")
            try:
                return resp.status, json.loads(raw) if raw else {}
            except Exception:
                return resp.status, raw
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"SRE API {method} {path} failed: HTTP {e.code} {e.reason}") from e


def upload_knowledge(base: str, token: str, document: dict[str, str]) -> int:
    boundary = f"sre-knowledge-{uuid.uuid4().hex}"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="files"; filename="{document["name"]}"\r\n'
        "Content-Type: text/markdown; charset=utf-8\r\n\r\n"
        f'{document["content"]}\r\n'
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    status, _ = api_req(
        base, "POST", "/api/v1/AgentMemory/upload", token, body,
        content_type=f"multipart/form-data; boundary={boundary}",
    )
    return status


def apply_tool_policy(base: str, token: str, policy: dict[str, Any]) -> int:
    path = "/api/v2/agent/settings/global"
    _LAST_RESPONSE_HEADERS.clear()
    _, settings = api_req(base, "GET", path, token)
    etag = _LAST_RESPONSE_HEADERS.get("etag")
    if not isinstance(settings, dict):
        raise ValueError("Global agent settings must be a JSON object.")
    permissions = settings.get("permissions", {})
    if permissions is None:
        permissions = {}
    if not isinstance(permissions, dict):
        raise ValueError("Global permissions must be a JSON object.")
    permissions = dict(permissions)
    for kind in ("allow", "deny"):
        existing = permissions.get(kind, [])
        desired = policy.get(kind, [])
        if not isinstance(existing, list) or not isinstance(desired, list):
            raise ValueError(f"Global permissions.{kind} must be an array.")
        if not all(isinstance(item, str) for item in existing + desired):
            raise ValueError(f"Global permissions.{kind} must contain only strings.")
        permissions[kind] = list(dict.fromkeys(existing + desired))
    settings["permissions"] = permissions
    if etag:
        status, _ = api_req(base, "PUT", path, token, settings, extra_headers={"If-Match": etag})
    else:
        status, _ = api_req(base, "PUT", path, token, settings)
    return status


def validate_tool_outputs(tools: list[dict[str, Any]]) -> dict[str, int]:
    sizes = {}
    for tool in tools:
        namespace: dict[str, Any] = {}
        exec(compile(tool["code"], tool["name"], "exec"), namespace)
        result = namespace["main"](**tool["test_args"])
        size = len((json.dumps(result, ensure_ascii=False) + "\n").encode("utf-8"))
        if size > 1200:
            raise ValueError(f"Tool {tool['name']} output is {size} bytes; maximum is 1200.")
        sizes[tool["name"]] = size
    return sizes


def safe_get(base: str, path: str, token: str) -> Any:
    try:
        _, payload = api_req(base, "GET", path, token)
        return payload
    except RuntimeError:
        return None


def extract_item_names(payload: Any) -> set[str]:
    items = payload if isinstance(payload, list) else (payload.get("value", []) if isinstance(payload, dict) else [])
    names: set[str] = set()
    for item in items:
        if isinstance(item, dict) and isinstance(item.get("name"), str):
            names.add(item["name"])
    return names


def extract_existing_instructions(payload: Any) -> str:
    if isinstance(payload, dict):
        for key in ("instructions", "customInstructions", "content"):
            val = payload.get(key)
            if isinstance(val, str):
                return val
    elif isinstance(payload, str):
        return payload
    return ""


def merge_instructions(existing: str, incoming: str, mode: str) -> tuple[str | None, str]:
    existing_stripped = existing.strip()
    incoming_stripped = incoming.strip()
    if mode == "preserve":
        if existing_stripped:
            return None, "SKIP"
        return incoming_stripped, "PUT"
    if mode == "overwrite":
        return incoming_stripped, "PUT"
    # mode == "append"
    block = f"{APPEND_START_MARKER}\n{incoming_stripped}\n{APPEND_END_MARKER}"
    if not existing_stripped:
        return block, "PUT"
    pattern = re.compile(
        re.escape(APPEND_START_MARKER) + r".*?" + re.escape(APPEND_END_MARKER),
        re.DOTALL,
    )
    if pattern.search(existing_stripped):
        return pattern.sub(block, existing_stripped, count=1), "PUT"
    return f"{existing_stripped}\n\n{block}", "PUT"


def backup_existing_config(base: str, token: str, state_dir: Path) -> tuple[Path, dict[str, Any]]:
    snapshot = {
        "backedUpAt": datetime.now().isoformat(timespec="seconds"),
        "endpoint": base,
        "customInstructions": safe_get(base, "/api/v2/agent/customInstructions", token),
        "tools": safe_get(base, "/api/v2/extendedAgent/tools", token),
        "skills": safe_get(base, "/api/v2/extendedAgent/skills", token),
        "agents": safe_get(base, "/api/v2/extendedAgent/agents", token),
        "httpTriggers": safe_get(base, "/api/v1/httptriggers", token),
        "scheduledTasks": safe_get(base, "/api/v1/scheduledtasks", token),
    }
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = state_dir / f"backup-{ts}.json"
    backup_path.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return backup_path, snapshot


def merge_action_group(sub_id: str, rg: str, ag_name: str, receiver_name: str, trigger_url: str) -> None:
    uri = f"/subscriptions/{sub_id}/resourceGroups/{rg}/providers/Microsoft.Insights/actionGroups/{ag_name}?api-version=2023-01-01"
    existing_ag: dict[str, Any] = {}
    probe = subprocess.run([AZ_BIN, "rest", "--method", "GET", "--uri", uri, "-o", "json"], capture_output=True, text=True, check=False)
    if probe.returncode == 0 and probe.stdout.strip():
        try:
            existing_ag = json.loads(probe.stdout)
        except json.JSONDecodeError:
            existing_ag = {}

    props = dict(existing_ag.get("properties") or {})
    props.setdefault("groupShortName", "sreopsag")
    props.setdefault("enabled", True)
    existing_webhooks = list(props.get("webhookReceivers") or [])
    new_receiver = {
        "name": receiver_name,
        "serviceUri": trigger_url,
        "useCommonAlertSchema": True,
    }
    updated = False
    for idx, wh in enumerate(existing_webhooks):
        if isinstance(wh, dict) and wh.get("name") == receiver_name:
            existing_webhooks[idx] = new_receiver
            updated = True
            break
    if not updated:
        existing_webhooks.append(new_receiver)
    props["webhookReceivers"] = existing_webhooks

    ag_body = json.dumps({
        "location": existing_ag.get("location", "Global"),
        "tags": existing_ag.get("tags", {}),
        "properties": props,
    })
    subprocess.run(
        [AZ_BIN, "rest", "--method", "PUT", "--uri", uri, "--body", ag_body, "--output", "none"],
        check=True,
    )


def build_rendered_bundle(sre_dir: Path, placeholders: dict[str, str], name_prefix: str = "") -> dict[str, Any]:
    prefix = (name_prefix or "").strip()
    custom_tool_names = {meta["name"] for meta in TOOL_METADATA}
    custom_skill_names = {meta["name"] for meta in SKILL_METADATA}
    custom_agent_names = set(SUBAGENT_NAMES)

    def pfx(name: str) -> str:
        return f"{prefix}{name}" if prefix else name

    tools = []
    for meta in TOOL_METADATA:
        src = sre_dir / "tools" / f"{meta['name']}.py"
        code = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        tools.append({**meta, "name": pfx(meta["name"]), "code": code})

    skills = []
    for meta in SKILL_METADATA:
        src = sre_dir / "skills" / f"{meta['name']}.md"
        content = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        mapped_tools = [pfx(t) if t in custom_tool_names else t for t in meta["tools"]]
        skills.append({**meta, "name": pfx(meta["name"]), "tools": mapped_tools, "skillContent": content})

    ci_src = sre_dir / "custom-instructions.md"
    custom_instructions = render_text(ci_src.read_text(encoding="utf-8"), placeholders, str(ci_src))

    subagents = []
    for name in SUBAGENT_NAMES:
        src = sre_dir / "subagents" / f"{name}.json"
        rendered = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        sa = json.loads(rendered)
        sa["name"] = pfx(sa["name"])
        sa_props = sa.get("properties", {})
        if isinstance(sa_props.get("tools"), list):
            sa_props["tools"] = [pfx(t) if t in custom_tool_names else t for t in sa_props["tools"]]
        if isinstance(sa_props.get("allowedSkills"), list):
            sa_props["allowedSkills"] = [pfx(s) if s in custom_skill_names else s for s in sa_props["allowedSkills"]]
        subagents.append(sa)

    ht_src = sre_dir / "automations" / f"{HTTP_TRIGGER_NAME}.json"
    http_trigger = json.loads(render_text(ht_src.read_text(encoding="utf-8"), placeholders, str(ht_src)))
    http_trigger["name"] = pfx(http_trigger["name"])
    if http_trigger.get("agent") in custom_agent_names:
        http_trigger["agent"] = pfx(http_trigger["agent"])

    scheduled_tasks = []
    for name in SCHEDULED_TASK_NAMES:
        src = sre_dir / "automations" / f"{name}.json"
        rendered = render_text(src.read_text(encoding="utf-8"), placeholders, str(src))
        task = json.loads(rendered)
        task["name"] = pfx(task["name"])
        if task.get("agent") in custom_agent_names:
            task["agent"] = pfx(task["agent"])
        scheduled_tasks.append(task)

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
    if prefix and isinstance(tool_policy.get("allow"), list):
        tool_policy["allow"] = [pfx(t) if t in custom_tool_names else t for t in tool_policy["allow"]]

    hook_src = sre_dir / "hooks" / "stop-validation-hook.py"
    stop_hook_code = render_text(hook_src.read_text(encoding="utf-8"), placeholders, str(hook_src))
    compile(stop_hook_code, str(hook_src), "exec")
    for subagent in subagents:
        hooks = subagent["properties"].setdefault("hooks", {})
        hooks.setdefault("Stop", []).append({
            "type": "command",
            "script": stop_hook_code,
            "timeout": 30,
            "failMode": "block",
        })
    if len(custom_instructions.splitlines()) > 10:
        raise ValueError("Custom Instructions must contain at most 10 lines.")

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
        "toolOutputBytes": validate_tool_outputs(tools),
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
    parser.add_argument(
        "--instructions-mode",
        choices=["preserve", "append", "overwrite"],
        default="preserve",
        help="How to handle existing Custom Instructions: preserve (default, skip if non-empty), append (marked block), or overwrite.",
    )
    parser.add_argument(
        "--overwrite-existing",
        action="store_true",
        help="Allow overwriting existing tools, skills, or subagents with matching names (default: skip conflicts).",
    )
    parser.add_argument(
        "--name-prefix",
        default="",
        help="Optional prefix (e.g., handson-) applied consistently to tools, skills, subagents, and automations to isolate from production configs.",
    )
    action_group = parser.add_mutually_exclusive_group()
    action_group.add_argument("--action-group", help="Optional Action Group name to merge HTTP Trigger webhook (preserves existing receivers)")
    action_group.add_argument("--no-action-group", action="store_true", help="Disable Action Group wiring, including .env defaults, for native incident integration")
    return parser.parse_args()


def write_rendered_knowledge(state_dir: Path, knowledge_files: list[dict[str, str]]) -> Path | None:
    state_dir.mkdir(exist_ok=True)
    rendered_path: Path | None = None
    for doc in knowledge_files:
        if doc["name"] == "infra-inventory.md":
            rendered_path = state_dir / "infra-inventory.rendered.md"
            rendered_path.write_text(doc["content"], encoding="utf-8")
            break
    return rendered_path


def main() -> None:
    args = parse_args()
    sre_dir = Path(__file__).resolve().parent.parent
    repo_root = sre_dir.parent
    state_dir = repo_root / ".sre-state"

    placeholders, runtime = load_runtime_context(repo_root, args)
    bundle = build_rendered_bundle(sre_dir, placeholders, name_prefix=args.name_prefix)
    rendered_kb_path = write_rendered_knowledge(state_dir, bundle["knowledgeFiles"])

    if args.dry_run:
        summary = {
            "mode": "dry-run",
            "placeholdersResolved": placeholders,
            "endpoint": runtime["endpoint"],
            "actionGroup": runtime["action_group"] or None,
            "instructionsMode": args.instructions_mode,
            "overwriteExisting": args.overwrite_existing,
            "namePrefix": args.name_prefix or None,
            "renderedKnowledgePath": str(rendered_kb_path.relative_to(repo_root)) if rendered_kb_path else None,
            "toolOutputBytes": bundle["toolOutputBytes"],
            "names": {
                "tools": [t["name"] for t in bundle["tools"]],
                "skills": [s["name"] for s in bundle["skills"]],
                "subagents": [sa["name"] for sa in bundle["subagents"]],
                "httpTrigger": bundle["httpTrigger"]["name"],
                "scheduledTasks": [st["name"] for st in bundle["scheduledTasks"]],
            },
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
                "subagentsWithStopHook": len(bundle["subagents"]),
                "customInstructionsLines": len(bundle["customInstructions"].splitlines()),
            },
            "unresolvedPlaceholders": 0,
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return

    base = runtime["endpoint"]
    rg = runtime["rg"]
    ag_name = runtime["action_group"]

    print(f"[sre] Configuring SRE Agent at {base} (instructionsMode={args.instructions_mode}, overwriteExisting={args.overwrite_existing}, namePrefix={args.name_prefix or 'none'})")
    token = get_sre_token()
    backup_path, snapshot = backup_existing_config(base, token, state_dir)
    print(f"[sre] Backup saved -> {backup_path.relative_to(repo_root)}")
    if rendered_kb_path:
        print(f"[sre] Rendered knowledge file saved -> {rendered_kb_path.relative_to(repo_root)} (포털 '컨텍스트 → 지식 원본' 업로드용)")

    existing_tools = extract_item_names(snapshot.get("tools"))
    existing_skills = extract_item_names(snapshot.get("skills"))
    existing_agents = extract_item_names(snapshot.get("agents"))
    existing_ci = extract_existing_instructions(snapshot.get("customInstructions"))

    state: dict[str, Any] = {
        "endpoint": base,
        "backupPath": str(backup_path.relative_to(repo_root)),
        "renderedKnowledgePath": str(rendered_kb_path.relative_to(repo_root)) if rendered_kb_path else None,
        "instructionsMode": args.instructions_mode,
        "overwriteExisting": args.overwrite_existing,
        "namePrefix": args.name_prefix or None,
        "tools": {},
        "skills": {},
        "agents": {},
        "httpTriggers": [],
        "scheduledTasks": [],
    }

    policy_status = apply_tool_policy(base, token, bundle["toolAccessPolicy"])
    state["toolAccessPolicy"] = {"putStatus": policy_status}
    print(f"[sre] Global tool permissions: PUT={policy_status} (existing rules preserved)")

    state["knowledgeFiles"] = {}
    for document in bundle["knowledgeFiles"]:
        status = upload_knowledge(base, token, document)
        state["knowledgeFiles"][document["name"]] = {"uploadStatus": status}
        print(f"[sre] Knowledge {document['name']}: UPLOAD={status}")

    for t in bundle["tools"]:
        if t["name"] in existing_tools and not args.overwrite_existing:
            print(f"[sre] Tool {t['name']}: SKIP (already exists; pass --overwrite-existing or --name-prefix to isolate)")
            state["tools"][t["name"]] = {"status": "SKIP"}
            continue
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
        if not isinstance(tresp, dict) or not tresp.get("success"):
            raise RuntimeError(f"Tool test failed for {t['name']} (HTTP {tst}).")
        print(f"[sre] Tool {t['name']}: PUT={st}, TEST={tst} (success={isinstance(tresp, dict) and tresp.get('success')})")
        state["tools"][t["name"]] = {"putStatus": st, "testStatus": tst, "testSuccess": isinstance(tresp, dict) and tresp.get("success")}

    for s in bundle["skills"]:
        if s["name"] in existing_skills and not args.overwrite_existing:
            print(f"[sre] Skill {s['name']}: SKIP (already exists; pass --overwrite-existing or --name-prefix to isolate)")
            state["skills"][s["name"]] = {"status": "SKIP"}
            continue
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

    merged_ci, ci_action = merge_instructions(existing_ci, bundle["customInstructions"], args.instructions_mode)
    if ci_action == "SKIP" or merged_ci is None:
        print("[sre] CustomInstructions: SKIP (existing instructions preserved; use --instructions-mode append|overwrite to update)")
        state["customInstructions"] = {"status": "SKIP", "mode": args.instructions_mode}
    else:
        ci_st, _ = api_req(base, "PUT", "/api/v2/agent/customInstructions", token, {"instructions": merged_ci})
        state["customInstructions"] = {"putStatus": ci_st, "mode": args.instructions_mode}
        print(f"[sre] CustomInstructions ({args.instructions_mode}): PUT={ci_st}")

    for subagent in bundle["subagents"]:
        name = subagent["name"]
        if name in existing_agents and not args.overwrite_existing:
            print(f"[sre] Subagent {name}: SKIP (already exists; pass --overwrite-existing or --name-prefix to isolate)")
            state["agents"][name] = {"status": "SKIP"}
            continue
        st, _ = api_req(base, "PUT", f"/api/v2/extendedAgent/agents/{name}", token, subagent)
        print(f"[sre] Subagent {name}: PUT={st}")
        state["agents"][name] = {"putStatus": st}

    existing_ht = snapshot.get("httpTriggers")
    ht_by_name = {item["name"]: item for item in (existing_ht if isinstance(existing_ht, list) else []) if isinstance(item, dict) and "name" in item}
    ht_spec = bundle["httpTrigger"]
    if ht_spec["name"] in ht_by_name:
        ht_item = ht_by_name[ht_spec["name"]]
        print(f"[sre] HTTP Trigger exists (SKIP): {ht_item['name']} ({ht_item['id']})")
    else:
        st, ht_item = api_req(base, "POST", "/api/v1/httptriggers/create", token, ht_spec)
        print(f"[sre] HTTP Trigger created: {ht_spec['name']} -> HTTP {st}")
    state["httpTriggers"].append(ht_item)

    trigger_url = ht_item.get("triggerUrl") if isinstance(ht_item, dict) else None
    if trigger_url and ag_name:
        receiver_name = f"{args.name_prefix}sre-agent-http-trigger" if args.name_prefix else "sre-agent-http-trigger"
        print(f"[sre] Merging Action Group {ag_name} webhook '{receiver_name}' -> {trigger_url} (preserving existing receivers)")
        sub_id = subprocess.check_output([AZ_BIN, "account", "show", "--query", "id", "-o", "tsv"], text=True).strip()
        merge_action_group(sub_id, rg, ag_name, receiver_name, trigger_url)

    existing_st = snapshot.get("scheduledTasks")
    st_by_name = {item["name"]: item for item in (existing_st if isinstance(existing_st, list) else []) if isinstance(item, dict) and "name" in item}
    for spec in bundle["scheduledTasks"]:
        if spec["name"] in st_by_name:
            item = st_by_name[spec["name"]]
            print(f"[sre] Scheduled Task exists (SKIP): {item['name']} ({item['id']})")
        else:
            st, item = api_req(base, "POST", "/api/v1/scheduledtasks", token, spec)
            print(f"[sre] Scheduled Task created: {spec['name']} -> HTTP {st}")
        state["scheduledTasks"].append(item)

    (state_dir / "sre_config_state.json").write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("[sre] Saved .sre-state/sre_config_state.json successfully.")


if __name__ == "__main__":
    main()
