# 공식 스킬(`skills.sh`), Azure MCP 및 권한 점검 가이드

VS Code GitHub Copilot Agent가 구독 내 Azure 리소스·Log Analytics Workspace·Azure SRE Agent를 직접 조회하고 안전하게 업데이트할 수 있도록 환경을 준비하는 절차입니다. Windows(PowerShell)와 macOS/Linux(Bash) 모두를 지원합니다.

## 1. 사전 요구 사항 및 OS별 설치

- VS Code + GitHub Copilot 확장 (`.vscode/extensions.json`에서 일괄 추천)
- Azure CLI (`az`) 및 로그인된 대상 구독 *(미설치 시 대체 경로 사용 가능)*
- Node.js / `npx` *(미설치 시 VS Code Azure MCP Server 확장으로 대체 가능)*
- Python 3.9+ (`apply_sre_agent.py`, `migrate_alerts.py`, `stop-validation-hook.py` 실행용; Windows에서는 `python` 또는 `py`, macOS/Linux에서는 `python3` 사용)

### 도구 설치 (미설치 환경)

- **macOS (Homebrew / Bash)**
  ```bash
  brew install azure-cli node python
  az login
  az account set --subscription "<SUBSCRIPTION_ID>"
  az account show --query "{subscription:name, id:id, user:user.name}" -o table
  ```
- **Windows (PowerShell / winget)**
  ```powershell
  winget install -e --id Microsoft.AzureCLI
  winget install -e --id OpenJS.NodeJS.LTS
  winget install -e --id Python.Python.3.12

  az login
  az account set --subscription "<SUBSCRIPTION_ID>"
  az account show --query "{subscription:name, id:id, user:user.name}" -o table
  ```

## 2. Microsoft 공식 Azure 관측성 스킬 설치 (`skills.sh`)

`npx`가 설치된 환경에서는 저장소 루트에서 `microsoft/azure-skills` 저장소의 핵심 관측성 스킬 3종을 설치합니다.

- **macOS / Linux (Bash)**
  ```bash
  npx skills add microsoft/azure-skills \
    --skill azure-observability \
    --skill azure-kusto \
    --skill azure-diagnostics
  ```
- **Windows (PowerShell)**
  ```powershell
  npx skills add microsoft/azure-skills `
    --skill azure-observability `
    --skill azure-kusto `
    --skill azure-diagnostics
  ```

기존 리소스의 진단 설정 누락 여부를 함께 점검하려면 보조 스킬 2종(`connect-observability`, `assess-observability-health`)을 추가로 설치할 수 있습니다.

- **macOS / Linux (Bash)**
  ```bash
  npx skills add microsoft/azure-skills \
    --skill connect-observability \
    --skill assess-observability-health
  ```
- **Windows (PowerShell)**
  ```powershell
  npx skills add microsoft/azure-skills `
    --skill connect-observability `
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

환경에 따라 두 가지 방법 중 하나를 선택합니다.

### 방법 A: VS Code 공식 추천 확장 사용 (`npx` 불필요, Windows/사내망 권장)

1. VS Code에서 저장소 루트를 열면 `.vscode/extensions.json`의 추천 확장 설치 알림이 표시됩니다.
2. **Azure MCP Server**(`ms-azuretools.vscode-azure-mcp-server`), **Bicep**(`ms-azuretools.vscode-bicep`), **GitHub Copilot**(`github.copilot`, `github.copilot-chat`) 확장을 설치합니다.
3. VS Code 계정 메뉴에서 Azure 계정으로 로그인하면 Node.js/`npx` 없이도 Copilot Chat에서 Azure MCP 도구를 바로 사용할 수 있습니다.

### 방법 B: `.vscode/mcp.json` 사용 (`npx` 설치 환경)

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

### 트러블슈팅: Azure MCP가 실행 중인데 커스텀 에이전트에 도구가 보이지 않을 때

1. `.github/agents/*.agent.md`의 `tools` 목록에 `'azure'` 대신 와일드카드 **`'azure/*'`**가 지정되어 있는지 확인합니다(`'azure'`만 적으면 MCP 서버 하위 도구가 필터링되어 노출되지 않습니다).
2. VS Code 기본 Chat 세션은 `.vscode/mcp.json`(또는 공식 `Azure MCP Server` 확장)을 참조하며, `.agent.md`나 MCP 설정을 수정한 뒤에는 **새 채팅 세션**을 열어야 갱신된 도구 목록이 반영됩니다.

## 4. `az` 또는 `npx`가 없는 환경에서의 대체 진행 방법

사내 보안 정책이나 단말 제약으로 `az` CLI 또는 `npx`(Node.js)를 설치할 수 없는 경우에도 아래 대체 경로로 전체 핸즈온을 막힘없이 진행할 수 있습니다.

| 누락된 도구 | 기본 경로 | 대체 진행 경로 (설치 불필요) |
|---|---|---|
| **`npx` (Node.js) 없음** | `.vscode/mcp.json` + `npx skills add ...` | • **Azure MCP**: VS Code 공식 확장 `ms-azuretools.vscode-azure-mcp-server`(`.vscode/extensions.json` 추천)로 대체합니다.<br>• **스킬**: `skills.sh` 없이도 저장소에 포함된 `.github/skills/`(3종)와 `.github/agents/`(3종)만으로 전체 시나리오를 진행할 수 있습니다. |
| **`az` CLI 없음** | 로컬 터미널 `az login` · `az bicep build` · `apply_sre_agent.py` | • **CLI 실행이 필요할 때**: **Azure Portal Cloud Shell**(브라우저 기반 Bash/PowerShell, `az`와 `python3` 기본 내장)에서 저장소를 클론해 스크립트와 `az bicep build`를 실행합니다.<br>• **로컬 VS Code만으로 진행할 때**: Azure MCP 확장으로 구독·Log Analytics를 조회하고, SRE Agent 구성 반영은 **SRE Agent 포털 UI(`https://sre.azure.com`)**에서 직접 적용합니다. |
| **`python3` 명령 미인식 (Windows)** | `python3 sre-agent/scripts/...` | Windows PowerShell에서는 `python` 또는 `py` 명령을 사용합니다(예: `python sre-agent/scripts/apply_sre_agent.py --dry-run`). |

## 5. 권한(RBAC) 사전 점검 및 오류 대응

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

## 6. 계층별 스킬·에이전트 역할 구분

| 계층 | 위치 | 실행 주체 | 역할 |
|---|---|---|---|
| **공식 외부 스킬 (`skills.sh`)** | 설치된 로컬 스킬 경로 | VS Code GitHub Copilot | Azure Monitor·KQL·진단 표준 패턴 제공 (`npx` 미설치 시 생략 가능) |
| **대화형 핸즈온 스킬·에이전트** | `.github/skills/`, `.github/agents/` | VS Code GitHub Copilot | 운영 환경 탐색, 알람 변환, KQL 최적화, SRE Agent 구성 반영 코칭 |
| **SRE Agent 런타임 구성** | `sre-agent/` (`apply_sre_agent.py`로 반영) | Azure SRE Agent (`sre.azure.com`) | 경보 발화 시 자동 RCA, 주간 Slow Query 리포트, 월간 Scale 권고 실행 |
