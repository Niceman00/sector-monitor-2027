"""미국 SEC EDGAR XBRL(companyfacts)에서 매출과 CapEx를 가져옵니다. API 키는 필요 없고,
SEC 규정상 User-Agent에 이름과 이메일을 넣어야 합니다 (.env의 SEC_USER_AGENT)."""
from __future__ import annotations

from ..periods import to_annual, to_quarters

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

# 회사마다 쓰는 태그가 달라 후보를 순서대로 봅니다. 가장 최근 기간까지 있는 태그를 고릅니다.
TAGS = {
    "revenue": [
        ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
        ("us-gaap", "Revenues"),
        ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
        ("us-gaap", "SalesRevenueNet"),
        ("ifrs-full", "Revenue"),
        ("ifrs-full", "RevenueFromContractsWithCustomers"),
    ],
    "capex": [
        ("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
        ("us-gaap", "PaymentsToAcquireProductiveAssets"),
        ("us-gaap", "PaymentsForCapitalImprovements"),
        ("ifrs-full", "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities"),
        ("ifrs-full", "PurchaseOfPropertyPlantAndEquipment"),
    ],
}
ANNUAL_FORMS = {"10-K", "10-K/A", "20-F", "20-F/A", "40-F", "40-F/A", "10-KT"}


def cik_map(http) -> dict[str, int]:
    data = http.get(TICKERS_URL)
    return {v["ticker"].upper(): int(v["cik_str"]) for v in data.values()}


def _series(facts: dict, ns: str, tag: str):
    node = facts.get("facts", {}).get(ns, {}).get(tag)
    if not node:
        return None
    units = node.get("units", {})
    # 통화 단위만 (USD, TWD, EUR ...). 'USD/shares' 같은 단위는 제외
    cands = [(u, v) for u, v in units.items() if "/" not in u and len(u) == 3]
    if not cands:
        return None
    unit, entries = max(cands, key=lambda uv: len(uv[1]))
    flows = [e for e in entries if e.get("start")]
    if not flows:
        return None
    return unit, flows


def extract(facts: dict) -> dict:
    """companyfacts JSON에서 {metric: {currency, tag, quarters, annual}}을 만듭니다."""
    out = {}
    for metric, tags in TAGS.items():
        best = None
        for ns, tag in tags:
            s = _series(facts, ns, tag)
            if not s:
                continue
            unit, flows = s
            latest = max(e["end"] for e in flows)
            if best is None or latest > best[0]:
                best = (latest, ns, tag, unit, flows)
        if best:
            _, ns, tag, unit, flows = best
            annual_src = [e for e in flows if e.get("form", "10-K") in ANNUAL_FORMS or e.get("fp") == "FY"]
            out[metric] = {
                "currency": unit,
                "tag": f"{ns}:{tag}",
                "quarters": to_quarters(flows),
                "annual": to_annual(annual_src or flows),
            }
    return out


def fetch_company(http, cik: int) -> dict:
    facts = http.get(FACTS_URL.format(cik=cik))
    res = extract(facts)
    res["_entity"] = facts.get("entityName")
    return res
