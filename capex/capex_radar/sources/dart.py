"""금융감독원 OpenDART에서 한국 상장사의 매출액과 유형자산 취득(CapEx)을 가져옵니다.
API 키는 https://opendart.fss.or.kr 에서 무료로 발급받아 .env의 DART_API_KEY에 넣습니다."""
from __future__ import annotations

import io
import xml.etree.ElementTree as ET
import zipfile
from datetime import date

from ..periods import to_annual, to_quarters

CORP_URL = "https://opendart.fss.or.kr/api/corpCode.xml"
FS_URL = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"

# 보고서 코드: 1분기, 반기, 3분기, 사업보고서
REPORTS = [("11013", 3), ("11012", 6), ("11014", 9), ("11011", 12)]

REV_IDS = {"ifrs-full_Revenue", "ifrs_Revenue", "ifrs-full_RevenueFromContractsWithCustomers"}
REV_NAMES = ("매출액", "영업수익", "수익(매출액)", "매출")
CAPEX_IDS = {"ifrs-full_PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "ifrs_PurchaseOfPropertyPlantAndEquipment"}
CAPEX_NAMES = ("유형자산의 취득", "유형자산의취득", "유형자산 취득", "유형자산의 증가")


def corp_codes(http, key: str) -> dict[str, str]:
    raw = http.get(CORP_URL, params={"crtfc_key": key}, kind="zip", use_cache=True)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xml = z.read(z.namelist()[0])
    out = {}
    for el in ET.fromstring(xml).iter("list"):
        sc = (el.findtext("stock_code") or "").strip()
        if sc:
            out[sc] = el.findtext("corp_code").strip()
    return out


def _num(s) -> float | None:
    if s in (None, "", "-"):
        return None
    s = str(s).replace(",", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        v = float(s)
    except ValueError:
        return None
    return -v if neg else v


def _pick(rows: list[dict], ids: set, names: tuple, sj: tuple) -> dict | None:
    cand = [r for r in rows if r.get("sj_div") in sj]
    for r in cand:
        if r.get("account_id") in ids:
            return r
    for name in names:
        for r in cand:
            if (r.get("account_nm") or "").replace(" ", "") == name.replace(" ", ""):
                return r
    for name in names:
        for r in cand:
            if name in (r.get("account_nm") or ""):
                return r
    return None


def _report(http, key: str, corp: str, year: int, code: str, pref: list | None = None) -> list[dict]:
    """pref: 이 회사에서 앞서 성공한 재무제표 구분(연결/별도)을 기억해 헛 호출을 줄입니다."""
    order = (pref[0],) if pref else ("CFS", "OFS")  # 연결 우선, 없으면 별도
    for fs in order:
        try:
            res = http.get(FS_URL, params={"crtfc_key": key, "corp_code": corp, "bsns_year": str(year), "reprt_code": code, "fs_div": fs})
        except FileNotFoundError:
            continue
        status = res.get("status")
        if status == "000":
            if pref is not None and not pref:
                pref.append(fs)
            return res.get("list", [])
        if status in ("010", "011", "012", "020", "901"):
            raise RuntimeError(f"DART 오류 {status}: {res.get('message')}")
    return []


def entries_from_reports(reports: dict[tuple[int, int], list[dict]]) -> dict:
    """{(연도, 개월수): 행 목록} → 기간별 원자료. 누적값(연초부터)으로 통일해 periods 모듈이 분기로 나눕니다."""
    rev, capex = [], []
    for (year, months), rows in reports.items():
        start = date(year, 1, 1).isoformat()
        end = {3: f"{year}-03-31", 6: f"{year}-06-30", 9: f"{year}-09-30", 12: f"{year}-12-31"}[months]
        r = _pick(rows, REV_IDS, REV_NAMES, ("IS", "CIS"))
        if r:
            # 분기 보고서 손익은 thstrm_amount가 3개월, thstrm_add_amount가 누적
            cum = _num(r.get("thstrm_add_amount")) if months in (6, 9) else None
            val = cum if cum is not None else _num(r.get("thstrm_amount"))
            if months in (6, 9) and cum is None and val is not None:
                q_start = date(year, months - 2, 1).isoformat()
                rev.append({"start": q_start, "end": end, "val": val})
            elif val is not None:
                rev.append({"start": start, "end": end, "val": val})
        c = _pick(rows, CAPEX_IDS, CAPEX_NAMES, ("CF",))
        if c:
            val = _num(c.get("thstrm_amount"))  # 현금흐름표는 누적
            if val is not None:
                capex.append({"start": start, "end": end, "val": abs(val)})
    out = {}
    for metric, entries in (("revenue", rev), ("capex", capex)):
        if entries:
            out[metric] = {"currency": "KRW", "tag": "dart", "quarters": to_quarters(entries), "annual": to_annual(entries)}
    return out


def fetch_company(http, key: str, corp: str, years: list[int], done_years: set[int] | None = None) -> dict:
    """done_years: 이미 네 분기가 모두 저장된 연도. 확정된 과거 보고서는 다시 받지 않습니다.
    누적값을 분기로 나누려면 같은 해의 보고서가 모두 필요하므로 연도 단위로 건너뜁니다."""
    reports = {}
    pref: list = []
    # 최신 연도부터 받아 연결/별도 구분을 빨리 정함
    for y in sorted(years, reverse=True):
        if done_years and y in done_years:
            continue
        for code, months in REPORTS:
            if date(y, months, 28) > date.today():
                continue
            rows = _report(http, key, corp, y, code, pref)
            if rows:
                reports[(y, months)] = rows
    return entries_from_reports(reports)
