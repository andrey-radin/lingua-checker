import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", headless=True)
        page = await b.new_page(viewport={"width":1440,"height":900})
        errs=[]
        page.on("pageerror", lambda e: errs.append(str(e)))
        await page.goto("http://127.0.0.1:8010/text?mode=url&u=https%3A%2F%2Fexample.com", wait_until="networkidle")
        await page.wait_for_timeout(800)
        tabs = await page.locator("[role=tab]").all_inner_texts()
        inp = await page.locator("input.font-mono").input_value()
        await page.click("button:has-text('Проверить страницу')")
        await page.wait_for_timeout(4000)
        body = await page.locator("body").inner_text()
        print("tabs:", tabs)
        print("url prefilled:", inp)
        print("has note:", "не содержит русского" in body or "не выполнялась" in body)
        print("js errors:", errs)
        await b.close()

asyncio.run(main())
