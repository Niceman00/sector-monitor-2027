"""네트워크 없이 파서·계산·보고서를 검증합니다. 숫자는 모두 테스트용 가짜 값입니다."""
import json

import pytest

from capex_radar.analyze import analyze
from capex_radar.config import load_config, norm_id
from capex_radar.graph import upstream
from capex_radar.ideas import macro_state
from capex_radar.periods import quarter_yoy, to_quarters, ttm, yoy
from capex_radar.report import write_all
from capex_radar.sources import dart, sec
from capex_radar.store import Store


def f(start, end, val, form="10-Q", filed="2026-01-01", fp="Q"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "fp": fp}


def test_norm_id_keeps_leading_zeros():
    assert norm_id(5930) == "005930"
    assert norm_id("000660") == "000660"


def test_ytd_cash_flow_becomes_quarters():
    # CapEx: 1분기 10, 반기 누적 25, 3분기 누적 45, 연간 70 → 분기 10, 15, 20, 25
    es = [f("2025-01-01", "2025-03-31", 10), f("2025-01-01", "2025-06-30", 25), f("2025-01-01", "2025-09-30", 45),
          f("2025-01-01", "2025-12-31", 70, form="10-K", fp="FY")]
    q = to_quarters(es)
    assert [round(x["val"]) for x in q] == [10, 15, 20, 25]
    assert q[-1]["start"] == "2025-10-01"


def test_ttm_and_yoy():
    qs = [{"start": s, "end": e, "val": v} for s, e, v in [
        ("2024-01-01", "2024-03-31", 10), ("2024-04-01", "2024-06-30", 10), ("2024-07-01", "2024-09-30", 10), ("2024-10-01", "2024-12-31", 10),
        ("2025-01-01", "2025-03-31", 12), ("2025-04-01", "2025-06-30", 12), ("2025-07-01", "2025-09-30", 12), ("2025-10-01", "2025-12-31", 14)]]
    cur, prev = ttm(qs, []), ttm(qs, [], offset=4)
    assert cur["val"] == 50 and prev["val"] == 40
    assert yoy(cur, prev) == pytest.approx(0.25)
    assert quarter_yoy(qs) == pytest.approx(0.4)


def test_sec_extract_picks_latest_tag_and_currency():
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [f("2019-01-01", "2019-12-31", 1, "10-K", fp="FY")]}},
        "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
            f("2025-01-01", "2025-03-31", 100), f("2025-04-01", "2025-06-30", 110), f("2025-01-01", "2025-12-31", 450, "10-K", fp="FY")]}},
        "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [
            f("2025-01-01", "2025-03-31", 20), f("2025-01-01", "2025-06-30", 50)]}}}}}
    out = sec.extract(facts)
    assert out["revenue"]["tag"].endswith("ExcludingAssessedTax")
    assert out["revenue"]["annual"][0]["val"] == 450
    assert [q["val"] for q in out["capex"]["quarters"]] == [20, 30]


def test_dart_rows_to_series():
    def row(sj, aid, nm, th, add=None):
        return {"sj_div": sj, "account_id": aid, "account_nm": nm, "thstrm_amount": th, "thstrm_add_amount": add}
    reports = {
        (2025, 3): [row("CIS", "ifrs-full_Revenue", "매출액", "100"), row("CF", "-", "유형자산의 취득", "(30)")],
        (2025, 6): [row("CIS", "ifrs-full_Revenue", "매출액", "120", "220"), row("CF", "-", "유형자산의 취득", "-70")],
        (2025, 9): [row("CIS", "ifrs-full_Revenue", "매출액", "130", "350"), row("CF", "-", "유형자산의 취득", "100")],
        (2025, 12): [row("CIS", "ifrs-full_Revenue", "매출액", "500"), row("CF", "-", "유형자산의 취득", "150")],
    }
    out = dart.entries_from_reports(reports)
    assert [q["val"] for q in out["revenue"]["quarters"]] == [100, 120, 130, 150]
    assert [q["val"] for q in out["capex"]["quarters"]] == [30, 40, 30, 50]
    assert out["revenue"]["currency"] == "KRW"


def test_macro_state():
    assert macro_state({"dir": "low_good", "warn": 5.3, "good": 4.8}, 5.4) == "경고"
    assert macro_state({"dir": "low_good", "warn": 5.3, "good": 4.8}, 4.7) == "우호"
    assert macro_state({"dir": "high_good", "warn": 0}, -10) == "경고"


@pytest.fixture
def filled(tmp_path):
    cfg = load_config()
    cfg.data_dir, cfg.report_dir = tmp_path / "data", tmp_path / "reports"
    store = Store(cfg.data_dir / "radar.db")
    store.put_fx("KRW", "2026-12-01", 1320.0)

    def series(cid, metric, vals, ccy="USD"):
        qs, start = [], [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")]
        for i, v in enumerate(vals):
            y = 2025 + i // 4
            s, e = start[i % 4]
            qs.append({"start": f"{y}-{s}", "end": f"{y}-{e}", "val": v})
        store.put_series(cid, metric, {"currency": ccy, "tag": "test", "quarters": qs, "annual": []}, "TEST")

    series("007660", "revenue", [100e9, 100e9, 100e9, 100e9, 105e9, 105e9, 105e9, 105e9], "KRW")  # +5%
    series("NVDA", "revenue", [10e9] * 4 + [20e9] * 4)  # +100%
    series("MU", "capex", [5e9] * 4 + [8e9] * 4)  # +60%
    return cfg, store


def test_full_pipeline_writes_reports(filled):
    cfg, store = filled
    payload = analyze(cfg, store)
    rows = {r["id"]: r for r in payload["companies"]}
    assert payload["kpi"]["hyper_growth"] == pytest.approx(934.5 / 730 - 1, abs=1e-3)
    assert rows["007660"]["rev_ttm_yoy"] == pytest.approx(0.05)
    assert rows["007660"]["lag_gap"] > 0.1  # 지출처는 +28% 안팎, 매출은 +5% → 후행 수혜 후보
    assert any(x["id"] == "007660" for x in payload["discover"]["lagging"])
    assert any(x["id"] == "NVDA" for x in payload["discover"]["ahead"])
    assert rows["MU"]["driver_growth"] == pytest.approx(50 / 27.4 - 1)  # 가이던스가 실적보다 우선
    paths = write_all(payload, cfg.report_dir)
    html = paths["html"].read_text(encoding="utf-8")
    assert "__DATA__" not in html and "이수페타시스" in html
    assert json.loads(paths["json"].read_text(encoding="utf-8"))["kpi"]["n_companies"] == 108
    store.save_snapshot(payload["run_at"], payload)
    store.put_series("007660", "revenue", {"currency": "KRW", "tag": "t", "quarters": [{"start": "2027-01-01", "end": "2027-03-31", "val": 130e9}], "annual": []}, "TEST")
    again = analyze(cfg, store)
    assert any("새 분기 실적" in c for c in again["changes"])


def test_upstream_ignores_spenders_without_growth():
    cfg = load_config()
    base = {c["id"]: {"driver_growth": None, "rev_ttm_yoy": None} for c in cfg.companies}
    base["GOOGL"]["driver_growth"] = 0.4
    res = upstream(cfg, base)
    assert res["007660"]["upstream_growth"] == pytest.approx(0.4)
    assert res["ASML"]["upstream_growth"] is not None  # 3단계 위 GOOGL까지 거슬러 올라감


def test_complete_years_skips_finished_years(tmp_path):
    st = Store(tmp_path / "r.db")
    qs = [{"start": f"2024-{a}", "end": f"2024-{b}", "val": 1.0} for a, b in [("01-01", "03-31"), ("04-01", "06-30"), ("07-01", "09-30"), ("10-01", "12-31")]]
    for m in ("revenue", "capex"):
        st.put_series("X", m, {"currency": "KRW", "tag": "t", "quarters": qs + [{"start": "2025-01-01", "end": "2025-03-31", "val": 1.0}], "annual": []}, "T")
    assert st.complete_years("X") == {2024}


def test_treasury_csv_parse():
    from capex_radar.sources.macro import parse_treasury
    text = 'Date,"1 Mo","2 Yr","10 Yr","30 Yr"\n12/12/2026,4.3,4.79,4.95,5.10\n12/11/2026,4.3,4.80,4.97,5.12\n'
    assert parse_treasury(text, "10 Yr") == ("2026-12-12", 4.95)
    assert parse_treasury(text, "5 Yr") is None


def test_idea_details_load_and_validate(tmp_path):
    import shutil
    cfg = load_config()
    with_detail = [i for i in cfg.ideas if i.get("detail")]
    assert with_detail, "idea_details.yaml 내용이 아이디어에 붙어야 합니다"
    for i in with_detail:
        d = i["detail"]
        for c in d.get("companies") or []:
            assert c["dir"] in ("up", "flat", "down"), (i["id"], c)
        for e in d.get("events") or []:
            assert len(e["d"]) == 10 and e["d"][4] == "-", (i["id"], e)
    bad = tmp_path / "config"
    shutil.copytree(load_config.__globals__["ROOT"] / "config", bad)
    (bad / "idea_details.yaml").write_text('details:\n  zz: {view: {y2027: "x"}}\n', encoding="utf-8")
    with pytest.raises(ValueError):
        load_config(bad)
