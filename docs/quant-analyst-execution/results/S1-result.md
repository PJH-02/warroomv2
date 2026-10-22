# S1 실행 결과

- 상태: **COMPLETE**
- 시작/종료: 2026-09-17 18:20~18:36 KST
- 코드 상태: 기준 commit `377f97acbada37e695731f53572f2a68d5dac888` 위의 미커밋 S1 추가. 기존 legacy source/model/storage 파일은 변경하지 않았다.
- 작업 파일: `src/warroom/research/contracts.py`, `src/warroom/research/store.py`, `src/warroom/research/__init__.py`, `tests/research/` 및 S1 상태/결과 문서

## 완료한 업무

- **S1-01:** 기존 `SQLiteStore`에 저장한 legacy `Session`을 새 `ResearchStore` migration 뒤에도 읽는 회귀 test를 추가했다. 모든 새 fixture는 실제 API 응답이 아닌 합성 반례다.
- **S1-02~03:** 새 contract는 `frozen=True`, `extra="forbid"`, schema `1.0`을 사용한다. `Observation`과 `FinancialFact`는 `Decimal`, value status, unit, currency/scale, raw hash, source-record reference를 필수로 하며 `FinancialFact`는 CFS/OFS·statement·taxonomy·context·receipt·provider locator를 보존한다. `ReportingPeriod`는 instant와 duration을 섞지 않는다.
- **S1-04:** `put_raw`는 원본 bytes의 SHA-256을 압축 전 키로 계산하고 `gzip`으로 atomic 저장한다. 동일 bytes는 raw object 하나만 쓰고, retrieval마다 `SourceRecord` manifest를 별도로 쓴다. URL query의 `api_key`, `token`, `authorization` 등 credential key는 manifest 전에 제거한다.
- **S1-05:** SQLite v1 migration은 `raw_objects`, `source_records`, `facts`, `watermarks`, `snapshots`, `jobs`, `artifacts`를 추가한다. 기존 테이블을 삭제하거나 변경하지 않는다. reader/writer는 매 작업 새 connection, foreign key, 5초 busy timeout, write마다 `BEGIN IMMEDIATE`의 짧은 transaction을 쓴다.
- **S1-06:** `select_facts(mode=CURRENT)`는 revision key별 최신 vintage를, `HISTORICAL`은 `available_at <= as_of`의 최신 official vintage를, `RECORDED`는 `retrieved_at <= as_of`의 최신 시스템 vintage를 반환한다. provider가 날짜만 준 경우 `date`와 `TimePrecision.DATE`를 그대로 저장한다. strict historical mode는 date/unknown precision 자료를 반환하지 않아 판단 보류가 된다.
- **S1-07:** `append_facts(..., watermark=...)`는 source-record/raw-hash lineage 확인, fact insert, watermark advance를 한 transaction에 넣는다. 실패하면 watermark가 그대로다. snapshot, artifact/report, queued/running/retrying job의 raw hash를 pin하며 `max_storage_bytes`로 새 object write 전 기본 용량 검사를 한다. GC는 구현하지 않았다.
- **S1-08:** 소비 API signature는 아래와 같다.

```python
store.put_raw(payload, *, source_id, natural_key, source_url, provider_locator,
              rights_status, retrieved_at, response_status=200, source_record_id=None)
store.append_facts(facts, *, watermark=None)
store.select_facts(*, mode=AsOfMode.CURRENT, as_of=None, source_id=None,
                   entity_id=None, metric_id=None, strict_time_precision=False)
store.save_job(job); store.get_job(job_id)
store.save_artifact(artifact_or_report)
store.save_snapshot(snapshot_id, *, raw_hashes, fact_ids, created_at)
store.get_snapshot(snapshot_id)
```

`put_raw` returns `SourceRecord`; `append_facts` returns the insert count; `get_job` and `get_snapshot` return the saved object or `None`. Unknown source/raw references and conflicting duplicate IDs fail without advancing a watermark.

## 저장 layout과 fixture

```text
<research.sqlite parent>/
  research.sqlite
  raw/<sha256 first 2 chars>/<sha256>.gz
```

- Test raw fixture bytes: `b'{"series":"CPI","value":319.1}'`; its hash is calculated by production code before gzip and is verified after decompression.
- Vintages use one FRED-style natural key, same entity/metric/period/SA revision key, and values `319.1` (original), `319.4` (correction), `319.6` (later). Historical cutoff returns the original then correction; current returns the later vintage.
- Same numerical `1.2` for `KRX:005930` and `KRX:005380` remains two distinct revision keys. `missing` has `value=None`; observed zero has `Decimal("0")`.

## 검증

| 구분 | 정확한 명령/입력 | 결과·분모·소요시간 | 증거 경로 |
|---|---|---|---|
| code_check | Python 3.12.2 `pytest tests/research/test_contracts.py tests/research/test_store.py tests/research/test_asof.py -q -p no:cacheprovider` | **11/11 pass**, 1.57s | `tests/research/` |
| code_check | Python 3.12.2 `ruff check src/warroom/research tests/research --no-cache` | pass | new S1 paths |
| code_check | Python 3.12.2 `mypy src/warroom/research` | success, 3 files | new S1 paths |
| regression | Python 3.12.2 legacy SQLite/artifact/snapshot/core-model/normalize tests | **17/17 pass**, 0.82s | existing `tests/integration`, `tests/unit` |
| live_check | official API/live key | **not_run**; S1 has no collection and S0 found 0 configured aliases | S0 environment/source record |

The prior full-project baseline remains 167/170 pass with 3 unrelated pre-existing failures and ruff has 5 unrelated pre-existing errors, as recorded in `S0-result.md`; this step did not claim full-project clean status.

## 변경된 계약과 다음 단계 영향

- A fact can only be appended when its `source_record_id` exists and its `raw_hash` matches that manifest. S2 must call `put_raw` before constructing and appending facts.
- A date-only provider availability is represented as a `date`, never a synthetic exact release time. S2 must set `TimePrecision.DATE` or `UNKNOWN` faithfully; it must not infer `TIMESTAMP`.
- Facts are append-only vintages by `fact_id`; a retry with identical serialized content is idempotent and a same ID with changed content is rejected. Corrections require a new fact ID/source manifest while retaining the same revision key.
- Current and two as-of query modes are deliberately separate. S2 collectors must provide `available_at` when official timing is known, always provide real `retrieved_at`, and keep availability unknown when unavailable.
- `ResearchStore` is a separate core from legacy `SQLiteStore` and `FileSystemArtifactStore`. S2 imports only `warroom.research` for collection persistence.

## 남은 일과 다음 run

- 다음에 실행할 체크리스트 ID: S2-01부터. S2는 이 run에서 시작하지 않았다.
- 외부 조건: BLS/FRED live source URL/API response, release time, rate limit, rights and API-key availability remain unverified. Those are S2 live checks, not fixture success.
- 재시작 시 읽을 파일/실행 명령:

```text
C:\Users\박제형\Desktop\warroomv2\docs\quant-analyst-execution\S2.md를 읽고 S2 업무와 S2 test를 수행해줘.
results/S0-result.md와 results/S1-result.md의 source, raw, time-precision, as-of, watermark 계약을 적용해줘.
S3는 시작하지 마.
```

## 알려진 한계

- S1은 수집기, scheduler, live BLS/FRED access, analysis/chart/report UI, LLM을 구현하거나 호출하지 않았다.
- Capacity check is a local configured compressed-object limit; filesystem free-space telemetry and garbage collection are S6 scope.
- Legacy session/artifact schema remains readable but is not automatically migrated into research facts. A semantic legacy-data import needs an explicit source mapping in a later step.
