"""공시·매크로 데이터를 받아 저장소에 넣습니다. 한 종목이 실패해도 나머지는 계속합니다."""
from __future__ import annotations

import os
import time
from datetime import date

from .config import Config
from .sources import dart, macro as macro_src, sec
from .sources.http import Http
from .store import Store, now


def _say(verbose: bool, msg: str) -> None:
    if verbose:
        print(msg, flush=True)


def collect(cfg: Config, store: Store, sources=("sec", "dart", "macro"), ids: set[str] | None = None, verbose=True) -> dict:
    run_at = now()
    cache = cfg.data_dir / "cache"
    summary = {"run_at": run_at, "ok": 0, "fail": 0, "skipped": [], "errors": []}

    def done(cid, src, ok, msg=""):
        store.log(run_at, cid, src, "ok" if ok else "fail", msg)
        summary["ok" if ok else "fail"] += 1
        if not ok:
            summary["errors"].append(f"{cid} ({src}): {msg}")

    targets = [c for c in cfg.companies if not ids or c["id"] in ids]
    # 시간 제한(분). 넘으면 남은 종목은 다음 실행으로 미루고 보고서는 그대로 만듭니다.
    limit = float(os.environ.get("CAPEX_TIME_LIMIT_MIN", "0") or 0)
    t0 = time.time()

    def out_of_time(src):
        if limit and time.time() - t0 > limit * 60:
            msg = f"{src}: 시간 제한 {limit:.0f}분에 도달해 남은 종목은 다음 실행에서 받습니다."
            if msg not in summary["skipped"]:
                summary["skipped"].append(msg)
            return True
        return False

    if "macro" in sources:
        http = Http(cache / "macro", user_agent="Mozilla/5.0 (capex-radar)", min_interval=0.2, ttl_hours=6, timeout=15, retries=1)
        ecos_key = os.environ.get("ECOS_API_KEY", "").strip()
        # 환율: FRED → 실패하면 ECB(frankfurter)
        missing = []
        for ccy, spec in cfg.fx.items():
            if not spec.get("series"):
                continue
            try:
                got = macro_src.fred_latest(http, spec["series"])
                if not got:
                    raise ValueError("빈 응답")
                rate = got[1] if spec.get("per_usd", True) else 1 / got[1]
                store.put_fx(ccy, got[0], rate)
            except Exception:
                missing.append(ccy)
        if missing:
            alt = macro_src.fx_usd_rates(http, missing)
            if alt:
                for ccy, rate in alt[1].items():
                    store.put_fx(ccy, alt[0], rate)
                missing = [c for c in missing if c not in alt[1]]
            if missing:
                summary["errors"].append(f"환율 {', '.join(missing)}: 받지 못해 기본값 사용")
        for m in cfg.macro:
            got, src = None, m["source"].upper()
            try:
                if m["source"] == "fred":
                    try:
                        got = macro_src.fred_latest(http, m["series"])
                    except Exception:
                        try:
                            got = macro_src.treasury_latest(http, m["series"])  # 금리는 미 재무부 자료로 대체
                            src = "US Treasury"
                        except Exception:
                            got = None
                elif m["source"] == "ecos":
                    if not ecos_key:
                        summary["skipped"].append(f"ECOS {m['key']}: ECOS_API_KEY 없음")
                        continue
                    got = macro_src.ecos_latest(http, ecos_key, m["stat"], m["item"], m.get("cycle", "D"))
                if not got and m["source"] == "fred":
                    # 환율 지표는 위에서 받은 환율로 대체 (예: DEXKOUS → KRW)
                    ccy = next((c for c, sp in cfg.fx.items() if sp.get("series") == m["series"]), None)
                    fx = store.fx_latest(ccy) if ccy else None
                    if fx:
                        got, src = (fx["date"], round(fx["per_usd"], 2)), "ECB"
                if got:
                    store.put_macro(m["key"], got[0], got[1], src)
                    _say(verbose, f"  매크로 {m['key']:<8} {got[1]} ({got[0]})")
                elif m["source"] != "manual":
                    summary["errors"].append(f"매크로 {m['key']}: 값을 받지 못함")
            except Exception as e:
                summary["errors"].append(f"매크로 {m['key']}: {e}")

    if "sec" in sources:
        ua = os.environ.get("SEC_USER_AGENT", "").strip()
        if not ua or "@" not in ua:
            summary["skipped"].append("SEC: .env에 SEC_USER_AGENT='이름 이메일'을 넣어야 합니다.")
        else:
            http = Http(cache / "sec", user_agent=ua, min_interval=0.12)
            try:
                ciks = sec.cik_map(http)
            except Exception as e:
                ciks = {}
                summary["errors"].append(f"SEC 티커 목록 실패: {e}")
            for c in targets:
                if c["market"] != "US" or not c.get("ticker"):
                    continue
                if out_of_time("SEC"):
                    break
                cik = ciks.get(c["ticker"].upper().replace(".", "-"))
                if not cik:
                    done(c["id"], "sec", False, "CIK를 찾지 못함")
                    continue
                try:
                    res = sec.fetch_company(http, cik)
                    n = sum(store.put_series(c["id"], m, res[m], "SEC") for m in ("revenue", "capex") if m in res)
                    done(c["id"], "sec", n > 0, "" if n else "매출·CapEx 태그 없음")
                    _say(verbose, f"  SEC {c['id']:<6} {'OK' if n else '태그 없음'}")
                except Exception as e:
                    done(c["id"], "sec", False, str(e))
                    _say(verbose, f"  SEC {c['id']:<6} 실패: {e}")

    if "dart" in sources:
        key = os.environ.get("DART_API_KEY", "").strip()
        if not key:
            summary["skipped"].append("DART: .env에 DART_API_KEY를 넣어야 합니다 (opendart.fss.or.kr 무료 발급).")
        else:
            http = Http(cache / "dart", min_interval=0.1)
            try:
                codes = dart.corp_codes(http, key)
            except Exception as e:
                codes = {}
                summary["errors"].append(f"DART 고유번호 목록 실패: {e}")
            y = date.today().year
            # 시간 제한에 걸려도 매번 같은 종목이 밀리지 않도록, 오래전에 받은 종목부터 처리
            last = dict(store.db.execute("SELECT company_id, MAX(fetched_at) FROM series GROUP BY company_id").fetchall())
            for c in sorted(targets, key=lambda c: last.get(c["id"]) or ""):
                if c["market"] != "KR":
                    continue
                if out_of_time("DART"):
                    break
                corp = codes.get(c.get("stock_code") or "")
                if not corp:
                    done(c["id"], "dart", False, "DART 고유번호를 찾지 못함 (stock_code 확인)")
                    continue
                try:
                    res = dart.fetch_company(http, key, corp, [y - 2, y - 1, y], done_years=store.complete_years(c["id"]))
                    if not res and store.complete_years(c["id"]) >= {y - 2, y - 1}:
                        done(c["id"], "dart", True, "새 보고서 없음")
                        continue
                    n = sum(store.put_series(c["id"], m, res[m], "DART") for m in ("revenue", "capex") if m in res)
                    done(c["id"], "dart", n > 0, "" if n else "매출·CapEx 계정 없음")
                    _say(verbose, f"  DART {c['id']:<6} {'OK' if n else '계정 없음'}")
                except Exception as e:
                    done(c["id"], "dart", False, str(e))
                    _say(verbose, f"  DART {c['id']:<6} 실패: {e}")

    for e in summary["errors"][:50]:
        store.log(run_at, "_run", "summary", "error", e)
    for e in summary["skipped"]:
        store.log(run_at, "_run", "summary", "skipped", e)
    return summary
