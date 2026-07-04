# Explanation of Benefits (EOB) PDF Downloader Tool

Automated downloader for Explanation of Benefits (EOB) PDFs from your insurance member portal. Uses browser automation so it works even on JavaScript-heavy portals that require a real login session. Currently works for Anthem BCBS. 

---

## How it works

1. **First run:** A visible browser window opens. You log in normally (including MFA). The tool detects when you're logged in and saves your session.
2. **Subsequent runs:** The saved session is restored silently. The tool navigates straight to your EOB documents and downloads any PDFs not already on disk.

---

## Setup

### 1. Install dependencies

```bash
pip install -e .
playwright install chromium
```

### 2. Configure your portal

Copy `.env.example` to `.env` and fill in your portal URL:

```bash
cp .env.example .env
```

```dotenv
USERNAME=USERNAME
PASSWORD=PASSWORD
PORTAL_URL=https://member.yourinsurer.com
DOWNLOAD_DIR=./downloads
SESSION_FILE=./session/state.json
```

### 3. Configure portal-specific selectors

Open `src/ez_receipt_fsa/scraper.py` and update the constants at the top of the file to match your portal's HTML structure. The easiest way to find the right selectors is to use Playwright's code recorder:

```bash
playwright codegen https://member.yourinsurer.com
```

This opens a browser and prints the selectors for everything you click. Look for:
- The nav link that leads to EOB/Claims documents
- The selector for each document row
- The download button within each row

---

## Usage

**Download all EOB PDFs:**
```bash
python -m ez_receipt_fsa download
```

**Force a fresh login (clears saved session):**
```bash
python -m ez_receipt_fsa clear-session
```

PDFs land in `./downloads/` (or whatever you set `DOWNLOAD_DIR` to). Re-runs skip files that already exist.
