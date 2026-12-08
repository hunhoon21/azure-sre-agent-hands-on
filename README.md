# Azure SRE Agent Hands-On 가이드

VS Code GitHub Copilot Agent, 공식 Azure MCP Server, Microsoft 공식 Azure 스킬(`skills.sh`)을 참고해 **구성되어 있는 Azure 환경과 Azure SRE Agent에 바로 붙여보는 대화형 핸즈온 저장소**입니다.

구독 내 Log Analytics Workspace·SRE Agent를 탐색하고, 알람 마이그레이션·KQL 튜닝·SRE Agent 운영 구성(Instructions, Knowledge, Skills, Subagents, Tool Access Policy, Stop Hook) 반영까지 단계별로 실습합니다.

## 1. 저장소 3개 영역 구조

| 영역 | 경로 | 활용 대상 | 역할 |
|---|---|---|---|
| **영역 1. 대화형 핸즈온** | `.vscode/`, `.github/` | 운영팀 · 실습 참여자 | VS Code Copilot Agent + Azure MCP(`.vscode/mcp.json` 또는 공식 추천 확장 `.vscode/extensions.json`) + 대화형 스킬 3종 + 커스텀 에이전트 3종으로 사전 점검, 환경 탐색, 알람 변환, SRE Agent 구성 업데이트를 진행합니다 |
| **영역 2. SRE Agent 운영 구성** | `sre-agent/` | Azure SRE Agent | 모범 사례가 반영된 중립 템플릿(`custom-instructions.md`, `knowledge/`, `tools/`, `skills/`, `subagents/`, `automations/`, `tool-access-policy.json`, `hooks/`) 및 기존 SRE Agent 반영 스크립트(`apply_sre_agent.py`)입니다 |
| **영역 3. 샘플 데모 랩 (선택)** | `demo-lab/` | 데모 · 사전 검증 | 테스트할 기존 환경이 없을 때만 바닥부터 VM·MySQL·Log Analytics·SRE Agent를 배포하고 부하 생성·E2E 검증을 수행하는 선택 영역입니다 |

![Azure SRE Agent 운영 아키텍처](docs/images/architecture.svg)

## 2. 5분 시작 흐름 (기존 Azure 환경 기준)

Windows(PowerShell)와 macOS/Linux(Bash) 모두에서 동일하게 진행할 수 있습니다. `az` CLI나 `npx`(Node.js)가 설치되어 있지 않아도 VS Code 공식 **Azure MCP Server 확장**(`.vscode/extensions.json` 추천)과 저장소 내장 `.github/skills/` · `.github/agents/`만으로 전체 핸즈온을 진행할 수 있습니다.

1. **저장소 Fork 및 클론**
   ```bash
   git clone <YOUR_FORK_URL>
   cd azure-sre-agent-hands-on
   ```
2. **Azure 로그인 및 공식 Azure 관측성 스킬(`skills.sh`) 설치**
   - **macOS / Linux (Bash)**
     ```bash
     az login
     az account set --subscription "<SUBSCRIPTION_ID>"

     npx skills add microsoft/azure-skills \
       --skill azure-observability \
       --skill azure-kusto \
       --skill azure-diagnostics
     ```
   - **Windows (PowerShell)**
     ```powershell
     az login
     az account set --subscription "<SUBSCRIPTION_ID>"

     npx skills add microsoft/azure-skills `
       --skill azure-observability `
       --skill azure-kusto `
       --skill azure-diagnostics
     ```
   - `npx`가 없는 환경에서는 `skills.sh` 설치를 건너뛰고 저장소에 포함된 `.github/skills/`와 `.github/agents/`로 바로 진행하시면 됩니다.
3. **VS Code에서 폴더 열기 및 Azure MCP 활성화**
   - `npx`가 설치된 환경은 `.vscode/mcp.json`의 `@azure/mcp@latest` 서버 시작을 허용합니다.
   - `npx`가 없는 환경은 `.vscode/extensions.json`의 추천 확장인 **Azure MCP Server**(`ms-azuretools.vscode-azure-mcp-server`)를 설치해 바로 연결합니다.
4. **Copilot Chat에서 대화형 핸즈온 시작**
   - 에이전트 선택창에서 `sre-hands-on-coach`(전체 진행), `monitor-migrator`(알람 변환), `kql-tuning-partner`(KQL 최적화) 중 하나를 선택합니다.
   - 첫 프롬프트 예시: `"sre-hands-on-guide 스킬에 따라 내 구독의 Log Analytics와 기존 SRE Agent를 점검하고 핸즈온을 시작해줘."`

상세 설정 및 도구 미설치 환경 대체 경로는 [공식 스킬 및 Azure MCP 설정 가이드](docs/skills-and-mcp-setup.md), 시나리오별 진행 절차는 [대화형 핸즈온 워크숍 가이드](docs/hands-on-workshop.md)를 참고하시기 바랍니다.

## 3. 적용된 Azure SRE Agent 모범 사례 (Best Practices)

| 항목 | 적용 위치 | 핵심 기준 |
|---|---|---|
| **Instructions · Knowledge · Skills 분리** | `sre-agent/custom-instructions.md` (10행 이내), `sre-agent/knowledge/infra-inventory.md`, `sre-agent/skills/*.md` | 상시 로드되는 Instruction을 최소화하고, 인프라 매핑은 Knowledge, 절차는 Skill로 분리합니다 |
| **단일 집계 KQL 및 도구 출력 ≤ 1.2KB** | `sre-agent/tools/*.py` (3종) | 원본 로그 전량 조회를 금지하고, Python 도구 UTF-8 반환 크기를 1,200 bytes 이하로 유지합니다 |
| **결정론적 도구 접근 통제** | `sre-agent/tool-access-policy.json` | 읽기 전용 도구만 `allow`, 쓰기·삭제·Key Vault 접근(`az * delete *`, `az keyvault *` 등)은 명시적 `deny`로 제한합니다 |
| **응답 품질 검증 `Stop` Hook** | `sre-agent/hooks/stop-validation-hook.py` | 근거 수치, 실측/추정/미조회 구분, 실행 가능한 CLI/SQL 명령 누락 시 반환을 차단합니다 |
| **데이터 부재 판정(`G1~G5`) 및 보안(`G-04~G-07`)** | `sre-agent/custom-instructions.md`, `sre-agent/skills/*.md` | 0건 조회 시 추측 대신 `G1~G5` 분류, 민감정보 `[마스킹]`, 프롬프트 인젝션 방어, KST 통일, `403` 시 `[권한 없음]` 즉시 폴백을 적용합니다 |
| **최소 권한(UMI vs OBO) 및 Review 모드** | `sre-agent/tool-access-policy.json`, `sre-agent/scripts/apply_sre_agent.py` | UMI는 읽기 전용을 유지하고, 리소스 변경은 운영자 Review/OBO 승인 대상으로 분리합니다 |

상세 기준은 [운영 모범 사례](docs/best-practices.md)와 [아키텍처 문서](docs/architecture.md)에서 확인할 수 있습니다.

## 4. 핸즈온 권한(RBAC) 체크리스트

핸즈온 진행 중 가장 자주 발생하는 오류는 `403 Forbidden` / `AuthorizationFailed`입니다. 아래 최소 권한을 사전에 확인해 두시면 원활하게 진행할 수 있으며, Copilot Agent도 권한 오류를 감지하면 해당 역할의 `az role assignment create` 명령을 즉시 안내합니다.

| 대상 주체 | 필요한 최소 RBAC 역할 | 범위(Scope) | 확인 용도 |
|---|---|---|---|
| **실습 참여자 (사용자 계정)** | `Reader` | 구독 또는 대상 리소스 그룹 | Azure MCP로 리소스·VM·DB 목록 조회 |
| **실습 참여자 (사용자 계정)** | `Log Analytics Reader` | 대상 Log Analytics Workspace | KQL 스키마 탐색 및 Slow Query/Perf 조회 |
| **실습 참여자 (사용자 계정)** | `Monitoring Reader` | 대상 리소스 그룹 | Azure Monitor 메트릭·기존 경보 규칙 조회 |
| **실습 참여자 (사용자 계정)** | `Monitoring Contributor` | 대상 리소스 그룹 | 변환된 Azure Monitor Alert Bicep 배포 (선택) |
| **실습 참여자 (사용자 계정)** | `SRE Agent Administrator` | 기존 Azure SRE Agent 리소스 | `apply_sre_agent.py`로 Tools/Skills/Instructions 반영 |
| **Azure SRE Agent UMI** | `Reader`, `Monitoring Reader`, `Log Analytics Reader` | 대상 리소스 그룹 | 런타임 읽기 전용 관측 및 RCA 수행 (변경 권한 미부여) |

## 5. 문서 목록

- [아키텍처 개요](docs/architecture.md)
- [공식 스킬(`skills.sh`) 및 Azure MCP 설정 가이드](docs/skills-and-mcp-setup.md)
- [대화형 핸즈온 워크숍 가이드](docs/hands-on-workshop.md)
- [Azure SRE Agent 운영 모범 사례](docs/best-practices.md)
- [선택: 샘플 데모 랩 가이드](demo-lab/README.md)
