import json
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_shift_and_outlook_markup():
    js = """
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('fearless/web/app.js', 'utf8');
const context = {esc: s => String(s), pct: x => Math.round(x * 100) + '%'};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('function shiftHtml('), source.indexOf('async function renderScout(')), context);
vm.runInContext(source.slice(source.indexOf('function opponentOutlookHtml('), source.indexOf('function renderSuggest(')), context);
const rules = 'Hard Fearless in all 23 series.';
const row = {champion: 'Example', game1_count: 7, later_count: 2, delta_pp: -28.1};
const shift = {game: '4', sample: {series: 23, game1_games: 23, later_games: 18, rules_summary: rules},
  picks_positive: [], picks_negative: [row], bans_phase_1: [row],
  pivot_sample: {games: 23, series: 23, rules_summary: rules},
  role_pivots: [{role: 'mid', from: 'Usual', n: 10, replacements: [{champion: 'Pivot', count: 4, rate: .4}]}]};
const outlook = {source: 'demo', game_number: 1, opponent_outlook: {n: 23, basis: '1',
  rows: [{champion: 'Example', role: 'mid', count: 7, n: 23, ci_low: .10, ci_high: .35}]}};
console.log(JSON.stringify({shift: context.shiftHtml(shift), outlook: context.opponentOutlookHtml(outlook)}));
"""
    output = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    result = json.loads(output.stdout)
    html = result["shift"]
    assert "23 series that reached Game 4." in html
    assert html.count("Hard Fearless in all 23 series.") == 1
    assert html.count("Observed history") == 1
    assert "Picked more often late" in html and "Picked less often late" in html
    assert "<th>Game 1</th><th>G4</th><th>Change</th>" in html
    assert "7/23" in html and "2/18" in html and "-28 pts" in html
    assert "<th>Role</th><th>Usual pick</th><th>Then played</th>" in html
    assert "Pivot 4/10 (40%)" in html
    assert "Ranges are 95% intervals." in result["outlook"]
    assert "7/23<span class='small muted interval'>10–35%</span>" in result["outlook"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_picker_filters_secondary_roles():
    js = """
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('fearless/web/app.js', 'utf8');
const elements = {search: {value: ''}, showLocked: {checked: false},
  champGrid: {innerHTML: '', querySelectorAll: () => []}};
const state = {role: 'mid', champs: [
  {name: 'Flex', role: 'top', roles: ['top', 'mid']},
  {name: 'TopOnly', role: 'top', roles: ['top']}
], snap: {unavailable: {}, next_step: null}};
const context = {state, $: id => elements[id], esc: s => String(s)};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('function renderGrid('), source.indexOf('async function choose(')), context);
context.renderGrid();
console.log(elements.champGrid.innerHTML);
"""
    output = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    assert 'data-c="Flex"' in output.stdout
    assert 'data-c="TopOnly"' not in output.stdout
