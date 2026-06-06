"""
handlers/metrics_entry.py – Adım & Uyku Takip Paneli.

Tek mesaj üzerinde yaşayan, anlık güncellenen panel.

Adım bölümü:
  [+1.000] [+5.000] [+10.000] [✍️ Manuel] [🗑 Sıfırla]

Uyku bölümü:
  [+1 Saat] [+30 dk] [✍️ Manuel] [🗑 Sıfırla]

Her butona basışta:
  1. DB güncellenir  (add_steps / add_sleep)
  2. Güncel log çekilir
  3. Panel metni yeniden oluşturulur
  4. edit_message_text ile aynı mesaj değiştirilir

Manuel giriş:
  ConversationHandler ile tek bir ME_AWAIT_INPUT durumu.
  context.user_data["me_mode"] ile adım/uyku ayrımı yapılır.

Hedef değerleri:
  - Adım: Sabit 10.000 (sağlık önerisi) — kullanıcı profilinde özelleştirme yok
  - Uyku: 8 saat (önerilen optimal süre)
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
from utils.ui import colored_bar, format_sleep

logger = logging.getLogger(__name__)

# ── ConversationHandler durumu ───────────────────────────────────
ME_AWAIT_INPUT = 0

# ── context.user_data anahtarı ───────────────────────────────────
_KEY_MODE = "me_mode"   # "steps" | "sleep"

# ── Hedefler ────────────────────────────────────────────────────
STEPS_GOAL = 10_000
SLEEP_GOAL = 8.0    # saat


# ════════════════════════════════════════════════════════════════
#  PANEL OLUŞTURUCU
# ════════════════════════════════════════════════════════════════

def _steps_status(steps: int) -> str:
    if steps == 0:       return "Henüz adım girilmedi"
    elif steps < 4_000:  return "Düşük aktivite 🔴"
    elif steps < 8_000:  return "Orta aktivite 🟠"
    elif steps < 10_000: return "İyi gidiyorsun 🟢"
    else:                return "Hedef aşıldı 🏆"


def _sleep_status(hours: float) -> str:
    if hours == 0:    return "Uyku girilmedi"
    elif hours < 5:   return "Yetersiz uyku 🔴"
    elif hours < 7:   return "Biraz az 🟠"
    elif hours <= 9:  return "Optimal uyku 🟢"
    else:             return "Fazla uyku 🔵"


def _metrics_panel(log: dict, first_name: str) -> str:
    steps   = int(log.get("steps",       0) or 0)
    sleep_h = float(log.get("sleep_hours", 0) or 0)

    steps_bar = colored_bar(steps,   STEPS_GOAL)
    sleep_bar = colored_bar(sleep_h, SLEEP_GOAL)

    # Adım yüzdesi
    steps_pct = round(steps / STEPS_GOAL * 100) if STEPS_GOAL > 0 else 0

    return (
        f"╔═══════════════════════════╗\n"
        f"  📊 *Aktivite Takibi*  |  {first_name}\n"
        f"╚═══════════════════════════╝\n\n"

        f"👟 *Adım Sayacı*\n"
        f"  {steps_bar}\n"
        f"  `{steps:,}` / `{STEPS_GOAL:,}` adım  ({steps_pct}%)\n"
        f"  _{_steps_status(steps)}_\n\n"

        f"😴 *Uyku Süresi*\n"
        f"  {sleep_bar}\n"
        f"  `{format_sleep(sleep_h)}` / `{format_sleep(SLEEP_GOAL)}`\n"
        f"  _{_sleep_status(sleep_h)}_\n\n"

        f"──────────────────────────\n"
        f"_Butona her basışta panel güncellenir._"
    )


def _metrics_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        # ── Adım ────────────────────────────────────────────────
        [InlineKeyboardButton("👟 +1.000 Adım",  callback_data="me_steps_1000"),
         InlineKeyboardButton("+5.000 Adım",     callback_data="me_steps_5000"),
         InlineKeyboardButton("+10.000 Adım",    callback_data="me_steps_10000")],
        [InlineKeyboardButton("✍️ Manuel Adım",  callback_data="me_steps_manual"),
         InlineKeyboardButton("🗑 Adım Sıfırla", callback_data="me_steps_reset")],
        # ── Uyku ────────────────────────────────────────────────
        [InlineKeyboardButton("😴 +1 Saat",      callback_data="me_sleep_60"),
         InlineKeyboardButton("+30 Dakika",       callback_data="me_sleep_30"),
         InlineKeyboardButton("+15 Dakika",       callback_data="me_sleep_15")],
        [InlineKeyboardButton("✍️ Manuel Uyku",  callback_data="me_sleep_manual"),
         InlineKeyboardButton("🗑 Uyku Sıfırla", callback_data="me_sleep_reset")],
        # ── Navigasyon ──────────────────────────────────────────
        [InlineKeyboardButton("🏠 Ana Menü",     callback_data="menu_dashboard")],
    ])


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – PANEL YENİLE
# ════════════════════════════════════════════════════════════════

async def _refresh(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    toast: str = "",
) -> None:
    """DB'den taze log çek → paneli edit ile güncelle."""
    query = update.callback_query
    tg_id = update.effective_user.id

    user  = db.get_user(tg_id)
    log   = db.get_or_create_daily_log(tg_id)
    name  = user.get("first_name", "Sporcu") if user else "Sporcu"

    panel    = _metrics_panel(log, name)
    keyboard = _metrics_keyboard()

    if query:
        if toast:
            await query.answer(toast)
        else:
            await query.answer()
        try:
            await query.edit_message_text(
                panel, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
            )
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                logger.warning("Metrics panel edit hatası: %s", exc)
    elif update.message:
        await update.message.reply_text(
            panel, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
        )


# ════════════════════════════════════════════════════════════════
#  ENTRY – PANEL AÇ
# ════════════════════════════════════════════════════════════════

async def cb_open_metrics(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """'menu_activity' → Panel aç."""
    for k in (_KEY_MODE,): context.user_data.pop(k, None)
    await update.callback_query.answer()
    await _refresh(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  ADIM BUTONLARI
# ════════════════════════════════════════════════════════════════

async def cb_add_steps(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """[+1000], [+5000], [+10000] butonları."""
    query  = update.callback_query
    amount = int(query.data.split("_")[-1])   # "me_steps_1000" → 1000
    tg_id  = update.effective_user.id

    updated = db.add_steps(tg_id, amount)
    total   = int(updated.get("steps", 0) or 0)
    await _refresh(update, context, toast=f"👟 +{amount:,} adım eklendi! Toplam: {total:,}")
    return ConversationHandler.END


async def cb_reset_steps(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_id = update.effective_user.id
    db.set_steps(tg_id, 0)
    await _refresh(update, context, toast="🗑 Adım sıfırlandı.")
    return ConversationHandler.END


async def cb_manual_steps_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """[✍️ Manuel Adım] → kullanıcıdan sayı bekle."""
    query = update.callback_query
    await query.answer()
    context.user_data[_KEY_MODE] = "steps"

    await query.edit_message_text(
        "👟 *Manuel Adım Girişi*\n\n"
        "Bugünkü adım sayını gir:\n"
        "_Örnek: 7450_\n\n"
        "_(Bu değer mevcut sayının ÜZERİNE YAZILIR)_\n\n"
        "❌ İptal için /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return ME_AWAIT_INPUT


# ════════════════════════════════════════════════════════════════
#  UYKU BUTONLARI
# ════════════════════════════════════════════════════════════════

async def cb_add_sleep(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """[+1 Saat], [+30 dk], [+15 dk] butonları."""
    query   = update.callback_query
    minutes = int(query.data.split("_")[-1])   # "me_sleep_60" → 60
    hours   = minutes / 60
    tg_id   = update.effective_user.id

    updated   = db.add_sleep(tg_id, hours)
    new_total = float(updated.get("sleep_hours", 0) or 0)

    label = f"{minutes} dk" if minutes < 60 else f"{minutes // 60} saat"
    await _refresh(update, context, toast=f"😴 +{label} eklendi! Toplam: {format_sleep(new_total)}")
    return ConversationHandler.END


async def cb_reset_sleep(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_id = update.effective_user.id
    db.set_sleep(tg_id, 0)
    await _refresh(update, context, toast="🗑 Uyku sıfırlandı.")
    return ConversationHandler.END


async def cb_manual_sleep_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """[✍️ Manuel Uyku] → kullanıcıdan saat bekle."""
    query = update.callback_query
    await query.answer()
    context.user_data[_KEY_MODE] = "sleep"

    await query.edit_message_text(
        "😴 *Manuel Uyku Girişi*\n\n"
        "Kaç saat uyudun?\n"
        "_Örnek: 7.5 veya 8_\n\n"
        "_(Bu değer mevcut sürünün ÜZERİNE YAZILIR)_\n\n"
        "❌ İptal için /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return ME_AWAIT_INPUT


# ════════════════════════════════════════════════════════════════
#  MANUEL GİRİŞ DİSPATCHER
# ════════════════════════════════════════════════════════════════

async def handle_manual_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    ME_AWAIT_INPUT durumundaki metin girişini işler.
    context.user_data[_KEY_MODE] ile adım / uyku ayrımı yapılır.
    """
    mode  = context.user_data.pop(_KEY_MODE, None)
    text  = update.message.text.strip().replace(",", ".")
    tg_id = update.effective_user.id

    if mode == "steps":
        try:
            steps = int(float(text))
            if not (0 <= steps <= 100_000):
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "⚠️ Geçerli bir adım sayısı gir (0–100.000 arası)."
            )
            context.user_data[_KEY_MODE] = "steps"
            return ME_AWAIT_INPUT

        db.set_steps(tg_id, steps)
        await update.message.reply_text(
            f"✅ *{steps:,} adım* kaydedildi!",
            parse_mode=ParseMode.MARKDOWN,
        )

    elif mode == "sleep":
        try:
            hours = float(text)
            if not (0 <= hours <= 24):
                raise ValueError
        except ValueError:
            await update.message.reply_text(
                "⚠️ Geçerli bir saat gir (0–24 arası, ondalık kabul edilir)."
            )
            context.user_data[_KEY_MODE] = "sleep"
            return ME_AWAIT_INPUT

        db.set_sleep(tg_id, hours)
        await update.message.reply_text(
            f"✅ *{format_sleep(hours)}* uyku kaydedildi!",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        await update.message.reply_text("⚠️ Bilinmeyen mod. /menu ile devam et.")
        return ConversationHandler.END

    # Paneli yeni mesaj olarak gönder
    await _refresh(update, context)
    return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY_MODE, None)
    await update.message.reply_text("❌ İptal edildi.")
    await _refresh(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_metrics_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_open_metrics,       pattern="^menu_activity$"),
            # Anlık buton işlemleri (panel zaten açıkken)
            CallbackQueryHandler(cb_add_steps,          pattern="^me_steps_(1000|5000|10000)$"),
            CallbackQueryHandler(cb_reset_steps,        pattern="^me_steps_reset$"),
            CallbackQueryHandler(cb_manual_steps_start, pattern="^me_steps_manual$"),
            CallbackQueryHandler(cb_add_sleep,          pattern="^me_sleep_(60|30|15)$"),
            CallbackQueryHandler(cb_reset_sleep,        pattern="^me_sleep_reset$"),
            CallbackQueryHandler(cb_manual_sleep_start, pattern="^me_sleep_manual$"),
        ],
        states={
            ME_AWAIT_INPUT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_manual_input),
                CommandHandler("cancel", cmd_cancel),
            ],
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
        name="metrics_conversation",
    )
