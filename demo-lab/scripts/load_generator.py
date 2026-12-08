#!/usr/bin/env python3
"""
Optional Sample Load & Slow-Query Storm Simulator for `demo-lab/`.

Drives two observable workloads simultaneously:
  1) MySQL Flexible Server Slow Query Storm + CPU Spike (>1s queries -> MySqlSlowLogs)
  2) Peak VM CPU Spike (~90% CPU on `vm-app-peak-01`) vs untouched idle VM (`vm-batch-idle-01`)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import ssl
import subprocess
import time
from pathlib import Path

import pymysql

AZ_BIN = shutil.which("az") or "az"

SLOW_QUERIES = [
    (
        "Q1_peak_order_ranking_fullscan",
        """
        SELECT /* PEAK_ORDER_RANKING */
            o.tenant_id,
            o.region,
            COUNT(*) AS order_cnt,
            ROUND(AVG(o.amount), 1) AS avg_amount,
            SUM(o.item_count) AS total_items,
            MAX(o.latency_ms) AS max_latency
        FROM order_events o
        WHERE o.region IN ('KR', 'JP', 'NA')
          AND o.campaign_id = 'C34'
          AND o.payload_json LIKE '%"priority":"high"%'
          AND o.created_at >= NOW() - INTERVAL 30 DAY
        GROUP BY o.tenant_id, o.region
        ORDER BY total_items DESC, avg_amount DESC
        LIMIT 50
        """,
    ),
    (
        "Q2_item_audit_agg_scan",
        """
        SELECT /* ITEM_AUDIT_AGG */
            t.item_code,
            t.shard_id,
            t.tier,
            COUNT(*) AS tx_cnt,
            SUM(t.points_spent) AS total_points,
            COUNT(DISTINCT t.account_id) AS unique_accounts
        FROM item_transactions t
        WHERE t.meta_json LIKE '%"promo":"peak-c34"%'
          AND t.created_at >= NOW() - INTERVAL 30 DAY
        GROUP BY t.item_code, t.shard_id, t.tier
        ORDER BY total_points DESC
        LIMIT 30
        """,
    ),
    (
        "Q3_tenant_settlement_unindexed_join",
        """
        SELECT /* TENANT_SETTLEMENT_JOIN */
            l.tenant_id,
            l.region,
            MAX(l.total_score) AS peak_score,
            COUNT(o.id) AS recent_orders,
            SUM(o.amount) AS tenant_amount
        FROM tenant_leaderboard l
        INNER JOIN order_events o
            ON l.tenant_id = o.tenant_id AND l.campaign_id = o.campaign_id
        WHERE l.campaign_id = 'C34'
          AND l.region IN ('KR', 'SEA')
          AND o.amount > 350
        GROUP BY l.tenant_id, l.region
        ORDER BY tenant_amount DESC
        LIMIT 25
        """,
    ),
]


def load_config(repo_root: Path) -> dict[str, str]:
    env_vars: dict[str, str] = {}
    env_file = repo_root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()

    outputs = json.loads((repo_root / "demo-lab" / "outputs.json").read_text(encoding="utf-8"))
    return {
        "rg": env_vars.get("RG_NAME", "rg-sre-ops-lab"),
        "mysql_host": outputs["mysqlFqdn"]["value"],
        "mysql_db": outputs["mysqlDatabaseName"]["value"],
        "user": os.environ.get("ADMIN_USER", env_vars.get("ADMIN_USER", "sreops")),
        "password": os.environ.get("ADMIN_PASSWORD", env_vars.get("ADMIN_PASSWORD", "")),
        "peak_vm": outputs["peakVmName"]["value"],
    }


def run_slow_query_worker(worker_id: int, cfg: dict[str, str], duration_sec: int) -> list[dict]:
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    conn = pymysql.connect(
        host=cfg["mysql_host"],
        user=cfg["user"],
        password=cfg["password"],
        database=cfg["mysql_db"],
        port=3306,
        ssl={"ssl": ssl_ctx},
        autocommit=True,
        connect_timeout=20,
        read_timeout=120,
    )
    cur = conn.cursor()
    end_at = time.time() + duration_sec
    records: list[dict] = []
    idx = worker_id
    while time.time() < end_at:
        qname, sql = SLOW_QUERIES[idx % len(SLOW_QUERIES)]
        idx += 1
        t0 = time.time()
        try:
            cur.execute(sql)
            rows = cur.fetchall()
            elapsed = round(time.time() - t0, 2)
            records.append({"worker": worker_id, "query": qname, "elapsed_sec": elapsed, "rows": len(rows)})
        except Exception as exc:
            records.append({"worker": worker_id, "query": qname, "error": str(exc)})
            time.sleep(1)
    conn.close()
    return records


def trigger_vm_cpu_spike(rg: str, vm_name: str, duration_sec: int) -> None:
    print(f"[load] Triggering {duration_sec}s CPU spike (~92% CPU) on {vm_name}...")
    script = (
        f"systemd-run --unit=ops-cpu-spike-$(date +%s) python3 -c \""
        f"import multiprocessing, time, hashlib; "
        f"def burn(sec): "
        f"  end = time.time() + sec; "
        f"  x = b'sre-ops-telemetry-packet'; "
        f"  while time.time() < end: x = hashlib.sha256(x).digest(); "
        f"procs = [multiprocessing.Process(target=burn, args=({duration_sec},)) for _ in range(multiprocessing.cpu_count())]; "
        f"[p.start() for p in procs]; [p.join() for p in procs]"
        f"\" && echo SPIKE_STARTED"
    )
    subprocess.run(
        [
            AZ_BIN, "vm", "run-command", "invoke",
            "--resource-group", rg,
            "--name", vm_name,
            "--command-id", "RunShellScript",
            "--scripts", script,
            "--output", "none",
        ],
        check=True,
    )
    print(f"[load] Background CPU spike started on {vm_name} (duration={duration_sec}s).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sample Load & Slow Query Storm Generator")
    parser.add_argument("--duration", type=int, default=360, help="Load duration in seconds (default 360s = 6m)")
    parser.add_argument("--workers", type=int, default=6, help="Concurrent MySQL slow-query workers (default 6)")
    parser.add_argument("--skip-vm", action="store_true", help="Skip VM CPU spike")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent.parent
    cfg = load_config(repo_root)

    if not args.skip_vm:
        trigger_vm_cpu_spike(cfg["rg"], cfg["peak_vm"], args.duration + 90)

    print(f"[load] Starting {args.workers} concurrent MySQL Slow Query workers for {args.duration}s...")
    all_records: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(run_slow_query_worker, i, cfg, args.duration) for i in range(args.workers)]
        for f in concurrent.futures.as_completed(futs):
            all_records.extend(f.result())

    ok = [r for r in all_records if "elapsed_sec" in r]
    slow = [r for r in ok if r["elapsed_sec"] >= 1.0]
    by_q: dict[str, list[float]] = {}
    for r in ok:
        by_q.setdefault(r["query"], []).append(r["elapsed_sec"])

    summary = {
        "total_queries_executed": len(ok),
        "slow_queries_over_1s": len(slow),
        "errors": len(all_records) - len(ok),
        "by_query": {
            q: {
                "count": len(vals),
                "avg_sec": round(sum(vals) / len(vals), 2),
                "max_sec": max(vals),
            }
            for q, vals in by_q.items()
        },
    }
    print("[load] Completed Load Summary:")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
