# Playwright to Google Sheets Scraper

A robust, asynchronous web scraper built with Python and Playwright. It handles JavaScript-rendered, infinitely-scrolling pages and writes the extracted data directly into a Google Sheet in batches.

## Features

- **Headless Browser Automation**: Uses Playwright to render JavaScript-heavy pages exactly as a real user would see them.
- **Infinite Scroll Handling**: Smart, condition-based waits instead of fixed delays.
- **Direct Google Sheets Integration**: Writes extracted data straight to Google Sheets using `gspread`.
- **Deduplication & Batching**: Checks existing rows in the sheet to prevent duplicates and writes in configurable batches to conserve memory.
- **Concurrent Scraping**: Scrapes multiple URLs concurrently utilizing Python's `asyncio`.

## Prerequisites

- Python 3.10+
- A Google Cloud Service Account with the **Google Sheets API** and **Google Drive API** enabled.

## Setup Instructions

1. **Clone the repository:**
   ```bash
   git clone <your-repo-url>
   cd Playwright-Sheets-Scraper
   ```

2. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   playwright install chromium
   ```

3. **Configure Google Sheets Credentials:**
   - Place your service account JSON key file in the root directory and name it `credentials.json`.
   - **Crucial:** Open your target Google Sheet and share it with the `client_email` found inside `credentials.json`, giving it **Editor** access.

4. **Update Configuration (in `scraper.py`):**
   - Update `SHEET_LINK` with your Google Sheet URL.
   - Update `URLS_TO_SCRAPE` with the target pages.
   - Modify the `SELECTORS` dictionary if scraping a different website.

## Running the Scraper

```bash
python scraper.py
```

## Security Note

**Never** commit your `credentials.json` file to version control. This repository includes a `.gitignore` that ignores it by default.
