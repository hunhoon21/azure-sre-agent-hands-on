import json


def main(
    peak_vm_p95_cpu: str = "92.0",
    idle_vm_p95_cpu: str = "2.1",
    mysql_p95_cpu: str = "68.5",
) -> dict:
    """Computes compact Scale-up/down SKU recommendations, monthly USD delta, and CLI commands (<=1.2KB output)."""
    peak_cpu = float(peak_vm_p95_cpu or 92.0)
    idle_cpu = float(idle_vm_p95_cpu or 2.1)
    db_cpu = float(mysql_p95_cpu or 68.5)

    recs = []
    if peak_cpu >= 75.0:
        recs.append({
            "name": "@@PEAK_VM_NAME@@",
            "action": "SCALE_UP",
            "sku": "Standard_D2ads_v6->Standard_D4ds_v7",
            "p95Cpu": peak_cpu,
            "usdDelta": "+72/mo",
            "cli": "az vm resize -g @@RESOURCE_GROUP@@ -n @@PEAK_VM_NAME@@ --size Standard_D4ds_v7",
        })

    if idle_cpu <= 15.0:
        recs.append({
            "name": "@@IDLE_VM_NAME@@",
            "action": "SCALE_DOWN",
            "sku": "Standard_D4ds_v7->Standard_D2ads_v6",
            "p95Cpu": idle_cpu,
            "usdDelta": "-72/mo",
            "cli": "az vm resize -g @@RESOURCE_GROUP@@ -n @@IDLE_VM_NAME@@ --size Standard_D2ads_v6",
        })

    if db_cpu >= 55.0:
        recs.append({
            "name": "@@MYSQL_SERVER_NAME@@",
            "action": "SCALE_UP",
            "sku": "Standard_B2ms->Standard_D4ds_v4(GP)",
            "p95Cpu": db_cpu,
            "usdDelta": "+195/mo",
            "cli": "az mysql flexible-server update -g @@RESOURCE_GROUP@@ -n @@MYSQL_SERVER_NAME@@ --sku-name Standard_D4ds_v4 --tier GeneralPurpose",
        })

    return {
        "rg": "@@RESOURCE_GROUP@@",
        "region": "@@LOCATION@@",
        "recs": recs,
        "netVmUsd": "$0/mo",
        "note": "Observed metrics from LAW; USD deltas are PAYG estimates.",
    }
