# 📚 Kitabxana İdarəetmə Sistemi (Library Management System)

**Proqramlaşdırmanın əsasları** fənni üzrə hazırlanmış, **Python 3** və **SQLite (SQL)** əsaslı tam işlək kitabxana idarəetmə sistemidir. Heç bir əlavə paket (`pip install`) tələb etmir — yalnız Python standart kitabxanaları ilə istənilən kompüterdə birbaşa işləyir.

> **Müəllif:** Nihad Məmmədli

---

## ✨ Əsas İmkanlar

### 👤 İstifadəçi (Oxucu) Paneli
- Qeydiyyatdan keçmə və təhlükəsiz giriş (**PBKDF2-HMAC-SHA256** ilə heşlənmiş şifrələr)
- Qonaq rejimində kataloqa baxış və axtarış
- Kitab kataloquna baxış, ətraflı məlumat, rəf yeri və oxucu rəyləri
- Çoxşərtli axtarış və filtr (başlıq, müəllif, ISBN, kateqoriya, dil, yalnız mövcud olanlar)
- Kitab götürmə (eyni anda maks. 5 aktiv kitab, təkrar götürmə qorunması)
- Kitab qaytarma və gecikmə cəriməsinin avtomatik hesablanması (**0.50 AZN / gün**)
- Nüsxəsi bitmiş kitablar üçün **rezervasiya (növbəyə yazılma)** və ləğvetmə
- Kitablara **1–5 ulduz reytinq və rəy** yazma / yeniləmə
- İcarə tarixçəsi, profil yeniləmə və şifrə dəyişmə

### 🛠️ Admin Paneli
- Ümumi **statistika paneli** (`v_library_stats` görünüşü, ən populyar kitablar, kateqoriya bölgüsü)
- **Kitab idarəetməsi (CRUD):** yeni kitab əlavə etmə, məlumatları yeniləmə, təhlükəsiz silmə
- **Kateqoriya idarəetməsi:** əlavə etmə, redaktə və silmə
- **İstifadəçi idarəetməsi:** siyahı, yeni hesab/admin yaratma, bloklama/aktiv etmə, rol dəyişmə, şifrə sıfırlama (özünü bloklamadan qorunma daxil)
- **İcarə və gecikmə nəzarəti:** aktiv icarələr, yalnız gecikmiş kitablar, admin tərəfindən kitab vermə/qaytarma
- **Rezervasiya və rəy moderasiyası**
- Excel üçün **UTF-8 BOM (`.csv`) hesabat ixracı** (kitablar, istifadəçilər, icarə tarixçəsi)
- **Əməliyyat jurnalı (Activity Logs)**

### 🗄️ SQL Xüsusiyyətləri (`schema.sql` və `queries.sql`)
- Normallaşdırılmış **7 cədvəl:** `users`, `categories`, `books`, `loans`, `reservations`, `reviews`, `activity_logs`
- `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `CHECK` məhdudiyyətləri və **7 indeks**
- **2 avtomatik `TRIGGER`** (`trg_loan_after_insert` və `trg_loan_after_return`) — kitab götürüldükdə və qaytarıldıqda `available_copies` sayını avtomatik yeniləyir
- **3 hazır `VIEW`** (`v_catalog`, `v_active_loans`, `v_library_stats`)
- **SQL Injection** qorunması (bütün sorğular `?` parametrləşdirilməsi ilə yazılıb)
- `queries.sql` faylında `JOIN`, `GROUP BY`, `CTE (WITH)`, `SUBQUERY` və `WINDOW FUNCTION (RANK)` nümunələri

---

## 📁 Layihənin Strukturu

```text
library-management-system/
├── main.py          # Əsas konsol proqramı (Giriş, İstifadəçi və Admin menyuları)
├── database.py      # SQLite bağlantı, PBKDF2 şifrələmə və bütün SQL sorğuları
├── schema.sql       # Cədvəllər, Foreign Key, Trigger, View və başlanğıc datalar
├── queries.sql      # Dərs və müdafiə üçün 10 hazır analitik SQL sorğusu
├── test_library.py  # Bütün əsas funksiyaları yoxlayan avtomatik testlər
├── .gitignore       # GitHub-a düşməməli müvəqqəti fayllar
└── README.md        # Layihə sənədləşməsi
```

> `library.db` faylı proqram ilk dəfə işə salındıqda `schema.sql` əsasında **avtomatik yaradılır**.

---

## 🔑 Demo Giriş Məlumatları

| Rol | İstifadəçi adı | Şifrə |
| :--- | :--- | :--- |
| **Admin** | `admin` | `admin123` |
| **Oxucu 1** | `elvin` | `elvin123` |
| **Oxucu 2** | `aylin` | `aylin123` |

*(Nümunə kimi `elvin` hesabında 1 gecikmiş kitab (`Atomic Habits`), `aylin` hesabında isə aktiv 1 icarə (`Clean Code`) və 1 rezervasiya hazırdır.)*

---

## 🚀 İşə Salma Qaydası

**Tələb:** Python 3.8 və ya daha yeni versiya.

1. Terminal (CMD / PowerShell / VS Code Terminal) açın və layihə qovluğuna keçin:
   ```bash
   cd library-management-system
   ```
2. Proqramı başladın:
   ```bash
   python main.py
   ```
   *(macOS/Linux-da bəzən `python3 main.py`)*

3. Avtomatik testləri işə salmaq üçün:
   ```bash
   python -m unittest test_library.py -v
   ```

4. SQL fayllarına və bazaya vizual baxmaq üçün **DB Browser for SQLite** proqramı ilə yaradılan `library.db` faylını açıb `queries.sql` içindəki sorğuları icra edə bilərsiniz.

---

## 🗂️ Verilənlər Bazası Əlaqə Sxemi (ER)

```text
categories (1) ────< (N) books (1) ────< (N) loans (N) >──── (1) users
                           │                                       │
                           ├────< (N) reservations (N) >───────────┤
                           └────< (N) reviews (N) >────────────────┘
                                                                   │
                                          activity_logs (N) >──────┘
```

---

## ☁️ GitHub-a Yükləmə Qaydası

### Üsul 1: Brauzerlə (ən rahat)
1. [GitHub](https://github.com) hesabında **New repository** düyməsinə basın (məsələn: `library-management-system`).
2. **Add file → Upload files** seçin.
3. Bu qovluğun **içindəki** bütün faylları (`main.py`, `database.py`, `schema.sql`, `queries.sql`, `test_library.py`, `README.md`, `.gitignore`) sürükləyib atın.
4. **Commit changes** düyməsinə basın — hazırdır!

### Üsul 2: Git terminal ilə
```bash
git init
git add .
git commit -m "Kitabxana Idareetme Sistemi (Python + SQL)"
git branch -M main
git remote add origin https://github.com/ISTIFADECI_ADIN/library-management-system.git
git push -u origin main
```

---

## 📝 Lisenziya
Bu layihə tədris məqsədi ilə hazırlanmışdır.
