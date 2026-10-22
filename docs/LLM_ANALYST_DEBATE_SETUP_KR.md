# 실제 LLM 애널리스트 / 토론 실행 설정 가이드

이 문서는 WarRoom v2에서 **실제 LLM 기반 analyst run / debate / final macro summary**가 동작하도록 설정하는 방법과, 현재 코드가 `spec/agents/*.md` 역할 명세처럼 역할을 나누어 데이터를 받고 해석한 뒤 각자 뷰를 만들고 토론하는 구조인지 분석한 내용입니다.

## 1. 결론 먼저

현재 코드베이스는 두 가지 경로를 모두 지원합니다.

1. **deterministic 경로**
   - API 키 없이도 실행됩니다.
   - 역할/토론 trace는 생성되지만 LLM 호출은 없습니다.
   - UI에는 `generation_mode=deterministic_projection` 등으로 표시되어, 실제 AI 호출처럼 보이지 않게 했습니다.

2. **LLM analyst/debate 경로**
   - `debate_mode=llm` + LLM API key + `llm_rollout_stage=full` 설정이 필요합니다.
   - 이때 macro pre-read, opening claims, attacks, rebuttals, risk review, arbitration, PM synthesis 단계가 LLM 호출을 사용합니다.
   - 최종 UI는 `macro_summary`, `geopolitical_summary`, `debate_summary`, `analyst_runs`, `provenance`를 표시합니다.

즉, **실제 LLM analyst/debate를 보려면 기본값을 바꾸고 API key를 넣어야 합니다.**

---

## 2. 필수 환경 변수

`.env` 또는 실행 환경에 아래 값을 설정합니다.

### 2.1 Z.AI 호환 primary LLM 사용

```bash
WARROOM_LLM_API_KEY=your-zai-api-key
# 또는 이미 이 이름을 쓰고 있다면:
# ZAI_API_KEY=your-zai-api-key

# 기본값이 이미 Z.AI 호환 endpoint이지만 명시하려면:
WARROOM_LLM_BASE_URL=https://api.z.ai/api/paas/v4/

# 비용 제어용 기본 모델. 현재 프로젝트 메모리 기준 추천 기본값:
WARROOM_LOW_COST_MODEL=glm-4.5-flash
WARROOM_SYNTHESIS_MODEL=glm-4.7-flash
```

### 2.2 NVIDIA fallback 설정

기본 순서는 Z.AI primary → NVIDIA fallback 입니다. Primary key 없이 NVIDIA provider만 쓸 수도 있습니다.

```bash
NVDA_LLM_API_KEY=your-nvidia-api-key
NVDA_LLM_BASE_URL=https://integrate.api.nvidia.com/v1
NVDA_LOW_COST_MODEL=z-ai/glm-5.3-flash
NVDA_SYNTHESIS_MODEL=moonshotai/kimi-k2.6
# 선택한 NVIDIA NIM이 OpenAI response_format json_object를 지원할 때만 1로 설정
NVDA_RESPONSE_FORMAT_JSON=0
```

현재 prepare route는 `WARROOM_LLM_API_KEY`, `ZAI_API_KEY`, `NVDA_LLM_API_KEY` 중 하나라도 있으면 `debate_mode=llm` 준비를 허용합니다. Z.AI key가 있으면 항상 먼저 호출하고, 실패하면 NVIDIA key가 있을 때 fallback을 시도합니다.

---

## 3. 프론트엔드 기본 실행 모드 설정

프론트엔드가 manual session을 만들 때 사용하는 기본값은 Vite 환경 변수로 결정됩니다.

실제 LLM analyst/debate를 기본 실행으로 보려면:

```bash
VITE_WARROOM_DEBATE_MODE=llm
VITE_WARROOM_LLM_ROLLOUT_STAGE=full
```

라이브 데이터까지 쓰려면:

```bash
VITE_WARROOM_DATA_MODE=live
```

데모 스냅샷 + LLM 토론만 확인하려면:

```bash
VITE_WARROOM_DATA_MODE=demo
VITE_WARROOM_DEBATE_MODE=llm
VITE_WARROOM_LLM_ROLLOUT_STAGE=full
```

주의:

- `VITE_WARROOM_DEBATE_MODE`가 없으면 프론트엔드는 `deterministic`으로 fallback합니다.
- `VITE_WARROOM_LLM_ROLLOUT_STAGE=one_analyst`이면 macro regime analyst 단계만 LLM이고, 나머지 debate는 deterministic fallback입니다.
- 전체 역할별 LLM debate를 원하면 반드시 `full`을 사용합니다.

---

## 4. 라이브 macro/geopolitical 데이터 수집 설정

`data_mode=live`에서는 macro/news/market data collector가 동작합니다. 가능한 한 아래 값을 채우는 것이 좋습니다.

```bash
FRED_API_KEY=your-fred-api-key
ECOS_API_KEY=your-ecos-api-key
KOSIS_API_KEY=your-kosis-api-key

# GDELT BigQuery를 쓰려면:
WARROOM_GDELT_SOURCE=bigquery
WARROOM_GDELT_BIGQUERY_PROJECT_ID=your-google-cloud-project-id

# news interval collector를 켤 때:
WARROOM_ENABLE_NEWS_INTERVAL=1
WARROOM_NEWS_INTERVAL_SECONDS=900
```

키가 일부 없어도 실행 자체는 가능하지만, packet sufficiency와 country/news coverage가 degraded될 수 있습니다. UI는 degraded/fallback 상태를 provenance와 analyst run status에서 보여줍니다.


### 4.1 GDELT BigQuery 인증

`WARROOM_GDELT_BIGQUERY_PROJECT_ID`는 프로젝트/과금 ID일 뿐이며 인증 정보가 아닙니다. BigQuery는 API key 방식이 아니라 Google Application Default Credentials(ADC) 또는 service account credential을 사용합니다.

로컬/WSL에서 먼저 같은 환경에 ADC를 만듭니다.

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project "$WARROOM_GDELT_BIGQUERY_PROJECT_ID"
gcloud auth application-default print-access-token >/dev/null
```

Docker에서는 ADC 파일이 컨테이너 안에서도 보여야 합니다. Windows Docker Desktop compose 경로는 이미 다음 형태입니다.

```yaml
volumes:
  - ${APPDATA}/gcloud:/root/.config/gcloud:ro
```

WSL/Linux에서 직접 실행한다면 다음처럼 바꿉니다.

```yaml
volumes:
  - ~/.config/gcloud:/root/.config/gcloud:ro
```

운영/반복 실행에서는 service account JSON을 read-only로 mount하고 `GOOGLE_APPLICATION_CREDENTIALS`를 컨테이너 내부 경로로 지정하는 방식이 더 안정적입니다.

---

## 5. Docker / 로컬 실행 순서

### 5.1 로컬 개발 서버

```bash
# backend
PYTHONPATH=src uvicorn apps.api.main:app --reload

# frontend
npm --prefix apps/web run dev
```

### 5.2 Docker 사용 시

환경 변수 변경 후에는 반드시 이미지를 다시 빌드하고 컨테이너를 재시작합니다.

```bash
docker compose down
docker compose build --no-cache
docker compose up
```

프론트엔드의 `VITE_*` 값은 build-time에 들어가므로, Docker 이미지가 오래된 상태면 UI가 계속 deterministic 기본값을 사용할 수 있습니다.

---

## 6. 실행 후 UI에서 확인할 것

세션 실행 후 `하우스 브리프` 탭에서 아래 항목을 확인합니다.

- **토론 생성 종합 / Debate-generated synthesis**
- **Macro report**
- **Geopolitical issues**
- **애널리스트 / 토론 실행 상태**
- **생성 출처 / Provenance**

실제 LLM full debate가 성공했다면 provenance에서 다음이 보여야 합니다.

- `generation_mode`: `llm_debate`
- `llm_active_stages`: `regime_brief`, `opening_claims`, `attack_drafts`, `rebuttals`, `risk_review`, `arbitration`, `pm_synthesis`
- `llm_provider_by_stage` / `llm_model_by_stage`: 각 stage별 provider/model
- `llm_degraded_stages`: 비어 있거나 최소화되어야 함

`generation_mode=deterministic_projection`이면 LLM 호출이 아닌 deterministic/projection 결과입니다. 이는 실패가 아니라 설정상 deterministic 경로입니다.

---

## 7. 현재 구조가 `spec/agents/*.md`처럼 역할을 나누는가?

### 7.1 역할 명세 로딩 구조

현재 prompt loader는 `spec/agents/*.md`를 실제로 읽습니다.

- `src/warroom/prompts/loader.py`의 `SPEC_AGENTS_ROOT = resolve_spec_root() / "agents"`
- `load_role_prompt(role_id)`는 `spec/agents/{role_id}.md`를 읽고 front matter의 `role_id`를 검증합니다.
- `compose_prompt()`는 다음 4개 layer를 합쳐 LLM prompt를 만듭니다.
  1. Constitution layer
  2. Identity layer: `spec/agents/*.md` 본문
  3. Session layer
  4. Task layer

따라서 LLM 경로에서는 역할별 markdown identity가 prompt에 들어갑니다.

### 7.2 구현된 역할들

`src/warroom/models/enums.py`와 `src/warroom/config/roles.py` 기준 현재 역할은 다음과 같습니다.

- `macro_regime_analyst`
- `us_equity_manager`
- `us_growth_tech_manager`
- `us_rates_manager`
- `korea_equity_manager`
- `korea_rates_fx_manager`
- `real_assets_manager`
- `em_spillover_manager`
- `moderator`
- `risk_manager`
- `arbiter`
- `portfolio_manager`

`src/warroom/agents/common.py`의 `MANAGER_PROFILES`는 manager별 asset/country scope와 필요한 packet을 정의합니다.

예:

- U.S. equity manager: `US_PACKET`, `GLOBAL_SPILLOVER_PACKET`
- Korea rates/FX manager: `KR_PACKET`, `US_PACKET`, `GLOBAL_SPILLOVER_PACKET`
- EM spillover manager: `US_PACKET`, `KR_PACKET`, `GLOBAL_SPILLOVER_PACKET`

### 7.3 실제 workflow 단계

`src/warroom/graph/workflow.py`는 아래 순서로 실행됩니다.

1. `regime_brief`
   - Macro Regime Analyst가 snapshot evidence를 읽고 regime frame 생성
2. `opening_claims`
   - 각 manager가 자기 packet/scope에 맞춰 claim 생성
3. `moderator_selection`
   - moderator가 challenge assignment 생성
4. `attack_drafts`
   - 지정된 manager가 상대 claim을 공격
5. `rebuttals`
   - 원 claim owner가 반박
6. `risk_review`
   - risk manager가 portfolio/risk review 생성
7. `arbitration`
   - arbiter가 claim별 verdict 생성
8. `pm_challenger_pass`
   - PM challenger notes 생성
9. `pm_synthesis`
   - portfolio manager가 final HouseView / final call synthesis 생성
10. `session_projection`
   - UI용 `HouseReport`, `FinalCallBrief`, analyst run summaries, provenance 생성 및 저장

LLM mode + full rollout에서는 1, 2, 4, 5, 6, 7, 9 단계가 LLM builder를 호출합니다. Moderator와 PM challenger pass는 deterministic 로직입니다.

### 7.4 “각자 데이터를 받고 해석해서 뷰 생성”인가?

**부분적으로 그렇습니다.**

충족되는 점:

- 역할별 markdown spec이 prompt identity로 들어갑니다.
- manager별 required packet/scope가 분리되어 있습니다.
- opening claim 생성 시 각 manager는 role-targeted evidence refs를 받습니다.
- Korea manager는 U.S. spillover reasoning을 요구받습니다.
- attack/rebuttal/arbitration을 통해 typed debate artifact가 축적됩니다.
- PM synthesis는 최종적으로 surviving claim, evidence summaries, verdict rationale, risk review, challenger notes를 받아 final view를 만듭니다.

제한점:

- “각자의 view”는 별도 장문의 report artifact라기보다는 현재 `Claim`, `Attack`, `Rebuttal` 형태의 typed artifact입니다.
- manager별 독립 `CountryAnalystReport` 또는 `RoleViewReport` 같은 영속 artifact는 아직 없습니다.
- `CountryAnalystBrief`는 별도 country LLM analyst stage가 아니라 final-call/projection과 debate trace 기반 요약입니다.
- Moderator와 PM challenger pass는 LLM 호출이 아니라 deterministic입니다.
- `one_analyst` rollout에서는 macro regime analyst만 LLM이고, 전체 debate는 LLM이 아닙니다.

### 7.5 “debate 가능한 구조”인가?

**네, 구조적으로 debate 가능합니다.**

현재 debate는 자유 대화형 채팅이 아니라, 아래 typed artifact pipeline입니다.

- Claim → ChallengeAssignment → Attack → Rebuttal → RiskReview → Verdict → HouseView

이 구조는 감사 가능하고 evidence ref validation이 쉽다는 장점이 있습니다. UI의 `AI 분석 과정`과 `analyst_runs`는 이 typed debate trace를 보여줍니다.

다만 “사람처럼 여러 agent가 동시 대화하는 multi-agent chat”은 아닙니다. 현재는 순차 graph workflow입니다. 각 단계가 이전 typed output을 입력으로 받아 다음 artifact를 생성합니다.

---

## 8. 현재 구조 평가

### 충족

- 역할 분리: 충족
- spec/agents markdown prompt 사용: LLM 경로에서 충족
- 각 역할의 packet/scope 분리: 충족
- evidence ref 기반 claim/debate: 충족
- attack/rebuttal/arbitration/PM synthesis: 충족
- UI에 final macro/debate/provenance 표시: 충족

### 부분 충족

- 각 analyst가 “자기 view report”를 별도 artifact로 저장: 부분 충족 (`Claim` 중심, 별도 report 없음)
- country analyst별 자연어 report: 부분 충족 (`CountryAnalystBrief`/projection 중심)
- LLM full debate가 기본값: 미충족, 명시 설정 필요

### 추천 후속 개선

1. `RoleViewReport` 또는 `CountryAnalystReport` 모델 추가
   - role_id, country/asset scope, summary, bullish/base/bearish view, evidence_refs, provider/model, prompt version 저장
2. Opening claim 단계에서 claim만 만들지 말고 role view summary도 저장
3. `CountryAnalystBrief` 이름을 coverage/projection과 true LLM analyst output으로 분리
4. UI에서 role별 view report와 claim/debate trace를 별도 섹션으로 표시
5. LLM full mode를 운영 기본값으로 쓸 경우 비용/timeout/degraded policy를 명확히 설정

---

## 9. 빠른 체크리스트

실제 LLM analyst/debate가 안 보이면 아래를 확인합니다.

- [ ] backend 실행 환경에 `WARROOM_LLM_API_KEY` 또는 `ZAI_API_KEY` 또는 `NVDA_LLM_API_KEY`가 있는가?
- [ ] frontend build 환경에 `VITE_WARROOM_DEBATE_MODE=llm`이 있는가?
- [ ] `VITE_WARROOM_LLM_ROLLOUT_STAGE=full`인가?
- [ ] Docker라면 환경 변수 변경 후 rebuild 했는가?
- [ ] session metadata의 `debate_mode`가 `llm`인가?
- [ ] final-call provenance의 `generation_mode`가 `llm_debate`인가?
- [ ] `llm_degraded_stages`가 비어 있거나 허용 가능한 수준인가?
- [ ] live data를 원하면 `VITE_WARROOM_DATA_MODE=live`와 macro/news collector key들이 설정되어 있는가?
