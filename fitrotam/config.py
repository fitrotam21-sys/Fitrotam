"""
config.py – Merkezi yapılandırma modülü.
Tüm ortam değişkenlerini tek bir yerden okur.
"""
import os
from dotenv import load_dotenv

load_dotenv()

# ── Telegram ────────────────────────────────
TELEGRAM_BOT_TOKEN: str = os.environ["TELEGRAM_BOT_TOKEN"]

# ── Supabase ────────────────────────────────
SUPABASE_URL: str = os.environ["SUPABASE_URL"]
SUPABASE_KEY: str = os.environ["SUPABASE_KEY"]

# ── Google Gemini ────────────────────────────
GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "")

# ── Uygulama sabitleri ───────────────────────
APP_NAME    = "FitRotam"
APP_SLOGAN  = "Hedefin. Planın. Rotan."

# Günlük su hedefi (ml) – kullanıcı profili oluştuğunda kişiselleştirilir
DEFAULT_WATER_GOAL_ML = 2500

# Aktivite çarpanları (PAL – Physical Activity Level)
ACTIVITY_MULTIPLIERS = {
    "sedentary":     1.2,   # Hareketsiz (masa başı iş, egzersiz yok)
    "light":         1.375, # Hafif aktif (haftada 1-3 gün egzersiz)
    "moderate":      1.55,  # Orta aktif (haftada 3-5 gün egzersiz)
    "active":        1.725, # Çok aktif (haftada 6-7 gün ağır egzersiz)
    "very_active":   1.9,   # Aşırı aktif (günde 2 antrenman / fiziksel iş)
}

# Hedef türleri
GOALS = {
    "lose_weight":    "Yağ Yakımı 🔥",
    "gain_muscle":    "Kas Kazanımı 💪",
    "body_recomp":    "Body Recomp ⚖️",
    "maintenance":    "Form Koruma 🎯",
    "improve_health": "Genel Sağlık 🌿",
}
