# AI Analyst War Room

> 영어 문서: [README.md](./README.md)

AI Analyst War Room은 로컬 중심 매크로 리서치 애플리케이션입니다.
매크로/뉴스 데이터를 수집하고, 스냅샷을 고정(freeze)한 뒤, 다중 애널리스트 토론 워크플로를 실행하고,
그 결과를 타입이 있는 아티팩트로 저장하며, 국가 간 관계와 글로브 스타일 뷰를 포함한 웹 UI로 보여줍니다.

## 현재 프로그램이 하는 일

현재 지원되는 흐름은 다음과 같습니다.

1. 라이브 또는 데모 증거 데이터 수집
2. 스냅샷 고정
3. 위원회 워크플로 실행
   - 매크로 레짐 브리프
   - 오프닝 클레임
   - 공격 / 반박
   - 리스크 리뷰
   - 중재
   - PM 종합
4. 아티팩트를 로컬에 저장
5. API + 웹 UI를 통해 최신 스냅샷과 세션 결과 제공

### 현재 지원 표면(supported surfaces)

현재 코드베이스는 다음 표면을 지원합니다.
- 프런트엔드 최신 스냅샷 부팅 경로
- 수동 세션 create / prepare / run
- 최신 스냅샷 API 라우트
- 아티팩트 / 이벤트 재생 라우트
- FRED / ECOS / KOSIS / GDELT 기반 무료 라이브 수집
- 로컬 스케줄러 1회 실행 수집
- LLM regime-brief 실패 시 degraded fallback-and-continue 동작

## 기술 스택

- **백엔드:** FastAPI
- **프런트엔드:** React + Vite + TypeScript
- **파이썬 런타임:** Python 3.12+
- **노드 런타임:** Node 22+
- **패키지 매니저:** pnpm
- **저장소:** SQLite + 로컬 JSON 아티팩트
- **컨테이너 실행:** Docker Compose

## 저장소 구조

```text
apps/
  api/        FastAPI 앱
  web/        React/Vite 프런트엔드
src/warroom/
  agents/     토론 워크플로 노드
  collectors/ 라이브 데이터 수집기
  graph/      워크플로 오케스트레이션
  llm/        LLM 클라이언트 / 라우팅 / structured output
  services/   세션 + 스냅샷 서비스
  storage/    SQLite 및 아티팩트 저장
spec/         레지스트리 및 고정 계약
tests/        unit / integration / API 테스트
docs/         보조 문서
```

## Docker Compose로 빠르게 실행하기

현재 앱을 실행하는 가장 권장되는 방법입니다.

### 1. `.env` 만들기

`.env.example`을 `.env`로 복사하고 실제 값을 입력하세요.

중요:
- 반드시 `KEY=value` 형식을 사용하세요
- `=` 주변에 공백을 넣지 마세요
- 비밀값 줄 끝에 인라인 주석을 붙이지 마세요

좋은 예:

```env
WARROOM_LLM_API_KEY=your-real-key
# Optional NVIDIA fallback. Do not use the old EOL Llama 3.0 model IDs.
NVDA_LLM_API_KEY=your-nvidia-key
NVDA_LOW_COST_MODEL=z-ai/glm5
NVDA_SYNTHESIS_MODEL=moonshotai/kimi-k2.5
NVDA_RESPONSE_FORMAT_JSON=0
```

나쁜 예:

```env
WARROOM_LLM_API_KEY = your-real-key
WARROOM_LLM_API_KEY=your-real-key # comment
```

최소 live+llm 키:

```env
FRED_API_KEY=...
ECOS_API_KEY=...
KOSIS_API_KEY=...
WARROOM_LLM_API_KEY=...
# 또는 ZAI_API_KEY=...
```

프런트엔드 primary analyst run 기본값입니다.

```env
VITE_WARROOM_DATA_MODE=live
VITE_WARROOM_DEBATE_MODE=llm
VITE_WARROOM_LLM_ROLLOUT_STAGE=full
```

GDELT/뉴스 기본값:

```env
WARROOM_GDELT_SOURCE=bigquery
WARROOM_GDELT_BIGQUERY_PROJECT_ID=your-google-cloud-project-id
WARROOM_ENABLE_NEWS_INTERVAL=1
WARROOM_NEWS_INTERVAL_SECONDS=900
```

### 2. Docker Compose 실행

```bash
docker compose up --build
```

구형 Docker 명령을 쓰는 환경이라면:

```bash
docker-compose up --build
```

### 3. 앱 열기

- 앱 / 프런트엔드: `http://127.0.0.1:8000/`
- 헬스 체크: `http://127.0.0.1:8000/health`

### 4. 종료

```bash
docker compose down
```

## Docker Compose가 시작하는 서비스

`docker-compose.yml`은 두 서비스를 시작합니다.

- **web**
  - 프런트엔드 빌드
  - FastAPI 앱 실행
  - `/` 에서 프런트엔드 제공
  - `/api/*` 에서 API 제공

- **collector**
  - 스케줄 수집 프로세스 실행
  - 동일한 `.warroom` 볼륨 공유
  - 백그라운드에서 스냅샷 갱신

## 로컬 개발 (Docker 없이)

### 설정

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
pnpm -C apps/web install
```

### 백엔드 시작

```bash
source .venv/bin/activate
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

### 프런트엔드 개발 서버 시작

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 pnpm -C apps/web dev
```

## 주요 API 라우트

### Snapshot routes
- `GET /health`
- `GET /api/snapshots/latest`
- `GET /api/snapshots/latest/summary`
- `GET /api/snapshots/latest/export`

### Session routes
- `POST /api/sessions`
- `GET /api/sessions`
- `GET /api/sessions/{session_id}`
- `POST /api/sessions/{session_id}/prepare`
- `POST /api/sessions/{session_id}/run`
- `GET /api/sessions/{session_id}/events`
- `GET /api/sessions/{session_id}/artifacts`

## 현재 동작 관련 메모

### LLM 동작
- 현재 LLM 경로는 direct HTTP integration을 사용합니다.
- Z.AI 호환 credential(`WARROOM_LLM_API_KEY` 또는 `ZAI_API_KEY`)을 항상 먼저 시도합니다.
- primary가 실패하고 `NVDA_LLM_API_KEY`가 있으면 NVIDIA fallback을 시도합니다.
- 기본 Z.AI 비용 제어 모델은 다음과 같습니다.
  - `glm-4.5-flash`
  - `glm-4.7-flash`
- 기본 NVIDIA fallback 모델은 현재 configurable NIM ID입니다.
  - low-cost: `z-ai/glm5`
  - synthesis: `moonshotai/kimi-k2.5`
- regime-brief LLM 단계가 실패하면 현재 앱은:
  - **deterministic fallback-and-continue**
  - explicit degraded metadata/event reporting
  을 사용합니다.

### 데이터 소스 동작
이제 앱은 모든 소스를 조용히 healthy로 취급하지 않고 source-health 메타데이터를 기록합니다.
즉, 일부 소스가 degraded/provisional/disabled 상태여도 전체 실행은 완료될 수 있습니다.

### 고빈도 GDELT 뉴스 경로
현재 기본 GDELT 전략은 다음과 같습니다.
- **BigQuery 우선**
- BigQuery 인증/프로젝트/쿼리 실행이 불가능하면 자동으로 **DOC API fallback**
- 기본 뉴스 수집 간격: **15분**

실제 BigQuery 실행을 위해서는 application default credentials 와 프로젝트 ID(`WARROOM_GDELT_BIGQUERY_PROJECT_ID` 또는 `GOOGLE_CLOUD_PROJECT`)가 필요합니다.

즉, 현재 환경에서 BigQuery를 바로 못 쓰더라도 GDELT 데이터는 계속 analyst snapshot 흐름으로 들어갑니다.

## 검증 명령

### 전체 Python 테스트

```bash
python3 -m pytest -q
```

### 웹 테스트

```bash
pnpm -C apps/web test
```

### 웹 빌드

```bash
pnpm -C apps/web build
```

### Ruff

```bash
ruff check .
```

### Mypy

```bash
mypy src apps/api tests
```

## 문제 해결

### `Authentication Failed`
다음을 확인하세요.
- LLM 키가 유효한지
- `.env`에서 `=` 주변에 공백이 없는지
- 키 줄 끝에 인라인 주석이 없는지
- `WARROOM_LLM_API_KEY` 또는 `ZAI_API_KEY` 중 하나를 쓰는지
- NVIDIA fallback을 쓴다면 EOL된 `meta/llama3-8b-instruct`, `meta/llama3-70b-instruct` 대신 현재 사용 가능한 `NVDA_LOW_COST_MODEL`, `NVDA_SYNTHESIS_MODEL`을 쓰는지

### 수동 세션 타임아웃
regime-brief LLM 단계가 타임아웃될 수 있습니다. 현재 앱은 deterministic fallback으로 degraded 상태를 기록하면서 계속 진행해야 합니다.


### GDELT BigQuery 인증

`WARROOM_GDELT_BIGQUERY_PROJECT_ID`는 프로젝트/과금 ID일 뿐입니다. BigQuery client 인증에는 Google Application Default Credentials(ADC)가 필요하며 API key 방식이 아닙니다.

로컬/WSL:

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project "$WARROOM_GDELT_BIGQUERY_PROJECT_ID"
gcloud auth application-default print-access-token >/dev/null
```

Docker에서는 ADC 디렉터리를 컨테이너에 read-only로 mount해야 합니다. Windows Docker Desktop compose는 `${APPDATA}/gcloud:/root/.config/gcloud:ro`를 사용하고, WSL/Linux 직접 실행은 보통 다음 형태를 사용합니다.

```yaml
volumes:
  - ~/.config/gcloud:/root/.config/gcloud:ro
```

서비스 계정을 쓰는 경우 JSON 파일을 read-only로 mount하고 `GOOGLE_APPLICATION_CREDENTIALS`를 컨테이너 내부 경로로 지정하세요.

### 라이브 데이터가 부분적으로만 보일 때
일부 무료 소스가 degraded 또는 provisional 상태일 가능성이 큽니다. 전체 실패로 가정하지 말고 최신 스냅샷 요약 / source-health 정보를 확인하세요.

## 저장 위치

앱은 로컬 데이터를 다음 경로 아래에 저장합니다.

```text
.warroom/
  metadata.sqlite3
  artifacts/
  snapshots/
  logs/
```

## 참고

- 이 프로젝트는 로컬 중심, inspectable workflow를 목표로 합니다.
- 클라우드 배포 템플릿을 목표로 하지 않습니다.
- 현재 저장소 상태에서는 Docker Compose가 가장 간단하고 정확한 실행 경로입니다.
