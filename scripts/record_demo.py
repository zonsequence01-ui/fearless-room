"""Record a demo walkthrough of Fearless Room with Playwright and add captions with ffmpeg.

Usage: python scripts/record_demo.py [base_url]
Output: submission/demo_raw.webm, submission/captions.srt, submission/demo.mp4 (all git-ignored).
Requires the app to be running with the GRID dataset for real numbers.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import time

from playwright.sync_api import ViewportSize, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8837"
OUT = pathlib.Path(__file__).resolve().parent.parent / "submission"
OUT.mkdir(exist_ok=True)
W, H = 1600, 1000

captions: list[tuple[float, float, str]] = []


def main() -> None:
    t0 = time.time()

    def mark(text: str, seconds: float) -> None:
        start = time.time() - t0
        captions.append((start, start + seconds, text))

    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        ctx = browser.new_context(viewport=ViewportSize(width=W, height=H), record_video_dir=str(OUT / "video"),
                                  record_video_size=ViewportSize(width=W, height=H))
        page = ctx.new_page()
        page.goto(BASE + "/", wait_until="networkidle")
        mark("Fearless Draft removes every champion picked earlier in a series. Coaches plan five drafts that depend on each other.", 12)
        page.wait_for_timeout(12000)

        opts = page.eval_on_selector_all("#teamB option", "els => els.map(e => [e.value, e.textContent])")
        fq = next((v for v, t in opts if "FlyQuest" in t), opts[0][0])
        page.select_option("#teamB", fq)
        page.click("#startBtn")
        page.wait_for_selector("#layout:not([hidden])")
        mark("Fearless Room runs the series draft in order. Each suggestion lists its reasons.", 8)
        page.wait_for_timeout(3000)

        for i in range(20):
            use = page.query_selector_all("#tabSuggest button[data-c]")
            if use and i % 2 == 0:
                use[i % len(use)].click()
            else:
                btns = page.query_selector_all("#champGrid .champ:not(.unavail)")
                btns[(i * 5) % len(btns)].click()
            page.wait_for_timeout(650)
        page.wait_for_timeout(1500)

        page.click("#gameTabs button[data-g='2']")
        mark("Locks carry into the next game automatically, for both teams.", 9)
        page.wait_for_timeout(9000)
        for i in range(8):
            btns = page.query_selector_all("#champGrid .champ:not(.unavail)")
            btns[(i * 7 + 2) % len(btns)].click()
            page.wait_for_timeout(600)

        page.click("#rightTabs button[data-tab='plan']")
        mark("Each player's remaining comfort pool is counted. What-if shows the next game if certain picks happen now.", 11)
        page.wait_for_timeout(11000)

        page.click("#rightTabs button[data-tab='cards']")
        mark("How-to-win notes come from the data, with counts and sample sizes. Small samples are flagged.", 11)
        page.wait_for_timeout(11000)

        page.click("#rightTabs button[data-tab='scout']")
        mark("Tendencies by game number, phase-one bans and early objective habits.", 8)
        page.wait_for_timeout(8000)
        self_btn = page.query_selector("#tabScout button:has-text('Self-scout')")
        if self_btn:
            self_btn.click()
            mark("Self-scout shows our own predictable patterns.", 6)
            page.wait_for_timeout(6000)

        page.click("#rightTabs button[data-tab='win']")
        mark("A draft win estimate with its range, updated after every pick.", 7)
        page.wait_for_timeout(7000)
        page.click("#modelBtn")
        mark("Checked on held-out series. It is a direction, not a forecast.", 7)
        page.wait_for_timeout(7000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(500)

        page.click("#replayBtn")
        mark("Replay a real series and continue from any game.", 8)
        page.wait_for_timeout(4000)
        btns = page.query_selector_all("#replayList button[data-g='3']")
        if btns:
            btns[0].click()
        page.wait_for_timeout(4500)

        page.click("#rightTabs button[data-tab='notes']")
        page.fill("#tabNotes textarea", "Game 3: keep one comfort jungle pick for later.")
        page.wait_for_timeout(1500)
        href = page.get_attribute("#sheetLink", "href")
        page.goto(BASE + href, wait_until="networkidle")
        mark("One printable prep sheet for the series. Fearless Room runs locally.", 8)
        page.mouse.wheel(0, 900)
        page.wait_for_timeout(4000)
        page.mouse.wheel(0, 1400)
        page.wait_for_timeout(3500)

        video = page.video
        ctx.close()
        raw = OUT / "demo_raw.webm"
        if raw.exists():
            raw.unlink()
        video.save_as(str(raw))
        browser.close()

    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"

    srt = OUT / "captions.srt"
    srt.write_text("\n".join(f"{i}\n{ts(a)} --> {ts(b)}\n{txt}\n" for i, (a, b, txt) in enumerate(captions, 1)), encoding="utf-8")
    style = "FontName=DejaVu Sans,FontSize=11,PrimaryColour=&H00FFFFFF,OutlineColour=&H90000000,BorderStyle=3,MarginV=24"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                    "-vf", f"subtitles={srt}:force_style='{style}'",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", str(OUT / "demo.mp4")], check=True)
    dur = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(OUT / "demo.mp4")],
                         capture_output=True, text=True).stdout.strip()
    print("demo.mp4 duration:", dur, "seconds")


if __name__ == "__main__":
    main()
