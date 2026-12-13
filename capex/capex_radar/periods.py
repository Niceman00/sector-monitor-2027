"""공시 원자료(기간별 값)를 분기·연간 시계열과 TTM으로 정리합니다.

공시마다 기간 표기가 다릅니다.
- 손익계산서 매출은 분기 10-Q에 3개월 값이 있습니다.
- 현금흐름표 CapEx는 10-Q·분기보고서에 '연초부터 누적'으로만 나옵니다.
그래서 누적값끼리 빼서 분기값을 만들고, 4분기는 연간에서 9개월 누적을 뺍니다.
"""
from __future__ import annotations

from datetime import date, timedelta


def d(s: str | date) -> date:
    return s if isinstance(s, date) else date.fromisoformat(str(s)[:10])


def days(start, end) -> int:
    return (d(end) - d(start)).days + 1


def dedupe(entries: list[dict]) -> list[dict]:
    """같은 (start, end) 기간이 여러 공시에 반복되면 가장 늦게 제출된 값을 씁니다."""
    best: dict[tuple, dict] = {}
    for e in entries:
        if not e.get("start") or not e.get("end") or e.get("val") is None:
            continue
        k = (str(e["start"])[:10], str(e["end"])[:10])
        if k not in best or str(e.get("filed", "")) >= str(best[k].get("filed", "")):
            best[k] = {"start": k[0], "end": k[1], "val": float(e["val"]), "filed": e.get("filed", "")}
    return list(best.values())


def to_quarters(entries: list[dict]) -> list[dict]:
    """3개월 값은 그대로, 누적값은 차분해서 분기 시계열을 만듭니다."""
    es = dedupe(entries)
    quarters = {e["end"]: e for e in es if 80 <= days(e["start"], e["end"]) <= 100}
    by_start: dict[str, list[dict]] = {}
    for e in es:
        by_start.setdefault(e["start"], []).append(e)
    for start, group in by_start.items():
        group.sort(key=lambda e: e["end"])
        for i in range(1, len(group)):
            prev, cur = group[i - 1], group[i]
            q_start = d(prev["end"]) + timedelta(days=1)
            if 80 <= days(q_start, cur["end"]) <= 100 and cur["end"] not in quarters:
                quarters[cur["end"]] = {"start": q_start.isoformat(), "end": cur["end"], "val": cur["val"] - prev["val"], "derived": True}
    return sorted(quarters.values(), key=lambda e: e["end"])


def to_annual(entries: list[dict]) -> list[dict]:
    return sorted((e for e in dedupe(entries) if 330 <= days(e["start"], e["end"]) <= 380), key=lambda e: e["end"])


def _contiguous(qs: list[dict]) -> bool:
    for a, b in zip(qs, qs[1:]):
        gap = (d(b["start"]) - d(a["end"])).days
        if not 0 <= gap <= 12:
            return False
    return True


def ttm(quarters: list[dict], annual: list[dict], offset: int = 0) -> dict | None:
    """최근 4개 분기 합계(TTM). offset=4이면 1년 전 TTM. 분기가 부족하면 연간값으로 대신합니다."""
    if len(quarters) >= 4 + offset:
        qs = quarters[len(quarters) - 4 - offset: len(quarters) - offset]
        if _contiguous(qs):
            return {"end": qs[-1]["end"], "val": sum(q["val"] for q in qs), "basis": "TTM"}
    idx = len(annual) - 1 - (1 if offset else 0)
    if idx >= 0:
        a = annual[idx]
        # 분기 TTM과 섞이지 않도록 '연간' 기준임을 표시
        return {"end": a["end"], "val": a["val"], "basis": "FY"}
    return None


def yoy(cur: dict | None, prev: dict | None) -> float | None:
    if not cur or not prev or not prev["val"]:
        return None
    if cur["basis"] != prev["basis"]:
        return None
    # 1년 전 값이 맞는지 기간 차이로 확인 (330~400일)
    gap = (d(cur["end"]) - d(prev["end"])).days
    if not 330 <= gap <= 400:
        return None
    return cur["val"] / prev["val"] - 1


def quarter_yoy(quarters: list[dict]) -> float | None:
    if len(quarters) < 5:
        return None
    last = quarters[-1]
    for q in reversed(quarters[:-1]):
        gap = (d(last["end"]) - d(q["end"])).days
        if 350 <= gap <= 380 and q["val"]:
            return last["val"] / q["val"] - 1
    return None
