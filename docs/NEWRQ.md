1. globe에 국가 5개밖에 없고, 국가 간 관계 불명확. 우호/적대/의존 등 여러 요소로 관계 종류를 사전에 정리해놓고 이를 바탕으로 국가 간 연결 선 색상을 다르게 하여 국가 간 관계 명확하게 보이도록 할 것.
2. 국가 간 관계에 대한 설명이 불필요하게 나뉘어져 있음(ex: Eurozone과 China는 share economy, trade eachother, tension, conflict 모두 있는데 2칸에 걸쳐 작성됨). 한 칸에 통합하고, 토글로 보이거나 보이지 않게 하는걸 할 수 있도록 변경
3. 세션 스냅샷 삭제
4. LLM rollout 여전히 one analyst. 복수의 analyst가 작동하도록 변경. 이때 애널리스트 종류는 기존 방식과 다르게 국가별 1명(특정 국가 뉴스+매크로 데이터 사용) + 비판하는 팀장 1명으로 재작성
5. run 할 시 새로 등장하는 Thin globe milestone 삭제. 
6. House result report 제대로 작성되지 않고 있음. US view만 있고 kr view는 없음. 애초에 house result report 섹션 UI 자체도 올바르지 않음. 여기는 최종 결론만 보여줘야 함. 
7. Evidence ref는 Latest Headlines 섹션에서 보여주는 것처럼 깔끔하게 정리하고 URL 하이퍼링크 연결
8. Dissent preserved, linked path 등은 보기 불편하게만 만들고 역할 못하고 있음. 어떤 경우에도 전체 UI에서 session id를 보여줘서는 안됨.
9. Consequence trace가 보기 불편하고, 내용도 부족함. 토글로 숨기기 가능하게 하거나 다른 탭으로 넘어가서 볼 수 있도록 바꿔줘.
10. Run mileston 삭제
11. Latest Snapshot Feed는 Run 후에도 최하단으로 내려가지 않고 Country relationship globe 아래에 보이게 해줘.
12. 화면을 3개의 탭으로 구성해서 한 탭만 보이도록 하고, 상단에서 다른 탭을 클릭해 넘어갈 수 있도록 UI 구조 변경해줘. 탭 선택 섹션은 제목 및 start manual session 버튼이 있는 칸 바로 아래에 위치해야 해. 1번 탭은 Country relationship globe와 Latest Snapshot Feed, Copy-ready briefing chunk, Snapshot metadata로 구성. 2번 탭은 house result report 내용 및 evidence 자세하게 보여줘. 3번 탭은 구체적인 report가 만들어지는 ai analyst debate 과정 보여주도록 구성해.
13. 최종 UI는 news url 및 헤드라인, backend-owned export 제외하면 모두 한국어로 리포트, 정보 등 보여주도록 해. 