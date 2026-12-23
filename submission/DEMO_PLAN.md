# Demo video plan (max 3:00, public on YouTube)

Zero-cost pipeline: Playwright drives the installed Chrome and records the screen, ffmpeg joins the clips and adds captions. Narration is optional: burned-in captions are enough and avoid voice recording. No copyrighted music. Avoid Riot logos and champion artwork; the UI uses champion names only.

## Storyboard

| Time | Screen | Caption / narration |
|---|---|---|
| 0:00–0:15 | Welcome screen, then setup bar | "Fearless Draft removes every champion picked earlier in the series. Coaches plan five drafts that depend on each other." |
| 0:15–0:35 | Start Cloud9 Kia vs FlyQuest, Bo5. Play Game 1 bans and picks using suggestion cards | "Fearless Room runs the series draft in order. Each suggestion lists its reasons." |
| 0:35–0:55 | Switch to Game 2: vault shows 10 locked champions, locked tiles greyed | "Locks carry into the next game automatically, for both teams." |
| 0:55–1:20 | Left column pool depth for both teams; What-if tab | "Each player's remaining comfort pool is counted. What-if shows what the next game looks like if certain picks happen now." |
| 1:20–1:45 | How to win cards | "Notes come from the data, with counts and sample sizes. Small samples are flagged." |
| 1:45–2:05 | Scouting tab, then Self-scout | "Tendencies by game number, phase-one bans, early objective habits, and our own predictable patterns." |
| 2:05–2:20 | Win estimate tab and Model check | "A draft win estimate with its range, checked on held-out series. It is a direction, not a forecast." |
| 2:20–2:40 | Load past series, jump to start of Game 3 | "Replay a real series and continue from any game." |
| 2:40–2:52 | Prep sheet | "One printable prep sheet for the series." |
| 2:52–3:00 | Repo / closing | "Built with [JetBrains tools]. Runs locally." |

## Recording steps

1. Start the app with the GRID dataset present: `PORT=8837 ./scripts/run.sh`.
2. Record with `python scripts/record_demo.py http://127.0.0.1:8837` (1600x1000). It drives the walkthrough, writes `submission/captions.srt` and renders `submission/demo.mp4`. Current draft: 1:59.
3. Join and caption with ffmpeg, for example:
   `ffmpeg -i raw.webm -vf "subtitles=submission/captions.srt" -c:v libx264 -pix_fmt yuv420p submission/demo.mp4`
4. Check length is under 3:00 and watch it once end to end.
5. Upload to YouTube as Public (or Unlisted is not accepted: the rules require publicly visible). Uploading needs the YouTube account, so confirm before uploading.

## Checks before upload

- Under 3:00.
- Shows the project working end to end.
- Says what problem, for whom, why it matters.
- Only small excerpts of GRID-derived results on screen.
