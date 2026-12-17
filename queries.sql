-- ============================================================================
-- Kitabxana İdarəetmə Sistemi - Hazır Analitik SQL Sorğuları
-- Bu fayl dərs zamanı və ya layihə müdafiəsində SQL biliklərini nümayiş
-- etdirmək üçün hazırlanmışdır. DB Browser for SQLite ilə library.db üzərində
-- birbaşa işlədə bilərsiniz.
-- ============================================================================

-- 1. Bütün kitabları kateqoriya və orta reytinqlə göstərmək (VIEW)
SELECT id, title, author, category_name, available_copies, total_copies, avg_rating
FROM v_catalog
ORDER BY avg_rating DESC, title ASC;

-- 2. Yalnız mövcud (nüsxəsi qalan) proqramlaşdırma və İT kitabları
SELECT b.title, b.author, b.published_year, b.available_copies, b.shelf_location
FROM books b
INNER JOIN categories c ON c.id = b.category_id
WHERE c.name = 'Proqramlaşdırma və İT'
  AND b.available_copies > 0
ORDER BY b.published_year DESC;

-- 3. Hər kateqoriya üzrə kitab və nüsxə sayı (GROUP BY + Aggregate)
SELECT
    c.name AS kateqoriya,
    COUNT(b.id) AS kitab_sayi,
    COALESCE(SUM(b.total_copies), 0) AS umumi_nusxe,
    COALESCE(SUM(b.available_copies), 0) AS movcud_nusxe
FROM categories c
LEFT JOIN books b ON b.category_id = c.id
GROUP BY c.id, c.name
ORDER BY kitab_sayi DESC;

-- 4. Gecikmiş kitablar və günə 0.50 AZN-dən hesablanan cərimə
SELECT
    full_name AS oxucu,
    book_title AS kitab,
    borrow_date AS goturulme_tarixi,
    due_date AS son_tarix,
    overdue_days AS gecikme_gunu,
    estimated_fine AS cerime_azn
FROM v_active_loans
WHERE overdue_days > 0
ORDER BY overdue_days DESC;

-- 5. Ən çox icarəyə götürülən TOP 5 kitab (JOIN + GROUP BY + LIMIT)
SELECT
    b.title AS kitab,
    b.author AS muellif,
    COUNT(l.id) AS icare_sayi
FROM books b
INNER JOIN loans l ON l.book_id = b.id
GROUP BY b.id, b.title, b.author
ORDER BY icare_sayi DESC, b.title ASC
LIMIT 5;

-- 6. Heç vaxt icarəyə götürülməmiş kitablar (Subquery / NOT EXISTS)
SELECT b.id, b.title, b.author
FROM books b
WHERE NOT EXISTS (
    SELECT 1 FROM loans l WHERE l.book_id = b.id
)
ORDER BY b.title;

-- 7. Oxucuların aktivliyi və ümumi cərimələri (CTE - WITH ... AS)
WITH user_summary AS (
    SELECT
        u.id,
        u.full_name,
        u.username,
        COUNT(l.id) AS total_loans,
        SUM(CASE WHEN l.status = 'borrowed' THEN 1 ELSE 0 END) AS active_loans,
        ROUND(COALESCE(SUM(l.fine_amount), 0), 2) AS paid_fines
    FROM users u
    LEFT JOIN loans l ON l.user_id = u.id
    WHERE u.role = 'user'
    GROUP BY u.id
)
SELECT *
FROM user_summary
ORDER BY total_loans DESC, full_name ASC;

-- 8. Kateqoriya daxilində reytinqə görə sıralama (Window Function - RANK)
SELECT
    c.name AS kateqoriya,
    b.title AS kitab,
    ROUND(AVG(r.rating), 2) AS orta_reytinq,
    RANK() OVER (PARTITION BY c.id ORDER BY AVG(r.rating) DESC) AS kateqoriya_reytinq_yeri
FROM books b
INNER JOIN categories c ON c.id = b.category_id
INNER JOIN reviews r ON r.book_id = b.id
GROUP BY b.id, c.id;

-- 9. Hal-hazırda bitmiş (0 nüsxə qalan) və növbəsi olan kitablar
SELECT
    b.title AS kitab,
    b.total_copies,
    b.available_copies,
    COUNT(res.id) AS novbede_gozleyen
FROM books b
LEFT JOIN reservations res ON res.book_id = b.id AND res.status = 'active'
WHERE b.available_copies = 0
GROUP BY b.id;

-- 10. Ümumi kitabxana statistikası (VIEW)
SELECT * FROM v_library_stats;
