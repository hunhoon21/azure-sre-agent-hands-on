# 공식 스킬(`skills.sh`), Azure MCP 및 권한 점검 가이드

VS Code GitHub Copilot Agent가 구독 내 Azure 리소스·Log Analytics Workspace·Azure SRE Agent를 직접 조회하고 안전하게 업데이트할 수 있도록 환경을 준비하는 절차입니다.

## 1. 사전 요구 사항

- Azure CLI (`az`) 및 로그인된 대상 구독
- Node.js / `npx` (Azure MCP Server 및 `skills.sh` 실행용)
- Python 3.9+ (`apply_sre_agent.py`, `migrate_alerts.py`, `stop-validation-hook.py` 실행용)
- VS Code + GitHub Copilot 확장

```bash
az login
az account set --subscription "<SUBSCRIPTION_ID>"
az account show --query "{subscription:name, id:id, user:user.name}" -o table
```

## 2. Microsoft 공식 Azure 관측성 스킬 설치 (`skills.sh`)

저장소 루트에서 `microsoft/azure-skills` 저장소의 핵심 관측성 스킬 3종을 설치합니다.

```bash
npx skills add microsoft/azure-skills \
  --skill azure-observability \
  --skill azure-kusto \
  --skill azure-diagnostics
```

기존 리소스의 진단 설정 누락 여부를 함께 점검하려면 보조 스킬 2종을 추가합니다.

```bash
npx skills add microsoft/azure-skills \
  --skill connect-observability \
  --skill assess-observability-health
```

| 스킬명 | 분류 | 활용 시나리오 |
|---|---|---|
| `azure-observability` | 핵심 | Azure Monitor 경보, Log Analytics, 메트릭, Application Insights 설계 및 점검 |
| `azure-kusto` | 핵심 | KQL 스키마 탐색, Slow Query · `Perf` · `AzureMetrics` 단일 집계 쿼리 작성 |
| `azure-diagnostics` | 핵심 | Diagnostic Settings 점검, 오류 로그 상관 분석 및 트러블슈팅 |
| `connect-observability` | 보조 | 신규 Azure 리소스에 Diagnostic Settings · DCR · 경보 연결 점검 |
| `assess-observability-health` | 보조 | 구독 · 리소스 그룹 단위 관측성 구성 누락 진단 |

## 3. VS Code Azure MCP Server 활성화

저장소의 `.vscode/mcp.json`에 공식 Azure MCP Server 설정이 포함되어 있습니다.

```json
{
  "servers": {
    "azure": {
      "command": "npx",
      "args": ["-y", "@azure/mcp@latest", "server", "start"]
    }
  }
}
```

1. VS Code에서 저장소 루트를 엽니다.
2. `.vscode/mcp.json`의 `azure` 서버를 시작(신뢰 승인)합니다.
3. Copilot Chat에서 `sre-hands-on-coach` 또는 `kql-tuning-partner`를 선택한 뒤 `"내 구독의 리소스 그룹과 Log Analytics Workspace 목록을 조회해줘"`로 연결을 확인합니다.

## 4. 권한(RBAC) 사전 점검 및 오류 대응

Azure MCP나 `apply_sre_agent.py` 실행 중 `403` 또는 `AuthorizationFailed` 오류가 발생하면 아래 표의 최소 역할이 부족한 경우입니다.

| 작업 | 필요한 최소 역할 | 부여 명령 |
|---|---|---|
| 리소스 그룹·VM·DB 조회 | `Reader` | `az role assignment create --assignee "<USER_OID>" --role "Reader" --scope "/subscriptions/<SUB_ID>/resourceGroups/<RG>"` |
| Log Analytics KQL 실행 | `Log Analytics Reader` | `az role assignment create --assignee "<USER_OID>" --role "Log Analytics Reader" --scope "<LAW_RESOURCE_ID>"` |
| 메트릭·경보 규칙 조회 | `Monitoring Reader` | `az role assignment create --assignee "<USER_OID>" --role "Monitoring Reader" --scope "/subscriptions/<SUB_ID>/resourceGroups/<RG>"` |
| 경보·Action Group 배포 | `Monitoring Contributor` | `az role assignment create --assignee "<USER_OID>" --role "Monitoring Contributor" --scope "/subscriptions/<SUB_ID>/resourceGroups/<RG>"` |
| SRE Agent 구성 반영 | `SRE Agent Administrator` | `az role assignment create --assignee "<USER_OID>" --role "SRE Agent Administrator" --scope "<SRE_AGENT_RESOURCE_ID>"` |

현재 로그인 사용자의 Object ID는 아래 명령으로 확인합니다.

```bash
az ad signed-in-user show --query id -o tsv
```

## 5. 계층별 스킬·에이전트 역할 구분

| 계층 | 위치 | 실행 주체 | 역할 |
|---|---|---|---|
| **공식 외부 스킬 (`skills.sh`)** | 설치된 로컬 스킬 경로 | VS Code GitHub Copilot | Azure Monitor·KQL·진단 표준 패턴 제공 |
| **대화형 핸즈온 스킬·에이전트** | `.github/skills/`, `.github/agents/` | VS Code GitHub Copilot | 운영 환경 탐색, 알람 변환, KQL 최적화, SRE Agent 구성 반영 코칭 |
| **SRE Agent 런타임 구성** | `sre-agent/` (`apply_sre_agent.py`로 반영) | Azure SRE Agent (`sre.azure.com`) | 경보 발화 시 자동 RCA, 주간 Slow Query 리포트, 월간 Scale 권고 실행 |
