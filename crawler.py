import requests
import os
import json
from playwright.sync_api import sync_playwright, Playwright

def clean_post_url(url):
    if url and "&set=" in url:
        url = url.split("&set=")[0]
    return url

def store_img(img_url, fbid):
    if img_url:
        try:
            response = requests.get(img_url, timeout=10)
            if response.status_code == 200:
                file_name = f"post_{fbid}.jpg"
                file_path = os.path.join("tan-quotes", file_name)
                with open(file_path, "wb") as f:
                    f.write(response.content)
                print(f"Saved image {fbid}")
                return file_path
            else:
                print(f"Error while downloading: Status code {response.status_code}")
        except Exception as e:
            print(f"Error: {e}")
    

def run(playwright: Playwright):
    # Connect to browser and page
    chromium = playwright.chromium
    browser = chromium.connect_over_cdp("http://localhost:9222")
    context = browser.contexts[0]
    page = context.pages[0]

    # Make dir for image storing
    os.makedirs("tan-quotes", exist_ok=True)
    
    # Data structures
    data_list = []
    fbid_set = set()

    while len(fbid_set) < 10:
        all_posts = page.get_by_role("link").filter(
            has=page.locator('img[data-imgperflogname="feedImage"]')
        )
        current_posts = all_posts.all()
        print(f"Found {all_posts.count()} posts")

        for post in current_posts:
            href = post.get_attribute("href")
            if not href: continue
            img_locator = post.locator('img[data-imgperflogname="feedImage"]')
            if img_locator.count() < 1: continue
            url = clean_post_url(href)
            if "?fbid=" in url:
                fbid = url.split("?fbid=")[1]
            else:
                continue
            if fbid in fbid_set: continue
            
            fbid_set.add(fbid)

            img_url = img_locator.first.get_attribute("src")        
            img_path = store_img(img_url, fbid)
            item = {
                "id": fbid,
                "url": url,
                "image_url": img_url,
                "image_path": img_path
            }
            data_list.append(item)
            print(item)
            
        page.bring_to_front()
        page.focus("body")
        if current_posts: 
            current_posts[-1].scroll_into_view_if_needed()
        page.mouse.wheel(0, 1000)
        page.wait_for_timeout(3000)
    
    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(data_list, f, ensure_ascii=False, indent=4)

with sync_playwright() as p:
    run(p)
    