from patchright.async_api import Page
from scrapling.fetchers import StealthyFetcher


async def _extract_project_media(page: Page) -> dict[str, list[str]]:
    await page.wait_for_timeout(1_500)

    stable_bottom_checks = 0
    for _ in range(60):
        at_bottom = await page.evaluate(
            "window.scrollY + window.innerHeight >= document.body.scrollHeight"
        )
        if at_bottom:
            stable_bottom_checks += 1
            if stable_bottom_checks >= 3:
                break
        else:
            stable_bottom_checks = 0

        await page.evaluate("window.scrollBy(0, Math.max(window.innerHeight * 0.8, 500))")
        await page.wait_for_timeout(250)

    await page.wait_for_timeout(1_000)
    return await page.evaluate(
        """() => {
            const largestSrcsetUrl = (srcset) => {
                if (!srcset) return "";
                const candidates = srcset.split(",").map(candidate => {
                    const [url, size = "0w"] = candidate.trim().split(/\\s+/);
                    return {url, size: Number.parseFloat(size) || 0};
                });
                return candidates.reduce(
                    (largest, candidate) => candidate.size > largest.size ? candidate : largest,
                    {url: "", size: -1}
                ).url;
            };
            const images = Array.from(new Set(Array.from(document.images)
                .filter(img => img.naturalWidth >= 250 && img.naturalHeight >= 150)
                .map(img => {
                    const pictureSrcset = img.closest("picture")?.querySelector("source")?.srcset;
                    return largestSrcsetUrl(pictureSrcset)
                        || largestSrcsetUrl(img.srcset)
                        || img.currentSrc
                        || img.src;
                })));
            const videos = Array.from(new Set(
                Array.from(document.querySelectorAll("video, video source"))
                    .map(el => el.currentSrc || el.src)
            ));
            return {images, videos};
        }"""
    )


async def get_behance_media(url: str) -> dict[str, list[str]]:
    media: dict[str, list[str]] = {"images": [], "videos": []}

    async def collect_media(page: Page) -> None:
        media.update(await _extract_project_media(page))

    response = await StealthyFetcher.async_fetch(
        url,
        timeout=45_000,
        retries=1,
        wait=1_000,
        page_action=collect_media,
    )
    if response.status >= 400:
        raise RuntimeError(f"Behance returned HTTP {response.status}")

    for media_type in ("images", "videos"):
        media[media_type] = list(
            dict.fromkeys(
                item
                for item in media[media_type]
                if isinstance(item, str) and item.startswith("https://")
            )
        )

    if not media["images"] and not media["videos"]:
        raise RuntimeError(
            f"No project media found at {response.url!r} "
            f"(page title: {response.css('title::text').get()!r})"
        )
    return media
