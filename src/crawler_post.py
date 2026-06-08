import requests
import os
import json
import random
from playwright.sync_api import sync_playwright, Playwright, expect
import re;

import sqlite3

NUMBER_OF_POSTS = 3

def getFbid(url: str):
    match = re.search(r"fbid=(\d+)", url)
    if match:
        fbid = match.group(1)
        print(f"FBID found: {fbid}")
        return fbid
    
def cleanAlt(alt: str):
    if not alt:
        return alt
    match = re.search(r"'(.*?)'", alt)
    if match:
        clean_alt = match.group(1)
        print(f"Clean alt extracted: {clean_alt}")
        return clean_alt
    return alt

def wait_for_image_change(page, old_src: str):
    image = page.locator('img[data-visualcompletion="media-vc-image"]').first
    while True:
        try:
            # Dùng timeout ngắn để tránh bị block 30s khi DOM đang cập nhật
            current_src = image.get_attribute("src", timeout=500)
            if current_src != old_src:
                break
        except Exception:
            # Bỏ qua lỗi khi element chưa sẵn sàng hoặc bị detached
            pass
        page.wait_for_timeout(100)  # nghỉ 100ms rồi check lại, tránh spam

def store_img(img_source, fbid):
    if img_source:
        try:
            response = requests.get(img_source, timeout=10)
            if response.status_code == 200:
                file_name = f"{fbid}.jpg"
                file_path = os.path.join("data/raw_images", file_name)
                with open(file_path, "wb") as f:
                    f.write(response.content)
                print(f"Saved image {fbid}")
                return file_path
            else:
                print(f"Error while downloading image: Status code {requests.status_codes}")
        except Exception as e:
            print(f"Error while storing image: {e}")

def run(playwright: Playwright):
    # Connect to browser
    chromium = playwright.chromium
    browser = chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0]
    page = context.pages[0]

    # Dir for image
    os.makedirs("data/raw_images", exist_ok=True)

    # Data structures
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
        
        if not img_source: continue

        url = page.url
        fbid = getFbid(url)
        if not fbid: continue

        # If already have fbid, continue
        if fbid in fbid_set: continue

        clean_alt = cleanAlt(raw_alt)
        # Store the image
        fbid_set.add(fbid)
        
        store_img(img_source, fbid)
        # Store in db

        print("=== ADDED ===")
        print(raw_alt)
        print(clean_alt)
        print(img_source)

        count += 1

        if count < NUMBER_OF_POSTS:
            page.keyboard.press("ArrowRight")
            old_img_source = img_source
            while True:
                new_image = page.locator('img[data-visualcompletion="media-vc-image"]').first
                new_img_source = new_image.get_attribute("src", timeout=1000)
                if (new_img_source != old_img_source):
                    break
                page.wait_for_timeout(3000)

            

with sync_playwright() as p:
    run(p)