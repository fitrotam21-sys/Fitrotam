-- ═══════════════════════════════════════════════════════════════
--  FitRotam – Supabase Veritabanı Şeması
--  Supabase Dashboard → SQL Editor'a yapıştırın ve çalıştırın.
-- ═══════════════════════════════════════════════════════════════

-- ── 1. KULLANICI PROFİLLERİ ─────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id                  BIGSERIAL PRIMARY KEY,
    telegram_id         BIGINT      UNIQUE NOT NULL,
    username            TEXT,
    first_name          TEXT        NOT NULL,
    age                 INT         CHECK (age BETWEEN 10 AND 120),
    gender              TEXT        CHECK (gender IN ('male', 'female', 'other')),
    height_cm           NUMERIC(5,1),
    weight_kg           NUMERIC(5,2),
    goal                TEXT,           -- lose_weight | gain_muscle | body_recomp | maintenance | improve_health
    activity_level      TEXT,           -- sedentary | light | moderate | active | very_active
    city                TEXT,
    -- Hesaplanan / önbelleklenen değerler
    bmr                 NUMERIC(7,2),
    tdee                NUMERIC(7,2),
    daily_calories      INT,
    protein_g           INT,
    carbs_g             INT,
    fat_g               INT,
    water_goal_ml       INT         DEFAULT 2500,
    -- Uyku / DND penceresi
    sleep_start         TIME,           -- Örn: 23:00
    sleep_end           TIME,           -- Örn: 07:00
    -- AI Koç
    coach_enabled       BOOLEAN     DEFAULT FALSE,
    coach_name          TEXT,
    coach_character     TEXT        CHECK (coach_character IN ('demir', 'maya', 'bilge')),
    -- Meta
    onboarding_done     BOOLEAN     DEFAULT FALSE,
    created_at          TIMESTAMPTZ DEFAULT NOW(),
    updated_at          TIMESTAMPTZ DEFAULT NOW()
);

-- ── 2. GÜNLÜK TAKİP ─────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS daily_logs (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    log_date        DATE        NOT NULL DEFAULT CURRENT_DATE,
    -- Su (ml)
    water_ml        INT         DEFAULT 0,
    -- Adım
    steps           INT         DEFAULT 0,
    -- Uyku (saat – kesirli: 7.5 = 7s 30dk)
    sleep_hours     NUMERIC(4,2) DEFAULT 0,
    -- Kalori & Makro (gün toplamı, besin girişlerinden birikir)
    calories        INT         DEFAULT 0,
    protein_g       NUMERIC(6,1) DEFAULT 0,
    carbs_g         NUMERIC(6,1) DEFAULT 0,
    fat_g           NUMERIC(6,1) DEFAULT 0,
    -- Kilo (opsiyonel gün kaydı)
    weight_kg       NUMERIC(5,2),
    -- Meta
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (telegram_id, log_date)
);

-- ── 3. BESİN GİRİŞLERİ ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS food_entries (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    log_date        DATE        NOT NULL DEFAULT CURRENT_DATE,
    meal_type       TEXT        CHECK (meal_type IN ('breakfast','lunch','dinner','snack')),
    description     TEXT        NOT NULL,   -- Kullanıcının girdiği ham metin
    calories        INT,
    protein_g       NUMERIC(6,1),
    carbs_g         NUMERIC(6,1),
    fat_g           NUMERIC(6,1),
    ai_parsed       BOOLEAN     DEFAULT FALSE,   -- Gemini tarafından mı işlendi?
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── 4. VİTAMİN & TAKVİYE TAKİBİ ────────────────────────────────
CREATE TABLE IF NOT EXISTS supplements (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    name            TEXT        NOT NULL,       -- Örn: "D3 Vitamini", "Kreatin"
    dose            TEXT,                       -- Örn: "5g", "2000 IU"
    reminder_time   TIME,                       -- Hatırlatıcı saati
    is_active       BOOLEAN     DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS supplement_logs (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL,
    supplement_id   BIGINT      NOT NULL REFERENCES supplements(id) ON DELETE CASCADE,
    log_date        DATE        NOT NULL DEFAULT CURRENT_DATE,
    taken           BOOLEAN     DEFAULT FALSE,
    taken_at        TIMESTAMPTZ,
    UNIQUE (supplement_id, log_date)
);

-- ── 5. ANTRENMAN GÜNLÜĞÜ ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS workout_logs (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    log_date        DATE        NOT NULL DEFAULT CURRENT_DATE,
    workout_type    TEXT,       -- Örn: "PPL – Push", "Full Body", "Kardiyo"
    duration_min    INT,
    notes           TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── 6. VİZYEL DEĞİŞİM DEPOSU ────────────────────────────────────
CREATE TABLE IF NOT EXISTS progress_photos (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    photo_date      DATE        NOT NULL DEFAULT CURRENT_DATE,
    angle           TEXT        CHECK (angle IN ('front', 'side', 'back')),
    file_id         TEXT        NOT NULL,   -- Telegram file_id (ücretsiz depolama)
    weight_kg       NUMERIC(5,2),
    notes           TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── 7. HAFTALIK CHECK-IN ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS weekly_checkins (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    checkin_date    DATE        NOT NULL DEFAULT CURRENT_DATE,
    weight_kg       NUMERIC(5,2),
    -- Mezura ölçüleri (US Navy protokolü için)
    neck_cm         NUMERIC(5,1),
    waist_cm        NUMERIC(5,1),
    hip_cm          NUMERIC(5,1),    -- Kadınlar için
    body_fat_pct    NUMERIC(4,1),    -- Hesaplanan yağ %
    -- Güncellenmiş hedefler
    new_calories    INT,
    new_protein_g   INT,
    new_carbs_g     INT,
    new_fat_g       INT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── 8. HATIRLATICILAR ────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS reminders (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    reminder_type   TEXT        CHECK (reminder_type IN ('water','supplement','meal','workout','checkin')),
    reminder_time   TIME        NOT NULL,
    message_override TEXT,          -- Koç karakterine göre özel mesaj
    is_active       BOOLEAN     DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── 9. AI KOÇ SOHBET GEÇMİŞİ ────────────────────────────────────
CREATE TABLE IF NOT EXISTS coach_messages (
    id              BIGSERIAL PRIMARY KEY,
    telegram_id     BIGINT      NOT NULL REFERENCES users(telegram_id) ON DELETE CASCADE,
    role            TEXT        CHECK (role IN ('user','assistant')),
    content         TEXT        NOT NULL,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- ── İNDEKSLER ────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_daily_logs_tid_date     ON daily_logs(telegram_id, log_date);
CREATE INDEX IF NOT EXISTS idx_food_entries_tid_date   ON food_entries(telegram_id, log_date);
CREATE INDEX IF NOT EXISTS idx_supplement_logs_date    ON supplement_logs(supplement_id, log_date);
CREATE INDEX IF NOT EXISTS idx_coach_messages_tid      ON coach_messages(telegram_id, created_at);
CREATE INDEX IF NOT EXISTS idx_progress_photos_tid     ON progress_photos(telegram_id, photo_date);

-- ── OTOMATİK updated_at TETİKLEYİCİ ─────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trg_daily_logs_updated_at
    BEFORE UPDATE ON daily_logs
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
