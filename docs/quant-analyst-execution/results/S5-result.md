# S5 실행 결과

- 상태: **BLOCKED_EXTERNAL**
- 범위: 2026-09-18 KST. S5의 순차 LLM scheduler, strict output/claim gate, versioned prompts, SQLite checkpoint와 fake-provider 검증을 구현했다. S6은 읽거나 시작하지 않았다.

## code_check

- `src/warroom/research/llm_review.py`는 analyst→critic 기본 2회, 의미 수정이 필요할 때만 revision→critic recheck까지 최대 4회의 physical provider call을 실행한다. `SequentialLLMLane`은 provider alias나 key 수와 무관하게 process-wide 한 요청만 활성화한다.
- provider alias, model, usage token, request/response hash, 상태와 reason code를 `llm_review_runs` checkpoint에 저장한다. resume은 완료 단계의 LLM 요청을 다시 하지 않는다.
- timeout은 실행 여부가 불명하므로 다른 key로 즉시 재발행하지 않고 `WAITING_RETRY`에 남긴다. 429는 Retry-After 뒤에만 재개 가능하며 auth/schema 실패는 code-only 결과로 끝난다.
- `AnalystClaim`은 exact entity/metric/fact/period/unit/source/chart ref를 가진다. claim content hash와 packet hash가 critic review에 정확히 일치해야 한다. unsupported/unreviewed claim은 code가 삭제한다.
- 기존 `GenerativeLanguageClient.generate_text`의 session fallback은 호환을 유지한다. autonomous review는 새 `generate_text_for_provider`만 사용하므로 scheduler가 every attempt를 기록한다. strict S5 validation은 기존 structured output의 unknown-field 제거를 사용하지 않는다.
- `spec/research/{common,analyst,critic,revision}.md`는 한국어 본문과 영문 ID/token, 경제적 전달경로·반증·미확정 자료, DATA instruction isolation 계약을 버전 파일로 보존한다.

## live_provider_check

초기 구현 시 process environment에는 alias가 없었으나, 2026-09-18에 project `.env` loader를 추가한 뒤 `WARROOM_LLM_API_KEY`와 `NVDA_LLM_API_KEY`가 runtime에서 인식됨을 값 비공개 방식으로 확인했다. live request는 아직 **0건**이며 실제 provider의 model ID, usage token, Retry-After header, remote cancellation/confirmation 한계는 검증하지 않았다.

## development_quality_check

실제 provider 호출이 없으므로 code-only/analyst-only/analyst+critic 흐름의 오류율, coverage, 반증의 질, 유용성, 비용, 지연을 비교하지 않았다. fake response는 concurrency·budget·schema·lineage regression에만 썼으며 AI 품질을 증명하지 않는다.

## 검증

| 구분 | 명령 | 결과 |
|---|---|---|
| S5 필수 + S3 worker 회귀 | `pytest tests/research/test_llm_review.py tests/research/test_llm_budget.py tests/research/test_claim_validation.py tests/research/test_code_pipeline.py tests/research/test_worker.py -q -p no:cacheprovider` | **20/20 pass** |
| 기존 LLM·strict parser·autonomous API | `pytest tests/unit/test_llm_provider_fallback.py tests/unit/test_llm_config.py tests/unit/test_structured_output.py tests/research/test_research_api.py -q -p no:cacheprovider` | **21/21 pass** |
| research 전체 회귀 | `pytest tests/research -q -p no:cacheprovider` | **78/78 pass** |
| lint | `ruff check src/warroom/llm src/warroom/research src/warroom/prompts tests/research --no-cache` | pass |
| type | `mypy --no-incremental src/warroom/llm src/warroom/research src/warroom/prompts` | success, 20 source files |

## 다음 run

1. primary와 NVIDIA 최소 live provider/model/usage 호출은 통과했다. 독립 development/holdout case가 준비되면 quality comparison을 실행한다.
2. timeout 뒤 provider의 원격 실행 확인 또는 취소 계약을 확인하기 전에는 해당 run을 code-only/recovery 상태로 유지한다.
3. S6 구현과 가속 replay는 별도 요청으로 완료했다.

## 2026-09-18 blocker 해소 갱신

- primary `glm-4.5-flash`는 strict JSON live 호출을 95 total tokens로 통과했다.
- NVIDIA의 유효하지 않은 기본 model ID를 provider model 목록으로 확인해 `z-ai/glm-5.3-flash`로 교체했고, strict JSON live 호출을 106 total tokens로 통과했다.
- 두 key는 병렬 처리량으로 취급하지 않는다. 기존 `SequentialLLMLane`이 analyst/critic/revision 호출을 한 번에 하나씩 실행한다.
- live 연결은 해소됐지만 품질 비교와 사람 검토는 S7 외부 평가 blocker로 유지한다.
