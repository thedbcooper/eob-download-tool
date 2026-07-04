"""
Session management: save and restore browser login state so the user
only needs to log in interactively once.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.async_api import BrowserContext, Page


async def save_session(context: BrowserContext, session_file: str | Path) -> None:
    """Serialize browser cookies and storage to disk."""
    path = Path(session_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    state = await context.storage_state()
    path.write_text(json.dumps(state, indent=2))
    print(f"Session saved to {path}")


def session_exists(session_file: str | Path) -> bool:
    """Return True if a saved session file is present."""
    return Path(session_file).exists()


async def is_session_valid(page: Page, portal_url: str) -> bool:
    """
    Navigate to the portal and check whether we land on a logged-in page
    or are redirected to a login screen.

    Heuristic: if the final URL contains 'login', 'signin', or 'auth' after
    navigating to the portal, the session has expired.
    """
    try:
        await page.goto(portal_url, wait_until="networkidle", timeout=20_000)
        url = page.url.lower()
        logged_out_indicators = ("login", "signin", "sign-in", "auth", "sso")
        return not any(ind in url for ind in logged_out_indicators)
    except Exception:
        return False


async def wait_for_login(page: Page, portal_url: str, timeout_ms: int = 300_000) -> None:
    """
    Open the portal URL and block until the user has successfully logged in
    (detected by the URL no longer matching login-page patterns).

    Default timeout is 5 minutes — plenty of time to complete MFA.
    """
    await page.goto(portal_url)
    print("\nPlease log in to your portal in the browser window that just opened.")
    print("The script will continue automatically once you are logged in.\n")

    logged_out_indicators = ("login", "signin", "sign-in", "auth", "sso")

    async def check_logged_in() -> bool:
        url = page.url.lower()
        return not any(ind in url for ind in logged_out_indicators)

    # Poll until the URL changes away from a login page
    await page.wait_for_function(
        """() => {
            const url = window.location.href.toLowerCase();
            return !['login','signin','sign-in','auth','sso'].some(s => url.includes(s));
        }""",
        timeout=timeout_ms,
    )
    print("Login detected — continuing.\n")
