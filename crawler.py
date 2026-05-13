from playwright.sync_api import sync_playwright, Playwright

def run(playwright: Playwright):
    chromium = playwright.chromium
    browser = chromium.launch(
        executable_path="/usr/bin/chromium",
        headless=False
    )
    page = browser.new_page()
    page.goto("https://www.facebook.com/dictionary.rabbit")
    
    print(page.title())
    
    browser.close()

with sync_playwright() as p:
    run(p)
    