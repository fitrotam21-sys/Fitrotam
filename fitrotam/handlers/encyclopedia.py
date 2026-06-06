"""
handlers/encyclopedia.py – FitRotam Bilgi Dünyası navigasyon motoru.

Ekran hiyerarşisi (hepsi AYNI mesaj üzerinde edit_message ile yaşar):
  Ana Menü
    └─ [📚 Ansiklopedi]
         └─ Kategori Listesi   (cb_pattern: "enc_cat_list")
              └─ Makale Listesi  (cb_pattern: "enc_cat_<key>")
                   └─ Makale Sayfa 1  (cb_pattern: "enc_art_<cat>_<art>_0")
                        └─ Sayfa 2…   (cb_pattern: "enc_art_<cat>_<art>_1")

Buton kuralları:
  - Her ekranda daima "⬅️ Geri" (bir üst seviye) ve "🏠 Ana Menü" var.
  - Çok sayfalı makalelerde "▶️ Sonraki Sayfa" / "◀️ Önceki Sayfa" eklenir.
  - Telegram 4096 karakter sınırı: Sayfa içeriği bu sınır altında kalır.

Callback data formatı:
  enc_cat_list              → Kategori listesini göster
  enc_cat_<category_key>    → O kategorinin makale listesini göster
  enc_art_<cat>_<art>_<pg>  → Makale, sayfa numarası (0'dan başlar)
"""
from __future__ import annotations

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    ContextTypes,
    CallbackQueryHandler,
)

from data.encyclopedia import (
    CATEGORIES,
    get_articles,
    get_article,
    get_category,
    all_article_count,
)

logger = logging.getLogger(__name__)

# Telegram mesaj karakter sınırı
_MSG_LIMIT = 4000   # 4096'nın biraz altında güvenli bant


# ════════════════════════════════════════════════════════════════
#  KİLAVYE OLUŞTURUCULARI
# ════════════════════════════════════════════════════════════════

def _nav_row(back_data: str) -> list[InlineKeyboardButton]:
    """Standart alt navigasyon satırı."""
    return [
        InlineKeyboardButton("⬅️ Geri",     callback_data=back_data),
        InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard"),
    ]


def _category_keyboard() -> InlineKeyboardMarkup:
    """16 kategoriyi 2 sütunlu grid'e yerleştir."""
    rows: list[list[InlineKeyboardButton]] = []
    cats = CATEGORIES
    for i in range(0, len(cats), 2):
        row = []
        for cat in cats[i : i + 2]:
            label = f"{cat['emoji']} {cat['label']}"
            row.append(InlineKeyboardButton(label, callback_data=f"enc_cat_{cat['key']}"))
        rows.append(row)
    rows.append(_nav_row("menu_dashboard"))
    return InlineKeyboardMarkup(rows)


def _article_list_keyboard(category_key: str) -> InlineKeyboardMarkup:
    """Bir kategorinin makalelerini listeler."""
    articles = get_articles(category_key)
    rows: list[list[InlineKeyboardButton]] = []
    for art_key, art in articles.items():
        label = f"{art['emoji']} {art['title']}"
        cb    = f"enc_art_{category_key}_{art_key}_0"
        rows.append([InlineKeyboardButton(label, callback_data=cb)])
    rows.append(_nav_row("enc_cat_list"))
    return InlineKeyboardMarkup(rows)


def _article_nav_keyboard(
    category_key: str,
    article_key:  str,
    page_idx:     int,
    total_pages:  int,
) -> InlineKeyboardMarkup:
    """Makale içi navigasyon: sayfa ileri/geri + geri/ana menü."""
    rows: list[list[InlineKeyboardButton]] = []

    # Sayfa ileri/geri satırı
    page_row = []
    if page_idx > 0:
        page_row.append(InlineKeyboardButton(
            "◀️ Önceki",
            callback_data=f"enc_art_{category_key}_{article_key}_{page_idx - 1}",
        ))
    if page_idx < total_pages - 1:
        page_row.append(InlineKeyboardButton(
            "▶️ Devam",
            callback_data=f"enc_art_{category_key}_{article_key}_{page_idx + 1}",
        ))
    if page_row:
        rows.append(page_row)

    # Alt navigasyon
    rows.append(_nav_row(f"enc_cat_{category_key}"))
    return InlineKeyboardMarkup(rows)


# ════════════════════════════════════════════════════════════════
#  METİN OLUŞTURUCULARI
# ════════════════════════════════════════════════════════════════

def _category_list_text() -> str:
    total = all_article_count()
    return (
        "📚 *FİTROTAM BİLGİ DÜNYASI*\n\n"
        f"_Toplam {total} bilimsel makale, 16 kategori._\n"
        "_Bir kategori seç:_\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━"
    )


def _article_list_text(category_key: str) -> str:
    cat  = get_category(category_key)
    arts = get_articles(category_key)
    if not cat:
        return "❓ Kategori bulunamadı."
    header = f"{cat['emoji']} *{cat['label']}*\n\n"
    lines  = [f"  {a['emoji']} {a['title']}" for a in arts.values()]
    return header + "\n".join(lines) + "\n\n_Makale seç:_"


def _article_page_text(
    category_key: str,
    article_key:  str,
    page_idx:     int,
) -> str | None:
    art = get_article(category_key, article_key)
    if not art:
        return None
    pages = art["pages"]
    if page_idx >= len(pages):
        return None

    content = pages[page_idx]
    total   = len(pages)

    # Sayfa numarası (çok sayfalıysa)
    page_indicator = f"\n\n_Sayfa {page_idx + 1} / {total}_" if total > 1 else ""

    full = content + page_indicator
    # Güvenlik: 4000 karakteri geç uyarısı
    if len(full) > _MSG_LIMIT:
        logger.warning(
            "Ansiklopedi sayfası %d karakter ile sınırı aşıyor: %s/%s",
            len(full), category_key, article_key,
        )
        full = full[:_MSG_LIMIT] + "\n…_(metin kırpıldı)_"
    return full


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – MESAJ DÜZENLEME
# ════════════════════════════════════════════════════════════════

async def _edit(
    query,
    text:     str,
    keyboard: InlineKeyboardMarkup,
) -> None:
    try:
        await query.edit_message_text(
            text,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=keyboard,
        )
    except BadRequest as exc:
        if "not modified" not in str(exc).lower():
            logger.warning("Ansiklopedi edit hatası: %s", exc)


# ════════════════════════════════════════════════════════════════
#  CALLBACK HANDLER'LAR
# ════════════════════════════════════════════════════════════════

async def cb_open_encyclopedia(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ana menüden '📚 Ansiklopedi' tıklandı → Kategori listesini göster."""
    query = update.callback_query
    await query.answer()
    await _edit(query, _category_list_text(), _category_keyboard())


async def cb_category_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """'enc_cat_list' callback → Kategori listesine dön."""
    query = update.callback_query
    await query.answer()
    await _edit(query, _category_list_text(), _category_keyboard())


async def cb_show_category(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    'enc_cat_<key>' callback → O kategorinin makale listesini göster.
    """
    query        = update.callback_query
    await query.answer()
    category_key = query.data[len("enc_cat_"):]   # prefix'i kaldır

    text     = _article_list_text(category_key)
    keyboard = _article_list_keyboard(category_key)
    await _edit(query, text, keyboard)


async def cb_show_article(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    'enc_art_<cat>_<art>_<page>' callback → Makale sayfasını göster.

    Callback data ayrıştırma:
      "enc_art_supplements_creatine_0"
      prefix = "enc_art_"
      remainder = "supplements_creatine_0"
      → son "_N" sayfa indeksi, öncesi cat + art key'i
      Dikkat: category ve article key'leri içinde '_' olabilir (ör: "preworkout").
      Çözüm: sondan böl — rsplit("_", 2)
    """
    query = update.callback_query
    await query.answer()

    remainder = query.data[len("enc_art_"):]
    # "supplements_creatine_0" → ["supplements", "creatine", "0"]
    # "training_progressive_overload_1" → ["training_progressive", "overload", "1"]  ← Yanlış!
    # Doğru: Önce son "_N"i kopar, sonra kalan ilk "_" ile böl
    try:
        parts      = remainder.rsplit("_", 1)   # ["supplements_creatine", "0"]
        page_idx   = int(parts[1])
        cat_art    = parts[0]                   # "supplements_creatine"
        # category_key = ilk segment, article_key = kalan
        cat_art_parts = cat_art.split("_", 1)  # ["supplements", "creatine"]
        category_key  = cat_art_parts[0]
        article_key   = cat_art_parts[1]
    except (IndexError, ValueError) as exc:
        logger.error("Ansiklopedi callback ayrıştırma hatası: %s – %s", query.data, exc)
        await query.answer("❓ Geçersiz callback.", show_alert=True)
        return

    art = get_article(category_key, article_key)
    if not art:
        await query.answer("❓ Makale bulunamadı.", show_alert=True)
        return

    text = _article_page_text(category_key, article_key, page_idx)
    if text is None:
        await query.answer("❓ Sayfa bulunamadı.", show_alert=True)
        return

    total_pages = len(art["pages"])
    keyboard    = _article_nav_keyboard(category_key, article_key, page_idx, total_pages)
    await _edit(query, text, keyboard)


# ════════════════════════════════════════════════════════════════
#  HANDLER LİSTESİ
# ════════════════════════════════════════════════════════════════

def get_encyclopedia_handlers() -> list:
    """
    bot.py'da  for h in get_encyclopedia_handlers(): app.add_handler(h)
    """
    return [
        # Ana menü butonu
        CallbackQueryHandler(cb_open_encyclopedia, pattern="^menu_encyclopedia$"),
        # Kategori listesine dön
        CallbackQueryHandler(cb_category_list,     pattern="^enc_cat_list$"),
        # Kategori seçimi — "enc_cat_" ile başlayan ama "enc_cat_list" olmayan
        CallbackQueryHandler(cb_show_category,     pattern=r"^enc_cat_(?!list$).+"),
        # Makale sayfası
        CallbackQueryHandler(cb_show_article,      pattern=r"^enc_art_.+_\d+$"),
    ]
