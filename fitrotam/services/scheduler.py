"""
services/scheduler.py – FitRotam Akıllı Hatırlatıcı Motoru.

Teknoloji: APScheduler (AsyncIOScheduler) – python-telegram-bot'un
event loop'unda çalışır, ayrı thread veya process gerektirmez.

Çalışma prensibi:
  ┌─────────────────────────────────────────────────────────┐
  │  Her dakika:  _tick()  çağrılır                         │
  │    → DB'den aktif su hatırlatıcılarını çek               │
  │    → Her kullanıcı için:                                 │
  │        1. DND kontrolü (uyku penceresinde mi?)           │
  │        2. Saat eşleşmesi (reminder_time == şu an?)       │
  │        3. Bugün yeterli su içildi mi? (hedefin %90'ı)    │
  │        4. Koşullar geçerliyse bildirim gönder            │
  └─────────────────────────────────────────────────────────┘

DND (Do Not Disturb) Akıllı Kilit:
  - Kullanıcı uyku saatlerini profilinde ayarlar.
    (onboarding → sleep_start, sleep_end alanları)
  - Bot bu zaman diliminde ASLA bildirim göndermez.
  - Uyku saatleri gece yarısını geçebilir: 23:00 → 07:00

Bildirim Mesajları:
  - Koç aktifse → koç karakterine göre renklendirilmiş metin
  - Koç yoksa → genel motivasyonel metin
  - Hedef %90+ doluysa → tebrik mesajı, hatırlatmadan vazgeç

Güvenlik:
  - Tek kullanıcıya aynı dakika içinde tekrar gönderme
    (_sent_this_minute set ile korunur)
  - DB hatası bildirimi engellemez (try/except – log yeter)
  - Bot henüz başlamadıysa scheduler başlatılmaz
"""
from __future__ import annotations

import logging
from datetime import datetime, time as dtime
from typing import TYPE_CHECKING

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

if TYPE_CHECKING:
    from telegram.ext import Application

from database import db

logger = logging.getLogger(__name__)

# ── Aynı dakika içinde tekrar gönderme koruması ─────────────────
_sent_this_minute: set[int] = set()   # {telegram_id, …}


# ════════════════════════════════════════════════════════════════
#  BİLDİRİM METİNLERİ
# ════════════════════════════════════════════════════════════════

# Koça göre su mesajları: {karakter: [mesaj listesi]}
_WATER_MESSAGES: dict[str, list[str]] = {
    "demir": [
        "💧 Dur bir dakika! Su içmeyi ihmal etme, performansın düşer!",
        "💧 Vücut %60 su. Eksik bırakma — bir bardak şimdi!",
        "💧 Bahane yok! Şu an kalk, bir bardak su iç. Kaslar suya ihtiyaç duyuyor.",
        "💧 Dehidrasyon konsantrasyonu bozar. Su iç, odaklan!",
    ],
    "maya": [
        "💧 Kendine iyi bak, sevgilim! Bir bardak su içmeyi unutma 🌸",
        "💧 Vücudun sana teşekkür edecek! Küçük bir molada su iç 💙",
        "💧 Susadığında fark etmek geç olabilir — şimdiden bir yudum al 🌊",
        "💧 Bugün kendine güzel bir şey yap: bol bol su iç ✨",
    ],
    "bilge": [
        "💧 Hafif dehidrasyon bile bilişsel performansı %5 düşürür. Su içme vakti.",
        "💧 Metabolik süreçler için optimal hidrasyon şart. Günlük hedefin takibinde kal.",
        "💧 Kas protein sentezi su olmadan yavaşlar. Şimdi bir bardak al.",
        "💧 Hidrasyonu sürdürmek, sonrasında telafi etmekten çok daha verimlidir.",
    ],
    "default": [
        "💧 Su içmeyi unutma! Hedefe doğru ilerle.",
        "💧 Bir bardak su — küçük adım, büyük fark. Hadi! 🏋️",
        "💧 Vücudunu dinle. Şimdi su içme zamanı!",
        "💧 Sağlıklı alışkanlıklar küçük hatırlatmalarla oluşur. Bir bardak su! 💪",
    ],
}

# Hedef tamamlanınca gönderilen tebrik mesajı
_GOAL_COMPLETE_MSG = (
    "🏆 *Süper!* Bugünkü su hedefini tamamladın!\n"
    "_Harika bir alışkanlık — yarın da devam!_ 💪"
)


def _pick_message(coach_character: str | None, telegram_id: int) -> str:
    """Koç karakterine ve telegram_id'ye göre (rotasyon) mesaj seç."""
    char     = coach_character if coach_character in _WATER_MESSAGES else "default"
    msgs     = _WATER_MESSAGES[char]
    idx      = (telegram_id // 7 + datetime.now().hour) % len(msgs)
    return msgs[idx]


# ════════════════════════════════════════════════════════════════
#  DND KONTROL MANTIĞI
# ════════════════════════════════════════════════════════════════

def _parse_time_str(t: str | None) -> dtime | None:
    """'HH:MM:SS' veya 'HH:MM' → datetime.time"""
    if not t:
        return None
    try:
        parts = str(t).split(":")
        return dtime(int(parts[0]), int(parts[1]))
    except Exception:
        return None


def is_in_dnd(
    now_time:    dtime,
    sleep_start: dtime | None,
    sleep_end:   dtime | None,
) -> bool:
    """
    now_time, uyku penceresinde mi?

    İki senaryo:
      A) Gece yarısını GEÇMİYOR: sleep_start < sleep_end
         Örn: 01:00 – 07:00
         DND: start <= now < end

      B) Gece yarısını GEÇİYOR: sleep_start > sleep_end
         Örn: 23:00 – 07:00
         DND: now >= start  VEYA  now < end
    """
    if sleep_start is None or sleep_end is None:
        return False   # Uyku saati ayarlanmamışsa DND yok

    if sleep_start < sleep_end:
        # Senaryo A
        return sleep_start <= now_time < sleep_end
    else:
        # Senaryo B (gece yarısını geçen pencere)
        return now_time >= sleep_start or now_time < sleep_end


def is_reminder_time_match(reminder_time_str: str, now: datetime, tolerance_min: int = 1) -> bool:
    """
    reminder_time_str ("HH:MM" veya "HH:MM:SS") şu anki saatle eşleşiyor mu?
    APScheduler dakikada bir çalıştığından 1 dakikalık tolerans yeterli.
    """
    rt = _parse_time_str(reminder_time_str)
    if rt is None:
        return False
    now_t = now.time().replace(second=0, microsecond=0)
    rt_normalized = rt.replace(second=0, microsecond=0)
    delta = abs(
        (now_t.hour * 60 + now_t.minute) - (rt_normalized.hour * 60 + rt_normalized.minute)
    )
    return delta <= tolerance_min


# ════════════════════════════════════════════════════════════════
#  SCHEDULER TICK (Her dakika çalışır)
# ════════════════════════════════════════════════════════════════

async def _weekly_checkin_tick(app: "Application") -> None:
    """Her Pazar 09:00'da tüm onboarding tamamlamış kullanıcılara check-in hatırlatıcısı gönderir."""
    from handlers.checkin_entry import send_checkin_reminder
    try:
        res = (
            db.get_client()
            .table("users")
            .select("telegram_id")
            .eq("onboarding_done", True)
            .execute()
        )
        for row in (res.data or []):
            await send_checkin_reminder(app, row["telegram_id"])
    except Exception as exc:
        logger.error("Haftalık check-in tick hatası: %s", exc)


async def _tick(app: "Application") -> None:
    """
    Her dakika tetiklenir. Tüm aktif su hatırlatıcılarını tarar.
    """
    global _sent_this_minute
    now = datetime.now()

    # Yeni dakika başında koruma setini temizle
    if now.second < 10:
        _sent_this_minute.clear()

    users = db.get_all_users_with_water_reminders()
    if not users:
        return

    for row in users:
        tg_id          = row["telegram_id"]
        reminder_time  = row.get("reminder_time", "")
        sleep_start    = _parse_time_str(row.get("sleep_start"))
        sleep_end      = _parse_time_str(row.get("sleep_end"))
        first_name     = row.get("first_name", "Sporcu")

        # ── 1. Tekrar gönderme koruması ──────────────────────────
        if tg_id in _sent_this_minute:
            continue

        # ── 2. Saat eşleşmesi ────────────────────────────────────
        if not is_reminder_time_match(reminder_time, now):
            continue

        # ── 3. DND kontrolü ──────────────────────────────────────
        if is_in_dnd(now.time(), sleep_start, sleep_end):
            logger.debug(
                "DND aktif – %d kullanıcısına bildirim gönderilmedi (%s)",
                tg_id, reminder_time,
            )
            continue

        # ── 4. Günlük su durumu kontrolü ─────────────────────────
        try:
            user = db.get_user(tg_id)
            log  = db.get_or_create_daily_log(tg_id)

            water_ml   = int(log.get("water_ml", 0)   or 0)
            water_goal = int(user.get("water_goal_ml", 2500) or 2500) if user else 2500

            # Hedef %90+ tamamlanmışsa → tebrik mesajı gönder ve bu saat için atla
            if water_goal > 0 and (water_ml / water_goal) >= 0.90:
                if water_ml >= water_goal:   # Sadece tam tamamlandığında tebrik
                    await app.bot.send_message(
                        chat_id=tg_id,
                        text=_GOAL_COMPLETE_MSG,
                        parse_mode="Markdown",
                    )
                _sent_this_minute.add(tg_id)
                continue

            # ── 5. Bildirim metni ─────────────────────────────────
            coach_char = user.get("coach_character") if (user and user.get("coach_enabled")) else None
            msg_body   = _pick_message(coach_char, tg_id)

            # Mevcut durum özeti (mini bar)
            from utils.ui import colored_bar, format_water
            bar = colored_bar(water_ml, water_goal, length=8)
            pct = round(water_ml / water_goal * 100) if water_goal > 0 else 0

            full_msg = (
                f"{msg_body}\n\n"
                f"📊 Bugün: `{format_water(water_ml)}` / `{format_water(water_goal)}`\n"
                f"{bar}  {pct}%"
            )

            await app.bot.send_message(
                chat_id=tg_id,
                text=full_msg,
                parse_mode="Markdown",
            )
            _sent_this_minute.add(tg_id)
            logger.info("Su bildirimi gönderildi → %d (%s)", tg_id, reminder_time)

        except Exception as exc:
            logger.error("Bildirim gönderilemedi (user %d): %s", tg_id, exc)


# ════════════════════════════════════════════════════════════════
#  SCHEDULER BAŞLATMA / DURDURMA
# ════════════════════════════════════════════════════════════════

_scheduler: AsyncIOScheduler | None = None


def setup_scheduler(app: "Application") -> AsyncIOScheduler:
    """
    bot.py içinde Application.post_init hook'una veya
    app.run_polling başlamadan önce çağrılır.

    Kullanım (bot.py):
        from services.scheduler import setup_scheduler
        scheduler = setup_scheduler(app)
        scheduler.start()
    """
    global _scheduler
    if _scheduler and _scheduler.running:
        return _scheduler

    _scheduler = AsyncIOScheduler(timezone="Europe/Istanbul")

    # Her dakika 0. saniyede çalış: cron "* * * * *"
    _scheduler.add_job(
        func=_tick,
        trigger=CronTrigger(minute="*", second=0),
        args=[app],
        id="water_reminder_tick",
        replace_existing=True,
        max_instances=1,
        misfire_grace_time=30,
    )

    # Her Pazar 09:00 — haftalık check-in hatırlatıcısı
    _scheduler.add_job(
        func=_weekly_checkin_tick,
        trigger=CronTrigger(day_of_week="sun", hour=9, minute=0),
        args=[app],
        id="weekly_checkin_reminder",
        replace_existing=True,
        max_instances=1,
        misfire_grace_time=300,
    )

    logger.info("✅ FitRotam Scheduler kuruldu (timezone: Europe/Istanbul).")
    return _scheduler


def shutdown_scheduler() -> None:
    """Uygulama kapatılırken çağrılır."""
    global _scheduler
    if _scheduler and _scheduler.running:
        _scheduler.shutdown(wait=False)
        logger.info("Scheduler durduruldu.")
