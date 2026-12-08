import json


def main(
    alert_name: str = "app-worker-cpu-high",
    metric_name: str = "Percentage CPU",
    threshold: str = "75",
    target_type: str = "Microsoft.Compute/virtualMachines",
) -> dict:
    """Converts a legacy Slack/Grafana alert into a compact Azure Monitor Metric Alert Bicep snippet (<=1.2KB output)."""
    th = float(threshold or 75)
    bicep = (
        f"resource migratedAlert 'Microsoft.Insights/metricAlerts@2018-03-01' = {{\n"
        f"  name: 'migrated-{alert_name}'\n"
        f"  location: 'Global'\n"
        f"  properties: {{\n"
        f"    severity: 1, enabled: true, scopes: [targetResourceId],\n"
        f"    evaluationFrequency: 'PT1M', windowSize: 'PT5M',\n"
        f"    criteria: {{ 'odata.type': 'Microsoft.Azure.Monitor.SingleResourceMultipleMetricCriteria',\n"
        f"      allOf: [{{ name: 'C1', criterionType: 'StaticThresholdCriterion', metricName: '{metric_name}',\n"
        f"        metricNamespace: '{target_type}', operator: 'GreaterThan', threshold: {th}, timeAggregation: 'Average' }}] }},\n"
        f"    actions: [{{ actionGroupId: actionGroup.id }}]\n"
        f"  }}\n"
        f"}}"
    )
    return {
        "alert": f"migrated-{alert_name}",
        "targetType": target_type,
        "bicep": bicep,
        "steps": [
            "Map severity critical->Sev1, warning->Sev2",
            "Connect via Native Incident Platform or Logic Apps/Functions MI bridge",
            "Validate with az bicep build",
        ],
    }
