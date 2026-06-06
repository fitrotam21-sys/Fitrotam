"""
services/weather.py – Open-Meteo entegrasyonu (ücretsiz, API key gerekmez).

Akış:
  1. _geocode()  : Şehir adı → (lat, lon)  [Open-Meteo Geocoding API]
  2. _fetch_weather() : Koordinat → ham hava verisi
  3. get_weather_data() : Birleştirilmiş WeatherData nesnesi döner
  4. get_weather_text() : Dashboard'da gösterilecek hazır Markdown metni döner

Özellikler:
  - In-memory geocoding cache (aynı şehri tekrar tekrar sorgulamaz)
  - "Hissedilen sıcaklık" (apparent_temperature) desteği
  - 3 saatlik yakın gelecek tahmini özeti
  - Koç karakterine göre farklılaşan tavsiye metni
  - Hava durumuna göre outdoor/indoor egzersiz yönlendirmesi
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional
import httpx

logger = logging.getLogger(__name__)

# ── In-memory geocoding önbelleği  {şehir_küçük: (lat, lon)} ────
_geo_cache: dict[str, tuple[float, float]] = {}


# ════════════════════════════════════════════════════════════════
#  WMO HAVA KODU HARİTALARI
# ════════════════════════════════════════════════════════════════

WMO_CODES: dict[int, tuple[str, str]] = {
    0:  ("☀️",  "Açık"),
    1:  ("🌤",  "Çoğunlukla Açık"),
    2:  ("⛅",  "Parçalı Bulutlu"),
    3:  ("☁️",  "Kapalı"),
    45: ("🌫",  "Sisli"),
    48: ("🌫",  "Don Sisi"),
    51: ("🌦",  "Hafif Çisenti"),
    53: ("🌦",  "Çisenti"),
    55: ("🌧",  "Yoğun Çisenti"),
    61: ("🌧",  "Hafif Yağmur"),
    63: ("🌧",  "Yağmur"),
    65: ("🌧",  "Şiddetli Yağmur"),
    71: ("🌨",  "Hafif Kar"),
    73: ("🌨",  "Kar"),
    75: ("❄️",  "Yoğun Kar"),
    77: ("🌨",  "Kar Taneleri"),
    80: ("🌦",  "Hafif Sağanak"),
    81: ("⛈",   "Sağanak"),
    82: ("⛈",   "Kuvvetli Sağanak"),
    85: ("🌨",  "Karlı Sağanak"),
    95: ("⛈",   "Gök Gürültülü Fırtına"),
    96: ("⛈",   "Dolu ile Fırtına"),
    99: ("⛈",   "Şiddetli Dolu Fırtınası"),
}

# Hava kategorisi haritası  wmo_code → kategori
def _categorize(wmo: int, temp: float) -> str:
    if wmo in (95, 96, 99, 82, 81):
        return "stormy"
    if wmo in (61, 63, 65, 80, 51, 53, 55):
        return "rainy"
    if wmo in (71, 73, 75, 77, 85):
        return "snowy"
    if wmo in (45, 48):
        return "foggy"
    if wmo == 0 and temp >= 10:
        return "sunny"
    if wmo in (1, 2):
        return "partly_cloudy"
    if wmo == 3:
        return "cloudy"
    return "default"


# ════════════════════════════════════════════════════════════════
#  EGZERSIZ TAVSİYELERİ  (kategori → {karakter: metin})
# ════════════════════════════════════════════════════════════════

# Her kategori için koç karakterine göre 3 farklı yorum
# "default" karakter → genel kullanıcı (koç aktif değilse)
SUGGESTIONS: dict[str, dict[str, str]] = {
    "sunny": {
        "default": "🌞 Hava muhteşem! Outdoor kardiyo veya park koşusu için biçilmiş kaftan.",
        "demir":   "🌞 Güneş parlıyor, bahane yok. Şimdi dışarı çık ve koş!",
        "maya":    "🌞 Harika bir gün seni bekliyor! Dışarıda hafif bir yürüyüş ruhu açar 🌸",
        "bilge":   "🌞 UV indeksi ve sıcaklık optimal. Zone 2 kardiyo için ideal koşullar.",
    },
    "partly_cloudy": {
        "default": "🌤 Serin ve bulutlu – koşu veya yürüyüş için mükemmel koşullar.",
        "demir":   "🌤 Serin hava güç antrenmanını kolaylaştırır. Dışarı çık!",
        "maya":    "🌤 Bulutlu ama keyifli! Dışarıda bir yürüyüş nasıl olur? 😊",
        "bilge":   "🌤 Serinlik kas ısısını dengede tutar. Outdoor antrenman uygundur.",
    },
    "cloudy": {
        "default": "☁️ Kapalı hava – hem outdoor hem indoor antrenman uygundur.",
        "demir":   "☁️ Hava durumu seni durduramaz. Antrenmanını yap!",
        "maya":    "☁️ Bulutlu günlerde içerideki güçlü antrenmanlar daha da iyi hissettirir ✨",
        "bilge":   "☁️ Nötr koşullar. Antrenman planına bağlı kal.",
    },
    "rainy": {
        "default": "🌧 Yağmurlu hava – idmanı eve al, home workout zamanı!",
        "demir":   "🌧 Yağmur mu? Zayıflar bahane üretir. Ev antrenmanına geç!",
        "maya":    "🌧 Yağmurlu günler iç mekân için mükemmel fırsat! Yoga veya kalistenik dene 🧘",
        "bilge":   "🌧 Islak zemin sakatlanma riskini artırır. Kapalı alan protokolüne geç.",
    },
    "snowy": {
        "default": "❄️ Karlı hava – kapalı alan antrenmanı önerilir.",
        "demir":   "❄️ Kar seni durduramaz ama buz sakat edebilir. Salona geç!",
        "maya":    "❄️ Karın tadını çıkar ama antrenmanı içeride yap, sağlık önce gelir 💙",
        "bilge":   "❄️ Hipotermi ve buz riski yüksek. İç mekân egzersizi zorunlu.",
    },
    "foggy": {
        "default": "🌫 Sisli hava – dışarıda koşma, iç mekânı tercih et.",
        "demir":   "🌫 Sis görüşü engeller ve tehlikelidir. Ev antrenmanına geç, gecikmeden!",
        "maya":    "🌫 Sisli havada dışarı çıkmak zor olabilir, içeride rahat bir antrenman yap 🤗",
        "bilge":   "🌫 Sis partiküllerini solumak solunum yollarını etkiler. Kapalı alan önerilir.",
    },
    "stormy": {
        "default": "⛈ Fırtınalı! Dışarı çıkma – ev antrenmanı yap.",
        "demir":   "⛈ Fırtına olsa da antrenman durur mu? DURMAZ – ama dışarıya çıkma!",
        "maya":    "⛈ Bugün dışarısı tehlikeli, içeride güvende kal ve motivasyonunu koru 💪",
        "bilge":   "⛈ Yıldırım ve rüzgar riski kritik. Outdoor aktivite kesinlikle önerilmez.",
    },
    "default": {
        "default": "💪 Bugün de planına sadık kal!",
        "demir":   "💪 Her koşulda antrenman devam eder. Odaklan!",
        "maya":    "💪 Bugün de harika bir gün olacak, hadi başlayalım! 🌟",
        "bilge":   "💪 Koşullar normal. Planlanmış protokolü uygula.",
    },
}


def get_exercise_suggestion(category: str, coach_character: str | None = None) -> str:
    char = coach_character or "default"
    bucket = SUGGESTIONS.get(category, SUGGESTIONS["default"])
    return bucket.get(char, bucket["default"])


# ════════════════════════════════════════════════════════════════
#  VERİ SINIFI
# ════════════════════════════════════════════════════════════════

@dataclass
class WeatherData:
    city:          str
    emoji:         str
    description:   str
    temp_c:        float
    feels_like_c:  float
    windspeed_kmh: float
    humidity_pct:  int
    wmo_code:      int
    category:      str
    suggestion:    str
    # 3 saatlik önden gelen tahmin özeti (opsiyonel)
    forecast_note: str = ""

    def is_outdoor_safe(self) -> bool:
        return self.category not in ("stormy", "snowy", "foggy")


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – GEOCODİNG
# ════════════════════════════════════════════════════════════════

async def _geocode(city: str) -> tuple[float, float] | None:
    """
    Şehir adını koordinata çevirir.
    Sonucu bellekte önbelleğe alır (process ömrü boyunca geçerli).
    """
    key = city.strip().lower()
    if key in _geo_cache:
        return _geo_cache[key]

    url = "https://geocoding-api.open-meteo.com/v1/search"
    params = {"name": city, "count": 1, "language": "tr", "format": "json"}
    try:
        async with httpx.AsyncClient(timeout=6) as client:
            r = await client.get(url, params=params)
            r.raise_for_status()
            results = r.json().get("results")
            if results:
                lat = results[0]["latitude"]
                lon = results[0]["longitude"]
                _geo_cache[key] = (lat, lon)
                return lat, lon
    except Exception as exc:
        logger.warning("Geocoding hatası (%s): %s", city, exc)
    return None


# ════════════════════════════════════════════════════════════════
#  YARDIMCI – HAVA VERİSİ ÇEKİMİ
# ════════════════════════════════════════════════════════════════

async def _fetch_weather(lat: float, lon: float) -> dict | None:
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude":              lat,
        "longitude":             lon,
        "current":               [
            "temperature_2m",
            "apparent_temperature",
            "relative_humidity_2m",
            "weathercode",
            "windspeed_10m",
        ],
        # Sonraki 3 saat için sıcaklık + kod (önizleme)
        "hourly":                ["temperature_2m", "weathercode"],
        "forecast_days":         1,
        "timezone":              "auto",
        "windspeed_unit":        "kmh",
    }
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(url, params=params)
            r.raise_for_status()
            return r.json()
    except Exception as exc:
        logger.warning("Hava durumu çekme hatası: %s", exc)
    return None


def _build_forecast_note(data: dict) -> str:
    """Sonraki 3 saatin hava özetini tek satır olarak üretir."""
    try:
        hourly = data.get("hourly", {})
        times  = hourly.get("time", [])
        temps  = hourly.get("temperature_2m", [])
        codes  = hourly.get("weathercode", [])

        from datetime import datetime, timezone
        now_h = datetime.now(timezone.utc).hour

        forecasts = []
        count = 0
        for i, t in enumerate(times):
            # "2024-06-06T14:00" → saat
            hour = int(t[11:13])
            if hour > now_h and count < 3:
                emoji, _ = WMO_CODES.get(codes[i], ("🌡", ""))
                forecasts.append(f"{hour:02d}:00 {emoji} {temps[i]:.0f}°C")
                count += 1

        return "  📅 Sonraki 3 saat: " + "  |  ".join(forecasts) if forecasts else ""
    except Exception:
        return ""


# ════════════════════════════════════════════════════════════════
#  ANA PUBLIC FONKSİYONLAR
# ════════════════════════════════════════════════════════════════

async def get_weather_data(
    city: str,
    coach_character: str | None = None,
) -> WeatherData | None:
    """
    Tam WeatherData nesnesi döner.
    Diğer servisler (AI koç gibi) bu nesneyi yapısal olarak kullanabilir.
    """
    coords = await _geocode(city)
    if not coords:
        return None

    raw = await _fetch_weather(*coords)
    if not raw:
        return None

    cur           = raw.get("current", {})
    temp          = cur.get("temperature_2m", 0.0)
    feels_like    = cur.get("apparent_temperature", temp)
    humidity      = cur.get("relative_humidity_2m", 0)
    wmo           = cur.get("weathercode", 0)
    wind          = cur.get("windspeed_10m", 0.0)

    emoji, desc   = WMO_CODES.get(wmo, ("🌡", "Bilinmiyor"))
    category      = _categorize(wmo, temp)
    suggestion    = get_exercise_suggestion(category, coach_character)
    forecast_note = _build_forecast_note(raw)

    return WeatherData(
        city=city,
        emoji=emoji,
        description=desc,
        temp_c=round(temp, 1),
        feels_like_c=round(feels_like, 1),
        windspeed_kmh=round(wind, 1),
        humidity_pct=int(humidity),
        wmo_code=wmo,
        category=category,
        suggestion=suggestion,
        forecast_note=forecast_note,
    )


async def get_weather_text(
    city: str,
    coach_character: str | None = None,
) -> str:
    """
    Dashboard için hazır Markdown metni döner.
    Hata durumunda boş string → dashboard hiç etkilenmez.
    """
    wd = await get_weather_data(city, coach_character)
    if not wd:
        return ""

    feels_str = (
        f"  (Hissedilen: {wd.feels_like_c}°C)"
        if abs(wd.feels_like_c - wd.temp_c) >= 2
        else ""
    )

    lines = [
        f"🌤 *{wd.city} Hava Durumu*",
        f"  {wd.emoji} {wd.description}  |  🌡 {wd.temp_c}°C{feels_str}",
        f"  💨 {wd.windspeed_kmh} km/h  |  💧 %{wd.humidity_pct} nem",
        f"  {wd.suggestion}",
    ]
    if wd.forecast_note:
        lines.append(wd.forecast_note)

    return "\n".join(lines)
