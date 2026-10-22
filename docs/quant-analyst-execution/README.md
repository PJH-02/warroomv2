# 단계별 실행 안내

현재는 작업 문서만 작성된 상태다. **S0~S7 구현·테스트가 완료됐다는 뜻이 아니다.**

## 시작하는 방법

아래와 같이 요청하면 해당 단계의 구현·검증·결과 기록까지 수행한다.

```text
C:\Users\박제형\Desktop\warroomv2\docs\quant-analyst-execution\S0.md를 읽고 S0 업무와 S0 test를 수행해줘. 결과와 다음 작업을 기록하고 S1은 시작하지 마.
```

단계가 길면 같은 파일로 다음 run을 시작한다. 완료된 일을 처음부터 반복하지 않고 STATE와 결과 파일에서 이어간다. 단계를 무조건 한 run에 끝내는 것을 합격 조건으로 삼지 않는다.

| 단계 | 작업 파일 | 완료 결과의 핵심 |
|---|---|---|
| S0 | [기준선·계약](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S0.md) | 실제 기존 검증·자료 접근 범위·테스트 환경 |
| S1 | [데이터·저장](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S1.md) | 원본·PIT·typed 계약·복원 |
| S2 | [감시·신호](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S2.md) | 사용자 입력 없는 수집·탐지·영속 작업 |
| S3 | [분석·차트·게시](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S3.md) | 코드만으로 프런트엔드 리포트 완결 |
| S4 | [분석 깊이](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S4.md) | 회계·관계·패널·정책·시나리오 |
| S5 | [AI 분석·검토](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S5.md) | 기본 2호출·전체 동시1·근거 검증 |
| S6 | [운영·효율](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S6.md) | 장애·backlog·용량·게시 복구 |
| S7 | [평가·포트폴리오](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/S7.md) | 봉인 평가·실측·재현·전진 기록 |

## 매 run 공통 절차

1. 프로젝트 AGENTS.md, [실행 구조](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/ARCHITECTURE.md), [STATE](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/STATE.md), 현재 단계 파일을 읽는다. 이전 단계 결과가 있으면 계약·제약을 확인한다.
2. `git status --short`와 관련 코드를 확인한다. 문서의 예정 경로와 실제 구현이 다르면 실제 상태를 먼저 조사한다. 다른 변경을 덮어쓰지 않는다.
3. 이번 단계의 미완료 체크리스트를 정한다. 리팩터링·이식은 보존할 동작과 수정할 오류를 구분하고 의미 있는 회귀 테스트를 먼저 둔다.
4. 구현→해당 단계 테스트→실패 수정→관련 기존 회귀 검증을 반복한다. 외부 API 없는 검사를 기본으로 하고 라이브 검증은 접근 가능한 권한·자료에 한해 분리한다.
5. `docs/quant-analyst-execution/results/Sx-result.md`와 필요한 작은 증거 파일에 결과를 저장한다. [RESULT_TEMPLATE](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-execution/RESULT_TEMPLATE.md)을 따른다.
6. STATE의 현재 상태·다음 작업·계약 변경·검증 정보를 갱신한다. 해당 단계에서 멈춘다. 다음 단계는 사용자가 그 단계를 요청했을 때 시작한다.

선행 단계가 미완료면 필요한 선행 작업부터 이어가되 현재 단계가 완료됐다고 기록하지 않는다. 부분 구현·부분 테스트를 남기고 다른 run에서 재개할 수 있다. 작은 호환 수정은 현재 단계에서 처리하고 이유를 기록한다. 전체 설계를 다시 쓰거나 다음 단계 기능을 선행 구현하지 않는다.

## 상태와 증거

- `NOT_STARTED`: 아직 단계 실행 전.
- `IN_PROGRESS`: 구현/검증 중. 다음 미완료 항목 명시.
- `BLOCKED_EXTERNAL`: 실제 자료/권한/외부 조건 없이는 특정 필수 검증 불가. 수행 가능한 작업은 완료해 둔다.
- `COMPLETE`: 해당 단계의 필수 구현·검증 완료. 증거 파일 필요.

`code_check`와 `live_check`를 별도 기록한다. fixture 통과를 실수집 성공으로 표시하지 않는다. 이전 문서의 167 passed/3 failed 같은 값도 재실행 결과로 복사하지 않는다. S7의 전진 기록 준비와 8~12주 관찰 완료는 별도 상태다.

## 검증 명령의 원칙

S0에서 Python/Node 실행 경로와 현재 프로젝트의 명령을 확인해 `results/S0-environment.md`에 고정한다. 이후 아래 Python 명령의 `python`은 그 확인된 interpreter를 사용한다. 없는 테스트 파일은 구현해야 할 산출물이며, 빈 테스트로 0개 수집을 성공 처리하지 않는다.

```text
python -m pytest tests/research/test_<해당영역>.py -q -p no:cacheprovider
python -m ruff check src/warroom/research tests/research --no-cache
python -m mypy src/warroom/research
```

프런트엔드 변경 시 `apps/web`에서 `npm run typecheck`, `npm run build`와 관련 Node tests를 수행한다. 현재 test script의 `rm -rf`는 Windows 환경에 맞는 안전한 대체가 필요할 수 있다. S0에서는 실행 방법을 기록하고 S3에서 별도 작은 변경으로 고친다. 생성된 테스트 JS를 새로 컴파일했는지 확인하며 오래된 결과를 그대로 실행하지 않는다.

기존 실패는 원인·영향을 분류한다. 변경한 기능에 관련된 실패는 고친다. 무관한 기존 오류로 이번 단계를 무한 확장하지 않지만 전체 검증이 통과했다고도 쓰지 않는다. 테스트를 지워 통과시키지 않는다.

## 범위와 의존성

원 donor 폴더는 읽기 전용으로 취급하고 부품만 새 코어에 이식한다. 단계별 필요한 기존 파일은 각 S 문서에 링크했다. 상세 경제 정의가 필요할 때만 [상세 계획](C:/Users/박제형/Desktop/warroomv2/docs/quant-analyst-development-plan-2026-09-17.md)의 지정 절을 읽는다.

새 의존성·외부 운영 변경은 프로젝트 지침과 기존 사용자 권한 범위를 따른다. 이 문서가 라이브 결제·외부 배포·비밀값 공개를 승인하는 것은 아니다. 실제 키 값은 읽기/출력하지 않고 제공 가능 여부·alias·quota 그룹만 기록한다. 권한 없는 필수 작업은 정확한 제약을 남기고 독립적인 구현·검증을 계속한다.
