"""2027 섹터 모니터 실행기.

사용 예
  python run.py                     # 저장된 데이터로 분석·대시보드 갱신
  python run.py --dart              # DART에서 최근 3개년 매출·영업이익·CAPEX 갱신 후 분석
  python run.py --dart --mcap       # + pykrx로 시가총액 갱신(P/S, CAPEX/시총)
  python run.py --dart --years 2023 2024 2025 2026
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analyze import DATA, analyze

ROOT = Path(__file__).parent
OUT = ROOT / "output"
HIST = ROOT / "history"


def update_dart(years, refresh=False):
    from dart import fetch_financials
    uni = pd.read_csv(DATA / "universe.csv", dtype={"code": str})
    p = DATA / "financials_dart.csv"
    old = pd.read_csv(p, dtype={"code": str}) if p.exists() else pd.DataFrame(columns=["code", "year", "source"])
    # 연간 확정치(사업보고서)는 바뀌지 않으므로 다시 받지 않음 -> 정기 실행이 빨라짐
    have = set() if refresh else {(c, int(y)) for c, y, s in zip(old.code, old.year, old.source) if str(s).startswith("dart_annual")}
    print(f"DART 수집: {len(uni)}종목 x {years} (이미 있는 연간치 {len(have)}건 건너뜀)", flush=True)

    def save(new):
        df = pd.concat([old, new]).drop_duplicates(["code", "year"], keep="last")
        df.sort_values(["code", "year"]).to_csv(p, index=False)

    df = fetch_financials(list(uni.code), years, DATA / "cache", have=have, save=save)
    if len(df):
        save(df)
        print(f"저장: {p}")


def default_years(latest_quarter=False):
    t = dt.date.today()
    last = t.year - 1 if t.month >= 4 else t.year - 2  # 사업보고서는 3월 말 공시
    return [last - 1, last] + ([t.year] if latest_quarter else [])


def update_mcap():
    try:
        from pykrx import stock
    except ImportError:
        raise SystemExit("pykrx 미설치: pip install pykrx")
    uni = pd.read_csv(DATA / "universe.csv", dtype={"code": str})
    day = dt.date.today()
    for _ in range(10):  # 휴장일이면 하루씩 거슬러 올라감
        df = stock.get_market_cap(day.strftime("%Y%m%d"))
        if len(df) and df["시가총액"].sum() > 0:
            break
        day -= dt.timedelta(days=1)
    df = df.reset_index().rename(columns={"티커": "code", "시가총액": "market_cap"})
    df["market_cap"] = df.market_cap / 1e8
    df["date"] = day.isoformat()
    df[df.code.isin(uni.code)][["code", "market_cap", "date"]].to_csv(DATA / "market_cap.csv", index=False)
    print(f"시가총액 저장 ({day})")


def clean(v):
    if isinstance(v, (float, np.floating)):
        return None if np.isnan(v) else round(float(v), 4)
    if isinstance(v, (np.integer,)):
        return int(v)
    return v


def records(df):
    return [{k: clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def diff(prev: dict | None, cur: dict) -> dict:
    if not prev:
        return {"base": None, "moves": [], "new_ideas": [], "gone_ideas": []}
    p = {c["code"]: c for c in prev["companies"]}
    moves = []
    for c in cur["companies"]:
        o = p.get(c["code"])
        if o and c.get("score") is not None and o.get("score") is not None:
            d = c["score"] - o["score"]
            if abs(d) >= 3:
                moves.append({"code": c["code"], "name": c["name"], "from": o["score"], "to": c["score"],
                              "delta": round(d, 1)})
    key = lambda i: (i["code"], i["type"])
    pi, ci = {key(i) for i in prev["ideas"]}, {key(i) for i in cur["ideas"]}
    return {"base": prev["meta"]["date"],
            "moves": sorted(moves, key=lambda x: -abs(x["delta"]))[:20],
            "new_ideas": [i for i in cur["ideas"] if key(i) in ci - pi],
            "gone_ideas": [i for i in prev["ideas"] if key(i) in pi - ci]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dart", action="store_true", help="OpenDART에서 재무데이터 갱신")
    ap.add_argument("--mcap", action="store_true", help="pykrx로 시가총액 갱신")
    ap.add_argument("--years", type=int, nargs="+", help="기본: 최근 확정 2개 사업연도")
    ap.add_argument("--latest-quarter", action="store_true", help="올해 분기 누적치(연환산)도 수집")
    ap.add_argument("--refresh", action="store_true", help="이미 받은 연간치도 다시 수집")
    a = ap.parse_args()
    if a.dart:
        yrs = a.years or default_years(a.latest_quarter)
        try:
            update_dart(yrs, a.refresh)
        except (Exception, SystemExit) as e:  # 수집 실패해도 기존 데이터로 분석은 계속
            print(f"[경고] DART 갱신 실패, 기존 데이터로 진행: {e}")
    if a.mcap:
        try:
            update_mcap()
        except (Exception, SystemExit) as e:
            print(f"[경고] 시가총액 갱신 실패, 기존 데이터로 진행: {e}")

    r = analyze()
    c = r["companies"]
    today = dt.date.today().isoformat()
    src = c.source.fillna("없음")
    snap = {
        "meta": {"date": today, "n": len(c),
                 "data_status": {"dart": int(src.str.startswith("dart").sum()),
                                 "manual": int((src == "manual").sum()),
                                 "seed_estimate": int((src == "seed_estimate").sum()),
                                 "none": int((src == "없음").sum())}},
        "companies": records(c.sort_values("rank")),
        "ideas": records(r["ideas"].sort_values("score", ascending=False)) if len(r["ideas"]) else [],
        "themes": records(r["themes"].sort_values("score", ascending=False)),
        "flows": r["flows"],
        "links": records(r["links"]),
        "external": records(r["external"]),
        "demand_detail": r["demand_detail"],
    }
    OUT.mkdir(exist_ok=True)
    HIST.mkdir(exist_ok=True)
    prevs = sorted(p for p in HIST.glob("snapshot_*.json") if p.stem != f"snapshot_{today}")
    prev = json.loads(prevs[-1].read_text(encoding="utf-8")) if prevs else None
    snap["changes"] = diff(prev, snap)
    (HIST / f"snapshot_{today}.json").write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")

    tpl = (ROOT / "dashboard_template.html").read_text(encoding="utf-8")
    html = tpl.replace("/*__DATA__*/null", json.dumps(snap, ensure_ascii=False).replace("</", "<\\/"))
    (OUT / "dashboard.html").write_text(html, encoding="utf-8")

    with pd.ExcelWriter(OUT / f"monitor_{today}.xlsx") as x:
        cols = ["rank", "code", "name", "theme", "score", "year", "revenue", "op_income", "capex", "opm",
                "rev_g", "capex_g", "capex_int", "demand", "hub", "cross_themes", "source"]
        cols += [k for k in ("market_cap", "ps", "capex_to_mcap") if k in c]
        c.sort_values("rank")[cols].to_excel(x, sheet_name="종목", index=False)
        r["ideas"].to_excel(x, sheet_name="아이디어", index=False)
        r["themes"].to_excel(x, sheet_name="테마", index=False)
        r["links"].to_excel(x, sheet_name="연결", index=False)
        pd.DataFrame(snap["changes"]["moves"]).to_excel(x, sheet_name="점수변동", index=False)

    print(f"\n완료 {today}: 종목 {len(c)} / 아이디어 {len(snap['ideas'])} / 데이터 {snap['meta']['data_status']}")
    print(f"  대시보드: {OUT / 'dashboard.html'}")
    print(f"  엑셀:     {OUT / f'monitor_{today}.xlsx'}")
    if prev:
        ch = snap["changes"]
        print(f"  {ch['base']} 대비: 점수변동 {len(ch['moves'])} / 신규 아이디어 {len(ch['new_ideas'])} / 소멸 {len(ch['gone_ideas'])}")


if __name__ == "__main__":
    main()
