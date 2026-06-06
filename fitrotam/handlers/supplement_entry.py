"""
handlers/supplement_entry.py – Vitamin & Takviye Takip Paneli.

Panel davranışı:
  ┌──────────────────────────────────────────────────────────────┐
  │  💊 Takviye Takibi  |  Ahmet                                  │
  │  ──────────────────────────────                               │
  │  ✅ Kreatin      ·  5g      [✅ Alındı]                        │
  │  ❌ D3 Vitamini  ·  2000IU  [❌ Alınmadı]                      │
  │  ✅ Omega-3      ·  2 kapsül[✅ Alındı]                        │
  │  ──────────────────────────────                               │
  │  2/3 alındı                                                   │
  │  [➕ Takviye Ekle]  [🗑 Düzenle]  [🏠 Ana Menü]               │
  └──────────────────────────────────────────────────────────────┘

Her [✅/❌] butonuna basış:
  1. toggle_supplement(id) → DB'de durumu tersine çevirir
  2. Güncel liste çekilir
  3. edit_message_text ile AYNI mesaj anında güncellenir

Yeni takviye ekleme (ConversationHandler):
  SE_AWAIT_NAME → SE_AWAIT_DOSE → SE_AWAIT_TIME → kayıt → panel

Silme / düzenleme:
  "🗑 Düzenle" → Her takviiye yanına [🗑] butonu çıkar → tıklayınca sil

Callback namespace:
  se_toggle_<supp_id>   Durumu tersine çevir
  se_add_start          Yeni takviye ekleme başlat
  se_edit_mode          Düzenleme modunu aç (sil butonları)
  se_delete_<supp_id>   Takviyeyi sil
  se_back               Normal panele dön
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

logger = logging.getLogger(__name__)

# ── ConversationHandler durumları ────────────────────────────────
SE_AWAIT_NAME = 0
SE_AWAIT_DOSE = 1
SE_AWAIT_TIME = 2

# ── context.user_data anahtarları ────────────────────────────────
_KEY_NAME = "se_name"
_KEY_DOSE = "se_dose"


# ════════════════════════════════════════════════════════════════
#  PANEL OLUŞTURUCULARI
# ════════════════════════════════════════════════════════════════

def _supplement_panel_text(supplements: list[dict], first_name: str) -> str:
    """Ana panel metni."""
    if not supplements:
        return (
            f"╔═══════════════════════════╗\n"
            f"  💊 *Takviye Takibi*  |  {first_name}\n"
            f"╚═══════════════════════════╝\n\n"
            f"  _Henüz takviye eklenmemiş._\n\n"
            f"  ➕ Takviye eklemek için aşağıdaki butona bas."
        )

    taken = sum(1 for s in supplements if s.get("taken_today"))
    total = len(supplements)

    lines = [
        f"╔═══════════════════════════╗",
        f"  💊 *Takviye Takibi*  |  {first_name}",
        f"╚═══════════════════════════╝\n",
    ]

    for s in supplements:
        icon = "✅" if s.get("taken_today") else "❌"
        name = s.get("name", "?")
        dose = s.get("dose", "")
        dose_str = f"  ·  _{dose}_" if dose else ""
        lines.append(f"  {icon} *{name}*{dose_str}")

    lines.append(f"\n──────────────────────────")
    lines.append(f"  _{taken}/{total} alındı_")
    return "\n".join(lines)


def _supplement_panel_keyboard(supplements: list[dict]) -> InlineKeyboardMarkup:
    """Normal görünüm — her takviye için toggle butonu."""
    rows: list[list[InlineKeyboardButton]] = []

    for s in supplements:
        supp_id = s["id"]
        name    = s.get("name", "?")[:20]
        icon    = "✅ Alındı" if s.get("taken_today") else "❌ Alınmadı"
        rows.append([InlineKeyboardButton(
            f"{icon}  —  {name}",
            callback_data=f"se_toggle_{supp_id}",
        )])

    rows.append([
        InlineKeyboardButton("➕ Takviye Ekle",  callback_data="se_add_start"),
        InlineKeyboardButton("🗑 Düzenle",       callback_data="se_edit_mode"),
    ])
    rows.append([InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")])
    return InlineKeyboardMarkup(rows)


def _edit_mode_keyboard(supplements: list[dict]) -> InlineKeyboardMarkup:
    """Düzenleme modu — her takviyenin yanında [🗑 Sil] butonu."""
    rows: list[list[InlineKeyboardButton]] = []

    for s in supplements:
        supp_id = s["id"]
        name    = s.get("name", "?")[:22]
        rows.append([
            InlineKeyboardButton(f"  {name}", callback_data="se_noop"),
            InlineKeyboardButton("🗑 Sil",    callback_data=f"se_delete_{supp_id}"),
        ])

    rows.append([InlineKeyboardButton("⬅️ Geri", callback_data="se_back")])
    rows.append([InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")])
    return InlineKeyboardMarkup(rows)


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – PANEL YENİLE
# ════════════════════════════════════════════════════════════════

async def _refresh_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    toast:     str  = "",
    edit_mode: bool = False,
) -> None:
    """DB'den taze veri çek → paneli edit ile güncelle."""
    query = update.callback_query
    tg_id = update.effective_user.id

    user  = db.get_user(tg_id)
    supps = db.get_supplement_logs(tg_id)
    name  = user.get("first_name", "Sporcu") if user else "Sporcu"

    text     = _supplement_panel_text(supps, name)
    keyboard = _edit_mode_keyboard(supps) if edit_mode else _supplement_panel_keyboard(supps)

    if query:
        if toast:
            await query.answer(toast)
        else:
            await query.answer()
        try:
            await query.edit_message_text(
                text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
            )
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                logger.warning("Supplement panel edit hatası: %s", exc)
    elif update.message:
        await update.message.reply_text(
            text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
        )


# ════════════════════════════════════════════════════════════════
#  ENTRY – PANEL AÇ
# ════════════════════════════════════════════════════════════════

async def cb_open_supplements(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    await _refresh_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  TOGGLE — ✅ ↔ ❌
# ════════════════════════════════════════════════════════════════

async def cb_toggle_supplement(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """se_toggle_<id> → durumu tersine çevir, paneli güncelle."""
    query   = update.callback_query
    supp_id = int(query.data.split("_")[-1])   # "se_toggle_42" → 42

    new_taken = db.toggle_supplement(supp_id)
    toast     = "✅ Alındı olarak işaretlendi!" if new_taken else "❌ Alınmadı olarak güncellendi."
    await _refresh_panel(update, context, toast=toast)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  DÜZENLEME MODU
# ════════════════════════════════════════════════════════════════

async def cb_edit_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await _refresh_panel(update, context, edit_mode=True)
    return ConversationHandler.END


async def cb_back_to_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await _refresh_panel(update, context, edit_mode=False)
    return ConversationHandler.END


async def cb_delete_supplement(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """se_delete_<id> → takviyeyi soft-delete et, listeyi güncelle."""
    query   = update.callback_query
    supp_id = int(query.data.split("_")[-1])

    db.delete_supplement(supp_id)
    await _refresh_panel(update, context, toast="🗑 Takviye silindi.", edit_mode=True)
    return ConversationHandler.END


async def cb_noop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Düzenleme modunda isim butonuna basış — hiçbir şey yapma."""
    await update.callback_query.answer()
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  YENİ TAKVİYE EKLEME – ConversationHandler
# ════════════════════════════════════════════════════════════════

async def cb_add_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """[➕ Takviye Ekle] → isim sor."""
    query = update.callback_query
    await query.answer()
    for k in (_KEY_NAME, _KEY_DOSE): context.user_data.pop(k, None)

    await query.edit_message_text(
        "➕ *Yeni Takviye Ekle*\n\n"
        "Takviyenin adını yaz:\n"
        "_Örnek: Kreatin, D3 Vitamini, Omega-3_\n\n"
        "❌ İptal: /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return SE_AWAIT_NAME


async def handle_supplement_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Takviye adını al → doz bilgisi sor."""
    name = update.message.text.strip()[:50]

    if len(name) < 2:
        await update.message.reply_text("⚠️ İsim en az 2 karakter olmalı.")
        return SE_AWAIT_NAME

    context.user_data[_KEY_NAME] = name

    await update.message.reply_text(
        f"✅ Takviye: *{name}*\n\n"
        f"Dozu nedir?\n"
        f"_Örnek: 5g, 2000 IU, 2 kapsül_\n\n"
        f"_(Atlayıp geçmek için /skip yaz)_",
        parse_mode=ParseMode.MARKDOWN,
    )
    return SE_AWAIT_DOSE


async def handle_supplement_dose(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Doz al → hatırlatıcı saati sor."""
    text = update.message.text.strip()
    dose = "" if text.lower() in ("/skip", "skip", "atla") else text[:30]
    context.user_data[_KEY_DOSE] = dose

    await update.message.reply_text(
        f"💊 Doz: *{dose if dose else '—'}*\n\n"
        f"Hatırlatıcı saati? _(HH:MM formatı, örn: 09:00)_\n\n"
        f"_(Atlayıp geçmek için /skip yaz)_",
        parse_mode=ParseMode.MARKDOWN,
    )
    return SE_AWAIT_TIME


async def handle_supplement_time(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Hatırlatıcı saatini al → kaydet → panele dön."""
    text = update.message.text.strip()
    tg_id = update.effective_user.id

    # Saat parse
    reminder_time = None
    if text.lower() not in ("/skip", "skip", "atla"):
        try:
            parts = text.replace(".", ":").split(":")
            h, m  = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
            if 0 <= h <= 23 and 0 <= m <= 59:
                reminder_time = f"{h:02d}:{m:02d}"
            else:
                raise ValueError
        except (ValueError, IndexError):
            await update.message.reply_text(
                "⚠️ Geçersiz saat. Tekrar dene (HH:MM) veya /skip ile atla."
            )
            return SE_AWAIT_TIME

    name  = context.user_data.pop(_KEY_NAME, "Takviye")
    dose  = context.user_data.pop(_KEY_DOSE, "")

    db.add_supplement(tg_id, name=name, dose=dose, reminder_time=reminder_time)

    time_str = f"  ·  ⏰ {reminder_time}" if reminder_time else ""
    await update.message.reply_text(
        f"✅ *{name}* eklendi!{time_str}\n\n"
        f"Liste güncelleniyor…",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _refresh_panel(update, context)
    return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    for k in (_KEY_NAME, _KEY_DOSE): context.user_data.pop(k, None)
    await update.message.reply_text("❌ İptal edildi.")
    await _refresh_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_supplement_handler() -> ConversationHandler:
    """
    bot.py'da app.add_handler(get_supplement_handler()) olarak kayıt edilir.
    """
    return ConversationHandler(
        entry_points=[
            # Ana menü giriş
            CallbackQueryHandler(cb_open_supplements,  pattern="^menu_supplements$"),
            # Panel içi anlık işlemler
            CallbackQueryHandler(cb_toggle_supplement, pattern=r"^se_toggle_\d+$"),
            CallbackQueryHandler(cb_edit_mode,         pattern="^se_edit_mode$"),
            CallbackQueryHandler(cb_back_to_panel,     pattern="^se_back$"),
            CallbackQueryHandler(cb_delete_supplement, pattern=r"^se_delete_\d+$"),
            CallbackQueryHandler(cb_add_start,         pattern="^se_add_start$"),
            CallbackQueryHandler(cb_noop,              pattern="^se_noop$"),
        ],
        states={
            SE_AWAIT_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_supplement_name),
                CommandHandler("cancel", cmd_cancel),
            ],
            SE_AWAIT_DOSE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_supplement_dose),
                CommandHandler("skip",   handle_supplement_dose),
                CommandHandler("cancel", cmd_cancel),
            ],
            SE_AWAIT_TIME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_supplement_time),
                CommandHandler("skip",   handle_supplement_time),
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
        name="supplement_conversation",
    )
