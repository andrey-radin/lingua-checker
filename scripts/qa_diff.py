import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", headless=True)
        page = await b.new_page(viewport={"width":1440,"height":900})
        errs=[]
        page.on("pageerror", lambda e: errs.append(str(e)))
        await page.goto("http://127.0.0.1:8010/scan/96e175e1-6029-48c8-b7db-1d451d5e8e98", wait_until="networkidle")
        await page.wait_for_timeout(1500)
        btn = page.locator("button:has-text('Сравнить')")
        print("compare btn:", await btn.count())
        await btn.click()
        await page.wait_for_timeout(600)
        dlg = page.locator("[role=dialog]")
        print("dialog:", await dlg.count())
        # выбрать первый кандидат и сравнить
        await page.locator("[role=dialog] button:has-text('Сравнить')").last.click()
        await page.wait_for_timeout(1200)
        body = await page.locator("[role=dialog]").inner_text()
        print("has summary:", "новых" in body and "исправлено" in body)
        print("rows:", await page.locator("[role=dialog] tbody tr").count())
        print("js errors:", errs)
        await b.close()

asyncio.run(main())
