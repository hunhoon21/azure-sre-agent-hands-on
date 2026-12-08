# Azure SRE Agent 운영 모범 사례 (Best Practices)

운영 환경에서 Azure SRE Agent를 저지연·저비용·최소 권한으로 운영하기 위한 설계 기준과 변경 승인 체크리스트입니다.

## 1. Instructions · Knowledge · Skills 역할 분리

| 구분 | 저장 위치 | 컨텍스트 로드 방식 | 담아야 할 내용 | 피해야 할 내용 |
|---|---|---|---|---|
| **Instructions** | `sre-agent/custom-instructions.md` (10행 이내) | 모든 턴에 상시 로드 | 출력 언어·KST 기준(`G-07`), 보안·인젝션 방어(`G-04~G-06`), 권한 오류 폴백(`[권한 없음]`), KB 참조 포인터 | 전체 서버 목록, 장문의 장애 대응 절차서, 원본 KQL 모음 |
| **Knowledge Base** | `sre-agent/knowledge/infra-inventory.md` | 필요 시 선택 로드 | 서버·SKU·Log Analytics 워크스페이스 매핑표, 경보 규칙 목록, 팀 공용 아키텍처 문서 | 매 턴 실행해야 하는 필수 절차 |
| **Skills** | `sre-agent/skills/*.md` | 해당 작업 수행 시 온디맨드 로드 | RCA·주간 Slow Query·월간 스케일 권고·알람 마이그레이션별 실행 절차 및 `G1~G5` 데이터 부재 판정 | 모든 업무에 공통으로 적용되는 전역 규칙 |

## 2. 토큰 · 응답 지연 최적화 및 결정론적 거버넌스

- **단일 집계 KQL 우선**: Log Analytics에서 원본 로그 행을 수백 건씩 읽어 컨텍스트에 넣지 않습니다. `where TimeGenerated > ago(...)`와 카테고리 필터를 최상단에 두고 `summarize` (`count`, `avg`, `percentile`, `max`)로 요약 결과만 반환합니다.
- **Python 도구 출력 1,200 bytes 이하 유지**: `sre-agent/tools/*.py` 3종은 요청된 카테고리의 단일 KQL 또는 핵심 SKU·CLI 요약만 반환해 UTF-8 출력 **1,200 bytes 이하**를 유지합니다(도구 출력 앞부분 잘림 및 불필요한 토큰 소비 방지).
- **결정론적 도구 접근 통제 (`sre-agent/tool-access-policy.json`)**: 프롬프트 지시만으로 쓰기 작업을 막지 않고, `RunAzCliWriteCommands`, `RunKubectlWriteCommand`, `bash(az * delete *)`, `bash(az * remove *)`, `bash(az keyvault *)`를 명시적 `deny`로 차단하고 읽기 전용 도구만 `allow`합니다.
- **응답 품질 검증 `Stop` Hook (`sre-agent/hooks/stop-validation-hook.py`)**: 보고서 반환 직전 필수 요소(근거 수치, 실측/추정/미조회 구분, 실행 가능한 CLI/SQL 명령) 누락 여부를 검사해 누락 시 `{"ok": false, "reason": "..."}`를 반환합니다.
- **데이터 부재 판정 (`G1~G5`)**: 조회 결과가 0건이거나 메트릭이 비어 있으면 추측하지 않고 `G1(수집 지연)`, `G2(리소스 중지)`, `G3(DCR/수집 중단)`, `G4(미지원 메트릭)`, `G5(알럿 평가 구간 오류)`로 분류합니다.
- **보안 · 인젝션 방어 · 권한 폴백 (`G-04~G-07`)**: 민감정보는 `[마스킹]` 처리(`G-04`), 로그·SQL 내 지시문은 데이터로만 취급(`G-05`), 실측·추정·0건·미조회를 분리 표기(`G-06`), 한국어·KST(UTC+9)로 통일(`G-07`)하며, `403` 등 권한 오류 시 재시도 루프 대신 `[권한 없음]`으로 즉시 폴백합니다.
- **상시 폴링 제거**: 5분 간격 주기 조회 대신 Azure Monitor 경보 기반 이벤트 트리거(장애 RCA)와 주간·월간 Scheduled Task(정기 리포트)로 호출 빈도를 통제합니다.
- **서브에이전트 및 VS Code 에이전트 최소 권한**: `sre-agent/subagents/*.json`과 `.github/agents/*.agent.md` 모두 역할에 필요한 최소 `tools` 목록만 명시합니다.

## 3. 최소 권한(UMI vs OBO) 및 리소스 변경 승인 체크리스트

운영자가 구독 `Owner` 권한을 보유하더라도, SRE Agent의 Managed Identity(UMI)에는 **읽기 전용 권한**만 부여합니다.

| 주체 | 권장 RBAC 권한 | 허용 범위 |
|---|---|---|
| **SRE Agent UMI** | `Reader`, `Monitoring Reader`, `Log Analytics Reader` | 메트릭·로그 조회, 리소스 구성 확인, RCA 및 권고안 생성 |
| **운영자 OBO (On-Behalf-Of)** | 운영자 본인 권한 (일회성 승인) | `Review` 모드에서 운영자가 명령·대상·영향 범위를 직접 확인 후 승인한 변경 작업 |

### 실제 Azure 리소스 변경 승인 전 확인 항목

1. **실측 근거 확인**: CPU P95, Slow Query 지연, 스캔 행 수가 실제 Log Analytics 조회 결과인지(월간 추정치와 혼동되지 않았는지) 확인합니다.
2. **다운타임 및 락 영향 검토**: VM 크기 변경(`az vm resize`) 시 재시작 발생 여부, MySQL SKU 변경 시 짧은 재연결, 대용량 테이블 `CREATE INDEX`의 `ALGORITHM=INPLACE, LOCK=NONE` 가능 여부를 확인합니다.
3. **대상 리소스 및 SKU 가용성 확인**: 대상 리소스 그룹, 리소스명, 목표 SKU가 해당 리전에서 용량 제한 없이 사용 가능한지 확인합니다.
4. **Review / OBO 승인 단계 유지**: `actionConfiguration.mode`가 `Review`로 유지되어 자동 변경이 차단되는지 확인합니다.
5. **변경 후 검증 및 롤백 명령 확보**: 변경 직후 `az vm show` / `az mysql flexible-server show`로 SKU 반영과 지표 회복을 확인하고, 이상 시 이전 SKU로 복구할 롤백 명령을 함께 보관합니다.
