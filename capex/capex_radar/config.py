"""설정 파일(config/*.yaml)과 환경 변수(.env)를 읽습니다."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def norm_id(x) -> str:
    """YAML이 '005930'을 숫자로 읽는 경우를 막고 종목 id를 문자열로 통일합니다."""
    if isinstance(x, int):
        return f"{x:06d}"
    return str(x).strip()


def load_env(path: Path | None = None) -> None:
    """.env 파일의 KEY=VALUE를 환경 변수로 올립니다 (이미 있는 값은 덮지 않음)."""
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _yaml(name: str, config_dir: Path) -> dict:
    with open(config_dir / name, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@dataclass
class Config:
    companies: list[dict]
    groups: dict[str, list[str]]
    links: list[dict]
    ideas: list[dict]
    estimates: dict[str, dict]
    macro: list[dict]
    fx: dict[str, dict]
    leadtime: list[dict] = field(default_factory=list)
    data_dir: Path = field(default_factory=lambda: ROOT / "data")
    report_dir: Path = field(default_factory=lambda: ROOT / "reports")

    @property
    def by_id(self) -> dict[str, dict]:
        return {c["id"]: c for c in self.companies}

    def resolve(self, of: str) -> list[str]:
        """'group:hyperscalers' 같은 표기를 종목 id 목록으로 바꿉니다."""
        if of.startswith("group:"):
            return self.groups.get(of[6:], [])
        return [norm_id(of)]


def load_config(config_dir: Path | None = None) -> Config:
    config_dir = config_dir or ROOT / "config"
    uni = _yaml("universe.yaml", config_dir)
    companies = []
    for c in uni.get("companies", []):
        c = dict(c)
        c["id"] = norm_id(c["id"])
        if c.get("stock_code") is not None:
            c["stock_code"] = norm_id(c["stock_code"])
        companies.append(c)
    groups = {g: [norm_id(x) for x in ids] for g, ids in (uni.get("groups") or {}).items()}
    links = []
    for l in _yaml("links.yaml", config_dir).get("links", []):
        links.append({**l, "src": norm_id(l["src"]), "dst": norm_id(l["dst"]), "w": int(l.get("w", 1))})
    ideas = []
    for i in _yaml("ideas.yaml", config_dir).get("ideas", []):
        i = dict(i)
        i["members"] = [norm_id(x) for x in i.get("members", [])]
        for key in ("confirm", "warn"):
            rules = []
            for r in i.get(key) or []:
                r = dict(r)
                if "of" in r and not str(r["of"]).startswith("group:"):
                    r["of"] = norm_id(r["of"])
                rules.append(r)
            i[key] = rules
        ideas.append(i)
    if (config_dir / "idea_details.yaml").exists():
        det = _yaml("idea_details.yaml", config_dir) or {}
        by_id = {i["id"]: i for i in ideas}
        for k, d in (det.get("details") or {}).items():
            if k not in by_id:
                raise ValueError(f"설정 오류\n- idea_details.yaml: 알 수 없는 아이디어 {k}")
            for e in d.get("events") or []:
                e["d"] = str(e.get("d", ""))
            by_id[k]["detail"] = {**d, "as_of": str(det.get("as_of", ""))}
    est = {norm_id(k): v for k, v in (_yaml("estimates.yaml", config_dir).get("estimates") or {}).items()}
    mac = _yaml("macro.yaml", config_dir)
    lt = _yaml("leadtime.yaml", config_dir) if (config_dir / "leadtime.yaml").exists() else {}
    cfg = Config(companies, groups, links, ideas, est, mac.get("macro", []), mac.get("fx", {}), lt.get("snapshots") or [])
    _validate(cfg)
    return cfg


def _validate(cfg: Config) -> None:
    ids = {c["id"] for c in cfg.companies}
    errors = []
    if len(ids) != len(cfg.companies):
        errors.append("universe.yaml에 중복 id가 있습니다.")
    for l in cfg.links:
        for side in ("src", "dst"):
            if l[side] not in ids:
                errors.append(f"links.yaml: 알 수 없는 종목 {l[side]} ({l['src']}>{l['dst']})")
    for g, members in cfg.groups.items():
        for m in members:
            if m not in ids:
                errors.append(f"groups.{g}: 알 수 없는 종목 {m}")
    for i in cfg.ideas:
        for m in i["members"]:
            if m not in ids:
                errors.append(f"ideas.yaml {i['id']}: 알 수 없는 종목 {m}")
    for k in cfg.estimates:
        if k not in ids:
            errors.append(f"estimates.yaml: 알 수 없는 종목 {k}")
    if errors:
        raise ValueError("설정 오류\n- " + "\n- ".join(errors))
