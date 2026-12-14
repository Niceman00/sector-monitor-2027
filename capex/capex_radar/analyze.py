"""수집된 데이터를 한 번에 분석해 보고서용 결과(payload)를 만듭니다."""
from __future__ import annotations

from . import leadtime
from .config import Config
from .graph import upstream
from .ideas import diff, discover, evaluate, macro_state
from .metrics import company_metrics
from .store import Store, now


def macro_rows(cfg: Config, store: Store) -> list[dict]:
    out = []
    for m in cfg.macro:
        if m["source"] == "manual":
            v, dt, src = m.get("value"), str(m.get("asof", "")), "수동 입력"
        else:
            got = store.macro_latest(m["key"])
            v, dt, src = (got["value"], got["date"], got["source"]) if got else (None, "", m["source"].upper())
        out.append({"key": m["key"], "name": m["name"], "unit": m.get("unit", ""), "value": v, "date": dt, "source": src,
                    "warn": m.get("warn"), "good": m.get("good"), "why": m.get("why", ""), "state": macro_state(m, v)})
    return out


def _sum(rows, ids, key):
    vals = [rows[i][key] for i in ids if i in rows and rows[i][key] is not None]
    return (sum(vals), len(vals)) if vals else (None, 0)


def analyze(cfg: Config, store: Store, fetch_summary: dict | None = None) -> dict:
    metrics = company_metrics(cfg, store)
    up = upstream(cfg, metrics)
    rows = {cid: {**metrics[cid], **up[cid]} for cid in metrics}
    macro = macro_rows(cfg, store)
    macro_map = {m["key"]: m for m in macro}
    ideas = evaluate(cfg, rows, macro_map)
    hyper = [i for i in cfg.groups.get("hyperscalers", []) if cfg.estimates.get(i, {}).get("basis") != "fiscal"]
    h26, n26 = _sum(rows, hyper, "capex_2026")
    h27, n27 = _sum(rows, hyper, "capex_2027e")
    chip_ttm, chip_n = _sum(rows, cfg.groups.get("memory_foundry", []), "capex_ttm")
    kpi = {
        "hyper_capex26": h26, "hyper_capex27e": h27, "hyper_n": min(n26, n27),
        "hyper_growth": (h27 / h26 - 1) if (h26 and h27 and n26 == n27) else None,
        "chip_capex_ttm": chip_ttm, "chip_n": chip_n,
        "macro_warn": sum(1 for m in macro if m["state"] == "경고"), "macro_n": len(macro),
        "with_actuals": sum(1 for r in rows.values() if r["status"] in ("실적", "실적+전망")),
        "n_companies": len(rows),
    }
    payload = {
        "run_at": now(), "kpi": kpi,
        "companies": sorted(rows.values(), key=lambda r: (r["layer"] or 9, r["market"], r["name"])),
        "links": cfg.links, "ideas": ideas, "macro": macro, "discover": discover(rows),
        "fetch": fetch_summary or {},
        "leadtime": leadtime.build(cfg.leadtime, set(cfg.by_id), {c["id"]: c["name"] for c in cfg.companies}),
    }
    payload["changes"] = diff(store.last_snapshot(), payload)
    return payload
