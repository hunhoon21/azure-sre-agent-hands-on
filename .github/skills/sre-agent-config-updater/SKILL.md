---
name: sre-agent-config-updater
description: 기존 Azure SRE Agent에 sre-agent/ 운영 구성(Instructions, Knowledge, Skills, Subagents, Automations, Tool Access Policy, Stop Hook)을 대화형으로 파라미터 채워 --dry-run 검증 후 안전하게 업데이트합니다.
---

# 기존 Azure SRE Agent 구성 업데이트 스킬

구독 내 기존 Azure SRE Agent에 `sre-agent/`의 모범 사례 구성을 안전하게 반영할 때 사용한다.

## 1. 대상 파라미터 수집 (Azure MCP 우선 조회)

아래 8개 값을 Azure MCP 조회 또는 사용자 입력으로 확정한다.
- `--sre-endpoint`: 기존 SRE Agent 엔드포인트 (`https://<name>.<region>.azuresre.ai`)
- `--resource-group`: 대상 리소스 그룹명
- `--location`: 리전 (예: `eastus2`, `koreacentral`)
- `--workspace-name`: Log Analytics Workspace 이름
- `--workspace-id`: Log Analytics Workspace Customer ID (GUID)
- `--mysql-server`: MySQL Flexible Server 이름 (또는 주요 DB 리소스명)
- `--peak-vm`: 고부하 앱/워커 VM 이름
- `--idle-vm`: 유휴/배치 VM 이름
- `--action-group`: (선택) Azure Monitor Action Group 이름

## 2. `--dry-run` 사전 검증 및 비파괴 보호 옵션 (필수)

기존 운영 중인 SRE Agent를 덮어쓰지 않도록 기본값은 **비파괴 모드**(`--instructions-mode preserve`, 동일 이름 충돌 시 `SKIP`, 실행 전 `.sre-state/backup-<YYYYMMDD-HHMMSS>.json` 자동 백업, Action Group 기존 수신자 병합 유지)로 동작한다. 기존 구성과 완전히 격리하려면 `--name-prefix handson-`을 함께 사용한다.

실제 API 호출 전에 반드시 `--dry-run`을 실행해 `unresolvedPlaceholders: 0`, `instructionsMode`, `namePrefix`, `renderedKnowledgePath`(`.sre-state/infra-inventory.rendered.md`), Python 도구 출력 크기(≤1,200B), `tool-access-policy.json` deny 규칙, `stop-validation-hook.py` 문법을 확인한다.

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

- `--instructions-mode preserve`(기본값): 기존 지침이 있으면 건너뜀 / `append`: `<!-- sre-hands-on:start --> ... <!-- sre-hands-on:end -->` 블록만 추가·갱신 / `overwrite`: 전체 교체.
- `--overwrite-existing`: 동일 이름의 기존 Tool/Skill/Subagent를 명시적으로 갱신할 때만 사용한다.

## 3. 사용자 확인 후 실반영

1. `--dry-run` 결과(반영될 이름 목록, `instructionsMode`, `namePrefix`, `.sre-state/infra-inventory.rendered.md` 생성 경로)를 사용자에게 요약해 확인받는다.
2. 확인 후 `--dry-run` 플래그를 제거해 실행한다. (`.env` 또는 `demo-lab/outputs.json`이 있는 경우 인자 생략 가능)
3. 반영 중 `403`/`AuthorizationFailed`가 발생하면 `SRE Agent Administrator` 역할 부여 명령을 안내한다.
   ```bash
   az role assignment create \
     --assignee "<USER_OBJECT_ID>" \
     --role "SRE Agent Administrator" \
     --scope "<SRE_AGENT_RESOURCE_ID>"
   ```
4. 반영 후 백업 파일(`.sre-state/backup-*.json`) 저장과 SRE Agent 포털(`https://sre.azure.com`)의 Tools · Skills · Subagents · Automations · `컨텍스트 → 지식 원본`(`.sre-state/infra-inventory.rendered.md`) 적용 상태를 확인한다.
