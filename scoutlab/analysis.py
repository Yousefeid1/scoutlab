"""ربط الداتا بالمحرك: عينة الفريق + المقارنة بباقي فرق البطولة + الاستنتاجات."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import data, findings, metrics


@dataclass
class Scout:
    competition_id: int
    season_id: int
    team: str
    sample: list[dict]                  # المباريات اللي الفريق لعبها (اللي بنحلل منها)
    benchmark_matches: list[dict]
    results: list[dict] = field(default_factory=list)
    derived: dict = field(default_factory=dict)
    details: dict = field(default_factory=dict)
    per_team: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    findings: list = field(default_factory=list)
    meta: dict = field(default_factory=dict)
    ml: dict | None = None


def _apath(mid: int, team: str):
    return data.cache_dir() / "analysis" / f"{mid}_{team.replace(' ', '_').replace('/', '-')}_v2.pkl"


def _analysed(match: dict, team: str, cache: dict):
    """تحليل (مباراة، فريق) مع كاش في الذاكرة وعلى القرص (pickle) علشان السيرفر الصغير."""
    import pickle
    mid = match["match_id"]
    if (mid, team) in cache:
        return cache[(mid, team)]
    p = _apath(mid, team)
    if p.exists():
        cache[(mid, team)] = pickle.loads(p.read_bytes())
        return cache[(mid, team)]
    ev = data.events(mid)
    for t in data.home_away(match):
        res = metrics.analyse_match(ev, t)
        cache[(mid, t)] = res
        pt = _apath(mid, t)
        pt.parent.mkdir(parents=True, exist_ok=True)
        pt.write_bytes(pickle.dumps(res))
    return cache[(mid, team)]


def _prefetch_missing(matches: list[dict]) -> list[int]:
    """بينزّل أحداث المباريات اللي تحليلها مش محفوظ بس. لو التحليل محفوظ (precomputed/ أو كاش سابق)
    مفيش أي تحميل — ودي الحالة اللي بتخلي التقرير يشتغل على استضافة مجانية من غير 300 ميجا تحميل."""
    need: list[int] = []
    for m in matches:
        if any(not _apath(m["match_id"], t).exists() for t in data.home_away(m)):
            need.append(m["match_id"])
    if need:
        data.prefetch(need)
    return need


def _pair_results(match: dict, cache: dict, team: str):
    mid = match["match_id"]
    opp = next(t for t in data.home_away(match) if t != team)
    _analysed(match, team, cache)
    _analysed(match, opp, cache)
    return {"own": cache[(mid, team)], "opp": cache[(mid, opp)], "match": match}


def competition_info(cid, sid):
    for c in data.competitions():
        if c["competition_id"] == cid and c["season_id"] == sid:
            return c
    raise SystemExit("البطولة/الموسم مش موجودين في الداتا المفتوحة")


def select_sample(ms, team, match_ids=None, before=None, last=None):
    mine = [m for m in ms if team in data.home_away(m)]
    if match_ids:
        mine = [m for m in mine if m["match_id"] in match_ids]
    if before:
        mine = [m for m in mine if m["match_date"] < before]
    if last:
        mine = mine[-last:]
    if not mine:
        raise SystemExit("مفيش مباريات للفريق بالشروط دي")
    return mine


def run(competition_id, season_id, team, match_ids=None, before=None, last=None) -> Scout:
    ms = data.matches(competition_id, season_id)
    team = data.find_team(ms, team)
    sample = select_sample(ms, team, match_ids, before, last)
    cutoff = before or max(m["match_date"] for m in sample)
    bench = [m for m in ms if (m["match_date"] < cutoff if before else m["match_date"] <= cutoff)]
    for m in sample:
        if m not in bench:
            bench.append(m)
    _prefetch_missing(bench)
    cache: dict = {}
    per_team_results: dict[str, list] = {}
    for m in bench:
        for t in data.home_away(m):
            per_team_results.setdefault(t, []).append(_pair_results(m, cache, t))
    sample_ids = {m["match_id"] for m in sample}
    results = [r for r in per_team_results[team] if r["match"]["match_id"] in sample_ids]
    per_team = {t: metrics.derive(rs) for t, rs in per_team_results.items()}
    # المقارنة بباقي الفرق بتتعمل على كل مباريات كل فريق في الـ benchmark
    st = findings.bench_stats(per_team)
    derived = metrics.derive(results)
    # مقارنة عينة الفريق بالمتوسط: الفريق نفسه في الـ benchmark بكل مبارياته المتاحة، نستبدلها بالعينة
    st_cmp = {}
    for key, s in st.items():
        vals = dict(s["vals"])
        vals[team] = derived.get(key, vals.get(team, 0))
        import statistics
        v = list(vals.values())
        st_cmp[key] = {"mean": statistics.fmean(v), "sd": statistics.pstdev(v) or 1e-9, "vals": vals}
    sc = Scout(competition_id, season_id, team, sample, bench, results, derived,
               metrics.merge_details(results), per_team, st_cmp,
               findings.build_findings(derived, team, st_cmp))
    sc.meta = {"competition": competition_info(competition_id, season_id), "cutoff": cutoff,
               "n_teams": len(per_team), "n_bench": len(bench)}
    # الموديل المتعلم: بيشتغل على أحدث مباراة في العينة، ومابيكسرش التقرير لو الملفات مش موجودة
    try:
        from .ml import infer
        sc.ml = infer.score_match(data.events(sample[-1]["match_id"]))
        if sc.ml:
            sc.ml["scored_match"] = sample[-1]
    except Exception:  # noqa: BLE001
        sc.ml = None
    return sc


def player_phases(derived: dict, top=3, min_minutes=60):
    P = derived["players"]
    rows = []
    for nm, v in P.items():
        if v.get("min", 0) < min_minutes:
            continue
        m90 = v["min"] / 90
        rows.append({"name": nm, "min": v["min"], **v,
                     "prog": v.get("prog_pass", 0) + v.get("prog_carry", 0)})
    def top_by(key, n=top, extra=None):
        return sorted(rows, key=lambda r: -r.get(key, 0))[:n]
    return {
        "build": top_by("bu_exit"),
        "progress": top_by("prog", 5),
        "create": sorted(rows, key=lambda r: -(r.get("xa", 0)))[:top],
        "finish": sorted(rows, key=lambda r: -(r.get("xg", 0)))[:top],
        "press": sorted(rows, key=lambda r: -(r.get("press", 0)))[:top],
        "setpiece": sorted(rows, key=lambda r: -(r.get("corner_taken", 0) + r.get("fk_taken", 0)))[:top],
        "all": rows,
    }


def competition_benchmark(competition_id: int, season_id: int) -> dict:
    """متوسط كل فريق في البطولة كلها (لوضع الـ replay). بيتخزن على القرص كـ JSON صغير."""
    import json
    path = data.cache_dir() / f"bench_{competition_id}_{season_id}.json"
    if path.exists():
        return json.loads(path.read_text())
    shipped = __import__("pathlib").Path(__file__).resolve().parent.parent / "samples" / path.name
    if shipped.exists():
        return json.loads(shipped.read_text())
    ms = data.matches(competition_id, season_id)
    _prefetch_missing(ms)
    cache: dict = {}
    per: dict[str, list] = {}
    for m in ms:
        for t in data.home_away(m):
            per.setdefault(t, []).append(_pair_results(m, cache, t))
    out = {}
    for t, rs in per.items():
        d = metrics.derive(rs)
        out[t] = {k: v for k, v in d.items() if isinstance(v, (int, float)) and k in findings.CATALOG or k == "n"}
    path.write_text(json.dumps(out))
    return out
