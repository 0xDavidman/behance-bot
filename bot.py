   ```python
   import asyncio
   import logging
   import os
   import re
   from aiogram import Bot, Dispatcher, F
   from aiogram.types import Message, InputMediaPhoto
   from aiogram.filters import CommandStart
   from scraper import get_behance_media

   logging.basicConfig(level=logging.INFO)
   BOT_TOKEN = os.getenv("BOT_TOKEN")

   bot = Bot(token=BOT_TOKEN)
   dp = Dispatcher()

   def is_valid_behance_url(url: str) -> bool:
       pattern = r"^https?:\/\/(www\.)?behance\.net\/gallery\/\d+\/.+"
       return bool(re.match(pattern, url))

   @dp.message(CommandStart())
   async def cmd_start(message: Message):
       await message.answer("👋 أهلاً بك! أرسل لي رابط مشروع Behance وسأقوم بسحب الصور وفيديوهات المشروع لك فوراً.")

   @dp.message(F.text)
   async def handle_behance_link(message: Message):
       url = message.text.strip()
       if not is_valid_behance_url(url):
           await message.answer("⚠️ يرجى إرسال رابط مشروع Behance صحيح.")
           return
         processing_msg = await message.answer("⏳ جاري سحب محتوى المشروع...")
       media_data = await get_behance_media(url)
       images = media_data["images"]
       videos = media_data["videos"]

       if not images and not videos:
           await processing_msg.edit_text("❌ لم يتم العثور على محتوى في هذا الرابط.")
           return

       await processing_msg.edit_text(f"✅ تم العثور على {len(images)} صورة. جاري الإرسال...")

       for video_url in videos:
           try:
               await message.answer_video(video=video_url)
           except Exception:
               pass

       if images:
           chunk_size = 10
           for i in range(0, len(images), chunk_size):
               chunk = images[i:i + chunk_size]
               media_group = [InputMediaPhoto(media=img) for img in chunk]
               try:
                   await message.answer_media_group(media=media_group)
                   await asyncio.sleep(0.5)
               except Exception:
                   pass

       await message.answer("🎓 تم الانتهاء بنجاح!")

   async def main():
       await dp.start_polling(bot)

   if __name__ == "__main__":
       asyncio.run(main())
   ```
