"""
handlers/profile_menu.py – Profil Görüntüleme & Güncelleme Paneli.

Ana panel (tek mesaj):
  ╔══════════════════════════╗
    ⚙️ Profilim  |  Ahmet
  ╚══════════════════════════╝
  👤 Ad           : Ahmet
  🚻 Cinsiyet     : Erkek
  📅 Yaş          : 27
  📏 Boy          : 178 cm
  ⚖️ Kilo         : 78.5 kg
  🎯 Hedef        : Yağ Yakımı 🔥
  🏃 Aktivite     : Orta Aktif 🏃
  📍 Şehir        : İstanbul
  ──────────────────────────
  📊 Hesaplanan Değerler:
  🔥 Kalori  : 2100 kcal
  🥩 Protein : 165g
  🍞 Karbo   : 210g
  🫒 Yağ     : 58g
  💧 Su      : 2.80 L/gün

  [🎯 Hedef Değiştir]  [🏃 Aktivite Değiştir]
  [📏 Boy/Kilo Güncelle]  [📍 Şehir Güncelle]
  [🏠 Ana Menü]

Her güncelleme sonrası:
  → formulas.compute_full_profile() ile makrolar yeniden hesaplanır
  → users tablosu güncellenir
  → Panel yenilenir

Callback namespace:  pf_* (profile)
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
from utils.formulas import compute_full_profile
from utils.ui import GOAL_LABELS, ACTIVITY_LABELS, GENDER_LABELS, format_water

logger = logging.getLogger(__name__)

# ── ConversationHandler durumları ────────────────────────────────
PF_AWAIT_GOAL     = 0
PF_AWAIT_ACTIVITY = 1
PF_AWAIT_HEIGHT   = 2
PF_AWAIT_WEIGHT   = 3   # Boy/kilo güncelleme — iki adım
PF_AWAIT_CITY     = 4
PF_AWAIT_AGE      = 5

# ── context anahtarı ─────────────────────────────────────────────
_KEY_HEIGHT = "pf_height"


# ════════════════════════════════════════════════════════════════
#  PANEL METNİ & KLAVYESİ
# ════════════════════════════════════════════════════════════════

def _profile_text(user: dict) -> str:
    name      = user.get("first_name", "Sporcu")
    gender    = GENDER_LABELS.get(user.get("gender", ""), "—")
    age       = user.get("age", "—")
    height    = user.get("height_cm", "—")
    weight    = user.get("weight_kg", "—")
    goal      = GOAL_LABELS.get(user.get("goal", ""), "—")
    activity  = ACTIVITY_LABELS.get(user.get("activity_level", ""), "—")
    city      = user.get("city", "—")
    coach_on  = user.get("coach_enabled", False)
    coach_nm  = user.get("coach_name", "—") if coach_on else "Pasif"

    cal    = user.get("daily_calories", "—")
    prot   = user.get("protein_g", "—")
    carbs  = user.get("carbs_g", "—")
    fat    = user.get("fat_g", "—")
    water  = user.get("water_goal_ml")
    w_str  = format_water(int(water)) + "/gün" if water else "—"
    bmr    = user.get("bmr", "—")
    tdee   = user.get("tdee", "—")

    return (
        f"╔═══════════════════════════╗\n"
        f"  ⚙️ *Profilim*  |  {name}\n"
        f"╚═══════════════════════════╝\n\n"

        f"  👤 Ad             : *{name}*\n"
        f"  🚻 Cinsiyet       : {gender}\n"
        f"  📅 Yaş            : {age}\n"
        f"  📏 Boy            : {height} cm\n"
        f"  ⚖️ Kilo           : {weight} kg\n"
        f"  🎯 Hedef          : {goal}\n"
        f"  🏃 Aktivite       : {activity}\n"
        f"  📍 Şehir          : {city}\n"
        f"  🤖 AI Koç         : {coach_nm}\n\n"

        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"  📊 *Günlük Hedefler (Hesaplanan)*\n\n"
        f"  🔥 Kalori  : *{cal} kcal*\n"
        f"  🥩 Protein : *{prot}g*\n"
        f"  🍞 Karbo   : *{carbs}g*\n"
        f"  🫒 Yağ     : *{fat}g*\n"
        f"  💧 Su      : *{w_str}*\n"
        f"  📈 BMR: {bmr} kcal  ·  TDEE: {tdee} kcal\n\n"

        f"──────────────────────────\n"
        f"_Güncellemek istediğin alanı seç:_"
    )


def _profile_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 Hedef Değiştir",         callback_data="pf_goal")],
        [InlineKeyboardButton("🏃 Aktivite Değiştir",      callback_data="pf_activity")],
        [InlineKeyboardButton("📏 Boy / Kilo Güncelle",    callback_data="pf_height_start")],
        [InlineKeyboardButton("📅 Yaş Güncelle",           callback_data="pf_age")],
        [InlineKeyboardButton("📍 Şehir Güncelle",         callback_data="pf_city")],
        [InlineKeyboardButton("🏠 Ana Menü",               callback_data="menu_dashboard")],
    ])


def _inline_goals() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(lbl, callback_data=f"pf_set_goal_{key}")]
            for key, lbl in GOAL_LABELS.items()]
    rows.append([InlineKeyboardButton("❌ İptal", callback_data="pf_open")])
    return InlineKeyboardMarkup(rows)


def _inline_activities() -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(lbl, callback_data=f"pf_set_act_{key}")]
            for key, lbl in ACTIVITY_LABELS.items()]
    rows.append([InlineKeyboardButton("❌ İptal", callback_data="pf_open")])
    return InlineKeyboardMarkup(rows)


# ════════════════════════════════════════════════════════════════
#  YARDIMCILAR
# ════════════════════════════════════════════════════════════════

def _recalc_and_save(telegram_id: int, **extra_fields) -> None:
    """
    Güncel profil + verilen alanlar ile makroları yeniden hesaplar
    ve users tablosunu günceller.
    extra_fields: güncellenen alan(lar) (örn. weight_kg=79.0)
    """
    user = db.get_user(telegram_id)
    if not user:
        return

    # Geçici birleştirme (henüz kaydedilmemiş yeni değerler dahil)
    merged = {**user, **extra_fields}

    weight    = float(merged.get("weight_kg")    or 70)
    height    = float(merged.get("height_cm")    or 170)
    age       = int(merged.get("age")            or 30)
    gender    = merged.get("gender", "male")
    activity  = merged.get("activity_level", "moderate")
    goal      = merged.get("goal", "maintenance")

    computed = compute_full_profile(weight, height, age, gender, activity, goal)
    db.update_user(telegram_id, **extra_fields, **computed)


async def _show_panel(update: Update, context: ContextTypes.DEFAULT_TYPE, toast: str = "") -> None:
    query = update.callback_query
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    if not user:
        return
    text = _profile_text(user)
    kb   = _profile_keyboard()

    if query:
        if toast: await query.answer(toast)
        else:     await query.answer()
        try:
            await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                await query.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)
    elif update.message:
        await update.message.reply_text(text, parse_mode=ParseMode.MARKDOWN, reply_markup=kb)


# ════════════════════════════════════════════════════════════════
#  AÇILIŞ
# ════════════════════════════════════════════════════════════════

async def cb_open(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY_HEIGHT, None)
    await update.callback_query.answer()
    await _show_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HEDEF GÜNCELLE
# ════════════════════════════════════════════════════════════════

async def cb_goal_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "🎯 *Hedef Değiştir*\n\nYeni hedefini seç:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_inline_goals(),
    )
    return PF_AWAIT_GOAL


async def cb_set_goal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query  = update.callback_query
    await query.answer()
    new_goal = query.data[len("pf_set_goal_"):]
    tg_id   = update.effective_user.id
    _recalc_and_save(tg_id, goal=new_goal)
    label = GOAL_LABELS.get(new_goal, new_goal)
    await _show_panel(update, context, toast=f"✅ Hedef: {label}")
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  AKTİVİTE GÜNCELLE
# ════════════════════════════════════════════════════════════════

async def cb_activity_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "🏃 *Aktivite Seviyesi Değiştir*\n\nYeni aktiviteni seç:",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_inline_activities(),
    )
    return PF_AWAIT_ACTIVITY


async def cb_set_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query    = update.callback_query
    await query.answer()
    new_act  = query.data[len("pf_set_act_"):]
    tg_id    = update.effective_user.id
    _recalc_and_save(tg_id, activity_level=new_act)
    label = ACTIVITY_LABELS.get(new_act, new_act)
    await _show_panel(update, context, toast=f"✅ Aktivite: {label}")
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  BOY / KİLO GÜNCELLE (2 adım)
# ════════════════════════════════════════════════════════════════

async def cb_height_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data.pop(_KEY_HEIGHT, None)
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    cur_h = user.get("height_cm", "?") if user else "?"
    await query.edit_message_text(
        f"📏 *Boy / Kilo Güncelle*\n\n"
        f"Mevcut boy: *{cur_h} cm*\n\n"
        f"Yeni boyunu gir _(cm)_:\n"
        f"_Değişmediyse mevcut değeri yaz, örn: {cur_h}_\n\n"
        f"❌ /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return PF_AWAIT_HEIGHT


async def handle_height(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().replace(",", ".")
    try:
        h = float(text)
        if not (100 <= h <= 250): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli bir boy gir (100–250 cm).")
        return PF_AWAIT_HEIGHT
    context.user_data[_KEY_HEIGHT] = h
    tg_id  = update.effective_user.id
    user   = db.get_user(tg_id)
    cur_w  = user.get("weight_kg", "?") if user else "?"
    await update.message.reply_text(
        f"✅ Boy: *{h} cm*\n\n"
        f"Mevcut kilo: *{cur_w} kg*\n\n"
        f"Yeni kilonu gir _(kg)_:\n"
        f"_Değişmediyse mevcut değeri yaz, örn: {cur_w}_\n\n"
        f"❌ /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return PF_AWAIT_WEIGHT


async def handle_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip().replace(",", ".")
    try:
        w = float(text)
        if not (30 <= w <= 300): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli bir kilo gir (30–300 kg).")
        return PF_AWAIT_WEIGHT
    h     = context.user_data.pop(_KEY_HEIGHT, None)
    tg_id = update.effective_user.id
    fields: dict = {"weight_kg": w}
    if h: fields["height_cm"] = h
    _recalc_and_save(tg_id, **fields)
    h_str = f" · Boy: {h}cm" if h else ""
    await update.message.reply_text(
        f"✅ Kilo: *{w} kg*{h_str}\n_Makrolar güncellendi!_",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _show_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  YAŞ GÜNCELLE
# ════════════════════════════════════════════════════════════════

async def cb_age_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    cur_age = user.get("age", "?") if user else "?"
    await query.edit_message_text(
        f"📅 *Yaş Güncelle*\n\nMevcut yaş: *{cur_age}*\n\nYeni yaşını gir:\n\n❌ /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return PF_AWAIT_AGE


async def handle_age(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    try:
        age = int(text)
        if not (10 <= age <= 100): raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ Geçerli bir yaş gir (10–100).")
        return PF_AWAIT_AGE
    tg_id = update.effective_user.id
    _recalc_and_save(tg_id, age=age)
    await update.message.reply_text(
        f"✅ Yaş: *{age}*\n_BMR güncellendi!_",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _show_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  ŞEHİR GÜNCELLE
# ════════════════════════════════════════════════════════════════

async def cb_city_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "📍 *Şehir Güncelle*\n\nYeni şehrini yaz:\n_Örnek: Ankara_\n\n❌ /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return PF_AWAIT_CITY


async def handle_city(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    city  = update.message.text.strip()[:50]
    tg_id = update.effective_user.id
    db.update_user(tg_id, city=city)
    await update.message.reply_text(
        f"✅ Şehir: *{city}*\n_Hava durumu güncellendi!_",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _show_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  CANCEL
# ════════════════════════════════════════════════════════════════

async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY_HEIGHT, None)
    await update.message.reply_text("❌ İptal edildi.")
    await _show_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER
# ════════════════════════════════════════════════════════════════

def get_profile_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_open,         pattern="^menu_profile$"),
            CallbackQueryHandler(cb_open,         pattern="^pf_open$"),
            CallbackQueryHandler(cb_goal_menu,    pattern="^pf_goal$"),
            CallbackQueryHandler(cb_activity_menu,pattern="^pf_activity$"),
            CallbackQueryHandler(cb_height_start, pattern="^pf_height_start$"),
            CallbackQueryHandler(cb_age_start,    pattern="^pf_age$"),
            CallbackQueryHandler(cb_city_start,   pattern="^pf_city$"),
            # Inline seçimler (entry'de de olmalı — conv dışındayken basılabilir)
            CallbackQueryHandler(cb_set_goal,     pattern=r"^pf_set_goal_.+"),
            CallbackQueryHandler(cb_set_activity, pattern=r"^pf_set_act_.+"),
        ],
        states={
            PF_AWAIT_GOAL: [
                CallbackQueryHandler(cb_set_goal,    pattern=r"^pf_set_goal_.+"),
                CallbackQueryHandler(cb_open,        pattern="^pf_open$"),
            ],
            PF_AWAIT_ACTIVITY: [
                CallbackQueryHandler(cb_set_activity, pattern=r"^pf_set_act_.+"),
                CallbackQueryHandler(cb_open,         pattern="^pf_open$"),
            ],
            PF_AWAIT_HEIGHT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_height),
                CommandHandler("cancel", cmd_cancel),
            ],
            PF_AWAIT_WEIGHT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_weight),
                CommandHandler("cancel", cmd_cancel),
            ],
            PF_AWAIT_AGE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_age),
                CommandHandler("cancel", cmd_cancel),
            ],
            PF_AWAIT_CITY: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_city),
                CommandHandler("cancel", cmd_cancel),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel),
            CallbackQueryHandler(lambda u, c: ConversationHandler.END, pattern="^menu_dashboard$"),
        ],
        allow_reentry=True,
        per_message=False,
        name="profile_conversation",
    )
