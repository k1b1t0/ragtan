import logging
import os
import re
import sqlite3
import requests
from playwright.sync_api import sync_playwright, Playwright

# Hang so
NUMBER_OF_POSTS = 1
DB_PATH = "data/tan_quotes.db"
IMAGE_DIR = "data/raw_images"
CDP_URL = "http://localhost:9222"

# Thiet lap logging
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
    """Trich xuat FBID tu url."""
    match = re.search(r"fbid=(\d+)", url)
    if match:
        fbid = match.group(1)
        logger.info(f"FBID found: {fbid}")
        return fbid
    return None


def clean_alt(alt: str) -> str | None:
    """Trich xuat alt text sach trong dau nhay don."""
    if not alt:
        return alt
    match = re.search(r"'(.*?)'", alt)
    if match:
        cleaned = match.group(1)
        logger.info(f"Clean alt extracted: {cleaned}")
        return cleaned
    return alt


def store_img(img_source: str, fbid: str, output_dir: str = IMAGE_DIR) -> str | None:
    """Tai va luu anh vao o dia."""
    if not img_source:
        return None
    try:
        response = requests.get(img_source, timeout=10)
        if response.status_code == 200:
            file_name = f"{fbid}.jpg"
            file_path = os.path.join(output_dir, file_name)
            with open(file_path, "wb") as f:
                f.write(response.content)
            logger.info(f"Saved image {fbid} to {file_path}")
            return file_path
        else:
            logger.error(f"Error downloading image: Status code {response.status_code}")
    except Exception as e:
        logger.exception(f"Error while storing image {fbid}: {e}")
    return None


def init_db(db_path: str) -> sqlite3.Connection:
    """Khoi tao database va dam bao bang da ton tai."""
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fbid TEXT UNIQUE,
            image_path TEXT,
            raw_alt TEXT,
            clean_alt TEXT,
            raw_ocr TEXT,
            clean_ocr TEXT,
            status TEXT
        )
    """)
    conn.commit()
    return conn


def run(playwright: Playwright):
    # Setup thu muc
    os.makedirs(IMAGE_DIR, exist_ok=True)

    # Khoi tao ket noi Browser
    chromium = playwright.chromium
    browser = chromium.connect_over_cdp(CDP_URL)
    context = browser.contexts[0]
    page = context.pages[0]

    # Khoi tao Database
    conn = init_db(DB_PATH)
    cursor = conn.cursor()

    # Cac tap hop/bien theo doi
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

        # Tai va luu anh
        img_path = store_img(img_source, fbid)

        # Luu vao DB
        cursor.execute(
            """
            INSERT OR IGNORE INTO posts (fbid, image_path, raw_alt, clean_alt)
            VALUES (?, ?, ?, ?)
            """,
            (fbid, img_path, raw_alt, cleaned_alt)
        )
        conn.commit()

        count += 1
        print(f"================================= ADD {count}")

        # Di chuyen den bai viet tiep theo neu can them
        if count < NUMBER_OF_POSTS:
            page.keyboard.press("ArrowRight")
            old_img_source = img_source
            while True:
                new_image = page.locator('img[data-visualcompletion="media-vc-image"]').first
                new_img_source = new_image.get_attribute("src", timeout=1000)
                if new_img_source != old_img_source:
                    break
                page.wait_for_timeout(3000)

    # Tong ket
    cursor.execute("SELECT COUNT(*) FROM posts")
    total_in_db = cursor.fetchone()[0]
    print(f"Total: {total_in_db} images")
    conn.close()


if __name__ == "__main__":
    with sync_playwright() as p:
        run(p)
