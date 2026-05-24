"""
Loads tweets as X drafts using the CORRECT UI flow:
  click compose -> type tweet -> press Escape -> click "Save"

Connects to Chrome started with --remote-debugging-port=9222.

KEY FIX: Instead of clicking the 'Drafts' link (unsentButton) — which is
flaky because (a) multiple "Drafts" text matches exist on the page and
(b) the inline composer + modal composer can both have data-testid
"unsentButton" mounted at once — we press Escape. X's compose modal,
when it has unsaved content, shows the same "Save post?" dialog on
Escape. This is the same outcome with one keypress and zero ambiguity.

A scoped unsentButton click is kept as a fallback in case Escape ever
gets remapped.
"""
import asyncio
import csv
import random
from playwright.async_api import async_playwright

# ---------- EDIT EACH RUN ----------
# NOTE: *.csv is gitignored. Your tweet content never gets committed.
CSV_FILE = "drafts.csv"           # must have a column named "tweet"
START_FROM = 0                    # 0-indexed row to start from
BATCH_SIZE = 3                    # start small, verify, then increase
MIN_DELAY = 45                    # seconds between drafts (anti-detection)
MAX_DELAY = 150
CDP_URL = "http://127.0.0.1:9222"
# -----------------------------------


async def type_with_lines(page, text):
    parts = text.split("\n")
    for i, part in enumerate(parts):
        if i > 0:
            await page.keyboard.press("Enter")
            await asyncio.sleep(random.uniform(0.15, 0.4))
        if not part:
            continue
        for j in range(0, len(part), 25):
            await page.keyboard.type(part[j:j + 25], delay=random.randint(25, 70))
            await asyncio.sleep(random.uniform(0.1, 0.45))


async def trigger_save_dialog(page) -> bool:
    """Open the 'Save post?' dialog. Tries Escape first (most reliable),
    then falls back to a scoped unsentButton click."""

    # --- Strategy 1: Escape key (preferred) ---
    # X shows "Save post?" automatically when Escape is pressed on a
    # compose modal that has content. Single keypress, no ambiguity.
    try:
        await page.keyboard.press("Escape")
        # Wait for the confirmation sheet to actually appear
        await page.wait_for_selector(
            '[data-testid="confirmationSheetConfirm"]',
            timeout=3500,
            state="visible",
        )
        return True
    except Exception:
        pass

    # --- Strategy 2: scoped click on the modal's unsentButton ---
    # If Escape ever gets remapped, fall back to clicking the "Drafts"
    # link, but scope to the topmost dialog so we don't hit the inline
    # composer's button.
    try:
        dialogs = page.locator('div[role="dialog"]')
        count = await dialogs.count()
        if count > 0:
            modal = dialogs.nth(count - 1)  # topmost / last-mounted
            btn = modal.locator('[data-testid="unsentButton"]').first
            await btn.wait_for(timeout=2500, state="visible")
            await btn.click()
            await page.wait_for_selector(
                '[data-testid="confirmationSheetConfirm"]',
                timeout=3500,
                state="visible",
            )
            return True
    except Exception:
        pass

    # --- Strategy 3: JS pointer-event sequence on unsentButton ---
    # Last resort: dispatch a full pointer+mouse+click sequence so React
    # picks it up even if Playwright's click is being intercepted.
    try:
        ok = await page.evaluate("""
            () => {
                const dialogs = document.querySelectorAll('div[role="dialog"]');
                let target = null;
                for (let i = dialogs.length - 1; i >= 0; i--) {
                    const cand = dialogs[i].querySelector('[data-testid="unsentButton"]');
                    if (cand) { target = cand; break; }
                }
                if (!target) return false;
                target.scrollIntoView({block: 'center'});
                const r = target.getBoundingClientRect();
                const x = r.left + r.width / 2;
                const y = r.top + r.height / 2;
                const opts = {bubbles: true, cancelable: true, view: window,
                              clientX: x, clientY: y, button: 0, pointerType: 'mouse'};
                target.dispatchEvent(new PointerEvent('pointerdown', opts));
                target.dispatchEvent(new MouseEvent('mousedown', opts));
                target.dispatchEvent(new PointerEvent('pointerup', opts));
                target.dispatchEvent(new MouseEvent('mouseup', opts));
                target.dispatchEvent(new MouseEvent('click', opts));
                return true;
            }
        """)
        if ok:
            await page.wait_for_selector(
                '[data-testid="confirmationSheetConfirm"]',
                timeout=3500,
                state="visible",
            )
            return True
    except Exception:
        pass

    return False


async def click_save_button(page) -> bool:
    """Click 'Save' in the 'Save post?' popup."""

    # Primary: confirmationSheetConfirm (the white pill button)
    try:
        btn = page.locator('[data-testid="confirmationSheetConfirm"]').first
        await btn.wait_for(timeout=5000, state="visible")
        text = (await btn.text_content() or "").strip().lower()
        if "save" in text:
            await btn.click()
            return True
        # Defensive: if X swapped the testids, try the other
        if "discard" in text:
            alt = page.locator('[data-testid="confirmationSheetCancel"]').first
            alt_text = (await alt.text_content() or "").strip().lower()
            if "save" in alt_text:
                await alt.click()
                return True
    except Exception:
        pass

    # Fallback: role+name match
    try:
        btn = page.get_by_role("button", name="Save", exact=True).first
        await btn.wait_for(timeout=2500, state="visible")
        await btn.click()
        return True
    except Exception:
        pass

    # Debug dump if we still can't find it
    try:
        debug = await page.evaluate("""
            () => {
                const result = [];
                document.querySelectorAll('button, [role="button"]').forEach(b => {
                    const r = b.getBoundingClientRect();
                    if (r.width === 0 || r.height === 0) return;
                    result.push({
                        text: (b.textContent || '').trim().substring(0, 40),
                        testid: b.getAttribute('data-testid'),
                        role: b.getAttribute('role'),
                    });
                });
                return result;
            }
        """)
        print(f"  DEBUG visible buttons: {debug}")
    except Exception:
        pass

    return False


async def save_draft(page, idx) -> bool:
    """Full save flow: trigger Save dialog, then click Save."""
    if not await trigger_save_dialog(page):
        print(f"  could not open Save dialog for draft {idx}")
        try:
            await page.screenshot(path=f"/tmp/x_no_dialog_{idx}.png")
        except Exception:
            pass
        return False

    await asyncio.sleep(random.uniform(0.4, 0.9))

    if not await click_save_button(page):
        print(f"  Dialog opened but Save not clickable for draft {idx}")
        try:
            await page.screenshot(path=f"/tmp/x_no_save_btn_{idx}.png")
        except Exception:
            pass
        return False

    await asyncio.sleep(random.uniform(1.0, 1.8))
    return True


async def run():
    rows = []
    with open(CSV_FILE, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            t = (r.get("tweet") or "").strip("\n").strip()
            if t:
                rows.append(t)

    end = min(START_FROM + BATCH_SIZE, len(rows))
    print(f"Loading drafts {START_FROM + 1} to {end} of {len(rows)}.\n")

    async with async_playwright() as p:
        try:
            browser = await p.chromium.connect_over_cdp(CDP_URL)
        except Exception as e:
            print(f"ERROR: cannot connect to Chrome at {CDP_URL}.")
            print("Start Chrome with --remote-debugging-port=9222 first.")
            print(f"Underlying: {e}")
            return

        ctx = browser.contexts[0]
        page = None
        for p_ in ctx.pages:
            if "x.com" in p_.url or "twitter.com" in p_.url:
                page = p_
                break
        if page is None:
            page = await ctx.new_page()
            await page.goto("https://x.com/home")
        await page.bring_to_front()

        try:
            await page.wait_for_selector(
                '[data-testid="SideNav_NewTweet_Button"]', timeout=60000
            )
        except Exception:
            print("Compose button not found - log into X first.")
            return

        success = 0
        for i in range(START_FROM, end):
            tweet = rows[i]
            print(f"[{i + 1}/{len(rows)}] loading...")
            try:
                await page.bring_to_front()
                if "/home" not in page.url:
                    await page.goto("https://x.com/home")
                    await asyncio.sleep(2)

                await page.click('[data-testid="SideNav_NewTweet_Button"]')
                await asyncio.sleep(random.uniform(1.5, 3.0))

                # Wait specifically for the MODAL's textarea (not the
                # inline one). The modal mounts inside role=dialog.
                modal = page.locator('div[role="dialog"]').last
                box = modal.locator('[data-testid="tweetTextarea_0"]').first
                await box.wait_for(timeout=10000, state="visible")
                await box.click()
                await type_with_lines(page, tweet)
                await asyncio.sleep(random.uniform(1.0, 2.0))

                ok = await save_draft(page, i + 1)
                if ok:
                    success += 1
                    print(f"  saved. ({success} so far)")
                else:
                    print(f"  NOT SAVED. Stopping for debug.")
                    break

                delay = random.uniform(MIN_DELAY, MAX_DELAY)
                if random.random() < 0.08:
                    delay += random.uniform(120, 300)
                print(f"  waiting {delay:.0f}s\n")
                await asyncio.sleep(delay)

            except Exception as e:
                print(f"  error on {i + 1}: {e}")
                await asyncio.sleep(8)
                try:
                    await page.goto("https://x.com/home")
                    await asyncio.sleep(4)
                except Exception:
                    pass

        print(f"\nDone. Saved {success} drafts.")
        if success > 0:
            print(f"Verify: in Chrome click compose, look for 'Drafts ({success})'.")
        print(f"Next run set START_FROM = {START_FROM + success}")


if __name__ == "__main__":
    asyncio.run(run())
