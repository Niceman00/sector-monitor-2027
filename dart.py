"""OpenDART 재무데이터 수집기 (매출액·영업이익·CAPEX).

- API 키: 환경변수 DART_API_KEY (https://opendart.fss.or.kr 에서 무료 발급)
- 단위: 억원
- CAPEX = 현금흐름표 '유형자산의 취득' (절대값)
- 연간보고서가 아직 없는 해는 최신 분기 누적치를 연환산하고 source에 표시
"""
from __future__ import annotations

import io
import os
import time
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd
import requests

BASE = "https://opendart.fss.or.kr/api"
EOK = 1e8  # 원 -> 억원

REV_IDS = {"ifrs-full_Revenue", "ifrs_Revenue"}
REV_NAMES = {"매출액", "수익(매출액)", "영업수익", "매출", "수익", "매출액(영업수익)"}
OP_IDS = {"dart_OperatingIncomeLoss", "ifrs-full_ProfitLossFromOperatingActivities"}
OP_NAMES = {"영업이익", "영업이익(손실)", "영업손익"}
CAPEX_KEYS = ("유형자산의취득", "유형자산취득", "유형자산의증가")

# reprt_code: 사업보고서 11011, 3분기 11014, 반기 11012, 1분기 11013
REPORTS = [("11011", 12, "dart_annual"), ("11014", 9, "dart_3Q_annualized"),
           ("11012", 6, "dart_1H_annualized"), ("11013", 3, "dart_1Q_annualized")]


def _key() -> str:
    k = os.environ.get("DART_API_KEY", "").strip()
    if not k:
        raise SystemExit("DART_API_KEY 환경변수가 없습니다. README의 'DART 키 설정'을 보세요.")
    return k


def load_corp_codes(cache: Path) -> dict[str, str]:
    """종목코드(6자리) -> DART 고유번호(8자리). 30일 캐시."""
    if cache.exists() and time.time() - cache.stat().st_mtime < 30 * 86400:
        df = pd.read_csv(cache, dtype=str)
    else:
        r = requests.get(f"{BASE}/corpCode.xml", params={"crtfc_key": _key()}, timeout=60)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            root = ET.fromstring(z.read(z.namelist()[0]))
        rows = [(e.findtext("stock_code", "").strip(), e.findtext("corp_code", "").strip())
                for e in root.iter("list")]
        df = pd.DataFrame([r for r in rows if r[0]], columns=["stock_code", "corp_code"])
        df.to_csv(cache, index=False)
    return dict(zip(df.stock_code, df.corp_code))


def _num(s) -> float | None:
    if s is None:
        return None
    s = str(s).replace(",", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _pick(rows, ids, names, sj=None, cumulative=False):
    for r in rows:
        if sj and r.get("sj_div") not in sj:
            continue
        if r.get("account_id") in ids or r.get("account_nm", "").replace(" ", "") in {n.replace(" ", "") for n in names}:
            v = _num(r.get("thstrm_add_amount")) if cumulative else None
            return v if v is not None else _num(r.get("thstrm_amount"))
    return None


def _capex(rows):
    for r in rows:
        if r.get("sj_div") != "CF":
            continue
        nm = r.get("account_nm", "").replace(" ", "")
        if any(k in nm for k in CAPEX_KEYS):
            v = _num(r.get("thstrm_amount"))
            if v is not None:
                return abs(v)
    return None


def fetch_one(corp_code: str, year: int) -> dict | None:
    for reprt, months, label in REPORTS:
        for fs in ("CFS", "OFS"):
            r = requests.get(f"{BASE}/fnlttSinglAcntAll.json", timeout=20, params={
                "crtfc_key": _key(), "corp_code": corp_code, "bsns_year": str(year),
                "reprt_code": reprt, "fs_div": fs})
            js = r.json()
            time.sleep(0.15)  # 호출 제한(분당 1,000건) 여유
            if js.get("status") != "000":
                continue
            rows = js.get("list", [])
            cum = reprt != "11011"
            rev = _pick(rows, REV_IDS, REV_NAMES, sj={"IS", "CIS"}, cumulative=cum)
            op = _pick(rows, OP_IDS, OP_NAMES, sj={"IS", "CIS"}, cumulative=cum)
            cx = _capex(rows)
            if rev is None and op is None:
                continue
            f = 12 / months
            out = {"revenue": rev, "op_income": op, "capex": cx}
            out = {k: (round(v * f / EOK, 1) if v is not None else None) for k, v in out.items()}
            out["source"] = f"{label}_{fs}"
            return out
    return None


def fetch_financials(codes: list[str], years: list[int], cache_dir: Path,
                     have: set | None = None, save=None) -> pd.DataFrame:
    """have: 이미 연간 확정치가 있는 (code, year) 집합 -> 건너뜀. save: 종목마다 호출되는 중간 저장 함수."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cmap = load_corp_codes(cache_dir / "corp_codes.csv")
    have = have or set()
    out = []
    for code in codes:
        cc = cmap.get(code)
        if not cc:
            print(f"  [skip] {code}: DART 고유번호 없음")
            continue
        for y in years:
            if (code, y) in have:
                continue
            try:
                d = fetch_one(cc, y)
            except Exception as e:  # 네트워크 오류 등은 건너뛰고 계속
                print(f"  [err] {code} {y}: {e}")
                d = None
            if d:
                out.append({"code": code, "year": y, **d})
                print(f"  {code} {y}: 매출 {d['revenue']} / 영업익 {d['op_income']} / CAPEX {d['capex']} ({d['source']})", flush=True)
        if save and out:
            save(pd.DataFrame(out))
    return pd.DataFrame(out)
