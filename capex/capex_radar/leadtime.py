"""AI 서버 부품 리드타임(config/leadtime.yaml)을 읽어 최신값, 직전 대비 변화, 이력을 만듭니다."""
from __future__ import annotations

from .config import norm_id

# 심한 순서. 같은 상태끼리는 파일에 적은 순서를 지킵니다.
STATUS_ORDER = ["매우 부족", "부족", "악화", "완화 중", "균형"]
STATUS_TONE = {"매우 부족": "bad", "부족": "bad", "악화": "warn", "균형": "good", "완화 중": "up"}


def _range(v):
    """50 또는 [48, 56]을 (낮은값, 높은값)으로 바꿉니다."""
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        lo, hi = float(v[0]), float(v[-1])
    else:
        lo = hi = float(v)
    return lo, hi


def _label(r):
    if r is None:
        return "—"
    lo, hi = r
    f = lambda x: f"{x:g}"
    return f"{f(lo)}주" if lo == hi else f"{f(lo)}~{f(hi)}주"


def _mid(r):
    return None if r is None else (r[0] + r[1]) / 2


def build(snapshots: list[dict], known_ids: set[str], names: dict[str, str]) -> dict:
    snaps = sorted((s for s in snapshots or [] if s.get("date")), key=lambda s: str(s["date"]), reverse=True)
    if not snaps:
        return {}
    warnings = []
    latest, prev = snaps[0], (snaps[1] if len(snaps) > 1 else None)
    prev_map = {i["item"]: i for i in (prev or {}).get("items", [])}
    items = []
    for n, it in enumerate(latest.get("items", [])):
        lead, bal = _range(it.get("lead")), _range(it.get("balanced"))
        p = prev_map.get(it["item"])
        plead = _range(p.get("lead")) if p else None
        rel = []
        for r in it.get("related") or []:
            r = norm_id(r)
            if r in known_ids:
                rel.append({"id": r, "name": names.get(r, r)})
            else:
                warnings.append(f"leadtime.yaml {it['item']}: 알 수 없는 종목 {r}")
        history = []
        for s in reversed(snaps):
            for h in s.get("items", []):
                if h["item"] == it["item"]:
                    history.append({"date": str(s["date"]), "lead": _mid(_range(h.get("lead"))), "status": h.get("status")})
        items.append({
            "item": it["item"], "status": it.get("status", ""), "tone": STATUS_TONE.get(it.get("status"), "muted"),
            "lead": lead, "lead_label": _label(lead), "balanced": bal, "balanced_label": _label(bal),
            "ratio": (_mid(lead) / _mid(bal)) if lead and bal and _mid(bal) else None,
            "note": it.get("note", ""), "related": rel,
            "prev_status": p.get("status") if p else None,
            "lead_change": (_mid(lead) - _mid(plead)) if (lead and plead) else None,
            "history": history, "_order": n,
        })
    rank = {s: i for i, s in enumerate(STATUS_ORDER)}
    items.sort(key=lambda x: (rank.get(x["status"], len(rank)), x["_order"]))
    for x in items:
        x.pop("_order")
    return {
        "date": str(latest["date"]), "source": latest.get("source", ""), "title": latest.get("title", ""),
        "prev_date": str(prev["date"]) if prev else None, "n_snapshots": len(snaps),
        "items": items, "warnings": warnings,
    }
