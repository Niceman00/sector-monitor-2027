config/estimates.yaml의 CapEx 가이던스·컨센서스를 최신으로 갱신하세요.

1. estimates.yaml에 있는 종목과, universe.yaml의 groups.hyperscalers·memory_foundry 종목을 대상으로 합니다.
2. 웹에서 최근 실적 발표·IR 자료·주요 언론을 찾아 capex_2026, capex_2027e(US$B)를 확인합니다. 회사 가이던스를 우선하고, 없으면 컨센서스를 날짜와 함께 적습니다.
3. 바뀐 값만 고치고 note, source(URL), as_of(오늘 날짜)를 함께 갱신합니다. 확인되지 않은 숫자는 넣지 않습니다.
4. 원화·대만달러는 그날 환율로 달러 환산하고 note에 환율을 적습니다.
5. `python -m capex_radar report`를 실행해 바뀐 점을 요약합니다.
