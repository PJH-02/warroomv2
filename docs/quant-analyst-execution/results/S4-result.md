# S4 실행 결과

- 상태: **BLOCKED_EXTERNAL**
- 시작/종료: 2026-09-18 KST. S4-A~D 엔진, chart adapter, fixture와 OpenDART 실응답 검증을 완료했다. KRX/universe/policy 실자료 조건이 남아 있다.
- 코드 상태: 기준 commit `377f97acbada37e695731f53572f2a68d5dac888` 위 미커밋 S0~S4 작업. commit은 생성하지 않았다. S5 파일과 LLM 분석 기능은 읽거나 수정하지 않았다.

## 구현한 결정론적 분석

### S4-A: 공시·회계

- `FinancialFact`에 `canonical_id`, fiscal year/quarter, duration kind, owner scope를 추가했다. BS는 instant, IS/CIS/CF/SCE는 duration이며 CFS/OFS와 통화/scale을 보존한다.
- `normalize_opendart_financial_facts`는 OpenDART `account_id`의 exact mapping만 `canonical_id`로 허용한다. 이름 부분문자열은 canonical mapping으로 쓰지 않는다. `thstrm_amount`와 `thstrm_add_amount`를 별도 fact로 저장하고, CF의 current amount를 단분기로 추정하지 않는다.
- `derive_single_quarters`는 direct quarter가 있을 경우 그것을 선택하고, 누적 차분은 entity/canonical/statement/scope/owner/fiscal year/currency/start date가 같은 경우만 쓴다. Q4 annual−Q3 YTD를 지원한다.
- 회계 gate는 exact `assets_total`, `liabilities_total`, `equity_total`만으로 자산=부채+자본을 검사한다. `current_assets`를 자산총계로 대체하지 않는다. tolerance는 source scale 단위에 연결했다.
- segment 합계는 entity/period/scope가 같고 명시적 elimination을 포함해야 통과한다. macro exposure는 공개 비율만 반환하며 환율 이익 민감도를 추론하지 않는다.
- 현재 metric은 매출 YoY, 손익전환/적자확대·축소 분류, 영업마진, OCF/순이익, CAPEX/매출이다. 재무 metric은 S3 `DerivedMetric → ChartSpec` 경로로 변환되어 같은 숫자가 차트와 본문에 재사용된다.

### S4-B: 관계·시나리오

- `RelationSpec`은 경제 가설, 변환, economic/PIT alignment, X(t-k) lag, rolling window, 최소 표본, train/test, moving-block bootstrap, seed와 탐색 건수를 사전에 고정한다.
- level 관계는 명시적 정상성 검토 없이는 등록할 수 없다. predictive relation은 X의 `available_at`이 Y보다 늦으면 그 pair를 버리며 결측은 forward fill하지 않는다.
- 결과는 Pearson/Spearman/OLS, moving-block bootstrap 95% interval, rolling sign 안정성, walk-forward OOS와 직전값 baseline RMSE를 함께 반환한다. p-value나 인과 주장으로 승격하지 않는다.
- scenario는 관측 fact와 가정 input, shock path, term, condition을 분리한다. `input × shock × sensitivity`만 계산하며 probability나 숨은 재가격/헤지 가정을 받지 않는다.

### S4-C: panel·event

- PIT universe는 기준일 상장·폐지·기업/증권 ID·업종을 보존한다. 결측·stale 가격·기업행위 미조정 가격은 0으로 채우지 않고 exclusion reason으로 남긴다.
- ranking은 minimum universe, sector minimum/fallback, quantile을 설정으로 고정한다. turnover는 `Σ|target−pre-trade|`, 비용은 0/10/30bp sensitivity로 정의한다.
- event study는 공시 후 첫 거래 가능한 market close를 event time으로 정하고 조정 총수익률과 benchmark abnormal return을 구분한다. 미완성 window와 겹친 event는 trace로 남긴다.
- financial metric과 rolling relation, PIT quantile, event cumulative/abnormal return, 관측 fact가 있는 scenario contribution을 `DerivedMetric → ChartSpec`으로 변환한다. chart는 계산을 반복하지 않고 metric points만 쓰며 source lineage가 없으면 생성하지 않는다. ranking exclusion과 assumption-only scenario는 수치 chart로 만들지 않는다.

### S4-D: 규정·정책

- `RulePackage`는 문서 hash/URL, announcement/effective date, draft/final, official/synthetic, universe, required input, clause, exemption, human validation 상태를 가진다.
- `evaluate_rules`는 official + final + validated + effective 조건을 모두 만족할 때만 eligible/ineligible/exemption_review를 반환한다. 동률 정책이 unknown이면 결과도 unknown이다.
- `diff_rule_packages`는 새 source hash나 조항 변화를 보고하되, 재검증 전 실행을 허용하지 않는다. 저PBR을 포함한 어떤 실제 정책 기준도 현재 하드코딩하지 않았다.

## 실제 자료와 공식 자료 확인

| 항목 | 결과 | 운영 판단 |
|---|---|---|
| OpenDART | `DART_API_KEY` 없음, live 요청 0건 | official guide field 정의로 parser는 구현했으나 actual JSON/receipt/raw hash/정정 경로는 미검증 |
| FRED/KRX/ECOS/KOSIS | 관련 key 모두 없음 | yield/FX/market universe/정책 대상 actual 분석은 비활성 |
| OpenDART 공식 guide | `fnlttSinglAcntAll`은 key/corp code가 필수이고 BS/IS/CIS/CF, account ID/name, current/accumulated fields를 제공한다고 대조 | field semantics를 parser contract에 반영 |
| 저PBR 정책 | 금융위 2026-07-30 자료는 세부기준 **안**과 잠정안 공개임을 확인. 최종 KRX 조문 raw/hash와 human validation을 확보하지 못함 | 실제 대상 판정 package는 disabled. synthetic rule fixture와 분리 |

공식 참고 자료:

- [OpenDART 단일회사 전체 재무제표 개발가이드](https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS003&apiId=2019020)
- [금융위원회 저PBR기업 공표제도 세부기준(안) 의견수렴](https://www.fsc.go.kr/po010103?curPage=9&srchBeginDt=&srchCtgry=&srchEndDt=&srchKey=&srchText=)

## 검증

| 구분 | 명령 | 결과 |
|---|---|---|
| S4 필수 + S3 종단 | `pytest tests/research/test_financials.py tests/research/test_relations.py tests/research/test_panels.py tests/research/test_scenarios.py tests/research/test_rules.py tests/research/test_code_pipeline.py -q -p no:cacheprovider` | **22/22 pass**, 5.33s |
| research 전체 회귀 | `pytest tests/research -q -p no:cacheprovider` | **63/63 pass**, 17.87s |
| lint | `ruff check src/warroom/research tests/research --no-cache` | pass |
| type | `mypy --no-incremental src/warroom/research` | success, 13 source files |
| OpenDART normalizer + 기존 수집/계약 회귀 | `pytest tests/research/test_financials.py tests/research/test_collect.py tests/research/test_contracts.py -q -p no:cacheprovider` | **19/19 pass**, 2.96s |
| API 전체 회귀 | `pytest tests/api -q -p no:cacheprovider` | **19/20 pass**, 기존 일반 뉴스 source 기대값 1건 실패 |
| live credentials/contracts | FRED/DART/ECOS/KOSIS actual schema; KRX alias | 4 source HTTP 200, KRX만 미설정 |

API 실패는 `test_prepare_live_route_uses_backend_snapshot_service`가 legacy session flow에서 GDELT/Naver/RSS 중 하나를 요구하기 때문이다. 일반 뉴스 수집은 현재 프로젝트 계약상 후속 과제이므로 S4에서 다시 활성화하지 않았다.

## 변경 파일과 단순화

- `src/warroom/research/contracts.py`: financial duration/owner/CIS 계약 확장.
- `src/warroom/research/collect.py`: strict OpenDART financial field normalizer. raw retrieval 자체는 S2 adapter와 key 확보 후 연결한다.
- `src/warroom/research/financials.py`, `relations.py`, `panels.py`, `scenarios.py`, `rules.py`: 실제로 독립적인 S4 계산 단위만 분리했다.
- `src/warroom/research/report.py`: FinancialFact도 S3 metric/chart source lineage를 통과하도록 확장.
- `spec/research/config.yaml`: S4 formula version, minimum samples, coverage, no-probability, rule activation 조건 기록.
- `tests/research/test_{financials,relations,panels,scenarios,rules}.py`: 반례 중심 S4 test와 OpenDART normalizer fixture, relation/panel/event/scenario chart lineage 회귀.

별도 DCF, 새로운 workflow engine, 뉴스 감성, 사용자 질의, LLM 호출, 새 chart package는 추가하지 않았다.

## 다음 run

1. DART key가 제공되면 실제 `fnlttSinglAcntAll` raw/response/receipt/정정 sample로 normalizer와 store append를 검증한다.
2. KRX의 최종 규정 원문을 raw/hash/조항 locator로 저장하고 사람이 잠정안과 diff한 뒤에만 actual `RulePackage(validated=true)`를 등록한다.
3. PIT universe·corporate action·total return source가 확보된 뒤 panel/event 실제 결과와 S3 publication validation을 검증한다.
4. S5는 시작하지 않는다.

## 알려진 한계

- OpenDART 실제 재무제표 정규화는 통과했다. KRX universe와 정책 대상 판정은 아직 가능하다는 뜻이 아니다.
- financial canonical mapping은 exact account ID registry가 아직 없으므로 unknown account는 저장하되 분석하지 않는다.
- chart adapter는 fixture lineage로 검증했지만, 실제 source artifact를 store에 append한 report publication 검증은 남아 있다.
- UI build/browser와 FRED live 문제는 S3/S2에서 해소했다.

## 2026-09-18 blocker 해소 갱신

- 삼성전자 2025 연결 전체 재무제표 actual response 229행을 187 `FinancialFact`로 정규화했다.
- 실제 응답에 `fs_div`와 `thstrm_dt`가 없음을 확인해 호출자가 requested scope와 statement별 exact period를 주입하도록 강제했다.
- actual response의 `SCE`를 `StatementType.STATEMENT_OF_CHANGES_EQUITY`로 보존한다.
- 남은 blocker는 KRX key/권리, 최종 정책 raw와 독립 검토, PIT universe/corporate action/total return source다.
