"""공급망 연결 분석.

물려받는 CapEx 증가율(upstream_growth)
    한 회사로 돈을 보내는 지출처(최대 3단계 위)의 CapEx 증가율을 가중 평균합니다.
    가중치 = 연결 강도(w/3) × 단계 감쇠(한 단계 멀어질 때마다 0.5).
    지출처의 증가율은 가이던스(2027E/2026)가 있으면 그것을, 없으면 실제 CapEx 전년비를 씁니다.

반영 격차(lag_gap) = upstream_growth − 자기 매출 TTM 증가율
    + 이면 돈을 쓰는 쪽은 빠르게 늘리는데 이 회사 매출에는 아직 덜 들어온 상태(후행 수혜 후보).
    − 이면 매출이 지출처보다 앞서 달리는 상태(기대 선반영·정상화 점검 대상).
"""
from __future__ import annotations

from .config import Config


def adjacency(cfg: Config):
    inc, out = {}, {}
    for l in cfg.links:
        inc.setdefault(l["dst"], []).append(l)
        out.setdefault(l["src"], []).append(l)
    return inc, out


def upstream(cfg: Config, metrics: dict[str, dict], max_hops: int = 3) -> dict[str, dict]:
    inc, out = adjacency(cfg)
    res = {}
    for cid in metrics:
        best: dict[str, float] = {}
        frontier = [(cid, 1.0)]
        for hop in range(max_hops):
            nxt = []
            for node, wt in frontier:
                for l in inc.get(node, []):
                    if l["src"] == cid:
                        continue
                    w = wt * (l["w"] / 3) * (1 if hop == 0 else 0.5)
                    if best.get(l["src"], 0) < w:
                        best[l["src"]] = w
                        nxt.append((l["src"], w))
            frontier = nxt
        contrib = []
        for src, w in best.items():
            g = metrics[src]["driver_growth"]
            if g is not None:
                contrib.append((src, w, g))
        ws = sum(w for _, w, _ in contrib)
        ug = sum(w * g for _, w, g in contrib) / ws if ws else None
        own = metrics[cid]["rev_ttm_yoy"]
        top = sorted(contrib, key=lambda x: -x[1])[:4]
        res[cid] = {
            "upstream_growth": ug,
            "n_drivers": len(contrib),
            "drivers": [{"id": s, "weight": round(w, 3), "growth": g} for s, w, g in top],
            "lag_gap": (ug - own) if (ug is not None and own is not None) else None,
            "n_in": len(inc.get(cid, [])), "n_out": len(out.get(cid, [])),
        }
    return res
