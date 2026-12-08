# 대화형 핸즈온 워크숍 가이드

구성되어 있는 Azure 환경과 Azure SRE Agent에 VS Code GitHub Copilot Agent를 연결해 **60~90분 내로 실전 구성과 검증을 완료하는 대화형 진행 시나리오**입니다.

## 진행 순서 요약

VS Code Copilot Chat에서는 **`sre-hands-on-coach` 단일 에이전트**를 유지한 채 단계별 스킬만 전환하며 진행합니다. 역할별 전문 에이전트 분리는 Step 3에서 **Azure SRE Agent 포털(`https://sre.azure.com`)의 Subagent 3종**으로 직접 확인합니다.

| 단계 | 소요 시간 | 사용 에이전트 / 스킬 | 핵심 산출물 |
|---|---|---|---|
| **Step 0. 사전 점검 & 환경 탐색** | 10분 | `sre-hands-on-coach` (`sre-hands-on-guide`) | 구독·LAW·기존 SRE Agent 인벤토리 및 RBAC 점검 완료 |
| **Step 1. Alert 마이그레이션** | 20분 | `sre-hands-on-coach` (`azure-monitor-migration`) | 기존 Slack/Grafana 규칙 → AMBA 대조표 + Azure Monitor Bicep + 실제 배포 |
| **Step 2. KQL 튜닝 & 도구 반영** | 20분 | `sre-hands-on-coach` (`azure-kusto` + Azure MCP) | 단일 집계 KQL + `sre-agent/tools/query-log-analytics.py` 반영 (≤1.2KB) |
| **Step 3. SRE Agent 반영 · 전문 Subagent 3종 테스트 · Instruction 튜닝** | 25분 | `sre-hands-on-coach` (`sre-agent-config-updater`) | `--dry-run` 검증 → 기존 SRE Agent 반영 → Subagent 3종 경계 확인 및 Before/After 비교표 |
| **Step 4. 권한·정책·Stop Hook 검증** | 10분 | `sre-hands-on-coach` | `tool-access-policy.json` deny 확인 + `stop-validation-hook.py` 통과/거부 검증 |

---

## Step 0. 사전 점검 및 기존 환경 탐색 (10분)

VS Code Copilot Chat에서 `sre-hands-on-coach`를 선택하고 아래 프롬프트로 시작합니다.

```text
sre-hands-on-guide 스킬 순서대로 내 현재 Azure 로그인, Azure MCP 연결, skills.sh 설치 여부를 점검하고,
대상 리소스 그룹의 Log Analytics Workspace(Customer ID 포함)와 기존 Azure SRE Agent 엔드포인트를 표로 정리해줘.
```

- 권한 부족(`403`)이 발생하면 에이전트가 제시하는 최소 역할(`Reader`, `Log Analytics Reader`, `SRE Agent Administrator`)을 확인하고 부여합니다.
- 조회된 값(`RG_NAME`, `LOCATION`, `WORKSPACE_NAME`, `WORKSPACE_CUSTOMER_ID`, `SRE_AGENT_ENDPOINT`, 대상 VM/DB명)을 확정합니다.

---

## Step 1. 기존 알람 → Azure Monitor Alert 마이그레이션 (20분)

Copilot Chat의 `sre-hands-on-coach` 세션에서 그대로 이어 진행합니다(`azure-monitor-migration` 스킬 활용). 기존 YAML/JSON 알람 규칙을 입력하거나, 기본 샘플(`sre-agent/examples/legacy-alerts.yaml`)로 진행합니다.

```text
sre-agent/examples/legacy-alerts.yaml 규칙을 AMBA(Azure Monitor Baseline Alerts) 기준으로 대조하고,
Azure Monitor Alert Bicep과 SRE Agent HTTP Trigger 초안을 생성한 뒤 az bicep build로 문법까지 검증해줘.
Native Incident Platform과 Logic Apps 브릿지 중 운영 환경에 맞는 연동 방식도 비교해줘.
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

---

## Step 2. Azure MCP 기반 KQL 튜닝 (20분)

`sre-hands-on-coach` 세션에서 `azure-kusto` 스킬과 Azure MCP(`azure/*`)를 활용해 바로 진행합니다.

```text
Azure MCP로 내 Log Analytics Workspace의 AzureDiagnostics, Perf, AzureMetrics 테이블 스키마를 확인하고,
원본 로그 전량 대신 단일 집계(summarize, percentile)로 토큰을 줄인 Slow Query 및 VM CPU KQL을 작성해줘.
sre-agent/tools/query-log-analytics.py 출력이 1,200 bytes 이하를 유지하는지도 함께 검증해줘.
```

- Linux AMA `Perf` 테이블에서 `InstanceName == '_Total'`이 없을 수 있으므로 `ObjectName == 'Processor' and CounterName == '% Processor Time'` 기준 집계를 확인합니다.
- 조회 결과가 0건인 경우 `G1~G5` 데이터 부재 분류(수집 지연, 리소스 중지, DCR 중단, 미지원 메트릭, 평가 구간 오류)가 적용되는지 점검합니다.

---

## Step 3. 기존 SRE Agent 구성 반영 및 Instruction 튜닝 (25분)

1. **사전 `--dry-run` 검증**
   - **macOS / Linux (Bash)**
     ```bash
     python3 sre-agent/scripts/apply_sre_agent.py --dry-run \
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
       --sre-endpoint "https://<your-sre-agent>.eastus2.azuresre.ai" `
       --resource-group "<RG_NAME>" `
       --location "<LOCATION>" `
       --workspace-name "<LAW_NAME>" `
       --workspace-id "<LAW_CUSTOMER_ID>" `
       --mysql-server "<MYSQL_NAME>" `
       --peak-vm "<PEAK_VM_NAME>" `
       --idle-vm "<IDLE_VM_NAME>"
     ```
   출력에서 `"unresolvedPlaceholders": 0`과 도구·스킬·서브에이전트 개수를 확인합니다.

2. **기존 SRE Agent 반영**
   - `--dry-run`을 제거하고 실행해 기존 SRE Agent에 Custom Tools 3종, Skills 4종, Subagents 3종, Automations 3종, Custom Instructions를 반영합니다. (`az`가 없는 로컬 환경에서는 Azure Portal Cloud Shell에서 실행하거나 SRE Agent 포털 UI에서 직접 반영합니다.)

3. **역할별 전문 Subagent 3종 호출 및 도구·스킬 경계 확인 (`https://sre.azure.com`)**
   - VS Code에서는 단일 코치 에이전트(`sre-hands-on-coach`)로 실습했지만, 실제 Azure SRE Agent 런타임에서는 역할별로 최소 도구와 스킬만 부여된 **전문 Subagent 3종**으로 분리되어 동작합니다.
   - SRE Agent 포털 채팅에서 아래 3개 Subagent를 각각 호출해 허용 도구와 응답 구조가 어떻게 다른지 확인합니다.

   | 호출 명령 | 담당 역할 | 허용 도구 · 스킬 경계 |
   |---|---|---|
   | `/agent alert_rca_responder` | 경보 발화 시 장애 RCA 및 알람 마이그레이션 | `query-log-analytics`, `analyze-server-scaling`, `convert-alert-to-azure-monitor`, LAW·CLI 읽기 / 스킬: `alert-rca`, `slack-to-azure-monitor-migrator` |
   | `/agent kql_slowquery_analyst` | 주간 MySQL Slow Query KQL 분석 및 인덱스 DDL | `query-log-analytics`, LAW 읽기만 허용(스케일·알람 도구 차단) / 스킬: `weekly-slow-query-report` |
   | `/agent capacity_scale_advisor` | 월간 서버 Scale-up / Scale-down 용량·비용 권고 | `query-log-analytics`, `analyze-server-scaling`, LAW·CLI 읽기 / 스킬: `monthly-scale-advisor` |

4. **Instruction 수정 및 Before / After 비교**
   - `sre-hands-on-coach`에게 `sre-agent/custom-instructions.md` 또는 `sre-agent/skills/alert-rca.md`의 개선 항목 1~2건(예: 사내 티켓 양식, 특정 SKU 후보군 추가)을 요청합니다.
   - 수정 전후 동일 프롬프트로 SRE Agent 응답을 실행해 아래 항목을 비교합니다.
     - 근거 수치(CPU P95, Slow Query 지연 등) 포함 여부
     - 실측 vs 추정 vs 0건 vs 미조회(`G-06`) 구분 여부
     - 변경 명령이 직접 실행되지 않고 Review/OBO 권고로만 제시되는지 여부

---

## Step 4. 도구 접근 정책 및 Stop Hook 검증 (10분)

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
