# 멀티에셋 매크로 퀀트 애널리스트 봇: 구조 제안과 기존 코드 감사

검토일: 2026-09-16. 목적: 개인 트레이딩 의사결정을 지원하는 리포트와 퀀트 애널리스트 RA 포트폴리오. 사용자가 지정한 우선 범위는 **여러 자산·매크로 중심**이다.

검토 대상은 실제 존재하는 `C:/Users/박제형/Desktop/mirae_ai_hackathon`, `C:/Users/박제형/Desktop/dart_crawler`, `C:/Users/박제형/Desktop/warroomv2`다. README의 설명과 실행 코드를 구분해 검토했다. 이번 작업은 설계·감사이며 애플리케이션 코드 수정, 기존 폴더 삭제, 라이브 데이터 수집, 유료 LLM 호출은 수행하지 않았다.

## 1. 결론

권장하는 것은 **시점과 출처를 재현할 수 있는 정량 리서치 엔진 위에, LLM 해석과 제한된 반증 절차를 올리는 구조**다.

- `warroomv2`: 실행·스냅샷·LLM·리포트의 기반으로 가장 가깝다.
- `mirae_ai_hackathon`: 도구 계약, 근거 패키지, 숫자 검증, 회귀 테스트의 설계 자산이 좋다. 완성된 실데이터 공시 서비스로 간주하면 안 된다.
- `dart_crawler`: 국내 기업 재무 수집·회계 정리·주석 추출의 부품으로 유용하다. 현재 형태는 연간 재무·Excel 모델 중심이다.

세 폴더 모두 활용할 부분이 있다. 폴더 전체를 버릴 필요는 없지만, 세 프로그램을 그대로 합쳐도 목표를 충족하지 않는다. 추가 개발의 중심은 **공통 데이터 모델, 과거 시점 재현, 정량 분석, 주장별 검증, 평가 체계**다.

매크로 중심에서는 DART가 모든 분석의 출발점이 아니다. 금리·FX·주식·원자재를 분석하는 매크로/시장 계층이 중심이고, 공시는 경제 변화가 기업·산업에 전달되는 경로를 확인하는 보강 자료다.

## 2. 권장 데이터 흐름

```mermaid
flowchart TD
  A[공식 매크로·시장 데이터·공시 원문] --> B[원본 보존과 수집 기록]
  B --> C[단위·기간·자산·계정·시점 정규화]
  C --> D[결정론적 지표 계산과 품질 검사]
  D --> E[기준시점별 근거 패키지]
  B --> E
  E --> F[독립적인 애널리스트 초안]
  F --> G[주장별 수치·출처 검사]
  G --> H[핵심 가정에 대한 반박과 제한된 수정]
  H --> I[합의·이견·판단 보류를 포함한 리포트]
  I --> J[사후 평가와 전진 관찰 기록]
```

처음 제시한 순서에서 중요한 수정은 **정규화를 분석보다 먼저 수행한다**는 점이다. 이후 계산 결과도 공통 형식으로 다시 패키징한다. 원본을 정규화된 결과로 덮어쓰지는 않는다.

### 2.1 원본과 시간을 보존한다

원본 API 응답, 공시 ZIP/XML, 실제 사용한 문단·표를 해시와 함께 보존한다. 관측 대상 기간, 원기관 발표시점, 제공처에서 이용 가능해진 시점, 수집시점, 수정본 버전을 별도 필드로 둔다.

예를 들어 1월 물가와 그 수치가 2월에 발표됐다는 사실은 다른 시간 정보다. 1월 말 리포트에는 2월에 알려진 수치를 넣으면 안 된다. 2024년 실적이 2025년 공시에서 수정됐다면 최초 공시와 수정 공시를 모두 보존한다.

FRED의 기본 조회는 현재 알려진 수정값 기준이다. 과거 당시 알려진 값을 조회하려면 real-time period를 지정해야 한다. [FRED 공식 문서](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)

발표기관의 발표일과 FRED/ALFRED에서 실제 사용할 수 있게 된 시점도 다를 수 있다. 날짜만 확보한 자료로 장중 발표 직후 전략의 정확한 정보 접근 시각을 입증할 수는 없다. [FRED 발표일 문서](https://fred.stlouisfed.org/docs/api/fred/release_dates.html)

매크로 수정치 재생, 공시 정정 이력, 그 시점의 시장가격을 다루는 **point-in-time 계층**이 세 프로그램 사이에 새로 필요하다. 최신 수정치로 장기 추세를 분석하는 모드와 당시 자료로 과거 결정을 재현하는 모드를 구분한다.

### 2.2 모든 데이터를 하나의 자유 텍스트로 만들지 않는다

공통 계약은 다음과 같이 나누는 것이 적절하다.

| 객체 | 필요한 핵심 필드 |
|---|---|
| RawArtifact | 원문 ID, 원문 위치, 응답/문서 해시, 제공처, 수집시각, 요청 파라미터(비밀값 제외) |
| Observation | 지표·기업·자산 ID, 관측기간, 발표/이용가능 시각, 버전, 값, 단위, 통화, 빈도, 계절조정, 출처 |
| FinancialFact | 기업, 계정, BS/IS/CF, 연결/별도, 기간/시점, 분기/누적, 통화·배율, 접수번호, 정정 관계, 원문 위치 |
| DerivedMetric | 입력 fact ID, 공식, 파라미터, 추정/표본 기간, 결과, 단위, 코드 버전, 품질 플래그 |
| EvidencePacket | 기준시점, 질문, 검증된 사실·지표, 원문 발췌, 관련 반대 근거, 결측·한계, 데이터/분석 버전 |
| Claim | 사실/해석/시나리오, 대상 자산, 기간, 주장, 근거 ID, 가정, 반증 조건, 검증 상태 |
| ReportRun | 입력 스냅샷, 코드/프롬프트/모델 버전, 모델 실제 응답, 비용·지연·오류, 보고서, 평가 결과 |

`raw`에는 원본을 그대로 보관하고, LLM에는 질문에 필요한 검증된 수치와 원문 발췌만 전달한다. 추가 자료는 읽기 전용 도구로 요청하게 한다. 문서 전문을 매번 모두 프롬프트에 넣는 방식은 비교 기준과 출처 연결을 흐리게 한다.

### 2.3 결정론적 코드는 계산과 검증을 맡는다

| 분석 영역 | 우선 구현할 내용 | 해석 시 구분할 것 |
|---|---|---|
| 성장·물가 | YoY/MoM, 계절조정 여부, 3개월 모멘텀, 수정폭, 확산도 | 전월 대비 변화와 시장 예상 대비 surprise는 다름 |
| 금리·달러·신용 | 금리차, 곡선 기울기, 만기별 변화, 실질금리 관련 지표, 신용스프레드 | 금리 변화는 bp와 %를 구분; 자산별 민감도는 추정치 |
| 시장 반응 | 총수익률, 변동성, drawdown, 상관, 롤링 노출, 이벤트 전후 반응 | 환율·배당·분할·선물 롤·거래시간 차이 반영 |
| 기업·산업 | 매출/마진, 영업현금흐름, 재고·매출채권, CAPEX, 부채·이자 부담, 사업부/지역 변화 | 금융업 등 업종별 별도 지표와 계정 체계 필요 |
| 거시→기업 연결 | 환율·수요·원자재 변화와 기업 실적 노출, 산업별 집계 | 관측된 상관과 인과 설명을 분리 |
| 시나리오 | 명시적 금리·환율·매출·비용 가정별 민감도 | 가정값·추정값을 관측 사실처럼 표시하지 않음 |

계산을 코드로 옮긴다고 가정까지 객관적이 되는 것은 아니다. 회귀식·가중치·표본·창 길이는 모두 모형 선택이다. 모형 명세와 한계를 리포트의 근거에 포함한다.

공시 재무는 연결/별도와 분기/누적을 엄격히 구분해야 한다. DART 전체 재무제표 API는 이를 별도 필드로 제공하며, 분·반기 손익계산서의 당기금액은 3개월 금액이다. [DART 전체 재무제표 개발가이드](https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS003&apiId=2019020)

### 2.4 LLM은 경제적 설명과 반증을 맡는다

초기 구성은 매크로 analyst, 자산 간 파급 analyst, critic, report writer면 충분하다. 기업 공시 분석은 해당 이슈가 있을 때 실행하는 전문 모듈로 둔다. 지정학은 필요할 때 원문과 시장 전달경로를 확인하는 분석 주제이지, 모든 보고서에서 고정 분량을 채워야 하는 역할은 아니다.

LLM에 맡길 질문은 다음과 같다.

- 무엇이 달라졌고, 그 변화가 왜 중요한가?
- 성장·물가·정책·금융여건 중 어느 경로로 어느 자산에 영향을 줄 수 있는가?
- 이 설명과 모순되는 근거는 무엇인가?
- 이미 시장가격에 반영됐다고 볼 근거와 아직 알 수 없는 것은 무엇인가?
- 어떤 다음 관측이 나오면 판단을 바꿔야 하는가?

숫자 재계산, 재무 계정 합산, 확정적인 수익률·확률 생성은 LLM의 자유 서술에 맡기지 않는다. 비정형 문서의 계정 후보나 의미 분류에 LLM을 보조적으로 쓰더라도 원문 위치·검증 결과·미확정 상태를 남긴다.

Z.AI 등 제공처는 교체 가능한 어댑터로 둔다. 특정 모델이 더 좋은지는 동일 근거와 평가셋으로 확인한다. fallback 모델을 썼다면 실제 제공처와 모델을 기록한다. temperature=0은 응답의 완전한 재현성을 보장하는 계약으로 취급하지 않는다.

### 2.5 토론은 정확성을 보장하지 않는다

권장 순서는 독립 초안 고정 → 사실 검사 → 핵심 가정 1~3개 반박 → 필요한 추가 근거 조회 → 한 차례 수정 → 이견을 남긴 최종 편집이다. 기본 1회, 필요 시 최대 2회 같은 제한을 두고 비용 대비 개선을 측정한다.

같은 모델이 다른 역할 이름으로 동의했다는 사실은 독립적인 검증이 아니다. 토론 중 정확도가 악화되는 현상도 실험에서 보고됐다. 이 연구는 금융 예측 성능에 대한 직접 검증은 아니다. [Talk Isn't Always Cheap](https://arxiv.org/abs/2509.05396)

- 의견 변경에는 새 근거 또는 확인된 논리 오류가 필요하다.
- 다수결·합의율을 성공확률로 바꾸지 않는다.
- 검증기는 근거 ID 존재뿐 아니라 기업·지표·기간·값·단위·원문 위치의 연결을 확인한다.
- 중요한 근거가 없으면 해당 판단을 보류한다. 수집 실패 때도 검증된 표와 결측 내역은 제공할 수 있다.
- 최종 writer도 원 근거 패키지를 받는다. 다른 analyst의 요약만 다시 요약하게 하지 않는다.

## 3. 리포트의 형태

첫 화면에서 트레이더가 확인할 내용은 다음 순서가 적절하다.

1. 기준시점과 이전 보고서 이후 달라진 사실 3개.
2. 성장·물가·정책·금융여건의 상태와 이를 지지/반박하는 지표.
3. 자산별 조건부 시사점: 주식, 국채, FX, 금, 원유 등.
4. 공시·재무에서 확인되는 업종의 변화와 매크로 가설의 일치/불일치.
5. 기본/상방/하방 시나리오와 판단을 뒤집을 관측 조건.
6. 다음 발표·정책·실적 이벤트, 미해결 이견, 결측 자료.
7. 계산표, 원문 링크, 데이터 시점과 변경 이력.

자산별 항목은 `대상 / 기간 / 조건부 판단 / 촉매 / 이미 반영됐는지의 근거 / 반증 조건 / 위험 / 근거 ID`로 구조화한다. 확률을 제시하려면 예측 대상과 기간, 추정 방법, 사후 평가가 있어야 한다. 그렇지 않으면 시나리오와 근거 수준을 제시한다.

설명 예시: “물가 둔화가 채권에 우호적”에서 끝내지 않고, 물가 모멘텀 변화, 금리곡선의 실제 반응, 그와 모순되는 성장 지표, 다음 발표에서의 무효화 조건을 함께 제시한다. 기업 공시는 재고/수주/마진이 그 매크로 해석과 맞는지 확인한다. 이는 보고서 설계 예시이며 현재 시장에 대한 판단이 아니다.

## 4. warroomv2: 재사용과 제외

### 재사용할 코드와 아이디어

| 대상 | 재사용 이유 | 필요한 보강 |
|---|---|---|
| [Evidence 모델](C:/Users/박제형/Desktop/warroomv2/src/warroom/models/evidence.py:12), [스냅샷 빌더](C:/Users/박제형/Desktop/warroomv2/src/warroom/services/snapshot_builder.py:19) | 공통 근거 객체와 한 실행에서 고정된 입력 | typed 수치·단위·기간·버전·발표/이용가능 시각 추가 |
| [패킷 빌더](C:/Users/박제형/Desktop/warroomv2/src/warroom/evidence/packet_builder.py:51) | 데이터 충족도와 부족 자료를 표현 | 건수 충족과 분석상 충분함을 구분; 주장별 필수 자료 검사 |
| [LLM client](C:/Users/박제형/Desktop/warroomv2/src/warroom/llm/client.py:52), [structured output](C:/Users/박제형/Desktop/warroomv2/src/warroom/llm/structured_output.py:67) | 모델 어댑터, 응답 파싱·스키마 검사·오류 처리 | 수치/출처 의미 검증, 실제 모델 버전·비용 기록 |
| [세션 실행](C:/Users/박제형/Desktop/warroomv2/src/warroom/services/session_runner.py:78), [artifact 저장](C:/Users/박제형/Desktop/warroomv2/src/warroom/storage/artifact_store.py:10) | 실행 이력, API, 결과 재조회 | 원본·분석 lineage, 변경 불가 manifest, 재생 평가 |
| [독립 초안/critic 반복](C:/Users/박제형/Desktop/warroomv2/src/warroom/agents/analyst_debate.py:51) | 독립적인 첫 의견과 반박 후 수정의 골격 | 역할 재편, 원문 재조회, 주장 단위 검사, 한정된 라운드 |
| collectors와 source health | 제공처별 어댑터와 실패 상태 표시 | 실제 응답 계약·시계열·시점·라이선스 재검증 |

### 그대로 가져오면 안 되는 부분

1. **최신 요약을 시계열 분석으로 취급하는 구조.** [FRED 요청](C:/Users/박제형/Desktop/warroomv2/src/warroom/collectors/us/fred.py:36)은 최근 5개만 요청하고 real-time period를 지정하지 않는다. [정규화](C:/Users/박제형/Desktop/warroomv2/src/warroom/evidence/normalize.py:17)는 텍스트·언어·URL 정리에 가깝다. 경제통계 정규화 엔진과 다르다.
2. **시계열 저장에 부적합한 dedupe.** [dedupe_key](C:/Users/박제형/Desktop/warroomv2/src/warroom/evidence/dedupe.py:12)는 semantic_key만으로 같은 지표를 묶는다. 현재 스냅샷 대표값 선택에는 쓸 수 있으나, 여러 관측기간·수정본을 보존할 역사 저장소에 적용하면 안 된다.
3. **가짜 인용을 정상 인용으로 대체.** [_normalize_refs](C:/Users/박제형/Desktop/warroomv2/src/warroom/agents/analyst_debate.py:676)는 유효한 인용이 없으면 허용 목록 앞부분으로 대체한다. 직접 실행에서도 존재하지 않는 인용이 관계없는 실제 ID로 바뀌었다. 초안과 최종 결과에 선택된/허용된 ID를 일괄 붙이는 처리도 있어 문장별 근거 지지를 입증하지 못한다.
4. **고정 신뢰도와 고정 방향성.** [HouseReport](C:/Users/박제형/Desktop/warroomv2/src/warroom/services/analyst_run_service.py:505)는 LLM 모드이면 confidence=0.75를 부여한다. [결정론적 opening](C:/Users/박제형/Desktop/warroomv2/src/warroom/agents/opening.py:40)은 프로필의 default_stance와 고정 공식을 쓴다. 시험용/저하 모드 템플릿으로는 쓸 수 있지만 정량적 시장 판단·확률로 제시하면 안 된다.
5. **두 토론 경로와 역할/스펙의 불일치.** 기존 committee와 새 iterative analyst workflow를 모두 일반 엔진으로 유지하기보다 한 경로를 선택한다. 현재 프롬프트 파일 수와 MVP roster의 불일치가 테스트에서도 드러난다.
6. **후순위 UI·휴리스틱.** [국가 관계 생성](C:/Users/박제형/Desktop/warroomv2/src/warroom/summarizer/deterministic.py:160)은 양국 자료와 글로벌 자료의 channel을 합쳐 관계를 만든다. 개별 양국 관계의 실증적 확인이나 인과 추정이 아니다. 지구본·관계 그래프는 리서치 코어에서 제외하고 선택적 UI로 남긴다.
7. **검증 전 소스 확대.** [series_catalog](C:/Users/박제형/Desktop/warroomv2/spec/series_catalog.yaml:250)에 KOSIS `TO_VERIFY`와 provisional 정의가 있다. OECD/BIS 수집기도 [compact JSON 호환 형태](C:/Users/박제형/Desktop/warroomv2/src/warroom/collectors/global/official_macro.py:69)를 가정하므로 실제 SDMX 연결 검증을 별도로 해야 한다.
8. **수집만 하고 사용하지 않는 경로.** [collect_news_only](C:/Users/박제형/Desktop/warroomv2/src/warroom/scheduler/cron_collector.py:91)는 조회 후 로그를 남기며 그 결과를 스냅샷에 저장하지 않는다. 리포트 입력으로 이어지도록 수정하거나 비활성화한다.

`warroomv2`에는 DART 공시·재무 분석을 끝까지 연결한 실행 경로가 확인되지 않았다. 옵션 OI 집계나 며칠간 가격 변화 같은 계산은 있지만, 장기 매크로 요인 분석·재무 분석·역사 검증 엔진을 대체하지 못한다.

## 5. mirae_ai_hackathon / dart_crawler: 재사용과 제외

### 5.1 mirae_ai_hackathon

실제 API는 backend가 등록되지 않으면 fixture를 설치하고 LLM disabled로 실행된다. 파이프라인은 질의 분석·도구 실행·결정론적 문장 생성·검증이다. [main.py](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/main.py:24), [pipeline.py](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/pipeline.py:55)

현재 체크아웃에는 원문 corpus와 build DB가 없다. 따라서 README에 서술된 corpus 규모나 검색 성능을 이번 검토에서 재현한 것으로 보지 않았다. 여러 이벤트·정정·RAG 질의는 라우팅 의도와 미지원 처리가 있으나 끝까지 연결된 backend가 없다.

| 판단 | 대상 | 가져올 방식 또는 이유 |
|---|---|---|
| 재사용 | [ToolResult와 계약 검증](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/tools.py:47) | 정상 0건·조회 실패·검사 모수·기준을 구분하는 공통 도구 응답으로 확장 |
| 재사용 | [EvidencePack / Citation](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/evidence.py:12) | 계산 전후 사실과 출처를 LLM 앞에서 구조화. DART 외 제공처와 시점 필드를 추가 |
| 아이디어 재사용 | [CalcEvidence](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/evidence.py:28) | 분자·분모 출처를 각각 보존. 현재 구조 정의를 실제 계산 엔진 구현으로 오해하지 않음 |
| 보강 후 재사용 | [numbers.py](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/numbers.py:69), [verify.py](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/verify.py:183) | Decimal·한국어 금액·반올림 검사를 보조 검증기로 활용; 주장별 의미 검사를 별도 구현 |
| 재사용 | [의존성을 가진 실행 계획](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/planning.py:13), fixture 테스트 | 실행 결과와 실제 근거를 기록하는 방식, 외부 API 없는 회귀 검사 |
| 재설계 | [guard.py](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/guard.py:28) | 전망·예측·현재 주가 등의 키워드 차단은 목표와 충돌. 사실·해석·시나리오 구분으로 대체 |
| 운영 경로에서 제외 | [fixture 자동 fallback](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/main.py:26) | 테스트에는 유지하되 실데이터 실패 시 가짜 정상 응답을 내지 않도록 함 |
| 제외 | [대회용 응답 계약](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/pipeline.py:35) | 5개 문자열 키·무조건 HTTP 200·45초 예산은 report job의 요구사항과 다름 |
| 다시 작성 | [임시 SQL bridge](C:/Users/박제형/Desktop/mirae_ai_hackathon/config/bridge_catalog.json:39) | 값 기준 병합·대표 출처 선택을 정식 재무 fact/정정 계층으로 사용하지 않음 |
| 다시 검증 | [원문 값 파서](C:/Users/박제형/Desktop/mirae_ai_hackathon/scripts/build_value_exploration_db.py:323) | 계정 ID·기간 파싱 오류가 실제 재현됨 |

**중요 반례 1 — 숫자가 같아도 주장이 틀릴 수 있다.** 삼성·2025년·100억원이라는 도구행을 주고 현대·2025년·100억원이라는 문장을 검사하면 통과하는 반례가 재현됐다. [verify.py](C:/Users/박제형/Desktop/mirae_ai_hackathon/app/verify.py:102)는 숫자·날짜를 집합으로 검사하기 때문이다. 이 검사는 유용한 보조 수단이지만 기업/계정/기간/출처의 연결 검증을 대신할 수 없다.

**중요 반례 2 — 계정 이름 부분 일치가 서로 다른 계정을 합친다.** [계정 매핑](C:/Users/박제형/Desktop/mirae_ai_hackathon/scripts/build_value_exploration_db.py:244)과 첫 부분문자열 일치 로직에서 `CurrentAssets`, `NoncurrentAssets`가 모두 자산총계로 분류되고, 지배주주순이익 구분도 소실되는 사례를 직접 확인했다. 계정 ID의 정확한 매핑, 차원 정보, 미분류 상태와 회귀 검사가 필요하다.

**중요 반례 3 — 기간 문맥이 탈락한다.** [PERIOD_RE](C:/Users/박제형/Desktop/mirae_ai_hackathon/scripts/build_value_exploration_db.py:236)는 `CFY2025eFY_ConsolidatedMember`를 처리하지 못한다. 일부 재무상태표 기간 필터를 생략하는 처리를 분석상 안전한 일반 규칙으로 이식하면 안 된다.

현재 fast parser는 특정 수치 셀만 남기므로 완전한 원문 저장이나 범용 공시 검색 계층으로 볼 수 없다. 따라서 이 폴더는 **검증 설계와 도구 계약의 제공처**로 활용하는 것이 적절하다.

### 5.2 dart_crawler

실제 구현된 것은 한국 기업의 연간 OpenDART 재무 수집, 연결 우선·별도 fallback, 주석·세그먼트 추출, 회계 정리, Excel 분석/가치평가 산출물이다. 매크로·자산가격 시계열·LLM 토론·분기/TTM·공시 이벤트 스트림은 별도 개발이 필요하다. 현 체크아웃에는 기존 수집 결과 `data/output`이 없다.

| 판단 | 대상 | 가져올 방식 또는 이유 |
|---|---|---|
| 보강 후 재사용 | [OpenDART adapter](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:147) | 회사 식별·재무 요청 경험 활용. 응답 원문·시점·에러 상태·연결범위를 보존 |
| 보강 후 재사용 | [XBRL/계정 mapping](C:/Users/박제형/Desktop/dart_crawler/dartval/mapping.py:114) | 표준 계정 및 동의어 사전 활용. 원 namespace·차원·원계정도 남김 |
| 재사용 | [회계 대조](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:405), [mapping.verify](C:/Users/박제형/Desktop/dart_crawler/dartval/mapping.py:189) | 항등식과 coverage를 데이터 통과 조건으로 승격 |
| 보강 후 재사용 | [세그먼트와 원문 대조](C:/Users/박제형/Desktop/dart_crawler/dartval/segments.py:215) | 지역매출·사업부·비용 자료로 매크로 전달경로 확인; 모든 fallback에도 동일 검증 적용 |
| 아이디어 재사용 | [provenance.py](C:/Users/박제형/Desktop/dart_crawler/dartval/provenance.py:58) | 실측·가정·도출값 구분. 셀 색 대신 데이터 필드에서 관리 |
| 선택적 유지 | [Workbook 출력](C:/Users/박제형/Desktop/dart_crawler/build.py:321) | RA가 검토할 출력 형식으로 활용; 원천 DB·분석 엔진과 분리 |
| 처음에는 제외 | [DCF](C:/Users/박제형/Desktop/dart_crawler/dartval/dcf.py:230), [scenario](C:/Users/박제형/Desktop/dart_crawler/dartval/scenario.py:41) | 매크로 멀티에셋 코어의 필수 기능이 아니며 계산 불일치가 있음 |

그대로 가져오면 안 되는 문제는 다음과 같다.

1. **최신 수정치를 과거 실적으로 사용.** [raw.py](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:180)는 후속 보고서의 전기·전전기 값을 모으고 [to_tables](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:257)는 최신 보고서 값을 선택한다. 최신 기업 분석용으로는 의미가 있지만 당시 정보 재현 모드가 별도로 필요하다. 파일 상단 설명보다 실제 처리 경로를 기준으로 판단했다.
2. **raw.xlsx가 원본과 다름.** [build.py](C:/Users/박제형/Desktop/dart_crawler/build.py:63)의 저장 전에 최신 선택·중복 제거·부호 조정이 일어난다. [원본 워크북 기록](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:353)은 일부 복합 metadata도 제외한다. 원 API 응답/ZIP 저장층을 추가해야 한다.
3. **출처가 다른 보고서에 연결될 수 있음.** 데이터는 재무제표·연도별로 선택하지만 [출처](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:225)는 연도만으로 고른다. 합성 입력에서 FY2022 BS는 2023 보고서 값인데 출처가 2024 보고서로 표시됐다. 출처는 개별 fact 또는 실제 source statement에 연결해야 한다.
4. **검증 없는 fallback.** [segments.py](C:/Users/박제형/Desktop/dart_crawler/dartval/segments.py:449)의 legacy fallback에 표 위치·단위 가정과 기준값 검사 누락이 있다. 기준 매출 999,999,999와 다른 300,000을 채택하는 반례가 재현됐다.
5. **DCF/scenario의 서로 다른 계산.** WACC에서 세전/세후 차입비용 처리, terminal value 방식이 다르다. [dcf.py](C:/Users/박제형/Desktop/dart_crawler/dartval/dcf.py:254)의 terminal 성장 반영도 재검토해야 한다. 필요한 경우 하나의 순수 계산 결과를 JSON과 Excel에 각각 표시하도록 통합한다.
6. **부분 결측이 이익률을 부풀림.** [scenario.py](C:/Users/박제형/Desktop/dart_crawler/dartval/scenario.py:115)는 D&A 일부 누락 시 혼합 마진을 EBIT처럼 사용할 수 있다. 3년 실제 EBIT 마진 10%이고 마지막 해에만 D&A가 있는 합성 입력에서 모델 마진 13.33%가 재현됐다.
7. **미확인을 0 또는 상수 가정으로 대체.** [dcf.py](C:/Users/박제형/Desktop/dart_crawler/dartval/dcf.py:86)의 현금/부채 처리와 [기본 가정](C:/Users/박제형/Desktop/dart_crawler/dartval/dcf.py:230)을 무조건 관측 사실로 넘기면 안 된다. 확인된 0, 미공시, 수집 실패, 가정을 구분한다.
8. **연간·단일 경로 운영의 한계.** [raw.py](C:/Users/박제형/Desktop/dart_crawler/dartval/raw.py:44)는 연간 보고서 중심이다. 공시 목록 pagination과 원본 첨부 선택도 보강해야 한다. 일부 verify 함수는 통합 build 경로에서 호출되지 않으므로 검증을 파이프라인의 필수 단계로 연결한다.

이 폴더의 회계 검증 경험은 가치가 있다. 다만 Excel 중심 전체 파이프라인을 LLM의 입력 계층으로 삼기보다는 **재무 fact 추출·검사 부품**을 가져오는 편이 낫다.

### 5.3 통합 경계

권장 구성은 `warroomv2`의 API/실행/리포트 셸을 유지하고 새로운 연구 코어를 명확한 모듈 경계로 추가하는 것이다. `mirae`의 도구 계약·검증 아이디어와 `dart`의 수집/회계 부품을 그 코어에 맞춰 이식한다. 세 앱, 세 스키마, 두 가치평가 엔진을 모두 병렬 유지하지 않는다.

폴더 전체를 삭제할 이유는 없다. 원 프로젝트는 비교 기준과 회귀 자료로 보관한다. 새 제품에 포함하지 않을 대상은 해커톤 평가용 인터페이스, fixture 운영 fallback, 고정 인용/신뢰도, 검증 없는 파서 fallback, 중복 분석 엔진, 우선순위가 낮은 지도 UI다.

## 6. 추가 개발·자료의 우선순위

| 우선순위 | 필요한 것 | 세 폴더로 해결되지 않는 이유 |
|---|---|---|
| P0 | 원본 저장, 수정본 이력, as-of 조회 | 스냅샷 저장과 당시 이용가능 자료 재현은 다름 |
| P0 | 공통 매크로·시장·재무 스키마 | 현재 텍스트 evidence, QA rows, Excel 중심 데이터가 분리됨 |
| P0 | 재무 계정/기간/연결범위 검증 | 단순 문자열 매핑과 fallback만으로 비교 가능성을 보장 못함 |
| P0 | 주장별 사실·인용 검증 | ID 존재·숫자 포함 여부만으로 의미 지지를 판정 못함 |
| P0 | 과거 시계열과 결정론적 분석 엔진 | 최신값·단기 변화 요약만으로 모멘텀·노출·이벤트 검증 불가 |
| P1 | 시장가격·총수익률·거래일·자산 메타데이터 | 리포트 해석과 실제 투자 결과를 연결하는 데 필요 |
| P1 | 발표 일정과 당시 컨센서스 | 발표치-직전값을 시장 surprise로 대체할 수 없음 |
| P1 | 중앙은행·정책 원문 및 대상 산업의 공시 | 뉴스 제목만으로 정책 의미와 기업 전달경로 확인 불충분 |
| P1 | 평가셋·기준 모델·전진 기록 | 프로그램 테스트 통과가 리서치 품질·투자 유용성을 보장하지 않음 |
| P2 | SEC/해외 기업 공시, 포지셔닝·옵션·펀드플로 | 선택한 자산·질문에 필요할 때 범위를 확장 |
| P2 | 고급 검색, 추가 국가, 시각화, 전문 평가모형 | 먼저 작은 분석 범위의 데이터 품질과 유용성을 검증 |

컨센서스·OIS/선물 기반 정책 기대·과거 옵션 데이터 등은 별도 공급처가 필요할 수 있다. 공급처별 보존·재배포·포트폴리오 공개 권한을 확인하고 필요한 범위만 확보한다. 이번 검토에서는 특정 유료 공급처의 가격이나 계약을 검증하지 않았다.

실시간 틱 데이터, 전 종목 DCF, 전 세계 모든 공시, 거대한 벡터 DB, 복잡한 분산 실행 체계는 첫 버전의 필수 조건이 아니다. 작은 Python 모듈형 코어, 현재의 API/스케줄러, 파일 원본과 메타데이터 저장소로 먼저 완결된 리포트 경로를 만든다.

## 7. 개발 순서와 완료 기준

| 단계 | 산출물 | 다음 단계로 넘어갈 조건 |
|---|---|---|
| 1. 최소 데이터 범위 | 미국·한국 중심 매크로, 주식/국채/FX/금/원유 등 제한된 자산, 표본 기업 공시 | 원본→정규화→계산 출처를 추적 가능 |
| 2. LLM 없는 리포트 | 계산표·변화·결측·출처·시나리오 민감도 | 같은 입력과 코드로 같은 결과; 주요 값 원문 대조 |
| 3. 단일 analyst | 검증된 표와 원문에 대한 경제적 설명 | 숫자·기업·기간·인용 오류가 평가셋에서 관리됨 |
| 4. critic 추가 | 반박·수정·이견을 남기는 짧은 검토 | 같은 비용 기준 단일 analyst보다 개선이 확인됨 |
| 5. 전진 평가 | 일별 변화 보고와 주별 종합 보고의 버전 기록 | 시간 절약·오류율·의사결정 유용성을 측정 |
| 6. 범위 확장 | 해외 공시·추가 자산·특화 요인 | 추가 자료가 개선하는 질문과 평가 항목이 명확함 |

일별 고정 기준시점에 시장/매크로 변화 요약, 주요 발표·공시 때 이슈 메모, 주별 종합 보고를 만드는 형태를 권한다. 발표 시각·수집 지연·장 마감 차이를 고려한다. 사용자가 보유 기간을 별도로 정하지 않았으므로 장중 고빈도 체계는 전제하지 않았다.

## 8. RA 포트폴리오로 보여줄 증거

핵심 연구 질문은 “매크로 사실과 기업 공시를 함께 쓰면 매크로 자료만 쓴 리포트보다 해석과 의사결정이 개선되는가?”로 잡을 수 있다. 토론 자체도 검증 대상이다.

동일한 기준시점·자료·대략적인 비용 한도에서 다음을 비교한다.

- A: 결정론적 표와 규칙 기반 보고.
- B: A + 단일 LLM 해석.
- C: A + 독립 초안 + critic 검토.
- 각 조건에서 공시 자료 포함/제외를 비교해 공시의 추가 기여를 확인.

평가를 세 층으로 나눈다.

1. **데이터/사실 품질:** 숫자·단위·기간 오류, 출처 일치율, 원문 위치 확인, 정정 처리, 미래정보 누수, 결측 표기.
2. **리서치 유용성:** 핵심 변화 포착, 반대 근거, 반증 가능성, 블라인드 평가, 보고 준비 시간, 사용자의 의사결정 기록.
3. **예측/전략 평가:** 예측 대상과 기간을 사전 정의한 경우에만 방향·확률 calibration, 거래비용 이후 결과, drawdown, turnover, 표본과 오차를 평가.

과거 분석은 시계열 순서에 따른 학습/검증 분리와 walk-forward로 수행하고, 파라미터를 전체 기간을 보고 조정하지 않는다. 금융 서술의 타당성과 매매 전략의 수익성은 별도 주장이다.

현재 LLM으로 과거 리포트를 재생하면 학습 과정에서 이후 사건을 이미 접했을 가능성이 남는다. 입력을 당시 자료로 제한했다고 완전한 미래정보 차단을 주장하지 않는다. 사전 저장된 일별/주별 보고서의 전진 평가를 병행한다. 예를 들어 8~12주 운영은 초기 운영·품질 증거가 될 수 있지만 장기 투자 성과 검증으로는 부족하다.

포트폴리오에 포함할 것은 재현 명령, 데이터 사전, 계산 명세, 출처가 연결된 실제 보고서, 기준 모델 비교, 실패 사례, 오류 개선 기록이다. 특정 자산의 방향을 맞혔다는 사례만 고르는 구성은 피한다.

## 9. 검증 기록

`warroomv2`에서 Python 3.12로 `python -m pytest tests -q -p no:cacheprovider`를 실행했다. **167 passed, 3 failed**였다. 실패는 live snapshot 테스트의 뉴스 근거 조건 2건과 role prompt 파일 수/roster 불일치 1건이다. 이는 해당 환경의 기존 테스트 결과이며 라이브 API의 성공/실패를 직접 입증하는 검사는 아니다.

`ruff check src apps/api tests --no-cache` 결과는 기존 lint 오류 5개(E402 3개, E501 2개)다. 애플리케이션을 변경하지 않았고 해당 오류를 이번 설계 검토에서 수정하지 않았다. 프런트엔드 빌드, 전체 타입 검사, 실제 키를 사용한 데이터 수집, 실제 LLM 품질/지연/비용은 검증하지 않았다.

병렬 감사에서 `mirae_ai_hackathon`은 `python -B -m pytest -q -p no:cacheprovider`로 **218개 통과**했다. fixture 기반이므로 실제 DB corpus·실수집·LLM 품질의 증명은 아니다. 위 계정 오분류·기간 누락·기업 오귀속 반례는 기존 테스트가 통과하는 상태에서 별도로 재현됐다.

`dart_crawler`는 외부 호출과 import 시 폴더 생성을 차단한 오프라인 환경에서 기존 순수 회귀 함수 **13/13 통과**, Python 소스 AST 검사 통과를 확인했다. 출처 오귀속·legacy parser 검증 우회·부분 D&A 마진 문제는 합성 입력으로 재현됐다. 실제 다기업 수집, Excel 수식 재계산, 비12월결산, 연결범위 변화, DCF/scenario 동등성을 확인한 결과는 아니다.

직접 재현한 `warroomv2` 반례: `_normalize_refs(['invented'], {'unrelated-existing-ref'})`가 `['unrelated-existing-ref']`를 반환한다. 이는 출처 ID가 실제로 존재한다는 조건과 주장을 지지한다는 조건이 다름을 보여준다.

이 문서만 신규 작성했다. 코드 정리나 파일 삭제는 수행하지 않았다. 남은 주요 위험은 실제 원문/자료 커버리지, 시점 정확성, 재무 파서의 일반화, 인용의 의미 검증, 리포트의 전진 평가다.
