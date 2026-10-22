# S7 실행 결과

- 상태: **BLOCKED_EXTERNAL**
- 시작/종료 시각: 2026-09-18 KST
- 코드 상태: 기준 commit `377f97acbada37e695731f53572f2a68d5dac888` 위 미커밋 S0~S7 작업. commit은 생성하지 않았다.

## 상태 분리

| 영역 | 상태 | 근거 |
|---|---|---|
| offline_evaluation | **IN_PROGRESS** | split/leakage, deterministic result checks, mutation denominator, input/output hash manifest와 CLI smoke replay를 구현했다. S0의 60-case catalog는 raw·독립 정답 fixture가 없어 20 holdout 평가를 아직 실행하지 못했다. |
| live_llm_quality/human_review | **BLOCKED_EXTERNAL** | primary/NVIDIA 최소 live 호출은 통과했다. 독립 case 기반 품질 비교와 human blind review가 0건이다. |
| forward_observation | **IN_PROGRESS** | `forward_registrations`/`forward_outcomes`의 immutable target·horizon 저장 계약을 구현했다. 실제 worker 시작 시각, 8~12주 경과, real report/outcome 표본은 없다. |

## 완료한 업무

- **S7-A4/A5:** [evaluation.py](C:/Users/박제형/Desktop/warroomv2/src/warroom/research/evaluation.py)는 development/holdout event-group leakage, duplicate case ID, raw/metric/chart/report-state/forbidden-claim mismatch를 검사한다. `not_evaluated`는 pass/fail 분모와 구분하며 mutation detected/missed/unassessed도 별도로 집계한다.
- [evaluate_research.py](C:/Users/박제형/Desktop/warroomv2/scripts/evaluate_research.py)는 독립 case JSON과 별도 run JSON을 받고, split·code version·prompt hashes·input/output SHA-256 manifest를 생성한다. collector, LLM, prompt 호출은 하지 않는다.
- **S7-C1/C3 준비:** `ResearchStore` schema v5는 immutable `forward_registrations`와 target/horizon-matched `forward_outcomes`를 저장한다. 설명-only report에는 outcome을 사후 연결할 수 없다.
- **S7-C4:** [RA 포트폴리오 문서](C:/Users/박제형/Desktop/warroomv2/docs/portfolio/quant-analyst-ra-portfolio.md)에 구조, 세 donor의 이식 근거, 재현 명령, 현재 증거와 실패·한계를 정리했다.

## 검증

| 구분 | 정확한 명령/입력 | 결과·분모·소요시간 | 증거 |
|---|---|---|---|
| S7 evaluator/store/AI boundary | `Python312\\python.exe -m pytest tests/research/test_evaluation.py tests/research/test_store.py tests/research/test_code_pipeline.py tests/research/test_llm_review.py tests/research/test_llm_budget.py -q -p no:cacheprovider` | **15/15 pass**, 5.42s | command output |
| evaluator/store focused rerun | `Python312\\python.exe -m pytest tests/research/test_evaluation.py tests/research/test_store.py -q -p no:cacheprovider` | **10/10 pass**, 3.12s | command output |
| CLI contract | `Python312\\python.exe scripts/evaluate_research.py --help` | pass | command output |
| offline replay smoke | one synthetic development case, separate case/run JSON, fixed `2026-09-18T00:00:00+00:00` | 1 pass; 1 detected mutation; input/output hash emitted | command output; synthetic control only |
| lint/type targeted | `ruff check src/warroom/research scripts/evaluate_research.py tests/research/test_evaluation.py --no-cache`; `mypy --no-incremental src/warroom/research scripts/evaluate_research.py` | pass; 17 source files type-clean | command output |
| research full regression | `Python312\\python.exe -m pytest tests/research -q -p no:cacheprovider` | **89/89 pass**, 27.11s | command output |

## 변경된 계약과 다음 단계 영향

- evaluator input과 generated run result는 분리한다. system output을 answer key로 재사용하지 않으며 holdout logical event는 development case와 공유할 수 없다.
- `EvaluationManifest`는 raw를 복제하지 않고 raw hashes·prompt hashes·code version·stable input/output hashes를 기록한다.
- forward outcome은 report version의 immutable registration을 통과해야 하며, 임의 confidence를 probability나 performance target으로 바꾸지 않는다.

## 남은 일과 다음 run

1. S0 catalog의 각 60 case에 official/synthetic raw, as-of, independent calculation, expected chart, forbidden claims와 limit을 만들고 hash를 고정한다. prompt tuning에 열면 해당 holdout을 development로 옮기고 replacement holdout을 만든다.
2. 20 sealed cases에서 code-only/analyst/analyst+critic을 같은 packet·budget·output-length로 비교한다. 핵심 fact/time error 0, numerical lineage 100%, critical mutation detection 90% 이상, human citation support 95% 이상이라는 목표는 아직 측정값이 아니다.
3. 최소 20 blind pairwise human review를 모델/flow 이름 없이 수행한다. 사람 평가가 없으면 `human_review=pending`으로 유지한다.
4. 실제 worker run을 시작하기 전에 report/version/target/horizon/baseline/metric을 등록하고, 8~12주 동안 지연·오탐·누락·중복·LLM wait·차트 오류·storage growth·복구를 관찰한다.
5. S2·S3·S6 blocker와 provider 연결은 해소했다. KRX/정책/PIT 자료 blocker는 S4에서 유지한다.

## 알려진 한계

- synthetic smoke는 60-case quality, live LLM quality, economic usefulness, forecast performance, AI debate value 또는 실제 운영을 증명하지 않는다.
- raw fixture와 independent answer가 아직 없으므로 40/20 split은 catalog 수준이고 sealed evaluation result가 아니다.
- frontend browser/typecheck/build은 이후 통과했다.

## 2026-09-18 blocker 해소 갱신

- primary/NVIDIA live 연결은 통과했다. 이는 quality metric이나 AI debate 가치의 증거가 아니다.
- S7에 남은 것은 독립 60 case/20 holdout, 최소 20회 blind human review와 8~12주 forward observation뿐이다.
