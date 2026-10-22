# KRX 제외 리서치 worker 운영 검증 (2026-09-26 KST)

## 범위와 결정

사용자 요청에 따라 KRX API 수집 개발은 보류했다. `.env`의 `KRX_API_KEY` 존재 여부만 확인했고 값을 출력하지 않았다. 공식 KRX 지수·주식 API는 현재 키로 HTTP 401이며, KOSPI 200·KOSDAQ 150의 PIT 구성종목 이력은 이 API 목록에 없다. 따라서 KRX 시세·지수·종목기본정보·구성종목을 성공한 자료로 표시하지 않는다. OpenDART의 정기 재무 수집도 정확한 공시 기간·계정 매핑이 미완료라 여전히 비활성이다.

이번 범위는 활성 공식 매크로 소스 BLS·FRED·ECOS·KOSIS를 하나의 worker에서 수집하고, 원문 hash → 정규화 fact → 신호 → 코드 계산 → chart/report → 기존 read-only API로 게시하는 것이다. 최초 대량 수집은 `baseline_snapshot`으로 표시해 신규 공식 발표와 구분한다. 소스 하나가 실패해도 다른 소스의 수집·리포트가 진행된다.

## 구현과 이유

| 대상 | 처리 | 이유와 방식 |
|---|---|---|
| `research/runtime.py`, `scripts/run_research_worker.py` | 추가 | 기존 `ResearchWorker`, 수집기, 탐지기, `CodeResearchPipeline`을 한 진입점으로 연결한다. API와 동일한 기본 SQLite 경로를 사용하고 `--once`, `--source`로 제한 실행한다. |
| `research/worker.py` | 수정 | 완료된 수집의 `retrieved_at`보다 과거의 tick 시작시각으로 job을 만들던 경합을 제거한다. 완료시각을 fact 이후로 보정해 as-of snapshot에서 trigger fact가 빠지지 않게 한다. |
| `research/collect.py`, `config.yaml` | 수정 | 일시적 연결 오류를 제한 횟수로 재시도한다. FRED 관측 시작을 2025-01-01로 제한하고 실시간 빈티지 조회를 최대 최근 3년으로 묶는다. 실제 HTTP 400의 원인이었던 2,000 빈티지 날짜 상한을 피한다. KRX는 비활성 사유를 현재 401로 갱신한다. |
| `research/analyze.py` | 수정 | BLS 결측 월을 보간하지 않고 이후 연속 관측치로 월간 계산한다. FRED 휴일 결측은 제외하고 유효 관측치 간 변화를 계산한다. FRED·ECOS 일별 금리는 bp, 일별 지수는 %, 5개 유효 관측치 평균과 백분위를 사용한다. 검증된 금리 만기 계열만 장단기 스프레드에 투입한다. 계산식 버전은 `s3-v2`다. |
| `research/store.py`, `runtime.py` | 수정 | 보고서의 immutable metric 버전을 읽고, 기존 보고서가 구버전이면 동일 issue에 `methodology_revision`을 추가해 정정 버전을 자동 게시한다. 원 version과 원문은 보존한다. |
| `tests/research/test_runtime.py`, `test_code_pipeline.py` | 추가·수정 | KRX 미호출, BLS fixture→worker→API 게시, 소스별 실패 격리, 연결 재시도, 완료시각 경합, FRED 결측·일별 단위, 공식 스프레드 제외, 계산식 변경 시 정정 version을 검증한다. |

## 실제 수집과 게시 결과

로컬 `.warroom/metadata.sqlite3`에서 공식 API 요청을 실행했다. BLS 수집 64 facts, ECOS 632 facts, KOSIS 80 facts, FRED 직접 수집 2,071 facts의 응답 계약을 확인했다. FRED worker가 저장한 현재 as-of fact는 1,805개다. 초기 FRED 요청의 HTTP 400은 빈티지 기간 상한이 원인이었고, 수정 후 같은 키로 성공했다. BLS의 2025년 10월 CPI 값은 공식 원문에서 결측으로 수집돼 임의 보간하지 않았다.

| 소스 | 최종 health | 최신 보고서 | 차트 | 계산 제한 |
|---|---|---:|---:|---:|
| BLS | healthy | version 2, `s3-v2` | 13 | 7 |
| FRED | healthy | version 2, `s3-v2` | 17 | 4 |
| ECOS | healthy | version 2, `s3-v2` | 4 | 0 |
| KOSIS | healthy | version 2, `s3-v2` | 8 | 1 |
| KRX | disabled | 없음 | 없음 | API HTTP 401; 개발 보류 |
| OpenDART | disabled | 없음 | 없음 | 정기 수집 계약 미완료 |

기존 version 1 보고서는 수정하지 않았다. 계산식 변경 신호가 각각 version 2를 게시해 프런트엔드의 최신 포인터가 새 보고서를 가리킨다. 첫 KOSIS 보고서 job은 worker 시각 경합 때문에 실패했으며, 해당 시도의 기록은 취소 상태로 보존하고 현재 fact로 새 기준 보고서를 게시했다. 네 소스의 최종 queue는 0이다. unique gzip 원문은 10개, 합계 약 21.5KB다.

재시작 검증에서 정정 보고서의 최신 signal이 `methodology_revision`인 경우 기준 보고서 존재 여부를 놓쳐 BLS·FRED·ECOS의 중복 기준 보고서가 생성되는 문제를 발견했다. issue의 signal 이력을 확인하도록 수정했고, 그 세 중복 보고서의 *latest pointer*만 제거했다. immutable 보고서·원문·fact는 삭제하지 않았다. 다시 `--once`를 실행해 최신 목록 4건과 queue 0이 유지됨을 확인했다.

## 검증과 남은 제한

`scripts/run_research_worker.py --once`의 최종 출력은 BLS/FRED/ECOS/KOSIS `healthy`, KRX/OpenDART `disabled`, 최신 보고서 4건, queue 0이었다. 실제 기본 DB를 읽는 API TestClient의 `GET /api/reports`는 HTTP 200과 version 2 보고서 4건, 개별 chart 조회는 HTTP 200을 반환했다. fixture 검증은 승인되지 않은 소스의 응답을 성공으로 대체하지 않는다.

최종 코드 기준 `python -m pytest tests -q -p no:cacheprovider`는 **275/275 통과**했다. `ruff check src apps/api tests scripts/run_research_worker.py --no-cache`와 `mypy --no-incremental src apps tests scripts/run_research_worker.py`도 통과했다.

주식 횡단면·스타일 전략·저PBR 후보·KOSPI 200/KOSDAQ 150 PIT 유니버스는 아직 수행하지 않는다. KRX API 권한과 별도 구성종목·기업행위 자료가 확보되기 전에는 해당 분석의 종목 범위를 추정하지 않는다. OpenDART 공시/재무 정보는 독립 수집 계약이 완성될 때까지 매크로 보고서에 섞지 않는다. FRED 초기 관측 범위는 2025년 이후로 제한되므로 그 이전 전체 빈티지에 대한 PIT 재구성은 이 운영 경로의 검증 범위 밖이다.
