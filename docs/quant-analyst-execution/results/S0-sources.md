# S0 자료 계약과 첫 종단 사례

확인일: 2026-09-17. 이 문서는 **활성화 결정**과 **검증 대기**를 구분한다. environment alias가 없어서 이번 run에는 live API 호출이 없다. URL과 제한은 공식 문서 및 현재 코드를 대조했으며, 실제 response schema·series metadata·값은 S2 live check 전까지 검증 완료가 아니다.

## 등급 정의

- `첫 종단 필수`: S2/S3의 최소 자동 파이프라인을 증명하는 자료. 다른 자료가 없어도 이 범위로 진행한다.
- `S4 확장 필수`: 멀티자산·한국시장·공시/재무라는 제품 목표에 필수지만 S3 code-only vertical slice를 막지 않는다.
- `선택`: 정의·권리·접근성·분석 가치가 확인된 뒤 활성화한다.
- `제외`: 초기 운영에서 호출하지 않는다.

## source 계약

| 등급 | source / 용도 | key·호출/현재 구현 | 시점·revision·단위 계약 | 권리·공개와 S2/S4 판정 |
|---|---|---|---|---|
| 첫 종단 필수 | **BLS CPI release + Public Data API v1**: 공식 발표 원문, headline/core와 구성 | v1은 등록 key 불필요, 25 query/day·25 series/query·10 years/query. 현재 adapter 없음. release HTML/PDF와 JSON을 raw로 함께 저장 | release timestamp, reference month, SA MoM/NSA YoY, index level·relative importance 분리. archived release와 최신 DB 수정 가능성을 별 vintage로 둠 | 공식 공개 자료. S2에서 작은 BLS adapter 신규 구현. CPI는 첫 fixture일 뿐 report 형식/고정 주제가 아님. [BLS API](https://www.bls.gov/developers/), [API limits](https://www.bls.gov/developers/api_FAQs.htm), [release archive](https://www.bls.gov/bls/news-release/cpi.htm) |
| 첫 종단 필수 | **FRED/ALFRED**: DGS2·DGS10·T10Y2Y·DFF·broad dollar 등 일별 금융조건과 vintage | `FRED_API_KEY`. 현재 collector는 최신 5개 내림차순만 읽고 raw/history/vintage/release metadata를 보존하지 않음 | observation date와 available/retrieved 시각 분리. yield는 percent level, spread는 bp 변환을 코드에서 수행. `realtime_start/end` 또는 vintage_dates를 보존 | series별 제3자 copyright note를 검사하고 portfolio 공개 범위를 제한. FRED notice 필요. S2에서 history/pagination/vintage/raw로 수정. [observations/vintage](https://fred.stlouisfed.org/docs/api/fred/series_observations.html), [terms](https://fred.stlouisfed.org/docs/api/terms_of_use.html) |
| S4 확장 필수 | **BOK ECOS**: 한국 CPI·정책금리·금리·환율·KOSPI/KOSDAQ 등 | `ECOS_API_KEY`. 현재 URL은 `series_id` 전체를 한 segment로 encode하고 1행만 요청하며 frequency/start/end 구조가 없어 실제 계약으로 활성화 불가 | 통계표/항목/frequency, 원단위·배율, SA 여부, period와 공표시각, 수정 여부 필요. daily market series도 가격/지수/수익률을 구분 | 공식 API key 발급 필요. `series_catalog`의 ECOS 항목 전부 `provisional_live_check_needed`. 공식 portal `https://ecos.bok.or.kr/api/`에서 실제 명세/응답을 S4 전에 고정 |
| S4 확장 필수 | **KOSIS**: 한국 실물·고용·무역·산업생산 | `KOSIS_API_KEY`. 현재 placeholder ID가 다수이며 `tblId`만 보내 item/classification/period가 부족함 | table/item/classification/unit/frequency/SA, 조사대상 기간, 공표일, revision과 metadata version 필요 | 분당 200회·요청당 40,000 cells. ID/항목을 공식 URL 생성기로 확정하기 전 disabled. [서비스와 제한](https://kosis.kr/openapi/introduce/introduce_01List.do), [통계자료 API](https://kosis.kr/openapi/devGuide/devGuide_0201List.do) |
| S4 확장 필수 | **OpenDART**: 신규/정정 공시, 원문 ZIP, 재무제표/주석 | `DART_API_KEY`(프로젝트 alias를 하나로 통일). donor는 import 시 디렉터리 생성, annual 11011 중심, latest restatement 선택, CFS 없으면 OFS fallback | rcept_no 14자리, original/correction 관계, filing/available/retrieved 시각, report code, CFS/OFS, instant/duration, taxonomy/context/unit를 fact마다 보존. latest 선택은 query에서만 | 공시 목록 `page_count<=100`, `total_page` 순회 필요. 일반 제한은 보통 20,000 requests 전후이나 계정별 상이할 수 있음. [공시검색](https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS001&apiId=2019001), [원문 ZIP](https://opendart.fss.or.kr/guide/detail.do?apiGrpCd=DS001&apiId=2019003) |
| S4 확장 필수 | **KRX Data Marketplace Open API**: 한국 주식 universe·가격/지수·기본 통계 | KRX 인증 신청 필요, 현재 adapter 없음 | 거래일/장 상태, 지수/가격/수익률, 수정주가/기업행위, 종목-기업 ID·상장/폐지 시점을 분리 | 이용/재배포 범위를 신청 서비스별로 확인 후 활성화. [KRX Open API](https://openapi.krx.co.kr/contents/OPP/MAIN/main/index.cmd), [이용방법](https://openapi.krx.co.kr/contents/OPP/INFO/OPPINFO003.jsp) |
| S4 확장 필수 | **공식 정책/보도 원문**: BOK/Fed/정부/거래소의 발표·규정 변경 | 일반 뉴스 crawler와 분리한 기관별 release feed/페이지 adapter. 현재 범용 공식 문서 adapter는 compact mock JSON 가정이라 disabled | 문서 bytes/hash, title, issuing body, published/effective time, draft/final, amendment, locator/조항을 보존 | 기관 원문과 첨부만 사용. robots/이용조건/변경감지 방식을 기관별 확인. LLM은 원문을 규정 실행 코드로 자동 승격하지 않음 |
| 선택 | **FRED의 SP500/VIX 등 제3자 시장 series** | 같은 key, 현재 catalog에 존재 | 지수 level과 return, market close와 FRED observation availability를 구분 | FRED 제공이 원 소유자의 재배포 허가를 뜻하지 않는다. series note/저작권 확인 뒤 개인용·포트폴리오 표시 범위를 정함 |
| 선택 | **yfinance** | 현재 dependency 없음. injected fetcher만 있으며 모든 exception 뒤 `csv_fixture` fallback | provider timestamp/adjustment/total return/FX quote 정의가 없음 | 운영 source로 활성화하지 않는다. 특히 live 실패를 fixture 성공으로 바꾸는 fallback을 제거한 뒤 권리/안정성을 별도 평가 |
| 제외 | Naver/GDELT/RSS/Telegram 뉴스·감성 | 현재 1차 범위 밖. key/Google auth도 없음 | 해당 없음 | S0~S7 호출 0건. 공식기관 원문은 뉴스와 구분 |

## 현재 catalog 판정

- FRED 20개 계열은 ID가 있으나 `verification_status`가 없고 collector가 최신 5개만 가져온다. catalog 존재를 운영 검증으로 보지 않는다.
- ECOS 8개 계열은 모두 `provisional_live_check_needed`다.
- KOSIS 7개 중 core CPI 하나도 `...IF_AVAILABLE`, 나머지는 `...TO_VERIFY` placeholder다.
- 현재 market defaults는 `yfinance`, fallback은 `csv_fixture`다. 이는 fixture test에는 유용하지만 live 모드의 신뢰 가능한 failover가 아니다.
- 환경에 source key alias가 0개여서 `live_check=not_run`이다.

## 첫 종단 사례 A — 공식 발표

`US_CPI_RELEASE_V1`은 발표형 signal의 검증 fixture다. 제품의 고정 CPI 리포트가 아니다.

1. **Raw**: BLS current/archived release HTML/PDF, API JSON, retrieval headers/time, SHA-256.
2. **Fact**: series ID, reference month, release/available/retrieved time, SA/NSA, index base/unit, headline/core/component value, footnote/status.
3. **Metric**: MoM/YoY, 3m annualized는 SA level에만 적용, acceleration, current-vs-base contribution, breadth. 모든 입력 fact ID와 formula version을 저장.
4. **Signal**: 새 reference period/release hash 또는 correction. polling 재수집은 무신호.
5. **Chart**: level·MoM/YoY/3m annualized, 구성 기여, release/correction marker. 혼합 단위는 별 axis/panel.
6. **Report**: 변화의 크기·구성·지속성, 금리/달러 전달경로 후보, 상충 지표와 다음 확인 자료. 정책/자산 방향을 단일 수치로 확정하지 않음.
7. **예상 실패**: release table과 latest DB 불일치, archived revision, SA/NSA 혼용, missing component, publication time 불명, BLS rate limit. 실패 부분만 partial로 두고 값을 추정하지 않음.

## 첫 종단 사례 B — 시장 변화

`US_YIELD_CURVE_MOVE_V1`은 일별 시장/금융조건 signal fixture다. 고정 채권 보고서 형식이 아니다.

1. **Raw**: FRED DGS2/DGS10/T10Y2Y/DFF 및 broad-dollar 응답 bytes와 series metadata/notes.
2. **Fact**: observation date, retrieved/available time, vintage, percent level, missing `.` status, source owner/copyright note.
3. **Metric**: 2y/10y daily bp change, 10y-2y spread bp, rolling percentile/z-score, curve steepening/flattening, dollar 동행. 휴일/서로 다른 최신 날짜를 같은 날로 forward-fill하지 않음.
4. **Signal**: 사전 고정된 robust threshold와 최소 history를 넘은 변화. backfill은 live event가 아니다.
5. **Chart**: 2y/10y levels, spread zero line, 변화량과 과거 percentile, CPI release marker는 실제 시각이 있을 때만 연결.
6. **Report**: inflation/growth/policy-premium의 대안 경로, 확인·반증 조건. 금리 변화 자체를 채권 total return으로 표현하지 않음.
7. **예상 실패**: holiday mismatch, missing observation, revision/vintage 누락, percent와 bp 혼동, copyrighted series 공개 제한, observation과 시장 close 시각 차이.

두 사례는 같은 raw→fact→metric→finding→ChartSpec→ReportDocument 계약을 사용한다. S2에서는 A/B 최소 자료만으로 감시·신호를 증명하고, S4에서 한국·DART·KRX·공식 정책 확장 필수를 완료한다.

## S1에 넘길 typed 예시와 반례

### Observation 예시

```text
source=FRED, natural_key=DGS10|2026-09-16|vintage=2026-09-17
entity=US_TREASURY_10Y, period=2026-09-16, value=Decimal, unit=percent
seasonal_adjustment=not_applicable, observed_at=period_date
available_at=unknown_until_verified, retrieved_at=timestamp
raw_hash, source_url, provider_locator, rights_status
```

### FinancialFact 예시

```text
source=OpenDART, receipt_id, corp_code, stock_code, taxonomy, context_id
statement=BS/IS/CF, scope=CFS/OFS, period_start/end or instant
value=Decimal, currency, scale, value_status, correction_of, raw_hash, locator
```

### 반드시 통과할 반례

1. 같은 reference month의 최초/수정 FRED 값은 서로 다른 vintage이며 최신값으로 덮어쓰지 않는다.
2. 같은 값이라도 기업·기간·scope가 다르면 dedupe하지 않는다.
3. `.`/빈 값/`-`는 0이 아니며 missing reason을 가진다.
4. CFS가 없어서 OFS를 사용한 fact는 CFS fact처럼 표시하지 않는다.
5. OpenDART 정정 접수와 원 접수는 각각 보존하고 historical-as-of에는 cutoff 뒤 정정을 넣지 않는다.
6. 날짜만 알려진 release에 임의의 정확한 시각을 부여하지 않는다.
7. raw hash는 압축 전 bytes 기준이고 URL/query/log에서 API key를 제거한다. 특히 ECOS key는 path segment에 있으므로 redaction이 필수다.
