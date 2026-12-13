# CapEx 레이더

빅테크와 반도체 회사의 설비투자(CapEx)가 어느 공급사의 매출로 흘러가는지 공시 데이터로 추적하고, 그 연결 구조에서 투자 아이디어를 찾는 프로그램입니다. 한국 40개·미국 68개 종목과 지출→매출 연결 267개가 들어 있습니다.

## 무엇을 하나요

1. **실적 수집** 미국은 SEC EDGAR, 한국은 OpenDART에서 분기·연간 매출과 CapEx(현금흐름표 '유형자산 취득')를 받아옵니다. 누적으로만 공시되는 CapEx는 분기값으로 나누고, TTM과 전년비를 계산합니다.
2. **전망 결합** 공시에 없는 2026·2027E CapEx 가이던스는 `config/estimates.yaml`에서 읽습니다.
3. **연결 분석** 각 회사로 돈을 보내는 지출처(최대 3단계 위)의 CapEx 증가율을 가중 평균해 '물려받는 CapEx 증가율'을 구합니다.
4. **아이디어 발굴**
   - *후행 수혜 후보*: 지출처는 빠르게 늘리는데 자기 매출은 덜 오른 회사 (반영 격차 +)
   - *기대 선반영 점검*: 매출이 지출처보다 크게 앞서 달리는 회사 (반영 격차 −)
   - *아이디어 판정*: `ideas.yaml`의 규칙으로 '강화·관찰·경고'를 자동 판정
5. **변화 감지** 지난 실행과 비교해 새 분기 실적, 가이던스 변경, 판정 변화, 매크로 경고선 돌파를 알려 줍니다.
6. **출력** `reports/latest.html`(대화형 대시보드), `summary.md`(블로그·노션용 요약), `companies.csv`(엑셀), `latest.json`

## 한 번에 설치하고 실행하기 (Windows)

압축을 푼 폴더에서 **`setup_and_run.bat`를 더블클릭**하면 끝입니다.

1. 파이썬을 찾고, 없으면 winget으로 설치할지 묻습니다.
2. 가상환경(.venv)을 만들고 필요한 패키지를 설치합니다.
3. 처음 한 번만 이름·이메일(SEC용)과 DART 인증키를 묻고 `.env`에 저장합니다.
4. 키와 접속을 점검합니다.
5. 공시 데이터를 받아 분석하고 보고서를 브라우저로 엽니다.
6. 매주 월요일 07:10 자동 실행을 작업 스케줄러에 등록합니다.

다시 실행해도 이미 끝난 단계는 건너뜁니다. 수동으로 지금 갱신하려면 `scripts\run_update.bat`를 더블클릭하세요. 실행 기록은 `data\update.log`에 남습니다.

## 직접 설치 (macOS·WSL 또는 수동 설정)

```bash
cd capex-radar
python -m venv .venv
.venv\Scripts\activate          # macOS·WSL: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS·WSL: cp .env.example .env
```

`.env`에 키를 채웁니다.

| 항목 | 어디서 | 비용 |
|---|---|---|
| `SEC_USER_AGENT` | 이름과 이메일 (예: `Hong Gildong hong@example.com`). SEC 접속 규정 | 무료, 가입 없음 |
| `DART_API_KEY` | [opendart.fss.or.kr](https://opendart.fss.or.kr) → 인증키 신청 | 무료 |
| `ECOS_API_KEY` (선택) | [ecos.bok.or.kr/api](https://ecos.bok.or.kr/api) → 인증키 신청 | 무료 |

미국 금리·환율·유가는 FRED에서 키 없이 받습니다.

## 실행

```bash
python -m capex_radar doctor          # 키·접속·설정 점검
python -m capex_radar update --open   # 전체 수집 → 분석 → 브라우저로 보고서 열기 (첫 실행 5~10분)
python -m capex_radar update --only dart --ids 005930,000660   # 일부만
python -m capex_radar report          # 수집 없이 보고서만 다시 만들기
python -m capex_radar show 007660     # 한 종목의 지표·지출처·매출 원천
```

받아온 원자료는 하루 동안 캐시(`data/cache`)에 남아 다시 실행해도 빠릅니다.

## 자동 실행

- **Windows** `powershell -ExecutionPolicy Bypass -File scripts\install_windows_task.ps1` → 매주 월 07:10
- **macOS·Linux·WSL** `scripts/cron.example`의 한 줄을 `crontab -e`에 추가
- **GitHub Actions** 저장소에 올리고 Secrets에 키를 넣으면 `.github/workflows/update.yml`이 매주 돌고 보고서를 아티팩트로 남깁니다.

## 유지보수 (Claude Code)

이 폴더에서 Claude Code를 열면 `CLAUDE.md`를 읽고 구조를 압니다.

- `/update-estimates` 웹에서 가이던스·컨센서스를 찾아 `estimates.yaml` 갱신
- `/add-company Celestica CLS US` 종목과 공급 관계 추가

## 설정 파일

| 파일 | 내용 |
|---|---|
| `config/universe.yaml` | 종목, 시장, 테마, 지도 층위(layer), 그룹 |
| `config/links.yaml` | `src`의 지출이 `dst`의 매출이 되는 관계와 강도 `w`(1~3) |
| `config/estimates.yaml` | 2026·2027E CapEx 가이던스(US$B), 출처, 기준일 |
| `config/ideas.yaml` | 아이디어, 구성 종목, 확인·경고 규칙 |
| `config/macro.yaml` | 매크로 지표, 경고선, 환율 시리즈 |

## 계산 방법

- **TTM** 최근 4개 분기 합. 분기 XBRL이 없는 20-F 제출사(TSMC·ASML·Novo·SQM)는 최근 회계연도입니다.
- **달러 환산** 실행 시점 FRED 환율(없으면 macro.yaml 기본값)을 모든 기간에 적용합니다. 그래서 원화 종목의 전년비는 현지 통화 기준과 같습니다.
- **물려받는 CapEx 증가율** 가중치 = 연결 강도(w/3) × 단계 감쇠(한 단계마다 0.5). 지출처 증가율은 가이던스(2027E/2026)가 있으면 그것, 없으면 실제 CapEx TTM 전년비.
- **반영 격차** = 물려받는 CapEx 증가율 − 자기 매출 TTM 증가율.

## 한계

- 연결선은 공시·보도 기반의 정성 판단이며 거래 금액이 아닙니다. 고객 집중도가 높은 회사일수록 의미가 큽니다.
- (주)두산은 DART 연결 기준이라 전자BG만 따로 잡히지 않습니다.
- 지투지바이오는 `universe.yaml`에 종목코드(`stock_code`)를 넣어야 수집됩니다.
- 매출 인식 시점과 CapEx 집행 시점에는 수개월~1년의 시차가 있습니다.

투자 판단의 참고 자료이며 매수·매도 권유가 아닙니다.
