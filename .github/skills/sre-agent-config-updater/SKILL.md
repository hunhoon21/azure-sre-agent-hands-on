---
name: sre-agent-config-updater
description: 고객의 기존 Azure SRE Agent에 sre-agent/ 운영 구성(Instructions, Knowledge, Skills, Subagents, Automations, Tool Access Policy, Stop Hook)을 대화형으로 파라미터 채워 --dry-run 검증 후 안전하게 업데이트합니다.
---

# 기존 Azure SRE Agent 구성 업데이트 스킬

고객이 이미 보유한 Azure SRE Agent에 `sre-agent/`의 모범 사례 구성을 안전하게 반영할 때 사용한다.

## 1. 대상 파라미터 수집 (Azure MCP 우선 조회)

아래 8개 값을 Azure MCP 조회 또는 고객 입력으로 확정한다.
- `--sre-endpoint`: 기존 SRE Agent 엔드포인트 (`https://<name>.<region>.azuresre.ai`)
- `--resource-group`: 대상 리소스 그룹명
- `--location`: 리전 (예: `eastus2`, `koreacentral`)
- `--workspace-name`: Log Analytics Workspace 이름
- `--workspace-id`: Log Analytics Workspace Customer ID (GUID)
- `--mysql-server`: MySQL Flexible Server 이름 (또는 주요 DB 리소스명)
- `--peak-vm`: 고부하 앱/워커 VM 이름
- `--idle-vm`: 유휴/배치 VM 이름
- `--action-group`: (선택) Azure Monitor Action Group 이름

## 2. `--dry-run` 사전 검증 (필수)

실제 API 호출 전에 반드시 `--dry-run`을 실행해 `unresolvedPlaceholders: 0`, Python 도구 출력 크기(≤1,200B), `tool-access-policy.json` deny 규칙, `stop-validation-hook.py` 문법을 확인한다.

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

## 3. 고객 확인 후 실반영

1. `--dry-run` 결과(반영될 Tool 3종, Skill 4종, Subagent 3종, Automation 3종, Custom Instructions 행 수)를 고객에게 요약해 확인받는다.
2. 확인 후 `--dry-run` 플래그를 제거해 실행한다. (`.env` 파일에 값을 저장한 경우 인자 생략 가능)
3. 반영 중 `403`/`AuthorizationFailed`가 발생하면 `SRE Agent Administrator` 역할 부여 명령을 안내한다.
   ```bash
   az role assignment create \
     --assignee "<USER_OBJECT_ID>" \
     --role "SRE Agent Administrator" \
     --scope "<SRE_AGENT_RESOURCE_ID>"
   ```
4. 반영 후 SRE Agent 포털(`https://sre.azure.com`)에서 Tools · Skills · Subagents · Automations · Custom Instructions 적용 상태를 확인하고, `sre-agent/knowledge/infra-inventory.md`와 `sre-agent/tool-access-policy.json` 적용 체크리스트를 안내한다.
