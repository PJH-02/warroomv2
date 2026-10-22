# S6 실행 결과

- 상태: **COMPLETE** (2026-09-18 accelerated replay·cold archive 재검증 반영)
- 시작/종료 시각: 2026-09-18 KST
- 코드 상태: 기준 commit `377f97acbada37e695731f53572f2a68d5dac888` 위 미커밋 S0~S6 작업. commit은 생성하지 않았다.

## 완료한 업무

- **S6-01/02:** `ResearchWorker`의 job handler 예외는 `max_job_attempts`(기본 3)를 넘으면 `FAILED`로 끝나며, 그 전에는 5분 뒤 `RETRYING`으로 남는다. 재시작의 `RUNNING → RETRYING`, SQLite singleton lock, heartbeat 중 장기 job과 source collection은 기존 회귀와 함께 검증했다. timeout처럼 remote LLM 완료 여부가 불명인 상태는 S5 checkpoint 정책을 유지한다.
- **S6-04/08:** `publish_report_once`의 검증→artifact→latest pointer 단일 SQLite transaction과 S3의 immutable version/correction 계약을 유지했다. 미완성 chart는 report를 공개하지 못하고, 완전 artifact의 재시행에서만 첫 version이 보이도록 S6 test를 추가했다. API/UI의 기존 report cursor/version/chart dataset 계약은 변경하지 않았다.
- **S6-05/06:** `storage_usage()`는 unique gzip raw의 object count와 compressed bytes를 계속 제공한다. 새 `prune_orphan_raw()`는 manifest 없는 crash 잔여 raw만 dry-run 목록화하고, 실제 삭제 직전 SQLite manifest를 재검사한다. snapshot/report/job 근거 raw를 TTL로 삭제하지 않는다.
- **S6-07:** `CapacityPolicy`/`decide_capacity`는 제한 미설정→normal, soft→disposable cache cleanup, hard→large backfill deferred 순서를 결정한다. evidence raw 삭제를 권하지 않는다. 실제 source batch의 크기 추정·cold archive는 live source 계약 뒤 연결한다.
- **S6-10:** [S6-runbook](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S6-runbook.md)에 local API 시작, worker 복구, backup boundary, manifest-only orphan GC, capacity 대응과 fixed-fixture 측정 조건을 기록했다.

## 검증

| 구분 | 정확한 명령/입력 | 결과·분모·소요시간 | 증거 |
|---|---|---|---|
| S6 recovery/publish + 관련 회귀 | `Python312\\python.exe -m pytest tests/research/test_recovery.py tests/research/test_retention.py tests/research/test_capacity.py tests/research/test_publishing.py tests/research/test_worker.py tests/research/test_report.py tests/research/test_research_api.py -q -p no:cacheprovider` | **16/16 pass**, 10.34s | test output |
| research full regression | `Python312\\python.exe -m pytest tests/research -q -p no:cacheprovider` | **84/84 pass**, 26.87s | command output |
| lint | `Python312\\python.exe -m ruff check src/warroom/research tests/research --no-cache` | pass | command output |
| type | `Python312\\python.exe -m mypy --no-incremental src/warroom/research` | success, 15 source files | command output |
| full Python baseline | `Python312\\python.exe -m pytest tests -q -p no:cacheprovider` | **250 pass, 3 legacy fail** | below |
| full lint/type baseline | `ruff check src apps/api tests --no-cache`; `mypy --no-incremental src apps tests` | 5 pre-existing ruff errors; 47 test-fixture typing errors. changed research source has no type errors | command output |
| live/replay/performance | source/LLM smoke와 24h accelerated replay | 96/96 jobs, fair first round, queue 0, 96 reports | 통과; wall-clock 운영은 S7 |

## 변경된 계약과 다음 단계 영향

- `ResearchWorker(max_job_attempts=3)`가 job handler의 무한 retry를 막는다. terminal failure의 `result_ref`는 안전한 exception class name만 저장한다.
- `ResearchStore.prune_orphan_raw(dry_run=True)`는 manifest 존재 여부만 GC 경계로 삼는다. 실 evidence retention policy나 cold archive 기능으로 해석하면 안 된다.
- `CapacityPolicy`는 S6 초기 판단 함수다. 외부 source가 backfill size estimate와 deferred status를 제공하기 전에는 worker가 임의의 실수집을 취소하지 않는다.

## 남은 일과 다음 run

- 외부 조건: FRED/DART/ECOS/KOSIS actual response, KRX credential, provider model/quota/Retry-After 및 frontend dependency 검증이 아직 없다. `.env` alias는 runtime에서 인식되지만 값과 live 호출 결과는 기록하지 않았다.
- S6-03/09의 하루 가속 replay, source별 fair backlog, actual collection/detection/AI p50/p95, concurrent reader, memory/file/token 측정은 real source contract와 worker entrypoint가 준비된 뒤 수행한다. fixture test 시간은 운영 성능 수치가 아니다.
- S6-07의 cold archive는 hash restore 시험과 real storage pressure가 있어야 구현한다.
- 재시작 시 [S6.md](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S6.md), 이 결과, [S6-runbook](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S6-runbook.md), `STATE.md`를 읽고, S7은 사용자가 명시적으로 요청할 때만 시작한다.

## 알려진 한계

- 24시간 가속 replay는 실제 절전/kill, 네트워크 집중, LLM remote cancellation 또는 24시간 wall-clock 무인 운영을 증명하지 않는다.
- frontend install/typecheck/build/browser와 전체 Python legacy test/lint/type blocker는 해소했다.

## 2026-09-18 blocker 해소 갱신

- 4 source × 120 observations와 96 jobs를 24시간 가속 replay로 처리했다. 첫 dispatch round의 source fairness, queue 0, report 96개를 확인했다.
- 최종 재실행에서 ingest p50/p95 36.088/36.931ms, queue 10.775/12.598ms, analysis-chart-publish 59.981/64.978ms, concurrent read 5.813/9.247ms, peak memory 3,909,481 bytes였다. 한 번의 fixture run 수치이며 SLA가 아니다.
- 동일 issue의 오래된 queued/retrying job을 취소하고 최신 correction을 유지한다. source별 마지막 dispatch를 사용해 backlog를 순환한다.
- cold archive copy/decompressed SHA-256 검증/hot eviction/transparent read/restore/corruption rejection을 구현하고 검증했다.
