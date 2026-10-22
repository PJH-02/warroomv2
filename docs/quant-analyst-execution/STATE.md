# 실행 상태

최종 갱신: 2026-09-26 KST

S0·S1은 계약과 저장 기반을 완료했다. S2는 BLS/FRED/ECOS/KOSIS typed 실수집을 활성화하고 FRED·OpenDART·ECOS·KOSIS의 현재 응답 계약을 검증해 완료했다. BLS 발표문 HTML은 제공자 측 HTTP 403이므로 정확한 공표 시각을 추정하지 않고 `unknown`으로 보존한다. S3는 Python·프런트엔드 테스트, typecheck, production build와 실제 좁은 화면 브라우저 검증을 완료했다. S4는 OpenDART 2025 연결재무제표 229행을 187개 fact로 정규화했으며, KRX 권한·최종 정책 원문·PIT universe 자료가 필요한 실대상 판정만 외부 차단 상태다. S5는 primary/NVIDIA 양쪽 모델의 실제 최소 호출을 통과했지만 독립 평가자료와 사람 검토가 필요한 품질 비교는 S7과 함께 남아 있다. S6은 공정 queue, 최신 issue 병합, 24시간 가속 replay, 동시 읽기, 성능 계측과 cold archive hash 복원을 완료했다. S7의 독립 60개 사례·20개 봉인 holdout·사람 blind review·8~12주 전진 관찰은 외부 자료와 시간이 필요한 상태다.

| 단계 | 상태 | 완료 증거 | 남은 외부 조건 |
|---|---|---|---|
| S0 | COMPLETE | `results/S0-result.md` | 없음 |
| S1 | COMPLETE | `results/S1-result.md` | 없음 |
| S2 | COMPLETE | BLS/FRED/ECOS/KOSIS adapter, live source checks, 전체 회귀 | BLS 발표문 직접 접근 403은 안전한 품질 제한으로 유지 |
| S3 | COMPLETE | frontend 27 tests, TypeScript, Vite build, 624px 실제 브라우저/API 검증 | 1440px 시각 캡처는 문서화되지 않음 |
| S4 | BLOCKED_EXTERNAL | DART 229 rows → 187 facts, 회계/관계/panel/scenario/rule tests | KRX 개별 서비스 권한 HTTP 401, 최종 정책 원문 검증, PIT universe/corporate-action/total-return source; 매크로 리포트 운영 경로에서는 제외 |
| S5 | BLOCKED_EXTERNAL | primary `glm-4.5-flash`, NVIDIA `z-ai/glm-5.3-flash` 실호출과 순차 lane/checkpoint 검증 | 독립 case와 human review 없이는 품질 우위 판정 불가 |
| S6 | COMPLETE | 96-job accelerated replay, source fairness, concurrent reads, archive/restore | 실제 24시간 무인 운전은 S7 forward observation으로 측정 |
| S7 | BLOCKED_EXTERNAL | evaluator·sealed split·forward registry와 synthetic smoke | 독립 60/20 자료, 최소 20회 blind review, 8~12주 경과 자료 |

세부 해소 기록은 [blocker-resolution-2026-09-18.md](results/blocker-resolution-2026-09-18.md)에 있다. 현재 설계는 [ARCHITECTURE.md](ARCHITECTURE.md), 로컬 운영 명령은 [S6-runbook.md](S6-runbook.md)를 따른다.

운영 원칙은 그대로다. 실제로 검증되지 않은 자료를 fixture 성공으로 대체하지 않고, 발표 시각·회계기간·정책 조문을 추정하지 않으며, 일반 뉴스와 사용자 질의 경로는 현재 autonomous 범위에서 호출하지 않는다.

## 2026-09-26 KRX 제외 운영 경로

`KRX_API_KEY`는 `.env`에 있으나 KRX 개별 API는 HTTP 401이므로 개발·수집을 보류한다. KOSPI 200·KOSDAQ 150의 PIT 구성종목 이력도 아직 검증된 자료가 없다. 따라서 주식 유니버스·저PBR 후보 예측은 실행하거나 추정하지 않는다. BLS·FRED·ECOS·KOSIS만 worker가 수집하고 코드 분석·차트·report API까지 전달한다. 실제 source별 수집 성공과 로컬 보고서 4건의 게시·결측/빈티지 제한은 [KRX 제외 운영 검증](results/KRX-free-runtime-2026-09-26.md)에 기록한다. OpenDART 정기 수집은 별도 계약 미완성으로 계속 비활성이다.
