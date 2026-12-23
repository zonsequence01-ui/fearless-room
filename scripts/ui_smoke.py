"""Headless UI smoke test and screenshot capture (Playwright + installed Chrome).

Usage: python scripts/ui_smoke.py [base_url] [out_dir]
Exits non-zero if any page error, console error, failed request or broken check occurs.
"""
from __future__ import annotations

import pathlib
import sys

from playwright.sync_api import ViewportSize, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8837"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "submission/screens")
OUT.mkdir(parents=True, exist_ok=True)


def main() -> int:
    problems: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        page = browser.new_page(viewport=ViewportSize(width=1600, height=1000))
        page.on("pageerror", lambda e: problems.append(f"pageerror: {e}"))
        page.on("console", lambda m: problems.append(f"console: {m.text}") if m.type == "error" else None)
        page.on("response", lambda r: problems.append(f"http {r.status}: {r.url}") if r.status >= 400 else None)
        page.goto(BASE + "/", wait_until="networkidle")
        page.screenshot(path=str(OUT / "00-welcome.png"))

        # choose Cloud9 Kia vs an LCS opponent when available
        opts = page.eval_on_selector_all("#teamB option", "els => els.map(e => [e.value, e.textContent])")
        team_a = page.eval_on_selector("#teamA", "e => e.value")
        fq = next((v for v, t in opts if "FlyQuest" in t), next(v for v, t in opts if v != team_a))
        page.select_option("#teamB", fq)
        page.click("#startBtn")
        page.wait_for_selector("#layout:not([hidden])")
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "01-game1-start.png"))

        # play game 1: click the first available champion each step, 20 steps
        for i in range(20):
            btns = page.query_selector_all("#champGrid .champ:not(.unavail)")
            if not btns:
                problems.append("no available champion")
                break
            btns[(i * 3) % len(btns)].click()
            page.wait_for_timeout(150)
        page.screenshot(path=str(OUT / "02-game1-done.png"))
        done = page.inner_text("#turnbar")
        if "complete" not in done:
            problems.append(f"game 1 not complete: {done}")

        page.click("#gameTabs button[data-g='2']")
        page.wait_for_timeout(400)
        vault = page.inner_text("#vault")
        if not vault.strip():
            problems.append("fearless vault empty in game 2")
        locked = page.query_selector_all("#champGrid .champ.fearless")
        if len(locked) < 10:
            problems.append(f"expected 10 fearless-locked champions, saw {len(locked)}")
        page.screenshot(path=str(OUT / "03-game2-fearless.png"))

        for tab, name in (("cards", "04-how-to-win"), ("win", "05-win-estimate"), ("scout", "06-scouting"),
                          ("plan", "07-what-if"), ("notes", "08-notes"), ("suggest", "09-suggestions")):
            page.click(f"#rightTabs button[data-tab='{tab}']")
            page.wait_for_timeout(600)
            page.screenshot(path=str(OUT / f"{name}.png"))

        page.click("#rightTabs button[data-tab='notes']")
        page.fill("#tabNotes textarea", "Game 3: keep a comfort jungle pick for Blaber.")
        page.wait_for_timeout(700)
        href = page.get_attribute("#sheetLink", "href")
        sheet = page.request.get(BASE + href)
        if sheet.status != 200 or "Series prep" not in sheet.text():
            problems.append("prep sheet failed")
        sp = browser.new_page(viewport=ViewportSize(width=1000, height=1300))
        sp.goto(BASE + href)
        sp.screenshot(path=str(OUT / "10-prep-sheet.png"), full_page=True)

        page.click("#modelBtn")
        page.wait_for_timeout(400)
        page.screenshot(path=str(OUT / "11-model-check.png"))
        page.keyboard.press("Escape")

        # narrow layout
        page.set_viewport_size(ViewportSize(width=820, height=1100))
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "12-narrow.png"), full_page=True)
        browser.close()
    for p_ in problems:
        print("PROBLEM", p_)
    print("ui smoke:", "OK" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
