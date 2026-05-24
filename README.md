# x-draft-loader

Bulk-load a CSV of tweets into your X (Twitter) **Drafts** folder using
Playwright + Chrome DevTools Protocol.

Attaches to an already-logged-in Chrome session, so there is **no API key,
no credential handling, and no login automation**. Useful for content
batching, scheduled posting workflows, or any case where you want a stock
of drafts ready to send manually during a short window.

---

## Why CDP attach instead of the X API?

The X API now charges for write access and rate-limits aggressively even at
paid tiers. For low-volume personal use, attaching Playwright to a real
Chrome you already control is simpler, free, and uses your real session
cookies, so it behaves like you do.

---

## Technical highlights

- **CDP attach pattern** — connects to a user-launched Chrome via
  `chromium.connect_over_cdp("http://127.0.0.1:9222")` instead of
  spawning its own browser, so the existing logged-in session is reused.
- **Scoped DOM selectors** — X's compose UI mounts the same `data-testid`
  (`tweetTextarea_0`, `unsentButton`) in both the inline composer and the
  modal. Targeting `div[role="dialog"]:last-of-type` first avoids the
  cross-element collision that breaks most naive Playwright scripts.
- **Three-tier fallback for the Save dialog** — primary path is an Escape
  keypress (X's native shortcut), with a scoped DOM click and a full
  JS pointer-event dispatch sequence (`pointerdown` → `mousedown` →
  `pointerup` → `mouseup` → `click`) as fallbacks for when Playwright's
  click events don't fire React handlers.
- **Humanized timing** — randomized per-character typing delays
  (25–70ms), per-line pauses, and 45–150s between drafts with an 8%
  chance of an extra 120–300s "thinking" pause, all to avoid
  rate-limit triggers.
- **Resumable batches** — `START_FROM` / `BATCH_SIZE` constants let you
  process a CSV in chunks across multiple runs without re-doing work.

---

## Setup (one time)

```bash
git clone https://github.com/<your-username>/x-draft-loader.git
cd x-draft-loader

pip install -r requirements.txt
playwright install chromium
```

Launch Chrome with a **dedicated debug profile** so the automation never
touches your daily browser:

```bash
# macOS
/Applications/Google\ Chrome.app/Contents/MacOS/Google\ Chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.x_debug_chrome"

# Linux
google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir="$HOME/.x_debug_chrome"
```

Log into x.com **once** in that Chrome window. The profile persists, so on
future runs you just relaunch Chrome with the same command.

---

## Usage

1. Drop a CSV in the project folder. It must have a column named `tweet`.
   The CSV is gitignored — content never enters version control.

2. Edit the config block at the top of `load_drafts_to_x.py`:

   ```python
   CSV_FILE   = "drafts.csv"   # your file
   START_FROM = 0              # row to start from (0-indexed)
   BATCH_SIZE = 3              # small first, then increase
   MIN_DELAY  = 45             # seconds between drafts
   MAX_DELAY  = 150
   ```

3. Make sure the debug Chrome from the Setup step is running.

4. Run:

   ```bash
   python load_drafts_to_x.py
   ```

5. Watch the terminal for `[N/total] loading...` lines. The 45–150s gaps
   between drafts are intentional, not a hang.

6. After the run finishes, open the compose modal in Chrome — top-right
   should show `Drafts (N)` with the count.

7. For the next batch, set `START_FROM` to the last successful index and
   re-run.

---

## Project layout

| File | Purpose |
|------|---------|
| `load_drafts_to_x.py` | Main script. CDP attach, draft loop, dialog handling. |
| `requirements.txt`    | Pinned to `playwright>=1.44`. |
| `.gitignore`          | Excludes `*.csv`, debug screenshots, venvs, IDE files. |
| `LICENSE`             | MIT. |
| `README.md`           | This file. |

---

## Debugging

The script writes screenshots to `/tmp/` on failure:

- `/tmp/x_no_dialog_<N>.png` — Save dialog never opened on draft N
- `/tmp/x_no_save_btn_<N>.png` — dialog opened but Save wasn't clickable

It also prints a snapshot of every visible button on the page when the
Save fallback chain exhausts, so you can see exactly what X's DOM looked
like at the failure point.

---

## Known platform quirks documented in code

- X mounts `tweetTextarea_0` twice when the compose modal is open (inline
  composer + modal composer). Selector scoping handled in
  `run()`.
- X has multiple "Drafts" text nodes on the page; the original
  `get_by_text("Drafts")` approach is unreliable. The Escape-key strategy
  in `trigger_save_dialog()` sidesteps this entirely.
- Some X-injected click handlers don't fire on Playwright's synthetic
  click; the JS `PointerEvent` fallback in
  `trigger_save_dialog()` handles this.

---

## Terms of Service note

This tool automates a browser session you are already logged into. It does
not use the X API. Per X's Automation Rules, all automated activity is
expected to go through their official API — this script is intended for
personal and educational use only. Use at your own risk; account
suspension is possible if X detects unusual activity patterns.

---

## Account safety guidance

This tool only **saves drafts** — it never sends. Posting is still
manual. Even so, X's anti-automation systems can flag accounts that:

- save large numbers of drafts in a short window,
- post drafts back-to-back with identical hashtag blocks,
- run during a live trending event.

Load drafts in advance, keep batches small while you tune timing, and
edit each draft slightly before sending to break template signatures.

---

## License

MIT — see `LICENSE`.
