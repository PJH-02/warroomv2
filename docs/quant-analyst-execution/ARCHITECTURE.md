# 실행 구조 — 품질 기준을 유지한 단순화안

상태: 개발에 적용할 설계. 아직 구현·성능 검증을 완료한 결과는 아니다.

기존 [상세 계획](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-development-plan-2026-09-17.md)은 경제적 분석·데이터·이식 근거 사전으로 보존한다. **프로세스, 코드 배치, 기본 AI 호출 수, 단계별 실행 방식은 이 문서와 S0~S7 작업 파일을 따른다.** 상세 계획의 옛 하위 패키지를 모두 만들 필요는 없다.

## 1. 필요한 것은 네 덩어리다

```mermaid
flowchart LR
    W[연구 worker 하나\n감시·수집·분석·AI 검토·게시] --> D[SQLite + 압축 원본]
    D --> A[기존 FastAPI\n리포트·차트·상태 조회]
    A --> U[기존 React + D3\n자동 갱신 리포트]
```

worker는 별도 서비스들을 조율하는 플랫폼이 아니라 하나의 Python 프로그램이다. 감시 loop가 자료·신호를 수집하고, 등록된 함수 순서로 분석하며, 필요한 경우 AI 검토 후 결과를 게시한다. API와 프런트엔드는 기존 것을 확장한다. 분석 프로세스 수와 데이터 저장 경로를 늘리지 않는다.

| 기존 계획의 분리 | 초기 구현에서 합칠 곳 | 유지할 책임 |
|---|---|---|
| monitoring + ingestion + normalization | `collect.py`, `detect.py` | source별 증분 수집·정규화·시점·신호 판정 |
| data + snapshot + artifact + retention | `store.py` | 불변 원본·vintage·짧은 transaction·보존/용량 |
| planning + DAG + 여러 registry | `analyze.py`의 명시적 함수 조합 | 입력 전제·지원 연산·검증된 recipe·실패 사유 |
| analytics + findings | `analyze.py`의 순수 함수 | 산식·통계·회계·규정과 경제적 발견 |
| evidence + verification + reporting + visualization 명세 | `report.py` + `contracts.py` | claim/metric 연결·차트·단위·검사·게시 구성 |
| analyst + critic + 별도 writer | `llm_review.py` | 분석 1회·검토 1회, 조건부 수정 1회 |
| scheduler + dispatcher + workflow 서비스 | `worker.py` | 감시 진행·영속 job·AI 실행권·복구 |
| 실행 중 평가 서비스 | `tests/research`와 평가 CLI | 품질 평가를 운영 호출과 분리 |

초기 파일은 `src/warroom/research/{__init__,contracts,store,collect,detect,analyze,report,llm_review,worker}.py`다. `__init__.py`를 제외한 핵심 파일 8개는 출발점이며 상한이 아니다. S4에서 회계·관계 분석이 독립적으로 커지면 그때 실제 기능 단위로 분리한다. 기존 LLM client, 숫자 formatter, API·UI를 재사용하며 모든 기능을 한 파일에 몰아넣지 않는다.

설정은 우선 `spec/research/config.yaml` 하나에 source·detector·recipe 선택·예산을 둔다. 개념·공식 규정과 prompt는 버전 파일로 보존한다. YAML 실행 언어나 범용 플러그인 프레임워크는 만들지 않는다. Python의 함수명→함수 매핑과 명시적 호출 순서면 충분하다.

## 2. 줄이지 않을 것

- 발표·이용가능·수집시각, vintage, 연결범위·단위·기업/증권 ID.
- 원본 bytes와 hash, 정정 이력, fact→metric→claim→chart의 근거 연결.
- 경제적 변환·회계 항등식·PIT·관계의 전제·OOS·규정 예외 검증.
- 신호 중복/누락 관리, LLM 전역 동시 요청 1개, 실패 복구.
- 검증된 차트와 프런트엔드 자동 게시, 부분 결과와 정정 표시.
- 무료·기존 권한 우선. 사용자 질문·일반 뉴스 수집/감성은 후속 과제.

내부 객체는 typed Pydantic으로 유지한다. 구조 단순화를 이유로 모든 데이터를 자유 텍스트나 `dict[str, Any]` 하나로 바꾸지 않는다. 상세 계획 §4~6의 경제적 계약은 그대로 적용한다.

## 3. 감시를 막지 않는 단일 worker

main loop는 due source·완료 future·대기 job을 짧게 확인한다. bounded 수집 작업은 소수 실행 슬롯으로 수행하고, AI 호출 슬롯은 1개다. main loop에서 긴 HTTP·LLM 호출의 `.result()`를 기다리지 않는다. AI 응답을 기다리는 동안에도 수집·heartbeat·watermark가 전진해야 한다.

표준 라이브러리의 제한된 executor/스레드로 시작한다. 한 슬롯에서 자신이 제출한 future를 기다리는 중첩 호출은 피한다. 호출에는 timeout·batch 크기를 두고 장기 backfill은 chunk로 처리한다. 스레드 future 취소가 이미 실행 중인 원격 요청의 취소를 보장하지 않는다. [Python executor 문서](https://docs.python.org/3.12/library/concurrent.futures.html)

LLM 실행권은 worker 전체에서 하나다. 두 번째 worker는 같은 저장소에 대한 단일 실행 잠금을 얻지 못하면 종료한다. API 프로세스는 연구 모드에서 직접 LLM을 호출하지 않는다. 옛 실행 route도 우회 호출을 만들지 않게 제한하고 과거 결과 읽기는 유지한다.

SQLite는 작업별/thread별 connection, 짧은 transaction, busy timeout을 사용한다. 네트워크·LLM·분석을 transaction 안에서 수행하지 않는다. 원본/fact 저장과 watermark 전진, job claim, 게시 version 갱신의 원자적 경계를 명시한다. [Python sqlite3 문서](https://docs.python.org/3.12/library/sqlite3.html)

영속 queue는 SQLite job 행과 `step/retry_at/attempt/result_ref`로 구현한다. 별도 메시지 브로커·분산 lease 서비스는 만들지 않는다. 프로세스 잠금과 저장된 실행 상태는 재시작 시 결과 불명 원격 요청을 확인하는 데 함께 사용한다.

## 4. AI는 기본 두 번, 편집은 코드

1. **Analyst:** 필요한 경제·시장·회계·정책 관점을 하나의 prompt에 조합한다. 검증된 packet에서 주장·반대 설명·관찰 조건·블록/차트 후보를 작성한다.
2. **Critic:** 원 packet·계산·초안을 읽고 근거 오류·논리 비약·중요한 누락을 검토한다.
3. 삭제만 필요한 오류는 코드가 해당 claim을 제외한다. 의미를 바꾸는 수정은 analyst 수정 1회와 critic 재검토 1회를 한 쌍으로 사용한다. 두 호출의 예산이 남지 않으면 이미 검토된 claim만 사용한다.
4. 코드가 검증된 claim의 순서·제목·숫자·chart refs를 조립해 게시한다. 기본 경로에는 별도 LLM writer가 없다.

기본 2회, 의미 수정과 재검토를 포함하면 4회다. 파싱 repair·provider retry·추출·재시작 후 시도까지 같은 run의 전체 hard cap은 초기 4회다. 수정에 필요한 두 자리를 먼저 예약하고 남지 않으면 검토된 부분만 게시한다. critic은 모든 게시 후보에 `supported/unsupported/unreviewed`를 부여하고 판정을 claim 내용 hash+packet hash에 묶는다. ID가 같아도 내용이 바뀌면 이전 검토를 재사용하지 않는다. 복잡한 사례의 대안 analyst는 오프라인 비교에서 가치가 확인된 경우에만 선택 recipe로 둔다.

현재 [LLM client](C:/Users/박제형/Desktop/warroomv2/src/warroom/llm/client.py)는 실패 뒤 다른 provider를 내부에서 시도한다. 이 정책을 호출 경계로 끌어내고 결과 불명 timeout에서는 즉시 fallback하지 않는다. [structured output](C:/Users/박제형/Desktop/warroomv2/src/warroom/llm/structured_output.py)의 숨은 repair/escalation도 같은 예산과 실행권을 통과해야 한다. unknown 필드를 조용히 버리는 동작도 새 엄격 schema 경로에서 허용하지 않는다.

분석·검토·수정·원문 추출·repair·fallback은 모두 동일한 단일 호출 함수를 거친다. 두 key는 순차 primary/대체 또는 역할 배정에만 쓴다. 결과 불명 실패에는 저장된 복구 상태와 검증된 제공처 정책을 적용하고, 그동안 코드 보고서와 감시는 유지한다.

## 5. 실제 효율을 얻는 지점

| 변경 | 기대 효과 | 검증 방법 |
|---|---|---|
| 기본 AI 4역할 안팎→2호출 | 요청·중복 입력·대기 감소 | 실제 총 호출/token/지연 비교. 무조건 50% 비용 절감이라고 주장하지 않음 |
| 코드 편집·ChartSpec 공유 | writer 재요약·수치 오염 감소 | 같은 metric/claim/chart가 화면까지 유지되는지 확인 |
| 변경한 source/시계열만 재계산 | 불필요한 연산·패킷 재생성 감소 | 동일 입력 cache hit와 영향받지 않은 결과 hash 비교 |
| 한 원본·manifest 참조 | 동일 JSON·ZIP·차트 데이터 복제 감소 | unique/compressed bytes와 복원 hash |
| 함수 조합 workflow | 개발·디버깅·통합 비용 감소 | 같은 경제 fixture·실패 상태를 더 적은 경로에서 검증 |

LLM 호출을 줄이면 내용 품질이 낮아질 가능성도 있다. 기존 과다 호출 구조를 먼저 전부 구현할 필요는 없지만 S5/S7에서 같은 packet·평가 사례로 짧은 흐름과 선택적 확장 흐름을 비교한다. 핵심 오류 0, 근거 지지율, 답변 coverage, 반대 설명, 의사결정 유용성·차트 품질을 확인한다. 단순화 때문에 보류만 늘어나도 품질 유지로 통과시키지 않는다.

실행 속도·메모리·비용의 개선 예상과 실제 측정 결과를 구분한다. 기존 45~67 작업일 추정을 임의로 절반으로 낮추지 않으며 S0/S3 실측 후 남은 작업량을 갱신한다.

## 6. 실행 문서의 역할

한 context에서 문서를 읽는 능력보다, 여러 run에 걸친 실제 파일 상태·실패·완료 증거를 복원하는 일이 중요하다. 단계 파일은 장문 계획의 요약이 아니라 구현 범위와 합격 조건을 고정하는 작업 지시서다.

각 run은 [README](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/README.md), 이 문서, [STATE](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/STATE.md), 해당 S 파일, 필요한 이전 결과만 읽는다. 전체 상세 계획은 필요한 절·이식 ID에 한해 참조한다. 실행 결과를 디스크에 남겨 context가 바뀌어도 다음 단계가 이어지게 한다.
