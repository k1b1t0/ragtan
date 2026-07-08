import os
import json
import random
import logging
from playwright.sync_api import sync_playwright, Playwright

from src.downloader import download_and_store_image

# Configuration settings
RESULT_FILENAME = "results.jsonl"
NUMBER_OF_POSTS = 50
IMAGE_DIR = "data/raw_images"

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def clean_post_url(url: str) -> str:
    """Clean the post URL to remove set parameters."""
    if url and "&set=" in url:
        url = url.split("&set=")[0]
    return url


def run(playwright: Playwright):
    # Connect to browser page
    chromium = playwright.chromium
    browser = chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0]
    page = context.pages[0]

    # Make directories for data storing
    os.makedirs(IMAGE_DIR, exist_ok=True)
    
    # Data structures
    data_list = []
    fbid_set = set()
    count = 0

    # Load existing data
    if os.path.exists(RESULT_FILENAME):
        with open(RESULT_FILENAME, "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    item = json.loads(line)
                    fbid_set.add(item["id"])

    while count < NUMBER_OF_POSTS:
        all_posts = page.get_by_role("link").filter(
            has=page.locator('img[data-imgperflogname="feedImage"]')
        )
        current_posts = all_posts.all()
        logger.info(f"Found {len(current_posts)} posts on page")

        for post in current_posts:
            href = post.get_attribute("href")
            if not href:
                continue
            
            img_locator = post.locator('img[data-imgperflogname="feedImage"]')
            if img_locator.count() < 1:
                continue
                
            url = clean_post_url(href)
            if "?fbid=" in url:
                fbid = url.split("?fbid=")[1]
            else:
                continue
                
            if fbid in fbid_set:
                continue
            
            fbid_set.add(fbid)
            img_url = img_locator.first.get_attribute("src")        
            
            item = {
                "id": fbid,
                "url": url,
                "image_url": img_url,
            }
            data_list.append(item)
            count += 1
            logger.info(f"Added item {count}: {fbid}")

            if len(data_list) >= 10:
                with open(RESULT_FILENAME, "a", encoding="utf-8") as f:
                    for entry in data_list:
                        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
                logger.info("Saved a batch of 10 items to results.jsonl")
                data_list = []
                    
        page.bring_to_front()
        page.focus("body")
        if current_posts: 
            current_posts[-1].scroll_into_view_if_needed()
        page.mouse.wheel(0, 1000)
        wait_time = random.uniform(2000, 5000)
        page.wait_for_timeout(wait_time)
    
    if data_list:
        with open(RESULT_FILENAME, "a", encoding="utf-8") as f:
            for entry in data_list:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        logger.info("Saved final batch")
    
    logger.info("Finished feed crawler run.")


if __name__ == "__main__":
    with sync_playwright() as p:
        run(p)