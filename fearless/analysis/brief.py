"""One-click Pre-Match Scouting Brief exporter (Markdown & JSON)."""
from __future__ import annotations

from fearless.analysis.macro import macro_profile
from fearless.analysis.shift import late_series_shift
from fearless.analysis.tendencies import tendencies


def build_brief_data(store, snap: dict) -> dict:
    """Assemble structured pre-match scouting brief data from a live series snapshot."""
    s = snap["series"]
    opp = snap["team_b"]
    us = snap["team_a"]
    tend = tendencies(store, opp["team_id"])
    t_all = tend.get("all", {})
    macro = macro_profile(store, opp["team_id"])
    ban_priorities = [
        {
            "champion": row["champion"],
            "phase1_bans": row["count"],
            "n": row["n"],
            "rate": round(row["rate"] or 0.0, 3),
        }
        for row in t_all.get("bans_phase_1", [])[:6]
    ]
    top_picks = [
        {
            "champion": row["champion"],
            "count": row["count"],
            "n": row["n"],
            "rate": round(row["rate"] or 0.0, 3),
        }
        for row in t_all.get("picks", [])[:6]
    ]
    return {
        "title": f"Fearless Room Scouting Brief — {us['name']} vs {opp['name']}",
        "source": snap["source"],
        "series": {
            "id": s["id"],
            "best_of": s["best_of"],
            "mode": s["mode"],
            "current_game": snap["game_number"],
            "our_team": us["name"],
            "our_side": us["side"],
            "opponent": opp["name"],
            "opponent_side": opp["side"],
        },
        "win_estimate": {
            "team_a_win": round(snap["win"]["team_a_win"], 4),
            "blue_win": round(snap["win"]["blue_win"], 4),
            "interval": [round(snap["win"]["low"], 4), round(snap["win"]["high"], 4)],
        },
        "sample": tend.get("sample", {}),
        "ban_priorities": ban_priorities,
        "opponent_top_picks": top_picks,
        "opponent_side_splits": t_all.get("sides", {}),
        "opponent_macro": macro,
        "opponent_picks_still_open": snap.get("opponent_outlook"),
        "late_series_shift": late_series_shift(store, opp["team_id"], "3+"),
        "draft_complete": "next_step" in snap and snap["next_step"] is None,
        "composition": snap.get("comp", {}),
        "pool_heatmap": snap.get("heatmap", {}),
        "how_to_win": snap.get("cards", []),
        "fearless_vault": snap.get("fearless_locked", []),
        "notes": s.get("notes", {}),
    }


def scouting_sections(brief: dict) -> list[tuple[str, list[str]]]:
    """Format the observed scouting evidence shared by the brief exports."""
    sections = []
    outlook = brief.get("opponent_picks_still_open")
    if outlook is not None and not brief.get("draft_complete", False):
        rows = outlook.get("rows", [])
        lines = []
        if rows:
            lines.append(f"Historical picks from the {outlook['basis']} game bucket (n={outlook['n']}); 95% intervals.")
            for row in rows:
                lines.append(f"{row['champion']} ({row['role']}): {row['count']}/{row['n']} ({round(row['rate'] * 100)}%) "
                             f"(95% interval {round(row['ci_low'] * 100)}%–{round(row['ci_high'] * 100)}%)"
                             + (" · Small sample" if row.get("low_sample") else ""))
        else:
            lines.append(outlook.get("reason") or "No historical picks are available.")
        sections.append(("Opponent Picks Still Open", lines))

    shift = brief.get("late_series_shift")
    if shift is not None:
        sample = shift["sample"]
        lines = ["Observed history, not evidence of cause.",
                 f"Games 3–5 vs Game 1: {sample['series']} series matched; "
                 f"{sample['game1_games']} Game 1 games and {sample['later_games']} later games. "
                 f"{sample['rules_summary']}" + (" Small sample." if sample.get("low_sample") else "")]
        if shift.get("reason"):
            lines.append(shift["reason"])
        for label, key in (("Picked more often late", "picks_positive"),
                           ("Picked less often late", "picks_negative"),
                           ("Phase-1 ban changes", "bans_phase_1")):
            changes = shift.get(key, [])
            text = "; ".join(
                f"{r['champion']}: {r['game1_count']}/{sample['game1_games']} → "
                f"{r['later_count']}/{sample['later_games']} ({r['delta_pp']:+.1f} pts)"
                for r in changes
            ) or "None in this sample"
            lines.append(f"{label}: {text}.")
        pivot_sample = shift["pivot_sample"]
        lines.append(f"Role pivots: after the usual role pick was selected earlier in the series; "
                     f"{pivot_sample['games']} games across {pivot_sample['series']} series. "
                     f"{pivot_sample['rules_summary']}" + (" Small sample." if pivot_sample.get("low_sample") else ""))
        pivots = shift.get("role_pivots", [])
        if pivots:
            for row in pivots:
                replacements = ", ".join(f"{r['champion']} {r['count']}/{row['n']}" for r in row["replacements"])
                lines.append(f"{row['role']} (usual: {row['from']}): {replacements}"
                             + (" · Small sample" if row.get("low_sample") else ""))
        else:
            lines.append("No observed role pivots." if not pivot_sample["games"] else
                         "No roles have at least 3 observed games.")
        sections.append(("Late-Series Shift & Role Pivots", lines))
    return sections


def render_brief_markdown(brief: dict) -> str:
    """Render a clean, coach-ready Markdown scouting brief."""
    s = brief["series"]
    w = brief["win_estimate"]
    sample = brief.get("sample", {})
    lines = [
        f"# {brief['title']}",
        "",
        f"- **Format:** Bo{s['best_of']} ({s['mode'].upper()} Fearless) · **Game {s['current_game']}**",
        f"- **Sides:** {s['our_team']} ({s['our_side'].upper()}) vs {s['opponent']} ({s['opponent_side'].upper()})",
        f"- **Data source:** {brief['source']} (opponent sample: {sample.get('games', 0)} games / {sample.get('series', 0)} series)",
        f"- **Directional draft estimate ({s['our_team']}):** {round(w['team_a_win'] * 100)}% "
        f"(Blue 80% bootstrap band: {round(w['interval'][0] * 100)}%–{round(w['interval'][1] * 100)}%)",
        "",
        "## 1. Opponent Ban Priorities & Side Splits",
    ]
    sides = brief.get("opponent_side_splits", {})
    for side in ("blue", "red"):
        st = sides.get(side)
        if st and st.get("n", 0) > 0:
            wins = st.get("count", 0)
            n = st.get("n", 0)
            r = round((st.get("rate") or 0.0) * 100)
            lines.append(f"- **{side.capitalize()} side:** {wins}W–{n - wins}L ({r}%, n={n})")
    bans = brief.get("ban_priorities", [])
    if bans:
        lines.append("- **Opponent Phase-1 Bans:** " + ", ".join(
            f"{b['champion']} ({b['phase1_bans']}/{b['n']}, {round(b['rate'] * 100)}%)" for b in bans
        ))
    picks = brief.get("opponent_top_picks", [])
    if picks:
        lines.append("- **Opponent Most Picked:** " + ", ".join(
            f"{p['champion']} ({p['count']}/{p['n']}, {round(p['rate'] * 100)}%)" for p in picks
        ))

    for heading, items in scouting_sections(brief):
        lines.extend(["", f"## {heading}"])
        lines.extend(f"- {item}" for item in items)

    lines.extend(["", "## 2. Fearless Pool Depth & Role Pinch Alerts"])
    hm = brief.get("pool_heatmap", {})
    for row in hm.get("rows", []):
        oa = row["team_a"]
        ob = row["team_b"]
        open_txt = ", ".join(ob["remaining_champs"][:4]) if ob["remaining_champs"] else "CHOKED"
        lines.append(
            f"- **{row['role'].upper()}** — "
            f"{s['our_team']} ({oa['player']}): {oa['remaining_comfort']}/{oa['total_comfort']} [{oa['pinch_risk'].upper()}] | "
            f"{s['opponent']} ({ob['player']}): {ob['remaining_comfort']}/{ob['total_comfort']} [{ob['pinch_risk'].upper()}] "
            f"(open: {open_txt})"
        )

    lines.extend(["", "## 3. Live Composition Diagnostics"])
    comp = brief.get("composition", {})
    for side_key in ("blue", "red"):
        c = comp.get(side_key)
        if c:
            lines.append(
                f"- **{side_key.upper()} ({c['identity']}):** "
                f"{c['ap_pct']}% AP / {c['ad_pct']}% AD · Engage {c['engage']}/100 · "
                f"Frontline {c['frontline']}/100 · Early {c['early']}/100 · Late {c['late']}/100"
            )
            for warn in c.get("warnings", []):
                lines.append(f"  - [{warn['severity'].upper()}] {warn['text']}")
    for edge in comp.get("edges", []):
        lines.append(f"- **Matchup edge:** {edge}")

    lines.extend(["", "## 4. Data-Backed How-to-Win Cards"])
    cards = brief.get("how_to_win", [])
    if cards:
        for c in cards:
            lines.append(f"- **{c['title']}:** {c.get('text', '')} *({c.get('evidence', '')})*")
    else:
        lines.append("- No significant cards for current sample.")

    lines.extend(["", "## 5. Fearless Vault & Coach Notes"])
    vault = brief.get("fearless_vault", [])
    lines.append(f"- **Locked champions ({len(vault)}):** " + (", ".join(vault) if vault else "None yet"))
    notes_map = brief.get("notes") or {}
    if isinstance(notes_map, dict):
        non_empty = [(k, v) for k, v in notes_map.items() if str(v).strip()]
        if non_empty:
            lines.append("")
            lines.append("### Coach Notes")
            for k, v in non_empty:
                lines.append(f"- **{k}:** {str(v).strip()}")

    return "\n".join(lines) + "\n"
