from playwright.async_api import async_playwright


async def get_behance_media(url: str) -> dict[str, list[str]]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            await page.wait_for_selector("div.project-module", timeout=15_000)

            images = await page.eval_on_selector_all(
                "div.project-module img",
                "elements => elements.map(el => el.currentSrc || el.src)",
            )
            videos = await page.eval_on_selector_all(
                "video source, div.project-module video",
                "elements => elements.map(el => el.src || el.currentSrc)",
            )
            return {
                "images": list(dict.fromkeys(url for url in images if url.startswith("http"))),
                "videos": list(dict.fromkeys(url for url in videos if url.startswith("http"))),
            }
        finally:
            await browser.close()
