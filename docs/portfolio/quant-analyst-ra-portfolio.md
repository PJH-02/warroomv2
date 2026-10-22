# Quant Analyst Research System — RA 포트폴리오 기록

## 문제와 결과물

여러 자산의 macro release, 공시, 재무제표와 시장 변동을 사용자 질의 없이 감지한다. 시스템은 raw source → point-in-time fact → deterministic metric → chart → versioned report의 근거 사슬을 저장한다. AI는 검증된 packet의 해석과 반증 검토에만 쓰며, 숫자·차트·게시 순서는 코드가 통제한다.

현재 공개 가능한 증거는 fixture 기반 deterministic pipeline, FRED/OpenDART/ECOS/KOSIS 실응답 계약, 두 LLM provider 연결, 프런트엔드 build/browser와 24시간 가속 replay다. 실자료 기반 수익률 우위, LLM 해석 품질 우위, 실제 8~12주 운영 성과는 아직 주장하지 않는다.

```mermaid
flowchart LR
  S[Official/market source] --> R[Compressed raw + SHA-256]
  R --> F[Typed PIT facts]
  F --> D[Signal + persistent job]
  D --> M[Deterministic metrics]
  M --> C[ChartSpec]
  C --> P[Atomic report version]
  P --> A[Read-only API / React report]
  M --> L[Sequential analyst → critic]
  L --> P
```

## 세 프로젝트에서 가져온 것

| 원 프로젝트 | 유지한 자산 | 수정한 이유 | 제외한 부분 |
|---|---|---|---|
| `warroomv2` | FastAPI/React, Pydantic, SQLite, artifact checkpoint, 기존 chart UX | autonomous research는 worker 한 곳에서 실행하고 API는 read-only로 제한 | 기존 multi-agent debate의 직접 POST 실행 경로 |
| `mirae_ai_hackathon` | Decimal 기반 수치 parsing, fixture mismatch를 명시하는 태도 | 숫자 근거를 entity·period·unit·source와 함께 강제 | 고정 문항, fixture가 항상 성공하는 backend |
| `dart_crawler` | OpenDART request/XBRL mapping과 CFS/OFS 구분 경험 | filing vintage·기간·정정·locator를 typed fact로 보존 | latest-only/annual-only 저장과 import-time write side effect |

## 핵심 판단

- code가 CPI 추세, growth, yield spread, 관계/회계/규정 계산과 chart dataset을 먼저 만든다.
- `claim`은 metric/fact/period/unit/source/chart ID를 모두 가져야 하며 critic이 내용 hash와 packet hash를 검토한다.
- LLM 호출은 process-wide 1개다. 기본 analyst→critic 2회, 의미 수정이 필요할 때만 최대 4회다.
- timeout은 remote 결과가 불명하므로 다른 key로 즉시 재발행하지 않는다.
- report artifact, validated manifest, latest pointer는 한 SQLite transaction으로 게시한다.
- correction은 이전 version을 덮어쓰지 않고 immutable version으로 연결한다.

## 재현 명령

```powershell
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy -m pytest tests/research -q -p no:cacheprovider
& $researchPy -m ruff check src/warroom/research scripts/evaluate_research.py tests/research --no-cache
& $researchPy -m mypy --no-incremental src/warroom/research scripts/evaluate_research.py
& $researchPy scripts/evaluate_research.py --help
& $researchPy scripts/verify_live_contracts.py
& $researchPy scripts/benchmark_research.py --hours 24 --history 120
```

`scripts/evaluate_research.py`는 별도로 보관한 case definition과 run result를 입력으로 받아 split별 assessment, mutation denominator, prompt/code version 및 stable input/output hash를 가진 manifest를 만든다. 기본 development와 holdout은 논리 event group을 공유할 수 없다.

## 평가와 전진 기록

- S0는 40 development / 20 holdout의 60-case coverage catalog를 정의했다. raw, independent answer, expected chart, forbidden claim은 아직 실자료로 완성되지 않았다.
- S7 evaluator는 `not_evaluated`를 failure나 pass로 섞지 않고 mutation을 별도 분모로 집계한다.
- `forward_registrations`는 report version, target, horizon, baseline을 outcome 이전에 immutable하게 저장한다. outcome은 정확히 같은 version/target/horizon에만 붙는다.
- human blind pairwise review와 live LLM A/B/C/D 비교는 pending이다. 자체 critic 점수로 대체하지 않는다.

## 확인된 실패와 다음 개선

| 항목 | 현재 처리 | 다음 증거 |
|---|---|---|
| raw/API/LLM live 검증 | FRED/OpenDART 계약, ECOS 정책금리 624 fact, KOSIS CPI 80 fact와 primary/NVIDIA 최소 호출 통과 | 장기 quota·429/Retry-After·schema drift 관측 |
| KRX 및 정책 대상 | rule engine은 final+official+validated package만 실행 | KRX key와 최종 조문 raw/hash/human validation |
| frontend | 27 tests, TypeScript, Vite build, 624px browser/API 통과 | 장기 polling과 1440px 시각 회귀 |
| 운영 성능 | 96-job 가속 replay, source fairness, p50/p95, concurrent reads, cold archive restore | 실제 24시간 wall-clock·절전/kill·장기 storage growth |
| 품질/예측 | synthetic evaluator smoke만 통과 | 20 sealed cases, 독립 사람 평가, 8~12주 forward observation |

세부 실행 결과는 [S7-result.md](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/results/S7-result.md)에, 단계별 증거는 `docs/quant-analyst-execution/results`에 남긴다.
