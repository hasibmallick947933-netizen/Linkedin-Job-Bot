import os
import asyncio
import random
from urllib.parse import quote_plus
from playwright.async_api import async_playwright, Page, BrowserContext
from utils import (
    setup_logger, JOBS_CSV, JOBS_COLUMNS, SESSION_FILE,
    init_csv, append_to_csv, get_existing_emails,
    extract_emails_from_text, log_error,
    get_env_required, parse_keywords,
)

logger = setup_logger("LinkedInScraper")

LINKEDIN_BASE  = "https://www.linkedin.com"
LOGIN_URL      = "https://www.linkedin.com/login"
SEARCH_URL_TPL = (
    "https://www.linkedin.com/search/results/content/"
    "?keywords={query}&sortBy=date_posted&datePosted=past-24h"
)
MAX_POSTS = int(os.getenv("MAX_POSTS_PER_KEYWORD", "50"))
HEADLESS  = os.getenv("HEADLESS_MODE", "false").lower() == "true"


async def save_session(context: BrowserContext) -> None:
    SESSION_FILE.parent.mkdir(exist_ok=True)
    await context.storage_state(path=str(SESSION_FILE))
    logger.info(f"Session saved → {SESSION_FILE}")


def session_exists() -> bool:
    return SESSION_FILE.exists()


async def login_to_linkedin(page: Page, email: str, password: str) -> bool:
    logger.info("Navigating to LinkedIn login page…")
    await page.goto(LOGIN_URL, wait_until="domcontentloaded")
    await asyncio.sleep(3)

    try:
        logger.info("Waiting for email field…")
        try:
            await page.wait_for_selector("#username", state="visible", timeout=10000)
            await page.fill("#username", email)
        except Exception:
            await page.wait_for_selector("input[name='session_key']", state="visible", timeout=10000)
            await page.fill("input[name='session_key']", email)

        await asyncio.sleep(1)

        try:
            await page.fill("#password", password)
        except Exception:
            await page.fill("input[name='session_password']", password)

        await asyncio.sleep(1)
        await page.click('button[type="submit"]')
        await asyncio.sleep(6)

        if "checkpoint" in page.url or "challenge" in page.url or "verification" in page.url:
            logger.warning("LinkedIn verification screen detected!")
            input(">>> Complete the verification in the browser, then press Enter here: ")
            await asyncio.sleep(3)

        current_url = page.url
        logger.info(f"URL after login: {current_url}")

        if any(x in current_url for x in ["feed", "mynetwork", "jobs", "home"]):
            logger.info("Login successful!")
            return True

        if "login" not in current_url:
            logger.info("Login appears successful!")
            return True

        logger.error(f"Still on login page: {current_url}")
        return False

    except Exception as e:
        log_error("LinkedIn login", e)
        return False


async def human_scroll(page: Page, total_scrolls: int = 5) -> None:
    for _ in range(total_scrolls):
        scroll_amount = random.randint(300, 700)
        await page.evaluate(f"window.scrollBy(0, {scroll_amount})")
        await asyncio.sleep(random.uniform(0.8, 2.0))


async def scrape_posts_for_keyword(page: Page, keyword: str, seen_emails: set) -> list[dict]:
    results = []
    url = SEARCH_URL_TPL.format(query=quote_plus(keyword))
    logger.info(f"Searching posts: '{keyword}' → {url}")

    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await asyncio.sleep(4)

        scroll_rounds = max(1, MAX_POSTS // 5)

        for scroll_round in range(scroll_rounds):
            await human_scroll(page, total_scrolls=3)
            logger.debug(f"Scroll round {scroll_round + 1}/{scroll_rounds}")

            # ✅ Use selectors confirmed working by debug_selectors.py
            post_cards = await page.query_selector_all(".feed-shared-update-v2")
            if not post_cards:
                post_cards = await page.query_selector_all(".occludable-update")
            if not post_cards:
                post_cards = await page.query_selector_all("[data-urn]")

            logger.info(f"Found {len(post_cards)} post cards…")

            for card in post_cards:
                if len(results) >= MAX_POSTS:
                    break
                try:
                    record = await extract_post_data(card, keyword, seen_emails)
                    if record:
                        results.append(record)
                        seen_emails.add(record["recruiter_email"].lower())
                        logger.info(f"  ✔ {record['recruiter_name']} — {record['recruiter_email']}")
                except Exception as e:
                    log_error(f"Parsing card for '{keyword}'", e)
                    continue

            if len(results) >= MAX_POSTS:
                break

            await asyncio.sleep(random.uniform(1.5, 3.0))

    except Exception as e:
        log_error(f"scrape_posts_for_keyword('{keyword}')", e)

    logger.info(f"'{keyword}' → collected {len(results)} new records.")
    return results


async def extract_post_data(card, keyword: str, seen_emails: set) -> dict | None:
    # ── Get full post text — try multiple selectors ────────────────────────
    content_el = (
        await card.query_selector(".feed-shared-update-v2__description")
        or await card.query_selector(".update-components-text")
        or await card.query_selector("span[dir='ltr']")
        or await card.query_selector(".break-words")
    )
    post_text = (await content_el.inner_text()).strip() if content_el else ""

    # Also grab full card text as fallback to catch emails anywhere in the card
    if not post_text:
        post_text = (await card.inner_text()).strip()

    # ── Extract emails ─────────────────────────────────────────────────────
    emails = extract_emails_from_text(post_text)
    if not emails:
        return None

    primary_email = emails[0].lower()
    if primary_email in seen_emails:
        return None

    # ── Recruiter name ─────────────────────────────────────────────────────
    name_el = (
        await card.query_selector(".update-components-actor__name span[aria-hidden='true']")
        or await card.query_selector(".feed-shared-actor__name")
        or await card.query_selector(".actor-name")
        or await card.query_selector("span.hoverable-link-text")
    )
    recruiter_name = (await name_el.inner_text()).strip() if name_el else "Unknown"

    # ── Profile URL ────────────────────────────────────────────────────────
    profile_el = (
        await card.query_selector("a.update-components-actor__meta-link")
        or await card.query_selector("a[href*='/in/']")
    )
    profile_url = ""
    if profile_el:
        href = await profile_el.get_attribute("href")
        profile_url = href.split("?")[0] if href else ""

    # ── Post time ──────────────────────────────────────────────────────────
    time_el = (
        await card.query_selector("span.update-components-actor__sub-description")
        or await card.query_selector(".feed-shared-actor__sub-description")
        or await card.query_selector("time")
    )
    post_time = (await time_el.inner_text()).strip() if time_el else "Unknown"

    # ── Post URL ───────────────────────────────────────────────────────────
    post_link_el = await card.query_selector("a[href*='/feed/update/'], a[href*='/posts/']")
    post_url = ""
    if post_link_el:
        href = await post_link_el.get_attribute("href")
        post_url = href.split("?")[0] if href else ""

    return {
        "recruiter_name":   recruiter_name,
        "recruiter_email":  primary_email,
        "linkedin_profile": profile_url,
        "post_time":        post_time,
        "keyword":          keyword,
        "post_url":         post_url,
        "message_status":   "pending",
    }


async def run_scraper() -> int:
    init_csv(JOBS_CSV, JOBS_COLUMNS)
    li_email    = get_env_required("LINKEDIN_EMAIL")
    li_password = get_env_required("LINKEDIN_PASSWORD")
    keywords    = parse_keywords()

    logger.info(f"Starting scraper for {len(keywords)} keyword(s): {keywords}")
    seen_emails = get_existing_emails()
    total_saved = 0

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=HEADLESS, slow_mo=1000)
        context = await browser.new_context(viewport={"width": 1280, "height": 900})
        page = await context.new_page()

        if session_exists():
            logger.info("Reusing saved LinkedIn session…")
            import json
            cookies = json.loads(open(str(SESSION_FILE)).read()).get("cookies", [])
            await context.add_cookies(cookies)
            await page.goto(LINKEDIN_BASE, wait_until="domcontentloaded")
            await asyncio.sleep(3)
            if "login" in page.url:
                logger.warning("Session expired — logging in again…")
                success = await login_to_linkedin(page, li_email, li_password)
                if not success:
                    await browser.close()
                    return 0
                await save_session(context)
        else:
            success = await login_to_linkedin(page, li_email, li_password)
            if not success:
                logger.error("Login failed. Exiting.")
                await browser.close()
                return 0
            await save_session(context)

        for keyword in keywords:
            try:
                records = await scrape_posts_for_keyword(page, keyword, seen_emails)
                for record in records:
                    append_to_csv(JOBS_CSV, record, JOBS_COLUMNS)
                    total_saved += 1
                    seen_emails.add(record["recruiter_email"].lower())
            except Exception as e:
                log_error(f"Keyword '{keyword}'", e)
            finally:
                await asyncio.sleep(random.uniform(5.0, 10.0))

        await browser.close()

    logger.info(f"Done — {total_saved} new records saved to {JOBS_CSV}")
    return total_saved


if __name__ == "__main__":
    asyncio.run(run_scraper())