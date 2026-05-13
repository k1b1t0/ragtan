import requests
from playwright.sync_api import sync_playwright, Playwright

def clean_post_url(url):
    if url and "&set=" in url:
        url = url.split("&set=")[0]
    return url

def run(playwright: Playwright):
    chromium = playwright.chromium
    browser = chromium.connect_over_cdp("http://localhost:9222")
    
    context = browser.contexts[0]
    page = context.pages[0]
    
    print("Current page: " + page.title())

    all_posts = page.get_by_role("link").filter(
        has=page.locator('img[data-imgperflogname="feedImage"]')
    )

    count = all_posts.count()
    print(f"Found {count} posts")

    target_post = all_posts.nth(1)

    url = clean_post_url(target_post.get_attribute("href"))

    image_inside = target_post.locator('img').first
    
    img_url = image_inside.get_attribute("src")

    if img_url:
        try:
            response = requests.get(img_url, timeout=10)
            if response.status_code == 200:
                fbid = url.split("?fbid=")[1]
                file_name = f"post_{fbid}.jpg"
                with open(file_name, "wb") as f:
                    f.write(response.content)
                print(f"Saved image {fbid}")
            else:
                print(f"Error while downloading: Status code {response.status_code}")
        except Exception as e:
            print(f"Error: {e}")

    print(url)
    print(img_url)

with sync_playwright() as p:
    run(p)
    