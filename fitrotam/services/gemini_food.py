"""
services/gemini_food.py – Gemini API ile doğal dil besin analizi.

Akış:
  1. Kullanıcı serbest metin yazar: "Sabah 3 yumurtalı omlet ve 50g süzme peynir"
  2. _build_prompt()  : Katı şema + örnekler içeren sistem promptu hazırlanır
  3. analyze_food()   : Gemini'ye çağrı atılır, JSON ayrıştırılır, FoodResult döner

Güvenlik katmanları:
  - JSON dışı çıktı (markdown, açıklama metni) otomatik temizlenir
  - Sayısal alan sınır kontrolü (0 ≤ değer ≤ 9999)
  - Gemini quota doluysa veya hata varsa GeminiFoodError fırlatılır
  - Retry mantığı: başarısızsa 1 kez tekrar dener
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import Optional

from google import genai
from google.genai import types as genai_types

from config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

# ── Gemini istemcisini tek seferlik başlat ──────────────────────
_MODEL_NAME = "gemini-2.0-flash"
_client: Optional[genai.Client] = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


# ════════════════════════════════════════════════════════════════
#  VERİ SINIFI
# ════════════════════════════════════════════════════════════════

@dataclass
class FoodResult:
    description: str        # Kullanıcının girdiği orijinal metin
    kalori:      int
    protein:     float      # gram
    karbo:       float      # gram
    yag:         float      # gram
    ai_parsed:   bool = True

    @property
    def makro_ozet(self) -> str:
        return (
            f"💪 Protein: {self.protein:.0f}g  "
            f"🍞 Karbo: {self.karbo:.0f}g  "
            f"🫒 Yağ: {self.yag:.0f}g"
        )

    def to_db_dict(self) -> dict:
        """database/db.py → add_food_entry() için hazır sözlük."""
        return {
            "description": self.description,
            "calories":    self.kalori,
            "protein_g":   self.protein,
            "carbs_g":     self.karbo,
            "fat_g":       self.yag,
            "ai_parsed":   self.ai_parsed,
        }


# ════════════════════════════════════════════════════════════════
#  HATA SINIFI
# ════════════════════════════════════════════════════════════════

class GeminiFoodError(Exception):
    """Gemini çağrısı veya JSON ayrıştırma başarısız olduğunda."""


# ════════════════════════════════════════════════════════════════
#  PROMPT MÜHENDİSLİĞİ
# ════════════════════════════════════════════════════════════════

_SYSTEM_PROMPT = """\
Sen bir diyetisyen AI asistanısın. Türkçe yazılmış yemek açıklamalarını analiz eder \
ve besin değerlerini hesaplarsın.

GÖREV: Verilen yemek açıklamasını analiz et ve YALNIZCA aşağıdaki JSON şablonunu \
kullanarak yanıt ver. Başka hiçbir metin, açıklama, kod bloğu veya markdown ekleme.

ŞABLON (kesinlikle bu format):
{"kalori": <integer>, "protein": <float>, "karbo": <float>, "yag": <float>}

KURALLAR:
- Tüm değerler sayısal olmalı (string değil).
- Birimler: kalori = kcal (tam sayı), protein/karbo/yag = gram (ondalıklı olabilir).
- Pişirme yöntemi (haşlama, kızartma vb.) besin değerlerini etkiler; bunu hesaba kat.
- Miktar belirtilmemişse standart porsiyon (1 orta boy, 100g vb.) varsay.
- Türk mutfağı ağırlıklı olduğunda yerel tarifler baz alınmalı.

ÖRNEKLER:
Giriş: "3 yumurtalı omlet, 50g süzme peynir"
Çıktı: {"kalori": 380, "protein": 28.5, "karbo": 3.2, "yag": 27.0}

Giriş: "1 porsiyon mercimek çorbası, 2 dilim ekmek"
Çıktı: {"kalori": 310, "protein": 12.0, "karbo": 55.0, "yag": 4.5}

Giriş: "Izgara tavuk göğsü 150g, yanında salata"
Çıktı: {"kalori": 265, "protein": 42.0, "karbo": 8.0, "yag": 5.5}

Giriş: "Büyük boy Big Mac menü, orta patates, küçük kola"
Çıktı: {"kalori": 1150, "protein": 38.0, "karbo": 130.0, "yag": 48.0}
"""


def _build_prompt(user_text: str) -> str:
    safe = user_text.strip()[:500]   # 500 karakter limit – prompt enjeksiyonu engeli
    return f"{_SYSTEM_PROMPT}\n\nGiriş: \"{safe}\"\nÇıktı:"


# ════════════════════════════════════════════════════════════════
#  JSON AYRIŞTIRICISI
# ════════════════════════════════════════════════════════════════

_JSON_KEYS = {"kalori", "protein", "karbo", "yag"}
_MAX_VAL   = 9999


def _parse_response(raw: str) -> dict:
    """
    Gemini'nin ham yanıtından temiz JSON sözlüğü çıkarır.
    Markdown kod blokları ve önceki/sonraki metinler otomatik temizlenir.
    """
    # ```json ... ``` veya ``` ... ``` bloklarını aç
    text = re.sub(r"```(?:json)?", "", raw, flags=re.IGNORECASE).replace("```", "").strip()

    # İlk { ... } bloğunu bul
    match = re.search(r"\{[^}]+\}", text)
    if not match:
        raise GeminiFoodError(f"JSON bulunamadı. Ham yanıt: {raw!r}")

    try:
        data = json.loads(match.group())
    except json.JSONDecodeError as exc:
        raise GeminiFoodError(f"JSON ayrıştırma hatası: {exc}. Ham: {raw!r}") from exc

    # Eksik alan kontrolü
    missing = _JSON_KEYS - set(data.keys())
    if missing:
        raise GeminiFoodError(f"Eksik alanlar: {missing}. Yanıt: {data}")

    # Tip ve sınır kontrolü
    result = {}
    for key in _JSON_KEYS:
        try:
            val = float(data[key])
        except (TypeError, ValueError) as exc:
            raise GeminiFoodError(f"'{key}' sayısal değil: {data[key]!r}") from exc

        if not (0 <= val <= _MAX_VAL):
            raise GeminiFoodError(f"'{key}' sınır dışı: {val}")

        result[key] = int(val) if key == "kalori" else round(val, 1)

    return result


# ════════════════════════════════════════════════════════════════
#  ANA ÇAĞRI FONKSİYONU
# ════════════════════════════════════════════════════════════════

async def analyze_food(user_text: str, max_retries: int = 2) -> FoodResult:
    """
    Kullanıcının yemek metnini analiz eder ve FoodResult döner.

    Raises:
        GeminiFoodError: API veya ayrıştırma başarısız olursa.
    """
    if not GEMINI_API_KEY:
        raise GeminiFoodError(
            "GEMINI_API_KEY ayarlanmamış. .env dosyasını kontrol et."
        )

    prompt     = _build_prompt(user_text)
    last_error: Exception = GeminiFoodError("Bilinmeyen hata")

    for attempt in range(1, max_retries + 1):
        try:
            client = _get_client()
            response = client.models.generate_content(
                model=_MODEL_NAME,
                contents=prompt,
                config=genai_types.GenerateContentConfig(
                    temperature=0.1,
                    max_output_tokens=256,
                ),
            )
            raw_text = response.text.strip()
            logger.debug("Gemini ham yanıt (deneme %d): %s", attempt, raw_text)

            data = _parse_response(raw_text)

            return FoodResult(
                description=user_text,
                kalori=data["kalori"],
                protein=data["protein"],
                karbo=data["karbo"],
                yag=data["yag"],
            )

        except GeminiFoodError as exc:
            last_error = exc
            logger.warning("Gemini ayrıştırma hatası (deneme %d/%d): %s", attempt, max_retries, exc)

        except Exception as exc:
            last_error = GeminiFoodError(f"API hatası: {exc}")
            logger.error("Gemini API hatası (deneme %d/%d): %s", attempt, max_retries, exc)

        if attempt < max_retries:
            time.sleep(1)

    raise last_error


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – API ÇALIŞIYOR MU?
# ════════════════════════════════════════════════════════════════

async def check_gemini_available() -> bool:
    """Hızlı ping – ayarlar ekranında durum göstermek için."""
    try:
        result = await analyze_food("1 elma", max_retries=1)
        return result.kalori > 0
    except Exception:
        return False
