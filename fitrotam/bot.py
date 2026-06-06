from __future__ import annotations

import asyncio
import sys
import logging
from telegram.ext import Application

# Windows kullanan yeni Python sürümleri için event loop ayarı
if sys.platform == 'win32':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from config import TELEGRAM_BOT_TOKEN
from handlers.onboarding      import get_onboarding_handler
from handlers.main_menu       import get_main_menu_handlers
from handlers.food_entry      import get_food_entry_handler
from handlers.water_entry     import get_water_handler
from handlers.encyclopedia    import get_encyclopedia_handlers
from handlers.coach_chat      import get_coach_chat_handler
from handlers.coach_menu      import get_coach_menu_handler, get_coach_panel_handlers
from handlers.metrics_entry   import get_metrics_handler
from handlers.supplement_entry import get_supplement_handler
from handlers.photo_entry     import get_photo_handler
from handlers.checkin_entry   import get_checkin_handler
from handlers.reminders_menu  import get_reminders_handler
from handlers.profile_menu    import get_profile_handler
from services.scheduler       import setup_scheduler, shutdown_scheduler

logging.basicConfig(
    format="%(asctime)s | %(levelname)-8s | %(name)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

async def _on_startup(app: Application) -> None:
    scheduler = setup_scheduler(app)
    scheduler.start()

async def main_async() -> None:
    """Uygulamayı asenkron döngü içinde başlatan ana fonksiyon"""
    # Botu inşa et
    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    # Başlangıç fonksiyonunu bağla
    app.job_queue.run_once(lambda ctx: _on_startup(app), when=0)

    # Bütün handler'ları (modülleri) sırayla kaydet
    app.add_handler(get_onboarding_handler())
    app.add_handlers(get_main_menu_handlers())
    app.add_handler(get_water_handler())
    app.add_handler(get_food_entry_handler())
    app.add_handlers(get_encyclopedia_handlers())
    app.add_handler(get_coach_chat_handler())
    app.add_handler(get_coach_menu_handler())
    app.add_handlers(get_coach_panel_handlers())
    app.add_handler(get_metrics_handler())
    app.add_handler(get_supplement_handler())
    app.add_handler(get_photo_handler())
    app.add_handler(get_checkin_handler())
    app.add_handler(get_reminders_handler())
    app.add_handler(get_profile_handler())

    logger.info("✅ 14 modül kayıt edildi. FitRotam çalışıyor! 🚀")

    # Python 3.14+ uyumlu asenkron başlatma adımları
    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    
    # Bot açık olduğu sürece döngüyü canlı tut
    try:
        while True:
            await asyncio.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()

if __name__ == '__main__':
    try:
        asyncio.run(main_async())
    except KeyboardInterrupt:
        print("\nBot kapatıldı.")