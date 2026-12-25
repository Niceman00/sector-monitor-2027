"""결과를 HTML 대시보드, 마크다운 요약, CSV, JSON으로 씁니다."""
from __future__ import annotations

import csv
import json
from pathlib import Path

TEMPLATE = Path(__file__).with_name("template.html")


def pct(v):
    return "—" if v is None else f"{v:+.0%}"


def usd(v):
    if v is None:
        return "—"
    return f"${v * 1000:,.1f}M" if v and abs(v) < 0.1 else f"${v:,.1f}B"


def write_all(payload: dict, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    day = payload["run_at"][:10]
    paths = {}
    data = json.dumps(payload, ensure_ascii=False, default=str)
    (out_dir / "latest.json").write_text(data, encoding="utf-8")
    paths["json"] = out_dir / "latest.json"
    html = TEMPLATE.read_text(encoding="utf-8").replace("__DATA__", data.replace("</", "<\\/"))
    for name in ("latest.html", f"radar-{day}.html"):
        (out_dir / name).write_text(html, encoding="utf-8")
    paths["html"] = out_dir / "latest.html"
    paths["csv"] = write_csv(payload, out_dir / "companies.csv")
    paths["md"] = out_dir / "summary.md"
    paths["md"].write_text(summary_md(payload), encoding="utf-8")
    return paths


COLS = [("id", "id"), ("name", "종목"), ("market", "시장"), ("theme", "테마"), ("layer", "층위"),
        ("rev_ttm", "매출 TTM($B)"), ("rev_ttm_yoy", "매출 TTM 전년비"), ("rev_q", "최근 분기 매출($B)"), ("rev_q_end", "분기 말"),
        ("rev_q_yoy", "분기 매출 전년비"), ("capex_ttm", "CapEx TTM($B)"), ("capex_ttm_yoy", "CapEx TTM 전년비"),
        ("capex_intensity", "CapEx/매출"), ("capex_2026", "CapEx 2026($B)"), ("capex_2027e", "CapEx 2027E($B)"),
        ("capex_guide_growth", "가이던스 증가율"), ("upstream_growth", "물려받는 CapEx 증가율"), ("lag_gap", "반영 격차"),
        ("n_drivers", "확인된 지출처 수"), ("status", "데이터 상태"), ("data_source", "출처")]


def write_csv(payload: dict, path: Path) -> Path:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:  # 엑셀에서 한글이 깨지지 않도록 BOM
        w = csv.writer(f)
        w.writerow([c[1] for c in COLS])
        for r in payload["companies"]:
            w.writerow(["" if r.get(k) is None else (round(r[k], 4) if isinstance(r.get(k), float) else r[k]) for k, _ in COLS])
    return path


def summary_md(p: dict) -> str:
    k = p["kpi"]
    L = [f"# CapEx 레이더 요약 ({p['run_at'][:10]})", ""]
    if k["hyper_capex27e"]:
        L.append(f"- 빅테크 {k['hyper_n']}사 2027E CapEx {usd(k['hyper_capex27e'])}, 2026년 대비 {pct(k['hyper_growth'])}")
    if k["chip_capex_ttm"]:
        L.append(f"- 메모리·파운드리 {k['chip_n']}사 최근 12개월 CapEx {usd(k['chip_capex_ttm'])}")
    L.append(f"- 매크로 경고 {k['macro_warn']}/{k['macro_n']}, 실적 데이터 확보 {k['with_actuals']}/{k['n_companies']}종목")
    L += ["", "## 지난 실행 대비 바뀐 점", *[f"- {c}" for c in p["changes"]], "", "## 아이디어 판정"]
    for i in p["ideas"]:
        L.append(f"- **[{i['status']}] {i['title']}** ({i['when']}) · 물려받는 CapEx 증가율 평균 {pct(i['avg_upstream_growth'])}")
        for kind, tag in (("confirm", "확인"), ("warn", "경고")):
            for c in i["checks"][kind]:
                L.append(f"  - {tag}: {c['label']} → {c['state']}")
    d = p["discover"]
    L += ["", "## 자동 발굴: 지출처 증가율보다 매출이 덜 오른 공급사 (후행 수혜 후보)"]
    L += [f"- {x['name']}: 물려받는 CapEx {pct(x['upstream_growth'])} vs 매출 {pct(x['rev_ttm_yoy'])} → 격차 {pct(x['lag_gap'])}" for x in d["lagging"]] or ["- 해당 없음"]
    L += ["", "## 자동 발굴: 매출이 지출처보다 크게 앞선 공급사 (기대 선반영 점검)"]
    L += [f"- {x['name']}: 물려받는 CapEx {pct(x['upstream_growth'])} vs 매출 {pct(x['rev_ttm_yoy'])}" for x in d["ahead"]] or ["- 해당 없음"]
    L += ["", "## 매크로", "| 지표 | 값 | 기준일 | 상태 |", "|---|---|---|---|"]
    L += [f"| {m['name']} | {'—' if m['value'] is None else m['value']} {m['unit']} | {m['date']} | {m['state']} |" for m in p["macro"]]
    lt = p.get("leadtime") or {}
    if lt.get("items"):
        L += ["", f"## AI 서버 부품 리드타임 ({lt['source']}, {lt['date']})", "| 부품 | 상태 | 현재 | 균형 | 요약 |", "|---|---|---|---|---|"]
        L += [f"| {i['item']} | {i['status']} | {i['lead_label']} | {i['balanced_label']} | {i['note']} |" for i in lt["items"]]
    L += ["", "> 공시 실적은 SEC·DART 원자료, 2026/2027E CapEx는 config/estimates.yaml의 가이던스·컨센서스입니다. 투자 권유가 아닙니다."]
    return "\n".join(L) + "\n"
