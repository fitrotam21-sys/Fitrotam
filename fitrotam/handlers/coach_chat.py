"""
handlers/coach_chat.py – AI Koç Sohbet Modu.

Çalışma prensibi:
  ┌──────────────────────────────────────────────────────────────┐
  │ [cm_chat_start tıklandı]                                      │
  │   → Giriş mesajı (koç karakterine göre) gösterilir            │
  │   → ConversationHandler CC_CHATTING durumuna girer            │
  │                                                               │
  │ [Kullanıcı metin yazar]                                       │
  │   1. "Typing…" aksiyonu gönderilir (UX)                       │
  │   2. DB'den son 10 mesaj geçmişi çekilir                      │
  │   3. Data Fusion: günlük log + profil → context               │
  │   4. Gemini API çağrısı                                       │
  │   5. Yanıt + "geçmişe ekle" + DB kayıt                        │
  │   6. "⬅️ Koç Paneli" butonu ile mesaj iletilir                │
  │                                                               │
  │ [/exit veya buton]                                            │
  │   → Sohbet biter, Koç Paneline dön                            │
  └──────────────────────────────────────────────────────────────┘

Sohbet geçmişi yönetimi:
  - Son 10 mesaj DB'den çekilir (bağlam penceresi)
  - Her tur sonunda DB'ye eklenir
  - /exit sonrası geçmiş KORUNUR (kullanıcı isterse /silgeçmiş ile temizler)
  - Karakter değiştirilince geçmiş otomatik temizlenir (coach_menu)

Güvenlik:
  - Minimum mesaj uzunluğu: 1 karakter
  - Maksimum mesaj uzunluğu: 1000 karakter (prompt injection azaltma)
  - CoachError → kullanıcıya nazik hata mesajı, sohbet devam eder
"""
from __future__ import annotations

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ChatAction, ParseMode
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
from services.gemini_coach import chat_with_coach, CoachError, get_character_meta

logger = logging.getLogger(__name__)

# ── ConversationHandler durumu ───────────────────────────────────
CC_CHATTING = 0

# ── Yanıt butonları ──────────────────────────────────────────────
def _chat_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("🚪 Sohbeti Bitir (/exit)", callback_data="cc_exit"),
    ]])


def _panel_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("⬅️ Koç Paneli", callback_data="cm_panel"),
        InlineKeyboardButton("🏠 Ana Menü",   callback_data="menu_dashboard"),
    ]])


# ════════════════════════════════════════════════════════════════
#  GİRİŞ MESAJI (Karaktere Göre)
# ════════════════════════════════════════════════════════════════

_GREETING: dict[str, str] = {
    "demir": (
        "🪖 *Tamam. Dinliyorum.*\n\n"
        "Ne soruyorsun, ne söylüyorsun? "
        "Direkt gel — zaman kaybı yok.\n\n"
        "_/exit ile sohbeti bitirebilirsin._"
    ),
    "maya": (
        "🌸 *Merhaba! Seninle konuşmak çok güzel 💙*\n\n"
        "Bugün nasılsın? Ne hakkında konuşmak istersin?\n"
        "Antrenman, beslenme, motivasyon — her şeyi sorabilirsin!\n\n"
        "_/exit ile sohbeti bitirebilirsin._"
    ),
    "bilge": (
        "🔬 *Analiz moduna geçildi.*\n\n"
        "Güncel verilerine erişimim var. "
        "Ne hakkında bilgi veya analiz istiyorsun?\n\n"
        "_/exit ile sohbeti bitirebilirsin._"
    ),
}

_ERROR_MSGS: dict[str, str] = {
    "demir": "⚠️ Bağlantı koptu. Tekrar yaz.",
    "maya":  "⚠️ Üzgünüm, bir sorun oluştu. Tekrar dener misin? 💙",
    "bilge": "⚠️ API hatası. Lütfen mesajını tekrar gönder.",
}

_TOO_LONG_MSGS: dict[str, str] = {
    "demir": "✂️ Çok uzun. Kısa kes, 1000 karakter yeterli.",
    "maya":  "✂️ Mesajın biraz uzun olmuş. Kısaltabilir misin? 😊",
    "bilge": "✂️ Giriş 1000 karakter sınırını aşıyor. Lütfen kısalt.",
}


# ════════════════════════════════════════════════════════════════
#  EKRAN 1 — SOHBET BAŞLAT
# ════════════════════════════════════════════════════════════════

async def cb_start_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    'cm_chat_start' callback → Koç profili kontrol et, giriş mesajı gönder.
    """
    query = update.callback_query
    await query.answer()
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)

    if not user or not user.get("coach_enabled"):
        await query.edit_message_text(
            "⚠️ Önce bir koç seç! Ana menü → 🤖 AI Koç",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🤖 Koç Seç", callback_data="menu_coach"),
            ]]),
        )
        return ConversationHandler.END

    character  = user.get("coach_character", "bilge")
    coach_name = user.get("coach_name", "Koç")
    meta       = get_character_meta(character)

    greeting = _GREETING.get(character, _GREETING["bilge"])
    header   = (
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"{meta['emoji']} *{coach_name}* ile sohbet başladı\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"{greeting}"
    )

    try:
        await query.edit_message_text(
            header,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_chat_keyboard(),
        )
    except BadRequest:
        await query.message.reply_text(
            header,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_chat_keyboard(),
        )

    return CC_CHATTING


# ════════════════════════════════════════════════════════════════
#  SOHBET DÖNGÜSÜ — KULLANICI MESAJI GELDİ
# ════════════════════════════════════════════════════════════════

async def handle_chat_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Kullanıcı mesajı → data fusion → Gemini → yanıt → DB kayıt.
    """
    tg_id   = update.effective_user.id
    message = update.message.text.strip()

    # ── 1. Uzunluk kontrolü ─────────────────────────────────────
    user = db.get_user(tg_id)
    char = user.get("coach_character", "bilge") if user else "bilge"

    if len(message) > 1000:
        await update.message.reply_text(
            _TOO_LONG_MSGS.get(char, "✂️ Mesaj çok uzun, kısalt."),
            reply_markup=_chat_keyboard(),
        )
        return CC_CHATTING

    # ── 2. Typing indikatörü ────────────────────────────────────
    await update.message.chat.send_action(ChatAction.TYPING)

    # ── 3. Koç profil kontrolü ──────────────────────────────────
    if not user or not user.get("coach_enabled"):
        await update.message.reply_text(
            "⚠️ Aktif koç bulunamadı. /menu ile ana menüye dön.",
            reply_markup=_panel_keyboard(),
        )
        return ConversationHandler.END

    character  = user.get("coach_character", "bilge")
    coach_name = user.get("coach_name", "Koç")

    # ── 4. Sohbet geçmişini çek (son 10 mesaj) ──────────────────
    raw_history = db.get_coach_history(tg_id, limit=10)
    # DB formatı: {"role": "user"|"assistant", "content": str}
    # Gemini formatı: {"role": "user"|"model", "content": str}
    history = [
        {"role": ("model" if m["role"] == "assistant" else "user"), "content": m["content"]}
        for m in raw_history
    ]

    # ── 5. Gemini'ye gönder ──────────────────────────────────────
    try:
        reply_text = await chat_with_coach(
            telegram_id=tg_id,
            user_message=message,
            character=character,
            coach_name=coach_name,
            history=history,
        )
    except CoachError as exc:
        logger.error("Coach chat hatası: %s", exc)
        await update.message.reply_text(
            _ERROR_MSGS.get(character, "⚠️ Bir hata oluştu. Tekrar dene."),
            reply_markup=_chat_keyboard(),
        )
        return CC_CHATTING

    # ── 6. DB'ye kaydet ──────────────────────────────────────────
    try:
        db.append_coach_message(tg_id, "user",      message)
        db.append_coach_message(tg_id, "assistant", reply_text)
    except Exception as exc:
        logger.warning("Koç mesaj DB kayıt hatası: %s", exc)

    # ── 7. Yanıtı gönder ─────────────────────────────────────────
    # Uzun yanıtları Telegram 4096 sınırına göre böl
    chunks = _split_message(reply_text)
    for i, chunk in enumerate(chunks):
        kb = _chat_keyboard() if i == len(chunks) - 1 else None
        await update.message.reply_text(
            chunk,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=kb,
        )

    return CC_CHATTING


def _split_message(text: str, limit: int = 4000) -> list[str]:
    """Metni Telegram karakter sınırına göre paragraf bazlı böler."""
    if len(text) <= limit:
        return [text]
    chunks = []
    while len(text) > limit:
        split_at = text.rfind("\n", 0, limit)
        if split_at == -1:
            split_at = limit
        chunks.append(text[:split_at].strip())
        text = text[split_at:].strip()
    if text:
        chunks.append(text)
    return chunks


# ════════════════════════════════════════════════════════════════
#  SOHBET BİTİŞİ
# ════════════════════════════════════════════════════════════════

async def cmd_exit_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """/exit komutu → Koç Paneline dön."""
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    char  = user.get("coach_character", "bilge") if user else "bilge"
    name  = user.get("coach_name", "Koç") if user else "Koç"

    farewell = {
        "demir": f"🪖 Sohbet bitti. İyi antrenmanlar.",
        "maya":  f"🌸 Görüşürüz! Kendine iyi bak 💙",
        "bilge": f"🔬 Oturum kapatıldı. Veriler kaydedildi.",
    }
    text = farewell.get(char, "Sohbet bitti.")

    await update.message.reply_text(
        f"_{text}_\n\n_{name} seni bekliyor._",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_panel_keyboard(),
    )
    return ConversationHandler.END


async def cb_exit_chat(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """'cc_exit' butonu → /exit ile aynı."""
    query = update.callback_query
    await query.answer("Sohbet sonlandırılıyor…")
    tg_id  = update.effective_user.id
    user   = db.get_user(tg_id)
    char   = user.get("coach_character", "bilge") if user else "bilge"
    name   = user.get("coach_name", "Koç") if user else "Koç"

    farewell = {
        "demir": "🪖 Sohbet bitti. İyi antrenmanlar.",
        "maya":  "🌸 Görüşürüz! Kendine iyi bak 💙",
        "bilge": "🔬 Oturum kapatıldı.",
    }
    text = farewell.get(char, "Sohbet bitti.")

    try:
        await query.edit_message_text(
            f"_{text}_\n\n_{name} seni bekliyor._",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_panel_keyboard(),
        )
    except BadRequest:
        await query.message.reply_text(
            f"_{text}_",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_panel_keyboard(),
        )

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_coach_chat_handler() -> ConversationHandler:
    """
    bot.py'da coach_menu handler'ından SONRA kayıt edilmeli.
    cm_chat_start callback'ini entry point olarak kullanır.
    """
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_start_chat, pattern="^cm_chat_start$"),
        ],
        states={
            CC_CHATTING: [
                # Metin mesajları
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_chat_message),
                # Çıkış butonu
                CallbackQueryHandler(cb_exit_chat, pattern="^cc_exit$"),
            ],
        },
        fallbacks=[
            CommandHandler("exit",   cmd_exit_chat),
            CommandHandler("cancel", cmd_exit_chat),
            CommandHandler("menu",   cmd_exit_chat),
            CallbackQueryHandler(
                cb_exit_chat,
                pattern="^(menu_dashboard|cm_panel)$",
            ),
        ],
        allow_reentry=True,
        per_message=False,
        name="coach_chat_conversation",
    )
