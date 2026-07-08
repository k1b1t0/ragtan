import logging
import os
import re
from playwright.sync_api import sync_playwright, Playwright

from src.database import init_db, insert_post
from src.downloader import download_and_store_image

# Configuration settings
NUMBER_OF_POSTS = 1
DB_PATH = "data/tan_quotes.db"
IMAGE_DIR = "data/raw_images"
CDP_URL = "http://localhost:9222"

# Setup logging
os.makedirs("data", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[
        logging.FileHandler("data/app.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


def get_fbid(url: str) -> str | None:
    """Extract FBID from url."""
    match = re.search(r"fbid=(\d+)", url)
    if match:
        fbid = match.group(1)
        logger.info(f"FBID found: {fbid}")
        return fbid
    return None


def clean_alt(alt: str) -> str | None:
    """Extract clean alt text from single quotes."""
    if not alt:
        return alt
    match = re.search(r"'(.*?)'", alt)
    if match:
        cleaned = match.group(1)
        logger.info(f"Clean alt extracted: {cleaned}")
        return cleaned
    return alt


def run(playwright: Playwright):
    # Ensure raw images folder exists
    os.makedirs(IMAGE_DIR, exist_ok=True)

    # Initialize Browser connection
    chromium = playwright.chromium
    browser = chromium.connect_over_cdp(CDP_URL)
    context = browser.contexts[0]
    page = context.pages[0]

    # Initialize Database
    conn = init_db(DB_PATH)

    # Keep track of fbids processed in this run
    fbid_set = set()
    count = 0

    while count < NUMBER_OF_POSTS:
        image = page.locator('img[data-visualcompletion="media-vc-image"]').first
        try:
            img_source = image.get_attribute("src", timeout=1000)
            raw_alt = image.get_attribute("alt", timeout=1000)
        except Exception:
            page.wait_for_timeout(200)
            continue

        if not img_source:
            continue

        url = page.url
        fbid = get_fbid(url)
        if not fbid or fbid in fbid_set:
            continue

        fbid_set.add(fbid)
        cleaned_alt = clean_alt(raw_alt)

        # Download and store image using downloader module
        img_path = download_and_store_image(img_source, fbid, IMAGE_DIR)

        # Insert or ignore post using database module
        inserted = insert_post(conn, fbid, img_path, raw_alt, cleaned_alt)
        if inserted:
            logger.info(f"Successfully inserted new post: {fbid}")
        else:
            logger.info(f"Post {fbid} already exists or failed to insert.")

        count += 1
        print(f"================================= ADD {count}")

        # Navigate to the next post using ArrowRight key
        if count < NUMBER_OF_POSTS:
            page.keyboard.press("ArrowRight")
            old_img_source = img_source
            while True:
                new_image = page.locator('img[data-visualcompletion="media-vc-image"]').first
                new_img_source = new_image.get_attribute("src", timeout=1000)
                if new_img_source != old_img_source:
                    break
                page.wait_for_timeout(3000)

    # Summary
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM posts")
    total_in_db = cursor.fetchone()[0]
    print(f"Total: {total_in_db} images in DB")
    conn.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        run(p)