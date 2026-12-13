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
