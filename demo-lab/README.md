# Demo Lab — 선택적 샘플 인프라 및 부하 검증 환경

이 폴더는 **테스트할 기존 Azure 환경이 없거나 데모·사전 검증 결과를 처음부터 만들어야 할 때만** 사용하는 선택 영역입니다. 이미 Azure 구독, Log Analytics Workspace, Azure SRE Agent가 구성되어 있다면 이 폴더를 건드리지 않고 루트 [README.md](../README.md)의 영역 1·영역 2 절차로 바로 진행하시면 됩니다.

## 배포되는 샘플 리소스 (`rg-sre-ops-lab`)

| 모듈 | 리소스명 | SKU / 구성 | 역할 |
|---|---|---|---|
| `infra/network.bicep` | `vnet-sre-ops-lab` | `10.80.0.0/16` (`snet-workload`, `snet-data`) | 워크로드 격리 네트워크 |
| `infra/observability.bicep` | `law-ops-*`, `appi-ops-*`, `dcr-vm-perf-*` | `PerGB2018` (30일 보존) | Linux VM `Perf` 및 MySQL 진단 로그 수집 |
| `infra/compute.bicep` | `vm-app-peak-01`, `vm-batch-idle-01` | `Standard_D2ads_v6`, `Standard_D4ds_v7` | 고부하(Scale-up) vs 유휴(Scale-down) 대조군 |
| `infra/mysql.bicep` | `mysql-ops-*` (`app_live_ops` DB) | `Standard_B2ms`, `slow_query_log=ON` (`1s`) | 미인덱스 Slow Query 생성 및 `MySqlSlowLogs` 스트리밍 |
| `infra/sre-agent.bicep` | `sre-ops-*` | `Review` 모드, UMI 읽기 전용(`Reader`/`Monitoring Reader`/`Log Analytics Reader`) | 운영 자동화 검증용 샘플 SRE Agent |
| `infra/alerts.bicep` | `ag-sre-ops`, 경보 3종 | Metric Alert 2종 + Scheduled Query 1종 | 경보 발화 및 SRE Agent HTTP Trigger 연동 검증 |

## 실행 순서 (사전 검증용)

### macOS / Linux (Bash)

```bash
# 1. 샘플 인프라 배포 (결과는 demo-lab/outputs.json에 저장)
./demo-lab/scripts/deploy.sh

# 2. SRE Agent 운영 구성 반영
python3 sre-agent/scripts/apply_sre_agent.py --dry-run
python3 sre-agent/scripts/apply_sre_agent.py

# 3. MySQL 샘플 데이터 시딩 및 부하 생성
pip install -r demo-lab/requirements.txt
python3 demo-lab/scripts/seed_sample_db.py
python3 demo-lab/scripts/load_generator.py --duration 360 --workers 6

# 4. E2E 검증 (Log Analytics 수집, Fired Alert, HTTP Trigger 및 Scheduled Task 실행)
python3 demo-lab/scripts/verify_e2e.py

# 5. 검증 종료 후 리소스 정리
./demo-lab/scripts/cleanup.sh
```

### Windows (PowerShell)

```powershell
# 1. 샘플 인프라 배포 (결과는 demo-lab/outputs.json에 저장)
.\demo-lab\scripts\deploy.ps1

# 2. SRE Agent 운영 구성 반영
python sre-agent/scripts/apply_sre_agent.py --dry-run
python sre-agent/scripts/apply_sre_agent.py

# 3. MySQL 샘플 데이터 시딩 및 부하 생성
pip install -r demo-lab/requirements.txt
python demo-lab/scripts/seed_sample_db.py
python demo-lab/scripts/load_generator.py --duration 360 --workers 6

# 4. E2E 검증 (Log Analytics 수집, Fired Alert, HTTP Trigger 및 Scheduled Task 실행)
python demo-lab/scripts/verify_e2e.py

# 5. 검증 종료 후 리소스 정리
.\demo-lab\scripts\cleanup.ps1
```
