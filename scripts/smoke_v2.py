"""Playwright end-to-end smoke test for Fearless Room v2 (FastAPI + Static Web Demo)."""
from __future__ import annotations

import pathlib
import sys

from playwright.sync_api import ViewportSize, sync_playwright


def run_suite(base_url: str, label: str, out_dir: pathlib.Path) -> list[str]:
    problems: list[str] = []
    out_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        context = browser.new_context(viewport=ViewportSize(width=1600, height=1000), accept_downloads=True)
        page = context.new_page()
        page.on("pageerror", lambda e: problems.append(f"[{label}] pageerror: {e}"))
        page.on("console", lambda m: problems.append(f"[{label}] console.error: {m.text}") if m.type == "error" else None)
        page.on("response", lambda r: problems.append(f"[{label}] http {r.status}: {r.url}") if r.status >= 400 else None)

        page.goto(base_url, wait_until="networkidle")
        page.wait_for_selector("#qsPinchBtn", state="visible", timeout=10000)
        page.screenshot(path=str(out_dir / f"{label}-01-welcome.png"))

        # Click one-click Game 3 Fearless Pinch quickstart
        page.click("#qsPinchBtn")
        page.wait_for_selector("#layout:not([hidden])", timeout=10000)
        page.wait_for_selector("#tabHeatmap .hm-table", timeout=10000)

        vault_count = page.locator("#vault .pill, #vault span").count()
        hm_rows = page.locator("#tabHeatmap tbody tr").count()
        if hm_rows != 5:
            problems.append(f"[{label}] Expected 5 heatmap rows, got {hm_rows}")

        # Execute 10 draft actions (6 bans + 4 picks) to populate Live Comp Diagnostics
        for _ in range(10):
            btn = page.locator("#champGrid .champ:not(.unavail)").first
            btn.click()
            page.wait_for_timeout(80)

        page.wait_for_selector("#compStrip .comp-card", timeout=5000)
        comp_cards = page.locator("#compStrip .comp-card").count()
        if comp_cards != 2:
            problems.append(f"[{label}] Expected 2 comp cards, got {comp_cards}")

        page.screenshot(path=str(out_dir / f"{label}-02-game3-heatmap-comp.png"))

        # Test Suggestions, How-to-win, Win estimate, Scouting tabs
        for tab in ("suggest", "cards", "win", "scout"):
            page.click(f"#rightTabs button[data-tab='{tab}']")
            page.wait_for_timeout(120)

        page.screenshot(path=str(out_dir / f"{label}-03-scouting.png"))

        # Test Markdown and JSON export downloads
        with page.expect_download(timeout=5000) as dl_md:
            page.click("#exportMdBtn")
        md_name = dl_md.value.suggested_filename
        if not md_name.endswith(".md"):
            problems.append(f"[{label}] Bad md download filename: {md_name}")

        with page.expect_download(timeout=5000) as dl_js:
            page.click("#exportJsonBtn")
        js_name = dl_js.value.suggested_filename
        if not js_name.endswith(".json"):
            problems.append(f"[{label}] Bad json download filename: {js_name}")

        # Test Model check modal
        page.click("#modelBtn")
        page.wait_for_selector("#modelDlg[open]", timeout=5000)
        page.screenshot(path=str(out_dir / f"{label}-04-model.png"))

        print(f"[{label}] OK: vault_items={vault_count}, hm_rows={hm_rows}, comp_cards={comp_cards}, md={md_name}, json={js_name}")
        browser.close()
    return problems


def main() -> int:
    out_dir = pathlib.Path("submission/screens-v2")
    all_problems: list[str] = []
    for arg in sys.argv[1:]:
        label, url = arg.split("=", 1)
        all_problems.extend(run_suite(url, label, out_dir))
    if all_problems:
        print("SMOKE FAILURES:")
        for p in all_problems:
            print(" -", p)
        return 1
    print("ALL PLAYWRIGHT SMOKE CHECKS PASSED WITH 0 ERRORS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
