"""투자 아이디어 판정, 자동 발굴, 지난 실행 대비 변화 감지."""
from __future__ import annotations

import operator

from .config import Config

OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt, "==": operator.eq}


def macro_state(m: dict, value: float | None) -> str:
    if value is None:
        return "데이터 없음"
    w, g, dirn = m.get("warn"), m.get("good"), m.get("dir", "info")
    if dirn == "low_good":
        if w is not None and value >= w:
            return "경고"
        if g is not None and value <= g:
            return "우호"
        return "중립"
    if dirn == "high_good":
        if w is not None and value < w:
            return "경고"
        if g is not None and value >= g:
            return "우호"
        return "중립"
    return "참고"


def _value(cfg: Config, rule: dict, rows: dict, macro: dict):
    if "macro" in rule:
        return macro.get(rule["macro"], {}).get("value")
    ids = cfg.resolve(str(rule["of"]))
    vals = [rows[i].get(rule["metric"]) for i in ids if i in rows]
    vals = [v for v in vals if v is not None]
    return sum(vals) / len(vals) if vals else None


def evaluate(cfg: Config, rows: dict, macro: dict) -> list[dict]:
    """rows: 종목 id → 지표(metrics + graph 결과 병합)."""
    out = []
    for idea in cfg.ideas:
        checks = {"confirm": [], "warn": []}
        for kind in ("confirm", "warn"):
            for r in idea[kind]:
                if "manual" in r:
                    checks[kind].append({"label": r["manual"], "state": "수동 확인", "value": None})
                    continue
                v = _value(cfg, r, rows, macro)
                hit = None if v is None else OPS[r["op"]](v, r["value"])
                checks[kind].append({"label": r.get("label", ""), "state": "데이터 없음" if hit is None else ("충족" if hit else "미충족"),
                                     "value": v, "fmt": "raw" if "macro" in r else "pct"})
        auto_c = [c for c in checks["confirm"] if c["state"] != "수동 확인"]  # 데이터 없음도 '미충족'으로 봄
        if any(c["state"] == "충족" for c in checks["warn"]):
            status = "경고"
        elif auto_c and all(c["state"] == "충족" for c in auto_c):
            status = "강화"
        else:
            status = "관찰"
        ug = [rows[m]["upstream_growth"] for m in idea["members"] if m in rows and rows[m]["upstream_growth"] is not None]
        out.append({**{k: idea.get(k) for k in ("id", "title", "when", "thesis", "members")}, "status": status, "checks": checks,
                    "avg_upstream_growth": sum(ug) / len(ug) if ug else None, "detail": idea.get("detail")})
    return out


def discover(rows: dict, min_gap: float = 0.10, top: int = 10) -> dict[str, list[dict]]:
    """연결 구조에서 자동으로 후보를 뽑습니다."""
    sup = [r for r in rows.values() if r["layer"] >= 2 and r["n_drivers"] >= 1]
    lagging = sorted((r for r in sup if r["lag_gap"] is not None and r["lag_gap"] >= min_gap), key=lambda r: -r["lag_gap"])[:top]
    ahead = sorted((r for r in sup if r["lag_gap"] is not None and r["lag_gap"] <= -0.5), key=lambda r: r["lag_gap"])[:top]
    spend_cut = sorted((r for r in rows.values() if r["driver_growth"] is not None and r["driver_growth"] < 0 and r["n_out"] > 0),
                       key=lambda r: r["driver_growth"])[:top]
    no_data = [r for r in sup if r["lag_gap"] is None and r["upstream_growth"] is not None]
    pick = lambda r: {"id": r["id"], "name": r["name"], "market": r["market"], "upstream_growth": r["upstream_growth"],
                      "rev_ttm_yoy": r["rev_ttm_yoy"], "lag_gap": r["lag_gap"], "driver_growth": r["driver_growth"]}
    return {
        "lagging": [pick(r) for r in lagging],
        "ahead": [pick(r) for r in ahead],
        "spend_cut": [pick(r) for r in spend_cut],
        "need_data": [pick(r) for r in sorted(no_data, key=lambda r: -(r["upstream_growth"] or 0))[:top]],
    }


def diff(prev: dict | None, cur: dict, threshold: float = 0.05) -> list[str]:
    """지난 실행과 비교해 바뀐 점을 문장으로 돌려줍니다."""
    if not prev:
        return ["첫 실행입니다. 다음 실행부터 바뀐 점을 보여줍니다."]
    notes = []
    pr = {r["id"]: r for r in prev.get("companies", [])}
    for r in cur["companies"]:
        p = pr.get(r["id"])
        if not p:
            notes.append(f"{r['name']}: 새로 추가된 종목")
            continue
        if r.get("rev_q_end") and r.get("rev_q_end") != p.get("rev_q_end"):
            yo = r.get("rev_q_yoy")
            notes.append(f"{r['name']}: 새 분기 실적({r['rev_q_end']}) 반영, 분기 매출 ${r['rev_q']:.2f}B" + (f" (전년비 {yo:+.0%})" if yo is not None else ""))
        for k, label in (("capex_2026", "2026 CapEx"), ("capex_2027e", "2027E CapEx")):
            if r.get(k) != p.get(k) and r.get(k) is not None:
                notes.append(f"{r['name']}: {label} {p.get(k) or '—'} → {r[k]} ($B)")
        a, b = p.get("upstream_growth"), r.get("upstream_growth")
        if a is not None and b is not None and abs(b - a) >= threshold:
            notes.append(f"{r['name']}: 물려받는 CapEx 증가율 {a:+.0%} → {b:+.0%}")
    pi = {i["id"]: i for i in prev.get("ideas", [])}
    for i in cur["ideas"]:
        if i["id"] in pi and pi[i["id"]]["status"] != i["status"]:
            notes.append(f"아이디어 '{i['title']}': {pi[i['id']]['status']} → {i['status']}")
    pm = {m["key"]: m for m in prev.get("macro", [])}
    for m in cur["macro"]:
        if m["key"] in pm and pm[m["key"]]["state"] != m["state"]:
            notes.append(f"매크로 {m['name']}: {pm[m['key']]['state']} → {m['state']} ({m['value']})")
    pl = {x["id"] for x in prev.get("discover", {}).get("lagging", [])}
    for x in cur["discover"]["lagging"]:
        if x["id"] not in pl:
            notes.append(f"새 후행 수혜 후보: {x['name']} (격차 {x['lag_gap']:+.0%})")
    return notes or ["지난 실행 이후 바뀐 점이 없습니다."]
