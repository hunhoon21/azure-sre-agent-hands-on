---
name: sre-hands-on-guide
description: 고객과 대화형으로 Azure SRE Agent 핸즈온을 단계별 진행합니다. 사전 점검(az login, Azure MCP, skills.sh, RBAC 권한)부터 기존 환경 탐색, 3대 시나리오 실행, Instruction Before/After 검증까지 안내합니다.
---

# Azure SRE Agent 대화형 핸즈온 가이드 스킬

이 스킬은 고객이 보유한 기존 Azure 환경과 SRE Agent에 VS Code GitHub Copilot Agent를 연결해 대화형으로 핸즈온을 진행할 때 사용한다.

## Step 0: 사전 점검 (로그인 · Azure MCP · 공식 스킬 · 권한)

1. `az account show --query "{subscription:name, id:id, user:user.name}" -o table`로 로그인 상태와 대상 구독을 확인한다.
2. `.vscode/mcp.json`의 `azure` MCP Server가 활성화돼 있는지 확인하고, Azure MCP 도구로 구독/리소스 그룹 목록 조회가 되는지 테스트한다.
3. Microsoft 공식 Azure 관측성 스킬 설치 여부를 확인하고, 미설치 시 아래 명령을 안내한다.
   ```bash
   npx skills add microsoft/azure-skills \
     --skill azure-observability \
     --skill azure-kusto \
     --skill azure-diagnostics
   ```
4. 권한 점검 중 `403`/`AuthorizationFailed`가 발생하면 필요한 최소 역할(`Reader`, `Log Analytics Reader`, `Monitoring Reader`, `Monitoring Contributor`, `SRE Agent Administrator`)과 `az role assignment create` 명령을 즉시 제시한다.

## Step 1: 고객 기존 환경 탐색 (Azure MCP 우선)

1. Azure MCP 또는 읽기 전용 `az` 명령으로 고객의 기존 리소스 그룹, Log Analytics Workspace(Customer ID 포함), 주요 VM/DB, 기존 Azure SRE Agent(`Microsoft.App/agents`) 엔드포인트를 조회한다.
2. 조회 결과를 표로 정리해 고객과 확인하고, 핸즈온에 사용할 대상 리소스를 확정한다.
3. 만약 테스트할 기존 환경이 전혀 없는 경우에만 선택 사항으로 `demo-lab/README.md`를 안내한다.

## Step 2: 3대 핸즈온 시나리오 선택 및 실행

고객에게 아래 3가지 시나리오 중 시작할 항목을 선택하게 하고 단계별로 실행한다.

| 시나리오 | 핵심 활동 | 연계 스킬 / 에이전트 |
|---|---|---|
| **A. 알람 마이그레이션** | 기존 Slack/Grafana 알람 YAML을 AMBA 기준 대조 후 Azure Monitor Bicep + SRE Agent 연동안으로 변환 | `azure-monitor-migration` / `monitor-migrator` |
| **B. KQL 튜닝 및 Slow Query 분석** | Azure MCP로 Log Analytics 스키마 탐색 후 단일 집계 KQL 작성 및 `sre-agent/tools/` 반영 | `kql-tuning-partner` |
| **C. SRE Agent 구성 반영 및 정책 점검** | `sre-agent/` BP 템플릿(Instructions, Knowledge, Skills, Subagents, Tool Policy, Stop Hook)을 `--dry-run` 검증 후 기존 SRE Agent에 반영 | `sre-agent-config-updater` |

## Step 3: Instruction 수정 및 Before / After 검증

1. `sre-agent/custom-instructions.md` 또는 `sre-agent/skills/*.md`에서 개선할 규칙 1~2건을 고객과 합의한다.
2. `python3 sre-agent/scripts/apply_sre_agent.py --dry-run`으로 플레이스홀더 치환(`unresolvedPlaceholders: 0`)을 확인한 뒤 반영한다.
3. 반영 전후 동일 프롬프트로 SRE Agent 응답을 비교하고, **근거 수치·실측/추정 구분·권한 안전성(Review 모드)·도구 출력 크기(≤1.2KB)**를 전후 비교표로 정리한다.
