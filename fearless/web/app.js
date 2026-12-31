/* Fearless Room UI */
const $ = (id) => document.getElementById(id);
const state = { sid: null, snap: null, teams: [], champs: [], role: "", tab: "suggest", scoutTeam: null, scoutGame: "3+", scoutRequest: 0, notesTimer: null };

async function api(path, opts = {}) {
  if (window.FEARLESS_ENGINE) {
    return window.FEARLESS_ENGINE.handle(path, opts);
  }
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || res.statusText);
  return data;
}

function downloadFile(filename, content, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const post = (path, body) => api(path, { method: "POST", body: JSON.stringify(body || {}) });
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const pct = (x) => (x === null || x === undefined ? "–" : Math.round(x * 100) + "%");
const trim = (s) => String(s ?? "").trim();

function toast(msg) {
  const t = $("toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 2600);
}

async function boot() {
  const [status, teams, champs] = await Promise.all([api("/api/status"), api("/api/teams"), api("/api/champions")]);
  state.teams = teams; state.champs = champs;
  const badge = $("dataBadge");
  if (status.mode === "grid") { badge.textContent = "GRID pro data · " + status.series + " series · " + status.games + " games"; badge.classList.add("grid"); }
  else { badge.textContent = "Synthetic demo"; badge.classList.add("demo"); }
  badge.title = badge.textContent;
  $("welcomeMeta").textContent = "Loaded: " + (status.mode === "grid" ? "GRID pro data" : "synthetic demo league") + " · " + status.series + " series · " + status.games + " games · " + status.teams + " teams";
  const opts = teams.map((t) => '<option value="' + esc(t.team_id) + '">' + esc(trim(t.name)) + " (" + t.games + " games)</option>").join("");
  $("teamA").innerHTML = opts; $("teamB").innerHTML = opts;
  const c9 = teams.find((t) => /Cloud9/.test(t.name));
  if (c9) $("teamA").value = c9.team_id;
  const others = teams.filter((t) => t.team_id !== $("teamA").value);
  if (others.length) $("teamB").value = others[0].team_id;
}

$("startBtn").onclick = async () => {
  try {
    const snap = await post("/api/series", {
      team_a: $("teamA").value, team_b: $("teamB").value, best_of: +$("bestOf").value,
      mode: $("mode").value, a_side_game1: $("side").value,
    });
    state.sid = snap.series.id; state.scoutTeam = null;
    $("welcome").hidden = true; $("seriesbar").hidden = false; $("layout").hidden = false;
    render(snap);
  } catch (e) { toast(e.message); }
};

function render(snap) {
  state.snap = snap;
  const s = snap.series;
  $("nameA").textContent = trim(snap.team_a.name); $("nameB").textContent = trim(snap.team_b.name);
  $("seriesScore").textContent = "Bo" + s.best_of + " · Fearless " + s.mode;
  if (window.FEARLESS_ENGINE) {
    $("sheetLink").href = "#prep-sheet";
    $("sheetLink").onclick = (ev) => {
      ev.preventDefault();
      const htmlDoc = window.FEARLESS_ENGINE.prepSheetHtml(s.id);
      const w = window.open("", "_blank");
      if (w) { w.document.write(htmlDoc); w.document.close(); }
    };
  } else {
    $("sheetLink").href = "/series/" + s.id + "/prep-sheet";
  }
  renderTabs(snap); renderTurn(snap); renderBoard(snap); renderComp(snap); renderVault(snap); renderGrid();
  renderTeamPanel($("panelA"), snap);
  renderHeatmap(snap);
  renderRight(snap);
}

function renderTabs(snap) {
  $("gameTabs").innerHTML = snap.games_summary.map((g) => {
    const active = g.game_number === snap.game_number ? "active" : "";
    const info = g.complete ? "done" : g.actions ? g.actions + "/20" : "—";
    return '<button class="' + active + '" data-g="' + g.game_number + '">Game ' + g.game_number + "<small>" + info + "</small></button>";
  }).join("");
  $("gameTabs").querySelectorAll("button").forEach((b) => (b.onclick = async () => render(await post("/api/series/" + state.sid + "/game", { game_number: +b.dataset.g }))));
}

function teamName(snap, tid) { return trim(tid === snap.team_a.team_id ? snap.team_a.name : snap.team_b.name); }

function renderTurn(snap) {
  const st = snap.next_step, gn = snap.game_number;
  if (!st) { $("turnbar").innerHTML = "<span>Game " + gn + " draft complete.</span><span class='muted'>" + (snap.series.mode === "off" ? "Switch to the next game tab; no picks carry over as locks." : "Switch to the next game tab; Fearless locks carry over.") + "</span>"; return; }
  $("turnbar").innerHTML = "<span>Game " + gn + " · step " + st.index + " of 20</span>" +
    "<span class='side-" + st.side + "'>" + esc(teamName(snap, st.team_id)) + " (" + st.side + " side)</span>" +
    "<span class='pill " + st.kind + "'>" + st.kind + "</span>" +
    "<span class='muted'>Click a champion or use the suggestions.</span>";
}

function renderBoard(snap) {
  const gn = snap.game_number, acts = snap.series.games[gn - 1];
  const order = snap.draft_order;
  const cols = ["blue", "red"].map((side) => {
    const tid = side === snap.team_a.side ? snap.team_a.team_id : snap.team_b.team_id;
    const picks = order.filter((o) => o.side === side && o.kind === "pick");
    const bans = order.filter((o) => o.side === side && o.kind === "ban");
    const slotHtml = (o, cls) => {
      const a = acts.find((x) => x.seq === o.index);
      const next = snap.next_step && snap.next_step.index === o.index ? " next" : "";
      return '<div class="slot ' + side + " " + cls + (a ? " filled" : "") + next + '">' + (a ? esc(a.champion) : "#" + o.index) + "</div>";
    };
    return '<div class="side-col"><h4><span class="side-' + side + '">' + esc(teamName(snap, tid)) + '</span><span class="muted">' + side + " side</span></h4>" +
      '<div class="slots">' + picks.map((o) => slotHtml(o, "pick")).join("") + "</div>" +
      '<div class="bans">' + bans.map((o) => slotHtml(o, "ban")).join("") + "</div></div>";
  });
  $("board").innerHTML = cols.join("");
}

function renderVault(snap) {
  const locks = snap.fearless_locked || {};
  const keys = Object.keys(locks);
  $("vaultCount").textContent = snap.series.mode === "off" ? "Fearless is off" : keys.length ? keys.length + " champions locked before Game " + snap.game_number : (snap.game_number === 1 ? "empty in Game 1" : "no picks recorded yet");
  $("vault").innerHTML = keys.sort().map((c) => '<span class="v">' + esc(c) + "<small>G" + locks[c].game + " · " + esc(teamName(snap, locks[c].team_id)) + "</small></span>").join("");
}

function renderGrid() {
  const snap = state.snap; if (!snap) return;
  const q = $("search").value.trim().toLowerCase();
  const showLocked = $("showLocked").checked;
  const unavail = snap.unavailable || {};
  const team = snap.next_step && (snap.next_step.team_id === snap.team_a.team_id ? snap.team_a : snap.team_b);
  const locks = new Set(team ? team.fearless_locked : []);
  const list = state.champs.filter((c) => (!state.role || (c.roles || []).includes(state.role)) && (!q || c.name.toLowerCase().includes(q)))
    .filter((c) => showLocked || !unavail[c.name]);
  $("champGrid").innerHTML = list.map((c) => {
    const u = unavail[c.name];
    return '<button class="champ' + (u ? " unavail" : "") + (locks.has(c.name) ? " fearless" : "") + '" data-c="' + esc(c.name) + '" title="' + esc(u || "") + '">' +
      '<span class="n">' + esc(c.name) + '</span><span class="r">' + esc(u ? u.replace(/ \(.*/, "") : c.role || "") + "</span></button>";
  }).join("");
  $("champGrid").querySelectorAll(".champ").forEach((b) => (b.onclick = () => choose(b.dataset.c)));
}

async function choose(champ) {
  if (!state.snap || !state.snap.next_step) return;
  try { render(await post("/api/series/" + state.sid + "/action", { champion: champ, game_number: state.snap.game_number })); }
  catch (e) { toast(e.message); }
}

$("search").oninput = renderGrid;
$("search").onkeydown = (e) => {
  if (e.key !== "Enter") return;
  const q = $("search").value.trim().toLowerCase();
  const hit = state.champs.find((c) => c.name.toLowerCase() === q) || state.champs.find((c) => c.name.toLowerCase().startsWith(q));
  if (hit) { void choose(hit.name); $("search").value = ""; renderGrid(); }
};
$("showLocked").onchange = renderGrid;
$("roleFilter").querySelectorAll("button").forEach((b) => (b.onclick = () => {
  state.role = b.dataset.role;
  $("roleFilter").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
  renderGrid();
}));
$("swapBtn").onclick = async () => {
  const snap = state.snap, gn = snap.game_number;
  try { render(await post("/api/series/" + state.sid + "/side", { game_number: gn, a_side: snap.team_a.side === "blue" ? "red" : "blue" })); }
  catch (e) { toast(e.message); }
};
$("undoBtn").onclick = async () => render(await post("/api/series/" + state.sid + "/undo", { game_number: state.snap.game_number }));
$("resetBtn").onclick = async () => render(await post("/api/series/" + state.sid + "/reset", { game_number: state.snap.game_number }));

function depthChip(d) { return '<span class="depth ' + d.level + '">' + d.available_count + "/" + d.comfort_total + " comfort left</span>"; }

function renderTeamPanel(el, snap) {
  const t = snap.team_a;
  const picked = new Set([...snap.team_a.picks, ...snap.team_b.picks]);
  el.innerHTML = teamPanelHtml(t, "Our team", picked) + '<div class="divider"></div>' + teamPanelHtml(snap.team_b, "Opponent", picked);
}

function teamPanelHtml(t, label, picked) {
  const depth = Object.fromEntries(t.depth.map((d) => [d.player_id, d]));
  return '<h3 class="' + (label === "Our team" ? "team-a" : "team-b") + '">' + esc(trim(t.name)) + '</h3><div class="meta">' + label + " · " + t.side + " side this game · pool depth after Fearless, bans and picks</div>" +
    t.pools.map((p) => {
      const d = depth[p.player_id] || { available: [], level: "ok", comfort_total: 0, available_count: 0, lost_to_fearless: [], banned_now: [] };
      const chips = p.champions.slice(0, 9).map((c) => {
        const locked = d.lost_to_fearless.includes(c.champion), banned = d.banned_now.includes(c.champion);
        return '<span class="chip' + (locked || picked.has(c.champion) ? " locked" : banned ? " banned" : "") + '" title="' + (picked.has(c.champion) ? "Picked this game · " : "") + c.wins + " wins in " + c.games + ' games">' + esc(c.champion) + "<small>" + c.games + "</small></span>";
      }).join("");
      return '<div class="player"><div class="row"><span><b>' + esc(trim(p.player)) + '</b> <span class="role">' + esc(p.role) + "</span></span>" + depthChip(d) + '</div><div class="chips">' + chips + "</div></div>";
    }).join("");
}

/* ---------- right panel ---------- */
$("rightTabs").querySelectorAll("button").forEach((b) => (b.onclick = () => {
  state.tab = b.dataset.tab;
  $("rightTabs").querySelectorAll("button").forEach((x) => x.classList.toggle("active", x === b));
  ["suggest", "cards", "win", "heatmap", "scout", "plan", "notes"].forEach((k) => ($("tab" + k[0].toUpperCase() + k.slice(1)).hidden = k !== state.tab));
  if (state.snap) return renderRight(state.snap);
}));

function renderRight(snap) {
  renderSuggest(snap); renderCards(snap); renderWin(snap); const scout = renderScout(snap); void renderPlan(snap); renderNotes(snap);
  return scout;
}

function opponentOutlookHtml(snap) {
  const outlook = snap.opponent_outlook;
  if (!outlook) return "";
  const heading = "<h4 class='sec'>Opponent picks still open</h4>";
  if (!outlook.n) return heading + "<p class='small muted'>" + esc(outlook.reason || "No historical picks are available for this opponent.") + "</p>";
  const sourceName = String(snap.source || "").toLowerCase();
  const source = sourceName.includes("demo") ? "demo data" : sourceName.includes("grid") ? "GRID data" : "historical data";
  const gameBucket = snap.game_number >= 3 ? "3+" : String(snap.game_number);
  const games = outlook.n === 1 ? "game" : "games";
  const sample = outlook.basis === "all" ? games + " in the " + source + ", because there are fewer than 5 Game " + gameBucket + " games" : "Game " + outlook.basis + " " + games + " in the " + source;
  return heading + "<p class='small muted'>From " + esc(outlook.n) + " " + esc(sample) + ". Ranges are 95% intervals." + (outlook.rows.some((r) => r.low_sample) ? " Small sample." : "") + "</p>" +
    (outlook.rows.length ? "<table class='t outlook'><tr><th>Champion</th><th>Role</th><th>Picked</th></tr>" + outlook.rows.map((r) =>
      "<tr><td>" + esc(r.champion) + "</td><td>" + esc(r.role || "–") + "</td><td>" + esc(r.count) + "/" + esc(r.n) + "<span class='small muted interval'>" + pct(r.ci_low).replace(/%$/, "") + "–" + pct(r.ci_high) + "</span></td></tr>"
    ).join("") + "</table>" : "<p class='small muted'>" + esc(outlook.reason || "No opponent picks are available in this sample.") + "</p>");
}

function renderSuggest(snap) {
  const sug = snap.suggestions;
  if (!sug.step) { $("tabSuggest").innerHTML = "<p class='muted'>Draft complete for this game.</p>"; return; }
  const outlook = opponentOutlookHtml(snap);
  const who = teamName(snap, sug.step.team_id);
  $("tabSuggest").innerHTML = outlook + "<p class='small muted suggest-options'>Options for " + esc(who) + " to " + sug.step.kind + ". Each card lists its reasons; none is marked as the answer.</p>" +
    sug.cards.map((c) => '<div class="card"><h4><span>' + esc(c.champion) + ' <span class="muted small">' + esc(c.role || "") + '</span></span><span class="tag">' + esc(c.tag) + "</span></h4><ul>" +
      c.reasons.map((r) => "<li>" + esc(r) + "</li>").join("") + '</ul><button class="ghost small" data-c="' + esc(c.champion) + '">Use this ' + sug.step.kind + "</button></div>").join("");
  $("tabSuggest").querySelectorAll("button[data-c]").forEach((b) => (b.onclick = () => choose(b.dataset.c)));
}

function renderCards(snap) {
  const cards = snap.cards || [];
  $("tabCards").innerHTML = cards.length ? cards.map((c) => '<div class="card"><h4><span>' + esc(c.title) + "</span>" + (c.low_sample ? '<span class="tag low">small sample</span>' : '<span class="tag">' + esc(c.kind) + "</span>") +
    "</h4><p>" + esc(c.text) + '</p><p class="ev">' + esc(c.evidence) + "</p></div>").join("") : "<p class='muted'>No strong pattern found for this matchup.</p>";
}

function renderWin(snap) {
  const w = snap.win;
  const aWin = w.team_a_win;
  const lo = w.team_a_is_blue ? w.low : 1 - w.high, hi = w.team_a_is_blue ? w.high : 1 - w.low;
  const curve = snap.win_curve.map((p) => ({ seq: p.seq, v: w.team_a_is_blue ? p.blue_win : 1 - p.blue_win }));
  const pts = curve.map((p) => (10 + (p.seq / 20) * 380).toFixed(1) + "," + (110 - p.v * 100).toFixed(1)).join(" ");
  const contrib = [...w.contributions].sort((x, y) => Math.abs(y.weight) - Math.abs(x.weight)).slice(0, 6);
  $("tabWin").innerHTML = '<div class="winbox"><span class="winbig team-a">' + pct(aWin) + "</span><span>" + esc(trim(snap.team_a.name)) + ' draft win estimate</span></div>' +
    '<div class="meter"><b style="left:' + (aWin * 100).toFixed(1) + '%"></b></div>' +
    "<p class='small muted'>Bootstrap range " + pct(lo) + "–" + pct(hi) + " · " + w.picks_known + " of 10 picks made. Estimate only; see Model check for held-out accuracy.</p>" +
    '<svg class="curve" viewBox="0 0 400 120" preserveAspectRatio="none"><line x1="10" x2="390" y1="60" y2="60" stroke="#314254" stroke-dasharray="4 4"/><polyline fill="none" stroke="#3d9bff" stroke-width="2" points="' + pts + '"/></svg>' +
    "<h4 class='sec'>Biggest swings so far</h4>" + (contrib.length ? "<table class='t'><tr><th>Champion</th><th>Side</th><th>Weight toward blue</th></tr>" + contrib.map((c) => "<tr><td>" + esc(c.champion) + "</td><td>" + c.side + "</td><td>" + c.weight.toFixed(2) + "</td></tr>").join("") + "</table>" : "<p class='muted small'>No picks yet.</p>");
}

function shiftHtml(shift) {
  const s = shift.sample;
  const buttons = [["3+", "Games 3–5"], ["3", "Game 3"], ["4", "Game 4"], ["5", "Game 5"]].map(([value, label]) =>
    '<button data-shift-game="' + value + '" class="' + (shift.game === value ? "active" : "") + '" aria-pressed="' + (shift.game === value) + '">' + label + "</button>").join("");
  const lateLabel = shift.game === "3+" ? "G3–5" : "G" + shift.game;
  const changes = (title, rows) => "<h4 class='sec'>" + title + "</h4>" + (rows.length ?
    "<table class='t shift-table'><tr><th>Champion</th><th>Game 1</th><th>" + lateLabel + "</th><th>Change</th></tr>" + rows.map((r) =>
      "<tr><td>" + esc(r.champion) + "</td><td>" + r.game1_count + "/" + s.game1_games + "</td><td>" + r.later_count + "/" + s.later_games + "</td><td>" + (r.delta_pp > 0 ? "+" : "") + Math.round(r.delta_pp) + " pts</td></tr>"
    ).join("") + "</table>" : "<p class='small muted'>No qualifying changes.</p>");
  let html = "<h4 class='sec' id='lateSeriesShift'>Late-series shift</h4><div class='roles' aria-label='Late game group'>" + buttons + "</div>";
  if (!s.series) html += "<p class='small muted'>" + esc(shift.reason || "No data for this group.") + "</p>";
  else {
    html += "<p class='small muted'>" + s.series + " series that reached Game " + (shift.game === "3+" ? "3" : shift.game) + ". " + esc(s.rules_summary) + (s.low_sample ? " Small sample." : "") + "</p>";
    html += changes("Picked more often late", shift.picks_positive) + changes("Picked less often late", shift.picks_negative) + changes("Phase 1 ban rate changes", shift.bans_phase_1);
  }
  const p = shift.pivot_sample;
  html += "<p class='small muted'>Observed history, not evidence of cause.</p><h4 class='sec'>Role pivots</h4><p class='small muted'>What this team played in a role after its most played champion there was picked earlier in the same series.</p>";
  if (!p.games) return html + "<p class='small muted'>No observed role pivots.</p>";
  html += "<p class='small muted'>" + p.games + " games across " + p.series + " series." + (p.low_sample ? " Small sample." : "") + (s.series && p.rules_summary === s.rules_summary ? "" : " " + esc(p.rules_summary)) + "</p>";
  return html + (shift.role_pivots.length ? "<table class='t pivot-table'><tr><th>Role</th><th>Usual pick</th><th>Then played</th></tr>" + shift.role_pivots.map((r) =>
    "<tr><td>" + esc(r.role) + "</td><td>" + esc(r.from) + "</td><td>" + r.replacements.map((c) => esc(c.champion) + " " + c.count + "/" + r.n + " (" + pct(c.rate) + ")").join("<br>") + (r.low_sample ? " <span class='small muted'>Small sample.</span>" : "") + "</td></tr>"
  ).join("") + "</table>" : "<p class='small muted'>No roles have at least 3 observed games.</p>");
}

async function renderScout(snap) {
  const sel = state.scoutTeam || snap.team_b.team_id;
  const request = ++state.scoutRequest;
  const [t, m, shift] = await Promise.all([api("/api/team/" + sel + "/tendencies"), api("/api/team/" + sel + "/macro"), api("/api/team/" + sel + "/shift?game=" + encodeURIComponent(state.scoutGame))]);
  if (request !== state.scoutRequest) return;
  const team = sel === snap.team_a.team_id ? snap.team_a : snap.team_b;
  const rows = (arr, cls) => arr.map((r) => "<tr><td>" + esc(r.champion) + "</td><td>" + r.count + "/" + r.n + "</td><td>" + pct(r.rate) + '</td><td><div class="bar ' + (cls || "") + '"><i style="width:' + (r.rate * 100).toFixed(0) + '%"></i></div></td></tr>').join("");
  $("tabScout").innerHTML = '<div class="roles"><button data-t="' + snap.team_b.team_id + '" class="' + (sel === snap.team_b.team_id ? "active" : "") + '">Opponent: ' + esc(trim(snap.team_b.name)) + '</button><button data-t="' + snap.team_a.team_id + '" class="' + (sel === snap.team_a.team_id ? "active" : "") + '">Self-scout: ' + esc(trim(snap.team_a.name)) + "</button></div>" +
    "<p class='small muted'>" + t.sample.games + " games across " + t.sample.series + " series. Record " + t.all.record.count + "–" + (t.all.record.n - t.all.record.count) + " · blue side " + pct(t.all.sides.blue.rate) + " (" + t.all.sides.blue.n + ") · red side " + pct(t.all.sides.red.rate) + " (" + t.all.sides.red.n + ")</p>" +
    "<h4 class='sec'>By game number</h4><table class='t'><tr><th>Game</th><th>Record</th><th>Most picked</th></tr>" + t.by_game_number.map((r) => "<tr><td>" + r.game_number + "</td><td>" + r.record.count + "–" + (r.record.n - r.record.count) + "</td><td>" + esc(r.top_picks.map((p) => p.champion + " (" + p.count + ")").join(", ")) + "</td></tr>").join("") + "</table>" +
    shiftHtml(shift) +
    "<h4 class='sec'>Phase 1 bans</h4><table class='t'><tr><th>Champion</th><th>Games</th><th>Rate</th><th></th></tr>" + rows(t.all.bans_phase_1) + "</table>" +
    "<h4 class='sec'>Most picked</h4><table class='t'><tr><th>Champion</th><th>Games</th><th>Rate</th><th></th></tr>" + rows(t.all.picks.slice(0, 8), "b") + "</table>" +
    "<h4 class='sec'>Early-game macro</h4><table class='t'><tr><th>Objective</th><th>Taken</th><th>Median time</th><th>Win when taken</th></tr>" + m.objectives.map((o) => "<tr><td>" + esc(o.label) + "</td><td>" + o.count + "/" + o.n + " (" + pct(o.rate) + ")</td><td>" + (o.median_time ? Math.floor(o.median_time / 60) + ":" + String(Math.round(o.median_time % 60)).padStart(2, "0") : "–") + "</td><td>" + pct(o.win_when_taken.rate) + " (" + o.win_when_taken.n + ")</td></tr>").join("") + "</table>" +
    "<h4 class='sec'>First dragon by jungler</h4><table class='t'>" + m.first_dragon_by_jungler.map((r) => "<tr><td>" + esc(r.champion) + "</td><td>" + r.count + "/" + r.n + "</td><td>" + pct(r.rate) + "</td></tr>").join("") + "</table>" +
    "<h4 class='sec'>" + esc(trim(team.name)) + " player pools</h4>" + teamPanelHtml(team, sel === snap.team_a.team_id ? "Our team" : "Opponent", new Set([...snap.team_a.picks, ...snap.team_b.picks]));
  $("tabScout").querySelectorAll("table.t").forEach((table) => {
    const wrapper = document.createElement("div"); wrapper.className = "table-scroll";
    table.before(wrapper); wrapper.appendChild(table);
  });
  $("tabScout").querySelectorAll("button[data-t]").forEach((b) => (b.onclick = () => { state.scoutTeam = b.dataset.t; renderScout(state.snap); }));
  $("tabScout").querySelectorAll("button[data-shift-game]").forEach((b) => (b.onclick = () => { state.scoutGame = b.dataset.shiftGame; renderScout(state.snap); }));
}

async function renderPlan(snap) {
  const gn = snap.game_number;
  const box = $("tabPlan");
  if (!box.dataset.init || box.dataset.sid !== snap.series.id) {
    box.innerHTML = "<p class='small muted'>What if these champions get picked this game? Recorded picks are already included. See each player's comfort pool for the next game.</p><input id='whatifInput' type='search' aria-label='Hypothetical champions' placeholder='Champions, comma separated' style='width:100%'><label id='whatifTeamLabel' class='small muted whatif-team'>Hypothetical picks by <select id='whatifTeam'></select></label><button id='whatifBtn' class='ghost' style='margin-top:6px'>Run what-if</button><div id='whatifOut'></div>";
    $("whatifTeam").innerHTML = [snap.team_a, snap.team_b].map((t) => '<option value="' + esc(t.team_id) + '">' + esc(trim(t.name)) + '</option>').join("");
    box.dataset.init = "1"; box.dataset.sid = snap.series.id;
  }
  $("whatifTeamLabel").hidden = snap.series.mode !== "soft";
  const run = async () => {
    const extra = ($("whatifInput").value || "").split(",").map((s) => s.trim()).filter(Boolean)
      .map((s) => (state.champs.find((c) => c.name.toLowerCase() === s.toLowerCase()) || {}).name).filter(Boolean);
    const request = box.dataset.request = String((+box.dataset.request || 0) + 1);
    try {
      const res = await post("/api/series/" + state.sid + "/whatif", { game_number: gn, champions: extra, team_id: $("whatifTeam").value });
      if (box.dataset.request !== request) return;
      const summary = snap.series.mode === "off" ? "Fearless is off: no picks carry over as locks." : "Locked after Game " + gn + ": " + res.locked_after.length + " champions" + (snap.series.mode === "soft" ? " across both teams; each team is locked from its own picks." : ".");
      $("whatifOut").innerHTML = "<p class='small muted'>" + summary + "</p>" + res.teams.map((t) =>
      "<h4 class='sec'>" + esc(t.name) + "</h4><table class='t'><tr><th>Player</th><th>Role</th><th>Now</th><th>After</th></tr>" + t.after.map((d, i) =>
        "<tr><td>" + esc(trim(d.player)) + "</td><td>" + d.role + "</td><td>" + t.before[i].available_count + "</td><td><span class='depth " + d.level + "'>" + d.available_count + "</span></td></tr>").join("") + "</table>").join("");
    } catch (e) { if (box.dataset.request === request) toast(e.message); }
  };
  $("whatifBtn").onclick = run;
  $("whatifTeam").onchange = run;
  void run();
}

function renderNotes(snap) {
  const box = $("tabNotes");
  if (!box.dataset.init || box.dataset.sid !== snap.series.id) {
    box.innerHTML = "<p class='small muted'>Prep notes for this series. Saved with the session and included in the prep sheet.</p><textarea id='notesText' placeholder='Game 1 priorities, pocket picks, ban plan for Game 3…'></textarea>";
    $("notesText").value = snap.series.notes.general || "";
    $("notesText").oninput = () => { const sid = state.sid, text = $("notesText").value; clearTimeout(state.notesTimer); state.notesTimer = setTimeout(() => post("/api/series/" + sid + "/notes", { key: "general", text }), 400); };
    box.dataset.init = "1"; box.dataset.sid = snap.series.id;
  }
}

/* ---------- replay ---------- */
$("replayBtn").onclick = async () => {
  try {
    const snap = state.snap, a = snap.series.team_a, b = snap.series.team_b;
    const list = await api("/api/team/" + a + "/series");
    const valid = list.filter((s) => s.games.length && s.games.every((g) => g.teams.some((t) => t.team_id === a)));
    const isMatch = (s) => s.games[0].teams.some((t) => t.team_id === b);
    const rel = valid.filter(isMatch).concat(valid.filter((s) => !isMatch(s)));
    $("replayList").innerHTML = rel.slice(0, 40).map((s) => '<div class="replay-item"><span>' + esc(s.date) + " · vs " + esc(s.opponent) + ' <span class="muted small">' + esc(s.event || "") + " · " + s.games.length + " games</span></span><span>" +
      s.games.filter((g) => g.game_number >= 1 && g.game_number <= snap.series.best_of).map((g) => '<button class="ghost small" data-s="' + esc(s.series_id) + '" data-g="' + g.game_number + '">Start of G' + g.game_number + "</button>").join(" ") + "</span></div>").join("") || "<p class='small muted'>No past series for this team.</p>";
    $("replayList").querySelectorAll("button[data-s]").forEach((b) => (b.onclick = async () => {
      try {
        const loaded = await post("/api/series/" + state.sid + "/replay", { series_id: b.dataset.s, through_game: +b.dataset.g });
        render(loaded);
        $("replayDlg").close();
      } catch (e) { toast(e.message); }
    }));
    $("replayDlg").showModal();
  } catch (e) { toast(e.message); }
};

/* ---------- model ---------- */
$("modelBtn").onclick = async () => {
  const m = await api("/api/model");
  const w = 360, h = 220, pad = 30;
  const sx = (v) => pad + v * (w - 2 * pad), sy = (v) => h - pad - v * (h - 2 * pad);
  const pts = m.calibration.map((c) => sx(c.mean_pred).toFixed(1) + "," + sy(c.observed).toFixed(1)).join(" ");
  $("modelBody").innerHTML = "<table class='t'><tr><th>Held-out games</th><td>" + m.test_games + " from " + m.test_series + " series</td></tr>" +
    "<tr><th>Accuracy</th><td>" + pct(m.accuracy) + " (always-blue baseline " + pct(m.blue_side_win_rate) + ")</td></tr>" +
    "<tr><th>Log loss</th><td>" + m.log_loss.toFixed(3) + " (baseline " + m.baseline_log_loss.toFixed(3) + ")</td></tr>" +
    "<tr><th>Brier score</th><td>" + m.brier.toFixed(3) + "</td></tr><tr><th>Split</th><td>" + esc(m.split) + "</td></tr></table>" +
    "<svg viewBox='0 0 " + w + " " + h + "' style='width:100%;background:#0f1620;border:1px solid #243140;border-radius:8px'><line x1='" + sx(0) + "' y1='" + sy(0) + "' x2='" + sx(1) + "' y2='" + sy(1) + "' stroke='#314254' stroke-dasharray='4 4'/>" +
    "<polyline fill='none' stroke='#f2b84b' stroke-width='2' points='" + pts + "'/>" + m.calibration.map((c) => "<circle cx='" + sx(c.mean_pred) + "' cy='" + sy(c.observed) + "' r='" + Math.max(2, Math.sqrt(c.n)) + "' fill='#f2b84b' opacity='.7'/>").join("") +
    "<text x='" + w / 2 + "' y='" + (h - 6) + "' fill='#8c9bab' font-size='11' text-anchor='middle'>predicted blue win</text></svg>" +
    "<p class='small muted'>Draft alone explains only part of a pro game. Treat the estimate as a direction, not a forecast.</p>";
  $("modelDlg").showModal();
};


/* ---------- comp diagnostics (v2) ---------- */
function renderComp(s) {
  const el = $("compStrip");
  if (!el || !s.comp) return;
  const blueName = s.team_a.side === "blue" ? s.team_a.name : s.team_b.name;
  const redName = s.team_a.side === "red" ? s.team_a.name : s.team_b.name;
  const card = (side, name, c) => {
    const warnCls = c.damage_label === "AD-Heavy" || c.damage_label === "AP-Heavy" ? " warn" : "";
    const warns = (c.warnings || []).map((w) =>
      "<div class='comp-warn " + esc(w.severity) + "'>" + esc(w.text) + "</div>"
    ).join("");
    return "<div class='comp-card " + side + "'>" +
      "<div class='comp-head'><span class='comp-id'>" + esc(name) + " · " + esc(c.identity) + "</span>" +
      "<span class='comp-dmg" + warnCls + "'>" + c.ap_pct + "% AP / " + c.ad_pct + "% AD</span></div>" +
      "<div class='dmg-bar' title='AP vs AD damage split'><span class='dmg-ap' style='width:" + c.ap_pct + "%'></span><span class='dmg-ad' style='width:" + c.ad_pct + "%'></span></div>" +
      "<div class='comp-axes'>" +
      "<div>Engage<strong>" + c.engage + "</strong></div>" +
      "<div>Frontline<strong>" + c.frontline + "</strong></div>" +
      "<div>Early<strong>" + c.early + "</strong></div>" +
      "<div>Late<strong>" + c.late + "</strong></div>" +
      "</div>" + (warns ? "<div class='comp-warns'>" + warns + "</div>" : "") +
      "</div>";
  };
  const edges = (s.comp.edges || []).map((e) => "<span class='edge-pill'>" + esc(e) + "</span>").join("");
  el.innerHTML = card("blue", blueName, s.comp.blue) + card("red", redName, s.comp.red) +
    (edges ? "<div class='comp-edges'>" + edges + "</div>" : "");
}

/* ---------- pool heatmap (v2) ---------- */
function renderHeatmap(s) {
  const el = $("tabHeatmap");
  if (!el || !s.heatmap) return;
  const cell = (c) => {
    const open = c.remaining_champs.length ? esc(c.remaining_champs.slice(0, 4).join(", ")) : "<i>No comfort picks left</i>";
    return "<div class='hm-cell " + esc(c.pinch_risk) + "'>" +
      "<div class='hm-top'><span>" + esc(c.player) + " (" + c.remaining_comfort + "/" + c.total_comfort + ")</span>" +
      "<span class='hm-risk'>" + esc(c.pinch_risk) + "</span></div>" +
      "<div class='hm-meta'>" + c.locked_count + " locked · " + c.banned_count + " banned · " + (c.total_comfort - c.remaining_comfort - c.locked_count - c.banned_count) + " picked</div>" +
      "<div class='hm-champs'>" + open + "</div></div>";
  };
  const rows = (s.heatmap.rows || []).map((r) =>
    "<tr><td><b>" + esc(r.role.toUpperCase()) + "</b></td><td>" + cell(r.team_a) + "</td><td>" + cell(r.team_b) + "</td></tr>"
  ).join("");
  el.innerHTML = "<p class='small muted'>Remaining comfort pool by role after Fearless locks, current bans and picks. Target THIN / CRITICAL roles to choke opponent options.</p>" +
    "<div class='table-scroll'><table class='hm-table'><thead><tr><th>Role</th><th>" + esc(s.heatmap.team_a_name) + "</th><th>" + esc(s.heatmap.team_b_name) + "</th></tr></thead><tbody>" + rows + "</tbody></table></div>";
}

/* ---------- export & quickstarts (v2) ---------- */
$("exportMdBtn").onclick = async () => {
  if (!state.sid) return;
  try {
    let md;
    if (window.FEARLESS_ENGINE) {
      md = window.FEARLESS_ENGINE.exportMarkdown(state.sid);
    } else {
      const res = await fetch("/api/series/" + state.sid + "/export?format=markdown");
      if (!res.ok) throw new Error(res.statusText);
      md = await res.text();
    }
    downloadFile("fearless-brief-" + state.sid + ".md", md, "text/markdown;charset=utf-8");
  } catch (e) { toast(e.message); }
};

$("exportJsonBtn").onclick = async () => {
  if (!state.sid) return;
  try {
    const data = await api("/api/series/" + state.sid + "/export?format=json");
    downloadFile("fearless-brief-" + state.sid + ".json", JSON.stringify(data, null, 2), "application/json;charset=utf-8");
  } catch (e) { toast(e.message); }
};

if ($("qsBo5Btn")) {
  $("qsBo5Btn").onclick = () => { $("bestOf").value = "5"; $("startBtn").click(); };
}
async function openQuickstart(tab) {
  try {
    const s = await post("/api/series", {
      team_a: $("teamA").value, team_b: $("teamB").value,
      best_of: 5, mode: "hard", a_side_game1: "blue"
    });
    state.sid = s.series.id; state.scoutTeam = null;
    $("welcome").hidden = true; $("seriesbar").hidden = false; $("layout").hidden = false;
    render(s);
    const past = await api("/api/team/" + s.team_a.team_id + "/series");
    const valid = past.filter((p) => p.games.length && p.games.every((g) => g.teams.some((t) => t.team_id === s.series.team_a)));
    const bo5 = valid.find((p) => p.games.length >= 3) || valid[0];
    if (bo5) {
      const gTarget = Math.min(3, bo5.games.length);
      render(await post("/api/series/" + s.series.id + "/replay", { series_id: bo5.series_id, through_game: gTarget }));
    }
    if (tab === "scout") state.scoutGame = "3+";
    const tabBtn = document.querySelector("#rightTabs button[data-tab='" + tab + "']");
    if (tabBtn) await tabBtn.onclick();
    if (tab === "scout") {
      const heading = $("lateSeriesShift");
      if (state.tab === "scout" && heading) heading.scrollIntoView({block: "start"});
    }
  } catch (e) { toast(e.message); }
}
if ($("qsPinchBtn")) $("qsPinchBtn").onclick = () => openQuickstart("heatmap");
if ($("qsShiftBtn")) $("qsShiftBtn").onclick = () => openQuickstart("scout");

(window.FEARLESS_READY || Promise.resolve()).then(() => boot()).catch((e) => toast("Could not load: " + e.message));
