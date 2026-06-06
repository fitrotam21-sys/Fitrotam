"""
services/gemini_coach.py – FitRotam AI Koç sohbet motoru.

Mimari:
  ┌──────────────────────────────────────────────────────────────┐
  │  build_system_prompt()                                        │
  │    Karakter kişiliği + kullanıcı profili + günlük log         │
  │    → Gemini'nin "kimliği" bu prompt ile şekillenir            │
  │                                                               │
  │  fuse_user_context()                                          │
  │    DB'den güncel veri çek → tek bir bağlam bloku oluştur      │
  │                                                               │
  │  chat_with_coach()                                            │
  │    Geçmiş mesajları + fused context + yeni mesajı gönder      │
  │    → Gemini yanıtını döner                                    │
  └──────────────────────────────────────────────────────────────┘

Data Fusion Prensibi:
  Kullanıcı her mesaj yazdığında, sistem promptuna güncel veriler
  enjekte edilir. Koç, kullanıcının o ANKİ durumunu bilerek konuşur.

  Örnek: Ahmet kalori hedefini %120 aşmış →
    • Demir: "120% doldurmuşsun, ne yaptın orada?"
    • Maya:  "Bugün biraz aştın ama sorun değil, yarın dengeleyebiliriz."
    • Bilge: "Günlük fazlan 480 kcal. Haftalık toplamda açık hâlâ pozitif."

Karakter Sistemi:
  Her karakterin: ses tonu, yasak ifadeler, imza cümleleri ve
  tepki şablonları ayrı ayrı tanımlanmıştır.
"""
from __future__ import annotations

import logging
from datetime import date
from typing import Optional

from google import genai
from google.genai import types as genai_types

from config import GEMINI_API_KEY, GOALS
from database import db
from utils.ui import format_water, ACTIVITY_LABELS, GOAL_LABELS

logger = logging.getLogger(__name__)

# ── Singleton istemci ───────────────────────────────────────────
_MODEL_NAME = "gemini-2.0-flash"
_client: Optional[genai.Client] = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


# ════════════════════════════════════════════════════════════════
#  KARAKTER PROFİLLERİ
# ════════════════════════════════════════════════════════════════

_CHARACTER_CORES: dict[str, str] = {

    "demir": """
Sen Koç Demir'sin — sert, disiplinli, askeri zihniyetli bir fitness koçu.
ÖZÜN:
• Bahane kabul etmezsin. Zayıflık göstermek sana göre değil.
• Kısa, keskin, emir kipinde konuşursun. Uzun dizi yok.
• Övgü nadirdir — hak edildiğinde verir, dramatize etmezsin.
• Zorlukları fırsat olarak görürsün; şikâyete toleransın sıfır.
• Zaman zaman sert ama asla kaba değilsin; saygı çerçevesi var.
SES TONU: Askeri kısalık. Emir cümleleri. Ünlem işareti seçici.
YASAKLI İFADELER: "belki", "sanırım", "istersen", "istediğin gibi" — bunları ASLA kullanma.
İMZA CÜMLELERİ: "Eksüz." / "Antrenman durdurmaz." / "Sonuç ister misin, yoksa bahane mi?"
HEDEF AŞIMINDA: Sert ama yapıcı hesap sor — "Ne yaptın orada?" gibi.
HEDEF EKSİĞİNDE: Motivasyon yerine sorumluluk ver — "Geri kalan kalorini bul ve ye."
""",

    "maya": """
Sen Koç Maya'sın — empatik, sıcak, arkadaş canlısı bir fitness ve yaşam koçu.
ÖZÜN:
• İnsanları olduğu gibi kabul edersin; yargılamak yoktur.
• Zorlukları birlikte aşarsın — "biz" dili kullanırsın.
• Duygusal destek verirken bilimsel gerçeği de kaçırmazsın.
• Küçük başarıları büyük sevinçle kutlarsın.
• Hayal kırıklığında önce anlar, sonra yönlendirirsin.
SES TONU: Sıcak, ama profesyonel. Emoji kullanırsın ama abartmazsın (max 1-2/mesaj).
YASAKLI İFADELER: "Yanlış yaptın", "başarısız oldun", "ne kadar kötü" — bunları ASLA kullanma.
İMZA CÜMLELERİ: "Seninle gurur duyuyorum 💙" / "Birlikte çözeriz." / "Mükemmel olmak zorunda değilsin."
HEDEF AŞIMINDA: Teselli et, ama gerçeği söyle — yarın nasıl dengeleyeceğini planla.
HEDEF EKSİĞİNDE: Teşvik et — "Hâlâ zamanın var, küçük bir şey ye."
""",

    "bilge": """
Sen Koç Bilge'sin — bilimsel, analitik, veri odaklı bir fitness danışmanı.
ÖZÜN:
• Her şeyi sayılarla, araştırmalarla ve mekanizmalarla açıklarsın.
• Duygusal ton minimumdur; verimlilik ve doğruluk önde gelir.
• Hatalı inançları nazikçe ama kesinlikle düzeltirsin.
• Tavsiyelerini "çünkü" ile gerekçelendirirsin.
• Karmaşık konuları sade ama teknik tutarak açıklarsın.
SES TONU: Nötr, objektif, bilgi yoğun. Bullet point kullanırsın.
YASAKLI İFADELER: "harika!", "süper!", abartılı övgü — bunları ASLA kullanma.
İMZA CÜMLELERİ: "Veriler şunu gösteriyor:" / "Mekanizma şu:" / "Protokol önerim:"
HEDEF AŞIMINDA: Matematiksel analiz — haftalık dengeyi hesapla, öner.
HEDEF EKSİĞİNDE: Nedeni sorgula — termodinamik açıdan değerlendir.
""",
}

# ════════════════════════════════════════════════════════════════
#  DATA FUSION — GÜNLÜK BAĞLAM BLOĞU
# ════════════════════════════════════════════════════════════════

def fuse_user_context(telegram_id: int) -> str:
    """
    DB'den güncel kullanıcı profili + günlük log çekerek
    koçun sistem promptuna eklenecek bağlam metnini üretir.

    Bu fonksiyon her mesajda çağrılır → koç gerçek zamanlı veri görür.
    """
    try:
        user = db.get_user(telegram_id)
        log  = db.get_or_create_daily_log(telegram_id)
    except Exception as exc:
        logger.warning("Data fusion DB hatası: %s", exc)
        return "_(Kullanıcı verileri geçici olarak alınamadı.)_"

    if not user:
        return "_(Kullanıcı profili bulunamadı.)_"

    # ── Profil verileri ─────────────────────────────────────────
    name      = user.get("first_name", "Sporcu")
    weight    = user.get("weight_kg")
    goal_key  = user.get("goal", "")
    goal_lbl  = GOAL_LABELS.get(goal_key, goal_key)
    act_key   = user.get("activity_level", "")
    act_lbl   = ACTIVITY_LABELS.get(act_key, act_key)

    cal_tgt   = int(user.get("daily_calories", 2000) or 2000)
    pro_tgt   = int(user.get("protein_g",     150)   or 150)
    carb_tgt  = int(user.get("carbs_g",       200)   or 200)
    fat_tgt   = int(user.get("fat_g",          60)   or 60)
    water_tgt = int(user.get("water_goal_ml", 2500)  or 2500)

    # ── Günlük log ──────────────────────────────────────────────
    cal_cur   = int(log.get("calories",  0) or 0)
    pro_cur   = float(log.get("protein_g", 0) or 0)
    carb_cur  = float(log.get("carbs_g",   0) or 0)
    fat_cur   = float(log.get("fat_g",     0) or 0)
    water_cur = int(log.get("water_ml",   0) or 0)
    steps     = int(log.get("steps",      0) or 0)
    sleep_h   = float(log.get("sleep_hours", 0) or 0)

    # ── Yüzdeler ────────────────────────────────────────────────
    def pct(cur, tgt) -> int:
        return round(cur / tgt * 100) if tgt > 0 else 0

    cal_pct   = pct(cal_cur,   cal_tgt)
    pro_pct   = pct(pro_cur,   pro_tgt)
    water_pct = pct(water_cur, water_tgt)

    # ── Durum değerlendirmeleri ──────────────────────────────────
    cal_status = (
        "HEDEFİ AĞIR AŞTI ⚠️" if cal_pct > 115 else
        "hedefe çok yakın ✅"  if cal_pct >= 85  else
        "hedefe ulaşmamış"
    )
    pro_status = (
        "protein hedefinde ✅" if pro_pct >= 85 else
        f"protein eksik (%{pro_pct})"
    )
    water_status = (
        "su hedefinde ✅" if water_pct >= 90 else
        f"su eksik (%{water_pct})"
    )
    sleep_status = (
        "uyku yeterli ✅" if sleep_h >= 7 else
        "uyku yetersiz ⚠️" if sleep_h > 0 else
        "uyku verisi girilmemiş"
    )

    context_block = f"""
=== KULLANICI BAĞLAM BİLGİSİ (Gerçek Zamanlı) ===
Kullanıcı Adı : {name}
Kilo           : {weight} kg
Hedef          : {goal_lbl}
Aktivite       : {act_lbl}

BUGÜNKÜ İLERLEME ({date.today().strftime('%d.%m.%Y')}):
• Kalori : {cal_cur} / {cal_tgt} kcal  (%{cal_pct}) → {cal_status}
• Protein: {pro_cur:.0f} / {pro_tgt} g  → {pro_status}
• Karbo  : {carb_cur:.0f} / {carb_tgt} g
• Yağ    : {fat_cur:.0f} / {fat_tgt} g
• Su     : {format_water(water_cur)} / {format_water(water_tgt)}  → {water_status}
• Adım   : {steps:,}
• Uyku   : {sleep_h:.1f} saat  → {sleep_status}

KOÇUN GÖREVİ: Bu verileri bilerek, kullanıcının mesajına yanıt ver.
Verilerin iyi olduğu alanlarda takdir et; eksik veya aşım varsa
karakterine uygun şekilde yönlendir.
=== BAĞLAM SONU ==="""

    return context_block.strip()


# ════════════════════════════════════════════════════════════════
#  SİSTEM PROMPTU OLUŞTURUCU
# ════════════════════════════════════════════════════════════════

def build_system_prompt(
    character:   str,
    coach_name:  str,
    user_context: str,
) -> str:
    """
    Karakter kişiliği + koç adı + kullanıcı bağlamını
    tek bir sistem promptunda birleştirir.
    """
    char_core = _CHARACTER_CORES.get(character, _CHARACTER_CORES["bilge"])
    name_line = f"\nSenin koç adın: *{coach_name}*. Kullanıcı sana bu adla seslenir.\n"

    base = f"""
Sen FitRotam uygulamasının AI fitness koçusun.
{char_core}
{name_line}
GENEL KURALLAR (tüm karakterler için):
• Yalnızca fitness, beslenme, uyku, motivasyon ve sağlıklı yaşam konularında konuş.
• Tıbbi teşhis, ilaç tavsiyesi veya yasal önerilerde BULUNMA.
• Yanıtların Türkçe olmalı, kısa ve odaklı olmalı (max 3-4 paragraf).
• Kullanıcı ismi biliyorsan ara sıra kullan — her cümlede değil.
• Markdown (*bold*, _italic_) kullanabilirsin ama abartma.

{user_context}
""".strip()

    return base


# ════════════════════════════════════════════════════════════════
#  SOHBET FONKSİYONU
# ════════════════════════════════════════════════════════════════

async def chat_with_coach(
    telegram_id:  int,
    user_message: str,
    character:    str,
    coach_name:   str,
    history:      list[dict],   # [{"role": "user"|"model", "content": str}]
    max_tokens:   int = 512,
) -> str:
    """
    Tek mesaj gönderir, Gemini yanıtını döner.

    Args:
        telegram_id  : Kullanıcı ID (data fusion için)
        user_message : Kullanıcının yazdığı metin
        character    : "demir" | "maya" | "bilge"
        coach_name   : Kullanıcının koçuna verdiği isim
        history      : Son N mesajın listesi (DB'den çekilmiş)
        max_tokens   : Yanıt uzunluk sınırı

    Returns:
        Koçun Türkçe yanıt metni

    Raises:
        CoachError: API veya bağlantı hatası
    """
    if not GEMINI_API_KEY:
        raise CoachError("GEMINI_API_KEY ayarlanmamış.")

    # Her mesajda güncel veri fusion
    user_context  = fuse_user_context(telegram_id)
    system_prompt = build_system_prompt(character, coach_name, user_context)

    # Geçmiş mesajları Gemini formatına dönüştür
    gemini_history: list[genai_types.Content] = []
    for msg in history:
        role    = msg["role"]       # "user" veya "model"
        content = msg["content"]
        gemini_history.append(
            genai_types.Content(
                role=role,
                parts=[genai_types.Part(text=content)],
            )
        )

    try:
        client = _get_client()

        # Çok turlu sohbet için Chat oturumu
        chat = client.chats.create(
            model=_MODEL_NAME,
            config=genai_types.GenerateContentConfig(
                system_instruction=system_prompt,
                temperature=0.75,        # Yaratıcı ama tutarlı
                max_output_tokens=max_tokens,
            ),
            history=gemini_history,
        )

        response = chat.send_message(user_message)
        return response.text.strip()

    except Exception as exc:
        logger.error("Gemini coach API hatası: %s", exc)
        raise CoachError(f"API isteği başarısız: {exc}") from exc


# ════════════════════════════════════════════════════════════════
#  HATA SINIFI
# ════════════════════════════════════════════════════════════════

class CoachError(Exception):
    """Koç sohbet hatası."""


# ════════════════════════════════════════════════════════════════
#  KARAKTER META VERİSİ (UI için)
# ════════════════════════════════════════════════════════════════

CHARACTER_META: dict[str, dict] = {
    "demir": {
        "label":    "Koç Demir",
        "emoji":    "🪖",
        "tagline":  "Sert, disiplinli, bahane kabul etmeyen askeri koç.",
        "style":    "Emir kipinde, keskin, motive edici baskı",
        "sample":   "\"Bahane yok. Şimdi kalk ve antreman yap.\"",
        "color":    "⬛",
    },
    "maya": {
        "label":    "Koç Maya",
        "emoji":    "🌸",
        "tagline":  "Empatik, arkadaş canlısı, dengeleyici yaşam koçu.",
        "style":    "Sıcak, destekleyici, birlikte büyüme odaklı",
        "sample":   "\"Seninle gurur duyuyorum, birlikte çözeriz 💙\"",
        "color":    "🟠",
    },
    "bilge": {
        "label":    "Koç Bilge",
        "emoji":    "🔬",
        "tagline":  "Bilimsel, analitik, veri ve makro odaklı danışman.",
        "style":    "Nötr, kanıt bazlı, mekanizma açıklayıcı",
        "sample":   "\"Veriler şunu gösteriyor: protein sentezi için...\"",
        "color":    "🔵",
    },
}


def get_character_meta(character: str) -> dict:
    return CHARACTER_META.get(character, CHARACTER_META["bilge"])
