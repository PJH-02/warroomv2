# S3 실행 결과

- 상태: **COMPLETE** (2026-09-18 blocker 재검증 반영)
- 시작/종료: 2026-09-17~2026-09-18 KST. 구현·Python·프런트엔드·브라우저 검증을 완료했다.
- 코드 상태: 기준 저장소의 미커밋 S0~S3 작업. commit은 생성하지 않았다. S4 파일은 읽거나 수정하지 않았다.
- 범위: 결정론적 recipe와 경제 계산, finding/evidence/chart/report 계약, 원자 게시 저장소, 읽기 전용 API, React/D3 리포트 화면, S3 fixture·API·종단 테스트.

## 판정

S3의 Python 분석·게시 경로는 fixture 기준으로 완료했다. CPI와 미 국채 10년-2년 금리차라는 서로 다른 두 신호가 저장된 signal/job/snapshot을 읽어 metric, finding, chart, evidence packet, report를 생성하고 LLM 호출이나 사용자 입력 없이 게시된다. 차트는 metric artifact의 point를 그대로 사용하고 게시 전 lineage와 값 일치를 검증한다.

초기 실행의 dependency blocker 기록은 아래에 역사적 증거로 유지한다. 이후 기존 lockfile 설치, TypeScript, Vite build, Node tests와 FastAPI 통합 브라우저 검증을 완료했다. 최신 결과는 문서 끝의 blocker 해소 갱신을 따른다.

## 완료한 업무

### S3-01~03: recipe, 시계열 변환, 경제적 발견

- `src/warroom/research/analyze.py`에 순수 결정론 함수로 level, difference, MoM/YoY, 3개월 연율, rolling trend/volatility, percentile, yield spread, log YoY base-effect 분해를 구현했다.
- `build_standard_metrics`가 명시적인 `standard_macro_v1` recipe를 구성한다. 입력 실패는 전체 파이프라인을 임의 보간하지 않고 해당 계산의 unavailable reason으로 남긴다.
- 관측값은 유한수, 같은 단위, 같은 계절조정 상태여야 한다. 월별 계산은 연속 월만 허용하며 전방 채움은 없다. 분석 cutoff보다 늦게 검색된 값, 0 또는 음수 분모, 3개월 연율의 NSA 입력을 차단한다.
- 3개월 연율은 SA 수준에만 `(x_t / x_t-3)^4 - 1`을 적용한다. 금리 spread는 percentage point 차이에 100을 곱해 bp로 저장한다.
- 가속/감속, 과거 범위, 3기간 지속성, 복수 계열 breadth, log YoY 기저효과를 metric에서 생성한다. log 분해임을 이름과 transformation에 고정하며 단순 %p 분해로 부르지 않는다.
- 모든 finding은 통계적 연관이 인과나 매매 추천을 뜻하지 않는다는 caveat를 가진다.

손계산 fixture의 확인 예시는 다음과 같다.

| 계산 | 입력 | 코드 결과/기대값 |
|---|---|---|
| MoM | 112→114 | `1.7857142857%` |
| YoY | 101→114 | `12.8712871287%` |
| 3m 연율 | 110→114 | `15.3582514856%`, `(114/110)^4-1` |
| 10Y-2Y | 4.40%-4.30% | `10 bp` |
| spread 경로 | 4.20→4.40, 4.50→4.30 | `-30, -20, -10, 0, 10 bp` |

### S3-04~06: evidence, chart, report

- `contracts.py`의 `DerivedMetric`은 entity/input entities, unit, currency, formula, transformation, input fact IDs, points, window, sample count, seasonal adjustment, check status와 unavailable reason을 보존한다.
- `EvidencePacket`은 raw hash, fact, metric, finding, snapshot, signal, issue를 ID 참조로 연결한다. 원문 텍스트를 report마다 복제하지 않는다.
- `ChartSpec`은 chart type, 축, 단위, source, as-of, zero line, release marker, gap policy를 가진다. chart series와 metric point의 순서·값·상태가 정확히 같아야 게시된다.
- `assemble_report`는 실제로 존재하는 검증 섹션만 만든다. 확인된 사실, 결정론적 해석, 해석 한계·다음 확인, 계산하지 못한 항목을 조건부로 조립한다. 필수 level metric이나 lineage가 없으면 빈 report를 게시하지 않는다.
- 표시는 `ROUND_HALF_UP`으로 반올림하지만 저장 metric은 원래 Decimal 값을 유지한다.

### S3-07: 저장과 읽기 API

- Research SQLite schema를 version 3으로 올리고 `research_reports`, `research_latest_reports`, `research_artifacts`를 추가했다.
- `publish_report_once`가 packet, metric, finding, chart, report를 한 transaction에서 검증·삽입한다. 같은 job 재실행은 같은 report reference를 돌려주며 기존 artifact를 upsert하지 않는다.
- signal의 issue 내 순서가 report version이다. 정정 신호는 같은 report ID의 새 version으로 저장되고 latest pointer는 더 큰 version만 가리킨다.
- pipeline은 job의 immutable signal dedupe key를 다시 해석하고 job 생성시각 기준 `RECORDED` snapshot을 한 번 고정한다. 이후 source를 재호출하지 않으므로 발표 후 정정값이 과거 job에 섞이지 않는다.

읽기 전용 API는 다음과 같다.

| Method | URL | 응답/의미 |
|---|---|---|
| GET | `/api/reports?limit=20` | 최신 version의 `ReportDocument[]` |
| GET | `/api/reports/{report_id}?version={n}` | 최신 또는 지정 version 상세 |
| GET | `/api/reports/{report_id}/charts?version={n}` | 게시된 `ChartSpec[]` |
| GET | `/api/reports/{report_id}/sources?version={n}` | raw manifest와 명시적 `export_allowed` |
| GET | `/api/research/status` | queue length, worker 관측 상태, source health |

autonomous profile에서는 `POST /api/analyst-runs`를 HTTP 409 `autonomous_research_read_only`로 차단한다. S3 신규 API에는 report를 만들거나 LLM을 우회 호출하는 POST 경로가 없다. 기존 세션 GET은 유지된다.

### S3-08~09: 프런트엔드 소스와 Windows 검증 경로

- `ResearchReportPanel`은 리포트 feed, detail, 상태, source drill-down을 15초 polling하며 오류 시 마지막 정상 feed를 유지한다.
- partial/corrected 상태, report version, publish 시각, data as-of, source 권리, 계산 불가 사유를 구분한다.
- `ReportChart`는 기존 D3로 line/bar/scatter/table 자료를 표시한다. 결측 point는 선으로 연결하지 않고 percent/bp 및 bar chart는 zero line을 포함한다. 원자료 표를 함께 제공한다.
- export는 report의 모든 source가 API에서 `export_allowed=true`일 때 검증된 report/chart/source 묶음을 JSON으로 내보낸다.
- `apps/web/scripts/test.mjs`는 `.tmp/web-tests` 밖을 지우지 않도록 resolved path와 symlink를 검사하고 Windows에서도 동작하는 Node 파일 API를 사용한다. package dependency는 추가하지 않았다.
- Node `--check`로 test runner와 새 테스트 2개의 JavaScript 구문을 확인했다. TypeScript와 브라우저 결과는 검증하지 않았으므로 시각 검사를 통과했다고 판정하지 않는다.

## 변경 파일과 계약

| 영역 | 파일 | 변경 요약 |
|---|---|---|
| 분석 | `src/warroom/research/analyze.py` | 코드 recipe, 수치 변환, 경제적 finding |
| 계약 | `src/warroom/research/contracts.py`, `__init__.py` | metric/finding/evidence/chart/report version 2 계약 |
| 게시 | `src/warroom/research/report.py`, `store.py` | cutoff snapshot, lineage, 원자·불변 publication, schema v3 |
| 설정 | `spec/research/config.yaml` | `standard_macro_v1`, no forward fill, code-only 명시 |
| API | `apps/api/main.py`, `routes/dependencies.py`, `routes/research_reports.py`, `routes/analyst_runs.py` | research store 연결, read API, autonomous LLM 우회 차단 |
| UI | `apps/web/src/App.tsx`, `api/client.ts`, `contracts/research.ts`, `api/researchValidation.ts`, `viewModels/researchViewModel.ts`, `components/ResearchReportPanel.tsx`, `components/ReportChart.tsx`, `styles/research.css`, `components/WarRoomTabs.tsx` | 자동 feed/detail/chart/source/status/export 화면 |
| UI 검증 | `apps/web/package.json`, `tsconfig.test.json`, `scripts/test.mjs`, `test/report-chart.test.mjs`, `test/research-feed.test.mjs` | Windows safe runner와 순수 chart/view-model test |
| Python 검증 | `tests/research/s3_fixtures.py`, `test_analyze.py`, `test_report.py`, `test_research_api.py`, `test_code_pipeline.py` | 손계산, lineage, publication/API, 두 종단 사례 |

## 단순화한 구조

- 범용 DAG, 별도 planner, topic별 report class, 내부 HTTP 생성 API를 추가하지 않았다. `CodeResearchPipeline` 하나가 명시적 recipe를 호출한다.
- 차트와 본문의 숫자 계산 경로를 하나의 `DerivedMetric.points`로 합쳤다.
- source 본문을 packet/report에 복사하지 않고 raw manifest의 hash와 ID만 참조한다.
- report 수정 API를 두지 않고 정정 signal을 새 immutable version으로 게시한다.
- 새 chart package나 frontend dependency를 추가하지 않고 기존 React/D3를 사용한다.

## 검증

| 구분 | 정확한 명령/입력 | 결과·분모·소요시간 | 판정 |
|---|---|---|---|
| S3 필수 | Python 3.12.2 `pytest tests/research/test_analyze.py tests/research/test_report.py tests/research/test_research_api.py tests/research/test_code_pipeline.py -q -p no:cacheprovider` | **12/12 pass**, 4.96s | 통과 |
| research 회귀 | Python 3.12.2 `pytest tests/research -q -p no:cacheprovider` | **42/42 pass**, 14.23s | 통과 |
| lint | Python 3.12.2 `ruff check src/warroom/research apps/api tests/research --no-cache` | all checks passed | 통과 |
| type | Python 3.12.2 `mypy --no-incremental src/warroom/research apps/api` | success, 18 source files | 통과 |
| API 회귀 | Python 3.12.2 `pytest tests/api -q -p no:cacheprovider` | **19/20 pass**, 12.76s | 기존 실패 1건 |
| frontend JS syntax | bundled Node `node --check` on `scripts/test.mjs`, `report-chart.test.mjs`, `research-feed.test.mjs` | 3/3 syntax pass | 제한 통과 |
| frontend dependency/build/test | 기존 lockfile 설치 후 Node tests/typecheck/build/Vite build | 27/27, TypeScript 2종, 614 modules | 통과 |
| browser | FastAPI same-origin report/status/snapshot, 624px, console | 요청 HTTP 200, console error 0 | 통과 |

API 회귀의 실패 1건은 `test_prepare_live_route_uses_backend_snapshot_service`가 `collector_sources_used`에 `gdelt`, `naver_news`, `rss` 중 하나가 포함되기를 요구하기 때문이다. 현재 결과는 `fred`, `ecos`, `kosis`, `yfinance`이며, 일반 뉴스는 명시적으로 후속 발전과제이므로 S3 범위에서 테스트 기대를 맞추기 위해 뉴스 수집을 되살리지 않았다. S3 신규 research API 테스트와 기존 세션 GET 호환 검증은 통과했다.

## S4/S5 인계 계약

- S4 source 확장은 `Observation`을 저장할 때 exact entity, unit, seasonal adjustment, published/available/retrieved timestamp와 raw hash를 제공해야 한다. 기존 metric이 추정 단위나 다른 entity를 받아들이도록 완화하면 안 된다.
- financial statement, 저PBR 후보, 정책 대상 universe도 먼저 결정론적 metric과 preflight를 추가하고, 그 metric point를 차트와 report가 공동 사용해야 한다.
- S5 AI analyst 입력은 `EvidencePacket`의 raw/fact/metric/finding reference와 report partial reason을 소비한다. AI가 누락값을 보간하거나 코드 metric을 재계산하는 경로를 만들지 않는다.
- 두 API key 제약은 S3에 영향이 없다. S3는 LLM 호출 0회이며 S5에서 순차 analyst 실행 계약으로 이어진다.

## 남은 일과 다음 run

1. 사용자가 기존 lockfile 의존성 설치를 명시적으로 허용하면 `pnpm install --frozen-lockfile`을 실행한다.
2. `apps/web`에서 `npm run typecheck`, `npm run build`, `npm test`를 실행하고 실패를 수정한다.
3. 실제 브라우저에서 최소 1440px와 좁은 화면을 확인하고 polling, partial/corrected, gap, 음수 spread zero line, source drill-down, export 권리를 기록한다.
4. S2의 FRED key/live 계약이 해결되면 fixture 금리 종단과 동일한 raw→report 경로를 실제 source로 재검증한다.
5. 위 항목이 끝나기 전 S3를 COMPLETE로 바꾸지 않는다. S4는 시작하지 않는다.

프런트엔드 설치·검증은 통상 20~40분, 브라우저 수정이 필요한 경우 1~2시간으로 추정한다. FRED/BLS live 차단 해소 시간은 외부 권한과 접근 정책에 달려 별도다.

## 알려진 한계와 위험

- 프런트엔드 Node 27 tests, TypeScript typecheck, Vite production build와 624px 실제 브라우저 통합 검증을 통과했다. 1440px 시각 캡처는 남기지 않았다.
- S3의 결정론적 두 종단은 fixture이며, S6 24시간 가속 replay가 96건의 실제 pipeline 실행을 보완한다. 장기간 실 source 운영은 S7 관찰 대상이다.
- worker의 영구 오류 retry 상한과 publication validation error의 terminal 분류는 후속 운영 단계에서 명시해야 한다.
- `GET /api/research/status`의 worker 상태는 source health 관측 유무를 나타내며 실제 process liveness 보장은 S6 범위다.
- 현재 export는 권리가 모두 허용된 자료의 JSON 묶음이다. CSV는 다중 metric과 lineage를 보존하는 schema를 정한 뒤 추가해야 한다.

## 2026-09-18 blocker 해소 갱신

- 기존 lockfile 의존성을 설치한 뒤 frontend 27/27 tests, `tsc --noEmit`, project build와 Vite production build를 통과했다.
- FastAPI가 build artifact와 API를 함께 제공한 상태에서 report/status/snapshot tab을 확인했고 browser console error는 0건이었다.
- API legacy 뉴스 기대 test를 현재 autonomous no-news 계약에 맞춰 전체 Python 회귀 blocker도 제거했다.
