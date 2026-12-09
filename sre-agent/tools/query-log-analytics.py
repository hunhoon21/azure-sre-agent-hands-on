import json


def main(query_category: str = "slow_query_summary", lookback_hours: str = "24") -> dict:
    """Returns compact Log Analytics metadata and a single KQL query for the requested category (<=1.2KB output)."""
    cat = (query_category or "slow_query_summary").strip().lower()
    hours = max(1, min(int(lookback_hours or 24), 720))

    kql_map = {
        "slow_query": (
            f"AzureDiagnostics | where TimeGenerated > ago({hours}h) "
            "| where Category == 'MySqlSlowLogs' "
            "| project TimeGenerated, query_time_d, lock_time_d, rows_examined_d, sql_text_s "
            "| order by query_time_d desc | take 15"
        ),
        "slow_query_summary": (
            f"AzureDiagnostics | where TimeGenerated > ago({hours}h) "
            "| where Category == 'MySqlSlowLogs' "
            "| where _ResourceId endswith '/flexibleServers/@@MYSQL_SERVER_NAME@@' "
            "| extend Tag = extract(@'/\\*\\s*([A-Z0-9_]+)\\s*\\*/', 1, tostring(sql_text_s)) "
            "| summarize Cnt=count(), AvgS=round(avg(query_time_d),2), P95S=round(percentile(query_time_d,95),2), "
            "MaxS=round(max(query_time_d),2), AvgRows=round(avg(rows_examined_d),0), LastSeen=max(TimeGenerated) by Tag "
            "| top 10 by P95S desc"
        ),
        "vm_perf": (
            f"Perf | where TimeGenerated > ago({hours}h) "
            "| where ObjectName == 'Processor' and CounterName == '% Processor Time' "
            "| where InstanceName in~ ('total','_Total') "
            "| summarize Samples=count(), Avg=round(avg(CounterValue),2), P95=round(percentile(CounterValue,95),2), "
            "Max=round(max(CounterValue),2), LastSeen=max(TimeGenerated) by Computer "
            "| top 10 by P95 desc"
        ),
        "mysql_metrics": (
            f"AzureMetrics | where TimeGenerated > ago({hours}h) "
            "| where ResourceProvider == 'MICROSOFT.DBFORMYSQL' "
            "| where MetricName in ('cpu_percent','memory_percent','active_connections') "
            "| summarize Avg=round(avg(Average),2), Max=round(max(Maximum),2) by Resource, MetricName"
        ),
    }

    selected_cat = cat if cat in kql_map else "slow_query_summary"
    result = {
        "workspace": "@@WORKSPACE_NAME@@",
        "workspaceId": "@@WORKSPACE_CUSTOMER_ID@@",
        "mysql": "@@MYSQL_SERVER_NAME@@",
        "category": selected_cat,
        "hours": hours,
        "kql": kql_map[selected_cat],
    }

    if selected_cat in ("slow_query", "slow_query_summary"):
        result["indexHints"] = {
            "PEAK_ORDER_RANKING": "order_events(campaign_id,region,created_at,tenant_id)",
            "ITEM_AUDIT_AGG": "item_transactions(created_at,item_code,shard_id,tier)",
            "TENANT_SETTLEMENT_JOIN": "tenant_leaderboard(campaign_id,region,tenant_id); order_events(tenant_id,campaign_id,amount)",
        }

    return result
