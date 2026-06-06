"""
utils/formulas.py – Bilimsel hesaplama motoru.
Tüm formüller kaynaklarıyla belgelenmiştir.
"""
from __future__ import annotations
import math
from config import ACTIVITY_MULTIPLIERS


# ════════════════════════════════════════════════════════════════
#  BMR – Mifflin-St Jeor (1990)  [En doğru genel-popülasyon formülü]
# ════════════════════════════════════════════════════════════════

def calculate_bmr(weight_kg: float, height_cm: float, age: int, gender: str) -> float:
    """
    Mifflin-St Jeor denklemi.
    Erkek:  BMR = 10*ağırlık + 6.25*boy - 5*yaş + 5
    Kadın:  BMR = 10*ağırlık + 6.25*boy - 5*yaş - 161
    """
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if gender == "male" else base - 161


# ════════════════════════════════════════════════════════════════
#  TDEE – Toplam Günlük Enerji Harcaması
# ════════════════════════════════════════════════════════════════

def calculate_tdee(bmr: float, activity_level: str) -> float:
    multiplier = ACTIVITY_MULTIPLIERS.get(activity_level, 1.375)
    return round(bmr * multiplier, 1)


# ════════════════════════════════════════════════════════════════
#  GÜNLÜK KALORİ HEDEFİ (Hedefe göre sapma)
# ════════════════════════════════════════════════════════════════

GOAL_CALORIE_DELTA = {
    "lose_weight":    -500,   # ~0.5 kg/hafta açık
    "gain_muscle":    +300,   # Temiz bulk
    "body_recomp":      0,    # Bakım kalorisi
    "maintenance":      0,
    "improve_health": +100,   # Hafif pozitif
}


def calculate_daily_calories(tdee: float, goal: str) -> int:
    delta = GOAL_CALORIE_DELTA.get(goal, 0)
    return max(1200, round(tdee + delta))  # 1200 kcal alt sınır


# ════════════════════════════════════════════════════════════════
#  MAKRO DAĞILIMI  (Amaca göre optimize edilmiş oranlar)
# ════════════════════════════════════════════════════════════════

def calculate_macros(
    weight_kg: float, daily_calories: int, goal: str
) -> dict[str, int]:
    """
    Protein önce ağırlıktan hesaplanır (kg başına gr).
    Kalan kalori yağ ve karbonhidrata bölünür.

    Hedef bazlı protein çarpanları:
      Yağ yakımı      : 2.2 g/kg  (kas koruma)
      Kas kazanımı    : 2.0 g/kg
      Body recomp     : 2.4 g/kg  (en yüksek – her iki süreç)
      Diğer           : 1.8 g/kg
    """
    protein_multipliers = {
        "lose_weight":  2.2,
        "gain_muscle":  2.0,
        "body_recomp":  2.4,
        "maintenance":  1.8,
        "improve_health": 1.8,
    }
    p_mult = protein_multipliers.get(goal, 1.8)
    protein_g = round(weight_kg * p_mult)
    protein_kcal = protein_g * 4

    # Yağ: vücut kalori / toplam kalorinin %25-30'u
    fat_pct = 0.28 if goal in ("gain_muscle", "improve_health") else 0.25
    fat_kcal = round(daily_calories * fat_pct)
    fat_g = round(fat_kcal / 9)

    # Karbo: geriye kalan
    carb_kcal = daily_calories - protein_kcal - fat_kcal
    carbs_g = max(0, round(carb_kcal / 4))

    return {"protein_g": protein_g, "carbs_g": carbs_g, "fat_g": fat_g}


# ════════════════════════════════════════════════════════════════
#  US NAVY VÜCUT YAĞ ORANI (Mezura Protokolü)
# ════════════════════════════════════════════════════════════════

def calculate_body_fat_navy(
    gender: str,
    height_cm: float,
    waist_cm: float,
    neck_cm: float,
    hip_cm: float | None = None,   # Yalnızca kadınlar için
) -> float | None:
    """
    US Navy Body Fat Formula (DoD, 2004).
    Erkek:  %BF = 495 / (1.0324 - 0.19077*log10(waist-neck) + 0.15456*log10(height)) - 450
    Kadın:  %BF = 495 / (1.29579 - 0.35004*log10(waist+hip-neck) + 0.22100*log10(height)) - 450
    """
    try:
        if gender == "male":
            diff = waist_cm - neck_cm
            if diff <= 0:
                return None
            bf = 495 / (1.0324 - 0.19077 * math.log10(diff) + 0.15456 * math.log10(height_cm)) - 450
        else:
            if hip_cm is None or hip_cm <= 0:
                return None
            diff = waist_cm + hip_cm - neck_cm
            if diff <= 0:
                return None
            bf = 495 / (1.29579 - 0.35004 * math.log10(diff) + 0.22100 * math.log10(height_cm)) - 450
        return round(bf, 1)
    except (ValueError, ZeroDivisionError):
        return None


# ════════════════════════════════════════════════════════════════
#  KARVONEN HEDEF NABIZ (Zone 2 = %60-70)
# ════════════════════════════════════════════════════════════════

def calculate_heart_rate_zones(age: int, resting_hr: int = 60) -> dict[str, tuple[int, int]]:
    """
    Karvonen Formülü: Hedef HR = ((HRmax - HRrest) × %yoğunluk) + HRrest
    HRmax = 220 - yaş  (Tanaka: 208 - 0.7*yaş daha doğru ama basitlik için 220-yaş)
    """
    hr_max = 220 - age
    hrr = hr_max - resting_hr

    zones = {
        "Zone 1 (Aktif Toparlanma)": (
            round(hrr * 0.50 + resting_hr),
            round(hrr * 0.60 + resting_hr),
        ),
        "Zone 2 (Aerobik Temel / Yağ Yakımı)": (
            round(hrr * 0.60 + resting_hr),
            round(hrr * 0.70 + resting_hr),
        ),
        "Zone 3 (Aerobik Güç)": (
            round(hrr * 0.70 + resting_hr),
            round(hrr * 0.80 + resting_hr),
        ),
        "Zone 4 (Anaerobik Eşik)": (
            round(hrr * 0.80 + resting_hr),
            round(hrr * 0.90 + resting_hr),
        ),
        "Zone 5 (Maksimal)": (
            round(hrr * 0.90 + resting_hr),
            hr_max,
        ),
    }
    return zones


# ════════════════════════════════════════════════════════════════
#  GÜNLÜK SU HEDEFİ
# ════════════════════════════════════════════════════════════════

def calculate_water_goal(weight_kg: float, activity_level: str) -> int:
    """
    Temel kural: 35 ml/kg
    Aktif bireyler için +500 ml eklenir.
    """
    base = round(weight_kg * 35)
    if activity_level in ("active", "very_active"):
        base += 500
    elif activity_level == "moderate":
        base += 250
    return base


# ════════════════════════════════════════════════════════════════
#  TAM PROFİL HESAPLAMA (Tek seferlik çağrı)
# ════════════════════════════════════════════════════════════════

def compute_full_profile(
    weight_kg: float,
    height_cm: float,
    age: int,
    gender: str,
    activity_level: str,
    goal: str,
) -> dict:
    """Kullanıcı profili tamamlandığında tüm değerleri hesaplar."""
    bmr = calculate_bmr(weight_kg, height_cm, age, gender)
    tdee = calculate_tdee(bmr, activity_level)
    daily_calories = calculate_daily_calories(tdee, goal)
    macros = calculate_macros(weight_kg, daily_calories, goal)
    water_goal = calculate_water_goal(weight_kg, activity_level)

    return {
        "bmr": round(bmr, 1),
        "tdee": round(tdee, 1),
        "daily_calories": daily_calories,
        "protein_g": macros["protein_g"],
        "carbs_g": macros["carbs_g"],
        "fat_g": macros["fat_g"],
        "water_goal_ml": water_goal,
    }
