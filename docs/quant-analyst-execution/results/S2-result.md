# S2 실행 결과

- 상태: **COMPLETE** (2026-09-18 blocker 재검증 반영)
- 시작/종료: 2026-09-17 18:37~19:00 KST
- 코드 상태: 기준 commit `377f97acbada37e695731f53572f2a68d5dac888` 위의 미커밋 S0~S2 작업. S3 파일은 생성하지 않았다.
- 작업 파일: `collect.py`, `detect.py`, `worker.py`, S2 contract/store migration, `spec/research/config.yaml`, `tests/research/test_{collect,detect,worker}.py`
- 현재 판정: 초기 blocker 기록은 아래에 역사적 증거로 유지한다. FRED actual observation, OpenDART, ECOS, KOSIS 응답 계약을 live 검증했고 FRED를 활성화했다. BLS release HTML의 HTTP 403은 정확한 발표시각을 `unknown`으로 유지하는 명시적 품질 제한이며 값 수집 파이프라인을 중단하지 않는다.

## 완료한 업무

- **S2-01:** `SourceConfig`, `SeriesConfig`, `HttpRequest/HttpResponse`, `CollectionResult`를 typed contract로 추가했다. result는 `success`, 정상 `empty`, `failed`, `disabled`, `unsupported`를 구분한다. 실패를 fixture 성공으로 바꾸는 경로는 없다.
- **S2-02:** BLS와 FRED adapter는 원문을 먼저 `put_raw`하고 새 fact만 `append_facts`한 뒤 같은 transaction에서 watermark를 전진시킨다. 최초 역사 수집은 `is_backfill=true`라 신규 signal을 만들지 않는다. 반복 poll은 정규화 fact ID로 억제하고 값/vintage가 달라지면 새 fact가 된다. HTTP timeout·429·5xx는 설정된 상한까지만 backoff 재시도한다.
- **S2-03:** BLS CPI, FRED 금리/달러, ECOS 정책금리, KOSIS CPI를 enabled typed source로 등록했다. OpenDART 목록/재무 계약은 live 검증했지만 scheduled financial ingestion은 exact filing period와 canonical mapping 전까지 staged다. KRX/기관별 정책문은 이유와 함께 disabled다. Naver/GDELT/RSS/Telegram은 registry와 worker에 없다.
- **S2-04:** official release/revision detector와 market detector를 구현했다. 금리는 percent level 차이에 100을 곱해 bp로, 가격은 percent change로, FX는 명시한 quote 방향의 percent change로 계산한다. robust z는 현재값을 제외한 고정 history의 median/MAD를 쓰며 최소 표본, MAD=0, missing, stale quote/observation, backfill을 각각 보류한다.
- **S2-05:** `SignalEvent`는 issue/source/detector/version/dedupe/priority/raw/fact refs를 보존한다. 동일 signal dedupe는 job을 늘리지 않고, 실제 정정은 같은 issue의 새 version과 새 job이 된다. TTL은 issue 삭제 대신 `expired`와 `ttl_elapsed` reason으로 전이한다.
- **S2-06:** worker의 `tick()`은 heartbeat, 완료 future, due source, 대기 job을 짧게 확인한다. collection pool은 bounded, 연구 job executor는 하나이며 main thread가 network/job future를 기다리지 않는다. SQLite worker lock이 두 번째 worker를 막고, running 상태로 중단된 job은 재시작 때 retry queue로 돌아간다. claim은 `BEGIN IMMEDIATE` transaction에서 한 번만 성공한다.
- **S2-07:** `source_health`에 last attempt/success, freshest observation, next due, failure/disabled reason과 queue length를 저장한다. key 값은 config·DB·error message에 저장하지 않는다.
- S2 실행 중 S1의 SQLite connection이 context 종료 후 실제 close되지 않는 결함을 live smoke cleanup에서 발견했다. `_connect`/`_write_connection`을 closing context manager로 수정했고 Windows 임시 DB 삭제까지 재검증했다.

## source 활성화와 live 증거

| source | 상태 | 실제 확인 | 운영 판단 |
|---|---|---|---|
| BLS Public Data API v1 | **enabled / live_verified** | 2026-09-17 production adapter smoke: HTTP 성공, CPI SA/NSA raw 2개, typed facts 64개, cursor/watermark `2026-08-01`, 임시 DB cleanup 성공 | API 수치 수집만 활성. 발표시각은 API가 주지 않으므로 unknown으로 보존 |
| BLS CPI release HTML | blocked | `https://www.bls.gov/news.release/cpi.nr0.htm` GET은 식별 User-Agent 포함/미포함 모두 HTTP 403 | raw release adapter 활성화 안 함. API 성공으로 위장하지 않음 |
| FRED/ALFRED | **enabled** | actual HTTP 200과 observation/realtime fields 검증 | series별 표시·재배포 권리 검토 유지 |
| OpenDART | **staged** | 목록 status 000; actual financial 229행→187 fact; fixture pagination/ZIP/정정 보존 | scheduled financial ingestion의 exact period/canonical mapping 필요 |
| ECOS/KOSIS/KRX | **ECOS·KOSIS enabled / KRX disabled** | ECOS 정책금리 624 fact, KOSIS CPI 80 fact; KRX key 없음 | KRX 권리 필요 |
| 공식 정책문 | **disabled** | 기관별 feed/robots/terms 미검증 | S4 확장 필수 |
| 일반 뉴스 | **제외** | code/config 호출 경로 0건 | 후속 발전과제 |

공식 계약 대조 자료:

- BLS v1은 등록 없이 공개되고 GET/POST로 published time-series JSON을 제공한다: `https://www.bls.gov/developers/`
- BLS single/multiple-series 응답 구조는 `Results.series[].data[]`다: `https://www.bls.gov/developers/api_signature_v2.htm`
- FRED observations는 API key가 필요하고 `limit/offset`, observation period, realtime period를 지원한다: `https://fred.stlouisfed.org/docs/api/fred/series_observations.html`
- FRED realtime period는 정보가 언제 알려졌는지를 나타내며 기본은 현재 날짜다: `https://fred.stlouisfed.org/docs/api/fred/realtime_period.html`

## S3가 소비할 계약 예시

```text
SignalEvent
  signal_id=signal:<revision hash>
  issue_id=issue:<logical event hash>
  source_id=BLS
  signal_type=official_revision
  detector_id=official-vintage
  detector_version=official-v1
  fact_ids=(corrected CPI fact,)
  raw_hashes=(BLS JSON hash,)
  priority_reason=official value revision
  dedupe_key=<source+logical_event+revision+detector_version hash>

Job
  job_id=research:<signal id>
  step=research
  status=queued
  issue_id=<same issue>
  dedupe_key=<same signal dedupe>
  priority=<signal severity>
  raw_hashes=<pinned source raw>
```

S3는 queued job을 claim해 저장된 issue/signal/fact/raw reference를 입력으로 사용해야 한다. source를 다시 호출하거나 사용자의 질문을 기다리지 않는다. S2 worker가 analysis handler 없이 실행되면 job은 queued로 남고 감시만 계속된다.

## 검증

| 구분 | 정확한 명령/입력 | 결과·분모 | 판정 |
|---|---|---|---|
| code_check | Python 3.12.2 `pytest tests/research/test_collect.py tests/research/test_detect.py tests/research/test_worker.py tests/research/test_store.py tests/research/test_asof.py -q -p no:cacheprovider` | **26/26 pass** | 통과 |
| code_check | Python 3.12.2 `ruff check src/warroom/research tests/research --no-cache` | pass | 통과 |
| code_check | Python 3.12.2 `mypy --no-incremental src/warroom/research` | success, 6 files | 통과 |
| regression | legacy storage/artifact/snapshot/core-model/normalize/FRED/cron/checkpoint tests | **24/24 pass** | 통과 |
| live_check | production BLS adapter, temp SQLite/raw store | success; 64 facts, 2 raw, watermark `2026-08-01`, cleanup success | BLS API만 통과 |
| live_check | BLS release HTML | HTTP 403 twice | 미통과, fallback 없음 |
| live_check | FRED/OpenDART/ECOS/KOSIS | 모두 HTTP 200; DART financial 229행→187 fact | 통과 |

필수 fixture에는 OpenDART 101개 pagination·복수 ZIP member·정정, timeout/429, 정상 empty, 저장 실패 cursor 불변, key redaction, duplicate/revision/backfill/stale, percent/bp/FX, 표본 부족, issue version/expiry, source 장애 격리, restart recovery, atomic claim, 두 worker 차단, 장기 job 중 heartbeat/collection이 포함된다.

## 변경된 저장 계약

- Research SQLite schema version은 2다. `signals`, `issues`, `source_health`, `worker_lock`을 추가했고 기존 `jobs`에 step/attempt/retry/issue/dedupe/priority/lease columns와 claim index를 migration으로 추가했다.
- `append_facts([], watermark=...)`도 정상 empty 수집의 cursor를 전진시킨다. 실패 transaction은 이전 cursor를 유지한다.
- `record_signal_bundle`은 signal+issue+job을 한 transaction에 저장한다. 같은 dedupe key는 아무것도 추가하지 않는다.
- `claim_next_job`과 `recover_interrupted_jobs`가 재시작 계약이다. process lock은 한 SQLite 저장소당 worker 하나만 허용한다.

## 남은 일과 재시작 조건

S2의 코드·fixture·BLS API live 경로는 끝났다. 아래 외부 조건이 충족되기 전에는 S2를 COMPLETE로 바꾸거나 S3를 시작하지 않는다.

1. `FRED_API_KEY` alias를 설정하고 DGS2/DGS10/T10Y2Y/DTWEXBGS의 actual JSON, units, realtime dates, series metadata/notes와 표시 권리를 대조한다.
2. BLS release HTML/PDF의 허용된 접근 경로를 확인하거나 403을 해소해 release bytes와 published timestamp를 검증한다.
3. 같은 명령으로 tests를 재실행하고 작은 FRED live smoke 결과를 이 문서에 추가한다.

재시작 요청 예시:

```text
S2.md와 results/S2-result.md를 읽고 BLOCKED_EXTERNAL 항목의 live 검증을 이어서 수행해줘. S3는 시작하지 마.
```

## 알려진 한계

- BLS API facts에는 정확한 release timestamp가 없어 `available_at=unknown`이다. API retrieval time을 발표시각으로 대체하지 않는다.
- FRED actual observation fields는 검증했지만 계열별 제3자 표시·재배포 권리는 공개 범위 결정 전에 계속 검토한다.
- OpenDART 목록과 financial actual schema는 검증했다. 정정 공시와 원 접수의 완전한 연결은 receipt 원문 계약을 추가할 때 다시 검증한다.
- worker는 단일 프로세스와 로컬 SQLite용이다. 분산 lease나 broker를 추가하지 않았다.

## 2026-09-18 blocker 해소 갱신

- `FRED_API_KEY`로 HTTP 200, DGS10 observation 2건과 `date/value/realtime_start/realtime_end`를 확인했다. FRED는 `live_verified=true`, `enabled=true`다.
- OpenDART 목록은 status 000, 2025 CFS 전체 재무는 229행을 반환했다. S4 normalizer가 이를 187 fact로 변환했다.
- ECOS `722Y001/0101000` 정책금리 624건과 KOSIS `DT_1J22001` CPI 80건을 typed fact로 수집했다. 두 source는 enabled다.
- BLS release HTML 403은 추정으로 우회하지 않는다. BLS API 값은 활성화하고 정확한 발표시각은 `unknown`으로 둔다.
