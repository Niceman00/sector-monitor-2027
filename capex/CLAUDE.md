# CapEx 레이더 — Claude Code 작업 안내

빅테크·반도체 CapEx가 공급사 매출로 이어지는 구조를 공시 데이터로 추적하는 파이썬 도구입니다.

## 구조
- `config/universe.yaml` 종목(108)과 그룹 · `links.yaml` 지출→매출 연결 · `ideas.yaml` 아이디어와 판정 규칙 · `estimates.yaml` 가이던스·컨센서스 · `macro.yaml` 매크로 지표·환율
- `capex_radar/sources/` SEC(companyfacts), DART(fnlttSinglAcntAll), FRED·ECOS 수집기
- `periods.py` 누적값→분기, TTM·전년비 · `metrics.py` 종목 지표(달러 환산) · `graph.py` 물려받는 CapEx 증가율·반영 격차 · `ideas.py` 판정·자동 발굴·변화 감지
- `report.py` + `template.html` HTML·MD·CSV·JSON 출력 · `store.py` SQLite(data/radar.db)

## 규칙
- 숫자를 지어내지 않습니다. estimates.yaml에는 출처 URL과 as_of를 함께 적습니다.
- 종목 id는 한국 6자리 코드를 문자열로 씁니다 (`"005930"`). 로더가 정수도 6자리로 고쳐 주지만 YAML에는 따옴표를 권장합니다.
- 설정을 바꾸면 `python -m pytest -q`로 확인합니다 (설정 검증 포함).
- 분석 로직을 바꾸면 tests/test_pipeline.py에 경우를 추가합니다.

## 자주 쓰는 명령
- `python -m capex_radar doctor` 키·접속 점검
- `python -m capex_radar update --open` 수집→보고서
- `python -m capex_radar show 007660` 종목 상세
- `/update-estimates` 가이던스 갱신, `/add-company <이름 코드 시장>` 종목 추가
