"""
handlers/water_entry.py – Su Takibi modülü.

Davranış:
  - Kullanıcı "💧 Su Takibi" butonuna basar → anlık su paneli görünür.
  - Panel tek bir mesaj üzerinde yaşar; her buton tıklamasında
    edit_message_text ile AYNI mesaj güncellenir (yeni mesaj gönderilmez).
  - Butonlar: [+250 ml]  [+500 ml]  [+1 Litre]  [🗑 Sıfırla]  [⬅️ Ana Menü]
  - Her güncelleme sonrası su barı ve yüzde anlık yenilenir.
  - Günlük hedef aşıldığında ⚠️ uyarısı + tebrik notu çıkar.
  - "💧 Hatırlatıcı Kur" butonu ile kullanıcı su bildirimi ayarlayabilir
    (ConversationHandler ile saat girişi alınır, DB'ye yazılır).

Mesaj güncelleme stratejisi:
  - Telegram edit_message sınırı: 4096 karakter, aynı metin olursa
    "Message is not modified" hatası – sessizce yakalanır.
  - Buton tıklamalarına query.answer() ile hızlı "onay titreşimi" eklenir.
"""
from __future__ import annotations

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
    MessageHandler,
    CommandHandler,
    filters,
)

from database import db
from utils.ui import colored_bar, format_water, progress_bar

logger = logging.getLogger(__name__)

# ── Hatırlatıcı saat girişi için ConversationHandler durumu ─────
WR_AWAIT_TIME = 0   # "water reminder await time"


# ════════════════════════════════════════════════════════════════
#  PANEL OLUŞTURUCU
# ════════════════════════════════════════════════════════════════

def _water_panel(water_ml: int, goal_ml: int, first_name: str) -> str:
    """
    Su takip panelinin tam metnini döner.

    Örnek çıktı:
    ┌─────────────────────────────┐
    💧 Su Takibi  |  Ahmet
    ──────────────────────────────
    🟢 [████████████]  100%
       2.50 L  /  2.50 L

    🏆 Günlük su hedefini tamamladın!
    └─────────────────────────────┘
    """
    bar  = colored_bar(water_ml, goal_ml)
    cur  = format_water(water_ml)
    tgt  = format_water(goal_ml)
    pct  = round(water_ml / goal_ml * 100) if goal_ml > 0 else 0

    # Duruma göre dinamik not
    if pct == 0:
        note = "💡 _Güne bir bardak suyla başla!_"
    elif pct < 25:
        note = "🔴 _Henüz başlangıçtasın, devam et._"
    elif pct < 50:
        note = "🟠 _İyi gidiyorsun, sürdür!_"
    elif pct < 75:
        note = "🟠 _Yarı yoldasın, biraz daha!_"
    elif pct < 100:
        note = "🟢 _Hedefe çok yakınsın, son atılım!_"
    elif pct < 120:
        note = "🏆 _Günlük su hedefini tamamladın!_"
    else:
        note = "⚠️ _Hedefin çok üstündesin – aşırı su da zararlı olabilir._"

    return (
        f"╔═══════════════════════════╗\n"
        f"  💧 *Su Takibi*  |  {first_name}\n"
        f"╚═══════════════════════════╝\n\n"
        f"  {bar}\n"
        f"  `{cur}  /  {tgt}`\n\n"
        f"  {note}\n\n"
        f"──────────────────────────\n"
        f"_Butona her basışta panel güncellenir._"
    )


def _water_keyboard(has_reminder: bool = False) -> InlineKeyboardMarkup:
    """Su paneli buton düzeni."""
    rows = [
        # Satır 1 – Ekleme butonları
        [
            InlineKeyboardButton("+250 ml 💧",  callback_data="water_add_250"),
            InlineKeyboardButton("+500 ml 💧",  callback_data="water_add_500"),
            InlineKeyboardButton("+1 Litre 💧", callback_data="water_add_1000"),
        ],
        # Satır 2 – Özel miktar + sıfırla
        [
            InlineKeyboardButton("✏️ Özel Miktar",  callback_data="water_custom"),
            InlineKeyboardButton("🗑 Sıfırla",       callback_data="water_reset"),
        ],
        # Satır 3 – Hatırlatıcı kur / iptal
        [
            InlineKeyboardButton(
                "🔔 Hatırlatıcıyı Kaldır" if has_reminder else "🔔 Hatırlatıcı Kur",
                callback_data="water_reminder_toggle",
            ),
        ],
        # Satır 4 – Geri
        [
            InlineKeyboardButton("⬅️ Ana Menü", callback_data="menu_dashboard"),
        ],
    ]
    return InlineKeyboardMarkup(rows)


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – PANELİ GÖNDER VEYA GÜNCELLE
# ════════════════════════════════════════════════════════════════

async def _refresh_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    answer_text: str = "",
) -> None:
    """
    Su panelini ya edit_message ile günceller ya da yeni mesaj olarak gönderir.
    answer_text: buton tıklama titreşim mesajı (boş bırakılabilir).
    """
    query      = update.callback_query
    tg_id      = update.effective_user.id

    user  = db.get_user(tg_id)
    log   = db.get_or_create_daily_log(tg_id)
    name  = user.get("first_name", "Sporcu") if user else "Sporcu"
    goal  = int(user.get("water_goal_ml", 2500) or 2500) if user else 2500
    water = int(log.get("water_ml", 0) or 0)

    # Aktif su hatırlatıcısı var mı?
    reminders    = db.get_active_reminders(tg_id)
    has_reminder = any(r["reminder_type"] == "water" for r in reminders)

    panel    = _water_panel(water, goal, name)
    keyboard = _water_keyboard(has_reminder)

    if query:
        await query.answer(answer_text)
        try:
            await query.edit_message_text(
                panel,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboard,
            )
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                logger.warning("Su paneli edit hatası: %s", exc)
    else:
        msg = update.message
        if msg:
            await msg.reply_text(
                panel,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboard,
            )


# ════════════════════════════════════════════════════════════════
#  CALLBACK HANDLER'LAR – BUTON İŞLEMLERİ
# ════════════════════════════════════════════════════════════════

async def cb_open_water(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """'💧 Su Takibi' ana menü butonu → panel aç."""
    await _refresh_panel(update, context)


async def cb_add_water(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """[+250ml], [+500ml], [+1L] butonları → DB güncelle → panel yenile."""
    query = update.callback_query
    tg_id = update.effective_user.id

    amount_map = {
        "water_add_250":  250,
        "water_add_500":  500,
        "water_add_1000": 1000,
    }
    ml = amount_map.get(query.data, 0)
    if ml <= 0:
        await query.answer("❓ Bilinmeyen miktar.")
        return

    updated_log = db.add_water(tg_id, ml)
    new_total   = int(updated_log.get("water_ml", 0) or 0)

    answer = f"💧 +{format_water(ml)} eklendi! Toplam: {format_water(new_total)}"
    await _refresh_panel(update, context, answer_text=answer)


async def cb_reset_water(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """[🗑 Sıfırla] → Bugünkü suyu sıfırla."""
    tg_id = update.effective_user.id
    db.reset_water(tg_id)
    await _refresh_panel(update, context, answer_text="🗑 Su sıfırlandı.")


# ════════════════════════════════════════════════════════════════
#  ÖZEL MİKTAR – ConversationHandler
# ════════════════════════════════════════════════════════════════

async def cb_custom_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """[✏️ Özel Miktar] → kullanıcıdan ml değeri bekle."""
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "✏️ *Özel Su Miktarı*\n\n"
        "Kaç ml su içtin? Sayı olarak yaz:\n"
        "_Örnek: 330 veya 750_\n\n"
        "❌ İptal için /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return WR_AWAIT_TIME


async def handle_custom_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Kullanıcının girdiği sayıyı işler."""
    text = update.message.text.strip()
    try:
        ml = int(float(text.replace(",", ".")))
        if not (10 <= ml <= 5000):
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "⚠️ Lütfen 10–5000 arasında geçerli bir sayı gir (örn: 330)."
        )
        return WR_AWAIT_TIME

    tg_id = update.effective_user.id
    db.add_water(tg_id, ml)

    # ConversationHandler bitince paneli yeni mesaj olarak göster
    await update.message.reply_text(
        f"✅ *{format_water(ml)} eklendi!*",
        parse_mode=ParseMode.MARKDOWN,
    )
    # Yeni panel mesajı gönder (callback query yok, yeni mesaj olarak)
    await _refresh_panel(update, context)
    return ConversationHandler.END


async def cmd_cancel_custom(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    from utils.ui import colored_bar  # lokal import – circular önlemi
    await update.message.reply_text("❌ İptal edildi.")
    await _refresh_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HATIRLATICI TOGGLE
# ════════════════════════════════════════════════════════════════

async def cb_reminder_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Aktif hatırlatıcı varsa kaldırır.
    Yoksa kullanıcıdan saat girmesini ister (ConversationHandler).
    """
    query = update.callback_query
    tg_id = update.effective_user.id
    await query.answer()

    reminders    = db.get_active_reminders(tg_id)
    has_reminder = any(r["reminder_type"] == "water" for r in reminders)

    if has_reminder:
        db.deactivate_reminder(tg_id, "water")
        await _refresh_panel(update, context, answer_text="🔕 Hatırlatıcı kaldırıldı.")
        return ConversationHandler.END
    else:
        await query.edit_message_text(
            "🔔 *Su Hatırlatıcısı*\n\n"
            "Kaç saatte bir hatırlatalım?\n"
            "Saat olarak yaz *(1-8 arası)*:\n\n"
            "_Örnek: 2 → her 2 saatte bir bildirim_\n\n"
            "❌ İptal için /cancel",
            parse_mode=ParseMode.MARKDOWN,
        )
        return WR_AWAIT_TIME


async def handle_reminder_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Kullanıcının girdiği saat aralığını işler.
    Birden fazla hatırlatıcı saati DB'ye yazar (örn: her 2 saatte bir → 09:00, 11:00…).
    """
    text = update.message.text.strip()
    try:
        interval_h = int(text)
        if not (1 <= interval_h <= 8):
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "⚠️ Lütfen 1 ile 8 arasında bir sayı gir (örn: 2)."
        )
        return WR_AWAIT_TIME

    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)

    # Uyku saatleri – DND penceresi
    sleep_start_str = user.get("sleep_start") if user else None
    sleep_end_str   = user.get("sleep_end")   if user else None

    # Uyku başlangıcını belirle (yoksa 23:00 varsayılan)
    from datetime import time as dtime
    sleep_start_h = 23
    sleep_end_h   = 7
    if sleep_start_str:
        try:
            sleep_start_h = int(str(sleep_start_str)[:2])
        except Exception:
            pass
    if sleep_end_str:
        try:
            sleep_end_h = int(str(sleep_end_str)[:2])
        except Exception:
            pass

    # Her gün uyanış saatinden uyku saatine kadar olan dilimler
    # İlk hatırlatıcıyı sabah uyku bitiş saatinde başlat
    slots_written = 0
    h = sleep_end_h
    # Önce eski su hatırlatıcılarını temizle
    db.deactivate_reminder(tg_id, "water")

    while True:
        # DND kontrolü: uyku aralığında mı?
        if _is_in_dnd(h, sleep_start_h, sleep_end_h):
            h = (h + 1) % 24
            continue
        time_str = f"{h:02d}:00"
        # Her saat için ayrı bir kayıt – upsert çakışmasını önlemek için
        # reminder_type'a saat ekle (water_09, water_11…)
        _upsert_timed_reminder(tg_id, "water", time_str)
        slots_written += 1
        h = (h + interval_h) % 24
        if h == sleep_end_h or slots_written >= 12:   # Döngü koruması
            break

    await update.message.reply_text(
        f"✅ *Hatırlatıcı kuruldu!*\n\n"
        f"Her *{interval_h} saatte bir* su içmeni hatırlatacağım. 💧\n"
        f"_(DND: {sleep_start_h:02d}:00 – {sleep_end_h:02d}:00 arası bildirim gönderilmez)_",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _refresh_panel(update, context)
    return ConversationHandler.END


def _is_in_dnd(hour: int, sleep_start_h: int, sleep_end_h: int) -> bool:
    """Verilen saat DND (uyku) penceresinde mi?"""
    if sleep_start_h < sleep_end_h:
        # Örn: 01:00–07:00 (gece yarısından önce başlamıyor)
        return sleep_start_h <= hour < sleep_end_h
    else:
        # Örn: 23:00–07:00 (gece yarısını geçiyor)
        return hour >= sleep_start_h or hour < sleep_end_h


def _upsert_timed_reminder(telegram_id: int, base_type: str, time_str: str) -> None:
    """Her saat için tekil reminder kaydı oluşturur/günceller."""
    payload = {
        "telegram_id":   telegram_id,
        "reminder_type": base_type,
        "reminder_time": time_str,
        "is_active":     True,
    }
    db.get_client().table("reminders").insert(payload).execute()


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_water_handler() -> ConversationHandler:
    """
    bot.py'da app.add_handler(get_water_handler()) olarak kayıt edilir.
    """
    return ConversationHandler(
        entry_points=[
            # Ana menü butonu
            CallbackQueryHandler(cb_open_water,    pattern="^menu_water$"),
            # Su ekleme butonları (panel zaten açıkken)
            CallbackQueryHandler(cb_add_water,     pattern="^water_add_"),
            CallbackQueryHandler(cb_reset_water,   pattern="^water_reset$"),
            # Özel miktar girişi
            CallbackQueryHandler(cb_custom_start,  pattern="^water_custom$"),
            # Hatırlatıcı toggle
            CallbackQueryHandler(cb_reminder_toggle, pattern="^water_reminder_toggle$"),
        ],
        states={
            WR_AWAIT_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, _dispatch_text_input),
                CommandHandler("cancel", cmd_cancel_custom),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel_custom),
            CallbackQueryHandler(
                lambda u, c: ConversationHandler.END,
                pattern="^menu_dashboard$",
            ),
        ],
        allow_reentry=True,
        per_message=False,
        name="water_conversation",
    )


# ════════════════════════════════════════════════════════════════
#  METİN GİRİŞ DİSPATCHER
#  (özel miktar mu, hatırlatıcı saati mi — context'e göre ayırt eder)
# ════════════════════════════════════════════════════════════════

async def _dispatch_text_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    WR_AWAIT_TIME durumundayken hem özel miktar hem hatırlatıcı saat girişi
    aynı state üzerinde yaşar. context.user_data["wr_mode"] ile ayırt edilir:
      "custom"   → handle_custom_amount
      "reminder" → handle_reminder_time  (varsayılan)
    """
    mode = context.user_data.get("wr_mode", "reminder")
    if mode == "custom":
        context.user_data.pop("wr_mode", None)
        return await handle_custom_amount(update, context)
    else:
        context.user_data.pop("wr_mode", None)
        return await handle_reminder_time(update, context)


# cb_custom_start ve cb_reminder_toggle'ı mode belirleyecek şekilde güncelle
_original_cb_custom_start    = cb_custom_start
_original_cb_reminder_toggle = cb_reminder_toggle


async def cb_custom_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:  # type: ignore[no-redef]
    context.user_data["wr_mode"] = "custom"
    return await _original_cb_custom_start(update, context)


async def cb_reminder_toggle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:  # type: ignore[no-redef]
    context.user_data["wr_mode"] = "reminder"
    return await _original_cb_reminder_toggle(update, context)
