
   ```python
   import asyncio
   from playwright.async_api import async_playwright

   async def get_behance_media(url: str):
       async with async_playwright() as p:
           browser = await p.chromium.launch(headless=True)
           page = await browser.new_page()
           try:
               await page.goto(url, timeout=60000)
               await page.wait_for_selector("img", timeout=10000)
               images = await page.eval_on_selector_all(
                   "div.project-module img", 
                   "elements => elements.map(el => el.src)"
               )
               videos = await page.eval_on_selector_all(
                   "video source, div.project-module video", 
                   "elements => elements.map(el => el.src || el.currentSrc)"
               )
               clean_images = list(set([img for img in images if "50" not in img and "115" not in img]))
               clean_videos = list(set([v for v in videos if v]))
               await browser.close()
               return {"images": clean_images, "videos": clean_videos}
           except Exception as e:
               await browser.close()
               return {"images": [], "videos": []}
   ```
