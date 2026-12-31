"""Live composition diagnostics and cross-game Fearless power-pool heatmap.

Provides real-time tactical checks on drafted champions (AP/AD damage split,
engage reliability, frontline durability, early tempo vs late scaling insurance,
composition identity, and concrete gap warnings) plus a 5-role Fearless pool
depletion heatmap across both teams.
"""
from __future__ import annotations

from fearless.analysis.pools import comfort_pool
from fearless.config import ROLES
from fearless.store import Store

# Tactical metadata for pro LoL champions (public game-knowledge attributes, no GRID data).
# Fields: damage ("AD" | "AP" | "mixed" | "utility"), engage (0-3), frontline (0-3),
# early (0-3), late (0-3), tags (tactical archetypes).
CHAMPION_PROFILES: dict[str, dict] = {
    # Top
    "Rumble": {"damage": "AP", "engage": 2, "frontline": 1, "early": 3, "late": 2, "tags": ["teamfight", "lane-prio"]},
    "Ambessa": {"damage": "AD", "engage": 2, "frontline": 2, "early": 2, "late": 3, "tags": ["skirmish", "dive"]},
    "Jayce": {"damage": "AD", "engage": 0, "frontline": 0, "early": 3, "late": 2, "tags": ["poke", "lane-prio"]},
    "K'Sante": {"damage": "AD", "engage": 2, "frontline": 3, "early": 1, "late": 3, "tags": ["frontline", "peel", "teamfight"]},
    "Sion": {"damage": "AD", "engage": 2, "frontline": 3, "early": 1, "late": 3, "tags": ["frontline", "teamfight"]},
    "Gwen": {"damage": "AP", "engage": 1, "frontline": 1, "early": 1, "late": 3, "tags": ["scaling", "split"]},
    "Gnar": {"damage": "AD", "engage": 3, "frontline": 2, "early": 2, "late": 2, "tags": ["engage", "teamfight", "split"]},
    "Renekton": {"damage": "AD", "engage": 2, "frontline": 2, "early": 3, "late": 1, "tags": ["skirmish", "lane-prio", "dive"]},
    "Ornn": {"damage": "mixed", "engage": 3, "frontline": 3, "early": 1, "late": 3, "tags": ["engage", "frontline", "scaling"]},
    "Aatrox": {"damage": "AD", "engage": 1, "frontline": 2, "early": 2, "late": 2, "tags": ["skirmish", "teamfight"]},
    "Jax": {"damage": "mixed", "engage": 2, "frontline": 2, "early": 1, "late": 3, "tags": ["split", "scaling", "skirmish"]},
    "Gragas": {"damage": "AP", "engage": 2, "frontline": 2, "early": 2, "late": 2, "tags": ["engage", "peel", "teamfight"]},
    "Camille": {"damage": "AD", "engage": 2, "frontline": 1, "early": 2, "late": 3, "tags": ["pick", "split"]},
    "Kennen": {"damage": "AP", "engage": 3, "frontline": 0, "early": 2, "late": 2, "tags": ["engage", "teamfight"]},
    "Aurora": {"damage": "AP", "engage": 2, "frontline": 0, "early": 2, "late": 3, "tags": ["teamfight", "skirmish"]},
    # Jungle
    "Xin Zhao": {"damage": "AD", "engage": 2, "frontline": 2, "early": 3, "late": 1, "tags": ["skirmish", "dive"]},
    "Vi": {"damage": "AD", "engage": 3, "frontline": 2, "early": 2, "late": 2, "tags": ["pick", "engage", "dive"]},
    "Sejuani": {"damage": "AP", "engage": 3, "frontline": 3, "early": 2, "late": 2, "tags": ["engage", "frontline", "peel"]},
    "Wukong": {"damage": "AD", "engage": 3, "frontline": 2, "early": 2, "late": 2, "tags": ["engage", "teamfight", "skirmish"]},
    "Pantheon": {"damage": "AD", "engage": 2, "frontline": 1, "early": 3, "late": 1, "tags": ["pick", "skirmish"]},
    "Skarner": {"damage": "AD", "engage": 3, "frontline": 3, "early": 2, "late": 2, "tags": ["engage", "frontline", "pick"]},
    "Maokai": {"damage": "AP", "engage": 3, "frontline": 3, "early": 2, "late": 2, "tags": ["engage", "frontline", "teamfight"]},
    "Naafiri": {"damage": "AD", "engage": 1, "frontline": 1, "early": 2, "late": 2, "tags": ["pick", "skirmish"]},
    "Viego": {"damage": "AD", "engage": 1, "frontline": 1, "early": 2, "late": 3, "tags": ["skirmish", "scaling"]},
    "Lee Sin": {"damage": "AD", "engage": 2, "frontline": 1, "early": 3, "late": 1, "tags": ["pick", "skirmish"]},
    "Nocturne": {"damage": "AD", "engage": 3, "frontline": 1, "early": 2, "late": 1, "tags": ["pick", "dive"]},
    "Nidalee": {"damage": "AP", "engage": 0, "frontline": 0, "early": 3, "late": 1, "tags": ["poke", "skirmish"]},
    "Zyra": {"damage": "AP", "engage": 1, "frontline": 0, "early": 2, "late": 2, "tags": ["poke", "teamfight"]},
    "Ivern": {"damage": "utility", "engage": 1, "frontline": 1, "early": 2, "late": 3, "tags": ["peel", "scaling"]},
    "Jarvan IV": {"damage": "AD", "engage": 3, "frontline": 2, "early": 3, "late": 1, "tags": ["engage", "dive", "teamfight"]},
    # Mid
    "Azir": {"damage": "AP", "engage": 2, "frontline": 0, "early": 1, "late": 3, "tags": ["scaling", "teamfight"]},
    "Taliyah": {"damage": "AP", "engage": 2, "frontline": 0, "early": 2, "late": 2, "tags": ["pick", "teamfight"]},
    "Ahri": {"damage": "AP", "engage": 2, "frontline": 0, "early": 2, "late": 2, "tags": ["pick", "skirmish"]},
    "Viktor": {"damage": "AP", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["scaling", "poke", "teamfight"]},
    "Yone": {"damage": "mixed", "engage": 2, "frontline": 1, "early": 1, "late": 3, "tags": ["dive", "scaling", "split"]},
    "Ryze": {"damage": "AP", "engage": 1, "frontline": 1, "early": 1, "late": 3, "tags": ["scaling", "split", "pick"]},
    "Sylas": {"damage": "AP", "engage": 2, "frontline": 1, "early": 2, "late": 2, "tags": ["skirmish", "dive"]},
    "Orianna": {"damage": "AP", "engage": 2, "frontline": 0, "early": 2, "late": 3, "tags": ["teamfight", "scaling"]},
    "LeBlanc": {"damage": "AP", "engage": 1, "frontline": 0, "early": 3, "late": 1, "tags": ["pick", "skirmish"]},
    "Akali": {"damage": "AP", "engage": 1, "frontline": 0, "early": 2, "late": 2, "tags": ["dive", "skirmish"]},
    "Galio": {"damage": "AP", "engage": 3, "frontline": 2, "early": 2, "late": 2, "tags": ["engage", "peel", "teamfight"]},
    "Syndra": {"damage": "AP", "engage": 1, "frontline": 0, "early": 2, "late": 3, "tags": ["pick", "scaling"]},
    "Corki": {"damage": "mixed", "engage": 0, "frontline": 0, "early": 2, "late": 3, "tags": ["poke", "scaling"]},
    "Tristana": {"damage": "AD", "engage": 0, "frontline": 0, "early": 2, "late": 3, "tags": ["scaling", "lane-prio"]},
    # Bottom
    "Ezreal": {"damage": "mixed", "engage": 0, "frontline": 0, "early": 2, "late": 2, "tags": ["poke", "lane-prio"]},
    "Varus": {"damage": "mixed", "engage": 2, "frontline": 0, "early": 3, "late": 2, "tags": ["poke", "pick", "lane-prio"]},
    "Kai'Sa": {"damage": "mixed", "engage": 1, "frontline": 0, "early": 1, "late": 3, "tags": ["dive", "scaling"]},
    "Miss Fortune": {"damage": "AD", "engage": 0, "frontline": 0, "early": 2, "late": 2, "tags": ["teamfight", "lane-prio"]},
    "Jhin": {"damage": "AD", "engage": 1, "frontline": 0, "early": 2, "late": 2, "tags": ["pick", "poke"]},
    "Ashe": {"damage": "AD", "engage": 2, "frontline": 0, "early": 3, "late": 2, "tags": ["pick", "lane-prio"]},
    "Xayah": {"damage": "AD", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["peel", "scaling", "teamfight"]},
    "Lucian": {"damage": "AD", "engage": 0, "frontline": 0, "early": 3, "late": 1, "tags": ["lane-prio", "skirmish"]},
    "Zeri": {"damage": "AD", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["scaling", "teamfight"]},
    "Jinx": {"damage": "AD", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["scaling", "teamfight"]},
    "Aphelios": {"damage": "AD", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["scaling", "teamfight"]},
    "Kalista": {"damage": "AD", "engage": 1, "frontline": 0, "early": 3, "late": 1, "tags": ["lane-prio", "skirmish"]},
    "Caitlyn": {"damage": "AD", "engage": 0, "frontline": 0, "early": 3, "late": 2, "tags": ["poke", "lane-prio"]},
    "Smolder": {"damage": "mixed", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["scaling", "poke"]},
    # Support
    "Rell": {"damage": "utility", "engage": 3, "frontline": 3, "early": 2, "late": 2, "tags": ["engage", "frontline", "teamfight"]},
    "Rakan": {"damage": "utility", "engage": 3, "frontline": 1, "early": 2, "late": 2, "tags": ["engage", "peel", "teamfight"]},
    "Alistar": {"damage": "utility", "engage": 3, "frontline": 3, "early": 2, "late": 2, "tags": ["engage", "frontline", "peel"]},
    "Nautilus": {"damage": "utility", "engage": 3, "frontline": 2, "early": 3, "late": 1, "tags": ["engage", "pick", "frontline"]},
    "Leona": {"damage": "utility", "engage": 3, "frontline": 3, "early": 2, "late": 2, "tags": ["engage", "frontline", "pick"]},
    "Braum": {"damage": "utility", "engage": 1, "frontline": 3, "early": 2, "late": 2, "tags": ["peel", "frontline"]},
    "Neeko": {"damage": "AP", "engage": 3, "frontline": 0, "early": 3, "late": 2, "tags": ["engage", "lane-prio", "teamfight"]},
    "Poppy": {"damage": "AD", "engage": 2, "frontline": 2, "early": 2, "late": 2, "tags": ["peel", "frontline", "pick"]},
    "Thresh": {"damage": "utility", "engage": 2, "frontline": 1, "early": 2, "late": 2, "tags": ["pick", "peel"]},
    "Lulu": {"damage": "utility", "engage": 0, "frontline": 0, "early": 2, "late": 3, "tags": ["peel", "scaling"]},
    "Milio": {"damage": "utility", "engage": 0, "frontline": 0, "early": 1, "late": 3, "tags": ["peel", "scaling"]},
    "Karma": {"damage": "AP", "engage": 0, "frontline": 0, "early": 3, "late": 2, "tags": ["poke", "lane-prio", "peel"]},
    "Renata Glasc": {"damage": "utility", "engage": 1, "frontline": 0, "early": 2, "late": 3, "tags": ["peel", "teamfight"]},
}

_DEFAULT_PROFILE = {"damage": "mixed", "engage": 1, "frontline": 1, "early": 2, "late": 2, "tags": []}


def champion_profile(champ: str) -> dict:
    return CHAMPION_PROFILES.get(champ, _DEFAULT_PROFILE)


def analyze_composition(picks: list[str]) -> dict:
    """Analyze a partial or complete 1-5 champion composition."""
    n = len(picks)
    if n == 0:
        return {
            "count": 0,
            "ap_pct": 50,
            "ad_pct": 50,
            "damage_label": "Pending",
            "engage": 0,
            "frontline": 0,
            "early": 0,
            "late": 0,
            "identity": "Draft in progress",
            "warnings": [],
        }

    ap_w = 0.0
    ad_w = 0.0
    engage_sum = 0
    front_sum = 0
    early_sum = 0
    late_sum = 0
    tag_counts: dict[str, int] = {}

    for champ in picks:
        prof = champion_profile(champ)
        dmg = prof["damage"]
        if dmg == "AP":
            ap_w += 1.0
        elif dmg == "AD":
            ad_w += 1.0
        elif dmg == "mixed":
            ap_w += 0.5
            ad_w += 0.5
        else:
            ap_w += 0.15
            ad_w += 0.15
        engage_sum += int(prof["engage"])
        front_sum += int(prof["frontline"])
        early_sum += int(prof["early"])
        late_sum += int(prof["late"])
        for tag in prof["tags"]:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1

    dmg_total = ap_w + ad_w
    ap_pct = round(100 * ap_w / dmg_total) if dmg_total > 0 else 50
    ad_pct = 100 - ap_pct

    # Normalize scores to 0-100 on a 5-champ scale (scaled smoothly for partial drafts)
    engage = min(100, round(100 * engage_sum / 9.0))
    frontline = min(100, round(100 * front_sum / 8.0))
    early = min(100, round(100 * early_sum / (n * 3.0)))
    late = min(100, round(100 * late_sum / (n * 3.0)))

    if n < 3:
        damage_label = "Building"
    elif ad_pct >= 78:
        damage_label = "AD-Heavy"
    elif ap_pct >= 78:
        damage_label = "AP-Heavy"
    else:
        damage_label = "Balanced"

    # Composition identity
    top_tags = sorted(tag_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    top_tag = top_tags[0][0] if top_tags else ""
    if n < 2:
        identity = "Opening Draft"
    elif engage >= 65 and tag_counts.get("teamfight", 0) >= 2:
        identity = "Hard Engage & Teamfight"
    elif tag_counts.get("pick", 0) >= 2 and early >= 65:
        identity = "Pick & Early Skirmish"
    elif tag_counts.get("poke", 0) >= 2:
        identity = "Poke & Siege"
    elif late >= 75 and tag_counts.get("scaling", 0) >= 2:
        identity = "Late-Game Scaling"
    elif early >= 75:
        identity = "Early Tempo Snowball"
    elif top_tag == "peel":
        identity = "Protect-the-Carry"
    else:
        identity = "Balanced Front-to-Back"

    # Actionable coaching gap warnings
    warnings: list[dict] = []
    if n >= 3 and ad_pct >= 78:
        warnings.append({
            "severity": "high" if n >= 4 else "medium",
            "code": "FULL_AD",
            "text": f"AD-heavy profile ({ad_pct}% AD) — enemy frontline can stack armor cheaply.",
        })
    elif n >= 3 and ap_pct >= 78:
        warnings.append({
            "severity": "high" if n >= 4 else "medium",
            "code": "FULL_AP",
            "text": f"AP-heavy profile ({ap_pct}% AP) — vulnerable to early MR itemization.",
        })
    if n >= 4 and engage < 35:
        warnings.append({
            "severity": "high" if n == 5 else "medium",
            "code": "LOW_ENGAGE",
            "text": "No reliable primary engage — difficult to force neutral objectives.",
        })
    if n >= 4 and frontline < 30:
        warnings.append({
            "severity": "high" if n == 5 else "medium",
            "code": "LOW_FRONTLINE",
            "text": "Thin frontline — backline carries are exposed to dive and flank angles.",
        })
    if n >= 4 and late < 45 and early < 65:
        warnings.append({
            "severity": "medium",
            "code": "LOW_INSURANCE",
            "text": "Low late-game insurance without dominant early tempo — narrow mid-game window.",
        })
    elif n == 5 and late < 48:
        warnings.append({
            "severity": "low",
            "code": "TIMER_COMP",
            "text": "Early-game timer comp — must convert pre-20m objective leads before enemy outscales.",
        })

    return {
        "count": n,
        "ap_pct": ap_pct,
        "ad_pct": ad_pct,
        "damage_label": damage_label,
        "engage": engage,
        "frontline": frontline,
        "early": early,
        "late": late,
        "identity": identity,
        "warnings": warnings,
    }


def comp_matchup(blue_picks: list[str], red_picks: list[str]) -> dict:
    """Compare Blue and Red compositions and produce concise matchup edges."""
    blue = analyze_composition(blue_picks)
    red = analyze_composition(red_picks)
    edges: list[str] = []
    if blue["count"] >= 2 and red["count"] >= 2:
        early_diff = blue["early"] - red["early"]
        late_diff = blue["late"] - red["late"]
        eng_diff = blue["engage"] - red["engage"]
        if abs(early_diff) >= 12:
            edges.append(f"{'Blue' if early_diff > 0 else 'Red'} holds early tempo edge (+{abs(early_diff)})")
        if abs(late_diff) >= 12:
            edges.append(f"{'Blue' if late_diff > 0 else 'Red'} holds late-game scaling insurance (+{abs(late_diff)})")
        if abs(eng_diff) >= 20:
            edges.append(f"{'Blue' if eng_diff > 0 else 'Red'} controls objective engage (+{abs(eng_diff)})")
    return {"blue": blue, "red": red, "edges": edges}


def fearless_pool_heatmap(
    store: Store,
    team_a_id: str,
    team_b_id: str,
    pools_a: list[dict],
    pools_b: list[dict],
    locked_a: set[str],
    locked_b: set[str],
    banned: set[str],
    picked: set[str] | None = None,
) -> dict:
    """Build a 5-role x 2-team heatmap after locks, current bans and picks."""
    picked = picked or set()
    by_role_a = {p["role"]: p for p in pools_a}
    by_role_b = {p["role"]: p for p in pools_b}
    rows = []
    for role in ROLES:
        cells = {}
        for key, tid, by_role, locked in (
            ("team_a", team_a_id, by_role_a, locked_a),
            ("team_b", team_b_id, by_role_b, locked_b),
        ):
            info = by_role.get(role) or {"player": "?", "champions": []}
            champs = comfort_pool(info)
            rem = [c for c in champs if c["champion"] not in locked and c["champion"] not in banned and c["champion"] not in picked]
            locked_here = [c["champion"] for c in champs if c["champion"] in locked]
            banned_here = [c["champion"] for c in champs if c["champion"] in banned and c["champion"] not in locked]
            power_rem = [
                c["champion"] for c in rem
                if c.get("games", 0) >= 3 or (c.get("games", 0) > 0 and c.get("wins", 0) / c["games"] >= 0.55)
            ]
            n_rem = len(rem)
            if n_rem == 0:
                risk = "choked"
            elif n_rem == 1:
                risk = "critical"
            elif n_rem == 2:
                risk = "thin"
            else:
                risk = "safe"
            cells[key] = {
                "team_id": tid,
                "player": str(info.get("player", "?")).strip(),
                "total_comfort": len(champs),
                "remaining_comfort": n_rem,
                "locked_count": len(locked_here),
                "banned_count": len(banned_here),
                "power_remaining": power_rem[:4],
                "remaining_champs": [c["champion"] for c in rem[:6]],
                "pinch_risk": risk,
            }
        rows.append({"role": role, **cells})
    return {
        "team_a_name": store.team_name(team_a_id).strip(),
        "team_b_name": store.team_name(team_b_id).strip(),
        "rows": rows,
    }
