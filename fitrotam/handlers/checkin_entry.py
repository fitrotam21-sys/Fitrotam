"""
handlers/checkin_entry.py – Haftalık Check-In Modülü.

Akış:
  ┌─────────────────────────────────────────────────────────────┐
  │ [menu_checkin] veya Scheduler Pazar bildirimi               │
  │   → Hoş geldin mesajı + son check-in özeti (varsa)          │
  │   → CI_WEIGHT  : Kilo (kg)                                  │
  │   → CI_NECK    : Boyun çevresi (cm)                         │
  │   → CI_WAIST   : Bel çevresi (cm)                           │
  │   → CI_HIP     : Kalça çevresi (sadece kadın, erkekte atla) │
  │   → Hesapla:                                                 │
  │       • US Navy Vücut Yağ %                                  │
  │       • Yeni BMR (güncel kilo ile)                           │
  │       • Yeni TDEE → kalori/makro hedefleri                  │
  │   → DB'ye kaydet (weekly_checkins + users tablosu güncelle) │
  │   → Özet rapor + trend analizi                              │
  └─────────────────────────────────────────────────────────────┘

Trend analizi:
  Önceki check-in ile karşılaştırarak kilo değişimi, tahmini
  yağ/kas değişimi ve motivasyonel yorum üretir.

Scheduler entegrasyonu:
  send_checkin_reminder(app, telegram_id) fonksiyonu
  scheduler.py tarafından her Pazar sabahı 09:00'da çağrılır.
"""
from __future__ import annotations

import logging
from datetime import date
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
)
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
from utils.formulas import (
    calculate_bmr,
    calculate_tdee,
    calculate_daily_calories,
    calculate_macros,
    calculate_water_goal,
    calculate_body_fat_navy,
)
from utils.ui import GOAL_LABELS

logger = logging.getLogger(__name__)

# ── ConversationHandler durumları ────────────────────────────────
CI_WEIGHT = 0
CI_NECK   = 1
CI_WAIST  = 2
CI_HIP    = 3   # Yalnızca kadınlar için; erkekler bu adımı atlar

# ── context.user_data anahtarları ────────────────────────────────
_KEY_WEIGHT = "ci_weight"
_KEY_NECK   = "ci_neck"
_KEY_WAIST  = "ci_waist"


# ════════════════════════════════════════════════════════════════
#  NAVİGASYON YARDIMCISI
# ════════════════════════════════════════════════════════════════

def _home_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("⬅️ Geri",     callback_data="menu_checkin"),
        InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard"),
    ]])


def _start_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📏 Check-In'i Başlat", callback_data="ci_begin")],
        [InlineKeyboardButton("📊 Geçmiş Görüntüle",  callback_data="ci_history")],
        [InlineKeyboardButton("🏠 Ana Menü",          callback_data="menu_dashboard")],
    ])


# ════════════════════════════════════════════════════════════════
#  GİRİŞ PANELİ
# ════════════════════════════════════════════════════════════════

def _entry_panel_text(user: dict, last_checkin: dict | None) -> str:
    name = user.get("first_name", "Sporcu")
    today = date.today().strftime("%d.%m.%Y")

    # Son check-in özeti
    if last_checkin:
        last_date = last_checkin.get("checkin_date", "")
        last_w    = last_checkin.get("weight_kg")
        last_bf   = last_checkin.get("body_fat_pct")
        last_line = f"\n  📅 Son check-in: *{last_date}*"
        if last_w:
            last_line += f"  ·  ⚖️ {last_w} kg"
        if last_bf:
            last_line += f"  ·  📊 %{last_bf} yağ"
    else:
        last_line = "\n  _İlk check-in'in bu olacak!_"

    return (
        f"╔═══════════════════════════╗\n"
        f"  📅 *Haftalık Check-In*  |  {name}\n"
        f"╚═══════════════════════════╝\n\n"
        f"  📆 Bugün: *{today}*{last_line}\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Check-In nedir?\n"
        f"  ▸ Güncel kilonu ve mezura ölçülerini girer\n"
        f"  ▸ Sistem US Navy formülüyle yağ oranını hesaplar\n"
        f"  ▸ Kalori & makro hedeflerin otomatik güncellenir\n"
        f"  ▸ Haftalık ilerleme trendi görüntülenir\n\n"
        f"_Hazır olduğunda başlat:_"
    )


# ════════════════════════════════════════════════════════════════
#  ÖNCEKI CHECK-IN KARŞILAŞTIRMA YARDIMCISI
# ════════════════════════════════════════════════════════════════

def _trend_note(old_weight: float | None, new_weight: float, goal: str) -> str:
    """Kilo değişimine göre hedef uyumlu yorum üretir."""
    if not old_weight:
        return ""
    diff = round(new_weight - old_weight, 2)
    if diff == 0:
        return "\n  📊 _Kilo sabit kaldı._"

    direction = "arttı" if diff > 0 else "düştü"
    abs_diff  = abs(diff)
    sign      = "+" if diff > 0 else "-"

    base = f"\n  📊 Geçen haftaya göre *{sign}{abs_diff} kg* {direction}."

    if goal == "lose_weight":
        if diff < 0:
            commentary = " 🎯 _Harika, hedefe uygun!_"
        elif diff > 0.5:
            commentary = " ⚠️ _Kalori dengesini kontrol et._"
        else:
            commentary = " 🟠 _Yavaş ilerleme, devam et._"
    elif goal == "gain_muscle":
        if 0 < diff <= 0.5:
            commentary = " 🎯 _Lean bulk aralığında, mükemmel!_"
        elif diff > 0.5:
            commentary = " 🟠 _Hafifçe fazla surplus, izle._"
        else:
            commentary = " ⚠️ _Yeterli surplus yok olabilir._"
    elif goal == "body_recomp":
        if abs_diff <= 0.3:
            commentary = " 🎯 _Recomp aralığında, mükemmel!_"
        else:
            commentary = " 🟠 _Büyük değişim, beslenmeyi gözden geçir._"
    else:
        commentary = ""

    return base + commentary


# ════════════════════════════════════════════════════════════════
#  ÖZET RAPORU OLUŞTURUCU
# ════════════════════════════════════════════════════════════════

def _build_summary(
    user:          dict,
    new_weight:    float,
    neck_cm:       float,
    waist_cm:      float,
    hip_cm:        float | None,
    body_fat:      float | None,
    old_computed:  dict,
    new_computed:  dict,
    old_weight:    float | None,
) -> str:
    name      = user.get("first_name", "Sporcu")
    goal_lbl  = GOAL_LABELS.get(user.get("goal", ""), "")

    # Kilo değişimi
    trend = _trend_note(old_weight, new_weight, user.get("goal", ""))

    # Yağ oranı satırı
    bf_line = f"  📊 Vücut Yağ Oranı: *%{body_fat}*\n" if body_fat else ""

    # Kalori değişimi
    cal_diff  = new_computed["daily_calories"] - old_computed.get("daily_calories", new_computed["daily_calories"])
    cal_arrow = f"  (+{cal_diff})" if cal_diff > 0 else f"  ({cal_diff})" if cal_diff < 0 else ""

    return (
        f"🎉 *Check-In Tamamlandı!*\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"  👤 {name}  ·  🎯 {goal_lbl}\n"
        f"  ⚖️ Yeni Kilo: *{new_weight} kg*{trend}\n"
        f"{bf_line}"
        f"\n"
        f"🔄 *Güncellenmiş Günlük Hedefler:*\n\n"
        f"  🔥 Kalori:   *{new_computed['daily_calories']} kcal*{cal_arrow}\n"
        f"  🥩 Protein:  *{new_computed['protein_g']}g*\n"
        f"  🍞 Karbo:    *{new_computed['carbs_g']}g*\n"
        f"  🫒 Yağ:      *{new_computed['fat_g']}g*\n"
        f"  💧 Su:        *{new_computed['water_goal_ml']} ml*\n\n"
        f"  📈 BMR: {new_computed['bmr']} kcal  ·  TDEE: {new_computed['tdee']} kcal\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"_Hedeflerin dashboard'a yansıtıldı. 💪_"
    )


# ════════════════════════════════════════════════════════════════
#  CONV HANDLER ADIMLARI
# ════════════════════════════════════════════════════════════════

async def cb_open_checkin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """menu_checkin → Giriş paneli."""
    query = update.callback_query
    await query.answer()
    tg_id = update.effective_user.id

    for k in (_KEY_WEIGHT, _KEY_NECK, _KEY_WAIST): context.user_data.pop(k, None)

    user         = db.get_user(tg_id)
    last_checkin = db.get_last_checkin(tg_id)

    if not user:
        await query.answer("Profil bulunamadı.", show_alert=True)
        return ConversationHandler.END

    text = _entry_panel_text(user, last_checkin)
    try:
        await query.edit_message_text(
            text, parse_mode=ParseMode.MARKDOWN, reply_markup=_start_keyboard()
        )
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            await query.message.reply_text(
                text, parse_mode=ParseMode.MARKDOWN, reply_markup=_start_keyboard()
            )
    return ConversationHandler.END   # Buton ile başlanır


async def cb_begin_checkin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """'ci_begin' → Kilo sor."""
    query = update.callback_query
    await query.answer()
    for k in (_KEY_WEIGHT, _KEY_NECK, _KEY_WAIST): context.user_data.pop(k, None)

    await query.edit_message_text(
        "📏 *Check-In — Adım 1/4*\n\n"
        "⚖️ Güncel kilonu gir *(kg)*:\n"
        "_Örnek: 78.5_\n\n"
        "_Sabah, aç karnına ve tuvalete gittikten sonra_\n"
        "_tartılmak en tutarlı ölçümü verir._\n\n"
        "❌ İptal: /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return CI_WEIGHT


async def handle_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().replace(",", ".")
    try:
        w = float(text)
        if not (30 <= w <= 300): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli kilo gir (30–300 kg arası).")
        return CI_WEIGHT

    context.user_data[_KEY_WEIGHT] = w
    await update.message.reply_text(
        f"✅ Kilo: *{w} kg*\n\n"
        f"📏 *Adım 2/4* — Boyun çevresi *(cm)*:\n"
        f"_Adem elmasının hemen altından ölç._\n\n"
        f"_Örnek: 38.5_\n\n"
        f"❌ İptal: /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return CI_NECK


async def handle_neck(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().replace(",", ".")
    try:
        n = float(text)
        if not (20 <= n <= 60): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli boyun ölçüsü gir (20–60 cm).")
        return CI_NECK

    context.user_data[_KEY_NECK] = n
    await update.message.reply_text(
        f"✅ Boyun: *{n} cm*\n\n"
        f"📏 *Adım 3/4* — Bel çevresi *(cm)*:\n"
        f"_Göbek deliği hizasından ölç._\n\n"
        f"_Örnek: 85.0_\n\n"
        f"❌ İptal: /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return CI_WAIST


async def handle_waist(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().replace(",", ".")
    try:
        w = float(text)
        if not (40 <= w <= 180): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli bel ölçüsü gir (40–180 cm).")
        return CI_WAIST

    context.user_data[_KEY_WAIST] = w
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    gender = user.get("gender", "other") if user else "other"

    if gender == "female":
        await update.message.reply_text(
            f"✅ Bel: *{w} cm*\n\n"
            f"📏 *Adım 4/4* — Kalça çevresi *(cm)*:\n"
            f"_En geniş noktadan, yatay olarak ölç._\n\n"
            f"_Örnek: 97.0_\n\n"
            f"❌ İptal: /cancel",
            parse_mode=ParseMode.MARKDOWN,
        )
        return CI_HIP
    else:
        # Erkek → kalça ölçüsü yok, direkt hesapla
        return await _finalize_checkin(update, context, hip_cm=None)


async def handle_hip(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().replace(",", ".")
    try:
        h = float(text)
        if not (50 <= h <= 200): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli kalça ölçüsü gir (50–200 cm).")
        return CI_HIP
    return await _finalize_checkin(update, context, hip_cm=h)


# ════════════════════════════════════════════════════════════════
#  HESAPLAMA & KAYIT
# ════════════════════════════════════════════════════════════════

async def _finalize_checkin(
    update:  Update,
    context: ContextTypes.DEFAULT_TYPE,
    hip_cm:  float | None,
) -> int:
    """Tüm ölçümleri topla → hesapla → kaydet → rapor göster."""
    tg_id    = update.effective_user.id
    user     = db.get_user(tg_id)
    if not user:
        await update.message.reply_text("⚠️ Profil bulunamadı.")
        return ConversationHandler.END

    # Ölçümler
    new_weight = context.user_data.pop(_KEY_WEIGHT)
    neck_cm    = context.user_data.pop(_KEY_NECK)
    waist_cm   = context.user_data.pop(_KEY_WAIST)

    # Mevcut profil değerleri
    height_cm      = float(user.get("height_cm") or 170)
    age            = int(user.get("age") or 30)
    gender         = user.get("gender", "male")
    activity_level = user.get("activity_level", "moderate")
    goal           = user.get("goal", "maintenance")
    old_weight     = float(user.get("weight_kg") or new_weight)

    # Eski hesaplama (karşılaştırma için)
    old_computed = {
        "daily_calories": user.get("daily_calories", 2000),
        "protein_g":      user.get("protein_g", 150),
        "carbs_g":        user.get("carbs_g", 200),
        "fat_g":          user.get("fat_g", 60),
    }

    # US Navy Vücut Yağ %
    body_fat = calculate_body_fat_navy(
        gender=gender,
        height_cm=height_cm,
        waist_cm=waist_cm,
        neck_cm=neck_cm,
        hip_cm=hip_cm,
    )

    # Yeni hesaplamalar (güncel kilo ile)
    bmr          = calculate_bmr(new_weight, height_cm, age, gender)
    tdee         = calculate_tdee(bmr, activity_level)
    new_calories = calculate_daily_calories(tdee, goal)
    macros       = calculate_macros(new_weight, new_calories, goal)
    water_goal   = calculate_water_goal(new_weight, activity_level)

    new_computed = {
        "bmr":            round(bmr, 1),
        "tdee":           round(tdee, 1),
        "daily_calories": new_calories,
        "protein_g":      macros["protein_g"],
        "carbs_g":        macros["carbs_g"],
        "fat_g":          macros["fat_g"],
        "water_goal_ml":  water_goal,
    }

    # DB'ye kaydet
    try:
        db.save_weekly_checkin(
            telegram_id=tg_id,
            weight_kg=new_weight,
            neck_cm=neck_cm,
            waist_cm=waist_cm,
            hip_cm=hip_cm,
            body_fat_pct=body_fat,
            new_calories=new_calories,
            new_protein_g=macros["protein_g"],
            new_carbs_g=macros["carbs_g"],
            new_fat_g=macros["fat_g"],
        )
        # Kullanıcı profilini güncelle
        db.update_user(
            telegram_id=tg_id,
            weight_kg=new_weight,
            **{k: v for k, v in new_computed.items()},
        )
    except Exception as exc:
        logger.error("Check-in DB kayıt hatası: %s", exc)
        await update.message.reply_text(
            "⚠️ Veriler kaydedilemedi. Lütfen tekrar dene.",
            reply_markup=_home_keyboard(),
        )
        return ConversationHandler.END

    # Özet raporu göster
    summary = _build_summary(
        user=user,
        new_weight=new_weight,
        neck_cm=neck_cm,
        waist_cm=waist_cm,
        hip_cm=hip_cm,
        body_fat=body_fat,
        old_computed=old_computed,
        new_computed=new_computed,
        old_weight=old_weight,
    )
    await update.message.reply_text(
        summary,
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_home_keyboard(),
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  GEÇMİŞ GÖRÜNTÜLE
# ════════════════════════════════════════════════════════════════

async def cb_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    tg_id = update.effective_user.id

    history = db.get_checkin_history(tg_id, limit=8)

    if not history:
        await query.answer("Henüz check-in yok.", show_alert=True)
        return ConversationHandler.END

    lines = ["📊 *Check-In Geçmişi*\n"]
    for ci in reversed(history):   # Eski → yeni sıralama
        date_str = ci.get("checkin_date", "?")
        w        = ci.get("weight_kg", "?")
        bf       = ci.get("body_fat_pct")
        cal      = ci.get("new_calories", "?")
        bf_str   = f"  %{bf}" if bf else ""
        lines.append(f"  📅 {date_str}  ·  ⚖️ {w}kg{bf_str}  ·  🔥 {cal}kcal")

    text = "\n".join(lines)
    try:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_home_keyboard(),
        )
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            logger.warning("History edit hatası: %s", exc)

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  CANCEL & SCHEDULER ENTEGRASYOİ
# ════════════════════════════════════════════════════════════════

async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    for k in (_KEY_WEIGHT, _KEY_NECK, _KEY_WAIST): context.user_data.pop(k, None)
    await update.message.reply_text(
        "❌ Check-In iptal edildi.",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")
        ]]),
    )
    return ConversationHandler.END


async def send_checkin_reminder(app, telegram_id: int) -> None:
    """
    Scheduler (scheduler.py) tarafından her Pazar 09:00'da çağrılır.
    Kullanıcıya check-in hatırlatma mesajı gönderir.
    """
    try:
        user = db.get_user(telegram_id)
        if not user or not user.get("onboarding_done"):
            return
        name = user.get("first_name", "Sporcu")

        # Koç karakteri entegrasyonu
        char = user.get("coach_character") if user.get("coach_enabled") else None
        if char == "demir":
            msg = f"📅 {name}! Haftalık check-in günü. Tartıya çık, ölçü al. Hemen."
        elif char == "maya":
            msg = f"📅 Merhaba {name}! 💙 Bu hafta nasıl geçti? Haftalık check-in zamanı!"
        elif char == "bilge":
            msg = f"📅 {name}, haftalık ölçüm protokolü başlıyor. Tutarlı veri için sabah, aç karnına tartıl."
        else:
            msg = f"📅 {name}, haftalık Check-In günü! Kilonu ve ölçülerini gir, hedeflerin otomatik güncellensin."

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("📏 Check-In'i Başlat", callback_data="ci_begin"),
        ]])
        await app.bot.send_message(
            chat_id=telegram_id,
            text=msg,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboard,
        )
    except Exception as exc:
        logger.error("Check-in hatırlatıcı gönderilemedi (%d): %s", telegram_id, exc)


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_checkin_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_open_checkin, pattern="^menu_checkin$"),
            CallbackQueryHandler(cb_begin_checkin, pattern="^ci_begin$"),
            CallbackQueryHandler(cb_history,       pattern="^ci_history$"),
        ],
        states={
            CI_WEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_weight)],
            CI_NECK:   [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_neck)],
            CI_WAIST:  [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_waist)],
            CI_HIP:    [MessageHandler(filters.TEXT & ~filters.COMMAND, handle_hip)],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel),
            CallbackQueryHandler(
                lambda u, c: ConversationHandler.END,
                pattern="^menu_dashboard$",
            ),
        ],
        allow_reentry=True,
        per_message=False,
        name="checkin_conversation",
    )
