"""
handlers/onboarding.py – Kullanıcı kayıt / profil oluşturma akışı.

Adımlar:
  1. Hoş geldin + isim onayı
  2. Cinsiyet
  3. Yaş
  4. Boy (cm)
  5. Kilo (kg)
  6. Aktivite seviyesi
  7. Hedef
  → Profil hesaplanır, kaydedilir ve dashboard açılır.
"""
from __future__ import annotations

import logging
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    ReplyKeyboardRemove,
)
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
)

from database import db
from utils.formulas import compute_full_profile
from utils.ui import onboarding_header, GOAL_LABELS, ACTIVITY_LABELS

logger = logging.getLogger(__name__)

# ── Durum sabitleri ──────────────────────────────────────────────
(
    OB_GENDER,
    OB_AGE,
    OB_HEIGHT,
    OB_WEIGHT,
    OB_ACTIVITY,
    OB_GOAL,
    OB_CITY,
    OB_SLEEP,
) = range(8)


# ════════════════════════════════════════════════════════════════
#  YARDIMCI FONKSİYONLAR
# ════════════════════════════════════════════════════════════════

def _inline(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    """Kolay InlineKeyboard oluşturucu. rows = [[("label","data"), ...]]"""
    keyboard = [
        [InlineKeyboardButton(label, callback_data=data) for label, data in row]
        for row in rows
    ]
    return InlineKeyboardMarkup(keyboard)


# ════════════════════════════════════════════════════════════════
#  ADIM 0 – /start  (giriş noktası)
# ════════════════════════════════════════════════════════════════

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Kullanıcı /start attığında:
    - Kayıtlı ve onboarding tamamsa → dashboard'a yönlendir.
    - Kayıtlı ama onboarding eksikse → kaldığı adımdan devam.
    - Yeni kullanıcıysa → profil akışını başlat.
    """
    tg_user = update.effective_user
    user = db.get_user(tg_user.id)

    if user is None:
        # Yeni kullanıcı oluştur
        db.create_user(
            telegram_id=tg_user.id,
            username=tg_user.username or "",
            first_name=tg_user.first_name or "Sporcu",
        )

    if user and user.get("onboarding_done"):
        # Kayıtlı kullanıcı → Ana menüye yönlendir
        from handlers.main_menu import show_main_menu
        await show_main_menu(update, context)
        return ConversationHandler.END

    # Onboarding başlasın
    text = (
        f"🏋️ *FitRotam'a Hoş Geldin!*\n"
        f"_Hedefin. Planın. Rotan._\n\n"
        f"Sana özel bir fitness planı oluşturmak için birkaç kısa soru soracağım.\n"
        f"*Sadece 2 dakika sürecek!* ⚡\n\n"
        f"{onboarding_header(1)}"
    )
    keyboard = _inline([
        [("Erkek 👨", "gender_male"), ("Kadın 👩", "gender_female")],
        [("Belirtmek İstemiyorum", "gender_other")],
    ])
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)
    return OB_GENDER


# ════════════════════════════════════════════════════════════════
#  ADIM 1 – CİNSİYET
# ════════════════════════════════════════════════════════════════

async def step_gender(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    gender_map = {"gender_male": "male", "gender_female": "female", "gender_other": "other"}
    gender = gender_map.get(query.data, "other")
    context.user_data["gender"] = gender

    text = (
        f"{onboarding_header(2)}\n\n"
        f"📅 Yaşın kaç? *(Sayı gir, örn: 25)*"
    )
    await query.edit_message_text(text, parse_mode="Markdown")
    return OB_AGE


# ════════════════════════════════════════════════════════════════
#  ADIM 2 – YAŞ
# ════════════════════════════════════════════════════════════════

async def step_age(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    try:
        age = int(text)
        if not (10 <= age <= 100):
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "⚠️ Lütfen geçerli bir yaş gir (10-100 arası)."
        )
        return OB_AGE

    context.user_data["age"] = age

    reply = (
        f"{onboarding_header(3)}\n\n"
        f"📏 Boyun kaç santimetre? *(örn: 178)*"
    )
    await update.message.reply_text(reply, parse_mode="Markdown")
    return OB_HEIGHT


# ════════════════════════════════════════════════════════════════
#  ADIM 3 – BOY
# ════════════════════════════════════════════════════════════════

async def step_height(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    try:
        height = float(text.replace(",", "."))
        if not (100 <= height <= 250):
            raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Lütfen geçerli bir boy gir (örn: 175).")
        return OB_HEIGHT

    context.user_data["height_cm"] = height

    reply = (
        f"{onboarding_header(4)}\n\n"
        f"⚖️ Kilonu gir (kg): *(örn: 75.5)*"
    )
    await update.message.reply_text(reply, parse_mode="Markdown")
    return OB_WEIGHT


# ════════════════════════════════════════════════════════════════
#  ADIM 4 – KİLO
# ════════════════════════════════════════════════════════════════

async def step_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    try:
        weight = float(text.replace(",", "."))
        if not (30 <= weight <= 300):
            raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Lütfen geçerli bir kilo gir (örn: 75).")
        return OB_WEIGHT

    context.user_data["weight_kg"] = weight

    text = (
        f"{onboarding_header(5)}\n\n"
        f"🏃 *Aktivite Seviyeni Seç:*\n\n"
        f"Bu, günlük kalori hesabının temelidir."
    )
    keyboard = _inline([
        [("🛋 Hareketsiz", "act_sedentary")],
        [("🚶 Hafif Aktif (haftada 1-3 gün)", "act_light")],
        [("🏃 Orta Aktif (haftada 3-5 gün)", "act_moderate")],
        [("💦 Çok Aktif (haftada 6-7 gün)", "act_active")],
        [("⚡ Aşırı Aktif (günde 2 antrenman)", "act_very_active")],
    ])
    await update.message.reply_text(text, parse_mode="Markdown", reply_markup=keyboard)
    return OB_ACTIVITY


# ════════════════════════════════════════════════════════════════
#  ADIM 5 – AKTİVİTE
# ════════════════════════════════════════════════════════════════

async def step_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    act_map = {
        "act_sedentary":   "sedentary",
        "act_light":       "light",
        "act_moderate":    "moderate",
        "act_active":      "active",
        "act_very_active": "very_active",
    }
    context.user_data["activity_level"] = act_map.get(query.data, "moderate")

    text = (
        f"{onboarding_header(6)}\n\n"
        f"🎯 *Hedefin Ne?*"
    )
    keyboard = _inline([
        [("🔥 Yağ Yakımı", "goal_lose_weight")],
        [("💪 Kas Kazanımı", "goal_gain_muscle")],
        [("⚖️ Body Recomp (aynı anda kas+yağ yakımı)", "goal_body_recomp")],
        [("🎯 Form Koruma", "goal_maintenance")],
        [("🌿 Genel Sağlık", "goal_improve_health")],
    ])
    await query.edit_message_text(text, parse_mode="Markdown", reply_markup=keyboard)
    return OB_GOAL


# ════════════════════════════════════════════════════════════════
#  ADIM 6 – HEDEF
# ════════════════════════════════════════════════════════════════

async def step_goal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    goal_map = {
        "goal_lose_weight":    "lose_weight",
        "goal_gain_muscle":    "gain_muscle",
        "goal_body_recomp":    "body_recomp",
        "goal_maintenance":    "maintenance",
        "goal_improve_health": "improve_health",
    }
    context.user_data["goal"] = goal_map.get(query.data, "maintenance")

    text = (
        f"{onboarding_header(7, total=8)}\n\n"
        f"🌤 *Şehrini Gir:*\n"
        f"_(Hava durumu takibi için kullanılacak, örn: İstanbul)_"
    )
    await query.edit_message_text(text, parse_mode="Markdown")
    return OB_CITY


# ════════════════════════════════════════════════════════════════
#  ADIM 7 – ŞEHİR
# ════════════════════════════════════════════════════════════════

async def step_city(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    city = update.message.text.strip()
    context.user_data["city"] = city

    text = (
        f"{onboarding_header(8, total=8)}\n\n"
        f"😴 *Uyku Saatlerini Gir*\n\n"
        f"Hatırlatıcılar uyku saatlerinde *otomatik sessize alınacak* (Akıllı Kilit 🔒)\n\n"
        f"*Kaçta yatıyorsun?* (örn: 23 veya 22:30)\n"
        f"_İptal için /skip_"
    )
    await update.message.reply_text(text, parse_mode="Markdown")
    return OB_SLEEP


# ════════════════════════════════════════════════════════════════
#  ADIM 8 – UYKU SAATLERİ + PROFİL KAYIT
# ════════════════════════════════════════════════════════════════

def _parse_hour_input(text: str) -> str | None:
    """
    "23", "23:00", "23:30" → "23:00"
    Geçersizse None döner.
    """
    text = text.strip().replace(".", ":")
    parts = text.split(":")
    try:
        h = int(parts[0])
        m = int(parts[1]) if len(parts) > 1 else 0
        if 0 <= h <= 23 and 0 <= m <= 59:
            return f"{h:02d}:{m:02d}"
    except (ValueError, IndexError):
        pass
    return None


async def step_sleep(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    İki aşamalı uyku saati girişi:
      - İlk metin → yatış saati (sleep_start)
      - sleep_start context'te varsa → kalkış saati (sleep_end) + profil kayıt
    """
    ud   = context.user_data
    text = update.message.text.strip()

    # /skip komutu
    if text.lower() in ("/skip", "skip", "atla"):
        return await _finalize_profile(update, context, sleep_start=None, sleep_end=None)

    parsed = _parse_hour_input(text)
    if not parsed:
        await update.message.reply_text(
            "⚠️ Geçersiz saat formatı. Lütfen saat gir (örn: 23 veya 22:30)."
        )
        return OB_SLEEP

    if "sleep_start" not in ud:
        # Yatış saati alındı → kalkış saatini sor
        ud["sleep_start"] = parsed
        await update.message.reply_text(
            f"⏰ Yatış: *{parsed}* ✓\n\n"
            f"*Kaçta kalkıyorsun?* (örn: 7 veya 07:00)",
            parse_mode="Markdown",
        )
        return OB_SLEEP
    else:
        # Kalkış saati alındı → profili kaydet
        sleep_start = ud.pop("sleep_start")
        sleep_end   = parsed
        return await _finalize_profile(update, context, sleep_start, sleep_end)


async def _finalize_profile(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    sleep_start: str | None,
    sleep_end:   str | None,
) -> int:
    """Tüm onboarding verilerini hesaplar ve DB'ye kaydeder."""
    ud = context.user_data

    computed = compute_full_profile(
        weight_kg=ud["weight_kg"],
        height_cm=ud["height_cm"],
        age=ud["age"],
        gender=ud["gender"],
        activity_level=ud["activity_level"],
        goal=ud["goal"],
    )

    db.update_user(
        telegram_id=update.effective_user.id,
        age=ud["age"],
        gender=ud["gender"],
        height_cm=ud["height_cm"],
        weight_kg=ud["weight_kg"],
        activity_level=ud["activity_level"],
        goal=ud["goal"],
        city=ud.get("city", ""),
        sleep_start=sleep_start,
        sleep_end=sleep_end,
        onboarding_done=True,
        **computed,
    )

    goal_label = GOAL_LABELS.get(ud["goal"], ud["goal"])
    act_label  = ACTIVITY_LABELS.get(ud["activity_level"], ud["activity_level"])

    sleep_line = ""
    if sleep_start and sleep_end:
        sleep_line = f"😴 DND Kilidi: *{sleep_start} – {sleep_end}* ✓\n"

    summary = (
        f"🎉 *Profil Oluşturuldu!*\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📊 *Senin Günlük Hedeflerin:*\n\n"
        f"🔥 Kalori:    *{computed['daily_calories']} kcal*\n"
        f"🥩 Protein:  *{computed['protein_g']}g*\n"
        f"🍞 Karbo:    *{computed['carbs_g']}g*\n"
        f"🫒 Yağ:      *{computed['fat_g']}g*\n"
        f"💧 Su:        *{computed['water_goal_ml']} ml*\n\n"
        f"📈 BMR: {computed['bmr']} kcal  |  TDEE: {computed['tdee']} kcal\n\n"
        f"🎯 Hedef: *{goal_label}*\n"
        f"🏃 Aktivite: {act_label}\n"
        f"{sleep_line}"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"Hazır! Aşağıdaki menüden başlayabilirsin 👇"
    )
    await update.message.reply_text(summary, parse_mode="Markdown")

    from handlers.main_menu import show_main_menu
    await show_main_menu(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  CANCEL
# ════════════════════════════════════════════════════════════════

async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "⛔ Kayıt iptal edildi. Tekrar başlamak için /start yaz.",
        reply_markup=ReplyKeyboardRemove(),
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  ConversationHandler TANIMI
# ════════════════════════════════════════════════════════════════

def get_onboarding_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[CommandHandler("start", cmd_start)],
        states={
            OB_GENDER:   [CallbackQueryHandler(step_gender,   pattern="^gender_")],
            OB_AGE:      [MessageHandler(filters.TEXT & ~filters.COMMAND, step_age)],
            OB_HEIGHT:   [MessageHandler(filters.TEXT & ~filters.COMMAND, step_height)],
            OB_WEIGHT:   [MessageHandler(filters.TEXT & ~filters.COMMAND, step_weight)],
            OB_ACTIVITY: [CallbackQueryHandler(step_activity, pattern="^act_")],
            OB_GOAL:     [CallbackQueryHandler(step_goal,     pattern="^goal_")],
            OB_CITY:     [MessageHandler(filters.TEXT & ~filters.COMMAND, step_city)],
            OB_SLEEP:    [MessageHandler(filters.TEXT & ~filters.COMMAND, step_sleep)],
        },
        fallbacks=[CommandHandler("cancel", cmd_cancel)],
        allow_reentry=True,
    )
