"""
Core scraping logic: authenticate with Anthem, navigate to EOB documents,
and download all available PDFs.

Credentials are read from the .env file (USERNAME / PASSWORD).
MFA is handled interactively — the script pauses and asks you to type the
SMS code that Anthem sends to your phone.
"""

from __future__ import annotations

import asyncio
import os
import re
import time
from pathlib import Path

from playwright.async_api import async_playwright, Download, Page

from ez_receipt_fsa.auth import (
    save_session,
    session_exists,
)


class SessionExpiredError(Exception):
    pass

# How long to wait between downloads (seconds) — helps avoid bot detection.
DELAY_BETWEEN_DOWNLOADS = 1.5


async def run_scraper(
    portal_url: str,
    session_file: str,
    download_dir: str,
    headless: bool = False,
) -> None:
    """Main entry point: authenticate, then download all EOB PDFs."""
    download_path = Path(download_dir)
    download_path.mkdir(parents=True, exist_ok=True)

    username = os.environ.get("USERNAME", "")
    password = os.environ.get("PASSWORD", "")

    if not username or not password:
        raise RuntimeError(
            "USERNAME and PASSWORD must be set in your .env file."
        )

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=False)

        if session_exists(session_file):
            context = await browser.new_context(storage_state=session_file)
        else:
            context = await browser.new_context()

        page = await context.new_page()

        try:
            if not session_exists(session_file):
                raise SessionExpiredError("No saved session found")
            print("Resuming saved session…")
            downloaded = await download_eobs(page, download_path)
        except SessionExpiredError as e:
            print(f"{e} — logging in.")
            await context.close()
            context = await browser.new_context()
            page = await context.new_page()
            await login(page, username, password)
            await save_session(context, session_file)
            downloaded = await download_eobs(page, download_path)

        await context.close()
        await browser.close()

    print(f"\nDone. {downloaded} file(s) downloaded to {download_path.resolve()}")


async def login(page: Page, username: str, password: str) -> None:
    """
    Automate Anthem login.

    Steps:
      1. Go to anthem.com and click Log In
      2. Fill username → Next
      3. Fill password → Next
      4. Choose SMS MFA → prompt user for the code → Next
      5. Wait until we're past the auth pages
    """
    await page.goto("https://www.anthem.com/")

    # Secondary nav → Log In link, then the Log In button on the modal
    await page.get_by_label("secondary").get_by_role("link", name="Log In").click()
    await page.get_by_role("button", name="Log In").click()

    # Username step
    await page.get_by_role("textbox", name="Username").fill(username)
    await page.get_by_role("button", name="Next").click()

    # Password step
    await page.get_by_role("textbox", name="Password").fill(password)
    await page.get_by_role("button", name="Next").click()

    # MFA — choose SMS delivery
    await page.get_by_role("link", name="Select Phone - +1 XXX-XXX-").click()
    await page.get_by_role("button", name="Receive a code via SMS").click()

    # Prompt the user to type the code (blocks until Enter is pressed)
    mfa_code = await asyncio.to_thread(
        input, "\nEnter the SMS verification code sent to your phone: "
    )
    await page.get_by_role("textbox", name="Enter Code").fill(mfa_code.strip())
    await page.get_by_role("button", name="Next").click()

    # Wait until the URL is no longer an auth/login page (up to 30 s)
    await page.wait_for_url(
        lambda url: not any(
            kw in url.lower() for kw in ("login", "signin", "sign-in", "auth", "sso", "mfa")
        ),
        timeout=30_000,
    )
    print("Login successful.")


async def download_eobs(page: Page, download_dir: Path) -> int:
    """
    Navigate to Anthem's Medical EOB section, apply a 6-month filter,
    and download every available EOB PDF.

    Returns the number of files newly saved to disk.
    """
    # Navigate directly to the Medical EOB center (avoids hover/dropdown timing issues).
    # Use "load" rather than "networkidle" — Anthem's SPA fires continuous background
    # requests that prevent networkidle from ever resolving.
    await page.goto(
        "https://membersecure.anthem.com/member/claims/eob-center/summary?eobType=Medical",
        wait_until="load",
    )

    # If the session has expired, Anthem will redirect to a login page.
    # Detect this by waiting up to 15 s for the radio button to appear.
    radio_6m = page.get_by_test_id("sortFilter.serviceDateRange.radio-6M-radio")
    try:
        await radio_6m.wait_for(state="attached", timeout=15_000)
    except Exception:
        raise SessionExpiredError("Filter UI not found — saved session may have expired")

    radio_count = await radio_6m.count()
    print(f"  [debug] radio-6M count: {radio_count}")

    # Apply 6-month date range filter.
    await radio_6m.scroll_into_view_if_needed()
    await radio_6m.wait_for(state="visible")
    await radio_6m.click()

    # Wait for results to refresh — look for the apply button rather than networkidle.
    apply_btn = page.get_by_test_id("apply-filters-button")
    await apply_btn.wait_for(state="visible", timeout=15_000)
    apply_count = await apply_btn.count()
    print(f"  [debug] apply-filters-button count: {apply_count}")
    await apply_btn.scroll_into_view_if_needed()
    await apply_btn.click()

    # Wait for the EOB list to load after filtering.
    await page.wait_for_load_state("load")

    # Give the filtered list a moment to render before counting buttons.
    await asyncio.sleep(2)

    # Locate all EOB download buttons (name matches "Download EOB for claim …")
    download_buttons = page.get_by_role(
        "button", name=re.compile(r"Download EOB for claim", re.IGNORECASE)
    )
    count = await download_buttons.count()
    print(f"  Found {count} EOB(s) to download.")

    total_downloaded = 0
    for i in range(count):
        btn = download_buttons.nth(i)
        label = (await btn.get_attribute("aria-label")) or f"EOB index {i}"

        async with page.expect_download() as download_info:
            await btn.click()

        download: Download = await download_info.value
        suggested_name = download.suggested_filename or _fallback_filename(i)
        dest = download_dir / suggested_name

        if dest.exists():
            print(f"  Skipping (already exists): {suggested_name}")
            await download.cancel()
        else:
            await download.save_as(dest)
            print(f"  Saved: {suggested_name}  [{label}]")
            total_downloaded += 1

        await asyncio.sleep(DELAY_BETWEEN_DOWNLOADS)

    return total_downloaded


def _fallback_filename(index: int) -> str:
    """Generate a filename when Anthem doesn't suggest one."""
    timestamp = int(time.time())
    return f"EOB_{timestamp}_{index}.pdf"
