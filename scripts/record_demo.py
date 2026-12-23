"""Record a demo walkthrough of Fearless Room with Playwright and add captions with ffmpeg.

Usage: python scripts/record_demo.py [base_url]
Output: submission/demo_raw.webm, submission/captions.srt, submission/demo.mp4 (all git-ignored).

Captions sit in a 64 px band under the app, so they never cover the board or the prep sheet.
A closing card with the JetBrains tooling and the repository link is appended at the end.
Requires the app to be running with the GRID dataset for real numbers.
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import time

from playwright.sync_api import ViewportSize, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787"  # default port of scripts/run.sh
OUT = pathlib.Path(__file__).resolve().parent.parent / "submission"
OUT.mkdir(exist_ok=True)
W, H = 1600, 1000

captions: list[tuple[float, float, str]] = []

CONTENT_H = 936          # app area; the 64 px below it hold the captions
BAND_COLOR = "0x070b10"
CARD_SECONDS = 5.5
TARGET_SECONDS = 130.0   # about 2:10, well under the 3:00 limit
MAX_SPEED = 1.15

ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1600
PlayResY: 1000
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,27,&H00FFFFFF,&H000000FF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,2,120,120,17,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

CLOSING_HTML = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:1600px;height:1000px;background:#070b10;color:#e6edf3;
  font-family:"DejaVu Sans",Arial,sans-serif;display:flex;align-items:center;justify-content:center}
.card{text-align:center}
.logo{width:72px;height:72px;border-radius:20px;margin:0 auto 34px;
  background:linear-gradient(135deg,#3d9bff,#9b6bff)}
h1{font-size:58px;margin:0 0 30px;font-weight:700;letter-spacing:-.5px}
h1 span{color:#8c9bab;font-weight:400}
.tools{font-size:30px;color:#c9d4e0;margin:0 0 44px}
.tools b{color:#f2b84b;font-weight:600}
.repo{display:inline-block;font-size:32px;padding:14px 30px;border:1px solid #243140;border-radius:14px;
  background:#0f1620;color:#ffffff}
.meta{font-size:24px;color:#8c9bab;margin-top:22px}
</style></head><body><div class="card">
<div class="logo"></div>
<h1>Fearless Room <span>&mdash; Series-level Fearless Draft Prep</span></h1>
<p class="tools">Built &amp; inspected with <b>JetBrains PyCharm 2025.3</b> (.idea run configs + 0 Python inspection warnings)</p>
<div class="repo">github.com/zonsequence01-ui/fearless-room</div>
<div class="meta">MIT license &middot; runs locally with Demo Mode or GRID data</div>
</div></body></html>"""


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
        cs = int(round(t * 100))
        return f"{cs // 360000:02d}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"

    srt = OUT / "captions.srt"
    srt.write_text("\n".join(
        f"{i}\n{ts(a).replace('.', ',')} --> {ts(b).replace('.', ',')}\n{txt}\n"
        for i, (a, b, txt) in enumerate(captions, 1)), encoding="utf-8")

    # Captions as ASS at the video's own resolution, so FontSize is in pixels.
    ass = OUT / "captions.ass"
    events = "\n".join(f"Dialogue: 0,{ts(a)},{ts(b)},Default,,0,0,0,,{txt}" for a, b, txt in captions)
    ass.write_text(ASS_HEADER + events + "\n", encoding="utf-8")

    walk = OUT / "demo_walk.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                    "-vf", f"scale=-2:{CONTENT_H},pad={W}:{H}:(ow-iw)/2:0:color={BAND_COLOR},ass={ass}",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", str(walk)], check=True)

    card_png = OUT / "closing_card.png"
    render_closing_card(card_png)
    card = OUT / "closing_card.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-t", str(CARD_SECONDS), "-i", str(card_png),
                    "-vf", f"fade=t=in:st=0:d=0.5,scale={W}:{H},format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30", str(card)], check=True)

    walk_dur = duration(walk)
    # Keep the finished video near TARGET_SECONDS when recording ran long, capped at MAX_SPEED.
    speed = 1.0
    if walk_dur + CARD_SECONDS > TARGET_SECONDS:
        speed = min(MAX_SPEED, walk_dur / (TARGET_SECONDS - CARD_SECONDS))
    out_walk = walk_dur / speed
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(walk), "-i", str(card),
                    "-filter_complex",
                    f"[0:v]setpts=PTS/{speed:.4f},fps=30,setsar=1,format=yuv420p,"
                    f"fade=t=out:st={max(0.0, out_walk - 0.5):.2f}:d=0.5[a];"
                    f"[1:v]fps=30,setsar=1,format=yuv420p[b];[a][b]concat=n=2:v=1:a=0[v]",
                    "-map", "[v]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-r", "30",
                    "-movflags", "+faststart", str(OUT / "demo.mp4")], check=True)
    for tmp in (walk, card):
        tmp.unlink(missing_ok=True)
    print(f"demo.mp4 duration: {duration(OUT / 'demo.mp4'):.2f} s "
          f"(walkthrough {walk_dur:.2f} s at {speed:.3f}x + closing card {CARD_SECONDS} s)")


def duration(path: pathlib.Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip()
    return float(out)


def render_closing_card(path: pathlib.Path) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        page = browser.new_page(viewport=ViewportSize(width=W, height=H))
        page.set_content(CLOSING_HTML)
        page.wait_for_timeout(300)
        page.screenshot(path=str(path))
        browser.close()


if __name__ == "__main__":
    main()
