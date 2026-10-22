# S6 로컬 운영 runbook

이 runbook은 로컬 SQLite research store, 읽기 전용 report API, live 계약 smoke, 가속 replay와 raw archive 복구 절차다. live 명령은 명시적으로 실행할 때만 외부 source/LLM을 호출한다.

## 시작과 상태 확인

PowerShell에서 고정 Python을 사용한다.

```powershell
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy -m uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

위 API는 기본값으로 기존 세션 경로를 열며, autonomous research 보고서는 이미 worker가 검증·게시한 결과만 `GET /api/reports`, `GET /api/reports/{report_id}`, `GET /api/reports/{report_id}/charts`에서 읽는다. 로컬 autonomous profile을 시험할 때는 application factory에 `autonomous_research=True`를 넘겨 `POST /api/analyst-runs`가 409로 막히는지 확인한다.

worker는 아래 명령으로 실행한다. 기본 DB는 API와 동일한 `.warroom/metadata.sqlite3`다. `--once`는 현재 수집 주기와 생성된 report job을 끝낸 뒤 종료하며, 옵션이 없으면 계속 감시한다. `--source BLS`처럼 하나만 선택할 수 있다. 현재 활성화된 BLS·FRED·ECOS·KOSIS만 수집하며 KRX·OpenDART·정책 소스는 설정상 비활성이다.

```powershell
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy scripts/run_research_worker.py --once
& $researchPy scripts/run_research_worker.py
```

한 프로세스만 실행한다. 같은 SQLite 경로에 두 번째 `ResearchWorker.tick()`을 실행하면 `WorkerAlreadyRunningError`가 나야 한다. 정상 종료는 `worker.close()`로 lock을 해제한다. 비정상 종료 뒤 첫 `tick()`은 `RUNNING` job을 `RETRYING`으로 돌리고 lease를 제거한다. remote LLM의 timeout은 원격 완료 여부가 불명이므로 자동 재발행하지 않고 S5 checkpoint의 `WAITING_RETRY`를 따른다. 최초 수집의 기준 보고서는 `baseline_snapshot`으로 표기하며 신규 공식 발표로 표시하지 않는다.

## 백업과 복원

프로세스를 멈춘 상태에서 DB와 raw 디렉터리를 한 단위로 복사한다. raw 객체는 manifest의 SHA-256로 검증되므로 DB만 또는 raw만 복원하면 안 된다.

```powershell
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Copy-Item -LiteralPath .warroom\metadata.sqlite3 -Destination ".warroom\backup-$stamp.sqlite3"
Copy-Item -LiteralPath .warroom\raw -Destination ".warroom\raw-backup-$stamp" -Recurse
```

복원 뒤에는 고정 fixture 검증과 `ResearchStore.get_raw(raw_hash)` hash 검증을 실행한다. backup raw를 덮어쓰는 복원은 운영자가 명시적으로 선택하는 작업이므로 이 문서는 자동 명령을 제공하지 않는다.

## 저장 공간과 GC

`ResearchStore.storage_usage()`으로 unique gzip raw bytes를 보고, `CapacityPolicy`의 soft/hard 기본값 80%/90%에서 각각 disposable cache 정리 후보 검토와 대형 backfill 지연을 선택한다. raw evidence, snapshot, report, 진행 job은 보존한다.

`ResearchStore.prune_orphan_raw()`는 먼저 dry-run candidate hash를 반환한다. `dry_run=False`는 SQLite manifest에 없는 crash 잔여 gzip만 transaction 안에서 재검사 뒤 지운다. report/raw evidence GC가 아니며, manifest-backed 파일은 이 명령의 후보가 아니다.

`ResearchStore.archive_raw(raw_hash, archive_root, evict_local=True)`는 hot raw를 archive에 복사하고 decompressed SHA-256를 확인한 뒤에만 hot copy를 비운다. `get_raw`는 hot copy가 없으면 검증된 archive를 읽는다. `restore_archived_raw(raw_hash)`는 같은 hash를 확인하고 canonical hot path를 복원한다. archive root는 DB·hot raw와 함께 백업 대상에 포함해야 한다.

## 장애 분류와 재개

| 위치 | 저장된 상태 | 재개 동작 |
|---|---|---|
| raw write 전/manifest 전 | raw orphan 가능 | manifest 없는 gzip만 dry-run 후 정리 |
| fact commit 전 | cursor 불변 | 같은 source cursor 재수집 |
| fact/cursor commit 후 | fact와 watermark 함께 존재 | idempotent append, 새 fact만 탐지 |
| code analysis/chart 전 | snapshot 보존 | 같은 job과 snapshot으로 분석 재개 |
| LLM timeout | checkpoint에 불명 상태 | provider 확인 또는 Retry-After 후 재개; 다른 key 즉시 사용 금지 |
| artifact/manifest/pointer 전 | SQLite transaction rollback | reader에게 report version 비노출, 같은 job 재실행 |
| pointer commit 후 | immutable report version | 같은 job은 같은 payload만 idempotent 반환; correction은 다음 version으로 연결 |

## 가속 replay와 성능 측정

가속 replay는 24시간 분량의 4-source schedule을 짧게 재생해 ingest, queue, analysis/chart/publication, concurrent reader, memory와 cold archive restore를 측정한다. 실제 24시간 무인 운영·절전·network 장애를 이 수치로 대체하지 않는다.

```powershell
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy -m pytest tests/research/test_report.py tests/research/test_publishing.py -q -p no:cacheprovider --durations=0
& $researchPy scripts/benchmark_research.py --hours 24 --history 120
```

## Live 계약 smoke

출력은 HTTP status, row/token count, model ID와 schema 판정만 포함하며 credential, query URL, raw payload, 생성문은 출력하지 않는다.

```powershell
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy scripts/verify_live_contracts.py
& $researchPy scripts/verify_live_contracts.py --include-llm
& $researchPy scripts/verify_live_contracts.py --only OpenDART
```

OpenDART financial smoke는 실제 응답이 생략하는 `fs_div`와 `thstrm_dt`를 요청 scope와 정확한 filing period로 보충하고 BS/IS/CIS/CF/SCE를 정규화한다. 이 smoke의 고정 삼성전자 2025 기간은 schema 계약 검사용이며 운영 수집의 period discovery를 대신하지 않는다.

## 키·자료 부족 대응

`.env` loader는 export되지 않은 `.env` alias만 process environment에 채우며 값을 출력하지 않는다. FRED/DART/ECOS/KOSIS 및 primary/NVIDIA LLM alias와 최소 live contract는 확인됐다. KRX alias는 존재하지만 KRX 개별 API 호출은 HTTP 401이고 구성종목 이력은 별도 자료이므로 KRX 수집은 보류한다. OpenDART는 조회 계약이 검증됐어도 정기 재무 수집의 정확한 기간·계정 매핑이 완성되지 않아 비활성이다. API 401/403, schema change, quota/429, raw rights 문제는 source를 disabled 또는 deferred로 남기며 fixture를 성공 응답으로 바꾸지 않는다.

FRED는 `observation_start=2025-01-01`과 최대 최근 3년의 실시간 빈티지 범위로 요청한다. 이는 FRED JSON의 2,000 빈티지 날짜 상한을 피하면서 최근 자료의 정정 이력을 보존하기 위한 경계다. 과거 전체 PIT 재구성 범위를 주장하지 않는다. BLS 2025년 10월 CPI 결측처럼 공식 데이터에 빈 기간이 있으면 월간 계산은 이후 연속 구간만 사용하고 `partial_reasons`에 한계를 남긴다. FRED 휴일 결측은 보간하지 않고 유효 관측치끼리의 변화로 계산한다.
