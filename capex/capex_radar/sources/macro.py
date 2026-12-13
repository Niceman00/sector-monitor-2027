"""매크로 지표와 환율: FRED(키 불필요 CSV)와 한국은행 ECOS(키 필요, 선택)."""
from __future__ import annotations

import csv
import io
from datetime import date, timedelta

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv"
ECOS_URL = "https://ecos.bok.or.kr/api/StatisticSearch/{key}/json/kr/1/100/{stat}/{cycle}/{start}/{end}/{item}"


def fred_latest(http, series: str) -> tuple[str, float] | None:
    raw = http.get(FRED_CSV, params={"id": series}, kind="csv")
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8"))))
    for r in reversed(rows[1:]):
        if len(r) >= 2 and r[1] not in ("", "."):
            try:
                return r[0], float(r[1])
            except ValueError:
                continue
    return None


def ecos_latest(http, key: str, stat: str, item: str, cycle: str = "D") -> tuple[str, float] | None:
    end = date.today()
    start = end - timedelta(days=40)
    fmt = "%Y%m%d" if cycle == "D" else "%Y%m"
    url = ECOS_URL.format(key=key, stat=stat, cycle=cycle, start=start.strftime(fmt), end=end.strftime(fmt), item=item)
    res = http.get(url)
    rows = res.get("StatisticSearch", {}).get("row", [])
    if not rows:
        return None
    last = rows[-1]
    t = last["TIME"]
    t = f"{t[:4]}-{t[4:6]}-{t[6:8]}" if len(t) == 8 else t
    return t, float(last["DATA_VALUE"])


# ---- 대체 출처: GitHub Actions 등 클라우드에서 FRED가 막힐 때 ----
TREASURY_CSV = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
                "{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")
TREASURY_COL = {"DGS2": "2 Yr", "DGS10": "10 Yr", "DGS30": "30 Yr"}
FX_URLS = ["https://api.frankfurter.app/latest", "https://api.frankfurter.dev/v1/latest"]


def parse_treasury(text: str, col: str) -> tuple[str, float] | None:
    rows = list(csv.reader(io.StringIO(text)))
    if not rows or col not in rows[0]:
        return None
    i = rows[0].index(col)
    best = None
    for r in rows[1:]:
        if len(r) <= i or not r[i]:
            continue
        m, d_, y = r[0].split("/")
        day = f"{y}-{int(m):02d}-{int(d_):02d}"
        if best is None or day > best[0]:
            best = (day, float(r[i]))
    return best


def treasury_latest(http, series: str) -> tuple[str, float] | None:
    col = TREASURY_COL.get(series)
    if not col:
        return None
    y = date.today().year
    for year in (y, y - 1):
        raw = http.get(TREASURY_CSV.format(y=year), kind="csv")
        got = parse_treasury(raw.decode("utf-8-sig"), col)
        if got:
            return got
    return None


def fx_usd_rates(http, ccys: list[str]) -> tuple[str, dict[str, float]] | None:
    """달러당 통화 환율 (ECB 기준, frankfurter)."""
    for url in FX_URLS:
        try:
            res = http.get(url, params={"from": "USD", "to": ",".join(ccys)})
            if res.get("rates"):
                return res["date"], res["rates"]
        except Exception:
            continue
    return None
