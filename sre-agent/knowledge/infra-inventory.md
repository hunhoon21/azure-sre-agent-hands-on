# 인프라 인벤토리 및 워크스페이스 매핑 (Knowledge Base)

## 1. 대상 환경 개요

| 항목 | 값 |
|---|---|
| **리소스 그룹 / 리전** | `@@RESOURCE_GROUP@@` / `@@LOCATION@@` |
| **Log Analytics Workspace** | `@@WORKSPACE_NAME@@` |
| **Workspace Customer ID** | `@@WORKSPACE_CUSTOMER_ID@@` |

## 2. 서버 및 DB 매핑표

| 리소스명 | 유형 | 현재 SKU | 역할 / 스케일 프로파일 | 주요 로그·메트릭 테이블 |
|---|---|---|---|---|
| `@@PEAK_VM_NAME@@` | Linux VM (Ubuntu 24.04) | `Standard_D2ads_v6` (2 vCPU, 8 GiB) | 피크 앱 워커 (Scale-up 후보) | `Perf` (`% Processor Time`) |
| `@@IDLE_VM_NAME@@` | Linux VM (Ubuntu 24.04) | `Standard_D4ds_v7` (4 vCPU, 16 GiB) | 유휴 배치 서버 (Scale-down 후보) | `Perf` (`% Processor Time`) |
| `@@MYSQL_SERVER_NAME@@` | MySQL Flexible Server 8.0 | `Standard_B2ms` (2 vCore, 8 GiB) | `app_live_ops` DB (Slow Query / Scale-up 후보) | `AzureDiagnostics` (`MySqlSlowLogs`), `AzureMetrics` |

## 3. 경보 규칙 매핑

| 경보 규칙명 | 유형 | 임계치 | 대상 |
|---|---|---|---|
| `alert-app-worker-cpu-high` | Metric Alert (Sev1) | CPU > 75% (5분 평균) | `@@PEAK_VM_NAME@@` |
| `alert-mysql-cpu-high` | Metric Alert (Sev1) | CPU > 55% (5분 평균) | `@@MYSQL_SERVER_NAME@@` |
| `alert-mysql-slowquery-surge` | Scheduled Query (Sev2) | Slow Query > 3건 / 5분 | `@@WORKSPACE_NAME@@` |

## 4. 다중 Log Analytics Workspace 확장 매핑 (선택)

`Perf`, `Slow Query`, `Audit` 로그가 서로 다른 워크스페이스나 테이블(`AzureDiagnostics`, 리소스 전용 테이블, `_CL` 커스텀 테이블)에 분산되어 있는 경우 아래 표에 행을 추가해 SRE Agent가 대상 워크스페이스를 정확히 라우팅하도록 합니다.

| 서버 별칭 | 리소스 유형 | 로그 유형 | LAW 이름 | Workspace ID | 테이블 / 카테고리 |
|---|---|---|---|---|---|
| `@@PEAK_VM_NAME@@` | Linux VM | `Perf` | `@@WORKSPACE_NAME@@` | `@@WORKSPACE_CUSTOMER_ID@@` | `Perf` (`% Processor Time`) |
| `@@MYSQL_SERVER_NAME@@` | MySQL Flexible Server | `Slow Query` | `@@WORKSPACE_NAME@@` | `@@WORKSPACE_CUSTOMER_ID@@` | `AzureDiagnostics` (`MySqlSlowLogs`) |
| `<EXTRA_RESOURCE>` | `<RESOURCE_TYPE>` | `Audit / App` | `<EXTRA_LAW_NAME>` | `<EXTRA_WORKSPACE_ID>` | `<TABLE_NAME 또는 _CL>` |
