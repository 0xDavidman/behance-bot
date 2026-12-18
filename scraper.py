import asyncio
import logging
import re

from patchright.async_api import Page
from scrapling.fetchers import AsyncFetcher, StealthyFetcher

logger = logging.getLogger(__name__)

# Chromium is heavy (the free Render plan has 512 MB of RAM), so only one
# browser fallback is allowed to run at a time.
_BROWSER_LOCK = asyncio.Semaphore(1)


class BehanceChallengeError(RuntimeError):
    pass


# Behance serves project images from ".../project_modules/<size>/<file>".
# The same <file> exists in several <size> folders, so we group by file and
# keep the largest variant. Cover thumbnails live under /projects/ or
# /project_covers/ and avatars under /user/, so they are never matched here.
_PROJECT_IMAGE_RE = re.compile(
    r"https://[a-z0-9.-]*behance\.net/project_modules/"
    r"(?P<size>[^/\"'\\\s<>]+)/(?P<name>[^/\"'\\\s<>?]+)"
)
_VIDEO_RE = re.compile(r"https://[^\"'\\\s<>]+?\.mp4(?:\?[^\"'\\\s<>]*)?")

_SPECIAL_SIZE_SCORES = {"source": 100_000, "original": 100_000, "fs": 4_000, "hd": 1_200, "disp": 1_000}


def _size_score(size: str) -> float:
    webp = size.endswith("_webp")
    base = size.removesuffix("_webp")
    if base in _SPECIAL_SIZE_SCORES:
        score = float(_SPECIAL_SIZE_SCORES[base])
    else:
        digits = re.search(r"\d+", base)
        score = float(digits.group()) if digits else 0.0
    # Telegram handles jpg/png better than webp, so webp is a last resort.
    return score - 1_000_000 if webp else score


def _is_challenge_title(title: str) -> bool:
    return "client challenge" in (title or "").casefold()


def parse_project_media(html: str) -> dict[str, list[str]]:
    """Extract full-size image and video URLs from a Behance project page.

    Works on the raw HTML, including the JSON state embedded in it, so it does
    not depend on the exact JSON schema or on a browser having rendered the page.
    """
    text = html.replace("\\/", "/").replace("\\u002F", "/").replace("&amp;", "&")

    best: dict[str, tuple[float, str]] = {}
    order: list[str] = []
    for match in _PROJECT_IMAGE_RE.finditer(text):
        # The webp variant of an image has a different extension, so group by stem.
        key = match.group("name").rsplit(".", 1)[0]
        score = _size_score(match.group("size"))
        if key not in best:
            order.append(key)
        if key not in best or score > best[key][0]:
            best[key] = (score, match.group(0))

    images = [best[key][1] for key in order]
    videos = list(dict.fromkeys(_VIDEO_RE.findall(text)))
    return {"images": images, "videos": videos}


async def _fetch_fast(url: str) -> dict[str, list[str]]:
    """Plain HTTP request (no browser): cheap and quick when Behance allows it."""
    response = await AsyncFetcher.get(
        url,
        impersonate="chrome",
        stealthy_headers=True,
        follow_redirects=True,
        timeout=30,
        retries=2,
    )
    if response.status >= 400:
        raise RuntimeError(f"Behance returned HTTP {response.status}")

    title = response.css("title::text").get() or ""
    if _is_challenge_title(title):
        raise BehanceChallengeError("Behance returned a client challenge page")

    return parse_project_media(response.html_content)


async def _scroll_to_bottom(page: Page) -> None:
    """Scroll so lazy-loaded images and videos are added to the page."""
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


async def _fetch_with_browser(url: str) -> dict[str, list[str]]:
    """Fallback: render the page in a stealth browser."""
    captured: dict[str, str] = {"html": ""}

    async def collect_html(page: Page) -> None:
        await _scroll_to_bottom(page)
        captured["html"] = await page.content()

    async with _BROWSER_LOCK:
        response = await StealthyFetcher.async_fetch(
            url,
            timeout=45_000,
            retries=1,
            wait=1_000,
            page_action=collect_html,
        )

    if response.status >= 400:
        raise RuntimeError(f"Behance returned HTTP {response.status}")

    title = response.css("title::text").get() or ""
    if _is_challenge_title(title):
        raise BehanceChallengeError(
            "Behance returned a client challenge instead of the project page"
        )

    media = parse_project_media(captured["html"] or response.html_content)
    if not media["images"] and not media["videos"]:
        raise RuntimeError(
            f"No project media found at {response.url!r} (page title: {title!r})"
        )
    return media


async def get_behance_media(url: str) -> dict[str, list[str]]:
    try:
        media = await _fetch_fast(url)
        if media["images"] or media["videos"]:
            logger.info(
                "Fast fetch succeeded images=%s videos=%s",
                len(media["images"]),
                len(media["videos"]),
            )
            return media
        reason = "no media found in the static HTML"
    except Exception as exc:  # noqa: BLE001 - any failure should trigger the fallback
        reason = f"{type(exc).__name__}: {exc}"

    logger.warning("Fast fetch did not work (%s); falling back to the browser", reason)
    return await _fetch_with_browser(url)
