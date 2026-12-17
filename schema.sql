-- ============================================================================
-- Kitabxana İdarəetmə Sistemi (Library Management System) - Verilənlər Bazası
-- DBMS: SQLite 3
-- Müəllif: Nihad Məmmədli
-- Təsvir: Cədvəllər, məhdudiyyətlər (CHECK/UNIQUE/FK), indekslər,
--         görünüşlər (VIEW), trigger-lər və başlanğıc (seed) məlumatlar.
-- ============================================================================

PRAGMA foreign_keys = ON;

-- ----------------------------------------------------------------------------
-- 1. CƏDVƏLLƏR (TABLES)
-- ----------------------------------------------------------------------------

-- İstifadəçilər (admin və oxucular)
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    full_name     TEXT    NOT NULL,
    email         TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    phone         TEXT,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL DEFAULT 'user' CHECK (role IN ('admin', 'user')),
    is_active     INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at    TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- Kitab kateqoriyaları
CREATE TABLE IF NOT EXISTS categories (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description TEXT
);

-- Kitablar kataloqu
CREATE TABLE IF NOT EXISTS books (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    isbn             TEXT    UNIQUE,
    title            TEXT    NOT NULL,
    author           TEXT    NOT NULL,
    category_id      INTEGER REFERENCES categories(id) ON DELETE SET NULL,
    published_year   INTEGER CHECK (published_year IS NULL OR (published_year >= 1450 AND published_year <= 2100)),
    publisher        TEXT,
    language         TEXT    NOT NULL DEFAULT 'Azərbaycanca',
    total_copies     INTEGER NOT NULL DEFAULT 1 CHECK (total_copies >= 0),
    available_copies INTEGER NOT NULL DEFAULT 1 CHECK (available_copies >= 0 AND available_copies <= total_copies),
    shelf_location   TEXT,
    description      TEXT,
    created_at       TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- İcarə (kitab götürmə / qaytarma) əməliyyatları
CREATE TABLE IF NOT EXISTS loans (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    book_id     INTEGER NOT NULL REFERENCES books(id) ON DELETE RESTRICT,
    borrow_date TEXT    NOT NULL DEFAULT (date('now', 'localtime')),
    due_date    TEXT    NOT NULL,
    return_date TEXT,
    status      TEXT    NOT NULL DEFAULT 'borrowed' CHECK (status IN ('borrowed', 'returned')),
    fine_amount REAL    NOT NULL DEFAULT 0.0 CHECK (fine_amount >= 0),
    notes       TEXT,
    CHECK (julianday(due_date) >= julianday(borrow_date))
);

-- Rezervasiyalar (kitab bitdikdə növbəyə yazılma)
CREATE TABLE IF NOT EXISTS reservations (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    book_id     INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    reserved_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    status      TEXT    NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'fulfilled', 'cancelled'))
);

-- Kitablara reytinq və rəylər (1-5 ulduz)
CREATE TABLE IF NOT EXISTS reviews (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    book_id    INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
    rating     INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment    TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime')),
    UNIQUE (user_id, book_id)
);

-- Sistem əməliyyatlarının jurnalı (Audit Log)
CREATE TABLE IF NOT EXISTS activity_logs (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action     TEXT    NOT NULL,
    details    TEXT,
    created_at TEXT    NOT NULL DEFAULT (datetime('now', 'localtime'))
);

-- ----------------------------------------------------------------------------
-- 2. İNDEKSLƏR (INDEXES) - axtarış sürətini artırmaq üçün
-- ----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_books_title    ON books(title);
CREATE INDEX IF NOT EXISTS idx_books_author   ON books(author);
CREATE INDEX IF NOT EXISTS idx_books_category ON books(category_id);
CREATE INDEX IF NOT EXISTS idx_loans_user     ON loans(user_id);
CREATE INDEX IF NOT EXISTS idx_loans_book     ON loans(book_id);
CREATE INDEX IF NOT EXISTS idx_loans_status   ON loans(status);
CREATE INDEX IF NOT EXISTS idx_res_status     ON reservations(status);

-- ----------------------------------------------------------------------------
-- 3. TRİGGER-LƏR (TRIGGERS) - nüsxə sayını avtomatik idarə etmək üçün
-- ----------------------------------------------------------------------------

-- Kitab icarəyə götürüldükdə mövcud nüsxə sayını avtomatik 1 azaldır.
-- (Mövcud say 0 olarsa, CHECK constraint əməliyyatı dayandırır.)
CREATE TRIGGER IF NOT EXISTS trg_loan_after_insert
AFTER INSERT ON loans
WHEN NEW.status = 'borrowed'
BEGIN
    UPDATE books
    SET available_copies = available_copies - 1
    WHERE id = NEW.book_id;
END;

-- Kitab qaytarıldıqda mövcud nüsxə sayını avtomatik 1 artırır.
CREATE TRIGGER IF NOT EXISTS trg_loan_after_return
AFTER UPDATE OF status ON loans
WHEN OLD.status = 'borrowed' AND NEW.status = 'returned'
BEGIN
    UPDATE books
    SET available_copies = available_copies + 1
    WHERE id = NEW.book_id;
END;

-- ----------------------------------------------------------------------------
-- 4. GÖRÜNÜŞLƏR (VIEWS) - hazır analitik sorğu qatları
-- ----------------------------------------------------------------------------

-- Kataloq görünüşü: kateqoriya adı, orta reytinq və rəy sayı ilə
CREATE VIEW IF NOT EXISTS v_catalog AS
SELECT
    b.id,
    COALESCE(b.isbn, '-') AS isbn,
    b.title,
    b.author,
    COALESCE(c.name, 'Digər') AS category_name,
    b.published_year,
    b.publisher,
    b.language,
    b.total_copies,
    b.available_copies,
    b.shelf_location,
    b.description,
    ROUND(COALESCE(AVG(r.rating), 0), 1) AS avg_rating,
    COUNT(r.id) AS review_count
FROM books b
LEFT JOIN categories c ON c.id = b.category_id
LEFT JOIN reviews r ON r.book_id = b.id
GROUP BY b.id;

-- Aktiv icarələr görünüşü: gecikmə günləri və hesablanmış cərimə (0.50 AZN/gün)
CREATE VIEW IF NOT EXISTS v_active_loans AS
SELECT
    l.id AS loan_id,
    u.id AS user_id,
    u.username,
    u.full_name,
    b.id AS book_id,
    b.title AS book_title,
    b.author,
    l.borrow_date,
    l.due_date,
    CASE
        WHEN julianday(date('now', 'localtime')) > julianday(l.due_date)
        THEN CAST(julianday(date('now', 'localtime')) - julianday(l.due_date) AS INTEGER)
        ELSE 0
    END AS overdue_days,
    CASE
        WHEN julianday(date('now', 'localtime')) > julianday(l.due_date)
        THEN ROUND((julianday(date('now', 'localtime')) - julianday(l.due_date)) * 0.50, 2)
        ELSE 0.0
    END AS estimated_fine
FROM loans l
INNER JOIN users u ON u.id = l.user_id
INNER JOIN books b ON b.id = l.book_id
WHERE l.status = 'borrowed'
ORDER BY l.due_date ASC;

-- Ümumi kitabxana statistikası
CREATE VIEW IF NOT EXISTS v_library_stats AS
SELECT
    (SELECT COUNT(*) FROM books) AS total_titles,
    (SELECT COALESCE(SUM(total_copies), 0) FROM books) AS total_copies,
    (SELECT COALESCE(SUM(available_copies), 0) FROM books) AS available_copies,
    (SELECT COUNT(*) FROM categories) AS total_categories,
    (SELECT COUNT(*) FROM users WHERE role = 'user' AND is_active = 1) AS active_readers,
    (SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1) AS active_admins,
    (SELECT COUNT(*) FROM loans WHERE status = 'borrowed') AS active_loans,
    (SELECT COUNT(*) FROM loans WHERE status = 'returned') AS completed_loans,
    (SELECT COUNT(*) FROM loans WHERE status = 'borrowed' AND julianday(date('now', 'localtime')) > julianday(due_date)) AS overdue_loans,
    (SELECT COUNT(*) FROM reservations WHERE status = 'active') AS active_reservations,
    (SELECT ROUND(COALESCE(SUM(fine_amount), 0), 2) FROM loans) AS total_collected_fines;

-- ----------------------------------------------------------------------------
-- 5. BAŞLANĞIC MƏLUMATLAR (SEED DATA)
-- Demo hesablar (şifrələr PBKDF2-HMAC-SHA256 ilə heşlənib):
--   Admin : admin / admin123
--   Oxucu : elvin / elvin123
--   Oxucu : aylin / aylin123
-- ----------------------------------------------------------------------------

INSERT OR IGNORE INTO users (id, username, full_name, email, phone, password_hash, role) VALUES
(1, 'admin', 'Baş Administrator', 'admin@kitabxana.az', '+994 50 000 00 01', 'pbkdf2_sha256$a1b2c3d4e5f60718293a4b5c6d7e8f90$75597589dff462e95e8a6ea3c510e7c1d061132e439d05a6fb424bba8599ecc8', 'admin'),
(2, 'elvin', 'Elvin Həsənov',     'elvin@kitabxana.az', '+994 50 111 22 33', 'pbkdf2_sha256$102030405060708090a0b0c0d0e0f001$e7c9bb9287b76a9021417f391841dfc648621f6268b698c5f7fca2aecfde6046', 'user'),
(3, 'aylin', 'Aylin Əliyeva',     'aylin@kitabxana.az', '+994 55 444 55 66', 'pbkdf2_sha256$f0e1d2c3b4a5968778695a4b3c2d1e0f$be87418a94dd6ced79d3e43c4d297b028a4297696d1146ee31058b576f443baf', 'user');

INSERT OR IGNORE INTO categories (id, name, description) VALUES
(1, 'Azərbaycan Ədəbiyyatı', 'Milli klassik və müasir ədəbiyyat əsərləri'),
(2, 'Dünya Klassikləri',     'Dünya ədəbiyyatının ölməz şedevrləri'),
(3, 'Proqramlaşdırma və İT', 'Python, SQL, alqoritmlər və proqram mühəndisliyi'),
(4, 'Elm və Texnologiya',    'Populyar elm, fizika, astronomiya və müasir texnologiyalar'),
(5, 'Fəlsəfə və Psixologiya','Fəlsəfi düşüncə və insan psixologiyası'),
(6, 'Tarix və Bioqrafiya',   'Tarixi hadisələr və görkəmli şəxsiyyətlər'),
(7, 'Şəxsi İnkişaf',         'Vərdişlər, məhsuldarlıq və karyera bacarıqları'),
(8, 'Detektiv və Fantastika','Maraqlı süjetli detektiv və elmi-fantastika');

-- Qeyd: Bütün kitablar başlanğıcda available_copies = total_copies ilə əlavə olunur.
-- Aşağıda aktiv icarələr INSERT edildikdə trigger available_copies sayını avtomatik azaldacaq.
INSERT OR IGNORE INTO books
(id, isbn, title, author, category_id, published_year, publisher, language, total_copies, available_copies, shelf_location, description) VALUES
(1,  '9780132350884', 'Clean Code',                    'Robert C. Martin',                3, 2008, 'Prentice Hall',           'İngiliscə',    3, 3, 'A1-01', 'Təmiz, oxunaqlı və dayanıqlı proqram kodu yazma prinsipləri.'),
(2,  '9781718502703', 'Python Crash Course (3rd Ed.)', 'Eric Matthes',                    3, 2023, 'No Starch Press',         'İngiliscə',    4, 4, 'A1-02', 'Python proqramlaşdırma dilinin praktiki və layihə əsaslı öyrənilməsi.'),
(3,  '9780078022159', 'Database System Concepts',      'Silberschatz, Korth, Sudarshan',  3, 2019, 'McGraw Hill',             'İngiliscə',    2, 2, 'A1-03', 'Relyasiyalı verilənlər bazaları, SQL, normalizasiya və tranzaksiyalar.'),
(4,  '9780451524935', '1984',                          'George Orwell',                   2, 1961, 'Signet Classic',          'İngiliscə',    3, 3, 'B2-01', 'Totalitarizm və nəzarət cəmiyyəti haqqında məşhur antiutopiya romanı.'),
(5,  '9780679734505', 'Crime and Punishment',          'Fyodor Dostoevsky',               2, 1993, 'Vintage Classics',        'İngiliscə',    2, 2, 'B2-02', 'Günah, vicdan və mənəvi dirçəliş mövzusunda psixoloji roman.'),
(6,  '9780547978840', 'The Little Prince',             'Antoine de Saint-Exupéry',        2, 2013, 'Houghton Mifflin Harcourt','İngiliscə',   3, 3, 'B2-03', 'Dostluq, sevgi və insan təbiəti haqqında fəlsəfi povest.'),
(7,  '9780735211292', 'Atomic Habits',                 'James Clear',                     7, 2018, 'Penguin Publishing Group','İngiliscə',    1, 1, 'C1-01', 'Kiçik gündəlik vərdişlərlə böyük dəyişikliklər yaratmağın elmi yolları.'),
(8,  NULL,            'Əli və Nino',                   'Qurban Səid',                     1, 1937, 'Müxtəlif nəşrlər',        'Azərbaycanca', 4, 4, 'D1-01', 'XX əsrin əvvəllərində Bakıda cərəyan edən klassik sevgi və kimlik romanı.'),
(9,  NULL,            'Dəli Kür'               ,       'İsmayıl Şıxlı',                   1, 1967, 'Azərbaycan nəşriyyatı',   'Azərbaycanca', 2, 2, 'D1-02', 'Azərbaycan kənd həyatını və xalq xarakterini əks etdirən məşhur roman.'),
(10, NULL,            'Xəmsə (Seçilmiş poemalar)',     'Nizami Gəncəvi',                  1, 2015, 'Şərq-Qərb',               'Azərbaycanca', 3, 3, 'D1-03', 'Dahi Azərbaycan şairi Nizami Gəncəvinin dünya şöhrətli poetik irsi.'),
(11, NULL,            'Hophopnamə',                    'Mirzə Ələkbər Sabir',             1, 2012, 'Şərq-Qərb',               'Azərbaycanca', 2, 2, 'D1-04', 'Azərbaycan satirik poeziyasının zirvəsi hesab edilən seçmə şeirlər.'),
(12, NULL,            'Qılınc və Qələm',               'Məmməd Səid Ordubadi',            6, 1948, 'Azərbaycan nəşriyyatı',   'Azərbaycanca', 2, 2, 'E1-01', 'Nizami Gəncəvi dövrü və XII əsr Azərbaycan tarixindən bəhs edən roman.'),
(13, NULL,            'Mavi Mələklər',                 'Çingiz Abdullayev',               8, 2005, 'Qanun',                   'Azərbaycanca', 3, 3, 'F1-01', 'Gərgin süjetli müasir Azərbaycan detektiv romanı.'),
(14, NULL,            'Ölülər',                        'Cəlil Məmmədquluzadə',            1, 1909, 'Azərbaycan nəşriyyatı',   'Azərbaycanca', 2, 2, 'D1-05', 'Cəhalət və mövhumatı kəskin tənqid edən klassik tragikomediya.'),
(15, NULL,            'Zamanın Qısa Tarixi',           'Stephen Hawking',                 4, 1988, 'Qanun (tərcümə)',         'Azərbaycanca', 2, 2, 'G1-01', 'Kainatın yaranması, qara dəliklər və zaman anlayışı haqqında populyar elm.');


-- Nümunə icarə əməliyyatları (tarixlər cari günə nisbətən hesablanır)
-- 1) Tarixi qaytarılmış icarələr (trigger available_copies-ə toxunmur, çünki status='returned')
INSERT OR IGNORE INTO loans (id, user_id, book_id, borrow_date, due_date, return_date, status, fine_amount, notes) VALUES
(1, 2, 8,  date('now', 'localtime', '-30 days'), date('now', 'localtime', '-16 days'), date('now', 'localtime', '-18 days'), 'returned', 0.0, 'Vaxtında qaytarılıb'),
(2, 3, 1,  date('now', 'localtime', '-25 days'), date('now', 'localtime', '-11 days'), date('now', 'localtime', '-9 days'),  'returned', 1.0, '2 gün gecikmə ilə qaytarılıb');

-- 2) Aktiv icarələr (trigger available_copies-i avtomatik 1 azaldır!)
--    - Elvin 'Atomic Habits' (id=7, cəmi 1 nüsxə!) kitabını 20 gün əvvəl götürüb -> 6 gün gecikmədədir!
--    - Aylin 'Clean Code' (id=1) kitabını 4 gün əvvəl götürüb -> vaxtına hələ 10 gün var.
INSERT OR IGNORE INTO loans (id, user_id, book_id, borrow_date, due_date, return_date, status, fine_amount, notes) VALUES
(3, 2, 7,  date('now', 'localtime', '-20 days'), date('now', 'localtime', '-6 days'),  NULL, 'borrowed', 0.0, 'Nümunə gecikmiş icarə'),
(4, 3, 1,  date('now', 'localtime', '-4 days'),  date('now', 'localtime', '+10 days'), NULL, 'borrowed', 0.0, 'Nümunə aktiv icarə');

-- Nümunə rezervasiya: 'Atomic Habits' (id=7) hal-hazırda 0 nüsxə qaldığı üçün Aylin növbəyə yazılıb
INSERT OR IGNORE INTO reservations (id, user_id, book_id, status) VALUES
(1, 3, 7, 'active');

-- Nümunə rəylər
INSERT OR IGNORE INTO reviews (id, user_id, book_id, rating, comment) VALUES
(1, 2, 8, 5, 'Bakının tarixi atmosferi çox təsirli təsvir olunub.'),
(2, 3, 1, 5, 'Hər bir proqramçının mütləq oxumalı olduğu kitabdır.'),
(3, 2, 2, 4, 'Python öyrənməyə başlayanlar üçün əla praktiki nümunələr var.');

-- Başlanğıc jurnal qeydi
INSERT OR IGNORE INTO activity_logs (id, user_id, action, details) VALUES
(1, 1, 'SYSTEM_INIT', 'Verilənlər bazası ilkin məlumatlarla uğurla yaradıldı.');
