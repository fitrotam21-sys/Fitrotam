"""
data/encyclopedia.py – FitRotam Bilgi Dünyası veri katmanı.

Yapı:
  CATEGORIES  : Sıralı kategori listesi (ana menü butonu sırası)
  ARTICLES    : { category_key: { article_key: Article } }

Her Article:
  title   : Başlık (buton metni)
  emoji   : Tek emoji (liste görünümü için)
  pages   : [str, str, ...]  → Telegram 4096 karakter sınırı nedeniyle
            uzun makaleler sayfalara bölünür.
            Sayfa 1 → /page komutu olmadan gösterilir.
            Sayfa 2+ → "▶️ Devam" butonu ile ilerletilir.

İçerik ilkeleri:
  - Her madde scannable: başlıklar bold, listeler emoji ile ayrılır.
  - Bilimsel kaynaklar parantez içinde kısaca anılır.
  - Türkçe ama terminoloji İngilizce orijinaliyle (parantezde) verilir.
"""
from __future__ import annotations

# ── Tip takma adı ────────────────────────────────────────────────
Article = dict   # {"title": str, "emoji": str, "pages": list[str]}


# ════════════════════════════════════════════════════════════════
#  KATEGORİ SIRASI (Ana menü gösterim sırası)
# ════════════════════════════════════════════════════════════════

CATEGORIES: list[dict] = [
    {"key": "supplements",   "emoji": "💊", "label": "Supplement Rehberi"},
    {"key": "biomechanics",  "emoji": "🦴", "label": "Kas Anatomisi & Biyomekanik"},
    {"key": "training",      "emoji": "🏋️", "label": "Antrenman Metotları"},
    {"key": "warmup",        "emoji": "🔥", "label": "Isınma & Mobilite"},
    {"key": "biochemistry",  "emoji": "🧬", "label": "Beslenme Biyokimyası"},
    {"key": "macros",        "emoji": "🥗", "label": "Makro & Mikro Derinliği"},
    {"key": "diets",         "emoji": "🍽", "label": "Popüler Diyetler"},
    {"key": "psychology",    "emoji": "🧠", "label": "Spor Psikolojisi"},
    {"key": "cellular",      "emoji": "⚗️", "label": "Hücresel Mekanizmalar"},
    {"key": "hormones",      "emoji": "⚡", "label": "Hormonal Yönetim"},
    {"key": "cardio",        "emoji": "❤️", "label": "Kardiyo & Kondisyon"},
    {"key": "habits",        "emoji": "🎯", "label": "Alışkanlık Bilimi"},
    {"key": "women",         "emoji": "🌸", "label": "Kadın Sporcular"},
    {"key": "longevity",     "emoji": "🌿", "label": "Longevity & Uzun Ömür"},
    {"key": "formulas",      "emoji": "📐", "label": "Matematik & Formüller"},
    {"key": "joints",        "emoji": "🦵", "label": "Eklem & Tendon Sağlığı"},
]


# ════════════════════════════════════════════════════════════════
#  MAKALELER
# ════════════════════════════════════════════════════════════════

ARTICLES: dict[str, dict[str, Article]] = {

    # ────────────────────────────────────────────────────────────
    # 1. SUPPLEMENT REHBERİ
    # ────────────────────────────────────────────────────────────
    "supplements": {
        "creatine": {
            "title": "Kreatin",
            "emoji": "💪",
            "pages": [
                (
                    "💊 *KREATİN — En Çok Araştırılan Supplement*\n\n"
                    "*Nedir?*\n"
                    "Kaslar ve beyinde doğal olarak bulunan, fosfokreatin (PCr) "
                    "deposunu dolduran bir azot bileşiği.\n\n"
                    "*Nasıl Çalışır?*\n"
                    "Yoğun egzersizde ATP hızla tükenir. Kreatin, "
                    "ADP + Pi → ATP reaksiyonunu hızlandırarak "
                    "*1-10 saniyelik patlayıcı güç* kapasitesini artırır.\n\n"
                    "*✅ Kanıtlanmış Faydalar*\n"
                    "▸ Maksimal güç & kuvvet +5–15%\n"
                    "▸ Sprint tekrarlama kapasitesi ↑\n"
                    "▸ Yüksek yoğunluklu antrenman hacmi ↑\n"
                    "▸ Kas hipertrofisi (dolaylı – daha fazla iş yapılır)\n"
                    "▸ Bilişsel fonksiyon & beyin sağlığı (2021 meta-analiz)\n\n"
                    "*Dozaj*\n"
                    "▸ Yükleme fazı _(opsiyonel)_: 20g/gün × 5–7 gün\n"
                    "▸ İdame: *3–5g/gün* (yemekle veya antrenman sonrası)\n"
                    "▸ Kreatin monohidrat → en ucuz, en çok çalışılmış form\n\n"
                    "*⚠️ Mitler vs. Gerçekler*\n"
                    "❌ _Kreatin saç döker_ → Kanıtsız; DHT çalışması metodolojik açıdan zayıf\n"
                    "❌ _Böbreklere zarar_ → Sağlıklı bireylerde 5 yıllık çalışmalarda etki yok\n"
                    "❌ _Steroid_ → Endojen bir molekül, dopinle alakasız\n"
                    "✅ _Su tutar_ → İlk 1–2 haftada 0.5–1kg intrasellüler su tutumu normaldir"
                ),
            ],
        },
        "whey": {
            "title": "Whey Protein",
            "emoji": "🥛",
            "pages": [
                (
                    "🥛 *WHEY PROTEİN — Sütten Gelen Anabolik Güç*\n\n"
                    "*Nedir?*\n"
                    "Peynir üretimi sırasında ayrılan süt serumundan elde edilen, "
                    "yüksek biyoyararlanımlı (%90–100) tam protein.\n\n"
                    "*Formlar & Farkları*\n"
                    "▸ *Konsantrat (%80):* Düşük fiyat, biraz laktoz/yağ\n"
                    "▸ *İzolat (%90+):* Laktoz intoleransı olanlara ideal\n"
                    "▸ *Hidrolizat:* Ön sindirilmiş → en hızlı emilim, en pahalı\n\n"
                    "*Ne Zaman İçilir?*\n"
                    "▸ Antrenman sonrası 30–60 dk penceresi abartılmıştır\n"
                    "▸ *Toplam günlük protein* miktarı zamandan daha önemlidir\n"
                    "▸ Sabah açken, öğün aralarında veya gece kasein ile kullanım etkilidir\n\n"
                    "*Dozaj*\n"
                    "▸ 25–40g/servis (0.4g/kg/öğün optimal emilim sınırı – Norton, 2023)\n"
                    "▸ Günde 2 servise bölmek fazla miktarda daha etkilidir\n\n"
                    "*Alternatifler (Vegan)*\n"
                    "▸ Bezelye + pirinç proteini kombinasyonu → whey'e yakın aminoasit profili\n"
                    "▸ Soya proteini → tam aminoasit, fitoöstrojen etkisi ihmal edilebilir"
                ),
            ],
        },
        "preworkout": {
            "title": "Pre-Workout & Kafein",
            "emoji": "⚡",
            "pages": [
                (
                    "⚡ *PRE-WORKOUT & KAFEİN*\n\n"
                    "*Kafein — Bilimin Onayladığı Ergojenik*\n"
                    "▸ Adenozin reseptörlerini bloke eder → yorgunluk algısını azaltır\n"
                    "▸ Adrenalin salınımını artırır → güç ve dayanıklılık ↑\n"
                    "▸ Etki başlangıcı: 30–60 dk | Yarı ömür: ~5 saat\n\n"
                    "*Optimal Doz*\n"
                    "▸ 3–6 mg/kg vücut ağırlığı (70kg kişi → 210–420mg)\n"
                    "▸ Tolerans gelişir → haftada 1–2 gün kaffein-free mola\n\n"
                    "*L-Theanine Sinerjisi* ✨\n"
                    "▸ Kafein (200mg) + Theanine (400mg) kombinasyonu\n"
                    "▸ Kafein'in anksiyete ve tremor yan etkisini azaltır\n"
                    "▸ *'Odaklı enerji'* hissi → en değerli pre-workout kombinasyonu\n\n"
                    "*Diğer Bileşenler*\n"
                    "▸ *Beta-Alanin:* Karnosin tamponlama → karıncalanma normaldir\n"
                    "▸ *Sitrülin Malat (6–8g):* Pompa + dayanıklılık ↑\n"
                    "▸ *Betain (2.5g):* Güç çıkışı, kanıt düzeyi orta\n\n"
                    "*⚠️ Dikkat*\n"
                    "❌ Uyumadan 6 saat önce kullanmaktan kaçın (uyku kalitesi bozulur)\n"
                    "❌ 'Proprietary blend' içeren markalar doz belirsizliği riski taşır"
                ),
            ],
        },
        "citrulline": {
            "title": "Sitrülin & BCAA/EAA",
            "emoji": "🧪",
            "pages": [
                (
                    "🧪 *SİTRÜLİN, BCAA ve EAA*\n\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━\n"
                    "*Sitrülin Malat*\n"
                    "▸ Arjinin öncülü → Nitrik Oksit (NO) artışı → vazodilatation\n"
                    "▸ Laktik asit ve amonyak tamponlama → yorgunluk gecikmesi\n"
                    "▸ *Doz:* 6–8g, antrenman 60 dk öncesi\n"
                    "▸ L-Sitrülin, Sitrülin Malat'tan daha safttır (eşdeğer doz için 2x)\n\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━\n"
                    "*BCAA vs. EAA — Hangisi?*\n\n"
                    "BCAA: Lösin, İzolösin, Valin (3 dallı zincir amino asit)\n"
                    "EAA: 9 esansiyel amino asit (BCAA dahil)\n\n"
                    "*Gerçek:* Yeterli protein (2g/kg/gün) tüketiyorsan\n"
                    "▸ BCAA → *büyük olasılıkla gereksiz*\n"
                    "▸ EAA → antrenman aralarında protein kaynağı yoksa faydalı\n\n"
                    "*BCAA Kullanım Senaryoları*\n"
                    "▸ Uzun süreli kardiyo (>60 dk) sırasında kas yıkımını önlemek\n"
                    "▸ Kalori kısıtlamasında aç karnına antrenman yapanlar\n"
                    "▸ Vegan diyette lösin eksikliğini kapatmak\n\n"
                    "*Mikro Besinler (Kısa Not)*\n"
                    "▸ D3 Vitamini: Testosteron + bağışıklık (2000–5000 IU/gün)\n"
                    "▸ Magnezyum: Uyku, kas kasılması, 400mg/gün\n"
                    "▸ Çinko: Testosteron sentezi, 25–45mg/gün\n"
                    "▸ Omega-3: İnflamasyon↓, DHA+EPA 2–3g/gün"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 2. KAS ANATOMİSİ & BİYOMEKANİK
    # ────────────────────────────────────────────────────────────
    "biomechanics": {
        "chest": {
            "title": "Göğüs & Scapular Retraction",
            "emoji": "💪",
            "pages": [
                (
                    "💪 *GÖĞÜS KASları & BİYOMEKANİK*\n\n"
                    "*Anatomi*\n"
                    "▸ *Pectoralis Major:* Klavikular (üst) + Sternal (alt) başlar\n"
                    "▸ *Pectoralis Minor:* Skapula stabilizasyonu\n"
                    "▸ *Serratus Anterior:* Skapulayı göğüs kafesine çeker\n\n"
                    "*Scapular Retraction — Neden Kritik?*\n"
                    "Skapulayı geri-aşağı çekmek (retraksiyon + depresyon):\n"
                    "▸ Omuz eklemini merkeze alır → rotator cuff korunur\n"
                    "▸ Göğüs kasını daha fazla gerilim altında tutar\n"
                    "▸ Bench press'te güvenli ve etkili kaldırış pozisyonu sağlar\n\n"
                    "*Üst vs. Alt Göğüs Aktivasyonu*\n"
                    "▸ İnkline bench (30–45°) → Klavikular başı vurgular\n"
                    "▸ Flat bench → Genel aktivasyon, sternal ağırlıklı\n"
                    "▸ Dekline bench → Alt sternal; fonksiyonel önemi sınırlı\n\n"
                    "*Zihin-Kas Bağlantısı (Mind-Muscle Connection)*\n"
                    "▸ Hareket boyunca göğüs kasının sıkıştığını hissetmeye odaklan\n"
                    "▸ Daha hafif ağırlık + tam ROM > ağır ağırlık + kısmi ROM\n"
                    "▸ Araştırmalar: Kas aktivasyonunu bilinçli düşünmek EMG aktivitesini %20+ artırır\n\n"
                    "*Negatif Tekrar (Eksantrik Faz)*\n"
                    "▸ Ağırlığı 3–4 saniyede indirmek → mekanik gerilimi artırır\n"
                    "▸ Hipertrofi için konsantrik kadar önemlidir\n"
                    "▸ DOMS'u artırır — deload haftalarında azalt"
                ),
            ],
        },
        "back": {
            "title": "Sırt Anatomisi & Çekiş Hareketleri",
            "emoji": "🔙",
            "pages": [
                (
                    "🔙 *SIRT ANATOMİSİ*\n\n"
                    "*Ana Kaslar*\n"
                    "▸ *Latissimus Dorsi:* En geniş sırt kası — çekiş, addüksiyon\n"
                    "▸ *Trapezius (Üst/Orta/Alt):* Skapula kontrolü\n"
                    "▸ *Rhomboidler:* Skapula retraksiyonu\n"
                    "▸ *Erector Spinae:* Omurga ekstansiyonu — deadlift'in temeli\n"
                    "▸ *Teres Major/Minor:* Lat'ın yardımcıları\n\n"
                    "*Pull-Up vs. Lat Pulldown*\n"
                    "Pull-up: Vücut ağırlığı → nöromüsküler aktivasyon daha yüksek\n"
                    "Lat Pulldown: Ağırlık ayarlanabilir → başlangıç ve yüksek hacim için ideal\n\n"
                    "*Kürek Çekme Biyomekaniği*\n"
                    "▸ Dirsekleri vücuda yakın tut → lat aktivasyonu maksimum\n"
                    "▸ Dirsekleri dışa aç → üst sırt/rhomboid aktivasyonu\n"
                    "▸ Skapulayı hareket sonunda sıkıştır (tam kontraksiyon)\n\n"
                    "*Sakatlık Önleme*\n"
                    "▸ Deadlift'te nötral omurga → lumbar fleksiyondan kaçın\n"
                    "▸ Bracing (hipresif stabilizasyon): Derin nefes al, karın sert tut\n"
                    "▸ Hip hinge pattern'i öğrenmek her çekiş/deadlift için temel"
                ),
            ],
        },
        "legs": {
            "title": "Bacak Anatomisi & Squat Biyomekaniği",
            "emoji": "🦵",
            "pages": [
                (
                    "🦵 *BACAK ANATOMİSİ & SQUAT BİYOMEKANİĞİ*\n\n"
                    "*Ana Kaslar*\n"
                    "▸ *Quadriceps (4 baş):* Diz ekstansiyonu — squat/leg press\n"
                    "▸ *Hamstrings (3 baş):* Diz fleksiyonu + kalça ekstansiyonu\n"
                    "▸ *Gluteus Maximus/Medius/Minimus:* Kalça gücü merkezi\n"
                    "▸ *Gastrocnemius & Soleus:* Baldır — ayak plantar fleksiyonu\n\n"
                    "*Squat Derinliği*\n"
                    "▸ Paralel veya altı (ATG) → Glute aktivasyonu maksimum\n"
                    "▸ Kısmi squat → Quad dominant, glute aktivasyonu düşük\n"
                    "▸ Dizler ayak parmak hizasını geçmeli → normal, sakıncalı değil\n\n"
                    "*Duruş Genişliği*\n"
                    "▸ Dar duruş → Quad dominant\n"
                    "▸ Geniş duruş → Adductor + Glute dominant\n"
                    "▸ Ayak açısı kalça anatomisine göre değişir (bireysel)\n\n"
                    "*Romanian Deadlift — Hamstring Ustası*\n"
                    "▸ Tam eksantrik uzama → distal hamstring hipertrofisi\n"
                    "▸ Diz hafif bükük, bel nötral, kalçayı geriye it\n\n"
                    "*Sakatlık Önleme*\n"
                    "▸ Diz valgus (içe çöküş) → Glute med zayıflığı sinyali\n"
                    "▸ Lateral band walk, clamshell → glute med güçlendirme\n"
                    "▸ Ayak bileği mobilitesi squat derinliğini doğrudan etkiler"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 3. ANTRENMAN METOTLARI
    # ────────────────────────────────────────────────────────────
    "training": {
        "progressive_overload": {
            "title": "Progressive Overload",
            "emoji": "📈",
            "pages": [
                (
                    "📈 *PROGRESSİVE OVERLOAD — İlerlemenin Tek Yasası*\n\n"
                    "*Tanım:*\n"
                    "Kas ve sinir sistemini zamanla artan bir stres ile karşılaştırma "
                    "prensibi. Hipertrofi ve güç kazanımının *tek zorunlu koşulu*.\n\n"
                    "*Overload Yöntemleri (hepsi geçerli)*\n"
                    "1️⃣ *Ağırlık artışı* → En klasik yol\n"
                    "2️⃣ *Tekrar artışı* → Aynı ağırlık, fazla tekrar\n"
                    "3️⃣ *Set artışı* → Daha fazla hacim\n"
                    "4️⃣ *ROM artışı* → Daha derin hareket\n"
                    "5️⃣ *Dinlenme süresi azaltma* → Yoğunluk artışı\n"
                    "6️⃣ *Tempo manipülasyonu* → Yavaş eksantrik\n\n"
                    "*Pratik Uygulama*\n"
                    "▸ 'Double progression' modeli: Hedef 8–12 tekrar\n"
                    "  → 12 tekrara ulaşınca ağırlığı %5–10 artır\n"
                    "▸ Her antrenman ağırlık artırmak gerekmez — bu 'advanced' sporcular için zaten mümkün değildir\n"
                    "▸ Log tut: Dün ne kaldırdığını bilmeden ilerleme olmaz\n\n"
                    "*⚠️ Tuzaklar*\n"
                    "❌ Form bozularak overload → sakatlık garantisi\n"
                    "❌ Sürekli ağır çalışma → deload yapmazsan plateau\n"
                    "❌ Overload olmadan 'pump' antrenmanı → uzun vadede yetersiz"
                ),
            ],
        },
        "rpe_rir": {
            "title": "RPE / RIR Kavramları",
            "emoji": "🎯",
            "pages": [
                (
                    "🎯 *RPE & RIR — Yoğunluğu Ölçmenin Akıllı Yolu*\n\n"
                    "*RPE (Rate of Perceived Exertion)*\n"
                    "1–10 skalası → 10 = gerçek maksimum\n"
                    "▸ RPE 7 → Rahat, 3 tekrar daha yapabilirdin\n"
                    "▸ RPE 8 → 2 tekrar rezerv\n"
                    "▸ RPE 9 → 1 tekrar rezerv\n"
                    "▸ RPE 10 → Sete tam devam ettin\n\n"
                    "*RIR (Reps in Reserve)*\n"
                    "RPE'nin tersine çevrilmiş hali — daha somut:\n"
                    "▸ RIR 3 = 3 tekrar daha yapabilirdin → RPE 7\n"
                    "▸ RIR 0 = Failure → RPE 10\n\n"
                    "*Neden Kullanmalısın?*\n"
                    "▸ %1RM hesapları her gün değişir (uyku, stres, beslenme)\n"
                    "▸ RPE/RIR → o günkü gerçek kapasiteni yansıtır\n"
                    "▸ Hypertrofi için en etkili alan: *RIR 0–3* (failure'a yakın)\n\n"
                    "*Deload Haftası*\n"
                    "▸ Her 4–8 haftada 1 hafta yük azalt (RPE 5–6)\n"
                    "▸ Tendon & bağ dokuları kas kadar hızlı adapte olmaz — deload onlar içindir\n"
                    "▸ Hacim %40–60 azalt, ağırlığı koru veya biraz düşür\n"
                    "▸ Deload sonrası performans artışı (supercompensation) normaldir"
                ),
            ],
        },
        "splits": {
            "title": "PPL vs. Full Body vs. Bro Split",
            "emoji": "📅",
            "pages": [
                (
                    "📅 *ANTRENMAN SPLIT KARŞILAŞTIRMASI*\n\n"
                    "*Bro Split (Günde 1 kas grubu)*\n"
                    "Pazartesi: Göğüs | Salı: Sırt | Çarşamba: Omuz…\n"
                    "✅ Her kas için yüksek hacim\n"
                    "❌ Kas grubu haftada 1 çalışılır → protein sentez frekansı düşük\n"
                    "❌ Başlangıç-orta seviye için verimsiz\n\n"
                    "*PPL (Push-Pull-Legs)*\n"
                    "İtme (göğüs/omuz/tricep) | Çekme (sırt/bicep) | Bacak\n"
                    "Haftada 3 gün = 1x frekans | Haftada 6 gün = 2x frekans\n"
                    "✅ Kaslar haftada 2 çalışılır → araştırmalar %40+ daha iyi gelişim gösterir\n"
                    "✅ Hacim ve frekans dengesi → orta-ileri seviye ideal\n\n"
                    "*Full Body*\n"
                    "Her seansta tüm vücut, 3–4 gün/hafta\n"
                    "✅ En yüksek kas frekansı (3x/hafta)\n"
                    "✅ Başlangıç seviyesi için en etkili\n"
                    "✅ Az gün, yüksek verim\n"
                    "❌ İleri seviyede her kasın hacmini sığdırmak zorlaşır\n\n"
                    "*🏆 Araştırma Kararı (Schoenfeld, 2016)*\n"
                    "Eşit haftalık hacimde → frekans pek fark yaratmaz\n"
                    "Ama daha yüksek frekanstaki sporcular *daha fazla hacim* yapar\n"
                    "→ Dolaylı olarak 2x frekans (PPL/Upper-Lower) öne çıkar"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 4. ISINMA & MOBİLİTE
    # ────────────────────────────────────────────────────────────
    "warmup": {
        "dynamic_static": {
            "title": "Dinamik vs. Statik Esneme",
            "emoji": "🤸",
            "pages": [
                (
                    "🤸 *DİNAMİK vs. STATİK ESNEME*\n\n"
                    "*Statik Esneme*\n"
                    "Kası belirli pozisyonda 30–60 saniye tutmak.\n"
                    "▸ ✅ Antrenman SONRASI → esneklik gelişimi için ideal\n"
                    "▸ ❌ Antrenman ÖNCESİ → güç çıkışını %5–8 düşürür (meta-analiz)\n\n"
                    "*Dinamik Isınma*\n"
                    "Kontrollü hareket genişliğinde aktif hareketler.\n"
                    "▸ ✅ Antrenman öncesi → kan akışı ↑, vücut ısısı ↑\n"
                    "▸ ✅ Eklem sıvısı (sinovyal) aktive olur → sürtünme azalır\n"
                    "▸ ✅ Nöromüsküler hazırlanma\n\n"
                    "*10 Dakikalık Optimal Isınma Protokolü*\n"
                    "1. Genel ısınma: 3–5 dk yürüyüş/hafif kardiyo\n"
                    "2. Dinamik esneme: Leg swing, arm circle, hip circle (2 dk)\n"
                    "3. Aktivasyon: Antrenmanın konusuna göre (2–3 dk)\n"
                    "4. Rampa setleri: Çalışma ağırlığının %50, %70, %90 ile 1–2 set\n\n"
                    "*Kalça Mobilitesi — Squat Kalitesini Belirler*\n"
                    "▸ 90/90 stretch, pigeon pose, koşak kol dönüşü\n"
                    "▸ Hip flexor stretchi (lunge pozisyonu): Oturanlarda kritik\n\n"
                    "*Ayak Bileği Mobilitesi*\n"
                    "▸ Kısıtlı dorsifleksiyon → squat'ta topuk kalkar, bel yükü ↑\n"
                    "▸ Duvar stretchi: 5 cm mesafeden 15 tekrar, 3 set/ayak\n"
                    "▸ Squat'a ince levha veya plak altına topuk → geçici çözüm"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 5. BESLENME BİYOKİMYASI
    # ────────────────────────────────────────────────────────────
    "biochemistry": {
        "bmr_tdee": {
            "title": "BMR, TDEE ve NEAT",
            "emoji": "🔬",
            "pages": [
                (
                    "🔬 *ENERJİ METABOLİZMASI: BMR, TDEE, NEAT*\n\n"
                    "*BMR (Bazal Metabolik Hız)*\n"
                    "Tamamen dinlenik hâlde, 24 saatte yaktığın kalori.\n"
                    "Mifflin-St Jeor (en doğru genel formül):\n"
                    "▸ Erkek: 10×kg + 6.25×cm − 5×yaş + 5\n"
                    "▸ Kadın: 10×kg + 6.25×cm − 5×yaş − 161\n\n"
                    "*NEAT (Non-Exercise Activity Thermogenesis)*\n"
                    "Egzersiz dışı tüm hareketten yakılan kalori:\n"
                    "Yürüme, el kol hareketi, ayakta durma, titreme…\n"
                    "▸ NEAT kişiler arası *günde 2000 kcal'e kadar* fark yaratabilir\n"
                    "▸ Diyette NEAT %30'a kadar düşer (adaptif termogenez)\n"
                    "▸ Çözüm: Adım sayısını yüksek tut (7000–10000+/gün)\n\n"
                    "*TEF (Termic Effect of Food)*\n"
                    "Besinleri sindirmek için harcanan enerji:\n"
                    "▸ Protein: %25–30 → 100kcal protein → net 70–75kcal\n"
                    "▸ Karbonhidrat: %6–8\n"
                    "▸ Yağ: %2–3\n"
                    "→ Protein hem doyurucu hem de en az 'net' kalori taşıyan makro\n\n"
                    "*TDEE = BMR × PAL (Aktivite Çarpanı)*\n"
                    "▸ 1.2 Hareketsiz | 1.375 Hafif | 1.55 Orta | 1.725 Aktif | 1.9 Aşırı aktif\n\n"
                    "*Kalori Denkliği*\n"
                    "▸ Açık (deficit): TDEE'den az → yağ kaybı\n"
                    "▸ Fazla (surplus): TDEE'den fazla → kas/yağ kazanımı\n"
                    "▸ 500 kcal/gün açık → ~0.5 kg/hafta yağ kaybı (teorik)"
                ),
            ],
        },
        "lean_vs_dirty": {
            "title": "Lean Bulk vs. Dirty Bulk",
            "emoji": "⚖️",
            "pages": [
                (
                    "⚖️ *LEAN BULK vs. DIRTY BULK*\n\n"
                    "*Dirty Bulk*\n"
                    "TDEE'nin %20–50+ üstünde yeme, besin kalitesi gözetmeksizin.\n"
                    "✅ Maksimum kas kazanımı hızı\n"
                    "❌ Fazla yağ kazanımı → cut süreci daha uzun\n"
                    "❌ İnsülin duyarlılığı azalır → anabolik etkinlik düşer\n"
                    "❌ Sağlık belirteçleri (lipid, glukoz) olumsuz etkilenir\n\n"
                    "*Lean Bulk (Temiz Hacim)*\n"
                    "TDEE + 200–400 kcal surplus, besin kalitesi yüksek.\n"
                    "✅ Yağ kazanımı minimize — 'rekomp'a yakın\n"
                    "✅ İnsülin duyarlılığı korunur\n"
                    "✅ Uzun vadede sürdürülebilir\n"
                    "❌ Kas kazanım hızı daha yavaş\n\n"
                    "*Araştırma Gerçeği*\n"
                    "Kas dokusu kazanım hızı fizyolojik olarak sınırlıdır:\n"
                    "▸ Başlangıç: ~1–1.5 kg/ay (kas)\n"
                    "▸ Orta: ~0.5–1 kg/ay\n"
                    "▸ İleri: ~0.25–0.5 kg/ay\n"
                    "→ Bu sınırın üstündeki surplus = yağa dönüşür\n\n"
                    "*Sonuç:* Orta-ileri sporcular için lean bulk + iyi protein\n"
                    "her zaman dirty bulk'tan daha verimlidir."
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 6. MAKRO & MİKRO DERİNLİĞİ
    # ────────────────────────────────────────────────────────────
    "macros": {
        "protein_bio": {
            "title": "Protein Biyoyararlanımı & Dağılımı",
            "emoji": "🥩",
            "pages": [
                (
                    "🥩 *PROTEİN BİYOYARARLANIMI*\n\n"
                    "*DIAAS Skoru (Yeni Altın Standart)*\n"
                    "▸ Yumurta: 1.13 🏆 (en yüksek)\n"
                    "▸ Whey: 1.09\n"
                    "▸ Sığır eti: 1.11\n"
                    "▸ Soya: 0.91\n"
                    "▸ Bezelye: 0.82\n"
                    "▸ Buğday: 0.41\n\n"
                    "*Lösin Eşiği — Anabolik Tetikleyici*\n"
                    "Protein sentezini başlatmak için öğün başına\n"
                    "~2–3g lösin gerekir → whey, yumurta, et bu eşiği kolaylıkla aşar\n\n"
                    "*Dağıtım Stratejisi*\n"
                    "▸ 3–4 öğüne eşit dağıtım → her öğün 30–40g protein\n"
                    "▸ Araştırmalar: Eşit dağıtım, tek büyük öğüne göre %25 daha iyi\n\n"
                    "*Gece Proteini*\n"
                    "▸ Uyku öncesi 30–40g kazein → gece boyu kas protein sentezi\n"
                    "▸ Cottage cheese, süzme peynir, greek yoğurt mükemmel kaynaklar"
                ),
            ],
        },
        "glycemic": {
            "title": "Glisemik İndeks & Glikojen",
            "emoji": "🍞",
            "pages": [
                (
                    "🍞 *GLİSEMİK İNDEKS, GLİKOJEN & SU TUTUMU*\n\n"
                    "*Glisemik İndeks (Gİ) vs. Glisemik Yük (GY)*\n"
                    "▸ Gİ: 50g karbonhidratın kan şekerini ne kadar yükselttiği\n"
                    "▸ GY = Gİ × gerçek porsiyon karbonhidratı / 100\n"
                    "▸ Karpuz yüksek Gİ (80) ama düşük GY (5) → pratikte sorunsuz\n\n"
                    "*Glikojen Depoları*\n"
                    "▸ Karaciğer: ~100g | Kaslar: ~400–500g toplam\n"
                    "▸ Her 1g glikojen → 3–4g su tutar\n"
                    "▸ Low-carb başlarken 1–2kg hızlı kilo kaybı = su + glikojen, yağ değil\n"
                    "▸ Yüksek karbonhidrat günü → ertesi sabah 1–2kg artış = su, yağ değil\n\n"
                    "*Antrenman İçin Karbonhidrat Zamanlaması*\n"
                    "▸ Antrenman öncesi (60–90 dk): Orta Gİ, 30–60g karbo\n"
                    "▸ Antrenman sonrası: Yüksek Gİ + protein → resintez hızlanır\n"
                    "▸ Dinlenme günlerinde karbo miktarını azaltmak mümkün\n\n"
                    "*Sağlıklı Yağlar & Testosteron*\n"
                    "▸ Yağ tüketimini toplam kalorinin <%15 altına düşürmek testosteron↓\n"
                    "▸ Doymuş yağ + tekli doymamış (zeytinyağı, avokado) → testosteron sentezi\n"
                    "▸ Trans yağ: Her durumda zararlı, kaçın\n\n"
                    "*Lif (Fiber) Tüketimi*\n"
                    "▸ 25–35g/gün → bağırsak sağlığı, tokluk, insulin sensitivity ↑\n"
                    "▸ Sebze, baklagil, tam tahıl, meyve\n"
                    "▸ Yüksek lif + yüksek protein → en tok hissettiren kombinasyon"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 7. POPÜLER DİYETLER
    # ────────────────────────────────────────────────────────────
    "diets": {
        "if": {
            "title": "Aralıklı Oruç (IF)",
            "emoji": "⏰",
            "pages": [
                (
                    "⏰ *ARALIKLI ORUÇ (Intermittent Fasting)*\n\n"
                    "*En Yaygın Protokoller*\n"
                    "▸ *16:8* → 16 saat oruç, 8 saat yeme penceresi\n"
                    "▸ *18:6* → Daha dar pencere\n"
                    "▸ *5:2* → Haftada 2 gün 500kcal kısıtlama\n\n"
                    "*✅ Gerçek Faydalar*\n"
                    "▸ Kalori kontrolü kolaylaşır (daha az öğün → daha az fırsat)\n"
                    "▸ İnsülin duyarlılığı ↑ (bazı çalışmalar)\n"
                    "▸ Otofaji aktivasyonu (>16–20 saat oruçta belirgin)\n\n"
                    "*⚠️ Sınırlamalar*\n"
                    "▸ Eşit kalorili kontrollerle kıyaslandığında *metabolik avantajı minimal*\n"
                    "▸ Yüksek hacimli antrenmanla zorlayıcı olabilir\n"
                    "▸ Sabah antrenmanı yapanlar için yetersiz yakıt sorunu\n\n"
                    "*IF + Kas Kazanımı*\n"
                    "▸ Mümkündür ama protein dağılımı bozulur (tek öğüne yığılır)\n"
                    "▸ Çözüm: Oruç penceresini antrenman etrafında planla"
                ),
            ],
        },
        "keto_iifym": {
            "title": "Ketojenik Diyet & IIFYM",
            "emoji": "🥑",
            "pages": [
                (
                    "🥑 *KETOJENİK DİYET & IIFYM*\n\n"
                    "*Ketojenik Diyet*\n"
                    "Karbonhidrat <20–50g/gün → Karaciğer keton cisimcikleri üretir\n\n"
                    "✅ İnsülin spike'larını önler\n"
                    "✅ Başlangıçta hızlı kilo kaybı (glikojen + su)\n"
                    "✅ Epilepsi ve bazı nörolojik durumlar için kanıtlı\n"
                    "❌ Yüksek yoğunluklu antrenman performansı düşer\n"
                    "❌ İlk 2–4 hafta 'keto gribi' (baş ağrısı, halsizlik)\n"
                    "❌ Uzun vadede uyum güçlüğü ve sosyal kısıtlılık\n"
                    "❌ Eşit kalorili kontrolde diğer diyetlerden üstün değil\n\n"
                    "━━━━━━━━━━━━━━━━━━━━━━━\n"
                    "*IIFYM (If It Fits Your Macros)*\n"
                    "'%80 temiz — %20 esnek' kuralı:\n\n"
                    "▸ Günlük protein, karbo, yağ hedeflerini tut\n"
                    "▸ Kalorilerin %80'i mikro-besin açısından zengin gıdalardan\n"
                    "▸ %20 → keyif için herhangi bir gıda\n\n"
                    "✅ Psikolojik sürdürülebilirlik ↑ (yasaklı yiyecek yok)\n"
                    "✅ Sosyal hayatla uyumlu\n"
                    "✅ Binge eating riskini azaltır\n"
                    "❌ Mikro besinler gözetilmezse yetersizlik riski\n"
                    "❌ 'Kalori saymak' titizlik gerektirir"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 8. PSİKOLOJİ
    # ────────────────────────────────────────────────────────────
    "psychology": {
        "cheat_refeed": {
            "title": "Cheat Meal vs. Refeed",
            "emoji": "🍕",
            "pages": [
                (
                    "🍕 *CHEAT MEAL vs. REFEED*\n\n"
                    "*Cheat Meal*\n"
                    "Plansız/duygusal yüksek kalori öğünü.\n"
                    "▸ Psikolojik rahatlama sağlar\n"
                    "▸ Kontrolsüz cheat → günlük açığı tamamen silip fazlaya dönüşebilir\n"
                    "▸ Öğün değil, tüm gün 'cheat day' → 2000–4000kcal ekstra yaygın\n\n"
                    "*Refeed Günü (Bilimsel Yaklaşım)*\n"
                    "Planlı, yüksek karbonhidratlı, kalori bakımından maintenance:\n"
                    "▸ Leptin seviyesini geçici artırır → metabolik adaptasyonu yavaşlatır\n"
                    "▸ Glikojen depolarını doldurur → sonraki antrenman kalitesi ↑\n"
                    "▸ Zihinsel mola → diyete devam motivasyonu\n"
                    "▸ Şişlik/ödem normaldir — 1–2 gün içinde geçer\n\n"
                    "*⚠️ Binge Eating (Tıkınırcasına Yeme)*\n"
                    "Kontrol kaybı + büyük miktarda yeme + suçluluk döngüsü:\n"
                    "▸ Kısıtlayıcı diyetin psikolojik geri tepmesi\n"
                    "▸ IIFYM veya daha az kısıtlayıcı diyet → binge riski azalır\n"
                    "▸ Yeme bozukluğu belirtileri varsa profesyonel destek şart\n\n"
                    "*Stres & Ödem Yönetimi*\n"
                    "▸ Yüksek kortizol → sodyum tutulumu → 1–3 kg ödem\n"
                    "▸ Uyku, meditasyon, stres yönetimi → kortizol ↓ → ödem azalır\n"
                    "▸ Baskı altında kilo artışı → gerçek yağ değil, su tutulumu"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 9. HÜCRESEL MEKANİZMALAR
    # ────────────────────────────────────────────────────────────
    "cellular": {
        "fat_loss": {
            "title": "Lipoliz, Oksidasyon & İnatçı Yağlar",
            "emoji": "🔬",
            "pages": [
                (
                    "🔬 *YAĞ YAKIMI HÜCRESEL MEKANİZMASI*\n\n"
                    "*Lipoliz vs. Oksidasyon*\n"
                    "▸ *Lipoliz:* Yağ hücresindeki trigliseritlerin serbest yağ "
                    "asidine parçalanması (hormona bağlı lipaz aktivasyonu)\n"
                    "▸ *Oksidasyon:* Serbest yağ asitlerinin mitokondride yakılması\n"
                    "▸ İkisi birlikte gerçekleşmezse → yağ asitleri tekrar depolanır!\n\n"
                    "*Alfa & Beta Adrenerjik Reseptörler*\n"
                    "▸ Beta reseptörleri → Lipolizi BAŞLATIR (adrenalin etkisi)\n"
                    "▸ Alfa reseptörleri → Lipolizi DURDURUR (insülin etkisi)\n"
                    "▸ İnatçı yağ bölgeleri (alt karın, kalça) → daha fazla alfa reseptörü\n"
                    "▸ Kafein → alfa reseptörü antagonisti → inatçı bölgelerde lipolizi kolaylaştırır\n\n"
                    "*Body Recomposition (Aynı Anda Kas + Yağ Yakımı)*\n"
                    "▸ Başlangıç seviyesi veya uzun süre antrenman yapmamış sporcular\n"
                    "▸ Yüksek protein (2.2–2.6g/kg) + kalori bakımı (maintenance)\n"
                    "▸ Progresif yüklenme + uyku + stres yönetimi\n"
                    "▸ İleri seviyede zor ama imkânsız değil — süreç çok yavaştır"
                ),
            ],
        },
        "hypertrophy": {
            "title": "Kas Büyümesi: 3 Mekanizma",
            "emoji": "💪",
            "pages": [
                (
                    "💪 *KAS HİPERTROFİSİNİN 3 MEKANİZMASI*\n\n"
                    "*(Schoenfeld, 2010 — Klasik Model)*\n\n"
                    "*1. Mekanik Gerilim (Mechanical Tension)*\n"
                    "▸ Kasın uzarken yüke karşı koyması (eksantrik + izometrik)\n"
                    "▸ mTOR aktivasyonu → protein sentezi başlar\n"
                    "▸ *En önemli mekanizma* — ağır, tam ROM çalışma\n\n"
                    "*2. Metabolik Stres*\n"
                    "▸ Laktat, H+, fosfat birikimi → 'pump' hissi\n"
                    "▸ IGF-1, GH, testosteron yerel salınımı\n"
                    "▸ Hücre şişmesi → hipertrofik sinyal\n"
                    "▸ Yüksek tekrar, kısa dinlenme aralıkları\n\n"
                    "*3. Kas Hasarı*\n"
                    "▸ Mikroçatlaklar → inflamasyon → satelit hücre aktivasyonu\n"
                    "▸ DOMS'un kaynağı\n"
                    "▸ *Önemli:* Kas hasarı hipertrofi için gerekli değil, yan üründür\n"
                    "▸ Aşırı kas hasarı → toparlanma uzar, performans düşer\n\n"
                    "*Anabolik Pencere Miti*\n"
                    "▸ 'Antrenman sonrası 30 dakika protein içmezsen kas yakmaz' → YANLIŞ\n"
                    "▸ Günlük toplam protein (1.6–2.2g/kg) > zamanlama\n"
                    "▸ Uzun süreli açlık durumu (6h+) antrenman öncesi varsa → sonrası önem kazanır"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 10. HORMONAL YÖNETİM
    # ────────────────────────────────────────────────────────────
    "hormones": {
        "main_hormones": {
            "title": "İnsülin, Kortizol, Leptin & Testosteron",
            "emoji": "⚡",
            "pages": [
                (
                    "⚡ *TEMEL SPORCU HORMONLARI*\n\n"
                    "*İnsülin*\n"
                    "▸ Pankreastan salgılanır, hücrelere glikoz transportunu sağlar\n"
                    "▸ Güçlü anabolik hormon — kas protein sentezini destekler\n"
                    "▸ Aynı zamanda anti-lipolitik → yüksekken yağ yakımı durur\n"
                    "▸ *İnsülin duyarlılığı ↑:* Egzersiz, uyku, düşük işlenmiş gıda\n\n"
                    "*Kortizol*\n"
                    "▸ Stres hormonu — egzersiz, uyku eksikliği, kalorisi kısıtlama → ↑\n"
                    "▸ Kısa vadede normal: Enerji mobilizasyonu\n"
                    "▸ Kronik yükseklik: Kas yıkımı, karın yağı, bağışıklık zayıflaması\n"
                    "▸ *Kortizol düşürme:* Uyku (7–9h), meditasyon, adaptogen bitkiler\n\n"
                    "*Leptin & Grelin*\n"
                    "▸ Leptin (yağ hücresi): Tokluk sinyali — diyet yapanların %15–30 düşer\n"
                    "▸ Grelin (mide): Açlık hormonu — kalori kısıtlandığında ↑\n"
                    "▸ Uyku eksikliği: Leptin↓ + Grelin↑ → açlık artışı + yeme iştahı\n\n"
                    "*Testosteron & Büyüme Hormonu*\n"
                    "▸ Testosteron: Serbest yağ asidi > Yağ tükenmesi arasındaki denge\n"
                    "▸ Yağ < %8 → testosteron düşmeye başlar\n"
                    "▸ GH: Uykunun ilk 90 dakikasında (derin uyku) pik\n"
                    "▸ GH → yağ lipolizi ↑, protein sentezi ↑\n"
                    "▸ *En iyi GH artışı:* Kaliteli derin uyku + ağır compound hareketler"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 11. KARDİYO & KONDİSYON
    # ────────────────────────────────────────────────────────────
    "cardio": {
        "zone2": {
            "title": "Zone 2 Kardiyo & VO₂ Max",
            "emoji": "❤️",
            "pages": [
                (
                    "❤️ *ZONE 2 KARDİYO & VO₂ MAX*\n\n"
                    "*Zone 2 Nedir?*\n"
                    "Karvonen Formülü ile belirlenen %60–70 maksimal nabız bölgesi:\n"
                    "Hedef Nabız = ((Maks HR − Dinlenim HR) × 0.60–0.70) + Dinlenim HR\n"
                    "Örnek: 30 yaş, 60 bpm dinlenim → Zone 2: 138–152 bpm\n\n"
                    "*Neden Zone 2?*\n"
                    "▸ Mitokondriyal biyogenez → yeni mitokondri üretimi\n"
                    "▸ Yağ oksidasyon kapasitesi ↑ → endürans ve yağ yakımı\n"
                    "▸ Kardiyak output gelişimi → kalp daha verimli pompalama\n"
                    "▸ VO2 max'ı en etkili geliştiren bölge (Peter Attia, Iñigo San Millán)\n\n"
                    "*VO₂ Max*\n"
                    "▸ Maksimum oksijen tüketim kapasitesi (ml/kg/dk)\n"
                    "▸ Uzun ömür ve sağlık için en güçlü prediktörlerden biri\n"
                    "▸ 40 ml/kg/dk → ortalama | 60+ → atletik | 80+ → elit\n\n"
                    "*EPOC (Afterburn Etkisi)*\n"
                    "▸ Egzersiz sonrası artmış oksijen tüketimi\n"
                    "▸ HIIT'te belirgin ama abartılmış: Toplam 50–100 kcal ekstra\n"
                    "▸ Zone 2 kardiyo daha fazla toplam kalori yakar (uzun süre)\n\n"
                    "*Haftalık Protokol*\n"
                    "▸ 150–180 dk/hafta Zone 2 (3×50 dk veya 4×40 dk)\n"
                    "▸ Konuşabilir ama şarkı söyleyemez hız → Zone 2 testi"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 12. ALIŞKANLIK BİLİMİ
    # ────────────────────────────────────────────────────────────
    "habits": {
        "atomic": {
            "title": "Atomik Alışkanlıklar & Fitness Kimliği",
            "emoji": "🎯",
            "pages": [
                (
                    "🎯 *ATOMİK ALIŞKANLIKLAR & FİTNESS KİMLİĞİ*\n\n"
                    "*(James Clear — Atomic Habits)*\n\n"
                    "*Kimlik Tabanlı Alışkanlık*\n"
                    "❌ 'Hedefim zayıflamak' → Dışsal, fragile\n"
                    "✅ 'Ben spor yapan biriyim' → İçsel kimlik, kalıcı\n"
                    "▸ Her antrenman, kimliğini destekleyen bir oy\n"
                    "▸ Kimlik → Davranış → Sonuç (ters değil, doğru sıra budur)\n\n"
                    "*Alışkanlık Döngüsü*\n"
                    "İpucu → İstek → Tepki → Ödül\n"
                    "▸ İpucunu tasarla: Spor çantanı kapının önüne koy\n"
                    "▸ İsteği artır: Antrenman sırasında sadece pod/playlist\n"
                    "▸ Tepkiyi kolaylaştır: Soyunma odasına gitmeyi hedefle, antrenmana değil\n"
                    "▸ Ödülü hemen ver: Sonrasında keyifli bir şey planla\n\n"
                    "*2 Dakika Kuralı*\n"
                    "Yeni alışkanlık 2 dakikadan kısa olmalı:\n"
                    "▸ '1 saatlik antrenman' → 'Soyunma odasına girmek'\n"
                    "▸ Başlamak, bitirmekten önemlidir\n\n"
                    "*İrade Yönetimi*\n"
                    "▸ İrade sınırlı bir kaynaktır (ego depletion)\n"
                    "▸ Karar yorgunluğunu azalt: Antrenman günlerini sabah planla\n"
                    "▸ Ortamı tasarla → kötü seçimi zor, iyi seçimi kolay kıl"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 13. KADIN SPORCULAR
    # ────────────────────────────────────────────────────────────
    "women": {
        "cycle": {
            "title": "Menstrüel Döngüye Göre Antrenman",
            "emoji": "🌸",
            "pages": [
                (
                    "🌸 *MENSTRÜEL DÖNGÜ & ANTRENMAN*\n\n"
                    "*Foliküler Evre (Gün 1–14, Adet Başından Yumurtlamaya)*\n"
                    "▸ Östrojen yükselir → anabolik ortam güçlenir\n"
                    "▸ Güç ve dayanıklılık kapasitesi ↑\n"
                    "▸ *İdeal:* Yoğun antrenman, yeni PR denemeleri, yüksek hacim\n"
                    "▸ Yumurtlama günü (gün 14 civarı): Pik enerji ve güç\n\n"
                    "*Luteal Evre (Gün 15–28, Yumurtlamadan Adete)*\n"
                    "▸ Progesteron yükselir → bazal metabolizma biraz ↑\n"
                    "▸ Vücut ısısı 0.3–0.5°C artar → kardiyo daha zorlanır\n"
                    "▸ İnsülin duyarlılığı ↓ → karbonhidrat toleransı azalır\n"
                    "▸ *İdeal:* Orta yoğunluk, esneme, yoga, yürüyüş\n\n"
                    "*PMS Ödemi*\n"
                    "▸ Progesteron + östrojen değişimi → sodyum + su tutulumu\n"
                    "▸ 1–3 kg şişlik normal, gerçek yağ değil\n"
                    "▸ Sodyum kısıtlama + potasyum zengin gıdalar (muz, avokado)\n"
                    "▸ Magnezyum (400mg) → PMS krampları ve ruh hali iyileştirmesi\n\n"
                    "*Demir Eksikliği*\n"
                    "▸ Adet kayıpları → kadın sporcular en riskli grup\n"
                    "▸ Belirti: Yorgunluk, düşük performans, nefes darlığı\n"
                    "▸ C vitamini ile birlikte demir → emilim 2–3x artar\n"
                    "▸ Çay/kahve ile birlikte demir → emilim azalır"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 14. LONGEVITY & UZUN ÖMÜR
    # ────────────────────────────────────────────────────────────
    "longevity": {
        "sarcopenia": {
            "title": "Sarkopeni & Kemik Yoğunluğu",
            "emoji": "🦴",
            "pages": [
                (
                    "🌿 *LONGEVİTY: SARKOPENI & KEMİK YOĞUNLUĞU*\n\n"
                    "*Sarkopeni — Yaşlılıkta Kas Kaybı*\n"
                    "▸ 30 yaşından sonra yılda ~1% kas kütlesi kaybı başlar\n"
                    "▸ 60 yaşından sonra hızlanır → mobilite kaybı, düşme riski, mortalite ↑\n"
                    "▸ *En güçlü önlem:* Ağırlık antrenmanı — her yaşta etkili\n\n"
                    "*Protein Gereksinimi Yaşla Artar*\n"
                    "▸ Genç sporcu: 1.6–2.0g/kg\n"
                    "▸ 60+ yaş: 2.0–2.4g/kg (anabolik direnç nedeniyle)\n"
                    "▸ Lösin eşiği 65+ için daha yüksek → whey veya yumurta ideal\n\n"
                    "*Otofaji*\n"
                    "▸ Hücre 'kendini yeme' mekanizması — hasarlı proteinleri temizler\n"
                    "▸ 16–20 saat oruç ile aktive olur\n"
                    "▸ Kronik hastalık riskini azaltır, hücresel yaşlanmayı yavaşlatır\n\n"
                    "*Kemik Yoğunluğu*\n"
                    "▸ Ağırlık antrenmanı → Osteoblast aktivasyonu → kemik mineral yoğunluğu ↑\n"
                    "▸ D3 (2000–5000 IU) + K2 (MK-7, 100–200mcg) + Kalsiyum sinerjisi\n"
                    "▸ Osteoporoz riski en yüksek: Postmenopozal kadınlar\n"
                    "▸ *Zone 2 kardiyo:* Kemikler üzerinde düşük darbe → eklem dostu"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 15. MATEMATİK & FORMÜLLER
    # ────────────────────────────────────────────────────────────
    "formulas": {
        "all_formulas": {
            "title": "Tüm Hesaplama Formülleri",
            "emoji": "📐",
            "pages": [
                (
                    "📐 *FİTROTAM HESAPLAMA FORMÜLLER — Sayfa 1/2*\n\n"
                    "*Mifflin-St Jeor BMR*\n"
                    "Erkek: `10×kg + 6.25×cm − 5×yaş + 5`\n"
                    "Kadın: `10×kg + 6.25×cm − 5×yaş − 161`\n\n"
                    "*TDEE = BMR × PAL*\n"
                    "▸ 1.20 Hareketsiz\n"
                    "▸ 1.375 Hafif Aktif\n"
                    "▸ 1.55 Orta Aktif\n"
                    "▸ 1.725 Çok Aktif\n"
                    "▸ 1.90 Aşırı Aktif\n\n"
                    "*Karvonen Hedef Nabız*\n"
                    "`Hedef HR = ((220−yaş − DinlenimHR) × %yoğunluk) + DinlenimHR`\n"
                    "Zone 2: %60–70 yoğunluk\n"
                    "Örnek: 30 yaş, 65 bpm dinlenim, Zone 2:\n"
                    "→ ((190−65) × 0.60) + 65 = *140 bpm*\n\n"
                    "*Günlük Su Hedefi*\n"
                    "`35 ml × kg` + aktivite bonusu (+250–500 ml)\n\n"
                    "*Kalori Hedefi*\n"
                    "Yağ Yakımı: TDEE − 500 kcal\n"
                    "Lean Bulk: TDEE + 300 kcal\n"
                    "Bakım: TDEE ± 100 kcal"
                ),
                (
                    "📐 *FİTROTAM HESAPLAMA FORMÜLLER — Sayfa 2/2*\n\n"
                    "*US Navy Vücut Yağ Oranı*\n"
                    "Erkek:\n"
                    "`%BF = 495 / (1.0324 − 0.19077×log₁₀(bel−boyun) + 0.15456×log₁₀(boy)) − 450`\n\n"
                    "Kadın:\n"
                    "`%BF = 495 / (1.29579 − 0.35004×log₁₀(bel+kalça−boyun) + 0.22100×log₁₀(boy)) − 450`\n"
                    "_Mezura protokolü: Bel göbek hizasından, boyun adem elmasının altından_\n\n"
                    "*Protein Hedefi*\n"
                    "Yağ Yakımı: `2.2 × kg`\n"
                    "Kas Kazanımı: `2.0 × kg`\n"
                    "Body Recomp: `2.4 × kg`\n\n"
                    "*Supplement Sinerjileri*\n"
                    "▸ Kafein (200mg) + L-Theanine (400mg) → Odaklı enerji\n"
                    "▸ Kreatin (5g) + Karbonhidrat → İnsülin aracılıklı uptake\n"
                    "▸ D3 + K2 + Kalsiyum → Kemik emilim sinerjisi\n"
                    "▸ Demir + C Vitamini → Emilim 2–3x artışı\n"
                    "▸ Omega-3 + D3 → İnflamasyon + immün sistem\n\n"
                    "*1RM Tahmini (Epley Formülü)*\n"
                    "`1RM = Ağırlık × (1 + Tekrar / 30)`\n"
                    "Örnek: 80kg × 10 tekrar → 1RM ≈ 107 kg"
                ),
            ],
        },
    },

    # ────────────────────────────────────────────────────────────
    # 16. EKLEM & TENDON SAĞLIĞI
    # ────────────────────────────────────────────────────────────
    "joints": {
        "collagen": {
            "title": "Kolajen, Tendinit & Önleme",
            "emoji": "🦵",
            "pages": [
                (
                    "🦵 *EKLEM & TENDON SAĞLIĞI*\n\n"
                    "*Kolajen Sentezi*\n"
                    "▸ Tendon, bağ ve kıkırdağın temel yapı proteini\n"
                    "▸ Sentez için: C Vitamini (kritik kofaktör) + hidrolize kolajen\n"
                    "▸ 10–15g hidrolize kolajen + 50mg C vitamini → antrenman öncesi\n"
                    "▸ Sinovyal sıvı ısınmayla akışkanlaşır → ısınma atlanmamalı\n\n"
                    "*Tendinit Önleme*\n"
                    "▸ Ani yük artışı en büyük risk → 10% kuralı (haftalık %10+ artış yapma)\n"
                    "▸ Eksantrik yüklenme → en etkili tendon güçlendirme metodu\n"
                    "  (Achilles için: Topuk düşürme egzersizleri)\n"
                    "▸ Dinlenme günleri tendon için kas kadar önemlidir\n\n"
                    "*Glukozamin, MSM & Omega-3*\n"
                    "▸ Glukozamin (1500mg/gün): Kıkırdak koruma → kanıt seviyesi orta\n"
                    "▸ MSM (2–3g/gün): Anti-inflamatuar, eklem ağrısı azaltma\n"
                    "▸ Omega-3 (EPA+DHA 2–3g): İnflamasyon ↓ → tendon toparlanması\n\n"
                    "*Patellar & Rotator Cuff Koruması*\n"
                    "▸ VMO (vastus medialis) güçlendirme → diz kapağı hizalaması\n"
                    "▸ Rotator cuff: Eksternal rotasyon egzersizleri (band ER)\n"
                    "▸ Face pull → omuz sağlığı için haftalık en az 2x\n\n"
                    "*Eklem Dostu Antrenman Prensipleri*\n"
                    "▸ Ağrı eşiğinde çalışma → eklem yıkımını hızlandırır\n"
                    "▸ Ağrısız ROM'da çalış → zamanla ROM genişler\n"
                    "▸ Tendon kas kadar hızlı iyileşmez → sabır gerektirir"
                ),
            ],
        },
    },
}


# ════════════════════════════════════════════════════════════════
#  YARDIMCI FONKSİYONLAR
# ════════════════════════════════════════════════════════════════

def get_category(key: str) -> dict | None:
    """Kategori meta verisini döner."""
    return next((c for c in CATEGORIES if c["key"] == key), None)


def get_articles(category_key: str) -> dict[str, Article]:
    """Bir kategorinin tüm makalelerini döner."""
    return ARTICLES.get(category_key, {})


def get_article(category_key: str, article_key: str) -> Article | None:
    """Tek makale döner."""
    return ARTICLES.get(category_key, {}).get(article_key)


def all_article_count() -> int:
    """Toplam makale sayısı."""
    return sum(len(v) for v in ARTICLES.values())
