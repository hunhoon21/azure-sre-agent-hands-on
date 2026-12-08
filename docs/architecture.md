# 아키텍처 개요

Azure SRE Agent 핸즈온 저장소는 **개발자·운영자 워크스테이션(VS Code Copilot + Azure MCP)**, **Azure 관측성 계층(Azure Monitor + Log Analytics)**, **Azure SRE Agent 런타임**의 세 계층으로 구성됩니다.

![Azure SRE Agent 운영 아키텍처](images/architecture.svg)

## 1. 계층별 역할

### 영역 1: VS Code Copilot Agent + Azure MCP (`.vscode/`, `.github/`)

- `.vscode/mcp.json`의 `@azure/mcp@latest` 서버와 `skills.sh` 공식 Azure 관측성 스킬(`azure-observability`, `azure-kusto`, `azure-diagnostics`)을 통해 구독 내 리소스와 Log Analytics Workspace를 직접 조회합니다.
- `.github/skills/`(대화형 가이드, 알람 마이그레이션, SRE Agent 구성 업데이트)와 단일 코치 에이전트(`.github/agents/sre-hands-on-coach.agent.md`)가 단계별 스킬을 전환하며 운영 환경에 맞는 KQL·Bicep·Instruction을 대화형으로 설계합니다.
- 반면 실제 운영 런타임의 **역할별 전문 에이전트 분리**는 영역 2(`sre-agent/subagents/`)의 Azure SRE Agent Subagent 3종으로 구성해 도구·스킬 경계를 명확히 대비합니다.

### 영역 2: Azure SRE Agent 운영 구성 (`sre-agent/`)

- **전역 지침 & 지식 분리**: `sre-agent/custom-instructions.md`(10행 이내)는 보안·출력·권한 폴백 규칙만 담고, 서버·DB·워크스페이스 매핑은 `sre-agent/knowledge/infra-inventory.md`로 분리합니다.
- **커스텀 Python 도구 (`sre-agent/tools/`)**: `query-log-analytics.py`, `analyze-server-scaling.py`, `convert-alert-to-azure-monitor.py` 3종은 모두 UTF-8 출력 **1,200 bytes 이하**를 유지해 컨텍스트 비대화와 응답 지연을 방지합니다.
- **도메인 스킬 & 서브에이전트**: Alert RCA(`alert_rca_responder`), 주간 슬로우 쿼리 분석(`kql_slowquery_analyst`), 월간 스케일 권고(`capacity_scale_advisor`)가 각자 필요한 최소 도구만 바인딩해 동작합니다.
- **결정론적 거버넌스**: `sre-agent/tool-access-policy.json`이 쓰기·삭제·Key Vault 명령을 명시적 `deny`로 차단하고, `sre-agent/hooks/stop-validation-hook.py`가 응답 반환 전 근거 수치·실측/추정 구분·CLI/SQL 명령 포함 여부를 검증합니다.
- **이벤트·스케줄 자동화 (`sre-agent/automations/`)**: 상시 폴링 대신 Azure Monitor 경보 발화 시 HTTP Trigger(또는 Native Incident Platform)로 즉시 RCA를 실행하고, 주간·월간 리포트는 Scheduled Task로 분리합니다.

### 영역 3: 선택적 데모 랩 (`demo-lab/`)

- 기존 Azure 환경이 없거나 사전 검증용 환경을 새로 구성해야 할 때만 사용하는 독립 Bicep 및 부하 생성 영역입니다.
- `rg-sre-ops-lab`에 고부하 VM(`vm-app-peak-01`), 유휴 VM(`vm-batch-idle-01`), MySQL Flexible Server(`mysql-ops-*`), Log Analytics(`law-ops-*`), SRE Agent(`sre-ops-*`), 경보 3종을 일괄 배포합니다.

## 2. 경보 연동 경로: Native Incident Platform vs Webhook 브릿지

| 항목 | Native Azure Monitor Incident Platform | Action Group Webhook + Logic Apps / Functions 브릿지 |
|---|---|---|
| **인증 처리** | Azure 플랫폼 내부 연동 (별도 토큰 발급 불필요) | 브릿지 Managed Identity가 `https://azuresre.dev` 대상 ARM Bearer 토큰 발급 후 HTTP Trigger 호출 |
| **적합한 환경** | Azure Monitor 경보를 표준으로 통합 운영할 때 | 기존 Slack/Grafana/ITSM 페이로드 가공이나 멀티 채널 팬아웃이 필요할 때 |
| **권장 선택** | **프로덕션 기본 권장** | 커스텀 변환·외부 채널 동시 전송이 필요할 때 |
