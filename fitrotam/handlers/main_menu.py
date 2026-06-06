"""
handlers/main_menu.py – Ana menü ve Dashboard yöneticisi.

Sorumluluklar:
  - /menu ve /start (kayıtlı kullanıcı) komutlarını karşılar
  - Her çağrıda güncel dashboard mesajını (DB + hava durumu) üretir
  - Mesajı mümkünse düzenler (edit), değilse yeni gönderir
  - "🔄 Yenile" butonu ile anlık güncelleme sağlar
  - Diğer modüllere yönlendiren InlineKeyboard menüsü sunar
  - Koç karakteri aktifse hava durumu tavsiyesini buna göre renklendiri
"""
from __future__ import annotations

import logging
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    BotCommand,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
)

from database import db
from utils.ui import build_dashboard
from services.weather import get_weather_text

logger = logging.getLogger(__name__)


# ════════════════════════════════════════════════════════════════
#  ANA MENÜ KLAVYE TANIMI
# ════════════════════════════════════════════════════════════════

def _main_keyboard() -> InlineKeyboardMarkup:
    """
    5 satır × 2 sütun düzeni.
    callback_data isimleri "menu_<modül>" kuralını izler.
    """
    rows = [
        # ── Satır 1: Veri girişi ──────────────────────────────
        [
            InlineKeyboardButton("🍽  Besin Ekle",     callback_data="menu_food"),
            InlineKeyboardButton("💧 Su Takibi",        callback_data="menu_water"),
        ],
        # ── Satır 2: Takip ───────────────────────────────────
        [
            InlineKeyboardButton("💊 Takviyeler",       callback_data="menu_supplements"),
            InlineKeyboardButton("👟 Adım / Uyku",      callback_data="menu_activity"),
        ],
        # ── Satır 3: Gelişim ─────────────────────────────────
        [
            InlineKeyboardButton("📸 İlerleme Fotoğrafı", callback_data="menu_photo"),
            InlineKeyboardButton("📅 Haftalık Check-In",  callback_data="menu_checkin"),
        ],
        # ── Satır 4: Bilgi & Koç ─────────────────────────────
        [
            InlineKeyboardButton("📚 Ansiklopedi",      callback_data="menu_encyclopedia"),
            InlineKeyboardButton("🤖 AI Koç",           callback_data="menu_coach"),
        ],
        # ── Satır 5: Sistem ──────────────────────────────────
        [
            InlineKeyboardButton("🔔 Hatırlatıcılar",  callback_data="menu_reminders"),
            InlineKeyboardButton("⚙️  Profil",          callback_data="menu_profile"),
        ],
        # ── Satır 6: Yenile ──────────────────────────────────
        [
            InlineKeyboardButton("🔄 Yenile", callback_data="menu_dashboard"),
        ],
    ]
    return InlineKeyboardMarkup(rows)


# ════════════════════════════════════════════════════════════════
#  DASHBOARD BUILDER (async)
# ════════════════════════════════════════════════════════════════

async def _build_dashboard_message(telegram_id: int) -> str:
    """
    Veritabanından tüm güncel verileri çeker,
    hava durumunu alır ve hazır dashboard metnini döner.
    """
    user  = db.get_user(telegram_id)
    if not user:
        return "⚠️ Profil bulunamadı. Lütfen /start ile yeniden kayıt ol."

    log   = db.get_or_create_daily_log(telegram_id)
    supps = db.get_supplement_logs(telegram_id)

    # Koç karakteri aktifse hava tavsiyesini karaktere göre renklendiri
    coach_char = None
    if user.get("coach_enabled") and user.get("coach_character"):
        coach_char = user["coach_character"]

    weather_text = ""
    city = user.get("city", "").strip()
    if city:
        weather_text = await get_weather_text(city, coach_char)

    return build_dashboard(user, log, supps, weather_text)


# ════════════════════════════════════════════════════════════════
#  GÖNDERME / GÜNCELLEME YARDIMCISI
# ════════════════════════════════════════════════════════════════

async def _send_or_edit_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    - CallbackQuery varsa mesajı düzenlemeye çalışır (edit).
      Metin değişmemişse Telegram BadRequest fırlatır → sessizce yakala.
    - Aksi hâlde yeni mesaj gönderir.
    """
    tg_id   = update.effective_user.id
    text    = await _build_dashboard_message(tg_id)
    keyboard = _main_keyboard()

    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboard,
            )
        except BadRequest as exc:
            # "Message is not modified" – görmezden gel
            if "not modified" not in str(exc).lower():
                logger.warning("edit_message_text hatası: %s", exc)
                # Düzenlenemiyorsa yeni mesaj at
                await update.callback_query.message.reply_text(
                    text,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboard,
                )
    else:
        msg = update.message
        if msg:
            await msg.reply_text(
                text,
                parse_mode=ParseMode.MARKDOWN,
                reply_markup=keyboard,
            )


# ════════════════════════════════════════════════════════════════
#  PUBLIC GİRİŞ NOKTASI (diğer handler'lar buraya yönlendirir)
# ════════════════════════════════════════════════════════════════

async def show_main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Herhangi bir handler'dan çağrılabilir.
    Onboarding tamamlandıktan sonra otomatik açılan ekran burası.
    """
    await _send_or_edit_dashboard(update, context)


# ════════════════════════════════════════════════════════════════
#  HENÜZ HAZIR OLMAYAN MODÜLLER İÇİN PLACEHOLDER
# ════════════════════════════════════════════════════════════════


# ════════════════════════════════════════════════════════════════
#  KOMUT & CALLBACK HANDLER FONKSİYONLARI
# ════════════════════════════════════════════════════════════════

async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/menu komutu – kayıtlı kullanıcılar için ana kapı."""
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)

    if not user or not user.get("onboarding_done"):
        await update.message.reply_text(
            "👋 Henüz kaydın tamamlanmamış. /start ile başla!"
        )
        return

    await show_main_menu(update, context)


async def cb_dashboard(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """'🔄 Yenile' ve 'menu_dashboard' callback'i."""
    await update.callback_query.answer("🔄 Dashboard güncelleniyor…")
    await show_main_menu(update, context)


# ════════════════════════════════════════════════════════════════
#  HANDLER LİSTESİ  (bot.py'da kayıt için)
# ════════════════════════════════════════════════════════════════

def get_main_menu_handlers() -> list:
    """
    bot.py'daki  app.add_handler()  döngüsüne geçirilir.
    """
    return [
        # Komutlar
        CommandHandler("menu", cmd_menu),

        # Dashboard yenile
        CallbackQueryHandler(cb_dashboard, pattern="^menu_dashboard$"),

    ]
