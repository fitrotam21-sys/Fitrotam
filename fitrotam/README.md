# 🏋️ FitRotam v1.0.0 — Hedefin. Planın. Rotan.
> **%100 Ücretsiz · Reklamsız · 14 Modül · Python + Telegram**

---

## 🚀 5 Dakikada Kurulum

### 1 — Depoyu hazırla
```bash
git clone <repo> && cd fitrotam
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # anahtarları doldur
```

### 2 — API Anahtarları (.env)
| Değişken | Nereden Alınır | Zorunlu |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | [@BotFather](https://t.me/BotFather) → `/newbot` | ✅ |
| `SUPABASE_URL` | supabase.com → Proje → Settings → API | ✅ |
| `SUPABASE_KEY` | Supabase → anon/public key | ✅ |
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com) → Get API Key | Besin & AI Koç için |

### 3 — Veritabanı Kur (Supabase)
1. [supabase.com](https://supabase.com) → Yeni proje oluştur (ücretsiz)
2. **SQL Editor** → `database/schema.sql` içeriğini yapıştır → **Run**

### 4 — Botu Başlat
```bash
python bot.py
```
Bot konsolda `✅ 14 modül kayıt edildi. FitRotam çalışıyor! 🚀` yazısını görürsen hazırsın.

---

## 🏗️ Modül Haritası

| # | Handler | Özellik |
|---|---|---|
| 1 | `onboarding.py` | 8 adımlı profil oluşturma (cinsiyet→yaş→boy→kilo→aktivite→hedef→şehir→uyku) |
| 2 | `main_menu.py` | Dashboard: hava durumu, barlar, makrolar, takviyeler |
| 3 | `water_entry.py` | Su takibi (+250/500/1000ml), canlı bar, hatırlatıcı |
| 4 | `food_entry.py` | Gemini AI ile doğal dil besin analizi |
| 5 | `encyclopedia.py` | 16 kategori, 27+ bilimsel makale, sayfalama |
| 6 | `coach_chat.py` | AI Koç sohbet (data fusion, çok turlu Gemini) |
| 7 | `coach_menu.py` | Karakter seçimi (Demir/Maya/Bilge), isim verme |
| 8 | `metrics_entry.py` | Adım & uyku takibi, hızlı butonlar + manuel giriş |
| 9 | `supplement_entry.py` | Takviye ✅/❌ toggle, ekleme/silme, düzenleme modu |
| 10 | `photo_entry.py` | İlerleme fotoğrafı, Öncesi/Sonrası kolajı (file_id) |
| 11 | `checkin_entry.py` | Haftalık ölçü, US Navy yağ %, makro otogüncelleme |
| 12 | `reminders_menu.py` | Hatırlatıcı toggle, aralık değiştirme, DND güncelleme |
| 13 | `profile_menu.py` | Hedef/aktivite/boy/kilo/yaş/şehir güncelleme |
| +  | `scheduler.py` | Su bildirimleri (DND) + Pazar check-in hatırlatıcısı |

---

## 🗄️ Veritabanı Tabloları (10 tablo)

```
users             → Profil, hedefler, makrolar, koç, uyku saatleri
daily_logs        → Su/adım/uyku/kalori/makro günlük toplamlar
food_entries      → Her besin kaydı (AI + manuel)
supplements       → Takviye listesi
supplement_logs   → Günlük alım kaydı
workout_logs      → Antrenman günlüğü
progress_photos   → Telegram file_id (ücretsiz depo)
weekly_checkins   → Haftalık ölçü arşivi + US Navy sonuçları
reminders         → Hatırlatıcılar (DND destekli)
coach_messages    → AI koç sohbet geçmişi
```

---

## 🧮 Bilimsel Hesaplama Motoru (`utils/formulas.py`)

| Formül | Algoritma |
|---|---|
| BMR | Mifflin-St Jeor (1990) |
| TDEE | BMR × PAL (5 aktivite seviyesi) |
| Günlük kalori | TDEE ± hedefe sapma |
| Makro dağılımı | Protein önce (kg/gün), yağ %25-28, karbo kalan |
| Vücut yağ % | US Navy (DoD, 2004) — mezura protokolü |
| Hedef nabız | Karvonen Formülü — 5 zone |
| Su hedefi | 35 ml/kg + aktivite bonusu |

---

## 🌐 Ücretsiz Dış Servisler

| Servis | Kullanım | API Key |
|---|---|---|
| **Open-Meteo** | Hava durumu + tahmin | Gerekmez ✅ |
| **Telegram CDN** | Fotoğraf depolama (file_id) | Gerekmez ✅ |
| **Supabase** | Veritabanı (ücretsiz tier) | .env'de |
| **Google Gemini** | Besin analizi + AI Koç | .env'de |

---

## 📁 Proje Yapısı

```
fitrotam/
├── bot.py                    ← Ana giriş, 14 handler sıralı kayıt
├── config.py                 ← .env okuyucu + sabitler
├── requirements.txt
├── database/
│   ├── schema.sql            ← Supabase'e yapıştır
│   └── db.py                 ← Tüm CRUD (40+ fonksiyon)
├── handlers/                 ← 14 modül (her biri kendi ConvHandler)
├── services/
│   ├── gemini_food.py        ← Besin analizi (Gemini 2.0 Flash)
│   ├── gemini_coach.py       ← AI Koç data fusion + karakterler
│   ├── weather.py            ← Open-Meteo entegrasyonu
│   └── scheduler.py         ← APScheduler (su + check-in)
├── data/
│   └── encyclopedia.py       ← 16 kategori, 27 makale, statik veri
└── utils/
    ├── formulas.py           ← Bilimsel hesaplama motoru
    └── ui.py                 ← Dashboard, barlar, renk paleti
```
