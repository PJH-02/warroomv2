# S0 실행 환경과 기준선

- 확인 시각: 2026-09-17 16:36 KST
- 기준 commit: `377f97acbada37e695731f53572f2a68d5dac888`
- branch: `main`
- 작업 tree: 이 계획/감사/실행 문서가 untracked 상태다. 기존 소스 변경은 발견하지 못했다.
- 운영체제/쉘: Windows, PowerShell

## 고정할 실행 경로

후속 단계의 Python 명령은 아래 interpreter를 사용한다. PATH의 `python`은 요구 버전보다 낮으므로 쓰지 않는다.

```text
C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe
```

| 항목 | 실제 상태 | 판단 |
|---|---|---|
| 프로젝트 요구 | Python `>=3.12` | `pyproject.toml`과 일치해야 함 |
| 고정 interpreter | Python 3.12.2 | pytest 9.0.3, ruff 0.15.12, mypy 1.20.2 및 runtime dependency import 확인 |
| PATH `python` | Python 3.10.11 | 프로젝트 실행에 사용 금지 |
| `py` launcher | 설치 Python을 찾지 못함 | 후속 명령에 사용 금지 |
| Codex bundled Python | Python 3.12.14 | pytest/ruff/mypy 미설치이므로 이 프로젝트 검증에 사용하지 않음 |
| Node | v24.19.0 | bundled 실행 파일은 존재 |
| npm | PATH에 없음 | 현재 `npm run ...` 실행 불가 |
| pnpm | 11.19.0 | 실행 가능하지만 local `node_modules` 부재 |
| web dependencies | `apps/web/node_modules` 없음 | package 설치 없는 S0에서는 typecheck/build/test 실행 불가 |

확인한 핵심 Python import: FastAPI, Pydantic, PyYAML, requests, google-auth. 새 패키지는 설치하지 않았다. 웹 명령을 시도했을 때 pnpm이 누락 dependency를 받으려 했으나 sandbox network가 거부했고 즉시 중단했다. 그 과정에서 생긴 프로젝트 내부 `.pnpm-store`는 절대 경로가 workspace 안인지 확인한 뒤 제거했다. lockfile과 source는 수정하지 않았다.

## 진입점과 테스트 위치

- API application factory: `apps/api/main.py:create_app`, module app도 같은 파일에서 생성.
- Frontend: `apps/web/src/main.tsx` → `App.tsx`.
- Python tests: `tests/`; pytest의 `pythonpath`는 `.`과 `src`, testpaths는 `tests`.
- Frontend tests: `apps/web/test/*.test.mjs`; `tsconfig.test.json`가 `.tmp/web-tests`로 일부 TypeScript만 emit.
- 현재 web test script의 `rm -rf`는 Windows 호환이 아니다. S3에서 안전한 script로 고친다. dependency가 준비된 환경에서는 `.tmp/web-tests` 절대 경로를 검사하고 그 디렉터리만 PowerShell `Remove-Item -LiteralPath ... -Recurse -Force`로 정리한 뒤 TypeScript compile 성공 후 Node tests를 실행한다.

## 기준선 검증 결과

| 구분 | 정확한 명령 | 결과 | 소요 |
|---|---|---|---:|
| 전체 Python tests | `...Python312\python.exe -m pytest tests -q -p no:cacheprovider` | **167 passed, 3 failed**, 총 170 | 18.46초 |
| source adapter/LLM 경계 표본 | `...Python312\python.exe -m pytest tests/unit/test_fred.py tests/unit/test_ecos.py tests/unit/test_kosis.py tests/unit/test_market_proxy.py tests/unit/test_llm_provider_fallback.py tests/unit/test_structured_output.py tests/unit/test_analyst_debate.py -q -p no:cacheprovider` | **32 passed** | 2.08초 |
| lint | `...Python312\python.exe -m ruff check src apps/api tests --no-cache` | **5 errors** | 1.03초 |
| type checking | `...Python312\python.exe -m mypy src apps tests` | **131 source files, no issues** | 18.07초 |
| frontend | `pnpm run typecheck`, `pnpm run build`, `pnpm test` 시도 | **미실행**: dependency 부재, registry 접근 거부. 설치하지 않음 | 해당 없음 |
| mirae donor | 같은 Python으로 donor root에서 `-m pytest -q -p no:cacheprovider` | **218 passed** | 5.21초 |
| DART donor | 같은 Python으로 donor root에서 `-m pytest -q -p no:cacheprovider` | **collection error** | 15.15초 |

## 기존 실패 분류

1. `tests/api/test_session_prepare_live.py::test_prepare_live_route_uses_backend_snapshot_service`
   - 현재 `WARROOM_NEWS_COLLECTION_ENABLED` 기본 비활성 경로는 FRED/ECOS/KOSIS/시장만 수집한다.
   - 테스트는 GDELT/Naver/RSS 중 하나를 여전히 요구한다. 뉴스 제외라는 새 제품 범위와 과거 기대가 충돌한다.
2. `tests/integration/test_session_preparation.py::test_snapshot_preparation_service_live_mode_calls_collectors_and_builds_snapshot`
   - 동일하게 GDELT가 반드시 포함된다는 과거 기대 때문에 실패한다.
   - S1 저장 계약과 직접 관련은 없지만 S2에서 뉴스 0건을 명시한 새 regression으로 교체해야 한다.
3. `tests/spec/test_phase1_spec_contracts.py::test_role_prompt_files_match_the_current_mvp_roster_only`
   - 파일 17개, `MVP_ROLES` 13개다. 초기 기본 2호출 구조에 맞춰 S5에서 prompt inventory를 정리할 대상이다.
4. Ruff 5건
   - `analyst_run_service.py` E501 1건, `test_frontend_manual_session_flow.py` E402 3건/E501 1건이다. S0 조사 때문에 생긴 오류가 아니다.
5. DART donor collection error
   - `dartval/raw.py`가 import 시 donor root의 `data`와 `output` 디렉터리를 생성한다. donor read-only 원칙과 현재 sandbox 권한 때문에 `PermissionError`가 발생했다.
   - 테스트를 통과시키려고 donor에 쓰기 권한을 주거나 폴더를 만들지 않았다. S2/S4 이식 시 import side effect를 제거하고 저장 경로를 주입한 뒤 13개 순수 테스트를 옮긴다.

## 구성 alias 상태

값은 읽거나 출력하지 않고 이름 존재만 검사했다. 다음 alias 중 현재 process environment에 설정된 것은 **0개**다.

`FRED_API_KEY`, `ECOS_API_KEY`, `KOSIS_API_KEY`, `DART_API_KEY`, `OPENDART_API_KEY`, `WARROOM_LLM_API_KEY`, `ZAI_API_KEY`, `NVDA_LLM_API_KEY`, `NAVER_CLIENT_ID`, `NAVER_CLIENT_SECRET`, `GOOGLE_CLOUD_PROJECT`, `WARROOM_GDELT_BIGQUERY_PROJECT_ID`.

따라서 이 run의 `live_check=not_run`이다. `.env` 파일의 값은 열거나 결과에 복사하지 않았다. S1은 fixture와 typed contract로 진행할 수 있다. S2의 live 활성화 전에는 필요한 alias의 사용자 보유 여부와 provider 응답을 별도로 확인해야 한다.

## 기준 파일 hash

| 파일 | SHA-256 |
|---|---|
| `pyproject.toml` | `0250CF8B8F5E55EC4BBA9B63EC42BC2F02A9BB207D52117AC510C7CB7C943694` |
| `apps/web/package.json` | `15F7D10A50190869E21C95D77CE9FBAD03C8B4A07E3CAC846921528B7896F8F9` |
| `spec/series_catalog.yaml` | `271FB208CB8F8DA860667BAE38DF3221E7B8F691AD1F3DDAEF5C0F59393FF28F` |

## 후속 실행 명령

PowerShell 예시:

```text
$researchPy = 'C:\Users\박제형\AppData\Local\Programs\Python\Python312\python.exe'
& $researchPy -m pytest tests/research/test_contracts.py tests/research/test_store.py tests/research/test_asof.py -q -p no:cacheprovider
& $researchPy -m ruff check src/warroom/research tests/research --no-cache
& $researchPy -m mypy src/warroom/research
```

S1은 frontend dependency를 요구하지 않는다. S3에 들어가기 전에는 lockfile 그대로 web dependencies를 준비한 검증 환경이 필요하다.
