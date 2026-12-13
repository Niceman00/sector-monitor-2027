"""종목별 지표: 실제 실적(공시)과 회사 가이던스(estimates.yaml)를 합쳐 달러 기준으로 정리합니다."""
from __future__ import annotations

from .config import Config
from .periods import quarter_yoy, ttm, yoy
from .store import Store

B = 1e9


def fx_rate(cfg: Config, store: Store, ccy: str) -> tuple[float, str]:
    """통화 1달러당 환율과 그 출처. USD는 1."""
    if ccy == "USD":
        return 1.0, "USD"
    got = store.fx_latest(ccy)
    if got:
        return got["per_usd"], f"{ccy} {got['per_usd']:,.2f}/USD ({got['date']})"
    fb = (cfg.fx.get(ccy) or {}).get("fallback")
    if fb:
        return float(fb), f"{ccy} {fb:,}/USD (기본값)"
    raise ValueError(f"{ccy} 환율이 없습니다. macro.yaml fx에 추가하세요.")


def _metric(cfg, store, cid, metric):
    s = store.get_series(cid, metric)
    if not s:
        return None
    rate, fx_note = fx_rate(cfg, store, s["currency"])
    q, a = s["quarters"], s["annual"]
    cur, prev = ttm(q, a), ttm(q, a, offset=4)
    last_q = q[-1] if q else None
    return {
        "ttm": cur["val"] / rate / B if cur else None,
        "ttm_end": cur["end"] if cur else None,
        "ttm_basis": cur["basis"] if cur else None,
        "ttm_yoy": yoy(cur, prev),
        "q": last_q["val"] / rate / B if last_q else None,
        "q_end": last_q["end"] if last_q else None,
        "q_yoy": quarter_yoy(q),
        "quarters": [{"end": x["end"], "usd_b": round(x["val"] / rate / B, 3)} for x in q[-8:]],
        "currency": s["currency"], "fx": fx_note, "tag": s["tag"], "source": s["source"], "fetched_at": s["fetched_at"],
    }


def company_metrics(cfg: Config, store: Store) -> dict[str, dict]:
    out = {}
    for c in cfg.companies:
        cid = c["id"]
        rev = _metric(cfg, store, cid, "revenue")
        cap = _metric(cfg, store, cid, "capex")
        est = cfg.estimates.get(cid, {})
        c26, c27 = est.get("capex_2026"), est.get("capex_2027e")
        guide = None
        if c26 and c27 and est.get("basis") != "fiscal":
            guide = c27 / c26 - 1
        # 지출처로서의 'CapEx 모멘텀': 가이던스가 있으면 가이던스, 없으면 실제 TTM 증가율
        if guide is not None:
            driver, driver_basis = guide, "가이던스·컨센서스 2027E/2026"
        elif cap and cap["ttm_yoy"] is not None:
            driver, driver_basis = cap["ttm_yoy"], f"실제 CapEx {cap['ttm_basis']} 전년비"
        else:
            driver, driver_basis = None, None
        has_actual = bool(rev or cap)
        out[cid] = {
            "id": cid, "name": c["name"], "market": c["market"], "theme": c["theme"], "layer": c["layer"],
            "ticker": c.get("ticker") or c.get("stock_code") or "—", "note": c.get("note", ""),
            "rev_ttm": rev and rev["ttm"], "rev_ttm_yoy": rev and rev["ttm_yoy"], "rev_ttm_end": rev and rev["ttm_end"],
            "rev_ttm_basis": rev and rev["ttm_basis"],
            "rev_q": rev and rev["q"], "rev_q_end": rev and rev["q_end"], "rev_q_yoy": rev and rev["q_yoy"],
            "rev_quarters": rev["quarters"] if rev else [],
            "capex_ttm": cap and cap["ttm"], "capex_ttm_yoy": cap and cap["ttm_yoy"], "capex_ttm_end": cap and cap["ttm_end"],
            "capex_quarters": cap["quarters"] if cap else [],
            "capex_intensity": (cap["ttm"] / rev["ttm"]) if (cap and rev and cap["ttm"] and rev["ttm"]) else None,
            "capex_2026": c26, "capex_2027e": c27, "capex_guide_growth": guide,
            "guide_note": est.get("note", ""), "guide_source": est.get("source", ""), "guide_as_of": est.get("as_of", ""),
            "driver_growth": driver, "driver_basis": driver_basis,
            "fx": (rev or cap or {}).get("fx"), "data_source": (rev or cap or {}).get("source"), "tag_rev": rev and rev["tag"], "tag_capex": cap and cap["tag"],
            "status": "실적+전망" if has_actual and guide is not None else "실적" if has_actual else "전망만" if (c26 or c27) else "데이터 없음",
        }
    return out
