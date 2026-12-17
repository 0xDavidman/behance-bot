from playwright.async_api import Page, async_playwright


async def _load_lazy_content(page: Page) -> None:
    await page.wait_for_timeout(2_000)
    stable_bottom_checks = 0

    for _ in range(40):
        state = await page.evaluate(
            """() => ({
                height: document.body.scrollHeight,
                bottom: window.scrollY + window.innerHeight >= document.body.scrollHeight
            })"""
        )
        if state["bottom"]:
            stable_bottom_checks += 1
            if stable_bottom_checks >= 3:
                break
        else:
            stable_bottom_checks = 0

        await page.evaluate("window.scrollBy(0, Math.max(window.innerHeight * 0.8, 500))")
        await page.wait_for_timeout(300)

    await page.wait_for_timeout(1_000)


async def get_behance_media(url: str) -> dict[str, list[str]]:
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        try:
            page = await browser.new_page()
            response = await page.goto(url, wait_until="domcontentloaded", timeout=60_000)
            if response and response.status >= 400:
                raise RuntimeError(f"Behance returned HTTP {response.status}")
            await _load_lazy_content(page)

            media = await page.evaluate(
                """() => {
                    const images = Array.from(document.images)
                        .filter(img => img.naturalWidth >= 250 && img.naturalHeight >= 150)
                        .map(img => img.currentSrc || img.src);
                    const videos = Array.from(document.querySelectorAll(
                        "video, video source"
                    )).map(el => el.currentSrc || el.src);
                    return { images, videos };
                }"""
            )
            images = list(
                dict.fromkeys(
                    media_url
                    for media_url in media["images"]
                    if media_url.startswith("http")
                )
            )
            videos = list(
                dict.fromkeys(
                    media_url
                    for media_url in media["videos"]
                    if media_url.startswith("http")
                )
            )
            if not images and not videos:
                title = await page.title()
                raise RuntimeError(
                    f"No project media found at {page.url!r} (page title: {title!r})"
                )
            return {"images": images, "videos": videos}
        finally:
            await browser.close()
