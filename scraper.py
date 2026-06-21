import asyncio
from playwright.async_api import async_playwright
import gspread
from google.oauth2.service_account import Credentials
import sys
import time

# Windows terminal encoding fix
sys.stdout.reconfigure(encoding='utf-8')

# ================= Google Sheet Setup =================
SHEET_LINK = "https://docs.google.com/spreadsheets/d/1a_g7FdKlR8zioAsNOhMwTuxqcw6y8S5-cGsQ1sHcygM/edit?gid=0#gid=0"

print("Connecting to Google Sheets...")
SCOPES = ['https://www.googleapis.com/auth/spreadsheets', 'https://www.googleapis.com/auth/drive']
creds = Credentials.from_service_account_file('credentials.json', scopes=SCOPES)
client = gspread.authorize(creds)

try:
    sheet = client.open_by_url(SHEET_LINK).sheet1
except Exception as e:
    print("Error connecting to Google Sheet! Details:", e)
    sys.exit(1)
# ==================================================

# ================= ওয়েবসাইটের লিঙ্কগুলো =================
# আপনি যতগুলো পেজ থেকে ডেটা নিতে চান, তার লিঙ্কগুলো কমা (,) দিয়ে নিচে অ্যাড করুন।
URLS_TO_SCRAPE = [
    "https://www.jotform.com/agent-templates/category/human-resources-ai-agents"
]
# ==================================================

# CSS সিলেক্টর এক জায়গায় রাখা হয়েছে। সাইটের ডিজাইন পরিবর্তন হলে শুধু এই অংশটুকু আপডেট করলেই হবে।
SELECTORS = {
    "card": ".template-item",
    "title": ".template-item-titleurl",
    "description": ".category-box-info",
    "category": ".category-box-type",
    "load_more_button": "text='See More Agents'",
}

BATCH_SIZE = 50            # প্রতি ৫০টা কার্ড পর শিটে লিখে মেমোরি খালি করে দেওয়া হবে
MAX_CONCURRENT_PAGES = 3   # একসাথে সর্বোচ্চ কতগুলো URL স্ক্র্যাপ হবে

sheet_lock = asyncio.Lock()  # একাধিক টাস্ক একসাথে শিটে না লেখার জন্য


def load_existing_titles():
    """শিটে আগে থেকেই থাকা টাইটেলগুলো পড়ে নেয়, যাতে রিরান করলে ডুপ্লিকেট না হয়।"""
    existing_rows = sheet.get_all_values()[1:]  # হেডার রো বাদ দিয়ে
    return {row[0] for row in existing_rows if row}


async def flush_batch(batch, seen_titles):
    """একটা ব্যাচ শিটে লেখে, ডুপ্লিকেট টাইটেল থাকলে স্কিপ করে।
    check + write + seen_titles আপডেট একই lock এর ভেতরে রাখা হয়েছে,
    যাতে দুটো concurrent ব্যাচ একই টাইটেল দুইবার না লিখে ফেলে।
    """
    if not batch:
        return
    async with sheet_lock:
        new_rows = [row for row in batch if row[0] not in seen_titles]
        if not new_rows:
            print(f"Skipped {len(batch)} duplicate row(s), nothing new to write.")
            return
        sheet.append_rows(new_rows)
        seen_titles.update(row[0] for row in new_rows)
    print(f"Wrote {len(new_rows)} new row(s) ({len(batch) - len(new_rows)} duplicate(s) skipped).")


async def wait_for_new_cards(page, previous_count, timeout=10000):
    """fixed wait_for_timeout() এর বদলে: নতুন কার্ড না আসা পর্যন্ত (বা timeout পর্যন্ত) অপেক্ষা করে।
    ধীর সাইটে যথেষ্ট সময় দেয়, দ্রুত সাইটে অযথা সময় নষ্ট করে না।
    """
    try:
        await page.wait_for_function(
            f"document.querySelectorAll('{SELECTORS['card']}').length > {previous_count}",
            timeout=timeout,
        )
    except Exception:
        pass  # timeout এর মধ্যে নতুন কার্ড না এলে, কলার নিজে আবার কাউন্ট চেক করবে


async def scrape_url(browser, url, seen_titles, semaphore):
    async with semaphore:
        page = await browser.new_page()
        print(f"\nLoading page: {url}")
        await page.goto(url, wait_until="networkidle")

        print("Loading all templates (this may take some time)...")
        previous_count = 0
        batch = []
        skipped = 0

        while True:
            await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            await wait_for_new_cards(page, previous_count)

            # 'See More Agents' বাটন থাকলে সেটিতে ক্লিক করা
            load_more_btn = page.locator(SELECTORS["load_more_button"])
            if await load_more_btn.is_visible():
                try:
                    await load_more_btn.click()
                    await wait_for_new_cards(page, previous_count)
                except Exception:
                    pass

            cards = await page.locator(SELECTORS["card"]).all()
            current_count = len(cards)

            if current_count == previous_count:
                await wait_for_new_cards(page, previous_count, timeout=3000)
                cards = await page.locator(SELECTORS["card"]).all()
                if len(cards) == previous_count:
                    break  # আর কোনো ডেটা নেই

            # শুধু এই পাসে নতুন লোড হওয়া কার্ডগুলো প্রসেস করা হয়, পুরনোগুলো আবার নয়
            new_cards = cards[previous_count:current_count]
            for card in new_cards:
                try:
                    title = await card.locator(SELECTORS["title"]).inner_text()
                    desc = await card.locator(SELECTORS["description"]).inner_text()
                    category_raw = await card.locator(SELECTORS["category"]).inner_text()
                    category = category_raw.replace("Go to Category:", "").strip()

                    batch.append([title.strip(), desc.strip(), category])
                except Exception as e:
                    skipped += 1
                    print(f"  [skip] Could not extract a card: {e}")

            if len(batch) >= BATCH_SIZE:
                await flush_batch(batch, seen_titles)
                batch = []

            previous_count = current_count
            print(f"Loaded {current_count} cards so far...")

        await flush_batch(batch, seen_titles)
        if skipped:
            print(f"Finished {url}: {skipped} card(s) skipped due to extraction errors.")

        await page.close()
        time.sleep(2)  # পরবর্তী URL ধরার আগে একটু বিরতি


async def scrape_jotform_agents():
    async with async_playwright() as p:
        print("Starting browser...")
        browser = await p.chromium.launch(headless=True)

        if not sheet.get_all_values():
            sheet.append_row(["Title", "Description", "Category"])

        seen_titles = load_existing_titles()
        print(f"Found {len(seen_titles)} existing row(s) in the sheet -- duplicates will be skipped.")

        semaphore = asyncio.Semaphore(MAX_CONCURRENT_PAGES)
        urls = [u for u in URLS_TO_SCRAPE if u.strip() and not u.startswith("#")]
        tasks = [scrape_url(browser, url, seen_titles, semaphore) for url in urls]
        await asyncio.gather(*tasks)

        await browser.close()
        print("\nAll pages scraped successfully!")


if __name__ == "__main__":
    asyncio.run(scrape_jotform_agents())
