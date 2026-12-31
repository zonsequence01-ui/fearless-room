/* Fearless Room — Zero-Backend Static Web Demo Engine (GitHub Pages)
 * Runs 100% client-side on the synthetic demo league (0 GRID data).
 */
(function () {
  const ROLES = ["top", "jungle", "mid", "bottom", "support"];
  const DRAFT_ORDER = [
    ["blue", "ban"], ["red", "ban"], ["blue", "ban"], ["red", "ban"], ["blue", "ban"], ["red", "ban"],
    ["blue", "pick"], ["red", "pick"], ["red", "pick"], ["blue", "pick"], ["blue", "pick"], ["red", "pick"],
    ["red", "ban"], ["blue", "ban"], ["red", "ban"], ["blue", "ban"],
    ["red", "pick"], ["blue", "pick"], ["blue", "pick"], ["red", "pick"],
  ];
  const DEFAULT_PROF = { damage: "mixed", engage: 1, frontline: 1, early: 2, late: 2, tags: [] };

  let BUNDLE = null;
  let CHAMP_IDX = {};
  const SERIES = {};
  let NEXT_ID = 1;

  function teamName(tid) {
    const t = BUNDLE.teams.find((x) => x.team_id === tid);
    return t ? t.name.trim() : tid;
  }

  function sideOf(ss, tid, gn) {
    const g1 = ss.a_side_game1;
    const baseA = gn % 2 === 1 ? g1 : (g1 === "blue" ? "red" : "blue");
    const aSide = ss.side_overrides[gn] || baseA;
    if (tid === ss.team_a) return aSide;
    return aSide === "blue" ? "red" : "blue";
  }

  function teamOnSide(ss, side, gn) {
    return sideOf(ss, ss.team_a, gn) === side ? ss.team_a : ss.team_b;
  }

  function fearlessLocked(ss, gn, forTeam = null) {
    if (ss.mode === "off") return [];
    const seen = new Set();
    const out = [];
    for (let i = 0; i < gn - 1; i++) {
      for (const a of ss.games[i]) {
        if (a.kind !== "pick") continue;
        if (ss.mode === "soft" && forTeam && a.team_id !== forTeam) continue;
        if (!seen.has(a.champion)) {
          seen.add(a.champion);
          out.push(a.champion);
        }
      }
    }
    return out;
  }

  function fearlessVault(ss, gn) {
    const out = [];
    for (let i = 0; i < gn - 1; i++) {
      for (const a of ss.games[i]) {
        if (a.kind === "pick") out.push({ champion: a.champion, game_number: i + 1, team_id: a.team_id, team_name: teamName(a.team_id) });
      }
    }
    return out;
  }

  function bansInGame(ss, gn) {
    return ss.games[gn - 1].filter((a) => a.kind === "ban").map((a) => a.champion);
  }

  function picksInGame(ss, gn, tid = null) {
    return ss.games[gn - 1].filter((a) => a.kind === "pick" && (!tid || a.team_id === tid)).map((a) => a.champion);
  }

  function unavailable(ss, gn) {
    const out = {};
    const step = nextStep(ss, gn);
    const forTeam = ss.mode === "soft" && step ? step.team_id : null;
    for (const v of fearlessVault(ss, gn)) {
      if (ss.mode === "soft" && forTeam && v.team_id !== forTeam) continue;
      if (ss.mode !== "off") out[v.champion] = "Fearless G" + v.game_number + " (" + v.team_name + ")";
    }
    for (const a of ss.games[gn - 1]) {
      out[a.champion] = a.kind === "ban" ? "Banned G" + gn : "Picked G" + gn;
    }
    return out;
  }

  function nextStep(ss, gn) {
    const idx = ss.games[gn - 1].length;
    if (idx >= DRAFT_ORDER.length) return null;
    const [side, kind] = DRAFT_ORDER[idx];
    return { index: idx + 1, side, kind, team_id: teamOnSide(ss, side, gn) };
  }

  function applyAction(ss, champ, gn) {
    gn = gn || ss.current;
    const step = nextStep(ss, gn);
    if (!step) throw new Error("Draft for this game is complete");
    const locked = new Set(fearlessLocked(ss, gn, ss.mode === "soft" ? step.team_id : null));
    if (locked.has(champ)) throw new Error(champ + " is Fearless-locked from an earlier game");
    if (ss.games[gn - 1].some((a) => a.champion === champ)) throw new Error(champ + " was already picked or banned in this game");
    ss.games[gn - 1].push({ seq: step.index, kind: step.kind, side: step.side, team_id: step.team_id, champion: champ });
  }

  function poolDepth(pools, lockedSet, bannedSet, pickedSet = new Set()) {
    return comfortPools(pools).map((p) => {
      const lost = p.champions.filter((c) => lockedSet.has(c.champion)).map((c) => c.champion);
      const banned = p.champions.filter((c) => !lockedSet.has(c.champion) && bannedSet.has(c.champion)).map((c) => c.champion);
      const picked = p.champions.filter((c) => !lockedSet.has(c.champion) && !bannedSet.has(c.champion) && pickedSet.has(c.champion)).map((c) => c.champion);
      const rem = p.champions.filter((c) => !lockedSet.has(c.champion) && !bannedSet.has(c.champion) && !pickedSet.has(c.champion)).map((c) => c.champion);
      const n = rem.length;
      return {
        player_id: p.player_id, player: p.player, role: p.role,
        comfort_total: p.champions.length, available_count: n,
        available: rem, lost_to_fearless: lost, banned_now: banned, picked_now: picked,
        level: n <= 1 ? "critical" : n === 2 ? "thin" : "ok",
      };
    });
  }

  function comfortPools(pools) {
    return pools.map((p) => {
      const total = p.champions.reduce((sum, c) => sum + c.games, 0) || 1;
      const champions = [];
      let games = 0;
      for (const c of p.champions) {
        if (c.games < 2 || champions.length >= 6) break;
        champions.push(c); games += c.games;
        if (games / total >= 0.7 && champions.length >= 3) break;
      }
      return { ...p, champions };
    });
  }

  function analyzeComp(picks) {
    const n = picks.length;
    if (!n) return { count: 0, ap_pct: 50, ad_pct: 50, damage_label: "Pending", engage: 0, frontline: 0, early: 0, late: 0, identity: "Draft in progress", warnings: [] };
    let ap = 0, ad = 0, eng = 0, fr = 0, ea = 0, la = 0;
    const tags = {};
    for (const c of picks) {
      const p = BUNDLE.profiles[c] || DEFAULT_PROF;
      if (p.damage === "AP") ap += 1;
      else if (p.damage === "AD") ad += 1;
      else if (p.damage === "mixed") { ap += 0.5; ad += 0.5; }
      else { ap += 0.15; ad += 0.15; }
      eng += p.engage; fr += p.frontline; ea += p.early; la += p.late;
      for (const t of p.tags || []) tags[t] = (tags[t] || 0) + 1;
    }
    const ap_pct = ap + ad > 0 ? Math.round((100 * ap) / (ap + ad)) : 50;
    const ad_pct = 100 - ap_pct;
    const engage = Math.min(100, Math.round((100 * eng) / 9));
    const frontline = Math.min(100, Math.round((100 * fr) / 8));
    const early = Math.min(100, Math.round((100 * ea) / (n * 3)));
    const late = Math.min(100, Math.round((100 * la) / (n * 3)));
    const damage_label = n < 3 ? "Building" : ad_pct >= 78 ? "AD-Heavy" : ap_pct >= 78 ? "AP-Heavy" : "Balanced";
    let identity = "Balanced Front-to-Back";
    if (n < 2) identity = "Opening Draft";
    else if (engage >= 65 && (tags.teamfight || 0) >= 2) identity = "Hard Engage & Teamfight";
    else if ((tags.pick || 0) >= 2 && early >= 65) identity = "Pick & Early Skirmish";
    else if ((tags.poke || 0) >= 2) identity = "Poke & Siege";
    else if (late >= 75 && (tags.scaling || 0) >= 2) identity = "Late-Game Scaling";
    else if (early >= 75) identity = "Early Tempo Snowball";
    else if ((tags.peel || 0) >= 2) identity = "Protect-the-Carry";
    const warnings = [];
    if (n >= 3 && ad_pct >= 78) warnings.push({ severity: n >= 4 ? "high" : "medium", code: "FULL_AD", text: "AD-heavy profile (" + ad_pct + "% AD) — enemy frontline can stack armor cheaply." });
    else if (n >= 3 && ap_pct >= 78) warnings.push({ severity: n >= 4 ? "high" : "medium", code: "FULL_AP", text: "AP-heavy profile (" + ap_pct + "% AP) — vulnerable to early MR itemization." });
    if (n >= 4 && engage < 35) warnings.push({ severity: n === 5 ? "high" : "medium", code: "LOW_ENGAGE", text: "No reliable primary engage — difficult to force neutral objectives." });
    if (n >= 4 && frontline < 30) warnings.push({ severity: n === 5 ? "high" : "medium", code: "LOW_FRONTLINE", text: "Thin frontline — backline carries are exposed to dive and flank angles." });
    if (n >= 4 && late < 45 && early < 65) warnings.push({ severity: "medium", code: "LOW_INSURANCE", text: "Low late-game insurance without dominant early tempo — narrow mid-game window." });
    else if (n === 5 && late < 48) warnings.push({ severity: "low", code: "TIMER_COMP", text: "Early-game timer comp — must convert pre-20m objective leads before enemy outscales." });
    return { count: n, ap_pct, ad_pct, damage_label, engage, frontline, early, late, identity, warnings };
  }

  function compMatchup(bp, rp) {
    const blue = analyzeComp(bp), red = analyzeComp(rp), edges = [];
    if (blue.count >= 2 && red.count >= 2) {
      const ed = blue.early - red.early, ld = blue.late - red.late, gd = blue.engage - red.engage;
      if (Math.abs(ed) >= 12) edges.push((ed > 0 ? "Blue" : "Red") + " holds early tempo edge (+" + Math.abs(ed) + ")");
      if (Math.abs(ld) >= 12) edges.push((ld > 0 ? "Blue" : "Red") + " holds late-game scaling insurance (+" + Math.abs(ld) + ")");
      if (Math.abs(gd) >= 20) edges.push((gd > 0 ? "Blue" : "Red") + " controls objective engage (+" + Math.abs(gd) + ")");
    }
    return { blue, red, edges };
  }

  function buildHeatmap(ss, gn, blockA, blockB) {
    const la = new Set(blockA.fearless_locked), lb = new Set(blockB.fearless_locked), ban = new Set(bansInGame(ss, gn));
    const picked = new Set(picksInGame(ss, gn));
    const mapA = Object.fromEntries(comfortPools(blockA.pools).map((p) => [p.role, p]));
    const mapB = Object.fromEntries(comfortPools(blockB.pools).map((p) => [p.role, p]));
    const rows = ROLES.map((role) => {
      const makeCell = (tid, info, lset) => {
        const champs = (info && info.champions) || [];
        const rem = champs.filter((c) => !lset.has(c.champion) && !ban.has(c.champion) && !picked.has(c.champion));
        const n = rem.length;
        return {
          team_id: tid,
          player: info ? info.player.trim() : "?",
          total_comfort: champs.length,
          remaining_comfort: n,
          locked_count: champs.filter((c) => lset.has(c.champion)).length,
          banned_count: champs.filter((c) => ban.has(c.champion) && !lset.has(c.champion)).length,
          power_remaining: rem.filter((c) => c.games >= 3 || (c.games > 0 && c.wins / c.games >= 0.55)).map((c) => c.champion).slice(0, 4),
          remaining_champs: rem.map((c) => c.champion).slice(0, 6),
          pinch_risk: n === 0 ? "choked" : n === 1 ? "critical" : n === 2 ? "thin" : "safe",
        };
      };
      return { role, team_a: makeCell(ss.team_a, mapA[role], la), team_b: makeCell(ss.team_b, mapB[role], lb) };
    });
    return { team_a_name: teamName(ss.team_a), team_b_name: teamName(ss.team_b), rows };
  }

  function predictWin(bp, rp, blueTeam, redTeam) {
    const m = BUNDLE.model;
    const sd = ((m.ratings[blueTeam] || 1500) - (m.ratings[redTeam] || 1500)) / 400;
    const evalOne = (coef, intercept) => {
      let z = intercept + coef[m.champs.length] + coef[m.champs.length + 1] * sd;
      for (const c of bp) { const i = CHAMP_IDX[c]; if (i !== undefined) z += coef[i]; }
      for (const c of rp) { const i = CHAMP_IDX[c]; if (i !== undefined) z -= coef[i]; }
      let p = 1 / (1 + Math.exp(-z));
      p = Math.min(1 - 1e-6, Math.max(1e-6, p));
      const zp = m.platt_a * Math.log(p / (1 - p)) + m.platt_b;
      return 1 / (1 + Math.exp(-zp));
    };
    const p = evalOne(m.coef, m.intercept);
    const boots = (m.boot || []).map((b) => evalOne(b.coef, b.intercept)).sort((a, b) => a - b);
    const lo = boots.length ? boots[Math.floor(0.1 * (boots.length - 1))] : p;
    const hi = boots.length ? boots[Math.floor(0.9 * (boots.length - 1))] : p;
    const contributions = [];
    for (const c of bp) if (CHAMP_IDX[c] !== undefined) contributions.push({ champion: c, side: "blue", weight: m.coef[CHAMP_IDX[c]] });
    for (const c of rp) if (CHAMP_IDX[c] !== undefined) contributions.push({ champion: c, side: "red", weight: -m.coef[CHAMP_IDX[c]] });
    return { blue_win: p, low: lo, high: hi, contributions, picks_known: bp.length + rp.length };
  }

  function suggest(ss, gn) {
    const step = nextStep(ss, gn);
    if (!step) return { step: null, cards: [] };
    const unavail = new Set(Object.keys(unavailable(ss, gn)));
    const acting = step.team_id;
    const opp = acting === ss.team_a ? ss.team_b : ss.team_a;
    const pools = BUNDLE.pools[step.kind === "ban" ? opp : acting] || [];
    const scores = new Map();
    for (const pl of pools) {
      const openCount = pl.champions.filter((c) => !unavail.has(c.champion)).length;
      for (const c of pl.champions) {
        if (unavail.has(c.champion)) continue;
        const wr = c.games ? c.wins / c.games : 0.5;
        const pinchBonus = step.kind === "ban" && openCount <= 3 ? 2.5 : 0;
        const sc = c.games * 1.2 + wr * 2 + pinchBonus + ((BUNDLE.priority[c.champion]?.presence_rate || 0) * 3);
        const reasons = [pl.player.trim() + " (" + pl.role + "): " + c.games + "g, " + Math.round(wr * 100) + "% WR"];
        if (step.kind === "ban" && openCount <= 3) reasons.push("Pool pinch: only " + openCount + " comfort picks open");
        const prev = scores.get(c.champion);
        const tag = step.kind === "ban" ? (openCount <= 3 ? "pool pinch" : "comfort ban") : "comfort pick";
        if (!prev || sc > prev.score) scores.set(c.champion, { champion: c.champion, role: pl.role, tag, score: sc, reasons });
      }
    }
    return { step, cards: [...scores.values()].sort((a, b) => b.score - a.score).slice(0, 6) };
  }

  function howToWinCards(ss, gn, hm) {
    const opp = ss.team_b;
    const tOpp = BUNDLE.tendencies[opp];
    const cards = [];
    const rules = BUNDLE.historical_rules?.[opp] || [];
    const counts = { hard: 0, soft: 0, off: 0, unknown: 0 };
    for (const r of rules) counts[["hard", "soft", "off"].includes(r?.fearless) ? r.fearless : "unknown"]++;
    const labels = { hard: "hard Fearless", soft: "soft Fearless", off: "off", unknown: "unknown" };
    const active = Object.keys(labels).filter((mode) => counts[mode]);
    let ruleText;
    if (!active.length) ruleText = "Draft rules unknown.";
    else if (active.length > 1) ruleText = "Draft rules: " + active.map((mode) => labels[mode] + " " + counts[mode]).join(", ") + ".";
    else if (active[0] === "unknown") ruleText = "Draft rules unknown for all " + rules.length + " series.";
    else if (active[0] === "off") ruleText = "Fearless off in all " + rules.length + " series.";
    else ruleText = labels[active[0]][0].toUpperCase() + labels[active[0]].slice(1) + " in all " + rules.length + " series.";
    const later = tOpp?.["3+"];
    if (later && later.games >= 2 && later.picks?.length) {
      const pick = later.picks[0];
      cards.push({
        kind: "fearless", title: teamName(opp) + " in Games 3+",
        text: "In recorded Games 3+, " + teamName(opp) + "'s most common pick was " + pick.champion + " (" + pick.count + " of " + pick.n + " games, record " + pick.win.count + "–" + (pick.win.n - pick.win.count) + ").",
        evidence: "Games 3+ played by " + teamName(opp) + ": " + pick.n + ". " + ruleText,
        low_sample: pick.n < 5,
      });
    }
    const target = tOpp?.["1"]?.picks?.[0]?.champion;
    if (target) {
      let takenN = 0, takenW = 0, keptN = 0, keptW = 0;
      for (const series of Object.values(BUNDLE.series_by_id || {})) {
        const games = series.games.slice().sort((a, b) => (a.game_number || 0) - (b.game_number || 0));
        if (games.length < 2 || !games[0].teams.some((t) => t.team_id === opp)) continue;
        const team = games[1].teams.find((t) => t.team_id === opp);
        if (!team) continue;
        if ((games[0].draft || []).some((d) => d.kind === "pick" && d.champion === target)) {
          takenN++; if (team.won) takenW++;
        } else {
          keptN++; if (team.won) keptW++;
        }
      }
      if (takenN >= 3 && keptN >= 3) cards.push({
        kind: "fearless", title: teamName(opp) + "'s Game 2 record by Game 1 pick",
        text: "When " + target + " was picked in Game 1 (by either side), " + teamName(opp) + " went " + takenW + "–" + (takenN - takenW) + " in Game 2. When it was not picked in Game 1, they went " + keptW + "–" + (keptN - keptW) + ".",
        evidence: "Series with a Game 2: " + (takenN + keptN) + ". Observational comparison, not evidence of cause. " + ruleText,
        low_sample: Math.min(takenN, keptN) < 5,
      });
    }
    if (tOpp && tOpp.all && tOpp.all.sides) {
      const b = tOpp.all.sides.blue, r = tOpp.all.sides.red;
      if (b && r && b.n >= 3 && r.n >= 3 && Math.abs((b.rate || 0) - (r.rate || 0)) >= 0.08) {
        const weak = (b.rate || 0) < (r.rate || 0) ? "Blue" : "Red";
        cards.push({
          kind: "tactical",
          title: teamName(opp) + " is weaker on " + weak + " side",
          text: "Blue " + Math.round((b.rate || 0) * 100) + "% (" + b.count + "/" + b.n + ") vs Red " + Math.round((r.rate || 0) * 100) + "% (" + r.count + "/" + r.n + "). Prioritize side selection after losses.",
          evidence: "n=" + (b.n + r.n) + " games",
        });
      }
    }
    for (const row of hm.rows) {
      const ob = row.team_b;
      if (ob.pinch_risk === "critical" || ob.pinch_risk === "choked" || ob.pinch_risk === "thin") {
        cards.push({
          kind: "tactical",
          title: "Fearless pinch on " + teamName(opp) + " " + row.role.toUpperCase() + " (" + ob.player + ")",
          text: "Only " + ob.remaining_comfort + " of " + ob.total_comfort + " comfort picks remain open (" + (ob.remaining_champs.slice(0, 3).join(", ") || "none") + "). Target this role in Phase 1/2 bans.",
          evidence: ob.locked_count + " Fearless-locked, " + ob.banned_count + " banned, " + (ob.total_comfort - ob.remaining_comfort - ob.locked_count - ob.banned_count) + " picked",
        });
      }
    }
    const bans = tOpp?.all?.bans_phase_1 || [];
    if (bans.length) {
      const top = bans[0];
      cards.push({
        title: "Expected Phase-1 ban: " + top.champion,
        text: teamName(opp) + " bans " + top.champion + " in " + Math.round((top.rate || 0) * 100) + "% of drafts. Plan backup priority picks accordingly.",
        evidence: top.count + "/" + top.n + " games",
      });
    }
    return cards.slice(0, 5);
  }

  function outlookRate(count, n) {
    let ci_low = 0, ci_high = 1;
    if (n > 0) {
      const z = 1.96, p = count / n;
      const denom = 1 + z * z / n;
      const centre = (p + z * z / (2 * n)) / denom;
      const half = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom;
      ci_low = Math.max(0, centre - half);
      ci_high = Math.min(1, centre + half);
    }
    return { count, n, rate: n ? count / n : null, ci_low, ci_high, low_sample: n < 5 };
  }

  function championRoles(champion) {
    return champion?.roles || (ROLES.includes(champion?.role) ? [champion.role] : []);
  }

  function opponentOutlook(ss, gn) {
    const tendencies = BUNDLE.tendencies[ss.team_b] || {};
    const bucket = gn === 1 ? "1" : gn === 2 ? "2" : "3+";
    const basis = (tendencies[bucket]?.games || 0) >= 5 ? bucket : "all";
    const historical = tendencies[basis] || {};
    const n = historical.games || 0;
    const locked = new Set(fearlessLocked(ss, gn, ss.mode === "soft" ? ss.team_b : null));
    for (const action of ss.games[gn - 1]) locked.add(action.champion);
    const rolesByChampion = new Map(BUNDLE.champions.map((c) => [c.name, championRoles(c)]));
    const filled = new Set(picksInGame(ss, gn, ss.team_b)
      .map((c) => rolesByChampion.get(c) || []).filter((roles) => roles.length === 1).map((roles) => roles[0]));
    const picks = BUNDLE.outlook_picks?.[ss.team_b]?.[basis] || historical.picks || [];
    const rows = picks
      .map((r) => ({ ...r, role: (rolesByChampion.get(r.champion) || []).find((role) => !filled.has(role)) }))
      .filter((r) => r.role && !locked.has(r.champion))
      .slice(0, 5)
      .map(({ champion, role, count }) => ({ champion, role, ...outlookRate(count, n) }));
    const reason = rows.length ? null : n === 0
      ? "No historical picks are available for this opponent."
      : "None of their past picks are still open for an unfilled role.";
    return { basis, n, rows, reason };
  }

  function snapshot(sid, gn) {
    const ss = SERIES[sid];
    if (!ss) throw new Error("Series not found");
    gn = gn || ss.current;
    const blueTeam = teamOnSide(ss, "blue", gn);
    const redTeam = teamOnSide(ss, "red", gn);
    const makeBlock = (tid) => {
      const locked = fearlessLocked(ss, gn, ss.mode === "soft" ? tid : null);
      const banned = bansInGame(ss, gn);
      const pools = BUNDLE.pools[tid] || [];
      return {
        team_id: tid, name: teamName(tid), side: sideOf(ss, tid, gn),
        pools, depth: poolDepth(pools, new Set(locked), new Set(banned), new Set(picksInGame(ss, gn))),
        fearless_locked: locked.slice().sort(), picks: picksInGame(ss, gn, tid),
      };
    };
    const blockA = makeBlock(ss.team_a), blockB = makeBlock(ss.team_b);
    const win = predictWin(picksInGame(ss, gn, blueTeam), picksInGame(ss, gn, redTeam), blueTeam, redTeam);
    const bp = [], rp = [];
    const curve = [{ seq: 0, blue_win: predictWin([], [], blueTeam, redTeam).blue_win }];
    for (const a of ss.games[gn - 1]) {
      if (a.kind === "pick") (a.team_id === blueTeam ? bp : rp).push(a.champion);
      curve.push({ seq: a.seq, blue_win: predictWin(bp, rp, blueTeam, redTeam).blue_win });
    }
    const aIsBlue = sideOf(ss, ss.team_a, gn) === "blue";
    const comp = compMatchup(picksInGame(ss, gn, blueTeam), picksInGame(ss, gn, redTeam));
    const heatmap = buildHeatmap(ss, gn, blockA, blockB);
    return {
      series: {
        id: ss.id, team_a: ss.team_a, team_b: ss.team_b, best_of: ss.best_of, mode: ss.mode,
        a_side_game1: ss.a_side_game1, current: ss.current, games: ss.games, notes: ss.notes,
        vault: fearlessVault(ss, gn),
      },
      game_number: gn,
      source: BUNDLE.status.mode,
      team_a: blockA,
      team_b: blockB,
      comp,
      heatmap,
      next_step: nextStep(ss, gn),
      draft_order: DRAFT_ORDER.map(([s, k], i) => ({ index: i + 1, side: s, kind: k })),
      fearless_locked: ss.mode === "off" ? {} : Object.fromEntries(fearlessVault(ss, gn).map((v) => [v.champion, { game: v.game_number, team_id: v.team_id }])),
      unavailable: unavailable(ss, gn),
      suggestions: suggest(ss, gn),
      cards: howToWinCards(ss, gn, heatmap),
      opponent_outlook: opponentOutlook(ss, gn),
      win: { ...win, blue_team: blueTeam, red_team: redTeam, team_a_win: aIsBlue ? win.blue_win : 1 - win.blue_win, team_a_is_blue: aIsBlue },
      win_curve: curve,
      games_summary: ss.games.map((g, i) => ({
        game_number: i + 1, actions: g.length, complete: g.length >= 20,
        a_picks: g.filter((a) => a.kind === "pick" && a.team_id === ss.team_a).map((a) => a.champion),
        b_picks: g.filter((a) => a.kind === "pick" && a.team_id === ss.team_b).map((a) => a.champion),
      })),
    };
  }

  function buildBrief(sid) {
    const snap = snapshot(sid);
    const s = snap.series, opp = snap.team_b, us = snap.team_a;
    const tendency = BUNDLE.tendencies[opp.team_id] || {};
    const tAll = tendency.all || {};
    const shift = BUNDLE.shifts[opp.team_id];
    return {
      title: "Fearless Room Scouting Brief — " + us.name + " vs " + opp.name,
      source: snap.source,
      series: { id: s.id, best_of: s.best_of, mode: s.mode, current_game: snap.game_number, our_team: us.name, our_side: us.side, opponent: opp.name, opponent_side: opp.side },
      win_estimate: { team_a_win: Number(pythonFixed(snap.win.team_a_win, 4)), blue_win: Number(pythonFixed(snap.win.blue_win, 4)), interval: [Number(pythonFixed(snap.win.low, 4)), Number(pythonFixed(snap.win.high, 4))] },
      sample: tendency.sample || {},
      ban_priorities: (tAll.bans_phase_1 || []).slice(0, 6).map((r) => ({ champion: r.champion, phase1_bans: r.count, n: r.n, rate: Number(pythonFixed(r.rate || 0, 3)) })),
      opponent_top_picks: (tAll.picks || []).slice(0, 6).map((r) => ({ champion: r.champion, count: r.count, n: r.n, rate: Number(pythonFixed(r.rate || 0, 3)) })),
      opponent_side_splits: tAll.sides || {},
      opponent_macro: BUNDLE.macro[opp.team_id],
      opponent_picks_still_open: snap.opponent_outlook,
      late_series_shift: { ...shift.comparisons["3+"], pivot_sample: shift.pivot_sample, role_pivots: shift.role_pivots },
      draft_complete: snap.next_step === null,
      composition: snap.comp,
      pool_heatmap: snap.heatmap,
      how_to_win: snap.cards,
      fearless_vault: snap.fearless_locked,
      notes: s.notes,
    };
  }

  function roundEven(n) {
    const floor = Math.floor(n);
    return n - floor === 0.5 ? floor + (floor % 2 !== 0 ? 1 : 0) : Math.round(n);
  }

  function pythonFixed(n, digits) {
    const scale = 10 ** digits, scaled = Math.abs(n) * scale;
    // Exactly representable decimal half-ties round to even in Python, not away from zero.
    if (scaled - Math.floor(scaled) === 0.5 && Number.isInteger(Math.abs(n) * 2 ** (digits + 1))) {
      return (roundEven(n * scale) / scale).toFixed(digits);
    }
    return n.toFixed(digits);
  }

  function scoutingSections(b) {
    const sections = [], outlook = b.opponent_picks_still_open;
    if (outlook && !b.draft_complete) {
      const lines = [];
      if (outlook.rows.length) {
        lines.push("Historical picks from the " + outlook.basis + " game bucket (n=" + outlook.n + "); 95% intervals.");
        for (const r of outlook.rows) {
          lines.push(r.champion + " (" + r.role + "): " + r.count + "/" + r.n + " (" + roundEven(r.rate * 100) + "%) (95% interval " + roundEven(r.ci_low * 100) + "%–" + roundEven(r.ci_high * 100) + "%)" + (r.low_sample ? " · Small sample" : ""));
        }
      } else lines.push(outlook.reason || "No historical picks are available.");
      sections.push(["Opponent Picks Still Open", lines]);
    }
    const shift = b.late_series_shift;
    if (shift) {
      const sample = shift.sample;
      const lines = ["Observed history, not evidence of cause.",
        "Games 3–5 vs Game 1: " + sample.series + " series matched; " + sample.game1_games + " Game 1 games and " + sample.later_games + " later games. " + sample.rules_summary + (sample.low_sample ? " Small sample." : "")];
      if (shift.reason) lines.push(shift.reason);
      for (const [label, key] of [["Picked more often late", "picks_positive"], ["Picked less often late", "picks_negative"], ["Phase-1 ban changes", "bans_phase_1"]]) {
        const changes = (shift[key] || []).map((r) => r.champion + ": " + r.game1_count + "/" + sample.game1_games + " → " + r.later_count + "/" + sample.later_games + " (" + (r.delta_pp >= 0 ? "+" : "") + pythonFixed(r.delta_pp, 1) + " pts)");
        lines.push(label + ": " + (changes.join("; ") || "None in this sample") + ".");
      }
      const p = shift.pivot_sample;
      lines.push("Role pivots: after the usual role pick was selected earlier in the series; " + p.games + " games across " + p.series + " series. " + p.rules_summary + (p.low_sample ? " Small sample." : ""));
      if (shift.role_pivots.length) {
        for (const r of shift.role_pivots) {
          lines.push(r.role + " (usual: " + r.from + "): " + r.replacements.map((c) => c.champion + " " + c.count + "/" + r.n).join(", ") + (r.low_sample ? " · Small sample" : ""));
        }
      } else lines.push(!p.games ? "No observed role pivots." : "No roles have at least 3 observed games.");
      sections.push(["Late-Series Shift & Role Pivots", lines]);
    }
    return sections;
  }

  function exportMarkdown(sid) {
    const b = buildBrief(sid);
    const s = b.series, w = b.win_estimate, sample = b.sample;
    const lines = [
      "# " + b.title, "",
      "- **Format:** Bo" + s.best_of + " (" + s.mode.toUpperCase() + " Fearless) · **Game " + s.current_game + "**",
      "- **Sides:** " + s.our_team + " (" + s.our_side.toUpperCase() + ") vs " + s.opponent + " (" + s.opponent_side.toUpperCase() + ")",
      "- **Data source:** " + b.source + " (opponent sample: " + (sample.games || 0) + " games / " + (sample.series || 0) + " series)",
      "- **Directional draft estimate (" + s.our_team + "):** " + roundEven(w.team_a_win * 100) + "% (Blue 80% bootstrap band: " + roundEven(w.interval[0] * 100) + "%–" + roundEven(w.interval[1] * 100) + "%)",
      "", "## 1. Opponent Ban Priorities & Side Splits",
    ];
    for (const side of ["blue", "red"]) {
      const st = b.opponent_side_splits[side];
      if (st && st.n > 0) lines.push("- **" + side[0].toUpperCase() + side.slice(1) + " side:** " + st.count + "W–" + (st.n - st.count) + "L (" + roundEven((st.rate || 0) * 100) + "%, n=" + st.n + ")");
    }
    if (b.ban_priorities.length) lines.push("- **Opponent Phase-1 Bans:** " + b.ban_priorities.map((r) => r.champion + " (" + r.phase1_bans + "/" + r.n + ", " + roundEven(r.rate * 100) + "%)").join(", "));
    if (b.opponent_top_picks.length) lines.push("- **Opponent Most Picked:** " + b.opponent_top_picks.map((r) => r.champion + " (" + r.count + "/" + r.n + ", " + roundEven(r.rate * 100) + "%)").join(", "));
    for (const [heading, items] of scoutingSections(b)) {
      lines.push("", "## " + heading, ...items.map((item) => "- " + item));
    }
    lines.push("", "## 2. Fearless Pool Depth & Role Pinch Alerts");
    for (const r of b.pool_heatmap.rows) {
      lines.push("- **" + r.role.toUpperCase() + "** — " + s.our_team + " (" + r.team_a.player + "): " + r.team_a.remaining_comfort + "/" + r.team_a.total_comfort + " [" + r.team_a.pinch_risk.toUpperCase() + "] | " + s.opponent + " (" + r.team_b.player + "): " + r.team_b.remaining_comfort + "/" + r.team_b.total_comfort + " [" + r.team_b.pinch_risk.toUpperCase() + "] (open: " + (r.team_b.remaining_champs.slice(0, 4).join(", ") || "CHOKED") + ")");
    }
    lines.push("", "## 3. Live Composition Diagnostics");
    for (const k of ["blue", "red"]) {
      const c = b.composition[k];
      if (!c) continue;
      lines.push("- **" + k.toUpperCase() + " (" + c.identity + "):** " + c.ap_pct + "% AP / " + c.ad_pct + "% AD · Engage " + c.engage + "/100 · Frontline " + c.frontline + "/100 · Early " + c.early + "/100 · Late " + c.late + "/100");
      for (const wrn of c.warnings || []) lines.push("  - [" + wrn.severity.toUpperCase() + "] " + wrn.text);
    }
    for (const edge of b.composition.edges || []) lines.push("- **Matchup edge:** " + edge);
    lines.push("", "## 4. Data-Backed How-to-Win Cards");
    if (b.how_to_win.length) {
      for (const c of b.how_to_win) lines.push("- **" + c.title + ":** " + (c.text || "") + " *(" + (c.evidence || "") + ")*");
    } else lines.push("- No significant cards for current sample.");
    const vault = Object.keys(b.fearless_vault || {});
    lines.push("", "## 5. Fearless Vault & Coach Notes", "- **Locked champions (" + vault.length + "):** " + (vault.join(", ") || "None yet"));
    const notes = Object.entries(b.notes || {}).filter(([, value]) => String(value).trim());
    if (notes.length) {
      lines.push("", "### Coach Notes");
      for (const [key, value] of notes) lines.push("- **" + key + ":** " + String(value).trim());
    }
    return lines.join("\n") + "\n";
  }

  function prepSheetHtml(sid) {
    const md = exportMarkdown(sid);
    const esc = (s) => s.replace(/[<>&"']/g, (c) => ({ "<": "&lt;", ">": "&gt;", "&": "&amp;", '"': "&quot;", "'": "&#39;" }[c]));
    const content = md.split("\n").map((line) => {
      const heading = line.match(/^(#{1,3}) (.*)$/);
      if (heading) return "<h" + heading[1].length + ">" + esc(heading[2]) + "</h" + heading[1].length + ">";
      if (!line) return "";
      return "<div>" + esc(line).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>") + "</div>";
    }).join("");
    return "<!doctype html><html><head><meta charset='utf-8'><title>Fearless Room Prep Sheet</title><style>body{font:14px/1.6 system-ui,sans-serif;max-width:860px;margin:30px auto;padding:0 20px;color:#111}div{white-space:pre-wrap}@media print{button{display:none}}</style></head><body><button onclick='print()'>Print / Save PDF</button>" + content + "</body></html>";
  }

  async function handle(path, opts = {}) {
    const url = new URL(path, "http://local");
    const p = url.pathname;
    const method = (opts.method || "GET").toUpperCase();
    const body = opts.body ? JSON.parse(opts.body) : {};

    if (p === "/api/status") return BUNDLE.status;
    if (p === "/api/teams") return BUNDLE.teams;
    if (p === "/api/champions") return BUNDLE.champions.map((c) => ({ ...c, roles: championRoles(c) }));
    if (p === "/api/model") return BUNDLE.model.metrics;

    let m;
    if ((m = p.match(/^\/api\/team\/([^/]+)\/tendencies$/))) return BUNDLE.tendencies[m[1]];
    if ((m = p.match(/^\/api\/team\/([^/]+)\/macro$/))) return BUNDLE.macro[m[1]];
    if ((m = p.match(/^\/api\/team\/([^/]+)\/shift$/))) {
      const shift = BUNDLE.shifts[m[1]];
      if (!shift) throw new Error("Unknown team");
      const game = url.searchParams.get("game") ?? "3+";
      if (!Object.hasOwn(shift.comparisons, game)) throw new Error("game must be 3, 4, 5, or 3+");
      return { ...shift.comparisons[game], pivot_sample: shift.pivot_sample, role_pivots: shift.role_pivots };
    }
    if ((m = p.match(/^\/api\/team\/([^/]+)\/series$/))) {
      const tid = m[1];
      return (BUNDLE.team_series[tid] || []).map((ref) => {
        if (typeof ref !== "string") return ref;
        const series = BUNDLE.series_by_id[ref];
        const opponent = series.games.flatMap((g) => g.teams).find((t) => t.team_id !== tid);
        return {
          series_id: series.series_id, event: series.event, date: series.date,
          opponent: opponent ? opponent.name : "", rules: series.rules,
          games: series.games.slice().sort((a, b) => (a.game_number || 0) - (b.game_number || 0)),
        };
      });
    }

    if (p === "/api/series" && method === "POST") {
      if (body.team_a === body.team_b) throw new Error("Pick two different teams");
      const id = "web-" + (NEXT_ID++);
      SERIES[id] = {
        id, team_a: body.team_a, team_b: body.team_b,
        best_of: body.best_of || 5, mode: body.mode || "hard",
        a_side_game1: body.a_side_game1 || "blue", current: 1,
        games: Array.from({ length: body.best_of || 5 }, () => []),
        side_overrides: {}, notes: {},
      };
      return snapshot(id);
    }

    if ((m = p.match(/^\/api\/series\/([^/]+)\/export$/))) return buildBrief(m[1]);
    if ((m = p.match(/^\/api\/series\/([^/]+)$/))) return snapshot(m[1], url.searchParams.get("game") ? +url.searchParams.get("game") : null);
    if ((m = p.match(/^\/api\/series\/([^/]+)\/action$/))) { applyAction(SERIES[m[1]], body.champion, body.game_number); return snapshot(m[1], body.game_number); }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/undo$/))) { const ss = SERIES[m[1]]; const g = body.game_number || ss.current; ss.games[g - 1].pop(); return snapshot(m[1], g); }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/reset$/))) { const ss = SERIES[m[1]]; ss.games[body.game_number - 1] = []; return snapshot(m[1], body.game_number); }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/game$/))) { const ss = SERIES[m[1]]; ss.current = body.game_number; return snapshot(m[1], body.game_number); }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/side$/))) {
      const ss = SERIES[m[1]];
      if (ss.games[body.game_number - 1].length) throw new Error("Reset this game before changing sides");
      ss.side_overrides[body.game_number] = body.a_side;
      return snapshot(m[1], body.game_number);
    }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/notes$/))) {
      const ss = SERIES[m[1]];
      ss.notes[String(body.key || "general").slice(0, 40)] = String(body.text || "").slice(0, 4000);
      return { ok: true, notes: ss.notes };
    }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/replay$/))) {
      const ss = SERIES[m[1]];
      const src = BUNDLE.series_by_id[body.series_id];
      if (!src) throw new Error("Unknown source series");
      if (!Number.isInteger(body.through_game) || body.through_game < 1 || body.through_game > ss.best_of) throw new Error("Bad game number");
      const games = src.games.slice().sort((a, b) => (a.game_number || 0) - (b.game_number || 0));
      if (!games.length || games.some((g) => !g.teams.some((t) => t.team_id === ss.team_a))) throw new Error("Team A did not play every game in the source series");
      const limit = body.include_current ? body.through_game : body.through_game - 1;
      ss.games = Array.from({ length: ss.best_of }, () => []);
      ss.side_overrides = {};
      if (ss.redo) ss.redo = [];
      games.slice(0, ss.best_of).forEach((g, idx) => {
        const gn = idx + 1;
        const aRec = g.teams.find((t) => t.team_id === ss.team_a);
        if (aRec && ["blue", "red"].includes(aRec.side)) ss.side_overrides[gn] = aRec.side;
        if (gn > limit) return;
        for (const d of g.draft || []) {
          if (d.champion) {
            const tRec = g.teams.find((t) => t.team_id === d.team_id);
            ss.games[gn - 1].push({ seq: d.seq, kind: d.kind, side: tRec ? tRec.side : "blue", team_id: d.team_id === ss.team_a ? ss.team_a : ss.team_b, champion: d.champion });
          }
        }
      });
      ss.current = Math.min(body.through_game, ss.best_of);
      return snapshot(m[1], ss.current);
    }
    if ((m = p.match(/^\/api\/series\/([^/]+)\/whatif$/))) {
      const ss = SERIES[m[1]];
      const gn = body.game_number || ss.current;
      const team = body.team_id == null ? ss.team_a : body.team_id;
      if (team !== ss.team_a && team !== ss.team_b) throw new Error("Team does not belong to this series");
      const recorded = new Set(picksInGame(ss, gn));
      const extra = ss.mode === "off" ? [] : (body.champions || []).filter((c) => !recorded.has(c));
      const lockedNow = fearlessLocked(ss, gn).sort();
      const lockedAfter = [...new Set([...fearlessLocked(ss, gn + 1), ...extra])].sort();
      const makeT = (tid) => {
        const pools = BUNDLE.pools[tid] || [];
        return { team_id: tid, name: teamName(tid), before: poolDepth(pools, new Set(fearlessLocked(ss, gn, tid)), new Set()), after: poolDepth(pools, new Set([...fearlessLocked(ss, gn + 1, tid), ...(ss.mode === "hard" || tid === team ? extra : [])]), new Set()) };
      };
      return { locked_now: lockedNow, locked_after: lockedAfter, teams: [makeT(ss.team_a), makeT(ss.team_b)] };
    }
    throw new Error("Unsupported static route: " + p);
  }

  window.FEARLESS_ENGINE = { handle, exportMarkdown, prepSheetHtml };
  window.FEARLESS_READY = fetch("./demo-bundle.json")
    .then((r) => { if (!r.ok) throw new Error("Failed to load demo-bundle.json"); return r.json(); })
    .then((data) => {
      BUNDLE = data;
      CHAMP_IDX = Object.fromEntries(data.model.champs.map((c, i) => [c, i]));
    });
})();
