"""Regression coverage for the coach brief and its printable/browser exports."""
import importlib
import json
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fearless.analysis.brief import build_brief_data, render_brief_markdown
from fearless.analysis.macro import macro_profile
from fearless.analysis.outlook import opponent_outlook
from fearless.analysis.recommend import Analyzer
from fearless.analysis.shift import late_series_shift
from fearless.analysis.tendencies import tendencies
from fearless.demo_data import generate_demo_dataset
from fearless.series_state import SERIES, SeriesState
from fearless.stats import rate
from fearless.store import Store


ROOT = Path(__file__).resolve().parent.parent
SECTIONS = (
    "Opponent Ban Priorities & Side Splits",
    "Fearless Pool Depth & Role Pinch Alerts",
    "Live Composition Diagnostics",
    "Data-Backed How-to-Win Cards",
    "Fearless Vault & Coach Notes",
)


@pytest.fixture(scope="module")
def store():
    return Store(generate_demo_dataset(seed=7, n_series=120), "synthetic demo (live web)")


@pytest.fixture(params=["hard", "soft", "off"])
def game3(store, request):
    a, b = [t["team_id"] for t in store.team_list()[:2]]
    state = SeriesState(a, b, best_of=5, mode=request.param, id="web-1")
    champs = [c["name"] for c in store.champion_list()]
    assert len(champs) >= 48
    for game, selections in ((1, champs[:20]), (2, champs[20:40]), (3, champs[40:48])):
        for champion in selections:
            state.apply(champion, game)
    state.current = 3
    state.notes = {"general": "Contest dragon & save <flash>", "game3": "Deny their jungle"}
    return state


@pytest.fixture
def empty_snapshot():
    return {
        "series": {"id": "empty", "best_of": 3, "mode": "hard", "notes": {}},
        "game_number": 1,
        "source": "synthetic test",
        "team_a": {"team_id": "a", "name": "Us", "side": "blue"},
        "team_b": {"team_id": "b", "name": "Them", "side": "red"},
        "win": {"team_a_win": 0.5, "blue_win": 0.5, "low": 0.4, "high": 0.6},
        "fearless_locked": {}, "heatmap": {"rows": []}, "comp": {}, "cards": [],
    }


def test_build_brief_empty_and_render_fallbacks(store, empty_snapshot):
    brief = build_brief_data(store, empty_snapshot)
    assert brief["sample"] == {"games": 0, "series": 0}
    assert brief["ban_priorities"] == brief["opponent_top_picks"] == []
    assert brief["fearless_vault"] == {}


def test_render_empty_brief_fallbacks(store, empty_snapshot):
    brief = build_brief_data(store, empty_snapshot)
    markdown = render_brief_markdown(brief)
    assert all(section in markdown for section in SECTIONS)
    assert "0 games / 0 series" in markdown
    assert "No significant cards" in markdown
    assert "Locked champions (0)" in markdown and "None yet" in markdown
    assert "### Coach Notes" not in markdown


def test_build_brief_complete_preserves_counts_notes_and_lock_names(store, game3, empty_snapshot):
    snap = empty_snapshot
    snap["series"] = game3.to_dict()
    snap["game_number"] = 3
    snap["team_a"].update(team_id=game3.team_a, name=store.team_name(game3.team_a))
    snap["team_b"].update(team_id=game3.team_b, name=store.team_name(game3.team_b))
    snap["fearless_locked"] = game3.fearless_locked(3)
    brief = build_brief_data(store, snap)
    expected = tendencies(store, game3.team_b)
    assert brief["sample"] == expected["sample"]
    assert brief["opponent_macro"] == macro_profile(store, game3.team_b)
    assert brief["ban_priorities"][0]["phase1_bans"] == expected["all"]["bans_phase_1"][0]["count"]
    assert brief["opponent_top_picks"][0]["n"] == expected["all"]["picks"][0]["n"]
    assert brief["notes"] == game3.notes
    assert brief["fearless_vault"] == game3.fearless_locked(3)
    for champion, metadata in brief["fearless_vault"].items():
        assert metadata == snap["fearless_locked"][champion]
        assert metadata["game"] in (1, 2)
        assert metadata["team_id"] in (game3.team_a, game3.team_b)


def test_render_complete_brief_with_evidence_and_notes(store, game3, empty_snapshot):
    snap = empty_snapshot
    snap["series"] = game3.to_dict()
    snap["game_number"] = 3
    snap["team_a"].update(team_id=game3.team_a, name=store.team_name(game3.team_a))
    snap["team_b"].update(team_id=game3.team_b, name=store.team_name(game3.team_b))
    snap["fearless_locked"] = game3.fearless_locked(3)
    snap["heatmap"] = {"rows": [{"role": "top",
        "team_a": {"player": "A", "remaining_comfort": 2, "total_comfort": 4, "pinch_risk": "thin"},
        "team_b": {"player": "B", "remaining_comfort": 1, "total_comfort": 3,
                   "pinch_risk": "critical", "remaining_champs": ["Ahri"]}}]}
    snap["comp"] = {"blue": {"identity": "Test", "ap_pct": 40, "ad_pct": 60,
        "engage": 50, "frontline": 30, "early": 60, "late": 40,
        "warnings": [{"severity": "high", "text": "Thin frontline"}]},
        "edges": ["Blue holds early tempo edge"]}
    snap["cards"] = [{"title": "Deny jungle", "text": "Prioritize Vi", "evidence": "3/5 games"}]
    brief = build_brief_data(store, snap)
    markdown = render_brief_markdown(brief)
    assert all(section in markdown for section in SECTIONS)
    assert "**Game 3**" in markdown and "Directional draft estimate" in markdown
    assert f"Locked champions ({len(game3.fearless_locked(3))})" in markdown
    assert all(name in markdown for name in game3.fearless_locked(3))
    assert all(note in markdown for note in game3.notes.values())
    assert "2/4 [THIN]" in markdown and "1/3 [CRITICAL]" in markdown and "open: Ahri" in markdown
    assert "40% AP / 60% AD" in markdown and "[HIGH] Thin frontline" in markdown
    assert "Blue holds early tempo edge" in markdown
    assert "Deny jungle" in markdown and "Prioritize Vi" in markdown and "3/5 games" in markdown
    for row in (brief["ban_priorities"][0], brief["opponent_top_picks"][0]):
        count = row.get("phase1_bans", row.get("count"))
        assert f"{count}/{row['n']}" in markdown


class ParsedHtml(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = []
        self.headings = []
        self.text = []
        self._heading = None

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._heading = []

    def handle_data(self, data):
        self.text.append(data)
        if self._heading is not None:
            self._heading.append(data)

    def handle_endtag(self, tag):
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._heading is not None:
            self.headings.append("".join(self._heading))
            self._heading = None


def parse_html(text):
    parser = ParsedHtml()
    parser.feed(text)
    return parser


@pytest.fixture
def server_sheet(store, game3, monkeypatch):
    api = importlib.import_module("fearless.api.app")
    analyzer = Analyzer(store)
    monkeypatch.setattr(api, "load_store", lambda: store)
    monkeypatch.setattr(api, "get_analyzer", lambda _: analyzer)
    game3.notes = {"<img src=x onerror=alert(1)>": "<script>alert('note')</script> & tactics"}
    game3.games[0][0]["champion"] = "<svg onload=alert(2)>"
    monkeypatch.setitem(SERIES, game3.id, game3)
    response = TestClient(api.app).get(f"/series/{game3.id}/prep-sheet")
    assert response.status_code == 200
    return response.text


def test_printable_server_escapes_coach_and_draft_text(server_sheet):
    page = parse_html(server_sheet)
    assert not {"script", "img", "svg"}.intersection(page.tags)
    text = " ".join(page.text)
    assert "<script>alert('note')</script> & tactics" in text
    assert "<img src=x onerror=alert(1)>" in text
    assert "<svg onload=alert(2)>" in text
    assert "@media print" in server_sheet


def test_printable_server_has_brief_sections(server_sheet):
    headings = parse_html(server_sheet).headings
    missing = [section for section in SECTIONS if not any(section in heading for heading in headings)]
    assert not missing, f"Missing headings: {missing}; got {headings}"


@pytest.fixture
def browser_brief(store, game3):
    if not shutil.which("node"):
        pytest.skip("Node is not installed")
    extra_actions = []
    for champion in [c["name"] for c in store.champion_list()][48:60]:
        extra_actions.append(game3.apply(champion, 3))
    del game3.games[2][-len(extra_actions):]
    fixture = {
        "state": game3.to_dict(),
        "extra_actions": extra_actions,
        "tendencies": tendencies(store, game3.team_b),
        "macro": macro_profile(store, game3.team_b),
        "shift": late_series_shift(store, game3.team_b),
    }
    js = """
const fs = require('fs');
const fixture = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
bundle.tendencies[fixture.state.team_b] = fixture.tendencies;
bundle.macro[fixture.state.team_b] = fixture.macro;
const {pivot_sample, role_pivots, ...comparison} = fixture.shift;
bundle.shifts[fixture.state.team_b] = {comparisons: {'3+': comparison}, pivot_sample, role_pivots};
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const post = (path, body) => window.FEARLESS_ENGINE.handle(path, {method: 'POST', body: JSON.stringify(body)});
  const s = fixture.state;
  const initial = await post('/api/series', {team_a: s.team_a, team_b: s.team_b, best_of: s.best_of, mode: s.mode});
  for (let i = 0; i < s.games.length; i++) initial.series.games[i].push(...s.games[i]);
  const path = '/api/series/' + initial.series.id;
  for (const [key, text] of Object.entries(s.notes)) await post(path + '/notes', {key, text});
  const snap = await post(path + '/game', {game_number: s.current});
  const result = JSON.parse(JSON.stringify({snapshot: snap, brief: await window.FEARLESS_ENGINE.handle(path + '/export?format=json'),
    markdown: window.FEARLESS_ENGINE.exportMarkdown(initial.series.id), html: window.FEARLESS_ENGINE.prepSheetHtml(initial.series.id)}));
  initial.series.games[2].push(...fixture.extra_actions);
  result.completed = {snapshot: await window.FEARLESS_ENGINE.handle(path),
    markdown: window.FEARLESS_ENGINE.exportMarkdown(initial.series.id), html: window.FEARLESS_ENGINE.prepSheetHtml(initial.series.id)};
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, input=json.dumps(fixture),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def test_game3_browser_fixture_has_same_state_and_locks(game3, browser_brief):
    snap = browser_brief["snapshot"]
    assert snap["series"]["games"] == game3.games
    assert snap["series"]["notes"] == game3.notes
    assert snap["game_number"] == game3.current == 3
    assert snap["fearless_locked"] == game3.fearless_locked(3)
    assert len(snap["fearless_locked"]) == (0 if game3.mode == "off" else 20)


def test_game3_browser_structured_brief_matches_python(store, browser_brief):
    python_brief = build_brief_data(store, browser_brief["snapshot"])
    assert browser_brief["brief"] == python_brief


def test_game3_browser_brief_preserves_lock_metadata(game3, browser_brief):
    vault = browser_brief["brief"]["fearless_vault"]
    assert vault == game3.fearless_locked(3)
    for metadata in vault.values():
        assert metadata["game"] in (1, 2)
        assert metadata["team_id"] in (game3.team_a, game3.team_b)


def test_game3_browser_markdown_matches_python(store, browser_brief):
    python_brief = build_brief_data(store, browser_brief["snapshot"])
    assert browser_brief["markdown"] == render_brief_markdown(python_brief)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_browser_brief_rounds_exact_rate_ties_like_python():
    js = """
const fs = require('fs');
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
const [a, b] = bundle.teams.slice(0, 2).map(t => t.team_id);
for (const key of ['picks', 'bans_phase_1']) {
  Object.assign(bundle.tendencies[b].all[key][0], {count: 1, n: 16, rate: 1 / 16});
}
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const snap = await window.FEARLESS_ENGINE.handle('/api/series', {
    method: 'POST', body: JSON.stringify({team_a: a, team_b: b})
  });
  console.log(JSON.stringify(await window.FEARLESS_ENGINE.handle('/api/series/' + snap.series.id + '/export?format=json')));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    brief = json.loads(result.stdout)
    assert brief["ban_priorities"][0]["rate"] == round(1 / 16, 3)
    assert brief["opponent_top_picks"][0]["rate"] == round(1 / 16, 3)


def test_completed_browser_brief_omits_open_picks_heading(browser_brief):
    completed = browser_brief["completed"]
    assert completed["snapshot"]["next_step"] is None
    assert "opponent picks still open" not in completed["markdown"].lower()
    assert "opponent picks still open" not in " ".join(parse_html(completed["html"]).headings).lower()
    assert "late-series shift" in completed["markdown"].lower()


def test_printable_browser_escapes_notes(browser_brief):
    page = parse_html(browser_brief["html"])
    assert not {"script", "flash"}.intersection(page.tags)
    assert "Contest dragon & save <flash>" in " ".join(page.text)
    assert "@media print" in browser_brief["html"]


def test_printable_browser_has_brief_sections(browser_brief):
    headings = parse_html(browser_brief["html"]).headings
    missing = [section for section in SECTIONS if not any(section in heading for heading in headings)]
    assert not missing, f"Missing headings: {missing}; got {headings}"


@pytest.fixture
def evidence():
    outlook = {
        "basis": "3+", "n": 10, "reason": None,
        "rows": [{"champion": "<img src=x onerror=alert(1)>", "role": "mid",
                  **rate(3, 10)}],
    }
    rules = {"hard": 8, "soft": 4, "off": 3, "unknown": 1}
    sample = {"series": 16, "game1_games": 16, "later_games": 16, "low_sample": False,
              "rules": rules, "rules_summary": "Draft rules: hard Fearless 8, soft Fearless 4, off 3, unknown 1."}
    shift = {
        "game": "3+", "sample": sample,
        "picks_positive": [{"champion": "<svg onload=alert(2)>", "game1_count": 1,
                            "game1_rate": 0.0625, "later_count": 10, "later_rate": 0.625, "delta_pp": 56.25}],
        "picks_negative": [{"champion": "DownPick", "game1_count": 4,
                            "game1_rate": 0.25, "later_count": 2, "later_rate": 0.125, "delta_pp": -12.5}],
        "bans_phase_1": [{"champion": "BanTarget", "game1_count": 1,
                          "game1_rate": 0.0625, "later_count": 8, "later_rate": 0.5, "delta_pp": 43.75}],
        "pivot_sample": {"series": 4, "games": 7, "low_sample": False,
                         "rules": {"hard": 2, "soft": 1, "off": 1, "unknown": 0},
                         "rules_summary": "Draft rules: hard Fearless 2, soft Fearless 1, off 1."},
        "role_pivots": [{"role": "mid", "from": "UsualPick", "n": 7, "low_sample": False,
                         "replacements": [{"champion": "<script>alert(3)</script>", "count": 4, "rate": 4 / 7}]}],
        "reason": None,
    }
    return outlook, shift


@pytest.mark.parametrize("field", ["opponent_picks_still_open", "late_series_shift"])
def test_new_brief_fields_match_actual_snapshot_and_shift(store, game3, monkeypatch, field):
    api = importlib.import_module("fearless.api.app")
    monkeypatch.setattr(api, "load_store", lambda: store)
    monkeypatch.setattr(api, "get_analyzer", lambda _: Analyzer(store))
    monkeypatch.setitem(SERIES, game3.id, game3)
    snap = api.snapshot(game3.id)
    assert snap["opponent_outlook"] == opponent_outlook(store, game3, 3)
    brief = build_brief_data(store, snap)
    expected = {"opponent_picks_still_open": snap["opponent_outlook"],
                "late_series_shift": late_series_shift(store, game3.team_b, "3+")}
    assert brief[field] == expected[field]


@pytest.fixture
def evidence_brief(store, empty_snapshot, evidence):
    brief = build_brief_data(store, empty_snapshot)
    brief["opponent_picks_still_open"], brief["late_series_shift"] = evidence
    return brief


def test_markdown_open_picks_includes_role_count_and_interval(evidence_brief):
    markdown = render_brief_markdown(evidence_brief)
    outlook = evidence_brief["opponent_picks_still_open"]
    row = outlook["rows"][0]
    assert "opponent picks still open" in markdown.lower()
    assert row["champion"] in markdown and row["role"] in markdown.lower()
    assert "3/10" in markdown and "95%" in markdown
    assert str(round(100 * row["ci_low"])) in markdown
    assert str(round(100 * row["ci_high"])) in markdown
    assert "3+" in markdown


def test_markdown_shift_includes_counts_rules_pivots_and_observed_label(evidence_brief):
    markdown = render_brief_markdown(evidence_brief)
    lower = markdown.lower()
    assert "late-series shift" in lower
    assert "observed" in lower and ("not" in lower and ("cause" in lower or "causal" in lower))
    assert "16 series" in lower and "16 later games" in lower
    assert evidence_brief["late_series_shift"]["sample"]["rules_summary"] in markdown
    assert "+56.2 pts" in markdown
    for token in ("<svg onload=alert(2)>", "DownPick", "BanTarget", "1/16", "10/16", "4/16", "2/16", "8/16"):
        assert token in markdown
    assert "role pivot" in lower and "UsualPick" in markdown
    assert "<script>alert(3)</script>" in markdown and "4/7" in markdown
    assert evidence_brief["late_series_shift"]["pivot_sample"]["rules_summary"] in markdown


def test_markdown_empty_reasons_are_preserved(evidence_brief):
    evidence_brief["opponent_picks_still_open"].update(n=0, rows=[], reason="No history <yet> & tactics.")
    shift = evidence_brief["late_series_shift"]
    shift.update(reason="No matched <series> & games.", picks_positive=[], picks_negative=[], bans_phase_1=[], role_pivots=[])
    shift["sample"].update(series=0, game1_games=0, later_games=0)
    shift["pivot_sample"].update(series=0, games=0)
    markdown = render_brief_markdown(evidence_brief)
    assert "No history <yet> & tactics." in markdown
    assert "No matched <series> & games." in markdown
    assert "no observed role pivots" in markdown.lower()


def test_completed_draft_omits_open_picks_heading(store, game3, monkeypatch):
    api = importlib.import_module("fearless.api.app")
    monkeypatch.setattr(api, "load_store", lambda: store)
    monkeypatch.setattr(api, "get_analyzer", lambda _: Analyzer(store))
    monkeypatch.setitem(SERIES, game3.id, game3)
    for champion in [c["name"] for c in store.champion_list()][48:60]:
        game3.apply(champion, 3)
    snap = api.snapshot(game3.id)
    assert snap["next_step"] is None
    markdown = render_brief_markdown(build_brief_data(store, snap))
    assert "opponent picks still open" not in markdown.lower()
    assert "late-series shift" in markdown.lower()


@pytest.fixture
def rich_server_sheet(store, monkeypatch, evidence):
    api = importlib.import_module("fearless.api.app")
    brief_module = importlib.import_module("fearless.analysis.brief")
    shift_module = importlib.import_module("fearless.analysis.shift")
    a, b = [t["team_id"] for t in store.team_list()[:2]]
    game3 = SeriesState(a, b, best_of=5, mode="hard", id="rich-sheet")
    game3.current = 3
    monkeypatch.setattr(api, "load_store", lambda: store)
    monkeypatch.setattr(api, "get_analyzer", lambda _: Analyzer(store))
    monkeypatch.setitem(SERIES, game3.id, game3)
    real_snapshot = api.snapshot

    def snapshot_with_evidence(*args, **kwargs):
        snap = real_snapshot(*args, **kwargs)
        snap["opponent_outlook"] = evidence[0]
        return snap

    monkeypatch.setattr(api, "snapshot", snapshot_with_evidence)
    fake_shift = lambda *args, **kwargs: evidence[1]
    monkeypatch.setattr(shift_module, "late_series_shift", fake_shift)
    monkeypatch.setattr(brief_module, "late_series_shift", fake_shift, raising=False)
    monkeypatch.setattr(api, "late_series_shift", fake_shift)
    response = TestClient(api.app).get(f"/series/{game3.id}/prep-sheet")
    assert response.status_code == 200
    return response.text


@pytest.fixture
def rich_browser_sheet(store, evidence):
    if not shutil.which("node"):
        pytest.skip("Node is not installed")
    teams = [t["team_id"] for t in store.team_list()[:2]]
    fixture = {"teams": teams, "outlook": evidence[0], "shift": evidence[1]}
    js = """
const fs = require('fs');
const f = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
const opponent = f.teams[1], row = f.outlook.rows[0];
bundle.champions.push({name: row.champion, role: row.role, roles: [row.role]});
bundle.tendencies[opponent]['1'].games = f.outlook.n;
bundle.outlook_picks[opponent]['1'] = [{champion: row.champion, count: row.count}];
const {pivot_sample, role_pivots, ...comparison} = f.shift;
bundle.shifts[opponent] = {comparisons: {'3+': comparison}, pivot_sample, role_pivots};
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const snap = await window.FEARLESS_ENGINE.handle('/api/series', {
    method: 'POST', body: JSON.stringify({team_a: f.teams[0], team_b: opponent, best_of: 5, mode: 'hard'})
  });
  console.log(JSON.stringify({outlook: snap.opponent_outlook,
    html: window.FEARLESS_ENGINE.prepSheetHtml(snap.series.id)}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, input=json.dumps(fixture),
                            capture_output=True, text=True, check=True)
    output = json.loads(result.stdout)
    assert output["outlook"]["rows"][0]["champion"] == evidence[0]["rows"][0]["champion"]
    return output["html"]


@pytest.mark.parametrize("sheet", ["rich_server_sheet", "rich_browser_sheet"])
def test_printable_new_sections_and_evidence(sheet, request):
    page = parse_html(request.getfixturevalue(sheet))
    headings = " ".join(page.headings).lower()
    text = " ".join(page.text)
    assert "opponent picks still open" in headings
    assert "late-series shift" in headings and "role pivot" in headings
    assert "+56.2 pts" in text
    for token in ("3/10", "95%", "DownPick", "BanTarget", "UsualPick", "4/7"):
        assert token in text
    assert "observed" in text.lower()


@pytest.mark.parametrize("sheet", ["rich_server_sheet", "rich_browser_sheet"])
def test_printable_new_fields_escape_injected_values(sheet, request):
    page = parse_html(request.getfixturevalue(sheet))
    assert not {"script", "img", "svg"}.intersection(page.tags)
    text = " ".join(page.text)
    for value in ("<img src=x onerror=alert(1)>", "<svg onload=alert(2)>", "<script>alert(3)</script>"):
        assert value in text
