"""
CLI entry point for ez-receipt-fsa.

Usage:
    python -m ez_receipt_fsa download
    python -m ez_receipt_fsa clear-session
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import click
from dotenv import load_dotenv

load_dotenv()


def _get_env(key: str, default: str) -> str:
    return os.getenv(key, default)


@click.group()
def cli() -> None:
    """ez-receipt-fsa: download EOB PDFs from your insurance portal."""


@cli.command()
@click.option(
    "--portal-url",
    default=lambda: _get_env("PORTAL_URL", ""),
    show_default="PORTAL_URL env var",
    help="Base URL of your insurance member portal.",
)
@click.option(
    "--download-dir",
    default=lambda: _get_env("DOWNLOAD_DIR", "./downloads"),
    show_default="DOWNLOAD_DIR env var or ./downloads",
    help="Directory to save downloaded PDFs.",
)
@click.option(
    "--session-file",
    default=lambda: _get_env("SESSION_FILE", "./session/state.json"),
    show_default="SESSION_FILE env var or ./session/state.json",
    help="Path to the saved browser session file.",
)
def download(portal_url: str, download_dir: str, session_file: str) -> None:
    """Navigate the portal and download all available EOB PDFs."""
    if not portal_url:
        raise click.UsageError(
            "Portal URL is required. Set PORTAL_URL in .env or pass --portal-url."
        )

    from ez_receipt_fsa.scraper import run_scraper

    asyncio.run(
        run_scraper(
            portal_url=portal_url,
            session_file=session_file,
            download_dir=download_dir,
        )
    )


@cli.command("clear-session")
@click.option(
    "--session-file",
    default=lambda: _get_env("SESSION_FILE", "./session/state.json"),
    show_default="SESSION_FILE env var or ./session/state.json",
    help="Path to the saved browser session file to delete.",
)
def clear_session(session_file: str) -> None:
    """Delete the saved browser session, forcing a fresh login on the next run."""
    path = Path(session_file)
    if path.exists():
        path.unlink()
        click.echo(f"Session cleared: {path}")
    else:
        click.echo(f"No session file found at {path} — nothing to do.")


if __name__ == "__main__":
    cli()
