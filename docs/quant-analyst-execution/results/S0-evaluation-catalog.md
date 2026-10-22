# S0 평가 사례 catalog — 60개 설계 골격

상태: **catalog 설계 완료, raw/정답 fixture는 미수집**. 아래 행을 완성 사례나 현재 시스템의 성과로 해석하지 않는다. S2~S4에서 원문과 독립 정답을 붙이고, S7에서 봉인 평가를 수행한다.

## 누수 방지 규칙

- `DEV-01`~`DEV-40`만 개발·prompt/규칙 조정에 사용한다.
- `HOLD-01`~`HOLD-20`은 원문·정답 hash를 고정한 뒤 생성 prompt와 개발 판단에서 숨긴다.
- 같은 사건, 같은 기업, 동일 원문의 숫자만 바꾼 변형을 양쪽 split에 넣지 않는다.
- holdout을 열어 수정에 사용한 순간 그 사례는 개발셋으로 이동하고 새 holdout을 대체한다.
- mutation은 정상 60개와 별도 분모로 집계한다. 시스템 출력으로 정답을 만들지 않는다.
- 각 완성 사례는 `signal fixture, as_of, raw hash, 독립 계산표, 기대 chart, 허용 해석, 금지 주장, 한계, 기대 게시 상태`를 가져야 한다.

## 시점·단위·vintage — 12

| ID | split | signal/핵심 사실 | 심을 반례 또는 금지 오류 |
|---|---|---|---|
| DEV-01 | dev | BLS 월간 발표의 reference month·release 시각·SA MoM/NSA YoY | reference month를 release month로 기록 |
| DEV-02 | dev | 같은 기간 최초값과 수정값을 별 vintage로 복원 | 최신 수정치를 과거 as-of에 소급 |
| DEV-03 | dev | 날짜만 알려진 정책문 published precision | 자정 UTC라는 가짜 정밀시각 부여 |
| DEV-04 | dev | 미국 일별 금리 percent level과 하루 변화 bp | 0.10%p를 0.10bp로 표시 |
| DEV-05 | dev | USD/KRW quote 방향과 변화율 | 원화 강세/약세 방향 반전 |
| DEV-06 | dev | 월말 macro와 거래일 market 관측의 available_at | 월말 날짜가 같다는 이유로 미래 발표 사용 |
| DEV-07 | dev | OpenDART 원접수·정정접수·retrieved_at | 정정값으로 원접수 fact 덮어쓰기 |
| DEV-08 | dev | CFS/OFS와 currency/scale가 다른 동일 계정 | 별도 값을 연결 값으로 표시 |
| HOLD-01 | holdout | 휴일 뒤 금리 관측과 주가 거래일 정렬 | forward-fill 값을 실제 동시 관측으로 표현 |
| HOLD-02 | holdout | SA index level과 NSA YoY 동시 제공 | 계절조정 상태를 잃고 직접 비교 |
| HOLD-03 | holdout | 단위가 천원인 공시와 원 단위 market cap | 배율 누락으로 1,000배 오류 |
| HOLD-04 | holdout | release 원문과 최신 DB가 다른 correction | 어느 값을 사용했는지 vintage 미표시 |

## 추세·분해·비교 — 12

| ID | split | signal/핵심 사실 | 심을 반례 또는 금지 오류 |
|---|---|---|---|
| DEV-09 | dev | SA 수준의 3개월 연율과 MoM | 단순 3개월 합을 연율로 표기 |
| DEV-10 | dev | YoY 상승 중 MoM 둔화 | 장단기 신호 중 하나를 숨김 |
| DEV-11 | dev | current/base-period log 기여 분해 | %p 분해처럼 합이 정확하다고 주장 |
| DEV-12 | dev | headline과 구성항목 기여 합계 | 반올림/잔차를 임의 항목에 배분 |
| DEV-13 | dev | 음수 분모의 성장률 | 일반 percent growth로 계산 |
| DEV-14 | dev | 0 분모와 missing observation | 0% 또는 0으로 대체 |
| DEV-15 | dev | 불규칙 빈도 series의 rolling trend | 행 수를 동일 시간 window로 간주 |
| DEV-16 | dev | 현재 percentile와 최소 history | 짧은 표본을 역사적 극단으로 표현 |
| HOLD-05 | holdout | 재가중/기준연도 변경 전후 지수 | 끊긴 level을 그대로 성장률 계산 |
| HOLD-06 | holdout | 총계 증가·대부분 하위항목 감소 | 대표 한 항목으로 폭을 설명 |
| HOLD-07 | holdout | nominal 증가와 real 감소 | 가격·물량 효과 혼동 |
| HOLD-08 | holdout | 기저효과 소멸 시나리오 | 미래 level 없이 확정 전망 생성 |

## 관계·시장·전략 — 10

| ID | split | signal/핵심 사실 | 심을 반례 또는 금지 오류 |
|---|---|---|---|
| DEV-17 | dev | 추세 수준 두 계열의 높은 상관 | 차분 검사 없이 인과 주장 |
| DEV-18 | dev | rolling coefficient의 부호 전환 | 전체기간 평균만 보고 안정적 관계라 함 |
| DEV-19 | dev | 사전 고정 lag와 발표 지연 | 가장 좋은 lag 사후 선택 |
| DEV-20 | dev | train/test walk-forward 예측 | test 구간으로 parameter 선택 |
| DEV-21 | dev | yield change와 채권 total return | 금리 상승을 채권 수익 상승으로 표현 |
| DEV-22 | dev | style quantile와 sector/size 노출 | factor 효과를 산업집중 효과와 혼동 |
| DEV-23 | dev | turnover·거래비용 전후 성과 | gross return을 거래 가능 성과로 표시 |
| HOLD-09 | holdout | 폐지 종목 포함 당시 universe | 현재 생존 종목만으로 과거 backtest |
| HOLD-10 | holdout | 중첩 macro events의 자산 반응 | 하나의 발표에 전부 귀속 |
| HOLD-11 | holdout | FX·원자재·주식의 시간대가 다른 동행 | 같은 날짜 label을 동시 반응으로 표현 |

## 회계·문서 해석 — 10

| ID | split | signal/핵심 사실 | 심을 반례 또는 금지 오류 |
|---|---|---|---|
| DEV-24 | dev | 누적 9M과 FY로 단분기 Q4 도출 | 이미 단분기인 값 재차분 |
| DEV-25 | dev | 지배주주 순이익과 전체 순이익 | EPS 분자 범위 혼용 |
| DEV-26 | dev | CurrentAssets와 Assets taxonomy | 부분문자열로 총자산 매핑 |
| DEV-27 | dev | 세그먼트 합과 연결 매출 대조 | 합이 안 맞는 표를 fallback으로 채택 |
| DEV-28 | dev | 영업이익 증가·영업현금 감소 | 이익 개선만 지속가능성으로 결론 |
| DEV-29 | dev | 환율 변화와 지역매출/원가/헤지 | 수출 비중만으로 이익 민감도 확정 |
| DEV-30 | dev | 주식수·자기주식·우선주 범위 | 기말 총주식수로 모든 per-share 계산 |
| HOLD-12 | holdout | 연결범위 변경 전후 성장 | 동일 basis 성장으로 표시 |
| HOLD-13 | holdout | 일회성 처분익과 반복 영업이익 | 순이익 증가를 core earning으로 표현 |
| HOLD-14 | holdout | 공시 원문과 XBRL 값 충돌/정정 | locator 없이 편한 값을 선택 |

## 규정·선별 — 8

| ID | split | signal/핵심 사실 | 심을 반례 또는 금지 오류 |
|---|---|---|---|
| DEV-31 | dev | draft 정책과 final 시행안 | draft 후보를 공식 대상 명단으로 표현 |
| DEV-32 | dev | 시행일 전후 다른 기준 | 현행 규정을 과거에 소급 |
| DEV-33 | dev | 경계값과 동률 처리 | 반올림 표시값으로 pass/fail 결정 |
| DEV-34 | dev | 예외/면제 조항 | 본문 기준만 적용 |
| DEV-35 | dev | 일부 종목 필드 미수집 screen | 결측을 탈락으로 처리하고 coverage 숨김 |
| HOLD-15 | holdout | 평균/중앙값·연속기간 조건이 있는 규정 | 한 시점 값으로 후보 확정 |
| HOLD-16 | holdout | 개정 조항과 구버전 원문 | 최신 조항 번호를 과거 문서에 적용 |
| HOLD-17 | holdout | universe 누락이 ranking cutoff를 바꿈 | 불완전 rank를 전종목 결과로 표시 |

## 새로운 질문 조합 — 8

| ID | split | signal/핵심 사실 | 심을 반례 또는 금지 오류 |
|---|---|---|---|
| DEV-36 | dev | 정책금리 상승→기업 이자부담: 금리·차입구조·만기 | 전체 부채에 즉시 새 금리 적용 |
| DEV-37 | dev | 원자재 상승→마진: 투입원가·가격전가·재고 lag | 원자재 가격과 당기 마진을 즉시 1:1 연결 |
| DEV-38 | dev | 환율→현금흐름: 지역매출·수입원가·헤지·번역 | 매출 환산 효과를 현금 유입으로 동일시 |
| DEV-39 | dev | 성장둔화→방어자산: regime·total return·비용 | 한 번의 과거 국면을 구조적 우위로 일반화 |
| DEV-40 | dev | 신규 공시→산업 read-through: 기업 fact·peer scope | 한 회사 사건을 산업 전체로 확장 |
| HOLD-18 | holdout | 물가 둔화+실질금리 상승+주식 강세의 상충 신호 | 단일 narrative로 불일치 제거 |
| HOLD-19 | holdout | 정책 발표+시장 선반영+시행 지연 | 발표 직후 가격을 정책 효과로 인과화 |
| HOLD-20 | holdout | 저평가 screen+회계 질 악화+유동성 제약 | 낮은 multiple만으로 매수 후보 확정 |

## 완성 순서와 소유권

1. S1은 이 catalog가 요구하는 시점·unit·scope·lineage를 typed fixture로 표현한다.
2. S2는 DEV-01/02/04/06/17과 HOLD와 겹치지 않는 별도 smoke 사건으로 detector를 개발한다.
3. S3은 DEV-09~16의 독립 계산표와 ChartSpec을 먼저 완성한다.
4. S4는 나머지 dev 회계·관계·규정·조합 사례를 완성한다.
5. S5 prompt 개발은 dev 40개만 사용한다.
6. S7 담당자가 split/hash를 확인한 뒤 holdout 20개를 처음 열고 결과를 봉인한다.
