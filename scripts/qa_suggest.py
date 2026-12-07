import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(channel="chrome", headless=True)
        page = await b.new_page(viewport={"width":1440,"height":900})
        errs=[]
        page.on("pageerror", lambda e: errs.append(str(e)))
        await page.goto("http://127.0.0.1:8010/text", wait_until="networkidle")
        await page.fill("textarea", "Купите checkout и delivery в нашем магазине. Mobilnost vsegda ryadom.")
        await page.click("button:has-text('Проверить текст')")
        await page.wait_for_timeout(2500)
        body = await page.locator("body").inner_text()
        print("замена checkout:", "оформление заказа" in body)
        print("замена delivery:", "доставка" in body)
        # фильтр
        await page.locator("button:has-text('все находки'), [role=combobox]").first.click()
        await page.wait_for_timeout(400)
        await page.locator("[role=option]:has-text('60')").click()
        await page.wait_for_timeout(500)
        body2 = await page.locator("body").inner_text()
        print("filter applied:", "показано" in body2)
        print("js errors:", errs)
        await b.close()

asyncio.run(main())
