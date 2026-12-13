"""명령줄 진입점.

  python -m capex_radar update            # 전체 수집 → 분석 → 보고서
  python -m capex_radar update --only dart --ids 005930,000660
  python -m capex_radar report            # 수집 없이 저장된 데이터로 보고서만
  python -m capex_radar show 007660       # 한 종목의 지표·연결 출력
  python -m capex_radar doctor            # 설정·API 키·접속 점검
"""
from __future__ import annotations

import argparse
import os
import sys
import webbrowser

from .analyze import analyze
from .collect import collect
from .config import load_config, load_env, norm_id
from .report import pct, usd, write_all
from .store import Store


def _store(cfg):
    return Store(cfg.data_dir / "radar.db")


def cmd_update(args):
    cfg = load_config()
    store = _store(cfg)
    sources = tuple(args.only.split(",")) if args.only else ("sec", "dart", "macro")
    ids = {norm_id(x) for x in args.ids.split(",")} if args.ids else None
    print(f"수집 시작: {', '.join(sources)}" + (f" · {len(ids)}종목" if ids else f" · {len(cfg.companies)}종목"))
    summary = collect(cfg, store, sources=sources, ids=ids, verbose=not args.quiet)
    print(f"수집 완료: 성공 {summary['ok']} · 실패 {summary['fail']}")
    for s in summary["skipped"]:
        print("  건너뜀 -", s)
    _report(cfg, store, summary, args.open)


def cmd_report(args):
    cfg = load_config()
    _report(cfg, _store(cfg), None, args.open)


def _report(cfg, store, summary, open_browser):
    payload = analyze(cfg, store, summary)
    paths = write_all(payload, cfg.report_dir)
    store.save_snapshot(payload["run_at"], payload)
    print("\n바뀐 점")
    for c in payload["changes"][:15]:
        print("  -", c)
    print("\n아이디어")
    for i in payload["ideas"]:
        print(f"  [{i['status']}] {i['title']}")
    print(f"\n보고서: {paths['html']}\n요약:   {paths['md']}\nCSV:    {paths['csv']}")
    if open_browser:
        webbrowser.open(paths["html"].resolve().as_uri())


def cmd_show(args):
    cfg = load_config()
    payload = analyze(cfg, _store(cfg))
    cid = norm_id(args.id)
    r = next((c for c in payload["companies"] if c["id"] == cid or c["ticker"] == args.id.upper()), None)
    if not r:
        sys.exit(f"{args.id}: 종목을 찾지 못했습니다.")
    print(f"{r['name']} ({r['ticker']}, {r['market']}) · {r['theme']} · 데이터 {r['status']}")
    print(f"  매출 TTM {usd(r['rev_ttm'])} ({pct(r['rev_ttm_yoy'])}) · 최근 분기 {usd(r['rev_q'])} {r['rev_q_end'] or ''} ({pct(r['rev_q_yoy'])})")
    print(f"  CapEx TTM {usd(r['capex_ttm'])} ({pct(r['capex_ttm_yoy'])}) · 2026 {usd(r['capex_2026'])} · 2027E {usd(r['capex_2027e'])}")
    print(f"  물려받는 CapEx 증가율 {pct(r['upstream_growth'])} (지출처 {r['n_drivers']}곳) · 반영 격차 {pct(r['lag_gap'])}")
    names = {c["id"]: c["name"] for c in payload["companies"]}
    for d in r["drivers"]:
        print(f"    ← {names.get(d['id'], d['id'])} {pct(d['growth'])} (가중치 {d['weight']})")
    print("  매출 원천:", ", ".join(f"{names[l['src']]}({l['type']})" for l in cfg.links if l["dst"] == r["id"]) or "없음")
    print("  지출처:  ", ", ".join(f"{names[l['dst']]}({l['type']})" for l in cfg.links if l["src"] == r["id"]) or "없음")


def cmd_doctor(args):
    ok = True
    try:
        cfg = load_config()
        print(f"설정 OK: 종목 {len(cfg.companies)}, 연결 {len(cfg.links)}, 아이디어 {len(cfg.ideas)}, 전망 {len(cfg.estimates)}")
    except Exception as e:
        print(e)
        return 1
    for k, need in (("SEC_USER_AGENT", "미국 실적 (이름과 이메일, 예: 'Hong Gildong hong@example.com')"),
                    ("DART_API_KEY", "한국 실적 (opendart.fss.or.kr 무료 발급)"),
                    ("ECOS_API_KEY", "선택: 한국 10년물·코스피 (ecos.bok.or.kr 무료 발급)")):
        v = os.environ.get(k, "")
        print(f"{'OK ' if v else '없음'} {k}: {need}")
        ok &= bool(v) or k == "ECOS_API_KEY"
    import requests
    for name, url in (("SEC", "https://www.sec.gov/files/company_tickers.json"), ("DART", "https://opendart.fss.or.kr/"),
                      ("FRED", "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10")):
        try:
            r = requests.get(url, timeout=10, headers={"User-Agent": os.environ.get("SEC_USER_AGENT", "capex-radar")})
            print(f"접속 {name}: HTTP {r.status_code}")
        except Exception as e:
            ok = False
            print(f"접속 {name}: 실패 ({e.__class__.__name__})")
    missing = [c["name"] for c in cfg.companies if c["market"] == "KR" and not c.get("stock_code")]
    if missing:
        print("stock_code가 비어 있는 한국 종목:", ", ".join(missing))
    return 0 if ok else 1


def main(argv=None):
    load_env()
    p = argparse.ArgumentParser(prog="capex_radar", description="CapEx–매출 공급망 레이더")
    sub = p.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("update", help="수집 → 분석 → 보고서")
    u.add_argument("--only", help="sec,dart,macro 중 일부만")
    u.add_argument("--ids", help="종목 id를 쉼표로 (예: MSFT,005930)")
    u.add_argument("--open", action="store_true", help="끝나면 브라우저로 열기")
    u.add_argument("--quiet", action="store_true")
    u.set_defaults(func=cmd_update)
    r = sub.add_parser("report", help="저장된 데이터로 보고서만")
    r.add_argument("--open", action="store_true")
    r.set_defaults(func=cmd_report)
    s = sub.add_parser("show", help="한 종목 자세히")
    s.add_argument("id")
    s.set_defaults(func=cmd_show)
    d = sub.add_parser("doctor", help="설정·키·접속 점검")
    d.set_defaults(func=cmd_doctor)
    args = p.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
