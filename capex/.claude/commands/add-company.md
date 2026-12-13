추적 종목을 추가합니다. 인자: $ARGUMENTS (예: "Celestica CLS US", "이녹스첨단소재 272290 KR")

1. config/universe.yaml companies에 id, name, market, ticker(미국) 또는 stock_code(한국), theme, layer를 추가합니다.
2. 이 회사의 주요 고객(매출 원천)과 주요 구매처(지출처)를 공시·IR·보도로 확인해 config/links.yaml에 src→dst로 추가합니다. 근거가 약하면 w=1, 공시로 확인되면 w=2~3.
3. `python -m pytest -q`와 `python -m capex_radar update --ids <id>`로 확인합니다.
