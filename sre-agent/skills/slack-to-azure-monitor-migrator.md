---
name: slack-to-azure-monitor-migrator
description: Converts legacy Slack/Grafana alerts to Azure Monitor Alerts + SRE Agent Action Group.
---
# Slack/Grafana Alert -> Azure Monitor Alert Migration Playbook

1. Collect legacy rule parameters (metric name, threshold, window, severity, target resource type).
2. Invoke `convert-alert-to-azure-monitor` to produce a valid Azure Monitor Bicep resource and migration checklist.
3. Verify whether telemetry exists for the target metric; if missing, classify with **G1–G5** (G1 수집 지연, G2 리소스 중지, G3 수집 중단, G4 미지원 메트릭, G5 평가 구간 오류).
4. Explain how Native Incident Platform or Action Group Common Alert Schema eliminates 5-minute polling token waste by invoking SRE Agent on-demand only when an alert fires.
