---
name: azure-monitor-migration
description: 기존 Slack/Grafana/Prometheus 알람 규칙을 AMBA(Azure Monitor Baseline Alerts) 기준과 대조해 Azure Monitor Metric/Log/Prometheus Rule Group Bicep과 Native Incident Platform 또는 Logic Apps 브릿지 연동안으로 대화형 변환합니다.
---

# Azure Monitor 알람 마이그레이션 스킬

기존 외부 모니터링(Grafana, Prometheus, Slack Webhook) 알람 규칙을 Azure Monitor Alert와 Azure SRE Agent 연동 구조로 변환할 때 사용한다.

## 1. 입력 규칙 수집 및 실제 메트릭 검증

- 실제 운영 환경의 **Grafana `Export rules`(YAML/JSON), Prometheus/`vmalert` YAML, 또는 Slack 알람 텍스트**를 그대로 입력받거나, 샘플이 필요하면 `sre-agent/examples/legacy-alerts.yaml`을 사용한다.
- 각 규칙에서 대상 리소스 유형, 메트릭/쿼리, 임계치, 집계 방식, 평가 주기, 심각도, 런북 힌트를 추출한다.
- Azure MCP(`azure/*`)가 연결되어 있다면 Bicep 변환 전 대상 리소스의 실제 메트릭/로그 테이블 존재 여부와 최근 수치를 먼저 확인해 과민하거나 존재하지 않는 메트릭으로 경보를 만들지 않도록 검증한다.

## 2. AMBA(Azure Monitor Baseline Alerts) 기준 대조

- 대상 리소스(`Virtual Machines`, `MySQL Flexible Server`, `AKS / Managed Prometheus`)별 AMBA 권장 임계치·심각도·평가 주기와 비교한다.
- 심각도 매핑: `critical -> Sev 1`, `warning -> Sev 2`, `info -> Sev 3`.
- 과민한 알람(Alert Fatigue)이나 `ScheduledQueryRules`의 1분 평가 주기 제약을 점검해 `evaluationFrequency: 'PT5M'` 이상으로 조정한다.

## 3. 리소스 유형별 Bicep 생성 및 문법 검증

- 플랫폼 메트릭: `Microsoft.Insights/metricAlerts@2018-03-01`
- Log Analytics KQL 경보: `Microsoft.Insights/scheduledQueryRules@2023-12-01`
- Managed Prometheus 경보: `Microsoft.AlertsManagement/prometheusRuleGroups@2023-03-01`
- YAML 기반 일괄 변환 시 아래 명령을 실행하고 결과를 `az bicep build`로 검증한다 (`PyYAML` 미설치 시 `pip install -r requirements.txt`).
  - **macOS / Linux (Bash)**
    ```bash
    python3 sre-agent/scripts/migrate_alerts.py \
      --input sre-agent/examples/legacy-alerts.yaml \
      --output-bicep /tmp/migrated-alerts.bicep \
      --output-trigger /tmp/migrated-http-trigger.json
    az bicep build --file /tmp/migrated-alerts.bicep --outfile /tmp/migrated-alerts.json
    ```
  - **Windows (PowerShell)**
    ```powershell
    python sre-agent/scripts/migrate_alerts.py `
      --input sre-agent/examples/legacy-alerts.yaml `
      --output-bicep "$env:TEMP\migrated-alerts.bicep" `
      --output-trigger "$env:TEMP\migrated-http-trigger.json"
    az bicep build --file "$env:TEMP\migrated-alerts.bicep" --outfile "$env:TEMP\migrated-alerts.json"
    ```

## 4. SRE Agent 연동 방식 결정 (Step 3 반영 후 연결)

Step 1에서는 Azure Monitor 경보 규칙과 Action Group 등록까지 완료한다. 실제 SRE Agent 연동은 `apply_sre_agent.py`로 `alert_rca_responder`가 반영된 뒤(Step 3) 아래 두 방식 중 하나를 선택해 연결한다.

- **Native Azure Monitor Incident Platform (프로덕션 기본 권장)**: 별도 토큰 브릿지 없이 Azure Monitor 경보에서 SRE Agent 인시던트 응답 계획을 직접 호출한다.
  1. `https://sre.azure.com` → 좌측 `인시던트(Incidents)` → `Connect an incident platform → Azure Monitor` 연결.
  2. `Triggers & response plans` → 새 응답 계획 생성(`Severity = Sev 1, Sev 2` 또는 제목 패턴, 담당 Subagent `alert_rca_responder`, 자율성 모드 `Review`).
  3. **중복 조사 방지**: 최초 연결 시 자동 생성되는 기본 `quickstart_handler`는 비활성화·삭제하고, Native Incident Platform 사용 시 Action Group의 HTTP Trigger Webhook을 동시에 켜지 않는다.
  4. **발화 및 RCA 결과 검증**: 경보 발화(또는 테스트 트리거) 후 `https://sre.azure.com` 스레드에서 `alert_rca_responder` 응답의 **실측 근거 수치, 확정/추정 원인 구분, 즉시 실행 가능한 `az` CLI / `CREATE INDEX` SQL 권고, `Review` 모드 직접 변경 미실행**을 확인한다.
- **Action Group Webhook + Logic Apps / Functions 브릿지**: 커스텀 페이로드 가공이나 멀티 채널(Slack + SRE Agent) 팬아웃이 필요할 때 사용하며, 브릿지의 Managed Identity가 `https://azuresre.dev` 대상 ARM Bearer 토큰을 발급해 HTTP Trigger를 호출한다.
- 경보 생성/수정 시 `403` 오류가 발생하면 `Monitoring Contributor` 역할 부여 명령을 즉시 안내한다.
