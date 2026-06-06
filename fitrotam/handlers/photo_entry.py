"""
handlers/photo_entry.py – İlerleme Fotoğrafı Deposu.

Ekran hiyerarşisi (tek mesaj üzerinde yaşar):
  [menu_photo] → Ana Panel
    ├─ [📸 Fotoğraf Yükle]  → Açı seç → Fotoğraf bekle → Kaydet → Panel
    ├─ [🖼 Öncesi/Sonrası]  → Mesaj dizisi (max 6 foto yan yana)
    ├─ [📋 Tüm Fotoğraflar] → Tarih listesi
    └─ [🗑 Fotoğraf Sil]    → Silme modu

Telegram fotoğraf depolama stratejisi:
  - Kullanıcı fotoğrafı gönderir → Telegram sunucusuna yüklenir.
  - Bot, Telegram'ın döndürdüğü en yüksek çözünürlüklü PhotoSize'ın
    file_id'sini alır ve Supabase'e kaydeder.
  - Gösterim gerektiğinde file_id ile send_photo çağrısı yapılır.
  - Depolama maliyeti: SIFIR (Telegram'ın kendi CDN'i).

Öncesi/Sonrası kolaj:
  - Her açı (ön/yan/arka) için en eski ve en yeni fotoğraflar çekilir.
  - Her çift ayrı bir caption ile gönderilir.
  - Aynı açıda sadece tek fotoğraf varsa "sadece ilk çekim" notu eklenir.

Callback namespace:
  ph_open         Ana panel
  ph_upload_start Yükleme moduna gir (açı seç)
  ph_angle_<x>    Açı seçildi (front|side|back)
  ph_compare      Öncesi/Sonrası göster
  ph_list         Tüm fotoğraf listesi
  ph_delete_mode  Silme modu
  ph_delete_<id>  Belirli fotoğrafı sil
"""
from __future__ import annotations

import logging
from datetime import date
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto,
)
from telegram.constants import ParseMode
from telegram.error import BadRequest, TelegramError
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
PH_AWAIT_ANGLE = 0   # Açı seçimi (callback)
PH_AWAIT_PHOTO = 1   # Fotoğraf bekleniyor (mesaj)

# ── context.user_data anahtarları ────────────────────────────────
_KEY_ANGLE = "ph_angle"   # Seçilen açı

# ── Sabitler ─────────────────────────────────────────────────────
ANGLE_LABELS = {
    "front": "Ön 🧍",
    "side":  "Yan 🧍‍♂️",
    "back":  "Arka 🔙",
}
ANGLE_EMOJIS = {"front": "🧍", "side": "↔️", "back": "🔙"}


# ════════════════════════════════════════════════════════════════
#  PANEL METİNLERİ & KLAVYELER
# ════════════════════════════════════════════════════════════════

def _main_panel_text(photo_count: int, last_date: str | None, first_name: str) -> str:
    last_str = f"\n  _Son çekim: {last_date}_" if last_date else "\n  _Henüz fotoğraf eklenmemiş._"
    return (
        f"╔═══════════════════════════╗\n"
        f"  📸 *İlerleme Fotoğrafları*  |  {first_name}\n"
        f"╚═══════════════════════════╝\n\n"
        f"  🗂 Toplam: *{photo_count} fotoğraf*{last_str}\n\n"
        f"  Fotoğrafların Telegram sunucularında güvenle\n"
        f"  saklanır. Hiçbir ücret ödemezsin.\n\n"
        f"──────────────────────────\n"
        f"_Ne yapmak istersin?_"
    )


def _main_panel_keyboard(has_photos: bool) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton("📸 Fotoğraf Yükle",      callback_data="ph_upload_start")],
    ]
    if has_photos:
        rows += [
            [InlineKeyboardButton("🖼 Öncesi / Sonrası",   callback_data="ph_compare")],
            [InlineKeyboardButton("📋 Tüm Fotoğraflar",    callback_data="ph_list_0")],
            [InlineKeyboardButton("🗑 Fotoğraf Sil",        callback_data="ph_delete_mode")],
        ]
    rows.append([InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")])
    return InlineKeyboardMarkup(rows)


def _angle_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🧍 Ön",  callback_data="ph_angle_front"),
         InlineKeyboardButton("↔️ Yan", callback_data="ph_angle_side"),
         InlineKeyboardButton("🔙 Arka", callback_data="ph_angle_back")],
        [InlineKeyboardButton("❌ İptal", callback_data="ph_open")],
    ])


def _back_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("⬅️ Geri",  callback_data="ph_open"),
        InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard"),
    ]])


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – ANA PANELİ RENDER ET
# ════════════════════════════════════════════════════════════════

async def _show_main_panel(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    toast: str = "",
) -> None:
    """DB'den güncel veri çekip ana paneli gönder/güncelle."""
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    name  = user.get("first_name", "Sporcu") if user else "Sporcu"

    count     = db.get_photo_count(tg_id)
    photos    = db.get_progress_photos(tg_id, limit=1)
    last_date = photos[0]["photo_date"] if photos else None

    text     = _main_panel_text(count, last_date, name)
    keyboard = _main_panel_keyboard(count > 0)

    query = update.callback_query
    if query:
        if toast: await query.answer(toast)
        else:     await query.answer()
        try:
            await query.edit_message_text(
                text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
            )
        except BadRequest as exc:
            if "not modified" not in str(exc).lower():
                await query.message.reply_text(
                    text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
                )
    elif update.message:
        await update.message.reply_text(
            text, parse_mode=ParseMode.MARKDOWN, reply_markup=keyboard
        )


# ════════════════════════════════════════════════════════════════
#  ADIM 1 – ANA PANEL AÇ
# ════════════════════════════════════════════════════════════════

async def cb_open_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    for k in (_KEY_ANGLE,): context.user_data.pop(k, None)
    await update.callback_query.answer()
    await _show_main_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  ADIM 2 – YÜKLEME BAŞLAT → AÇI SEÇ
# ════════════════════════════════════════════════════════════════

async def cb_upload_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        "📸 *Fotoğraf Yükle*\n\n"
        "Hangi açıdan çekildi?\n\n"
        "  🧍 *Ön* — kameraya dönük\n"
        "  ↔️ *Yan* — profilden\n"
        "  🔙 *Arka* — arkadan\n\n"
        "_İptal için ❌ butonuna bas._",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_angle_keyboard(),
    )
    return PH_AWAIT_ANGLE


# ════════════════════════════════════════════════════════════════
#  ADIM 3 – AÇI SEÇİLDİ → FOTOĞRAF BEKLE
# ════════════════════════════════════════════════════════════════

async def cb_angle_selected(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    angle = query.data.split("_")[-1]   # "ph_angle_front" → "front"
    if angle not in ANGLE_LABELS:
        await query.answer("Geçersiz açı.", show_alert=True)
        return PH_AWAIT_ANGLE

    context.user_data[_KEY_ANGLE] = angle
    label = ANGLE_LABELS[angle]

    await query.edit_message_text(
        f"📸 *{label}* açısı seçildi.\n\n"
        f"Şimdi fotoğrafı gönder!\n\n"
        f"💡 _İpucu: İyi aydınlatma, sabit duruş ve aynı mesafe_\n"
        f"_tutarsın, karşılaştırma daha anlamlı olur._\n\n"
        f"❌ İptal için /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return PH_AWAIT_PHOTO


# ════════════════════════════════════════════════════════════════
#  ADIM 4 – FOTOĞRAF GELDİ → KAYDET
# ════════════════════════════════════════════════════════════════

async def handle_photo_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Kullanıcının gönderdiği fotoğrafı file_id ile kaydeder."""
    tg_id = update.effective_user.id
    angle = context.user_data.pop(_KEY_ANGLE, "front")

    # Telegram'ın döndürdüğü en yüksek çözünürlüklü PhotoSize
    if not update.message.photo:
        await update.message.reply_text(
            "⚠️ Lütfen bir fotoğraf gönder (dosya değil, fotoğraf olarak)."
        )
        context.user_data[_KEY_ANGLE] = angle
        return PH_AWAIT_PHOTO

    best_photo = max(update.message.photo, key=lambda p: p.file_size or 0)
    file_id    = best_photo.file_id

    # Kilo notunu caption'dan çıkarmaya çalış (opsiyonel)
    caption    = (update.message.caption or "").strip()
    weight_kg: float | None = None
    if caption:
        try:
            weight_kg = float(caption.replace(",", ".").split()[0])
        except (ValueError, IndexError):
            pass

    try:
        db.save_progress_photo(
            telegram_id=tg_id,
            file_id=file_id,
            angle=angle,
            weight_kg=weight_kg,
            notes=caption,
        )
    except Exception as exc:
        logger.error("Fotoğraf kayıt hatası: %s", exc)
        await update.message.reply_text(
            "⚠️ Fotoğraf kaydedilemedi. Lütfen tekrar dene.",
            reply_markup=_back_keyboard(),
        )
        return ConversationHandler.END

    angle_label = ANGLE_LABELS.get(angle, angle)
    weight_str  = f"  ·  ⚖️ {weight_kg} kg" if weight_kg else ""
    today_str   = date.today().strftime("%d.%m.%Y")

    await update.message.reply_text(
        f"✅ *Fotoğraf kaydedildi!*\n\n"
        f"  📅 {today_str}  ·  {angle_label}{weight_str}\n\n"
        f"Tüm fotoğrafların güvenle saklanıyor. 💪",
        parse_mode=ParseMode.MARKDOWN,
        reply_markup=_back_keyboard(),
    )
    await _show_main_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  ÖNCESİ / SONRASI KOLAJ
# ════════════════════════════════════════════════════════════════

async def cb_compare(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Her açı için ilk ve son fotoğrafı yan yana mesaj serisi olarak gönderir.
    Telegram'da MediaGroup ile 2 fotoğraf bir arada gönderilebilir.
    """
    query = update.callback_query
    await query.answer("📸 Fotoğraflar yükleniyor…")
    tg_id = update.effective_user.id

    first_photos  = db.get_first_photos_by_angle(tg_id)
    latest_photos = db.get_latest_photos_by_angle(tg_id)

    if not first_photos and not latest_photos:
        await query.answer("Henüz fotoğraf yok.", show_alert=True)
        return ConversationHandler.END

    # Başlık mesajı
    try:
        await query.edit_message_text(
            "🖼 *Öncesi / Sonrası*\n\n"
            "_Her açı için ilk ve en güncel fotoğrafın_\n"
            "_karşılaştırması aşağıda geliyor…_",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_back_keyboard(),
        )
    except BadRequest:
        pass

    sent_any = False
    for angle, label in ANGLE_LABELS.items():
        before = first_photos.get(angle)
        after  = latest_photos.get(angle)

        if not before and not after:
            continue

        # Tek fotoğraf var (henüz ikinci çekim yok)
        if before and (not after or before["id"] == after.get("id")):
            caption = (
                f"{ANGLE_EMOJIS[angle]} *{label}*\n"
                f"📅 İlk çekim: {before['photo_date']}\n"
                f"_Henüz karşılaştırma için ikinci çekim yok._"
            )
            try:
                await update.effective_chat.send_photo(
                    photo=before["file_id"],
                    caption=caption,
                    parse_mode=ParseMode.MARKDOWN,
                )
                sent_any = True
            except TelegramError as exc:
                logger.warning("Tekli fotoğraf gönderilemedi (%s): %s", angle, exc)
            continue

        # İki fotoğraf var → MediaGroup
        before_cap = (
            f"{ANGLE_EMOJIS[angle]} *{label}* — ÖNCESİ\n"
            f"📅 {before['photo_date']}"
            + (f"  ·  ⚖️ {before['weight_kg']} kg" if before.get("weight_kg") else "")
        )
        after_cap = (
            f"{ANGLE_EMOJIS[angle]} *{label}* — SONRASI\n"
            f"📅 {after['photo_date']}"
            + (f"  ·  ⚖️ {after['weight_kg']} kg" if after.get("weight_kg") else "")
        )

        media_group = [
            InputMediaPhoto(
                media=before["file_id"],
                caption=before_cap,
                parse_mode=ParseMode.MARKDOWN,
            ),
            InputMediaPhoto(
                media=after["file_id"],
                caption=after_cap,
                parse_mode=ParseMode.MARKDOWN,
            ),
        ]

        try:
            await update.effective_chat.send_media_group(media=media_group)
            sent_any = True
        except TelegramError as exc:
            logger.warning("MediaGroup gönderilemedi (%s): %s", angle, exc)
            # Fallback: ikisini ayrı ayrı gönder
            for photo, cap in [(before, before_cap), (after, after_cap)]:
                try:
                    await update.effective_chat.send_photo(
                        photo=photo["file_id"], caption=cap,
                        parse_mode=ParseMode.MARKDOWN,
                    )
                    sent_any = True
                except TelegramError:
                    pass

    if not sent_any:
        await update.effective_chat.send_message(
            "⚠️ Fotoğraflar gönderilemedi. Lütfen tekrar dene.",
            reply_markup=_back_keyboard(),
        )

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  TÜM FOTOĞRAFLAR LİSTESİ (Sayfalandırılmış)
# ════════════════════════════════════════════════════════════════

_LIST_PAGE_SIZE = 5


async def cb_photo_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """
    Fotoğrafları tarih + açı bilgisiyle listeler. Her birine [🗑] butonu ekler.
    Sayfa: ph_list_<page_number>
    """
    query    = update.callback_query
    await query.answer()
    tg_id    = update.effective_user.id
    page     = int(query.data.split("_")[-1])   # "ph_list_0" → 0
    offset   = page * _LIST_PAGE_SIZE

    all_photos = db.get_progress_photos(tg_id, limit=100)
    total      = len(all_photos)
    page_photos = all_photos[offset: offset + _LIST_PAGE_SIZE]

    if not page_photos:
        await query.answer("Başka fotoğraf yok.", show_alert=True)
        return ConversationHandler.END

    # Metin
    lines = [f"📋 *Fotoğraf Listesi*  ({total} fotoğraf)\n"]
    for p in page_photos:
        angle_lbl = ANGLE_LABELS.get(p.get("angle", ""), p.get("angle", "?"))
        w_str     = f"  ⚖️ {p['weight_kg']}kg" if p.get("weight_kg") else ""
        lines.append(f"  📅 {p['photo_date']}  ·  {angle_lbl}{w_str}")

    text = "\n".join(lines)

    # Butonlar
    rows: list[list[InlineKeyboardButton]] = []
    for p in page_photos:
        angle_lbl = ANGLE_LABELS.get(p.get("angle", ""), "?")
        rows.append([
            InlineKeyboardButton(
                f"📅 {p['photo_date']} — {angle_lbl}", callback_data="ph_noop"
            ),
            InlineKeyboardButton("🗑", callback_data=f"ph_delete_{p['id']}"),
        ])

    # Sayfa nav
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ Önceki", callback_data=f"ph_list_{page-1}"))
    if offset + _LIST_PAGE_SIZE < total:
        nav.append(InlineKeyboardButton("▶️ Sonraki", callback_data=f"ph_list_{page+1}"))
    if nav:
        rows.append(nav)

    rows.append([
        InlineKeyboardButton("⬅️ Geri",      callback_data="ph_open"),
        InlineKeyboardButton("🏠 Ana Menü",  callback_data="menu_dashboard"),
    ])

    try:
        await query.edit_message_text(
            text, parse_mode=ParseMode.MARKDOWN, reply_markup=InlineKeyboardMarkup(rows)
        )
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            logger.warning("Photo list edit hatası: %s", exc)

    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  SİLME İŞLEMLERİ
# ════════════════════════════════════════════════════════════════

async def cb_delete_mode(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Silme modunu aç → listeye yönlendir (0. sayfa)."""
    query = update.callback_query
    await query.answer()
    query.data = "ph_list_0"
    return await cb_photo_list(update, context)


async def cb_delete_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """ph_delete_<id> → Fotoğrafı sil → listeyi güncelle."""
    query    = update.callback_query
    photo_id = int(query.data.split("_")[-1])
    tg_id    = update.effective_user.id

    db.delete_progress_photo(photo_id)

    # Listeyi güncelle (aynı sayfada)
    query.data = "ph_list_0"
    await _show_main_panel(update, context, toast="🗑 Fotoğraf silindi.")
    return ConversationHandler.END


async def cb_noop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  CANCEL
# ════════════════════════════════════════════════════════════════

async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY_ANGLE, None)
    await update.message.reply_text("❌ İptal edildi.")
    await _show_main_panel(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER TANIMI
# ════════════════════════════════════════════════════════════════

def get_photo_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_open_photo,    pattern="^menu_photo$"),
            CallbackQueryHandler(cb_open_photo,    pattern="^ph_open$"),
            CallbackQueryHandler(cb_upload_start,  pattern="^ph_upload_start$"),
            CallbackQueryHandler(cb_compare,       pattern="^ph_compare$"),
            CallbackQueryHandler(cb_photo_list,    pattern=r"^ph_list_\d+$"),
            CallbackQueryHandler(cb_delete_mode,   pattern="^ph_delete_mode$"),
            CallbackQueryHandler(cb_delete_photo,  pattern=r"^ph_delete_\d+$"),
            CallbackQueryHandler(cb_noop,          pattern="^ph_noop$"),
        ],
        states={
            PH_AWAIT_ANGLE: [
                CallbackQueryHandler(cb_angle_selected, pattern="^ph_angle_(front|side|back)$"),
                CallbackQueryHandler(cb_open_photo,     pattern="^ph_open$"),
            ],
            PH_AWAIT_PHOTO: [
                MessageHandler(filters.PHOTO, handle_photo_received),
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
        name="photo_conversation",
    )
