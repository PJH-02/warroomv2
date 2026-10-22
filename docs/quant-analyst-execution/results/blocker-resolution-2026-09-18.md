# 비사용자 blocker 해소 기록 — 2026-09-18

이 문서는 S0~S7 결과 문서에 남아 있던 실행환경·회귀·실응답·프런트엔드·운영 검증 blocker를 현재 코드와 실제 실행 증거로 다시 판정한다. API key 값, 요청 URL의 query, 원문 payload, LLM 생성문은 기록하지 않았다.

## 해소한 blocker

### Python 전체 회귀와 정적 검사

- 자율형 연구 모드에서 제외한 일반 뉴스 source를 요구하던 legacy API/integration test를 현재 계약에 맞췄다.
- prompt roster 호환 test와 strict test fixture typing을 수정했다.
- 전체 Python test, Ruff, mypy를 프로젝트 전체 범위로 다시 실행한다. 최종 수치는 이 문서의 마지막 검증 표에 고정한다.

### 프런트엔드

- 기존 lockfile만 사용해 의존성을 설치했고 새 package를 추가하지 않았다.
- Node 테스트 27개, TypeScript typecheck, Vite production build를 통과했다.
- FastAPI가 production build와 `/api/reports`, `/api/research/status`, snapshot API를 같은 origin에서 제공하는 상태로 실제 브라우저를 열었다.
- 624px 폭에서 report view, tab 전환, world snapshot, source/status 요청을 확인했고 browser console error는 0건이었다. Vite preview 단독 실행은 `/api`를 제공하지 않으므로 통합 검증에 사용하지 않는다.

### 공식 source와 OpenDART 실응답

`scripts/verify_live_contracts.py`는 secret-safe status/schema만 출력한다.

| Source | 실제 결과 | 코드 판단 |
|---|---|---|
| FRED | HTTP 200, observations 2건, date/value/realtime fields 확인 | live verified, BLS와 함께 enabled |
| OpenDART 목록 | HTTP 200, provider status 000 | pagination/list 계약 유지 |
| OpenDART 재무 | 삼성전자 2025 CFS 229행 → 187 `FinancialFact` | 응답에 없는 `fs_div`·`thstrm_dt`를 추정하지 않고 요청 scope와 filing period를 명시적으로 주입. 실제 `SCE`를 계약에 추가 |
| ECOS | HTTP 200, 정책금리 624 fact | `722Y001/0101000` typed adapter enabled; path credential은 manifest에 저장하지 않음 |
| KOSIS | HTTP 200, CPI 80 fact | `DT_1J22001`, item `T`, classifiers `T10/0` typed adapter enabled; 수정일 vintage 보존 |
| BLS release HTML | 직접 요청 HTTP 403 | 값 API는 사용하되 정확한 release timestamp는 `unknown`; retrieval time으로 대체하지 않음 |

OpenDART 실제 응답은 `fs_div`와 `thstrm_dt`를 제공하지 않으며 `SCE`를 포함했다. 정규화 함수는 호출자가 정확한 연결/별도 범위와 statement별 기간을 전달하도록 바꿨고, 빠진 값은 사업연도나 report code로 추정하지 않는다.

### LLM provider와 두-key 제약

- primary provider: `glm-4.5-flash`, 최소 strict JSON 호출 통과, 총 95 tokens.
- NVIDIA provider: 폐기된 기본 ID `z-ai/glm5`를 현재 제공 모델 목록에 맞춰 `z-ai/glm-5.3-flash`로 교체했고 최소 strict JSON 호출을 통과했다(106 tokens).
- analyst→critic→조건부 revision→critic recheck는 process-wide 단일 lane에서 순차 실행한다. 두 API key가 동시에 실행 가능하다고 가정하지 않는다.
- 실연결은 확인했지만 analyst 품질 우위는 독립 case와 blind human review 전에는 주장하지 않는다.

### Queue, replay, 동시 읽기와 저장공간

- `Job.source_id`와 source별 마지막 dispatch 시각을 이용해 한 source가 queue를 독점하지 않도록 했다.
- 같은 issue의 새 correction이 들어오면 이전 `QUEUED`/`RETRYING` job을 `CANCELLED`로 남기고 최신 job만 활성화한다. 이미 실행 중인 job은 건드리지 않는다.
- 24시간 가속 fixture replay에서 4 source × 120 observations, 96 jobs를 처리했다. 첫 dispatch round는 source별 공정했고 queue는 0, report는 96개였다.
- 최종 재실행 계측값: ingest p50/p95 36.088/36.931ms, queue 10.775/12.598ms, analysis-chart-publish 59.981/64.978ms, concurrent read 5.813/9.247ms, peak Python memory 3,909,481 bytes. 한 번의 fixture run 수치이며 SLA가 아니다.
- raw gzip을 cold archive로 복사할 때 decompressed SHA-256를 확인한다. hot copy를 비운 뒤에도 `get_raw`가 검증된 archive를 읽고, restore가 canonical hot path를 복원한다. 손상 archive는 거부한다.

## 남은 blocker

아래 항목은 코드로 대체할 수 없는 사용자·권한·독립자료·시간 조건이다.

1. `KRX_API_KEY`와 해당 dataset 사용 권한. 키 없이 실제 전종목 universe·시장 데이터 adapter를 검증할 수 없다.
2. 저PBR 등 실제 제도 적용 전 최종 KRX 규정 원문을 raw/hash/조항 locator로 저장하고 독립적으로 검토하는 절차. 잠정안을 최종 규정처럼 하드코딩하지 않는다.
3. survivorship bias를 막는 PIT universe, corporate action, delisting, total-return 자료의 사용 가능 source 결정. ECOS/KOSIS macro adapter로 대체할 수 없는 시장자료 조건이다.
4. 독립 60개 평가 사례와 20개 sealed holdout의 정답·금지 주장·mutation, 최소 20회 blind human pairwise review.
5. 실제 worker를 대상으로 한 8~12주 forward observation. 24시간 가속 replay는 운영시간 경과를 대체하지 않는다.

BLS 발표문 HTTP 403과 1440px 화면 캡처 부재는 현재 파이프라인을 중단시키지 않는다. 전자는 공표 시각 정확도 제한으로 명시했고, 후자는 build·typecheck·좁은 화면 실제 검증과 CSS 계약으로 관리한다.

## 재현 명령

```powershell
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy scripts/verify_live_contracts.py
& $researchPy scripts/verify_live_contracts.py --include-llm
& $researchPy scripts/benchmark_research.py --hours 24 --history 120
& $researchPy -m pytest tests -q -p no:cacheprovider
& $researchPy -m ruff check src apps/api tests scripts --no-cache
& $researchPy -m mypy --no-incremental src apps tests scripts
```

프런트엔드는 `apps/web`에서 lockfile 설치 후 `node_modules/typescript/bin/tsc --noEmit`, `node scripts/test.mjs`, `node_modules/typescript/bin/tsc -b`, `node_modules/vite/bin/vite.js build` 순서로 검증한다.

## 최종 검증

- Python: **267 passed**; Ruff all checks passed; mypy **178 source files** clean.
- Frontend: Node **27 passed**; TypeScript `--noEmit`과 project build 통과; Vite **614 modules** production build 통과.
- OpenDART live: HTTP 200; financial 229 rows → 187 normalized facts. ECOS 624 policy-rate facts와 KOSIS 80 CPI facts도 typed adapter로 통과.
- 가속 replay: 96/96 jobs, first-round source fairness true, queue empty, reports 96, archive/restore 통과.
