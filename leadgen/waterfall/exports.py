"""Atomic CSV exports (utf-8-sig) and a compact text summary. No winner is ever chosen here."""
import os
from pathlib import Path

import pandas as pd


def _write(df, path: Path):
    tmp = path.with_suffix(".tmp")
    df.to_csv(tmp, index=False, encoding="utf-8-sig")
    os.replace(tmp, path)


def export_all(db, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    c = db.conn
    ev = pd.read_sql_query(
        "SELECT f.lead_id, p.name AS business, p.facility_type AS industry, p.industry_group AS lead_list, s.name AS source, s.kind AS source_kind, f.url, f.matched_seeds, f.attr, "
        "f.value, f.norm_value, f.match_strength, f.block_bonus, f.phone_hint, f.line_type, f.context, f.finding_id, "
        "fe.fetched_at FROM findings f JOIN sources s USING(source_id) LEFT JOIN prospects p USING(lead_id) "
        "LEFT JOIN fetches fe ON fe.fetch_id=f.fetch_id", c)
    if len(ev):
        lk = pd.read_sql_query("SELECT a.finding_id AS fid, b.attr||'='||b.value AS other FROM links l "
                               "JOIN findings a ON a.finding_id=l.finding_a JOIN findings b ON b.finding_id=l.finding_b "
                               "UNION ALL SELECT b.finding_id, a.attr||'='||a.value FROM links l "
                               "JOIN findings a ON a.finding_id=l.finding_a JOIN findings b ON b.finding_id=l.finding_b", c)
        agg = lk.groupby("fid")["other"].apply(lambda x: " | ".join(sorted(set(x))[:12])).rename("linked_findings")
        ev = ev.merge(agg, left_on="finding_id", right_index=True, how="left").drop(columns="finding_id")
    _write(ev, out / "evidence_long.csv")

    if len(ev):
        def lst(g):
            return " | ".join(f"{v} [{int(m)}]" for v, m in sorted(set(zip(g["value"], g["match_strength"]))))
        piv = ev.groupby(["lead_id", "source", "attr"]).apply(lst, include_groups=False).unstack("attr").reset_index()
        _write(piv, out / "evidence_by_source.csv")
    else:
        _write(pd.DataFrame(columns=["lead_id", "source"]), out / "evidence_by_source.csv")

    people = pd.read_sql_query(
        "SELECT a.lead_id, a.value AS person_name, GROUP_CONCAT(DISTINCT t.value) AS titles, "
        "GROUP_CONCAT(DISTINCT ph.value) AS phones, GROUP_CONCAT(DISTINCT em.value) AS emails, "
        "GROUP_CONCAT(DISTINCT s.name) AS sources, MAX(a.match_strength) AS best_strength "
        "FROM findings a JOIN sources s ON s.source_id=a.source_id "
        "LEFT JOIN links l ON (l.finding_a=a.finding_id OR l.finding_b=a.finding_id) "
        "LEFT JOIN findings t ON t.finding_id=CASE WHEN l.finding_a=a.finding_id THEN l.finding_b ELSE l.finding_a END AND t.attr='person_title' "
        "LEFT JOIN findings ph ON ph.finding_id=CASE WHEN l.finding_a=a.finding_id THEN l.finding_b ELSE l.finding_a END AND ph.attr='phone' "
        "LEFT JOIN findings em ON em.finding_id=CASE WHEN l.finding_a=a.finding_id THEN l.finding_b ELSE l.finding_a END AND em.attr='email' "
        "WHERE a.attr='person_name' GROUP BY a.lead_id, a.norm_value", c)
    _write(people, out / "people_links.csv")
    _write(pd.read_sql_query("SELECT c.*, (SELECT GROUP_CONCAT(name) FROM sources WHERE ','||c.source_ids||',' LIKE '%,'||source_id||',%') AS sources "
                             "FROM v_candidates c", c), out / "candidates.csv")
    _write(pd.read_sql_query("SELECT s.name AS source, v.attr, v.leads_with_finding FROM v_coverage v "
                             "JOIN sources s USING(source_id)", c), out / "coverage_by_source.csv")
    _write(pd.read_sql_query("SELECT * FROM dead_ends", c), out / "dead_ends.csv")
    _write(pd.read_sql_query(
        "SELECT m.fetch_id, m.lead_id, m.seed_id, m.seed_attr, m.seed_value, m.match_points, s.name AS source, fe.request "
        "FROM page_seed_matches m LEFT JOIN fetches fe ON fe.fetch_id=m.fetch_id "
        "LEFT JOIN sources s ON s.source_id=fe.source_id", c), out / "page_seed_matches.csv")
    qp = pd.read_sql_query(
        "SELECT s.name AS source, sd.attr, q.status, COALESCE(q.skip_reason,'') AS skip_reason, COUNT(*) AS n "
        "FROM query_plan q JOIN sources s USING(source_id) JOIN seeds sd ON sd.seed_id=q.seed_id "
        "GROUP BY 1,2,3,4", c)
    _write(qp, out / "query_plan_coverage.csv")

    q = db.q
    lines = [f"findings {q('SELECT COUNT(*) FROM findings')[0][0]}, fetches {q('SELECT COUNT(*) FROM fetches')[0][0]}, "
             f"dead ends {q('SELECT COUNT(*) FROM dead_ends')[0][0]}"]
    for r in q("SELECT outcome, COUNT(*) FROM fetches GROUP BY outcome"):
        lines.append(f"  fetch {r[0]}: {r[1]}")
    for r in q("SELECT attr, COUNT(DISTINCT lead_id), COUNT(DISTINCT CASE WHEN match_strength>=80 THEN lead_id END), "
               "COUNT(DISTINCT CASE WHEN n>=2 THEN lead_id END) FROM (SELECT f.*, (SELECT COUNT(DISTINCT source_id) FROM findings g "
               "WHERE g.lead_id=f.lead_id AND g.attr=f.attr AND g.norm_value=f.norm_value) AS n FROM findings f) GROUP BY attr"):
        lines.append(f"  {r[0]}: leads any {r[1]}, strength>=80 {r[2]}, 2+ sources {r[3]}")
    return "\n".join(lines)
