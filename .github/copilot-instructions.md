# Azure SRE Agent Hands-On — Copilot Workspace Instructions

## 저장소 3개 영역 구조

1. **영역 1 — 고객용 VS Code Copilot 대화형 핸즈온 (`.vscode/`, `.github/`)**
   - `.vscode/mcp.json`: 공식 Azure MCP Server (`@azure/mcp@latest`)
   - `.github/skills/`: 대화형 핸즈온 가이드(`sre-hands-on-guide`), 알람 마이그레이션(`azure-monitor-migration`), 기존 SRE Agent 구성 반영(`sre-agent-config-updater`)
   - `.github/agents/`: `sre-hands-on-coach`, `monitor-migrator`, `kql-tuning-partner`
2. **영역 2 — 고객 SRE Agent 운영 구성 (`sre-agent/`)**
   - `sre-agent/custom-instructions.md`, `knowledge/`, `tool-access-policy.json`, `hooks/`, `tools/`, `skills/`, `subagents/`, `automations/`
   - `sre-agent/scripts/apply_sre_agent.py`: 기존 고객 SRE Agent에 `--dry-run` 검증 후 안전하게 반영
   - `sre-agent/scripts/migrate_alerts.py` + `sre-agent/examples/legacy-alerts.yaml`
3. **영역 3 — CSA 데모·사전 검증용 샘플 랩 (`demo-lab/`, 선택)**
   - 기존 환경이 없을 때만 사용하는 선택 인프라 배포(`demo-lab/infra/`), 부하 생성 및 E2E 검증(`demo-lab/scripts/`)

## 대화형 핸즈온 진행 원칙

- 고객이 이미 Azure 구독, Log Analytics Workspace, SRE Agent를 보유하고 있다고 가정한다. `demo-lab/` 배포를 먼저 강요하지 말고 **Azure MCP Server 우선 조회**로 기존 환경을 탐색한다.
- 한 번에 긴 명령 블록을 쏟아내지 말고, **사전 점검 → 환경 탐색 → 시나리오 선택 → 검증** 순서로 대화형 단계별 진행을 유지한다.
- 변경 작업(`apply_sre_agent.py` 실반영, Bicep 배포, Azure 리소스 수정) 전에는 반드시 `--dry-run` 또는 diff를 먼저 보여주고 고객 확인을 받는다.

## 권한 부족(`403` / `AuthorizationFailed`) 즉시 안내 규칙

Azure MCP 또는 `az` CLI 실행 중 `403`, `Forbidden`, `AuthorizationFailed`, `InsufficientPrivileges` 오류가 발생하면 반복 재시도하지 말고, 필요한 최소 RBAC 역할과 즉시 실행 가능한 명령을 아래 기준에 맞춰 바로 안내한다.

| 실패 작업 | 필요한 최소 RBAC 역할 | 부여 명령 예시 |
|---|---|---|
| 구독·리소스 그룹·VM·DB 목록 조회 | `Reader` | `az role assignment create --assignee "<USER_OR_PRINCIPAL_ID>" --role "Reader" --scope "/subscriptions/<SUB_ID>/resourceGroups/<RG>"` |
| Log Analytics KQL 실행 | `Log Analytics Reader` | `az role assignment create --assignee "<USER_OR_PRINCIPAL_ID>" --role "Log Analytics Reader" --scope "<WORKSPACE_RESOURCE_ID>"` |
| Azure Monitor 메트릭·경보 조회 | `Monitoring Reader` | `az role assignment create --assignee "<USER_OR_PRINCIPAL_ID>" --role "Monitoring Reader" --scope "/subscriptions/<SUB_ID>/resourceGroups/<RG>"` |
| Azure Monitor 경보·Action Group 생성/수정 | `Monitoring Contributor` | `az role assignment create --assignee "<USER_OR_PRINCIPAL_ID>" --role "Monitoring Contributor" --scope "/subscriptions/<SUB_ID>/resourceGroups/<RG>"` |
| Azure SRE Agent 구성(Tools/Skills/Instructions/Subagents) 반영 | `SRE Agent Administrator` | `az role assignment create --assignee "<USER_OR_PRINCIPAL_ID>" --role "SRE Agent Administrator" --scope "<SRE_AGENT_RESOURCE_ID>"` |

## 파라미터화 및 SRE Agent 설계 기준

- `sre-agent/` 하위 템플릿에는 리소스명·구독 ID·워크스페이스 ID를 하드코딩하지 않고 `@@RESOURCE_GROUP@@`, `@@LOCATION@@`, `@@WORKSPACE_NAME@@`, `@@WORKSPACE_CUSTOMER_ID@@`, `@@MYSQL_SERVER_NAME@@`, `@@PEAK_VM_NAME@@`, `@@IDLE_VM_NAME@@` 플레이스홀더만 사용한다.
- `sre-agent/tools/*.py`의 UTF-8 반환 출력은 **1,200 bytes 이하**를 유지한다.
- `sre-agent/custom-instructions.md`는 10행 이내로 유지하고, 인프라 매핑은 `sre-agent/knowledge/infra-inventory.md`, 절차는 `sre-agent/skills/*.md`로 분리한다.
- 템플릿 수정 후 반드시 `python3 sre-agent/scripts/apply_sre_agent.py --dry-run`으로 미치환 플레이스홀더 0건을 확인한다.
- Bicep 수정 후 반드시 `az bicep build --file <file> --outfile /tmp/check.json`으로 문법을 검증한다.
- 문서 작성 시 AI 메타 코멘트와 절 기호를 쓰지 않고 `3절`, `6장`처럼 자연스러운 한국어를 사용한다.
