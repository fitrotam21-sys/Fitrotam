"""
handlers/reminders_menu.py – Hatırlatıcı Yönetim Paneli.

Panel yapısı (tek mesaj üzerinde yaşar):
  ╔══════════════════════════╗
    🔔 Hatırlatıcılar | Ahmet
  ╚══════════════════════════╝

  💧 Su Hatırlatıcısı
     🔔 Aktif  ·  Her 2 saatte  [🔕 Kapat]  [✏️ Sıklık]
  
  💊 D3 Vitamini Hatırlatıcısı
     🔔 Aktif  ·  09:00  [🔕 Kapat]
  
  📅 Check-In Hatırlatıcısı
     🔕 Pasif  [🔔 Aç]

  [➕ Yeni Hatırlatıcı]  [🏠 Ana Menü]

Callback namespace:
  rm_open                 Ana panel
  rm_toggle_water         Su hatırlatıcısını aç/kapat
  rm_toggle_checkin       Check-in hatırlatıcısını aç/kapat
  rm_toggle_supp_<id>     Takviye hatırlatıcısını aç/kapat
  rm_interval_water       Su aralığını değiştir
  rm_add_start            Yeni özel hatırlatıcı ekle (ConversationHandler)
  rm_sleep_start          Uyku/DND saatlerini güncelle
"""
from __future__ import annotations

import logging
from datetime import time as dtime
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
from handlers.water_entry import (
    _is_in_dnd,
    _upsert_timed_reminder,
    handle_reminder_time as _water_reminder_time,
)

logger = logging.getLogger(__name__)

# ── ConversationHandler durumları ────────────────────────────────
RM_AWAIT_INTERVAL  = 0   # Su aralık değişimi
RM_AWAIT_SLEEP_S   = 1   # Uyku başlangıç saati
RM_AWAIT_SLEEP_E   = 2   # Uyku bitiş saati

_KEY_SLEEP_S = "rm_sleep_start"


# ════════════════════════════════════════════════════════════════
#  PANEL VERİ TOPLAMA
# ════════════════════════════════════════════════════════════════

def _gather_reminder_status(telegram_id: int, user: dict) -> dict:
    """
    DB'den hatırlatıcı durumunu toplar.
    Dönen yapı:
      {
        "water":   {"active": bool, "times": [str, ...]},
        "checkin": {"active": bool},
        "supps":   [{"id": int, "name": str, "time": str, "active": bool}],
        "sleep":   {"start": str|None, "end": str|None},
      }
    """
    reminders  = db.get_active_reminders(telegram_id)
    all_reminders_raw = _get_all_reminders_including_inactive(telegram_id)
    supplements = db.get_user_supplements(telegram_id)

    water_times  = [r["reminder_time"] for r in reminders if r["reminder_type"] == "water"]
    water_active = len(water_times) > 0

    checkin_active = any(r["reminder_type"] == "checkin" for r in reminders)

    supp_status = []
    for s in supplements:
        if not s.get("reminder_time"):
            continue
        # Bu takviyes için aktif reminder var mı?
        active = any(
            r["reminder_type"] == "supplement"
            and str(s.get("id")) in (r.get("message_override") or "")
            for r in reminders
        )
        supp_status.append({
            "id":     s["id"],
            "name":   s["name"],
            "time":   s["reminder_time"],
            "dose":   s.get("dose", ""),
            "active": active,
        })

    sleep_start = user.get("sleep_start")
    sleep_end   = user.get("sleep_end")

    return {
        "water":   {"active": water_active, "times": water_times},
        "checkin": {"active": checkin_active},
        "supps":   supp_status,
        "sleep":   {"start": sleep_start, "end": sleep_end},
    }


def _get_all_reminders_including_inactive(telegram_id: int) -> list[dict]:
    """Aktif ve pasif tüm hatırlatıcıları döner (panel için)."""
    try:
        res = (
            db.get_client()
            .table("reminders")
            .select("*")
            .eq("telegram_id", telegram_id)
            .execute()
        )
        return res.data
    except Exception:
        return []


# ════════════════════════════════════════════════════════════════
#  PANEL METNİ & KLAVYESİ
# ════════════════════════════════════════════════════════════════

def _panel_text(status: dict, first_name: str) -> str:
    water   = status["water"]
    checkin = status["checkin"]
    supps   = status["supps"]
    sleep   = status["sleep"]

    lines = [
        f"╔═══════════════════════════╗",
        f"  🔔 *Hatırlatıcı Yönetimi*  |  {first_name}",
        f"╚═══════════════════════════╝\n",
    ]

    # ── Su ──────────────────────────────────────────────────────
    if water["active"]:
        times_str = ", ".join(water["times"][:3])
        if len(water["times"]) > 3:
            times_str += f" +{len(water['times'])-3}"
        lines.append(f"💧 *Su Hatırlatıcısı*")
        lines.append(f"  🔔 Aktif  ·  _{times_str}_")
    else:
        lines.append(f"💧 *Su Hatırlatıcısı*")
        lines.append(f"  🔕 _Pasif_")

    lines.append("")

    # ── Check-in ─────────────────────────────────────────────────
    ci_icon = "🔔 Aktif  ·  _Her Pazar 09:00_" if checkin["active"] else "🔕 _Pasif_"
    lines.append(f"📅 *Haftalık Check-In*")
    lines.append(f"  {ci_icon}")
    lines.append("")

    # ── Takviye hatırlatıcıları ──────────────────────────────────
    if supps:
        lines.append(f"💊 *Takviye Hatırlatıcıları*")
        for s in supps:
            icon = "🔔" if s["active"] else "🔕"
            dose_str = f"  ·  _{s['dose']}_" if s["dose"] else ""
            lines.append(f"  {icon} {s['name']}{dose_str}  ·  {s['time']}")
        lines.append("")

    # ── DND / Uyku ───────────────────────────────────────────────
    s_start = sleep.get("start") or "—"
    s_end   = sleep.get("end")   or "—"
    lines.append(f"🔒 *Akıllı Kilit (DND)*")
    lines.append(f"  😴 Uyku: *{s_start}* → *{s_end}*")
    lines.append(f"  _Bu saatler arası bildirim gönderilmez._\n")
    lines.append("──────────────────────────")
    lines.append("_Butona bas, hatırlatıcını yönet:_")

    return "\n".join(lines)


def _panel_keyboard(status: dict) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []

    # ── Su toggle + aralık değiştir ─────────────────────────────
    water = status["water"]
    if water["active"]:
        rows.append([
            InlineKeyboardButton("💧 🔕 Su Kapat",     callback_data="rm_toggle_water_off"),
            InlineKeyboardButton("✏️ Aralık Değiştir", callback_data="rm_interval_water"),
        ])
    else:
        rows.append([
            InlineKeyboardButton("💧 🔔 Su Aç",        callback_data="rm_interval_water"),
        ])

    # ── Check-in toggle ──────────────────────────────────────────
    ci = status["checkin"]
    if ci["active"]:
        rows.append([InlineKeyboardButton(
            "📅 🔕 Check-In Kapat", callback_data="rm_toggle_checkin_off"
        )])
    else:
        rows.append([InlineKeyboardButton(
            "📅 🔔 Check-In Aç", callback_data="rm_toggle_checkin_on"
        )])

    # ── DND güncelle ─────────────────────────────────────────────
    rows.append([InlineKeyboardButton(
        "🔒 DND / Uyku Saatlerini Güncelle", callback_data="rm_sleep_start"
    )])

    rows.append([InlineKeyboardButton("🏠 Ana Menü", callback_data="menu_dashboard")])
    return InlineKeyboardMarkup(rows)


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – PANEL YENİLE
# ════════════════════════════════════════════════════════════════

async def _refresh(update: Update, context: ContextTypes.DEFAULT_TYPE, toast: str = "") -> None:
    query = update.callback_query
    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)
    if not user:
        return
    name   = user.get("first_name", "Sporcu")
    status = _gather_reminder_status(tg_id, user)
    text   = _panel_text(status, name)
    kb     = _panel_keyboard(status)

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
#  CALLBACKS – AÇIŞ & TOGGLE'LAR
# ════════════════════════════════════════════════════════════════

async def cb_open(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.callback_query.answer()
    await _refresh(update, context)
    return ConversationHandler.END


async def cb_water_off(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_id = update.effective_user.id
    db.deactivate_reminder(tg_id, "water")
    await _refresh(update, context, "🔕 Su hatırlatıcısı kapatıldı.")
    return ConversationHandler.END


async def cb_checkin_on(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_id = update.effective_user.id
    db.upsert_reminder(tg_id, "checkin", "09:00")
    await _refresh(update, context, "🔔 Check-in hatırlatıcısı açıldı!")
    return ConversationHandler.END


async def cb_checkin_off(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    tg_id = update.effective_user.id
    db.deactivate_reminder(tg_id, "checkin")
    await _refresh(update, context, "🔕 Check-in hatırlatıcısı kapatıldı.")
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  SU ARALIĞI DEĞİŞTİR
# ════════════════════════════════════════════════════════════════

async def cb_interval_water(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.edit_message_text(
        "💧 *Su Hatırlatıcısı — Aralık*\n\n"
        "Kaç saatte bir hatırlatalım? *(1–8 arası)*\n"
        "_Örnek: 2 → her 2 saatte bir_\n\n"
        "❌ İptal: /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return RM_AWAIT_INTERVAL


async def handle_water_interval(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Su aralığını işle — water_entry.handle_reminder_time mantığını yeniden kullan."""
    text = update.message.text.strip()
    try:
        interval_h = int(text)
        if not (1 <= interval_h <= 8):
            raise ValueError
    except ValueError:
        await update.message.reply_text("⚠️ 1 ile 8 arasında bir sayı gir.")
        return RM_AWAIT_INTERVAL

    tg_id = update.effective_user.id
    user  = db.get_user(tg_id)

    # Uyku sınırlarını al
    def _h(t) -> int:
        try: return int(str(t)[:2])
        except Exception: return 0

    sleep_start_h = _h(user.get("sleep_start")) if user and user.get("sleep_start") else 23
    sleep_end_h   = _h(user.get("sleep_end"))   if user and user.get("sleep_end")   else 7

    # Eski su hatırlatıcılarını temizle, yenilerini yaz
    db.deactivate_reminder(tg_id, "water")
    h = sleep_end_h
    slots = 0
    while slots < 12:
        if not _is_in_dnd(h, sleep_start_h, sleep_end_h):
            _upsert_timed_reminder(tg_id, "water", f"{h:02d}:00")
            slots += 1
        h = (h + interval_h) % 24
        if h == sleep_end_h:
            break

    await update.message.reply_text(
        f"✅ Her *{interval_h} saatte bir* su hatırlatıcısı kuruldu! 💧\n"
        f"_(DND saatlerinde bildirim gönderilmez)_",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _refresh(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  DND / UYKU SAATİ GÜNCELLE
# ════════════════════════════════════════════════════════════════

def _parse_h(text: str) -> str | None:
    """HH veya HH:MM → 'HH:MM', geçersizse None."""
    try:
        parts = text.strip().replace(".", ":").split(":")
        h, m  = int(parts[0]), int(parts[1]) if len(parts) > 1 else 0
        if 0 <= h <= 23 and 0 <= m <= 59:
            return f"{h:02d}:{m:02d}"
    except Exception:
        pass
    return None


async def cb_sleep_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    context.user_data.pop(_KEY_SLEEP_S, None)
    await query.edit_message_text(
        "🔒 *DND / Uyku Saatlerini Güncelle*\n\n"
        "Bu saatler arasında bildirim gönderilmez.\n\n"
        "⏰ *Yatış saatin?* _(örn: 23 veya 23:30)_\n\n"
        "❌ /cancel",
        parse_mode=ParseMode.MARKDOWN,
    )
    return RM_AWAIT_SLEEP_S


async def handle_sleep_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    parsed = _parse_h(update.message.text)
    if not parsed:
        await update.message.reply_text("⚠️ Geçersiz saat. Örn: 23 veya 22:30")
        return RM_AWAIT_SLEEP_S
    context.user_data[_KEY_SLEEP_S] = parsed
    await update.message.reply_text(
        f"✅ Yatış: *{parsed}*\n\n⏰ *Kalkış saatin?* _(örn: 7 veya 07:30)_",
        parse_mode=ParseMode.MARKDOWN,
    )
    return RM_AWAIT_SLEEP_E


async def handle_sleep_end(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    parsed = _parse_h(update.message.text)
    if not parsed:
        await update.message.reply_text("⚠️ Geçersiz saat. Örn: 7 veya 07:30")
        return RM_AWAIT_SLEEP_E
    sleep_start = context.user_data.pop(_KEY_SLEEP_S, "23:00")
    tg_id       = update.effective_user.id
    db.update_user(tg_id, sleep_start=sleep_start, sleep_end=parsed)
    await update.message.reply_text(
        f"✅ *DND güncellendi!*\n\n"
        f"  😴 Uyku: *{sleep_start}* → *{parsed}*\n"
        f"  🔒 Bu saatler arası hiçbir bildirim gönderilmeyecek.",
        parse_mode=ParseMode.MARKDOWN,
    )
    await _refresh(update, context)
    return ConversationHandler.END


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop(_KEY_SLEEP_S, None)
    await update.message.reply_text("❌ İptal edildi.")
    await _refresh(update, context)
    return ConversationHandler.END


# ════════════════════════════════════════════════════════════════
#  HANDLER
# ════════════════════════════════════════════════════════════════

def get_reminders_handler() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(cb_open,           pattern="^menu_reminders$"),
            CallbackQueryHandler(cb_water_off,      pattern="^rm_toggle_water_off$"),
            CallbackQueryHandler(cb_checkin_on,     pattern="^rm_toggle_checkin_on$"),
            CallbackQueryHandler(cb_checkin_off,    pattern="^rm_toggle_checkin_off$"),
            CallbackQueryHandler(cb_interval_water, pattern="^rm_interval_water$"),
            CallbackQueryHandler(cb_sleep_start,    pattern="^rm_sleep_start$"),
        ],
        states={
            RM_AWAIT_INTERVAL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_water_interval),
                CommandHandler("cancel", cmd_cancel),
            ],
            RM_AWAIT_SLEEP_S: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_sleep_start),
                CommandHandler("cancel", cmd_cancel),
            ],
            RM_AWAIT_SLEEP_E: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_sleep_end),
                CommandHandler("cancel", cmd_cancel),
            ],
        },
        fallbacks=[
            CommandHandler("cancel", cmd_cancel),
            CallbackQueryHandler(lambda u, c: ConversationHandler.END, pattern="^menu_dashboard$"),
        ],
        allow_reentry=True,
        per_message=False,
        name="reminders_conversation",
    )
