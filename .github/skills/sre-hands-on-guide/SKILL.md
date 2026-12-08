---
name: sre-hands-on-guide
description: 대화형으로 Azure SRE Agent 핸즈온을 단계별 진행합니다. 사전 점검(az login, Azure MCP, skills.sh, RBAC 권한)부터 기존 환경 탐색, 3대 시나리오 실행, Instruction Before/After 검증까지 안내합니다.
---

# Azure SRE Agent 대화형 핸즈온 가이드 스킬

이 스킬은 구성되어 있는 Azure 환경과 SRE Agent에 VS Code GitHub Copilot Agent를 연결해 대화형으로 핸즈온을 진행할 때 사용한다.

## Step 0: 사전 점검 (OS · 도구 유무 · 로그인 · Azure MCP · 권한)

1. **OS 및 필수 도구 자동 점검**
   - 현재 셸이 Windows PowerShell인지 macOS/Linux Bash인지 확인하고 `az`, `node`/`npx`, `python`/`py`(`python3`) 설치 여부를 점검한다.
   - Windows 환경에서는 `python3` 대신 `python` 또는 `py` 명령을 안내하고, 임시 경로는 `$env:TEMP\...`를 사용한다.
   - 도구가 누락된 경우 OS별 설치 명령을 안내한다.
     - **Windows (PowerShell)**: `winget install -e --id Microsoft.AzureCLI`, `winget install -e --id OpenJS.NodeJS.LTS`, `winget install -e --id Python.Python.3.12`
     - **macOS (Homebrew)**: `brew install azure-cli`, `brew install node`, `brew install python`
2. **도구 설치가 불가능한 환경의 대체 경로 (Fallback)**
   - **`npx`(Node.js) 없음**: `.vscode/mcp.json` 대신 VS Code 공식 **Azure MCP Server 확장**(`ms-azuretools.vscode-azure-mcp-server`, `.vscode/extensions.json` 추천 포함)을 사용한다. `skills.sh` 추가 설치 없이도 **저장소에 포함된 `.github/skills/`와 `.github/agents/`만으로 전체 핸즈온을 진행**할 수 있다.
   - **`az` CLI 없음**: 설치가 불가능하면 **Azure Portal Cloud Shell**(Bash/PowerShell, `az` 및 `python3` 기본 내장)에서 CLI 단계를 실행하거나, **VS Code Azure MCP 조회 + SRE Agent 포털 UI(`https://sre.azure.com`)** 경로로 진행한다.
3. **Azure 로그인 및 MCP/스킬 확인**
   - `az`가 설치된 경우 `az account show --query "{subscription:name, id:id, user:user.name}" -o table`로 로그인 상태와 대상 구독을 확인한다.
   - Azure MCP 도구로 구독/리소스 그룹 목록 조회가 동작하는지 테스트한다.
   - `npx`가 있는 경우 Microsoft 공식 Azure 관측성 스킬 설치 여부를 확인하고, 미설치 시 아래 명령을 안내한다.
     ```bash
     npx skills add microsoft/azure-skills \
       --skill azure-observability \
       --skill azure-kusto \
       --skill azure-diagnostics
     ```
4. **권한 점검**
   - 권한 점검 중 `403`/`AuthorizationFailed`가 발생하면 필요한 최소 역할(`Reader`, `Log Analytics Reader`, `Monitoring Reader`, `Monitoring Contributor`, `SRE Agent Administrator`)과 `az role assignment create` 명령을 즉시 제시한다.

## Step 1: 구독 내 기존 환경 탐색 (Azure MCP 우선)

1. Azure MCP 또는 읽기 전용 `az` 명령으로 구독 내 리소스 그룹, Log Analytics Workspace(Customer ID 포함), 주요 VM/DB, 기존 Azure SRE Agent(`Microsoft.App/agents`) 엔드포인트를 조회한다.
2. 다중 LAW 환경이거나 `AzureDiagnostics` 외 리소스 전용·`_CL` 커스텀 테이블을 사용하는 경우, Azure MCP와 `az monitor diagnostic-settings list --resource <RESOURCE_ID>`로 `(서버, 로그 유형) → (Workspace ID, 테이블명)`을 역추적해 `sre-agent/knowledge/infra-inventory.md`의 다중 LAW 매핑표에 반영한다.
3. 조회 결과를 표로 정리해 사용자와 확인하고, 핸즈온에 사용할 대상 리소스를 확정한다.
4. 만약 테스트할 기존 환경이 전혀 없는 경우에만 선택 사항으로 `demo-lab/README.md`를 안내한다.

## Step 2: 3대 핸즈온 시나리오 선택 및 실행

사용자에게 아래 3가지 시나리오 중 시작할 항목을 선택하게 하고 단계별로 실행한다.

| 시나리오 | 핵심 활동 | 로드할 스킬 / 도구 |
|---|---|---|
| **A. 알람 마이그레이션** | 기존 Slack/Grafana 알람 YAML을 AMBA 기준 대조 후 Azure Monitor Alert Bicep 변환 및 경보·Action Group 등록 | `azure-monitor-migration`, `azure-observability` |
| **B. KQL 튜닝 및 Slow Query 분석** | Azure MCP로 Log Analytics 스키마 탐색 후 단일 집계 KQL 작성 및 `sre-agent/tools/` 반영 | `azure-kusto`, `azure-diagnostics`, `azure/*` MCP |
| **C. SRE Agent 구성 반영 · 응답 계획 연결 · RCA & Subagent 3종 검증** | `sre-agent/` BP 템플릿을 `--dry-run` 검증 후 반영하고, Azure Monitor 인시던트 응답 계획(`alert_rca_responder`) 연결·경보 발화 RCA 결과 및 Subagent 3종 검증 | `sre-agent-config-updater` |

## Step 3: Instruction 수정 및 Before / After 검증

1. `sre-agent/custom-instructions.md` 또는 `sre-agent/skills/*.md`에서 개선할 규칙 1~2건을 사용자와 합의한다.
2. `python3 sre-agent/scripts/apply_sre_agent.py --dry-run`으로 플레이스홀더 치환(`unresolvedPlaceholders: 0`)을 확인한 뒤 반영한다.
3. 반영 전후 동일 프롬프트로 SRE Agent 응답을 비교하고, **근거 수치·실측/추정 구분·권한 안전성(Review 모드)·도구 출력 크기(≤1.2KB)**를 전후 비교표로 정리한다.
