#!/usr/bin/env python3
"""
Seed sample operational tables in Azure Database for MySQL Flexible Server (`app_live_ops`).
Intentionally omits key composite indexes so unindexed analytical queries produce
authentic full-table scans, filesorts, and MySqlSlowLogs (>1s) in Log Analytics.

Tables created in `app_live_ops`:
  - order_events       (180,000 rows)
  - item_transactions  (120,000 rows)
  - tenant_leaderboard ( 40,000 rows)
"""

from __future__ import annotations

import json
import os
import random
import ssl
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pymysql


def load_env_and_outputs(repo_root: Path) -> tuple[str, str, str, str]:
    env_vars: dict[str, str] = {}
    env_file = repo_root / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env_vars[k.strip()] = v.strip()

    outputs_path = repo_root / "demo-lab" / "outputs.json"
    outputs = json.loads(outputs_path.read_text(encoding="utf-8"))
    host = outputs["mysqlFqdn"]["value"]
    db = outputs["mysqlDatabaseName"]["value"]
    user = os.environ.get("ADMIN_USER", env_vars.get("ADMIN_USER", "sreops"))
    password = os.environ.get("ADMIN_PASSWORD", env_vars.get("ADMIN_PASSWORD", ""))
    return host, db, user, password


def connect_mysql(host: str, db: str, user: str, password: str) -> pymysql.Connection:
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    return pymysql.connect(
        host=host,
        user=user,
        password=password,
        database=db,
        port=3306,
        ssl={"ssl": ssl_ctx},
        autocommit=False,
        connect_timeout=20,
        read_timeout=120,
        write_timeout=120,
    )


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent.parent
    host, db, user, password = load_env_and_outputs(repo_root)
    print(f"[seed] Connecting to MySQL {host} / {db} as {user}...")

    conn = connect_mysql(host, db, user, password)
    cur = conn.cursor()

    ddl_statements = [
        """
        CREATE TABLE IF NOT EXISTS order_events (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            event_uuid CHAR(36) NOT NULL,
            user_id VARCHAR(32) NOT NULL,
            tenant_id VARCHAR(24) NOT NULL,
            region VARCHAR(16) NOT NULL,
            campaign_id VARCHAR(16) NOT NULL,
            amount INT NOT NULL,
            item_count SMALLINT NOT NULL,
            latency_ms INT NOT NULL,
            created_at DATETIME NOT NULL,
            payload_json VARCHAR(512) NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS item_transactions (
            tx_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            account_id VARCHAR(32) NOT NULL,
            item_code VARCHAR(32) NOT NULL,
            tier VARCHAR(16) NOT NULL,
            points_spent INT NOT NULL,
            shard_id VARCHAR(24) NOT NULL,
            created_at DATETIME NOT NULL,
            meta_json VARCHAR(256) NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
        """
        CREATE TABLE IF NOT EXISTS tenant_leaderboard (
            entry_id BIGINT AUTO_INCREMENT PRIMARY KEY,
            tenant_id VARCHAR(24) NOT NULL,
            region VARCHAR(16) NOT NULL,
            campaign_id VARCHAR(16) NOT NULL,
            total_score BIGINT NOT NULL,
            active_users SMALLINT NOT NULL,
            updated_at DATETIME NOT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
        """,
    ]

    for stmt in ddl_statements:
        cur.execute(stmt)
    conn.commit()

    cur.execute("SELECT COUNT(*) FROM order_events")
    existing = cur.fetchone()[0]
    if existing >= 150000:
        print(f"[seed] Already seeded (order_events={existing:,} rows). Skipping bulk insert.")
        conn.close()
        return

    rng = random.Random(20261208)
    regions = ["KR", "JP", "SEA", "NA", "EU"]
    campaigns = ["C31", "C32", "C33", "C34"]
    items = ["ITEM_BUNDLE_A", "ITEM_PASS_PRO", "ITEM_BOOST_X", "ITEM_STARTER", "ITEM_STANDARD"]
    tiers = ["STANDARD", "SILVER", "GOLD", "PLATINUM", "VIP"]
    shards = ["shard-ap-01", "shard-ap-02", "shard-us-01", "shard-eu-01"]
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    batch_size = 5_000
    t0 = time.time()
    total_orders = 180_000
    print(f"[seed] Inserting {total_orders:,} rows into order_events...")
    insert_order_sql = (
        "INSERT INTO order_events "
        "(event_uuid, user_id, tenant_id, region, campaign_id, amount, item_count, latency_ms, created_at, payload_json) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
    )
    for offset in range(0, total_orders, batch_size):
        rows = []
        for i in range(batch_size):
            idx = offset + i
            rg = regions[idx % len(regions)]
            cp = campaigns[idx % len(campaigns)]
            tenant = f"TENANT-{(idx % 4000):04d}"
            user_id = f"USR-{(idx % 45000):06d}"
            created = now - timedelta(minutes=rng.randint(1, 43200))
            amt = rng.randint(10, 1450)
            cnt = rng.randint(1, 18)
            lat = rng.randint(20, 1950)
            payload = f'{{"channel":"web","priority":"high","retries":{cnt // 4},"status":"ok","zone":"{rg}-z{rng.randint(1,3)}"}}'
            rows.append((f"{idx:08x}-0000-4000-8000-{idx:012x}", user_id, tenant, rg, cp, amt, cnt, lat, created, payload))
        cur.executemany(insert_order_sql, rows)
        conn.commit()
    print(f"[seed] order_events done in {time.time() - t0:.1f}s.")

    t1 = time.time()
    total_tx = 120_000
    print(f"[seed] Inserting {total_tx:,} rows into item_transactions...")
    insert_tx_sql = (
        "INSERT INTO item_transactions "
        "(account_id, item_code, tier, points_spent, shard_id, created_at, meta_json) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)"
    )
    for offset in range(0, total_tx, batch_size):
        rows = []
        for i in range(batch_size):
            idx = offset + i
            acc = f"ACC-{(idx % 30000):06d}"
            item = items[idx % len(items)]
            tier = tiers[4 if (idx % 97 == 0) else (idx % 4)]
            pts = rng.choice([60, 120, 540, 1080])
            shard = shards[idx % len(shards)]
            created = now - timedelta(minutes=rng.randint(1, 43200))
            meta = f'{{"promo":"peak-c34","batch":{idx % 50},"repeat":{(idx % 3 == 0)}}}'
            rows.append((acc, item, tier, pts, shard, created, meta))
        cur.executemany(insert_tx_sql, rows)
        conn.commit()
    print(f"[seed] item_transactions done in {time.time() - t1:.1f}s.")

    t2 = time.time()
    total_lb = 40_000
    print(f"[seed] Inserting {total_lb:,} rows into tenant_leaderboard...")
    insert_lb_sql = (
        "INSERT INTO tenant_leaderboard "
        "(tenant_id, region, campaign_id, total_score, active_users, updated_at) "
        "VALUES (%s,%s,%s,%s,%s,%s)"
    )
    for offset in range(0, total_lb, batch_size):
        rows = []
        for i in range(batch_size):
            idx = offset + i
            tenant = f"TENANT-{(idx % 4000):04d}"
            rg = regions[idx % len(regions)]
            cp = campaigns[idx % len(campaigns)]
            score = rng.randint(10_000, 9_500_000)
            users = rng.randint(10, 60)
            upd = now - timedelta(hours=rng.randint(1, 720))
            rows.append((tenant, rg, cp, score, users, upd))
        cur.executemany(insert_lb_sql, rows)
        conn.commit()
    print(f"[seed] tenant_leaderboard done in {time.time() - t2:.1f}s.")

    conn.close()
    print("[seed] All sample tables seeded successfully.")


if __name__ == "__main__":
    main()
