"""
handlers/food_entry.py – Besin Girişi modülü.

Kullanıcı akışı:
  1. "🍽 Besin Ekle" butonuna basar  → öğün tipi seçer (kahvaltı/öğle/akşam/ara)
  2. Yemeğini doğal dilde yazar      → Gemini analiz eder
  3. Onay ekranı gösterilir          → "✅ Kaydet" veya "✏️ Düzelt"
  4. Kaydedilirse DB'ye işlenir      → şık onay mesajı + Ana Menü butonu

Hata yönetimi:
  - Gemini başarısız → kullanıcıya nazik hata + tekrar girme şansı
  - Çok kısa metin (<3 karakter) → uyarı
  - DB yazma hatası → log + kullanıcıya bilgi
"""
from __future__ import annotations

import logging
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
from telegram.constants import ParseMode
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CallbackQueryHandler,
    MessageHandler,
    CommandHandler,
    filters,
)

from database import db
from services.gemini_food import analyze_food, FoodResult, GeminiFoodError

logger = logging.getLogger(__name__)

# ── Durum sabitleri ──────────────────────────────────────────────
FE_MEAL_TYPE, FE_TEXT_INPUT, FE_CONFIRM = range(3)

# ── Context user_data anahtarları ───────────────────────────────
_KEY_MEAL   = "fe_meal_type"
_KEY_TEXT   = "fe_text"
_KEY_RESULT = "fe_result"      # FoodResult nesnesi

# ── Öğün tipi etiketleri ────────────────────────────────────────
MEAL_LABELS = {
    "breakfast": "🌅 Kahvaltı",
    "lunch":     "☀️ Öğle",
    "dinner":    "🌙 Akşam",
    "snack":     "🍎 Ara Öğün",
}


# ════════════════════════════════════════════════════════════════
#  YARDIMCILAR
# ════════════════════════════════════════════════════════════════

def _back_to_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")
    ]])


def _confirm_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ Kaydet",     callback_data="fe_save"),
        InlineKeyboardButton("✏️ Düzelt",     callback_data="fe_redo"),
        InlineKeyboardButton("❌ İptal",      callback_data="fe_cancel"),
    ]])


def _meal_type_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🌅 Kahvaltı",  callback_data="fe_meal_breakfast"),
            InlineKeyboardButton("☀️ Öğle",       callback_data="fe_meal_lunch"),
        ],
        [
            InlineKeyboardButton("🌙 Akşam",      callback_data="fe_meal_dinner"),
            InlineKeyboardButton("🍎 Ara Öğün",   callback_data="fe_meal_snack"),
        ],
        [
            InlineKeyboardButton("⬅️ Geri",       callback_data="menu_dashboard"),
        ],
    ])


def _format_confirm_message(result: FoodResult, meal_label: str) -> str:
    """Onay ekranı mesajı – kullanıcı kaydetmeden önce görür."""
    return (
        f"🔍 *Gemini Analiz Sonucu*\n\n"
        f"📋 *Öğün:* {meal_label}\n"
        f"🍽 *Girdiğin:* _{result.description}_\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔥 *Kalori:*    `{result.kalori}` kcal\n"
        f"🥩 *Protein:*   `{result.protein:.1f}` g\n"
        f"🍞 *Karbo:*     `{result.karbo:.1f}` g\n"
        f"🫒 *Yağ:*       `{result.yag:.1f}` g\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Bu değerleri günlüğüne kaydetmemi ister misin?"
    )


def _format_success_message(result: FoodResult, meal_label: str, daily_cal: int, daily_cal_tgt: int) -> str:
    """Kayıt başarılı sonrası gösterilen şık onay mesajı."""
    remaining = max(0, daily_cal_tgt - daily_cal)
    pct = min(100, round(daily_cal / daily_cal_tgt * 100)) if daily_cal_tgt > 0 else 0

    # Kalan kaloriye göre dinamik not
    if pct >= 100:
        calorie_note = "🏆 Günlük kalori hedefini tamamladın!"
    elif pct >= 80:
        calorie_note = f"💪 Hedefe çok yakınsın! Kalan: *{remaining} kcal*"
    elif pct >= 50:
        calorie_note = f"🟠 İyi gidiyorsun. Kalan: *{remaining} kcal*"
    else:
        calorie_note = f"📊 Devam et. Kalan: *{remaining} kcal*"

    return (
        f"✅ *Afiyet olsun!* 🍳\n\n"
        f"Günlüğüne şunları işledim:\n"
        f"  🔥 *{result.kalori} kalori*\n"
        f"  🥩 *{result.protein:.0f}g protein*\n"
        f"  🍞 {result.karbo:.0f}g karbo  ·  🫒 {result.yag:.0f}g yağ\n\n"
        f"📅 *{meal_label}* olarak kaydedildi.\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 *Günlük toplam:* {daily_cal} / {daily_cal_tgt} kcal  ({pct}%)\n"
        f"{calorie_note}"
    )


# ════════════════════════════════════════════════════════════════
#  ADIM 0 – GİRİŞ NOKTASI (menü butonu tetikler)
# ════════════════════════════════════════════════════════════════

async def cb_start_food_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """'🍽 Besin Ekle' butonuna basıldığında öğün tipi seçtir."""
    query = update.callback_query
    await query.answer()

    # Önceki oturum verilerini temizle
    for key in (_KEY_MEAL, _KEY_TEXT, _KEY_RESULT):
        context.user_data.pop(key, None)

    text = (
        "🍽 *Besin Girişi*\n\n"
        "Hangi öğün için kayıt yapacaksın?"
    )
    try:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_meal_type_keyboard(),
        )
    except Exception:
        await query.message.reply_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_meal_type_keyboard(),
        )
    return FE_MEAL_TYPE


# ════════════════════════════════════════════════════════════════
#  ADIM 1 – ÖĞÜN TİPİ SEÇİLDİ
# ════════════════════════════════════════════════════════════════

async def cb_meal_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Öğün tipi callback'i işler, besin metni beklemeye geçer."""
    query = update.callback_query
    await query.answer()

    meal_map = {
        "fe_meal_breakfast": "breakfast",
        "fe_meal_lunch":     "lunch",
        "fe_meal_dinner":    "dinner",
        "fe_meal_snack":     "snack",
    }
    meal_type  = meal_map.get(query.data, "snack")
    meal_label = MEAL_LABELS[meal_type]
    context.user_data[_KEY_MEAL] = meal_type

    text = (
        f"✍️ *{meal_label}* için ne yedin?\n\n"
        f"Miktarlarla birlikte yaz, gerisi bende:\n\n"
        f"_Örnek: \"3 yumurtalı omlet, 50g süzme peynir ve 2 dilim tam buğday ekmeği\"_\n\n"
        f"❌ İptal için /cancel"
    )
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)
    return FE_TEXT_INPUT


# ════════════════════════════════════════════════════════════════
#  ADIM 2 – KULLANICI METNİ GELDİ → GEMİNİ ANALİZ
# ════════════════════════════════════════════════════════════════

async def handle_food_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Kullanıcının yazdığı metni Gemini'ye gönderir.
    Analiz sırasında "typing..." göstergesi yayınlar.
    """
    text = update.message.text.strip()

    # Çok kısa giriş kontrolü
    if len(text) < 3:
        await update.message.reply_text(
            "⚠️ Lütfen yediğin yemeği biraz daha açıkla. En az 3 karakter gerekiyor."
        )
        return FE_TEXT_INPUT

    context.user_data[_KEY_TEXT] = text

    # Kullanıcıya "analiz ediliyor" sinyali
    thinking_msg = await update.message.reply_text(
        "🤖 *Gemini analiz ediyor…*\n_Besin değerleri hesaplanıyor, lütfen bekle._",
        parse_mode=ParseMode.MARKDOWN,
    )

    meal_type  = context.user_data.get(_KEY_MEAL, "snack")
    meal_label = MEAL_LABELS[meal_type]

    try:
        result: FoodResult = await analyze_food(text)
        context.user_data[_KEY_RESULT] = result

        confirm_text = _format_confirm_message(result, meal_label)

        # "analiz ediliyor" mesajını onay ekranıyla değiştir
        await thinking_msg.edit_text(
            confirm_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_confirm_keyboard(),
        )
        return FE_CONFIRM

    except GeminiFoodError as exc:
        logger.warning("Gemini food analiz hatası: %s", exc)
        await thinking_msg.edit_text(
            "😔 *Üzgünüm, besin değerlerini hesaplayamadım.*\n\n"
            "Lütfen biraz daha açıklayıcı yazar mısın?\n"
            "_Örnek: \"2 dilim tam buğday ekmeği, 1 yumurta haşlanmış\"_\n\n"
            "Tekrar denemek için yaz, iptal için /cancel",
            parse_mode=ParseMode.MARKDOWN,
        )
        return FE_TEXT_INPUT

    except Exception as exc:
        logger.error("Beklenmedik hata (food_entry): %s", exc)
        await thinking_msg.edit_text(
            "⚠️ Beklenmedik bir hata oluştu. Lütfen tekrar dene veya /cancel ile çık.",
            parse_mode=ParseMode.MARKDOWN,
        )
        return FE_TEXT_INPUT


# ════════════════════════════════════════════════════════════════
#  ADIM 3 – ONAY / DÜZELT / İPTAL
# ════════════════════════════════════════════════════════════════

async def cb_confirm_save(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Kullanıcı '✅ Kaydet' dedi → DB'ye yaz, başarı mesajı göster."""
    query = update.callback_query
    await query.answer("💾 Kaydediliyor…")

    tg_id      = update.effective_user.id
    result: FoodResult = context.user_data.get(_KEY_RESULT)
    meal_type  = context.user_data.get(_KEY_MEAL, "snack")
    meal_label = MEAL_LABELS[meal_type]

    if not result:
        await query.edit_message_text(
            "⚠️ Kayıt verisi bulunamadı. Lütfen tekrar dene.",
            reply_markup=_back_to_menu_keyboard(),
        )
        return ConversationHandler.END

    try:
        # Besin girişini ve günlük toplamları DB'ye yaz
        db.add_food_entry(
            telegram_id=tg_id,
            meal_type=meal_type,
            **result.to_db_dict(),
        )

        # Güncel günlük toplamı çek (başarı mesajında göstermek için)
        log  = db.get_or_create_daily_log(tg_id)
        user = db.get_user(tg_id)
        daily_cal     = int(log.get("calories", 0) or 0)
        daily_cal_tgt = int(user.get("daily_calories", 2000) or 2000) if user else 2000

        success_text = _format_success_message(result, meal_label, daily_cal, daily_cal_tgt)

        await query.edit_message_text(
            success_text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_back_to_menu_keyboard(),
        )

    except Exception as exc:
        logger.error("DB kayıt hatası: %s", exc)
        await query.edit_message_text(
            "⚠️ Veritabanına kaydedilemedi. Lütfen tekrar dene.",
            reply_markup=_back_to_menu_keyboard(),
        )

    # Oturum verilerini temizle
    for key in (_KEY_MEAL, _KEY_TEXT, _KEY_RESULT):
        context.user_data.pop(key, None)

    return ConversationHandler.END


async def cb_confirm_redo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Kullanıcı '✏️ Düzelt' dedi → metin girişine geri dön."""
    query = update.callback_query
    await query.answer()

    meal_type  = context.user_data.get(_KEY_MEAL, "snack")
    meal_label = MEAL_LABELS[meal_type]

    await query.edit_message_text(
        f"✍️ *{meal_label}* – tekrar yaz:\n\n"
        f"_Önceki giriş: \"{context.user_data.get(_KEY_TEXT, '')[:80]}\"_\n\n"
        f"Daha açıklayıcı bir ifadeyle tekrar dene:",
        parse_mode=ParseMode.MARKDOWN,
    )
    return FE_TEXT_INPUT


async def cb_confirm_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Kullanıcı '❌ İptal' dedi → konuşmayı kapat."""
    query = update.callback_query
    await query.answer("İptal edildi.")

    for key in (_KEY_MEAL, _KEY_TEXT, _KEY_RESULT):
        context.user_data.pop(key, None)

    await query.edit_message_text(
        "❌ Besin girişi iptal edildi.",
        reply_markup=_back_to_menu_keyboard(),
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  /cancel KOMUTU
# ════════════════════════════════════════════════════════════════

async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    for key in (_KEY_MEAL, _KEY_TEXT, _KEY_RESULT):
        context.user_data.pop(key, None)

    await update.message.reply_text(
        "❌ Besin girişi iptal edildi.",
        reply_markup=_back_to_menu_keyboard(),
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_food_entry_handler() -> ConversationHandler:
    """
    bot.py'da  app.add_handler(get_food_entry_handler())  olarak kayıt edilir.
    Öncelik sırası önemli: onboarding handler'ından SONRA eklenmeli.
    """
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_start_food_entry, pattern="^menu_food$"),
        ],
        states={
            FE_MEAL_TYPE: [
                CallbackQueryHandler(cb_meal_type,    pattern="^fe_meal_"),
                CallbackQueryHandler(lambda u, c: ConversationHandler.END,
                                     pattern="^menu_dashboard$"),
            ],
            FE_TEXT_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_food_text),
                CommandHandler("cancel", cmd_cancel),
            ],
            FE_CONFIRM: [
                CallbackQueryHandler(cb_confirm_save,   pattern="^fe_save$"),
                CallbackQueryHandler(cb_confirm_redo,   pattern="^fe_redo$"),
                CallbackQueryHandler(cb_confirm_cancel, pattern="^fe_cancel$"),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel),
            # Ana menüye dönüş her zaman konuşmayı kapatır
            CallbackQueryHandler(
                lambda u, c: ConversationHandler.END,
                pattern="^menu_dashboard$",
            ),
        ],
        allow_reentry=True,
        # Conversation state'ini her seferinde temiz başlat
        per_message=False,
    )
