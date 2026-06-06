"""
utils/ui.py – FitRotam görsel katmanı.

İçerik:
  - progress_bar()      : [██████░░░░] biçimli şık bar
  - colored_bar()       : Doluluk oranına göre 3 renk tonu (emoji bazlı)
  - macro_line()        : Tek satır makro özeti (bar + değer + hedef)
  - supplement_block()  : ✅/❌ takviye listesi
  - build_dashboard()   : Tüm bileşenleri birleştiren ana panel
  - onboarding_header() : 🟠🟠⚪⚪ ilerleme çubuğu
  - format_sleep()      : 7.5 → "7s 30dk"
  - motivational_note() : Günün ilerlemesine göre otomatik motivasyon notu
"""
from __future__ import annotations

from datetime import datetime


# ════════════════════════════════════════════════════════════════
#  ETİKET HARİTALARI
# ════════════════════════════════════════════════════════════════

GOAL_LABELS = {
    "lose_weight":    "Yağ Yakımı 🔥",
    "gain_muscle":    "Kas Kazanımı 💪",
    "body_recomp":    "Body Recomp ⚖️",
    "maintenance":    "Form Koruma 🎯",
    "improve_health": "Genel Sağlık 🌿",
}

ACTIVITY_LABELS = {
    "sedentary":   "Hareketsiz 🛋",
    "light":       "Hafif Aktif 🚶",
    "moderate":    "Orta Aktif 🏃",
    "active":      "Çok Aktif 💦",
    "very_active": "Aşırı Aktif ⚡",
}

GENDER_LABELS = {
    "male":   "Erkek",
    "female": "Kadın",
    "other":  "Belirtmek istemiyorum",
}


# ════════════════════════════════════════════════════════════════
#  TEMEL İLERLEME BARI
# ════════════════════════════════════════════════════════════════

BAR_FULL  = "█"
BAR_EMPTY = "░"
BAR_LEN   = 12   # Sabit bar uzunluğu (karakter)


def progress_bar(current: float, target: float, length: int = BAR_LEN) -> str:
    """
    [████████░░░░]  67%
    Hedef 0 veya negatifse çizgi döner.
    """
    if target <= 0:
        return f"[{'─' * length}]  —"

    ratio  = min(max(current / target, 0.0), 1.0)
    filled = round(ratio * length)
    bar    = BAR_FULL * filled + BAR_EMPTY * (length - filled)
    pct    = round(ratio * 100)
    return f"[{bar}]  {pct}%"


def colored_bar(current: float, target: float, length: int = BAR_LEN) -> str:
    """
    Doluluk oranına göre emoji renk işareti ekler – FitRotam renk paleti:
      0–49%  → 🔴  (kırmızı – yetersiz/başlangıç)
      50–84% → 🟠  (turuncu – orta/ilerleme)   ← marka rengi
      85%+   → 🟢  (yeşil   – hedef tamamlandı)
    Hedefi %105+ AŞANlar için ⚠️ uyarısı gelir.
    """
    if target <= 0:
        return f"[{'─' * length}]"

    ratio  = current / target
    filled = round(min(ratio, 1.0) * length)
    bar    = BAR_FULL * filled + BAR_EMPTY * (length - filled)

    if ratio > 1.05:
        icon = "⚠️"
    elif ratio >= 0.85:
        icon = "🟢"
    elif ratio >= 0.50:
        icon = "🟠"
    else:
        icon = "🔴"

    pct = round(ratio * 100)
    return f"{icon} [{bar}]  {pct}%"


# ════════════════════════════════════════════════════════════════
#  MAKRO SATIRI OLUŞTURUCU
# ════════════════════════════════════════════════════════════════

def macro_line(
    emoji: str,
    label: str,
    current: float,
    target: int,
    unit: str = "g",
    colored: bool = True,
) -> str:
    """
    Örnek çıktı:
      🥩 Protein    🟢 [████████████]  100%   155 / 155g
    """
    bar = colored_bar(current, target) if colored else progress_bar(current, target)
    cur_str = f"{current:.0f}"
    return f"  {emoji} *{label:<12}*  {bar}   {cur_str} / {target}{unit}"


# ════════════════════════════════════════════════════════════════
#  TAKVİYE BLOĞU
# ════════════════════════════════════════════════════════════════

def supplement_block(supplements: list[dict]) -> str:
    """
    Her satır:  ✅ Kreatin (5g)   veya   ❌ D3 Vitamini (2000 IU)
    """
    if not supplements:
        return "  _Henüz takviye eklenmemiş_"

    lines = []
    for s in supplements:
        icon  = "✅" if s.get("taken_today") else "❌"
        name  = s.get("name", "?")
        dose  = s.get("dose", "")
        dose_str = f"  ·  {dose}" if dose else ""
        lines.append(f"  {icon} {name}{dose_str}")

    taken = sum(1 for s in supplements if s.get("taken_today"))
    total = len(supplements)
    summary = f"  _{taken}/{total} alındı_"
    return "\n".join(lines) + "\n" + summary


# ════════════════════════════════════════════════════════════════
#  YARDIMCI FORMATLAYICILAR
# ════════════════════════════════════════════════════════════════

def format_sleep(hours: float) -> str:
    """7.5 → '7s 30dk'  |  8.0 → '8s'"""
    h   = int(hours)
    m   = round((hours - h) * 60)
    if m == 0:
        return f"{h}s"
    return f"{h}s {m}dk"


def format_water(ml: int) -> str:
    """2350 → '2.35 L'  |  850 → '850 ml'"""
    if ml >= 1000:
        return f"{ml / 1000:.2f} L".rstrip("0").rstrip(".")  # "2.35 L"
    return f"{ml} ml"


def _step_status(steps: int) -> str:
    """Adım sayısına göre emoji + yorum."""
    if steps == 0:
        return "🔴 0 adım  _(henüz başlamadın)_"
    elif steps < 4000:
        return f"🟠 {steps:,} adım  _(az hareketli)_"
    elif steps < 8000:
        return f"🟢 {steps:,} adım  _(iyi gidiyorsun!)_"
    else:
        return f"🏆 {steps:,} adım  _(mükemmel!)_"


def _sleep_status(hours: float) -> str:
    """Uyku süresine göre renk kodlu metin."""
    if hours < 5:
        return f"🔴 {format_sleep(hours)}  _(yetersiz)_"
    elif hours < 7:
        return f"🟠 {format_sleep(hours)}  _(biraz az)_"
    elif hours <= 9:
        return f"🟢 {format_sleep(hours)}  _(ideal)_"
    else:
        return f"🔵 {format_sleep(hours)}  _(fazla uyku)_"


# ════════════════════════════════════════════════════════════════
#  MOTİVASYON NOTU
# ════════════════════════════════════════════════════════════════

def motivational_note(cal_ratio: float, water_ratio: float, hour: int | None = None) -> str:
    """
    Günün saatine ve ilerleme oranına göre dinamik motivasyon notu.
    """
    h = hour if hour is not None else datetime.now().hour

    if cal_ratio >= 0.95 and water_ratio >= 0.9:
        return "🏆 *Bugün hedefleri tamamladın! Harikasın.*"
    if h < 10:
        return "🌅 Güne güçlü başla – makrolarını ve suyunu takip etmeyi unutma!"
    if h < 14:
        return "⚡ Öğleden önce kalori & protein hedefinin yarısına ulaşmaya çalış."
    if h < 18:
        if water_ratio < 0.5:
            return "💧 Su içmeyi unutuyorsun! Şimdi bir bardak iç."
        return "💪 Günün ikinci yarısındasın – hedefe kitli kal!"
    if h < 21:
        if cal_ratio < 0.7:
            return "🍽 Akşam öğünün makro açığını kapatmak için iyi bir fırsat."
        return "🌙 Güne iyi gidiyorsun, son düzlükte odaklan!"
    return "😴 Yarın daha iyi! Şimdi dinlen, kaslar uyurken büyür."


# ════════════════════════════════════════════════════════════════
#  ANA DASHBOARD
# ════════════════════════════════════════════════════════════════

def build_dashboard(
    user:        dict,
    log:         dict,
    supplements: list[dict],
    weather_text: str = "",
) -> str:
    """
    Tüm bileşenleri birleştirerek tek bir Telegram mesajı döner.

    Bölümler:
      [BAŞLIK]    Kullanıcı adı + hava durumu
      [KALORİ]    Bar + değer/hedef
      [MACROLAR]  Protein / Karbo / Yağ – renkli barlar
      [SU]        Bar + litre
      [ADIM]      Emoji + renk kodu
      [UYKU]      Emoji + renk kodu
      [TAKVİYE]   ✅/❌ listesi
      [MOTİVASYON] Dinamik not
    """
    name = user.get("first_name", "Sporcu")

    # ── Veri çekimi ─────────────────────────────────────────────
    cal_cur   = int(log.get("calories", 0) or 0)
    cal_tgt   = int(user.get("daily_calories", 2000) or 2000)
    pro_cur   = float(log.get("protein_g", 0) or 0)
    pro_tgt   = int(user.get("protein_g", 150) or 150)
    carb_cur  = float(log.get("carbs_g", 0) or 0)
    carb_tgt  = int(user.get("carbs_g", 200) or 200)
    fat_cur   = float(log.get("fat_g", 0) or 0)
    fat_tgt   = int(user.get("fat_g", 60) or 60)
    water_cur = int(log.get("water_ml", 0) or 0)
    water_tgt = int(user.get("water_goal_ml", 2500) or 2500)
    steps     = int(log.get("steps", 0) or 0)
    sleep_h   = float(log.get("sleep_hours", 0) or 0)

    cal_ratio   = cal_cur / cal_tgt   if cal_tgt   > 0 else 0
    water_ratio = water_cur / water_tgt if water_tgt > 0 else 0

    goal_label = GOAL_LABELS.get(user.get("goal", ""), "")

    # ── BAŞLIK ──────────────────────────────────────────────────
    header = (
        f"╔══════════════════════════╗\n"
        f"  🏋️ *FitRotam*  |  {name}\n"
    )
    if goal_label:
        header += f"  🎯 {goal_label}\n"
    header += "╚══════════════════════════╝"

    # ── HAVA DURUMU BLOĞU ───────────────────────────────────────
    weather_block = f"\n{weather_text}\n" if weather_text else "\n"

    # ── KALORİ ──────────────────────────────────────────────────
    calorie_block = (
        f"*🔥 Kalori*\n"
        f"{macro_line('', 'Toplam', cal_cur, cal_tgt, 'kcal')}\n"
    )

    # ── MACROLAR ────────────────────────────────────────────────
    macro_block = (
        f"*🥗 Makrolar*\n"
        f"{macro_line('🥩', 'Protein',      pro_cur,  pro_tgt,  'g')}\n"
        f"{macro_line('🍞', 'Karbo',         carb_cur, carb_tgt, 'g')}\n"
        f"{macro_line('🫒', 'Yağ',           fat_cur,  fat_tgt,  'g')}\n"
    )

    # ── SU ──────────────────────────────────────────────────────
    water_block = (
        f"*💧 Su*\n"
        f"{macro_line('', 'Su', water_cur, water_tgt, 'ml')}\n"
        f"  ↳ {format_water(water_cur)}  /  {format_water(water_tgt)}\n"
    )

    # ── ADIM & UYKU ─────────────────────────────────────────────
    activity_block = (
        f"*👟 Adım*   {_step_status(steps)}\n"
        f"*😴 Uyku*   {_sleep_status(sleep_h)}\n"
    )

    # ── TAKVİYELER ───────────────────────────────────────────────
    supp_section = f"*💊 Takviyeler*\n{supplement_block(supplements)}\n"

    # ── MOTİVASYON ───────────────────────────────────────────────
    motive = motivational_note(cal_ratio, water_ratio)

    # ── BİRLEŞTİR ───────────────────────────────────────────────
    sep = "──────────────────────────\n"

    return (
        f"{header}"
        f"{weather_block}"
        f"{sep}"
        f"{calorie_block}\n"
        f"{macro_block}\n"
        f"{sep}"
        f"{water_block}\n"
        f"{sep}"
        f"{activity_block}\n"
        f"{sep}"
        f"{supp_section}\n"
        f"{sep}"
        f"{motive}"
    )


# ════════════════════════════════════════════════════════════════
#  ONBOARDING İLERLEME ÇUBUĞU
# ════════════════════════════════════════════════════════════════

def onboarding_header(step: int, total: int = 7) -> str:
    filled = "🟠" * step
    empty  = "⚪" * (total - step)
    return f"{filled}{empty}  *Adım {step}/{total}*"
