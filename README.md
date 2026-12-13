# 2027 섹터 연결 모니터

'한국 관심종목 테마' 페이지의 8개 테마·62종목을 대상으로 기업 간 공급망·지배 관계, 매출·영업이익·CAPEX를 묶어 투자 아이디어를 자동으로 뽑는 프로그램입니다. 실행할 때마다 대시보드(HTML)·엑셀·스냅샷을 새로 만들고 직전 실행과 비교합니다.

## 0. 가장 쉬운 방법: 더블클릭 (Windows)
1. 파이썬 설치 (https://www.python.org/downloads/, 설치 시 "Add python.exe to PATH" 체크)
2. 폴더 안의 **run_monitor.bat** 더블클릭
   - 처음 한 번: 패키지 자동 설치 → DART 인증키 입력(dart_key.txt에 저장, 다음부터 자동 사용)
   - 이후: DART·시가총액 갱신 → 분석 → 대시보드 자동 열림
   - 키 없이 엔터만 누르면 저장된 데이터로만 분석
3. 매주 자동 실행을 원하면 **register_weekly.bat** 더블클릭 (매주 월 08:00)

dart_key.txt는 본인 인증키가 들어 있으니 다른 사람에게 폴더를 넘길 때는 지우세요.

## 1. 설치 (수동 실행 시)
```
pip install -r requirements.txt
```
OpenDART(https://opendart.fss.or.kr) 회원가입 → 인증키 신청(무료, 즉시 발급).

## 2. 실행
```
# Windows
set DART_API_KEY=발급받은키
python run.py --dart --mcap

# macOS / Linux
export DART_API_KEY=발급받은키
python run.py --dart --mcap
```
- `--dart`: 최근 3개년(올해 포함) 매출·영업이익·CAPEX를 DART에서 받아 `data/financials_dart.csv`에 저장. 연간보고서가 없는 해는 최신 분기 누적치를 연환산(출처에 `3Q_annualized` 등 표시)
- `--mcap`: pykrx로 시가총액을 받아 P/S, CAPEX/시총 계산
- 옵션 없이 `python run.py`: 저장된 데이터로 분석만 다시 실행

결과물
- `output/dashboard.html` 브라우저로 여는 대시보드 (연결 네트워크, 아이디어, 테마 막대, 순위표, 변화)
- `output/monitor_YYYY-MM-DD.xlsx` 종목·아이디어·테마·연결·점수변동 시트
- `history/snapshot_YYYY-MM-DD.json` 비교용 스냅샷

## 3. 정기 갱신 (권장: 분기 실적 공시 후 + 매주 1회)
Windows 작업 스케줄러 → 기본 작업 만들기 → 매주 → 프로그램 `python`, 인수 `run.py --dart --mcap`, 시작 위치 = 이 폴더.
(DART_API_KEY는 시스템 환경변수로 등록)

## 4. 데이터 파일 (모두 엑셀로 열어 수정 가능)
| 파일 | 내용 |
|---|---|
| data/universe.csv | 종목·테마·미국 대응 티커. 종목 추가/삭제는 여기서 |
| data/links.csv | 연결. relation=공급/지배/금융/연관, driver=capex(고객의 설비투자에 연동)·revenue(고객 매출에 연동), weight 0~1 |
| data/external_nodes.csv | 해외·비상장 수요처(빅테크, 미국 유틸리티, 해운사 등)와 2027 성장 가정 |
| data/themes.csv | 테마 전망 점수(1~5), 2027 동력·위험·확인 신호 |
| data/financials_seed.csv | 초기 추정치(검증 전). DART 갱신 시 자동으로 덮어씀 |
| data/financials_manual.csv | 컨센서스(2026E·2027E 등) 직접 입력. 가장 우선 적용 |

우선순위: manual > DART > seed. 단위는 억원.

## 5. 분석 로직
- **고객 수요 신호**: 각 종목이 공급하는 고객의 성장률 가중평균. 장비·전력기기처럼 고객의 설비투자에 연동되는 연결은 고객 CAPEX 증가율, 부품·소비재는 고객 매출 증가율, 해외 수요처는 가정치 사용. 지주사는 자회사 신호를 승계
- **연결 중심성**: 가중 PageRank(무방향). 여러 테마를 잇는 길목 기업 탐지
- **종합점수**: 테마 전망 25% + 수요 신호 25% + 매출 성장 20% + 이익률 변화 15% + 중심성 15% (백분위)
- **아이디어 규칙**
  - 고객 투자 선행 수혜: 수요 신호가 자사 매출 성장보다 10%p 이상 높음 (반영 시차)
  - 투자 회수기: CAPEX -10% 이상 축소 + 매출 증가 (FCF 개선)
  - 실적 모멘텀: 매출 +20% 이상 + 이익률 +2%p 이상
  - 허브·병목: 중심성 상위 15% + 다른 테마와 직접 연결
  - 과잉 투자 경고: CAPEX/매출이 테마 중앙값의 1.5배 초과 + 매출 성장 5% 미만
  - 수요처 역풍: 수요 신호 -2% 미만
  임계값은 analyze.py의 '투자 아이디어 규칙'에서 조정

## 6. 주의
- 초기 재무 수치(financials_seed.csv)는 검증 전 대략치입니다. 한화에어로스페이스 2025년은 한화오션 연결 편입 효과가 섞여 있습니다. 반드시 `--dart`로 한 번 갱신하세요.
- 은행 4종목은 매출·CAPEX 지표를 쓰지 않고 연결(조선 RG 등)만 반영합니다.
- 연결 관계는 공개 정보 기반 판단이며 confidence 열(high/medium/low)로 확신도를 표시했습니다.
- 투자 판단의 참고 자료이며 매수·매도 권유가 아닙니다.

## 7. CapEx 레이더 (capex/ 폴더, 한·미 108종목)
빅테크·반도체 CapEx가 공급사 매출로 이어지는 구조를 SEC(미국)·DART(한국) 공시로 추적합니다. 같은 워크플로가 매주 함께 실행해 사이트의 `/capex/`에 게시합니다.
- 필요한 Secrets: `DART_API_KEY`(공용), `SEC_USER_AGENT`(이름과 이메일, 권장), `ECOS_API_KEY`(선택)
- 가이던스·컨센서스는 `capex/config/estimates.yaml`, 연결은 `capex/config/links.yaml`에서 고칩니다. 수정해 push하면 사이트가 다시 만들어집니다.
- 로컬 실행: `capex/setup_and_run.bat` 더블클릭. 자세한 내용은 `capex/README.md`
