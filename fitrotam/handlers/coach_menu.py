"""
handlers/coach_menu.py – AI Koç Yönetim Paneli.

Ekran akışı:
  [menu_coach tıklandı]
       │
       ├─ Koç seçilmemişse → Karakter Tanıtım Ekranı
       │       └─ Karakter seçildi → İsim verme (ConversationHandler)
       │               └─ İsim girildi → Koç kaydedildi → Koç Paneli
       │
       └─ Koç seçilmişse → Koç Paneli (direkt)
               ├─ [💬 Koçla Konuş] → coach_chat modülü devralır
               └─ [🔄 Değiştir / Sıfırla] → Karakter Tanıtım Ekranına dön

Callback namespace:
  cm_select_<char>   : Karakter seçimi  (demir | maya | bilge)
  cm_panel           : Koç panelini göster
  cm_reset           : Koçu sıfırla (seçim ekranına dön)
  cm_chat_start      : Sohbet modunu başlat (coach_chat devralır)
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
from services.gemini_coach import CHARACTER_META, get_character_meta

logger = logging.getLogger(__name__)

# ── ConversationHandler durumu ───────────────────────────────────
CM_AWAIT_NAME = 0

# ── context.user_data anahtarları ───────────────────────────────
_KEY_CHAR = "cm_pending_char"   # Seçildi ama henüz isim verilmedi


# ════════════════════════════════════════════════════════════════
#  KLAVYE OLUŞTURUCULARI
# ════════════════════════════════════════════════════════════════

def _nav_home() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")]


def _character_selection_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🪖 Koç Demir — Disiplinli", callback_data="cm_select_demir")],
        [InlineKeyboardButton("🌸 Koç Maya  — Empatik",    callback_data="cm_select_maya")],
        [InlineKeyboardButton("🔬 Koç Bilge — Analitik",   callback_data="cm_select_bilge")],
        _nav_home(),
    ])


def _coach_panel_keyboard(coach_name: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(f"💬 {coach_name} ile Konuş", callback_data="cm_chat_start")],
        [InlineKeyboardButton("🔄 Koçu Değiştir / Sıfırla", callback_data="cm_reset")],
        _nav_home(),
    ])


# ════════════════════════════════════════════════════════════════
#  METİN OLUŞTURUCULARI
# ════════════════════════════════════════════════════════════════

def _character_intro_text() -> str:
    lines = [
        "🤖 *AI KOÇ — Koçunu Seç*\n",
        "Her koç farklı bir felsefe taşır. Sana en uygun olanı seç:\n",
    ]
    for char, meta in CHARACTER_META.items():
        lines.append(
            f"{meta['emoji']} *{meta['label']}*\n"
            f"   _{meta['tagline']}_\n"
            f"   Tarz: {meta['style']}\n"
            f"   Örnek: {meta['sample']}\n"
        )
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━\n_Aşağıdan birini seç:_")
    return "\n".join(lines)


def _coach_panel_text(user: dict) -> str:
    coach_name = user.get("coach_name", "Koç")
    character  = user.get("coach_character", "bilge")
    meta       = get_character_meta(character)
    name       = user.get("first_name", "Sporcu")

    return (
        f"╔═══════════════════════════╗\n"
        f"  🤖 *AI Koç Paneli*\n"
        f"╚═══════════════════════════╝\n\n"
        f"  {meta['emoji']} *{coach_name}*\n"
        f"  _{meta['label']} karakteri_\n"
        f"  {meta['color']} _{meta['tagline']}_\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Merhaba *{name}*! Koçun hazır.\n"
        f"Bugünkü verilerini görüyor,\n"
        f"seni gerçekten tanıyarak konuşacak.\n\n"
        f"_Sohbet başlatmak için aşağıdaki butona bas:_"
    )


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – MESAJ DÜZENLEME
# ════════════════════════════════════════════════════════════════

async def _edit_or_reply(update: Update, text: str, keyboard: InlineKeyboardMarkup) -> None:
    """Callback varsa edit, yoksa reply."""
    if update.callback_query:
        try:
            await update.callback_query.edit_message_text(
                text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
            )
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                await update.callback_query.message.reply_text(
                    text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
                )
    elif update.message:
        await update.message.reply_text(
            text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
        )


# ════════════════════════════════════════════════════════════════
#  EKRAN 1 — KOÇ MENÜSÜ GİRİŞİ
# ════════════════════════════════════════════════════════════════

async def cb_open_coach_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    'menu_coach' callback → Koç seçilmişse panel, seçilmemişse tanıtım.
    ConversationHandler entry point.
    """
    query = update.callback_query
    await query.answer()
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)

    if user and user.get("coach_enabled") and user.get("coach_character"):
        # Koç zaten seçili → direkt panel
        await _edit_or_reply(update, _coach_panel_text(user), _coach_panel_keyboard(user.get("coach_name", "Koç")))
        return ConversationHandler.END

    # Koç seçilmemiş → karakter tanıtım ekranı
    await _edit_or_reply(update, _character_intro_text(), _character_selection_keyboard())
    return CM_AWAIT_NAME   # Karakter seçimini bekliyoruz ama direkt adım değil; dispatch callback


# ════════════════════════════════════════════════════════════════
#  EKRAN 2 — KARAKTER SEÇİLDİ → İSİM VER
# ════════════════════════════════════════════════════════════════

async def cb_select_character(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    'cm_select_<char>' → Karakter seçildi, isim sor.
    """
    query = update.callback_query
    await query.answer()

    char = query.data[len("cm_select_"):]   # "demir" | "maya" | "bilge"
    if char not in CHARACTER_META:
        await query.answer("Geçersiz karakter.", show_alert=True)
        return ConversationHandler.END

    context.user_data[_KEY_CHAR] = char
    meta = CHARACTER_META[char]

    text = (
        f"{meta['emoji']} *{meta['label']}* seçildi!\n\n"
        f"_{meta['tagline']}_\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Şimdi koçuna bir *isim ver*:\n\n"
        f"_İstersen karakter adını kullanabilirsin ({meta['label'].split()[-1]}),_\n"
        f"_ya da tamamen farklı bir isim koyabilirsin._\n\n"
        f"✏️ İsmi yaz:\n"
        f"_(İptal için /cancel)_"
    )
    await query.edit_message_text(text, parse_mode=ParseMode.MARKDOWN)
    return CM_AWAIT_NAME


# ════════════════════════════════════════════════════════════════
#  EKRAN 3 — İSİM GİRİLDİ → KAYDET → PANEL
# ════════════════════════════════════════════════════════════════

async def handle_coach_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Kullanıcı koç adını yazdı → DB'ye kaydet → panel göster."""
    raw_name   = update.message.text.strip()
    coach_name = raw_name[:30]   # Max 30 karakter

    if len(coach_name) < 2:
        await update.message.reply_text("⚠️ Koç adı en az 2 karakter olmalı. Tekrar yaz:")
        return CM_AWAIT_NAME

    tg_id     = update.effective_user.id
    character = context.user_data.pop(_KEY_CHAR, "bilge")

    db.update_user(
        telegram_id=tg_id,
        coach_enabled=True,
        coach_character=character,
        coach_name=coach_name,
    )
    # Eski sohbet geçmişini temizle (yeni koçla taze başlasın)
    db.clear_coach_history(tg_id)

    meta = CHARACTER_META[character]
    user = db.get_user(tg_id)   # güncel veri

    confirm = (
        f"✅ *{coach_name} aktive edildi!*\n\n"
        f"{meta['emoji']} _{meta['tagline']}_\n\n"
        f"Artık seni tanıyan, verilerini gören ve\n"
        f"her gün yanında olan koçun hazır."
    )
    await update.message.reply_text(confirm, parse_mode=ParseMode.MARKDOWN)
    await update.message.reply_text(
        _coach_panel_text(user),
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_coach_panel_keyboard(coach_name),
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  PANEL CALLBACK'LERİ
# ════════════════════════════════════════════════════════════════

async def cb_show_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """'cm_panel' → Koç panelini göster."""
    query = update.callback_query
    await query.answer()
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    if not user or not user.get("coach_enabled"):
        await _edit_or_reply(update, _character_intro_text(), _character_selection_keyboard())
        return CM_AWAIT_NAME
    await _edit_or_reply(update, _coach_panel_text(user), _coach_panel_keyboard(user.get("coach_name", "Koç")))
    return ConversationHandler.END


async def cb_reset_coach(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """'cm_reset' → Koçu sıfırla, karakter tanıtım ekranına dön."""
    query = update.callback_query
    await query.answer("Koç sıfırlanıyor…")
    tg_id = update.effective_user.id

    db.update_user(tg_id, coach_enabled=False, coach_character=None, coach_name=None)
    db.clear_coach_history(tg_id)

    await _edit_or_reply(update, _character_intro_text(), _character_selection_keyboard())
    return CM_AWAIT_NAME


async def cb_chat_redirect(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    'cm_chat_start' → Sohbet handler (coach_chat.py) devralır.
    Bu callback sadece ConversationHandler'ı bitirir;
    coach_chat kendi entry point'i ile tetiklenir.
    """
    query = update.callback_query
    await query.answer()
    # coach_chat, menu_coach'ın dışında kendi ConversationHandler ile çalışır.
    # cm_chat_start callback'ini coach_chat da dinliyor — öncelik sırası bot.py'de ayarlanır.
    return ConversationHandler.END


async def cmd_cancel_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY_CHAR, None)
    await update.message.reply_text(
        "❌ İptal edildi.",
        reply_markup=InlineKeyboardMarkup([_nav_home()]),
    )
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_coach_menu_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_open_coach_menu, pattern="^menu_coach$"),
        ],
        states={
            CM_AWAIT_NAME: [
                # Karakter seçimi butonları
                CallbackQueryHandler(cb_select_character, pattern="^cm_select_"),
                # Koç adı metin girişi
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_coach_name),
                # Panel butonları
                CallbackQueryHandler(cb_show_panel,    pattern="^cm_panel$"),
                CallbackQueryHandler(cb_reset_coach,   pattern="^cm_reset$"),
                CallbackQueryHandler(cb_chat_redirect, pattern="^cm_chat_start$"),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel_menu),
            CallbackQueryHandler(
                lambda u, c: ConversationHandler.END,
                pattern="^menu_dashboard$",
            ),
        ],
        allow_reentry=True,
        per_message=False,
        name="coach_menu_conversation",
    )


# ── Panel'i direkt açmak için standalone callbacks ───────────────
def get_coach_panel_handlers() -> list:
    """
    ConversationHandler dışında çalışması gereken direkt callback'ler.
    (Örn: coach_chat'ten geri dönüşte cm_panel açılması)
    """
    return [
        CallbackQueryHandler(cb_show_panel,  pattern="^cm_panel$"),
        CallbackQueryHandler(cb_reset_coach, pattern="^cm_reset$"),
    ]
