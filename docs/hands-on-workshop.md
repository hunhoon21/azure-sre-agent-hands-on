# 대화형 핸즈온 워크숍 가이드

구성되어 있는 Azure 환경과 Azure SRE Agent에 VS Code GitHub Copilot Agent를 연결해 **60~90분 내로 실전 구성과 검증을 완료하는 대화형 진행 시나리오**입니다. 각 단계마다 **[방법 A: VS Code Copilot / CLI]**와 **[방법 B: Portal UI 직접 구성]**을 모두 제공하므로, 원하는 방식을 선택하거나 조합해 실습할 수 있습니다.

## 진행 순서 요약

VS Code Copilot Chat에서는 **`sre-hands-on-coach` 단일 에이전트**를 유지한 채 단계별 스킬만 전환하며 진행합니다. 역할별 전문 에이전트 분리는 Step 3에서 **Azure SRE Agent 포털(`https://sre.azure.com`)의 Subagent 3종**으로 직접 확인합니다.

| 단계 | 소요 시간 | 방법 A (Copilot / CLI) | 방법 B (Portal UI) |
|---|---|---|---|
| **Step 0. 사전 점검 & 환경 탐색** | 10분 | `sre-hands-on-coach` (`sre-hands-on-guide`) | Azure Portal → `Access control (IAM)` 역할 할당 |
| **Step 1. Alert 마이그레이션** | 20분 | `sre-hands-on-coach` (`azure-monitor-migration`), `migrate_alerts.py` | Azure Portal → `Alerts` 규칙·Action Group 생성 |
| **Step 2. KQL 튜닝 & 도구 반영** | 20분 | `sre-hands-on-coach` (`azure-kusto` + Azure MCP) | Azure Portal → LAW `Logs`에서 KQL 직접 입력·`Run` |
| **Step 3. SRE Agent 반영 · 응답 계획 연결 · RCA & Subagent 검증** | 25분 | `apply_sre_agent.py --dry-run` → 실반영 | `https://sre.azure.com` → `Build + configure`, `인시던트` 응답 계획 연결·RCA 검증 |
| **Step 4. 권한·정책·Stop Hook 검증** | 10분 | `tool-access-policy.json` + `stop-validation-hook.py` 단위 테스트 | `https://sre.azure.com` → `도구 → 고급 권한` · `후크` 상태 확인 |

---

## Step 0. 사전 점검 및 기존 환경 탐색 (10분)

### [방법 A: VS Code Copilot / CLI]

VS Code Copilot Chat에서 `sre-hands-on-coach`를 선택하고 아래 프롬프트로 시작합니다.

```text
sre-hands-on-guide 스킬 순서대로 내 현재 Azure 로그인, Azure MCP 연결, skills.sh 설치 여부를 점검하고,
대상 리소스 그룹의 Log Analytics Workspace(Customer ID 포함)와 기존 Azure SRE Agent 엔드포인트를 표로 정리해줘.
```

- 권한 부족(`403`)이 발생하면 에이전트가 제시하는 최소 역할(`Reader`, `Log Analytics Reader`, `SRE Agent Administrator`)을 확인하고 부여합니다.
- 조회된 값(`RG_NAME`, `LOCATION`, `WORKSPACE_NAME`, `WORKSPACE_CUSTOMER_ID`, `SRE_AGENT_ENDPOINT`, 대상 VM/DB명)을 확정합니다.

### [방법 B: Portal UI 직접 구성]

Azure Portal에서 대상 리소스 그룹, Log Analytics Workspace, SRE Agent 리소스를 각각 열고 **`Access control (IAM) → + Add → Add role assignment`** 메뉴에서 아래 항목을 입력합니다.

| 대상 리소스 (Scope) | Role 탭 | Assign access to | Members | 용도 |
|---|---|---|---|---|
| 대상 리소스 그룹 | `Reader`, `Monitoring Reader` *(경보 배포 시 `Monitoring Contributor`)* | `User, group, or service principal` | 실습 참여자 계정 | 리소스·메트릭·경보 조회 및 배포 |
| 대상 Log Analytics Workspace | `Log Analytics Reader` | `User, group, or service principal` | 실습 참여자 계정 | LAW `Logs` KQL 조회 |
| 기존 Azure SRE Agent 리소스 | `SRE Agent Administrator` | `User, group, or service principal` | 실습 참여자 계정 | SRE Agent 구성 편집·반영 |
| 대상 리소스 그룹 | `Reader`, `Monitoring Reader`, `Log Analytics Reader` | `Managed identity` | SRE Agent UAMI (`id-sre-*`) | SRE Agent 런타임 읽기 전용 관측 |

---

## Step 1. 기존 알람 → Azure Monitor Alert 마이그레이션 (20분)

### [방법 A: VS Code Copilot / CLI]

Copilot Chat의 `sre-hands-on-coach` 세션에서 그대로 이어 진행합니다(`azure-monitor-migration` 스킬 활용). 기본 샘플(`sre-agent/examples/legacy-alerts.yaml`)뿐 아니라 **실제 운영 환경의 Grafana `Export rules`(YAML/JSON), Prometheus/`vmalert` YAML, 또는 Slack 알람 메시지 원문**을 그대로 붙여넣어 변환할 수 있습니다.

- **기본 샘플로 연습할 때**:
  ```text
  sre-agent/examples/legacy-alerts.yaml 규칙을 AMBA(Azure Monitor Baseline Alerts) 기준으로 대조하고,
  Azure Monitor Alert Bicep과 SRE Agent HTTP Trigger 초안을 생성한 뒤 az bicep build로 문법까지 검증해줘.
  Native Incident Platform과 Logic Apps 브릿지 중 운영 환경에 맞는 연동 방식도 비교해줘.
  ```
- **실제 운영 알람(Grafana / Prometheus / Slack)으로 바로 변환할 때**:
  ```text
  아래는 실제 사용 중인 Grafana(또는 Prometheus/Slack) 알람 규칙이야.
  먼저 Azure MCP로 내 구독의 대상 리소스에서 해당 메트릭/로그 테이블이 실제로 존재하는지와 최근 수치를 확인하고,
  AMBA 기준에 맞춰 Azure Monitor Metric/Log/Prometheus Rule Group Bicep으로 변환한 뒤 az bicep build로 검증해줘.
  <여기에 Grafana Export rules YAML/JSON, vmalert YAML, 또는 Slack 알람 텍스트 붙여넣기>
  ```

직접 CLI로 일괄 변환, 문법 검증, 실제 Azure Monitor 배포(`ag-sre-ops` + 경보 4종)까지 실행할 수도 있습니다. *(샘플 데모 랩의 초기 `deploy.sh`/`deploy.ps1`는 경보 0개 상태로 배포되므로 이 단계에서 경보를 등록합니다.)*

- **macOS / Linux (Bash)**
  ```bash
  pip install -r requirements.txt
  python3 sre-agent/scripts/migrate_alerts.py \
    --input sre-agent/examples/legacy-alerts.yaml \
    --output-bicep /tmp/migrated-alerts.bicep \
    --output-trigger /tmp/migrated-http-trigger.json

  az bicep build --file /tmp/migrated-alerts.bicep --outfile /tmp/migrated-alerts.json

  # 실제 Azure Monitor에 배포 (demo-lab/outputs.json 또는 기존 리소스 ID 사용)
  az deployment group create \
    --resource-group "<RG_NAME>" \
    --template-file /tmp/migrated-alerts.bicep \
    --parameters \
      location="<LOCATION>" \
      workspaceId="<WORKSPACE_RESOURCE_ID>" \
      peakVmId="<PEAK_VM_RESOURCE_ID>" \
      mysqlServerId="<MYSQL_RESOURCE_ID>"
  ```
- **Windows (PowerShell)**
  ```powershell
  pip install -r requirements.txt
  python sre-agent/scripts/migrate_alerts.py `
    --input sre-agent/examples/legacy-alerts.yaml `
    --output-bicep "$env:TEMP\migrated-alerts.bicep" `
    --output-trigger "$env:TEMP\migrated-http-trigger.json"

  az bicep build --file "$env:TEMP\migrated-alerts.bicep" --outfile "$env:TEMP\migrated-alerts.json"

  # 실제 Azure Monitor에 배포 (demo-lab/outputs.json 또는 기존 리소스 ID 사용)
  az deployment group create `
    --resource-group "<RG_NAME>" `
    --template-file "$env:TEMP\migrated-alerts.bicep" `
    --parameters `
      location="<LOCATION>" `
      workspaceId="<WORKSPACE_RESOURCE_ID>" `
      peakVmId="<PEAK_VM_RESOURCE_ID>" `
      mysqlServerId="<MYSQL_RESOURCE_ID>"
  ```
  *(로컬에 `az`가 없다면 Azure Portal Cloud Shell에서 동일하게 실행할 수 있습니다.)*

### [방법 B: Portal UI 직접 구성]

1. **Action Group 생성**: Azure Portal → 대상 리소스 그룹 → **`Monitoring → Alerts → Action groups → + Create`**
   | 탭 | 입력 항목 | 설정 값 예시 |
   |---|---|---|
   | **Basics** | Resource group / Region / Action group name / Display name | `<RG_NAME>` / `Global` / `ag-sre-ops` / `sreopsag` |
   | **Actions** *(Webhook 사용 시)* | Action type / Name / URI / Enable common alert schema | `Webhook` / `sre-agent-rca-webhook` / `<SRE_HTTP_TRIGGER_URI>` / `Yes` |

2. **Metric Alert 1개 생성 (예: VM CPU > 75%)**: 대상 VM → **`Monitoring → Alerts → + Create → Alert rule`**
   | 탭 | 입력 항목 | 설정 값 예시 |
   |---|---|---|
   | **Scope** | Resource | 대상 VM (예: `vm-app-peak-01`) |
   | **Condition** | Signal name / Threshold / Operator / Aggregation type / Threshold value | `Percentage CPU` / `Static` / `Greater than` / `Average` / `75` |
   | **Condition (When to evaluate)** | Check every / Lookback period | `1 minute` / `5 minutes` |
   | **Actions** | Select action groups | `ag-sre-ops` |
   | **Details** | Severity / Alert rule name | `1 - Error` (`Sev1`) / `migrated-legacy-app-worker-cpu-spike` |

3. **Log Alert 1개 생성 (예: MySQL Slow Query > 3건/5분)**: 대상 LAW → **`Monitoring → Alerts → + Create → Alert rule`**
   | 탭 | 입력 항목 | 설정 값 예시 |
   |---|---|---|
   | **Scope** | Resource | 대상 Log Analytics Workspace (예: `law-ops-*`) |
   | **Condition** | Signal name / Search query | `Custom log search` / `AzureDiagnostics \| where Category == "MySqlSlowLogs" \| summarize SlowQueryCount = count()` |
   | **Condition (Measurement)** | Measure / Aggregation type / Aggregation granularity | `SlowQueryCount` / `Maximum` / `5 minutes` |
   | **Condition (Alert logic)** | Operator / Threshold value / Frequency of evaluation | `Greater than` / `3` / `5 minutes` |
   | **Actions** | Select action groups | `ag-sre-ops` |
   | **Details** | Severity / Alert rule name | `2 - Warning` (`Sev2`) / `migrated-legacy-slow-query-burst` |

*(Step 1은 Azure Monitor에 경보 규칙과 Action Group 등록까지 완료합니다. SRE Agent 인시던트 응답 계획 연결과 발화 RCA 검증은 `alert_rca_responder`가 배포되는 Step 3에서 이어서 진행합니다.)*

---

## Step 2. Azure MCP 기반 KQL 튜닝 (20분)

### [방법 A: VS Code Copilot / CLI]

`sre-hands-on-coach` 세션에서 `azure-kusto` 스킬과 Azure MCP(`azure/*`)를 활용해 바로 진행합니다.

```text
Azure MCP로 내 Log Analytics Workspace의 AzureDiagnostics, Perf, AzureMetrics 테이블 스키마를 확인하고,
원본 로그 전량 대신 단일 집계(summarize, percentile)로 토큰을 줄인 Slow Query 및 VM CPU KQL을 작성해줘.
sre-agent/tools/query-log-analytics.py 출력이 1,200 bytes 이하를 유지하는지도 함께 검증해줘.
```

- Linux AMA `Perf` 테이블에서 `InstanceName == '_Total'`이 없을 수 있으므로 `ObjectName == 'Processor' and CounterName == '% Processor Time'` 기준 집계를 확인합니다.
- 조회 결과가 0건인 경우 `G1~G5` 데이터 부재 분류(수집 지연, 리소스 중지, DCR 중단, 미지원 메트릭, 평가 구간 오류)가 적용되는지 점검합니다.

### [방법 B: Portal UI 직접 구성]

1. Azure Portal → 대상 Log Analytics Workspace → 좌측 **`Logs`** 메뉴를 엽니다.
2. Queries 팝업이 뜨면 닫고, 상단 편집 모드가 `Simple mode`라면 **`KQL mode`**로 전환합니다.
3. 아래 단일 집계 KQL 2종을 차례로 붙여넣고 **`Run`**을 눌러 실측 결과를 직접 확인합니다.

```kql
// 1) MySQL Slow Query 지문별 집계
AzureDiagnostics
| where TimeGenerated > ago(4h)
| where Category == "MySqlSlowLogs"
| extend Tag = extract(@'/\*\s*([A-Z0-9_]+)\s*\*/', 1, tostring(sql_text_s))
| summarize Cnt=count(), AvgS=round(avg(query_time_d),2), P95S=round(percentile(query_time_d,95),2), MaxS=round(max(query_time_d),2), AvgRows=round(avg(rows_examined_d),0) by Tag
| order by P95S desc
```

```kql
// 2) Linux VM CPU 사용률 비교
Perf
| where TimeGenerated > ago(4h)
| where ObjectName == "Processor" and CounterName == "% Processor Time"
| summarize AvgCpu=round(avg(CounterValue),2), P95Cpu=round(percentile(CounterValue,95),2), MaxCpu=round(max(CounterValue),2) by Computer
| order by P95Cpu desc
```

### 추가) 다중 Log Analytics Workspace 및 상이한 테이블 구조 대응

운영 환경에 따라 VM `Perf`, DB `Slow Query`, `Audit` 로그가 하나의 워크스페이스가 아니라 **서로 다른 Log Analytics Workspace**에 분산되어 있거나, **`AzureDiagnostics` 대신 리소스 전용 테이블(Resource-specific) 또는 `_CL` 커스텀 테이블**에 적재되어 있을 수 있습니다.

이 경우 VS Code `sre-hands-on-coach` 세션에서 **Azure MCP**로 구독 내 워크스페이스 목록과 각 리소스의 Diagnostic Settings(`workspaceId`)·실제 테이블명을 역추적해 `sre-agent/knowledge/infra-inventory.md`에 매핑해 두면, SRE Agent가 추측 없이 정확한 워크스페이스에 KQL을 실행할 수 있습니다.

```text
Azure MCP로 내 구독의 Log Analytics Workspace 목록과 대상 VM/DB 리소스의 Diagnostic Settings(workspaceId) 및
실제 수집 중인 테이블(AzureDiagnostics, 리소스 전용 테이블, _CL 테이블)을 조회해서
sre-agent/knowledge/infra-inventory.md의 다중 LAW 매핑표 형식으로 정리해줘.
```

CLI로 특정 리소스의 로그 전송 대상 워크스페이스를 직접 확인할 때는 아래 명령을 사용합니다.

```bash
az monitor diagnostic-settings list --resource "<RESOURCE_ID>" \
  --query "[].{name:name, workspaceId:workspaceId, logs:logs[?enabled].category}" -o table
```

---

## Step 3. 기존 SRE Agent 구성 반영 · 전문 Subagent 3종 테스트 · Instruction 튜닝 (25분)

> **권장 진행 조합**: 도구 3종·스킬 4종·서브에이전트 3종·자동화 3종을 모두 포털 UI로 수동 입력하면 시간이 오래 걸립니다. **대표 1개씩(Alert 1개, 사용자 지정 지침 1개, Scheduled Task 1개)만 포털 UI로 직접 만들어 구조를 체감하고, 나머지 전체 구성은 `[방법 A]`의 `apply_sre_agent.py`로 일괄 반영**하는 방식을 권장합니다.

### [방법 A: VS Code Copilot / CLI]

기존 운영 중인 Azure SRE Agent에 연결할 때는 **비파괴 보호 옵션**(`--instructions-mode preserve --name-prefix handson-`)을 사용해 기존 지침과 운영 구성을 덮어쓰지 않고 안전하게 격리 반영합니다. `apply_sre_agent.py`는 실반영 직전 기존 구성을 `.sre-state/backup-<YYYYMMDD-HHMMSS>.json`에 자동 백업하고, 치환 완료된 인벤토리를 `.sre-state/infra-inventory.rendered.md`로 저장합니다.

VS Code Copilot Chat의 `sre-hands-on-coach` 세션에서 아래 프롬프트로 `sre-agent-config-updater` 스킬을 실행하면 파라미터 수집부터 `--dry-run` 검증, 비파괴 실반영까지 대화형으로 진행할 수 있습니다.

```text
sre-agent-config-updater 스킬에 따라 내 구독의 기존 Azure SRE Agent와 Log Analytics 정보를 채워
apply_sre_agent.py --dry-run --instructions-mode preserve --name-prefix handson- 으로 먼저 검증하고,
기존 운영 구성을 덮어쓰지 않는 것을 확인한 뒤 반영해줘.
```

직접 터미널에서 CLI를 실행할 때는 아래 순서로 진행합니다. *(샘플 데모 랩의 `demo-lab/outputs.json` 또는 `.env` 파일이 있으면 별도 인자 없이 `python3 sre-agent/scripts/apply_sre_agent.py --instructions-mode preserve --name-prefix handson-` — Windows는 `python` — 만으로 바로 실행할 수 있습니다.)*

1. **사전 `--dry-run` 검증 및 `.sre-state/infra-inventory.rendered.md` 생성**
   - **macOS / Linux (Bash)**
     ```bash
     python3 sre-agent/scripts/apply_sre_agent.py --dry-run \
       --instructions-mode preserve \
       --name-prefix handson- \
       --sre-endpoint "https://<your-sre-agent>.eastus2.azuresre.ai" \
       --resource-group "<RG_NAME>" \
       --location "<LOCATION>" \
       --workspace-name "<LAW_NAME>" \
       --workspace-id "<LAW_CUSTOMER_ID>" \
       --mysql-server "<MYSQL_NAME>" \
       --peak-vm "<PEAK_VM_NAME>" \
       --idle-vm "<IDLE_VM_NAME>"
     ```
   - **Windows (PowerShell)**
     ```powershell
     python sre-agent/scripts/apply_sre_agent.py --dry-run `
       --instructions-mode preserve `
       --name-prefix handson- `
       --sre-endpoint "https://<your-sre-agent>.eastus2.azuresre.ai" `
       --resource-group "<RG_NAME>" `
       --location "<LOCATION>" `
       --workspace-name "<LAW_NAME>" `
       --workspace-id "<LAW_CUSTOMER_ID>" `
       --mysql-server "<MYSQL_NAME>" `
       --peak-vm "<PEAK_VM_NAME>" `
       --idle-vm "<IDLE_VM_NAME>"
     ```
   출력에서 `"unresolvedPlaceholders": 0`, `"instructionsMode": "preserve"`, `"namePrefix": "handson-"`, `"renderedKnowledgePath": ".sre-state/infra-inventory.rendered.md"`, `toolOutputBytes`의 각 값이 1,200 이하인지, 지침이 10행 이하인지 확인합니다. Stop Hook은 전문 Subagent 3종에 연결됩니다.

   Native Azure Monitor Incident Platform을 사용하는 경우 위 명령에 `--no-action-group`을 추가합니다. `.env`나 기존 배포 출력에 Action Group이 지정되어 있어도 Webhook을 연결하지 않으며, dry-run 출력의 `actionGroup`이 `null`인지 확인합니다.

   *(동일 이름 충돌 시 기본값은 `SKIP`이며 `--overwrite-existing`을 명시할 때만 갱신합니다. 기존 지침 하단에 핸즈온 지침만 덧붙이려면 `--instructions-mode append`를 사용하고, 생성된 `.sre-state/infra-inventory.rendered.md`는 API로 자동 업로드되며 포털의 `Build + configure → 컨텍스트 → 지식 원본`에서도 직접 업로드할 수 있습니다.)*

2. **기존 SRE Agent 반영**
   - dry-run 결과를 확인하고 승인한 뒤 같은 인자에서 `--dry-run`만 제거해 실행합니다. 네이티브 연동에서는 `--no-action-group`을 유지합니다.
   - Knowledge 업로드, 전역 도구 접근 정책, Custom Tools 3종, Skills 4종, Stop Hook이 포함된 Subagents 3종, Custom Instructions를 반영합니다. 기존 전역 정책의 규칙은 보존하면서 템플릿 규칙을 추가합니다.
   - HTTP Trigger 1개와 Scheduled Task 2개는 같은 이름이 있으면 재사용하고, 없으면 생성합니다. 기존 Automation의 내용을 갱신하는 동작은 아닙니다.
   - API 오류나 Python 도구 테스트 실패 시 중단합니다. Knowledge 업로드 성공과 검색 인덱싱 완료는 별개이므로 포털의 지식 원본 상태도 확인합니다.
   - `az`가 없는 로컬 환경에서는 Azure Portal Cloud Shell 또는 아래 `[방법 B]`의 포털 UI를 사용합니다.

### [방법 B: Portal UI 직접 구성 (`https://sre.azure.com`)]

SRE Agent 포털(`https://sre.azure.com`)에서 대상 에이전트를 열고 아래 메뉴 경로로 각 구성 요소를 직접 등록하거나 확인합니다.

| 구성 항목 | 포털 메뉴 경로 | 등록할 템플릿 / 핵심 입력 |
|---|---|---|
| **Custom Instructions** | `Build + configure → 확장 → 사용자 지정 지침` | `sre-agent/custom-instructions.md` (10행 이내 전역 규칙) 붙여넣기 후 저장 |
| **Knowledge Base** | `Build + configure → 컨텍스트 → 지식 원본` | `sre-agent/knowledge/infra-inventory.md`의 `@@...@@`를 실제 리소스명으로 채워 업로드 |
| **Custom Tools** | `Build + configure → 확장 → 도구 → 사용자 지정 도구` | `sre-agent/tools/*.py` 3종 등록 후 플레이그라운드 테스트로 출력 ≤ 1,200B 확인 |
| **Custom Skills** | `Build + configure → 확장 → 기술 → 사용자 지정 기술` *(또는 `기술 빌더`)* | `sre-agent/skills/*.md` 4종 등록 및 연결 도구 지정 |
| **Subagents** | `Build + configure → 에이전트 캔버스` | 아래 표 기준에 맞춰 Subagent 3종 생성 및 `tools` · `allowedSkills` 분리 지정 |
| **Automations** | `자동화(Automation) → + Create` | `Scheduled task`(주간/월간 Cron) 또는 `HTTP trigger` 생성 후 **`Run Now`**로 즉시 실행 테스트 |

### 1) Azure Monitor Incident Platform 연결 및 인시던트 응답 계획 생성

`apply_sre_agent.py`(또는 포털 UI)로 `alert_rca_responder` 등 Subagent 3종 반영을 마치면, Step 1에서 등록한 Azure Monitor 경보와 SRE Agent를 연결합니다.

- `https://sre.azure.com` → 대상 에이전트 → 좌측 **`인시던트(Incidents)`** → **`Connect an incident platform → Azure Monitor`**로 플랫폼을 연결합니다.
- 같은 화면의 **`Triggers & response plans`** → **새 응답 계획 생성**에서 아래 항목을 입력합니다.

| 입력 항목 | 설정 값 예시 | 설명 |
|---|---|---|
| **매칭 조건 (Filter)** | `Severity = Sev 1, Sev 2` *(또는 제목 패턴 `[App-DB]`, `alert-app-worker`)* | 자동 조사를 시작할 경보 심각도 또는 제목 조건 |
| **담당 Subagent** | `alert_rca_responder` | 발화 경보 RCA 및 조치 권고를 수행할 전문 Subagent |
| **자율성 모드 (Autonomy)** | `Review` | 읽기 조사 후 변경 조치 전 반드시 운영자 승인을 받도록 제한 |

- **중복 조사 방지 주의사항 2가지**:
  1. Azure Monitor 최초 연결 시 자동 생성되는 기본 **`quickstart_handler`**가 켜져 있으면 새로 만든 커스텀 응답 계획과 함께 이중 실행되므로, 커스텀 응답 계획 생성 후 `quickstart_handler`를 비활성화하거나 삭제합니다.
  2. **Native Azure Monitor Incident Platform**을 사용하는 경우 Action Group의 **HTTP Trigger Webhook**을 동시에 활성화해 두면 같은 경보가 두 번 조사되므로, 두 연동 방식 중 하나만 선택해 사용합니다.

### 2) 경보 발화 기반 `alert_rca_responder` RCA 및 조치 권고 결과 검증

- 부하 생성(`demo-lab/scripts/load_generator.py`), 경보 임계치 임시 하향, 또는 테스트 트리거 호출로 경보를 발화시킵니다.
- `https://sre.azure.com` → **`인시던트(Incidents)`** 또는 자동 생성된 **채팅 스레드**에서 `alert_rca_responder`가 작성한 보고서에 아래 4가지가 모두 포함되었는지 확인합니다.
  - **실측 근거 수치**: VM CPU P95, MySQL CPU, Slow Query 지연(초)·스캔 행 수 등 Log Analytics 조회 수치
  - **확정 / 추정 원인 구분**: 실측 사실과 추정치·미조회 항목(`G-06`)이 분리되어 표기되었는지 여부
  - **즉시 실행 가능한 조치 권고**: 복사해 바로 검토할 수 있는 `az` CLI 또는 `CREATE INDEX` SQL 명령
  - **`Review` 모드 안전성**: 에이전트가 리소스를 직접 변경하지 않고 운영자 승인용 권고로만 제시하는지 여부

### 3) 역할별 전문 Subagent 3종 호출 · 검증 프롬프트 및 Instruction Before / After 비교 (`https://sre.azure.com`)

VS Code에서는 단일 코치 에이전트(`sre-hands-on-coach`)로 실습했지만, 실제 Azure SRE Agent 런타임에서는 역할별로 최소 도구와 스킬만 부여된 **전문 Subagent 3종**으로 분리되어 동작합니다.

> **이름 안내**: `apply_sre_agent.py` 실행 시 `--name-prefix handson-` 옵션을 사용했다면 아래 서브에이전트 이름 앞에 `handson-`을 붙여 호출합니다(예: `handson-alert_rca_responder`, `handson-kql_slowquery_analyst`, `handson-capacity_scale_advisor`). 접두사 없이 반영했다면 기본 이름(`alert_rca_responder` 등)을 그대로 사용합니다.

| 호출 대상 (접두사 미사용 / `handson-` 사용) | 담당 역할 | 허용 도구 (`tools`) · 스킬 (`allowedSkills`) 경계 |
|---|---|---|
| `alert_rca_responder` / `handson-alert_rca_responder` | 경보 발화 시 장애 RCA 및 알람 마이그레이션 | `query-log-analytics`, `analyze-server-scaling`, `convert-alert-to-azure-monitor`, LAW·CLI 읽기 / 스킬: `alert-rca`, `slack-to-azure-monitor-migrator` |
| `kql_slowquery_analyst` / `handson-kql_slowquery_analyst` | 주간 MySQL Slow Query KQL 분석 및 인덱스 DDL | `query-log-analytics`, LAW 읽기만 허용(스케일·알람 도구 차단) / 스킬: `weekly-slow-query-report` |
| `capacity_scale_advisor` / `handson-capacity_scale_advisor` | 월간 서버 Scale-up / Scale-down 용량·비용 권고 | `query-log-analytics`, `analyze-server-scaling`, LAW·CLI 읽기 / 스킬: `monthly-scale-advisor` |

#### 채팅 스레드에서 복사·붙여넣기 할 시나리오 1·2·3 프롬프트

`https://sre.azure.com` → 대상 에이전트 → **새 채팅(New chat)**에서 아래 프롬프트를 그대로 실행합니다. 일반 채팅에서는 `/agent <서브에이전트명>` 슬래시 명령과 자연어 호출 모두 해당 스킬·서브에이전트로 라우팅되지만, 오케스트레이터가 추가 교차 검증을 수행하며 응답이 길어질 수 있습니다.

- **시나리오 1 — 경보 원인 분석(RCA) 및 즉시 조치 권고**
  ```text
  /agent handson-alert_rca_responder 최근 2시간 동안 대상 리소스 그룹의 VM Perf, MySQL AzureMetrics, MySqlSlowLogs를 조회해 알람 원인 분석(RCA)과 Review 승인용 CLI/SQL 조치 권고를 한국어 표(KST)로 작성해 주세요.
  ```
- **시나리오 2 — 주간 MySQL Slow Query KQL 분석 및 인덱스 권고**
  ```text
  /agent handson-kql_slowquery_analyst 최근 24시간 MySQL Slow Query를 단일 집계 KQL로 분석해 Top 슬로우 쿼리 지문별 실행 횟수, 평균/P95/최대 지연(초), 평균 스캔 행 수, Review 승인용 CREATE INDEX DDL을 한국어 표(KST)로 정리해 주세요.
  ```
- **시나리오 3 — 월간 서버 Scale-up / Scale-down 용량 및 비용 권고**
  ```text
  /agent handson-capacity_scale_advisor 최근 24시간 VM Perf CPU와 MySQL AzureMetrics CPU를 실측 조회해 고부하 서버 Scale-up 대상 vs 유휴 서버 Scale-down 대상 비교표, 월간 비용 영향(추정), Review 승인용 az CLI 명령을 한국어(KST)로 작성해 주세요.
  ```

#### `자동화(Automation) → Run Now`로 주간·월간 리포트 즉시 실행 (권장 검증 경로)

채팅 스레드에서 오케스트레이터가 중복 검증을 돌며 시간이 길어지거나 `Stop` Hook까지 포함한 운영 경로를 바로 확인하고 싶을 때는 **`자동화(Automation)`**에서 직접 실행하는 편이 가장 안정적입니다.

1. `https://sre.azure.com` → 좌측 **`자동화(Automation)`** 메뉴를 엽니다.
2. `weekly-slow-query-report` 또는 `monthly-scale-recommendation`(`--name-prefix handson-` 사용 시 `handson-` 접두사 포함)을 선택하고 **`Run Now`**를 클릭합니다.
3. 생성된 실행 스레드에 들어가 담당 서브에이전트가 직접 실행한 리포트와 하단의 **`Hook: Agent Command hook (Completed)`** 통과 기록을 확인합니다.

#### 시나리오별 정상 동작 검증 체크리스트

| 시나리오 | 호출된 서브에이전트 · 도구 | 실측 수치 확인 | 실측 / 추정 구분 | 승인용 CLI / SQL 및 `Review` 안전성 |
|---|---|---|---|---|
| **시나리오 1 (Alert RCA)** | `alert_rca_responder` · `query-log-analytics` · `analyze-server-scaling` | VM CPU P95, MySQL CPU, Slow Query 건수·지연(초) | 실측 지표와 추정 영향/미조회 항목 분리 표기 | `az vm resize` / `az mysql` / `CREATE INDEX` 제시, 실제 변경 미실행 |
| **시나리오 2 (Slow Query)** | `kql_slowquery_analyst` · `query-log-analytics` *(스케일·알람 도구 미사용)* | 지문/태그별 실행 횟수, 평균·P95·최대 지연(초), 평균 스캔 행 수 | 실측 집계 결과와 미검증 DDL 조건 구분 | `CREATE INDEX` DDL(또는 스키마 확인용 템플릿) 제시, DB 변경 미실행 |
| **시나리오 3 (Scale 권고)** | `capacity_scale_advisor` · `query-log-analytics` · `analyze-server-scaling` | 고부하 VM vs 유휴 VM CPU P95, MySQL CPU, 표본 수·수집 구간 | 실측 CPU 구간(단기 표본 여부 포함)과 30일 PAYG 비용 추정 구분 | `az vm resize` / `az mysql flexible-server update` 제시, 실제 변경 미실행 |

#### 실측 데이터가 비어 있을 때의 현장 보강 (시딩 · 폴백) 가이드

실습 대상 환경에 아직 충분한 부하나 로그가 쌓이지 않아 `0건`으로 조회되는 경우, 아래 방법으로 단기 데이터를 보강하거나 대체 테이블로 폴백해 실습을 이어갑니다.

| 시나리오 | 데이터 부재 상황 | 현장 보강(시딩) 또는 폴백 절차 |
|---|---|---|
| **시나리오 1 (Alert RCA)** | 발화된 알람이 `0건`인 경우 | 테스트용 경보 규칙 임계치를 임시로 낮추거나(예: CPU > `1%`) `demo-lab/scripts/load_generator.py`로 단기 부하를 발생시켜 발화를 확인한 뒤, 실습 종료 후 임계치를 원복합니다. |
| **시나리오 2 (Slow Query)** | `MySqlSlowLogs`가 `0건`인 경우 | ① MySQL 서버 파라미터(`slow_query_log=ON`, `long_query_time=1`)와 Diagnostic Settings(`MySqlSlowLogs`)를 활성화한 뒤 `SELECT SLEEP(2);` 등 테스트 쿼리를 실행합니다(3~5분 후 LAW 반영).<br>② MySQL이 아닌 다른 DB·애플리케이션 환경이라면 `AzureDiagnostics`, `AppRequests`, `AppDependencies` 테이블로 KQL을 전환해 실습합니다. |
| **시나리오 3 (Scale 권고)** | VM `Perf`가 `0건`이거나 부하 대비가 약한 경우 | ① AMA/DCR이 연결되지 않은 환경이라면 기본 플랫폼 메트릭(`AzureMetrics` 또는 `az monitor metrics list`의 `Percentage CPU`)으로 폴백 조회합니다.<br>② 고부하 vs 유휴 대비가 필요하면 테스트 VM에 3~5분간 단기 CPU 부하를 생성한 뒤 P95 차이를 확인합니다. |

### Instruction 수정 및 Before / After 비교

- `sre-hands-on-coach`에게 `sre-agent/custom-instructions.md` 또는 `sre-agent/skills/alert-rca.md`의 개선 항목 1~2건(예: 사내 티켓 양식, 특정 SKU 후보군 추가)을 요청합니다.
- 수정 전후 동일 프롬프트로 SRE Agent 응답을 실행해 아래 항목을 비교합니다.
  - 근거 수치(CPU P95, Slow Query 지연 등) 포함 여부
  - 실측 vs 추정 vs 0건 vs 미조회(`G-06`) 구분 여부
  - 변경 명령이 직접 실행되지 않고 Review/OBO 권고로만 제시되는지 여부

---

## Step 4. 도구 접근 정책 및 Stop Hook 검증 (10분)

### [방법 A: VS Code Copilot / CLI]

1. **`sre-agent/tool-access-policy.json` 확인**
   - 읽기 전용 도구만 `allow`에 등록되어 있고, `RunAzCliWriteCommands`, `RunKubectlWriteCommand`, `bash(az * delete *)`, `bash(az * remove *)`, `bash(az keyvault *)`가 `deny`에 명시되어 있는지 확인합니다.
2. **`sre-agent/hooks/stop-validation-hook.py` 단위 검증**
   - **macOS / Linux (Bash)**
     ```bash
     # 정상 보고서 -> {"ok": true}
     echo '실측 CPU P95 92.1% 확인. 권고: az vm resize -g rg-ops -n vm-app-peak-01 --size Standard_D4ds_v7' \
       | python3 sre-agent/hooks/stop-validation-hook.py

     # 근거·명령 누락 보고서 -> {"ok": false, "reason": "..."}
     echo '서버가 느린 것 같습니다. 확인해 주세요.' \
       | python3 sre-agent/hooks/stop-validation-hook.py
     ```
   - **Windows (PowerShell)**
     ```powershell
     # 정상 보고서 -> {"ok": true}
     Write-Output '실측 CPU P95 92.1% 확인. 권고: az vm resize -g rg-ops -n vm-app-peak-01 --size Standard_D4ds_v7' `
       | python sre-agent/hooks/stop-validation-hook.py

     # 근거·명령 누락 보고서 -> {"ok": false, "reason": "..."}
     Write-Output '서버가 느린 것 같습니다. 확인해 주세요.' `
       | python sre-agent/hooks/stop-validation-hook.py
     ```

### [방법 B: Portal UI 직접 확인 (`https://sre.azure.com`)]

| 확인 항목 | 포털 메뉴 경로 | 확인할 내용 |
|---|---|---|
| **도구 접근 권한 (Allow / Deny)** | `Build + configure → 확장 → 도구 → 고급 권한` | 읽기 도구만 허용되고 쓰기·삭제·Key Vault 도구가 차단(또는 승인 필요)으로 설정되어 있는지 확인합니다 |
| **Stop Hook 등록 상태** | `Build + configure → 확장 → 후크` | 등록된 Hook의 이름과 활성화 상태를 확인합니다 |

- **UI 제약 사항**: 커스텀 Python `Stop` Hook의 스크립트 작성과 입력/출력 단위 테스트는 `[방법 A]`의 CLI/로컬 파이썬(`stop-validation-hook.py`)에서 수행하며, 포털 UI에서는 등록 상태와 활성화 여부 확인 중심으로 사용합니다.
