"""연결 구조 분석과 투자 아이디어 생성."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path(__file__).parent / "data"

W = {"theme": 0.25, "demand": 0.25, "growth": 0.20, "margin": 0.15, "hub": 0.15}


def load(data_dir: Path = DATA):
    uni = pd.read_csv(data_dir / "universe.csv", dtype={"code": str}).fillna("")
    ext = pd.read_csv(data_dir / "external_nodes.csv")
    links = pd.read_csv(data_dir / "links.csv", dtype={"source": str, "target": str}).fillna("")
    themes = pd.read_csv(data_dir / "themes.csv")
    fin = pd.read_csv(data_dir / "financials_seed.csv", dtype={"code": str})
    # 우선순위: manual > dart > seed (같은 code·year는 뒤 파일이 덮어씀)
    for name in ("financials_dart.csv", "financials_manual.csv"):
        p = data_dir / name
        if p.exists():
            f2 = pd.read_csv(p, dtype={"code": str})
            if len(f2):
                fin = pd.concat([fin, f2]).drop_duplicates(["code", "year"], keep="last")
    mcap = None
    p = data_dir / "market_cap.csv"
    if p.exists():
        mcap = pd.read_csv(p, dtype={"code": str})
    return uni, ext, links, themes, fin.sort_values(["code", "year"]), mcap


def pagerank(nodes, edges, d=0.85, it=100):
    idx = {n: i for i, n in enumerate(nodes)}
    n = len(nodes)
    M = np.zeros((n, n))
    for s, t, w in edges:  # 무방향으로 취급: 공급·고객 양쪽 모두 영향
        if s in idx and t in idx:
            M[idx[t], idx[s]] += w
            M[idx[s], idx[t]] += w
    col = M.sum(0)
    col[col == 0] = 1
    M = M / col
    r = np.ones(n) / n
    for _ in range(it):
        r = (1 - d) / n + d * M @ r
    return dict(zip(nodes, r / r.max()))


def pct(s: pd.Series) -> pd.Series:
    return s.rank(pct=True) * 100


def analyze(data_dir: Path = DATA) -> dict:
    uni, ext, links, themes, fin, mcap = load(data_dir)
    names = dict(zip(uni.code, uni.name)) | dict(zip(ext.node_id, ext.name))
    theme_of = dict(zip(uni.code, uni.theme))

    # 1) 기업별 최근 2개년 지표
    rows = []
    for code, g in fin.groupby("code"):
        g = g.dropna(subset=["revenue"]).sort_values("year")
        if len(g) == 0:
            continue
        t = g.iloc[-1]
        p = g.iloc[-2] if len(g) > 1 else None
        r = {"code": code, "year": int(t.year), "revenue": t.revenue, "op_income": t.op_income,
             "capex": t.capex, "source": t.source}
        r["opm"] = t.op_income / t.revenue if t.revenue else np.nan
        r["capex_int"] = t.capex / t.revenue if t.revenue and pd.notna(t.capex) else np.nan
        if p is not None:
            r["rev_g"] = t.revenue / p.revenue - 1 if p.revenue else np.nan
            r["capex_g"] = t.capex / p.capex - 1 if p.capex and pd.notna(t.capex) else np.nan
            r["opm_chg"] = r["opm"] - (p.op_income / p.revenue if p.revenue else np.nan)
        rows.append(r)
    m = uni.merge(pd.DataFrame(rows), on="code", how="left")
    if mcap is not None:
        m = m.merge(mcap[["code", "market_cap"]], on="code", how="left")
        m["ps"] = m.market_cap / m.revenue
        m["capex_to_mcap"] = m.capex / m.market_cap
    met = m.set_index("code")

    # 2) 고객 수요 신호: 고객의 CAPEX(장비·설비형) 또는 매출(부품·소비형) 성장의 가중평균
    ext_g = dict(zip(ext.node_id, ext.growth_2027_assumption))

    def growth_of(node, driver):
        if node in ext_g:
            return ext_g[node], "가정"
        if node in met.index:
            v = met.at[node, "capex_g" if driver == "capex" else "rev_g"]
            if pd.notna(v):
                return float(v), "실적"
        return None, None

    sup = links[links.relation.isin(["공급", "금융"])]
    demand, demand_detail = {}, {}
    for code in uni.code:
        num = den = 0.0
        det = []
        for _, e in sup[sup.source == code].iterrows():
            g, kind = growth_of(e.target, e.driver or "revenue")
            if g is None:
                continue
            g = max(min(g, 1.0), -0.5)  # 극단값 완화
            num += e.weight * g
            den += e.weight
            det.append({"to": names.get(e.target, e.target), "product": e["product"],
                        "driver": "고객 CAPEX" if e.driver == "capex" else "고객 매출",
                        "growth": round(g, 3), "basis": kind})
        demand[code] = num / den if den else np.nan
        demand_detail[code] = det
    # 지주회사: 자체 공급 연결이 없으면 자회사 수요 신호의 평균을 사용
    gov = links[links.relation == "지배"]
    for code in uni.code:
        if np.isnan(demand.get(code, np.nan)):
            subs = [demand.get(t) for t in gov[gov.source == code].target if not np.isnan(demand.get(t, np.nan))]
            if subs:
                demand[code] = float(np.mean(subs))
                demand_detail[code] = [{"to": names.get(t, t), "product": "자회사 수요 신호 승계", "driver": "지배",
                                        "growth": round(demand[t], 3), "basis": "자회사"}
                                       for t in gov[gov.source == code].target if t in demand and not np.isnan(demand[t])]
    m["demand"] = m.code.map(demand)

    # 3) 네트워크 중심성
    nodes = list(uni.code) + list(ext.node_id)
    pr = pagerank(nodes, list(zip(links.source, links.target, links.weight.astype(float))))
    m["hub"] = m.code.map(pr)
    nb_themes = {}
    for code in uni.code:
        nb = set(links[links.source == code].target) | set(links[links.target == code].source)
        nb_themes[code] = len({theme_of[n] for n in nb if n in theme_of} - {theme_of[code]})
    m["cross_themes"] = m.code.map(nb_themes)

    # 4) 종합 점수 (백분위 가중합, 결측 항목은 가중치 재분배)
    ts = dict(zip(themes.theme, themes.outlook_score))
    m["theme_score"] = m.theme.map(ts)
    comp = pd.DataFrame({"theme": pct(m.theme_score), "demand": pct(m.demand),
                         "growth": pct(m.rev_g), "margin": pct(m.opm_chg), "hub": pct(m.hub)})
    wv = pd.Series(W)
    m["score"] = ((comp * wv).sum(1) / comp.notna().mul(wv).sum(1)).round(1)
    m["rank"] = m.score.rank(ascending=False, method="min").astype(int)
    for k in comp:
        m[f"p_{k}"] = comp[k].round(0)

    # 5) 투자 아이디어 규칙
    med_ci = m.groupby("theme").capex_int.transform("median")
    hub_cut = m.hub.quantile(0.85)
    ideas = []

    def add(r, kind, tone, text):
        ideas.append({"code": r.code, "name": r["name"], "theme": r.theme, "type": kind, "tone": tone,
                      "text": text, "score": r.score})

    for i, r in m.iterrows():
        if pd.notna(r.demand) and pd.notna(r.rev_g) and r.demand - r.rev_g > 0.10 and r.demand > 0.08:
            add(r, "고객 투자 선행 수혜", "pos",
                f"고객사 성장 신호 {r.demand:+.0%}가 자사 매출 성장 {r.rev_g:+.0%}를 앞섬. 수주·매출 반영 시차 점검")
        if pd.notna(r.capex_g) and pd.notna(r.rev_g) and r.capex_g < -0.1 and r.rev_g > 0:
            add(r, "투자 회수기(FCF 개선)", "pos",
                f"CAPEX {r.capex_g:+.0%} 축소 속 매출 {r.rev_g:+.0%}. 잉여현금·주주환원 여력 확대 가능")
        if pd.notna(r.rev_g) and pd.notna(r.opm_chg) and r.rev_g > 0.2 and r.opm_chg > 0.02:
            add(r, "실적 모멘텀", "pos",
                f"매출 {r.rev_g:+.0%}, 영업이익률 {r.opm_chg*100:+.1f}%p 개선")
        if r.hub >= hub_cut and r.cross_themes >= 1:
            add(r, "허브·병목 기업", "neu",
                f"연결 중심성 상위 15%, {int(r.cross_themes)}개 다른 테마와 직접 연결. 테마 간 수요 전이 길목")
        if pd.notna(r.capex_int) and pd.notna(r.rev_g) and r.capex_int > 1.5 * med_ci[i] and r.capex_int > 0.08 and r.rev_g < 0.05:
            add(r, "과잉 투자 경고", "neg",
                f"매출 대비 CAPEX {r.capex_int:.0%}(테마 중앙값 {med_ci[i]:.0%}의 1.5배 초과) 대비 매출 {r.rev_g:+.0%}")
        if pd.notna(r.demand) and r.demand < -0.02:
            add(r, "수요처 역풍", "neg", f"고객사 성장 신호 {r.demand:+.0%}. 수주 둔화 가능성 점검")

    # 6) 테마 집계와 테마 간 연결
    th = m.groupby("theme").agg(n=("code", "size"), revenue=("revenue", "sum"), capex=("capex", "sum"),
                                op_income=("op_income", "sum"), rev_g=("rev_g", "median"),
                                capex_g=("capex_g", "median"), demand=("demand", "median"),
                                score=("score", "mean")).reset_index()
    th = th.merge(themes, on="theme", how="left")
    flows = {}
    for _, e in links.iterrows():
        a, b = theme_of.get(e.source), theme_of.get(e.target)
        if a and b and a != b:
            flows[(a, b)] = flows.get((a, b), 0) + float(e.weight)
    flows = [{"from": a, "to": b, "weight": round(w, 2)} for (a, b), w in flows.items()]

    return {"companies": m, "ideas": pd.DataFrame(ideas), "themes": th, "flows": flows,
            "links": links, "external": ext, "demand_detail": demand_detail, "names": names}
