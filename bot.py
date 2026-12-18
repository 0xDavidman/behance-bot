import asyncio
import logging
import re
from hmac import compare_digest
from urllib.parse import urlsplit

from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import CommandStart
from aiogram.types import InputMediaPhoto, Message, Update
from aiohttp import web

from config import BOT_TOKEN, PORT, POLLING, RENDER_EXTERNAL_URL, WEBHOOK_SECRET
from scraper import BehanceChallengeError, get_behance_media

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

dp = Dispatcher()
background_tasks: set[asyncio.Task] = set()


async def process_update(bot: Bot, update: Update) -> None:
    try:
        await dp.feed_update(bot, update)
        logger.info("Processed Telegram update update_id=%s", update.update_id)
    except Exception:
        logger.exception("Failed to process Telegram update update_id=%s", update.update_id)


def is_valid_behance_url(url: str) -> bool:
    try:
        parsed_url = urlsplit(url)
    except ValueError:
        return False
    return (
        parsed_url.scheme in {"http", "https"}
        and parsed_url.hostname in {"behance.net", "www.behance.net"}
        and re.fullmatch(r"/gallery/\d+/[^/]+/?", parsed_url.path) is not None
    )


@dp.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(
        "👋 أهلاً بك! أرسل لي رابط مشروع Behance وسأقوم بسحب الصور "
        "وفيديوهات المشروع لك فوراً."
    )


@dp.message(F.text)
async def handle_behance_link(message: Message) -> None:
    url = (message.text or "").strip()
    logger.info("Received text message message_id=%s", message.message_id)
    if not is_valid_behance_url(url):
        logger.info(
            "Rejected message_id=%s because it was not a Behance project URL",
            message.message_id,
        )
        await message.answer("⚠️ يرجى إرسال رابط مشروع Behance صحيح.")
        return

    project_id = urlsplit(url).path.split("/")[2]
    logger.info("Starting Behance project fetch project_id=%s", project_id)
    processing_msg = await message.answer("⏳ جاري سحب محتوى المشروع...")
    try:
        media_data = await get_behance_media(url)
    except BehanceChallengeError:
        logger.warning("Behance blocked automated access project_id=%s", project_id)
        await processing_msg.edit_text(
            "⚠️ Behance يمنع الوصول إلى هذا المشروع حالياً. جرّب مرة أخرى لاحقاً."
        )
        return
    except Exception:
        logger.exception("Could not retrieve Behance project project_id=%s", project_id)
        await processing_msg.edit_text("❌ تعذر سحب محتوى المشروع. يرجى المحاولة لاحقاً.")
        return

    images = media_data["images"]
    videos = media_data["videos"]
    logger.info(
        "Fetched Behance project project_id=%s images=%s videos=%s",
        project_id,
        len(images),
        len(videos),
    )
    if not images and not videos:
        await processing_msg.edit_text("❌ لم يتم العثور على محتوى في هذا الرابط.")
        return

    await processing_msg.edit_text(f"✅ تم العثور على {len(images)} صورة. جاري الإرسال...")
    failed_sends = 0

    for video_url in videos:
        try:
            await message.answer_video(video=video_url)
        except TelegramAPIError:
            failed_sends += 1
            logger.exception("Could not send Behance video: %s", video_url)

    for start in range(0, len(images), 10):
        media_group = [
            InputMediaPhoto(media=image_url)
            for image_url in images[start : start + 10]
        ]
        try:
            await message.answer_media_group(media=media_group)
        except TelegramAPIError:
            failed_sends += 1
            logger.exception("Could not send Behance image group")
        await asyncio.sleep(0.5)

    if failed_sends:
        await message.answer(
            f"⚠️ تعذر إرسال {failed_sends} جزء من المحتوى. "
            "قد تكون بعض الملفات غير متاحة من Telegram."
        )
    else:
        await message.answer("🎓 تم الانتهاء بنجاح!")


def create_app() -> web.Application:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN must be set in the Render environment.")
    if not WEBHOOK_SECRET or not re.fullmatch(r"[A-Za-z0-9_-]{1,256}", WEBHOOK_SECRET):
        raise RuntimeError(
            "WEBHOOK_SECRET must be set to 1-256 letters, digits, underscores, or hyphens."
        )
    if not RENDER_EXTERNAL_URL or not RENDER_EXTERNAL_URL.startswith("https://"):
        raise RuntimeError("RENDER_EXTERNAL_URL must be the public HTTPS Render service URL.")

    bot = Bot(token=BOT_TOKEN)
    webhook_url = f"{RENDER_EXTERNAL_URL.rstrip('/')}/webhook"
    app = web.Application()

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"status": "ok"})

    async def webhook(request: web.Request) -> web.Response:
        supplied_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not compare_digest(supplied_secret, WEBHOOK_SECRET):
            raise web.HTTPForbidden(text="Invalid webhook secret")

        update = Update.model_validate(await request.json(), context={"bot": bot})
        update_types = sorted(update.model_fields_set - {"update_id"})
        logger.info(
            "Received Telegram update update_id=%s type=%s",
            update.update_id,
            ",".join(update_types) or "unknown",
        )
        # Scraping can take longer than Telegram's webhook timeout, and Telegram
        # re-sends an update it did not get a quick answer for. Acknowledge right
        # away and do the work in the background.
        task = asyncio.create_task(process_update(bot, update))
        background_tasks.add(task)
        task.add_done_callback(background_tasks.discard)
        return web.Response(text="ok")

    async def on_startup(_app: web.Application) -> None:
        await bot.set_webhook(
            webhook_url,
            secret_token=WEBHOOK_SECRET,
            allowed_updates=dp.resolve_used_update_types(),
            max_connections=2,
        )
        logger.info("Telegram webhook registered at %s", webhook_url)

    async def on_cleanup(_app: web.Application) -> None:
        await bot.session.close()

    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    app.router.add_post("/webhook", webhook)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    return app


async def run_polling() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN must be set.")
    bot = Bot(token=BOT_TOKEN)
    try:
        # Telegram allows either a webhook or polling, so remove the webhook.
        await bot.delete_webhook(drop_pending_updates=True)
        logger.info("Polling mode: webhook removed, waiting for messages")
        await dp.start_polling(bot)
    finally:
        await bot.session.close()


if __name__ == "__main__":
    if POLLING:
        asyncio.run(run_polling())
    else:
        web.run_app(create_app(), host="0.0.0.0", port=PORT)
