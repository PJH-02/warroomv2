# S0 실행 결과

- 상태: **COMPLETE**
- 시작/종료: 2026-09-17 16:20~16:45 KST
- 코드 상태: 기준 commit `377f97acbada37e695731f53572f2a68d5dac888`; 애플리케이션 소스 변경 없음
- 작업 파일: S0 환경·source·60사례 catalog와 STATE/S0 진행 표시
- 다음 단계: S1만 시작 가능. S2는 S1 저장·시점 계약 뒤 시작

## 완료한 업무

- **S0-01:** branch/commit/dirty tree, AGENTS, Python 요구 버전, API/UI 진입점과 테스트 구조를 확인했다.
- **S0-02:** Python 3.12.2 interpreter와 pytest/ruff/mypy 경로를 고정했다. Node는 있지만 npm/local web dependencies는 없음을 확인했다. key는 값이 아닌 alias 존재만 확인했고 0개였다.
- **S0-03:** Python 전체 tests·lint·mypy, 관련 unit 표본, mirae donor tests, DART donor 수집, frontend 명령을 실제 시도하고 결과를 분류했다.
- **S0-04:** 세 donor의 이식 판단을 재확인했다. 기존 개발 계획 §7을 뒤집는 새 근거는 없었고 아래 구체 위험을 S1~S5에 넘겼다.
- **S0-05:** source를 첫 종단 필수/S4 확장 필수/선택/제외로 분류하고 key·시점·단위·revision·권리·live 상태를 기록했다.
- **S0-06:** BLS 공식 발표와 FRED yield-curve move의 두 종단 사례를 raw→fact→metric→signal→chart→report 수준으로 정의했다.
- **S0-07:** 40 dev/20 holdout의 정확히 60개 사례와 mutation·누수 방지 규칙을 작성했다.
- **S0-08:** 환경·source·평가 catalog·결과 및 다음 실행 명령을 영속 기록했다.

## donor 재확인 결론

| 프로젝트 | 유지 | 수정 | 폐기/격리 |
|---|---|---|---|
| warroomv2 | provider adapter, Pydantic/SQLite/artifact/checkpoint, prompt loader, API/UI, D3, source-health 개념 | FRED/ECOS/KOSIS history·raw·시점; LLM fallback/repair의 전역 예산; 뉴스 제외 tests | `_normalize_refs`의 임의 실제 ref 채움, unknown field 자동 삭제, live 실패의 fixture fallback, 새 모드의 legacy LLM route |
| mirae | `ToolResult(rows/scanned/basis/error)`, Decimal/한국어 숫자 parser, exact fixture mismatch error, 계획 선행조건 아이디어 | global number pool을 `(entity, metric, period, scope, unit, value, source)` 검증으로 교체; citation을 provider locator로 일반화 | 해커톤 서버/고정 문항/SQL bridge/운영 fixture backend |
| dart | OpenDART 요청 부품, CFS→OFS 선택 기록, XBRL/account mapping 경험, 합계/oracle tests | import side effect 제거, 기간/분기/정정/PIT/각 fact locator, 전 page/첨부 처리, 순수 함수화 | raw.xlsx를 원본으로 보는 구조, latest-only 저장, annual-only, 임의 DCF/default/fallback |

추가로 확인한 현재 결함:

- `LLMClient.generate_text`가 한 provider의 `LLMClientError` 뒤 다음 provider를 내부에서 자동 시도해 결과 불명 timeout 중복 위험이 있다.
- structured output은 최상위 unknown field를 schema 검사 전에 제거하며 repair→escalation까지 내부 최대 3회 호출할 수 있다.
- `_normalize_refs`는 유효 ref가 하나도 없으면 허용 ref를 정렬해 대신 붙인다.
- `apps/api/routes/analyst_runs.py`는 backend-owned live debate POST 경로를 제공해 향후 autonomous worker의 단일 LLM lane을 우회할 수 있다.
- DART `raw.py`는 import 시 디렉터리를 만들며 annual code `11011`과 latest report-year selection을 고정한다. `segments.py` 목록 수집은 `page_count=100`에 머물러 101개 이상 completeness를 보장하지 않는다.

## 검증

| 구분 | 결과·분모 | 증거 |
|---|---|---|
| code_check / pytest | 167/170 pass; 기존 계약 불일치 3 fail | [환경 기록](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/results/S0-environment.md) |
| code_check / ruff | 5 errors | 같은 문서의 실패 분류 |
| code_check / mypy | 131 files, success | 같은 문서의 기준선 표 |
| relevant unit sample | 32/32 pass | source·LLM boundary 표본 명령 기록 |
| mirae donor | 218/218 pass | 같은 Python 3.12.2 실행 |
| DART donor | collection error; import write side effect | donor read-only를 지키고 실패 기록 |
| frontend | 미실행; dependencies 없음 | package 설치 없이 종료 |
| live_check | **not_run**; 관련 alias 0개 | [source 계약](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/results/S0-sources.md) |

S0는 기준선 조사 단계이므로 알려진 실패를 고치지 않았다. 전체 검증 통과로 표시하지 않는다. S1은 web dependency나 live key 없이 수행 가능하다.

## 확정한 계약과 다음 단계 영향

- Python 실행은 3.12.2 절대 경로를 사용한다.
- S1에 `available_at`의 precision, vintage, CFS/OFS, currency/scale, raw hash, rights status, provider locator가 필요하다.
- first vertical slice는 BLS release + FRED rates/dollar이다. ECOS/KOSIS/DART/KRX/공식 정책은 S4 확장 필수로 추적한다.
- yfinance/CSV fixture와 일반 뉴스는 운영 source가 아니다.
- S1 최소 반례는 correction/PIT, same-value different-entity, missing≠0, CFS/OFS, date precision, pre-compression raw hash, key redaction이다.
- 평가 catalog는 40 dev/20 holdout이며 아직 raw/독립 정답이 없어 품질 점수를 낼 수 없다.

## 다음 run

```text
C:\Users\박제형\Desktop\warroomv2\docs\quant-analyst-execution\S1.md를 읽고 S1 업무와 S1 test를 수행해줘. results/S0-environment.md, results/S0-sources.md, results/S0-evaluation-catalog.md, results/S0-result.md의 계약을 적용하고 S2는 시작하지 마.
```

S1 시작 시 첫 작업은 legacy 모델/저장 동작을 보호하는 fixture tests다. S0의 기존 실패 3개와 ruff 5개는 관련 경로를 수정하는 단계에서 처리하며, 관련 없는 실패를 숨기거나 전체 pass라고 적지 않는다.

## 알려진 한계

- live 공식 API 응답, key/quota, 실제 series 단위·공표시각은 검증하지 못했다.
- frontend dependency가 없어 typecheck/build/Node tests를 실행하지 못했다.
- DART donor pure tests는 import side effect 때문에 현재 sandbox에서 수집되지 않았다.
- 60개 사례는 설계 골격이며 원문·독립 정답·holdout hash는 이후 단계 작업이다.
- 구조 단순화의 속도·비용·품질 유지 여부는 아직 측정하지 않았다.
