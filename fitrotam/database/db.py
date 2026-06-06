"""
database/db.py – Supabase istemci sargısı.
Tüm veritabanı işlemleri buradan geçer; handler'lar ham SQL görmez.
"""
from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any, Optional

from supabase import create_client, Client

from config import SUPABASE_URL, SUPABASE_KEY

logger = logging.getLogger(__name__)

# ── Singleton bağlantı ──────────────────────────────────────────
_client: Optional[Client] = None


def get_client() -> Client:
    global _client
    if _client is None:
        _client = create_client(SUPABASE_URL, SUPABASE_KEY)
    return _client


# ════════════════════════════════════════════════════════════════
#  KULLANICI İŞLEMLERİ
# ════════════════════════════════════════════════════════════════

def get_user(telegram_id: int) -> Optional[dict]:
    """Kullanıcıyı telegram_id ile getirir. Yoksa None döner."""
    try:
        res = (
            get_client()
            .table("users")
            .select("*")
            .eq("telegram_id", telegram_id)
            .single()
            .execute()
        )
        return res.data
    except Exception:
        return None


def create_user(telegram_id: int, username: str, first_name: str) -> dict:
    """Yeni kullanıcı kaydı oluşturur (onboarding_done=False)."""
    payload = {
        "telegram_id": telegram_id,
        "username": username,
        "first_name": first_name,
        "onboarding_done": False,
    }
    res = get_client().table("users").insert(payload).execute()
    return res.data[0]


def update_user(telegram_id: int, **fields) -> dict:
    """Kullanıcının istenen alanlarını günceller."""
    res = (
        get_client()
        .table("users")
        .update(fields)
        .eq("telegram_id", telegram_id)
        .execute()
    )
    return res.data[0]


def upsert_user(telegram_id: int, **fields) -> dict:
    """Kullanıcı varsa günceller, yoksa oluşturur."""
    payload = {"telegram_id": telegram_id, **fields}
    res = (
        get_client()
        .table("users")
        .upsert(payload, on_conflict="telegram_id")
        .execute()
    )
    return res.data[0]


# ════════════════════════════════════════════════════════════════
#  GÜNLÜK LOG İŞLEMLERİ
# ════════════════════════════════════════════════════════════════

def get_or_create_daily_log(telegram_id: int, log_date: date | None = None) -> dict:
    """Günlük logu getirir; yoksa sıfır değerlerle oluşturur."""
    log_date = log_date or date.today()
    date_str = log_date.isoformat()

    try:
        res = (
            get_client()
            .table("daily_logs")
            .select("*")
            .eq("telegram_id", telegram_id)
            .eq("log_date", date_str)
            .single()
            .execute()
        )
        return res.data
    except Exception:
        # Kayıt yok → oluştur
        payload = {
            "telegram_id": telegram_id,
            "log_date": date_str,
            "water_ml": 0,
            "steps": 0,
            "sleep_hours": 0,
            "calories": 0,
            "protein_g": 0,
            "carbs_g": 0,
            "fat_g": 0,
        }
        res = get_client().table("daily_logs").insert(payload).execute()
        return res.data[0]


def add_water(telegram_id: int, ml: int) -> dict:
    """Günlük su değerine ekler."""
    log = get_or_create_daily_log(telegram_id)
    new_total = (log["water_ml"] or 0) + ml
    res = (
        get_client()
        .table("daily_logs")
        .update({"water_ml": new_total})
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


def update_daily_log(telegram_id: int, log_date: date | None = None, **fields) -> dict:
    """Günlük logda istenen alanları günceller."""
    log = get_or_create_daily_log(telegram_id, log_date)
    res = (
        get_client()
        .table("daily_logs")
        .update(fields)
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


# ════════════════════════════════════════════════════════════════
#  BESİN GİRİŞLERİ
# ════════════════════════════════════════════════════════════════

def add_food_entry(
    telegram_id: int,
    description: str,
    calories: int,
    protein_g: float,
    carbs_g: float,
    fat_g: float,
    meal_type: str = "snack",
    ai_parsed: bool = False,
    log_date: date | None = None,
) -> dict:
    """Besin girişi ekler ve günlük logu günceller."""
    log_date = log_date or date.today()
    date_str = log_date.isoformat()

    # Besin girişini kaydet
    entry_payload = {
        "telegram_id": telegram_id,
        "log_date": date_str,
        "meal_type": meal_type,
        "description": description,
        "calories": calories,
        "protein_g": protein_g,
        "carbs_g": carbs_g,
        "fat_g": fat_g,
        "ai_parsed": ai_parsed,
    }
    res = get_client().table("food_entries").insert(entry_payload).execute()
    entry = res.data[0]

    # Günlük toplamları güncelle
    log = get_or_create_daily_log(telegram_id, log_date)
    get_client().table("daily_logs").update({
        "calories":  (log["calories"]  or 0) + calories,
        "protein_g": (log["protein_g"] or 0) + protein_g,
        "carbs_g":   (log["carbs_g"]   or 0) + carbs_g,
        "fat_g":     (log["fat_g"]     or 0) + fat_g,
    }).eq("id", log["id"]).execute()

    return entry


def get_food_entries(telegram_id: int, log_date: date | None = None) -> list[dict]:
    """Gün içindeki tüm besin girişlerini döner."""
    date_str = (log_date or date.today()).isoformat()
    res = (
        get_client()
        .table("food_entries")
        .select("*")
        .eq("telegram_id", telegram_id)
        .eq("log_date", date_str)
        .order("created_at")
        .execute()
    )
    return res.data


# ════════════════════════════════════════════════════════════════
#  TAKVİYE İŞLEMLERİ
# ════════════════════════════════════════════════════════════════

def get_user_supplements(telegram_id: int) -> list[dict]:
    res = (
        get_client()
        .table("supplements")
        .select("*")
        .eq("telegram_id", telegram_id)
        .eq("is_active", True)
        .execute()
    )
    return res.data


def add_supplement(telegram_id: int, name: str, dose: str = "", reminder_time: str | None = None) -> dict:
    payload = {
        "telegram_id": telegram_id,
        "name": name,
        "dose": dose,
        "reminder_time": reminder_time,
    }
    res = get_client().table("supplements").insert(payload).execute()
    return res.data[0]


def log_supplement_taken(supplement_id: int, log_date: date | None = None) -> dict:
    date_str = (log_date or date.today()).isoformat()
    payload = {
        "supplement_id": supplement_id,
        "log_date": date_str,
        "taken": True,
        "taken_at": datetime.utcnow().isoformat(),
    }
    res = (
        get_client()
        .table("supplement_logs")
        .upsert(payload, on_conflict="supplement_id,log_date")
        .execute()
    )
    return res.data[0]


def get_supplement_logs(telegram_id: int, log_date: date | None = None) -> list[dict]:
    """Bugünün takviye durumunu getirir."""
    date_str = (log_date or date.today()).isoformat()
    # Takviyeler + bugünkü logları join ile çek
    res = (
        get_client()
        .table("supplements")
        .select("*, supplement_logs!left(taken, log_date)")
        .eq("telegram_id", telegram_id)
        .eq("is_active", True)
        .execute()
    )
    # Bugüne ait logu filtrele
    results = []
    for supp in res.data:
        logs = supp.get("supplement_logs") or []
        today_log = next((l for l in logs if l.get("log_date") == date_str), None)
        results.append({**supp, "taken_today": bool(today_log and today_log.get("taken"))})
    return results


# ════════════════════════════════════════════════════════════════
#  İLERLEME FOTOĞRAFLARI
# ════════════════════════════════════════════════════════════════

def save_progress_photo(
    telegram_id: int,
    file_id: str,
    angle: str = "front",
    weight_kg: float | None = None,
    notes: str = "",
) -> dict:
    payload = {
        "telegram_id": telegram_id,
        "photo_date": date.today().isoformat(),
        "angle": angle,
        "file_id": file_id,
        "weight_kg": weight_kg,
        "notes": notes,
    }
    res = get_client().table("progress_photos").insert(payload).execute()
    return res.data[0]


def get_progress_photos(telegram_id: int, limit: int = 20) -> list[dict]:
    res = (
        get_client()
        .table("progress_photos")
        .select("*")
        .eq("telegram_id", telegram_id)
        .order("photo_date", desc=True)
        .limit(limit)
        .execute()
    )
    return res.data


# ════════════════════════════════════════════════════════════════
#  AI KOÇ SOHBET GEÇMİŞİ
# ════════════════════════════════════════════════════════════════

def append_coach_message(telegram_id: int, role: str, content: str) -> dict:
    payload = {"telegram_id": telegram_id, "role": role, "content": content}
    res = get_client().table("coach_messages").insert(payload).execute()
    return res.data[0]


def get_coach_history(telegram_id: int, limit: int = 20) -> list[dict]:
    """Son N mesajı kronolojik sıraya göre döner."""
    res = (
        get_client()
        .table("coach_messages")
        .select("role, content")
        .eq("telegram_id", telegram_id)
        .order("created_at", desc=True)
        .limit(limit)
        .execute()
    )
    return list(reversed(res.data))


def clear_coach_history(telegram_id: int) -> None:
    get_client().table("coach_messages").delete().eq("telegram_id", telegram_id).execute()


# ════════════════════════════════════════════════════════════════
#  HATIRLATICILAR
# ════════════════════════════════════════════════════════════════

def get_active_reminders(telegram_id: int) -> list[dict]:
    res = (
        get_client()
        .table("reminders")
        .select("*")
        .eq("telegram_id", telegram_id)
        .eq("is_active", True)
        .execute()
    )
    return res.data


def upsert_reminder(telegram_id: int, reminder_type: str, reminder_time: str) -> dict:
    payload = {
        "telegram_id": telegram_id,
        "reminder_type": reminder_type,
        "reminder_time": reminder_time,
        "is_active": True,
    }
    res = (
        get_client()
        .table("reminders")
        .upsert(payload, on_conflict="telegram_id,reminder_type")
        .execute()
    )
    return res.data[0]


def deactivate_reminder(telegram_id: int, reminder_type: str) -> None:
    """Belirli bir hatırlatıcıyı pasif yapar (silmez, devre dışı bırakır)."""
    get_client().table("reminders").update({"is_active": False}).eq(
        "telegram_id", telegram_id
    ).eq("reminder_type", reminder_type).execute()


def reset_water(telegram_id: int) -> dict:
    """Bugünkü su değerini sıfırlar."""
    log = get_or_create_daily_log(telegram_id)
    res = (
        get_client()
        .table("daily_logs")
        .update({"water_ml": 0})
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


def get_all_users_with_water_reminders() -> list[dict]:
    """
    Aktif su hatırlatıcısı olan tüm kullanıcıları döner.
    Scheduler her dakika bu listeyi tarar.
    """
    try:
        res = (
            get_client()
            .table("reminders")
            .select(
                "telegram_id, reminder_time, "
                "users!inner(first_name, sleep_start, sleep_end, onboarding_done)"
            )
            .eq("reminder_type", "water")
            .eq("is_active", True)
            .execute()
        )
        rows = []
        for r in res.data:
            user_data = r.get("users") or {}
            if not user_data.get("onboarding_done"):
                continue
            rows.append({
                "telegram_id":   r["telegram_id"],
                "reminder_time": r["reminder_time"],   # "HH:MM:SS" veya "HH:MM"
                "sleep_start":   user_data.get("sleep_start"),
                "sleep_end":     user_data.get("sleep_end"),
                "first_name":    user_data.get("first_name", "Sporcu"),
            })
        return rows
    except Exception as exc:
        logger.error("get_all_users_with_water_reminders hatası: %s", exc)
        return []


# ════════════════════════════════════════════════════════════════
#  METRİK İŞLEMLERİ (Adım & Uyku)
# ════════════════════════════════════════════════════════════════

def add_steps(telegram_id: int, steps: int) -> dict:
    """Günlük adım sayısına ekler."""
    log          = get_or_create_daily_log(telegram_id)
    new_total    = (log.get("steps") or 0) + steps
    res = (
        get_client()
        .table("daily_logs")
        .update({"steps": new_total})
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


def set_steps(telegram_id: int, steps: int) -> dict:
    """Günlük adım sayısını doğrudan yazar (override)."""
    log = get_or_create_daily_log(telegram_id)
    res = (
        get_client()
        .table("daily_logs")
        .update({"steps": max(0, steps)})
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


def add_sleep(telegram_id: int, hours: float) -> dict:
    """Günlük uykuya saat ekler."""
    log       = get_or_create_daily_log(telegram_id)
    new_total = round((log.get("sleep_hours") or 0) + hours, 2)
    new_total = min(new_total, 24.0)   # 24 saatten fazla olamaz
    res = (
        get_client()
        .table("daily_logs")
        .update({"sleep_hours": new_total})
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


def set_sleep(telegram_id: int, hours: float) -> dict:
    """Günlük uyku süresini doğrudan yazar (override)."""
    log = get_or_create_daily_log(telegram_id)
    res = (
        get_client()
        .table("daily_logs")
        .update({"sleep_hours": round(min(max(hours, 0), 24), 2)})
        .eq("id", log["id"])
        .execute()
    )
    return res.data[0]


# ════════════════════════════════════════════════════════════════
#  TAKVİYE – EK İŞLEMLER
# ════════════════════════════════════════════════════════════════

def toggle_supplement(supplement_id: int, log_date: date | None = None) -> bool:
    """
    Takviyed'in bugünkü alım durumunu tersine çevirir.
    True  → Alındı olarak işaretlendi
    False → Alınmadı olarak geri alındı
    """
    date_str = (log_date or date.today()).isoformat()

    # Mevcut logu kontrol et
    try:
        res = (
            get_client()
            .table("supplement_logs")
            .select("id, taken")
            .eq("supplement_id", supplement_id)
            .eq("log_date", date_str)
            .single()
            .execute()
        )
        existing = res.data
    except Exception:
        existing = None

    if existing:
        new_taken = not existing["taken"]
        get_client().table("supplement_logs").update({
            "taken":    new_taken,
            "taken_at": datetime.utcnow().isoformat() if new_taken else None,
        }).eq("id", existing["id"]).execute()
    else:
        new_taken = True
        get_client().table("supplement_logs").insert({
            "supplement_id": supplement_id,
            "log_date":      date_str,
            "taken":         True,
            "taken_at":      datetime.utcnow().isoformat(),
            "telegram_id":   get_client()
                             .table("supplements")
                             .select("telegram_id")
                             .eq("id", supplement_id)
                             .single()
                             .execute()
                             .data["telegram_id"],
        }).execute()

    return new_taken


def delete_supplement(supplement_id: int) -> None:
    """Takviyeyi pasif yapar (soft delete)."""
    get_client().table("supplements").update({"is_active": False}).eq("id", supplement_id).execute()


# ════════════════════════════════════════════════════════════════
#  FOTOĞRAF İŞLEMLERİ – EK FONKSİYONLAR
# ════════════════════════════════════════════════════════════════

def get_first_photos_by_angle(telegram_id: int) -> dict[str, dict]:
    """
    Her açı için en eski fotoğrafı döner.
    Öncesi/Sonrası kolajı için 'öncesi' tarafı bu fonksiyondan gelir.
    Dönüş: {"front": {...}, "side": {...}, "back": {...}}
    """
    result: dict[str, dict] = {}
    for angle in ("front", "side", "back"):
        try:
            res = (
                get_client()
                .table("progress_photos")
                .select("*")
                .eq("telegram_id", telegram_id)
                .eq("angle", angle)
                .order("photo_date", desc=False)
                .limit(1)
                .execute()
            )
            if res.data:
                result[angle] = res.data[0]
        except Exception as exc:
            logger.warning("get_first_photos_by_angle hata (%s): %s", angle, exc)
    return result


def get_latest_photos_by_angle(telegram_id: int) -> dict[str, dict]:
    """
    Her açı için en yeni fotoğrafı döner.
    Öncesi/Sonrası kolajı için 'sonrası' tarafı buradan gelir.
    """
    result: dict[str, dict] = {}
    for angle in ("front", "side", "back"):
        try:
            res = (
                get_client()
                .table("progress_photos")
                .select("*")
                .eq("telegram_id", telegram_id)
                .eq("angle", angle)
                .order("photo_date", desc=True)
                .limit(1)
                .execute()
            )
            if res.data:
                result[angle] = res.data[0]
        except Exception as exc:
            logger.warning("get_latest_photos_by_angle hata (%s): %s", angle, exc)
    return result


def delete_progress_photo(photo_id: int) -> None:
    """Fotoğrafı kalıcı olarak siler."""
    get_client().table("progress_photos").delete().eq("id", photo_id).execute()


def get_photo_count(telegram_id: int) -> int:
    """Kullanıcının toplam fotoğraf sayısını döner."""
    try:
        res = (
            get_client()
            .table("progress_photos")
            .select("id", count="exact")
            .eq("telegram_id", telegram_id)
            .execute()
        )
        return res.count or 0
    except Exception:
        return 0


# ════════════════════════════════════════════════════════════════
#  HAFTALIK CHECK-IN İŞLEMLERİ
# ════════════════════════════════════════════════════════════════

def save_weekly_checkin(
    telegram_id: int,
    weight_kg:   float,
    neck_cm:     float,
    waist_cm:    float,
    hip_cm:      float | None,
    body_fat_pct: float | None,
    new_calories: int,
    new_protein_g: int,
    new_carbs_g:  int,
    new_fat_g:    int,
) -> dict:
    """Haftalık check-in kaydeder."""
    payload = {
        "telegram_id":    telegram_id,
        "checkin_date":   date.today().isoformat(),
        "weight_kg":      weight_kg,
        "neck_cm":        neck_cm,
        "waist_cm":       waist_cm,
        "hip_cm":         hip_cm,
        "body_fat_pct":   body_fat_pct,
        "new_calories":   new_calories,
        "new_protein_g":  new_protein_g,
        "new_carbs_g":    new_carbs_g,
        "new_fat_g":      new_fat_g,
    }
    res = get_client().table("weekly_checkins").insert(payload).execute()
    return res.data[0]


def get_checkin_history(telegram_id: int, limit: int = 12) -> list[dict]:
    """Son N haftalık check-in'i kronolijik sırayla döner."""
    res = (
        get_client()
        .table("weekly_checkins")
        .select("*")
        .eq("telegram_id", telegram_id)
        .order("checkin_date", desc=True)
        .limit(limit)
        .execute()
    )
    return res.data


def get_last_checkin(telegram_id: int) -> dict | None:
    """En son check-in'i döner. Yoksa None."""
    rows = get_checkin_history(telegram_id, limit=1)
    return rows[0] if rows else None
