"""
Kitabxana İdarəetmə Sistemi - Verilənlər Bazası (SQLite + SQL) Qatı
Müəllif: Nihad Məmmədli

Bütün SQL sorğuları parametrləşdirilmiş şəkildə (`?`) yazılmışdır ki,
SQL Injection hücumlarının qarşısı alınsın. Şifrələr PBKDF2-HMAC-SHA256
ilə duzlanmış (salted) formada saxlanılır.
"""

from __future__ import annotations

import csv
import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Optional

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DB_PATH = BASE_DIR / "library.db"
SCHEMA_PATH = BASE_DIR / "schema.sql"
EXPORTS_DIR = BASE_DIR / "exports"

PBKDF2_ITERATIONS = 120_000
DAILY_FINE_AZN = 0.50
DEFAULT_LOAN_DAYS = 14
MAX_ACTIVE_LOANS = 5


class LibraryError(Exception):
    """Biznes qaydaları və ya validasiya xətaları üçün xüsusi istisna sinfi."""


# ---------------------------------------------------------------------------
# Şifrə təhlükəsizliyi (Hashing) və Validasiya köməkçiləri
# ---------------------------------------------------------------------------

def hash_password(password: str) -> str:
    """Şifrəni təsadüfi duz (salt) və PBKDF2-HMAC-SHA256 ilə heşləyir."""
    if not password or len(password) < 4:
        raise LibraryError("Şifrə ən azı 4 simvoldan ibarət olmalıdır.")
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Daxil edilən şifrəni bazadakı heş ilə təhlükəsiz müqayisə edir."""
    try:
        algorithm, salt_hex, expected_hex = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        computed = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            PBKDF2_ITERATIONS,
        ).hex()
        return hmac.compare_digest(computed, expected_hex)
    except (ValueError, TypeError):
        return False


def validate_email(email: str) -> str:
    email = email.strip().lower()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        raise LibraryError("E-poçt ünvanı düzgün formatda deyil (məs: ad@mail.az).")
    return email


def validate_username(username: str) -> str:
    username = username.strip()
    if not re.match(r"^[A-Za-z0-9_.-]{3,30}$", username):
        raise LibraryError(
            "İstifadəçi adı 3-30 simvol olmalı, yalnız hərf, rəqəm və (_ . -) içərməlidir."
        )
    return username


# ---------------------------------------------------------------------------
# Əsas Verilənlər Bazası Sinifi
# ---------------------------------------------------------------------------

class LibraryDB:
    """SQLite bazası ilə bütün CRUD, auth, icarə və hesabat əməliyyatları."""

    def __init__(self, db_path: Optional[Path | str] = None, schema_path: Optional[Path | str] = None):
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.schema_path = Path(schema_path) if schema_path else SCHEMA_PATH
        self.init_database()

    def connect(self) -> sqlite3.Connection:
        """Foreign Key aktiv olan SQLite bağlantısı qaytarır."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_database(self) -> None:
        """Baza və ya cədvəllər yoxdursa schema.sql faylını icra edir."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        needs_init = not self.db_path.exists()
        with self.connect() as conn:
            if not needs_init:
                row = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='users';"
                ).fetchone()
                needs_init = row is None

            if needs_init:
                if not self.schema_path.exists():
                    raise FileNotFoundError(f"SQL sxem faylı tapılmadı: {self.schema_path}")
                sql_script = self.schema_path.read_text(encoding="utf-8")
                conn.executescript(sql_script)
                conn.execute("PRAGMA foreign_keys = ON;")

    def _log(self, conn: sqlite3.Connection, user_id: Optional[int], action: str, details: str) -> None:
        conn.execute(
            "INSERT INTO activity_logs (user_id, action, details) VALUES (?, ?, ?)",
            (user_id, action, details),
        )

    # -----------------------------------------------------------------------
    # 1. AUTH VƏ İSTİFADƏÇİ ƏMƏLİYYATLARI
    # -----------------------------------------------------------------------

    def register_user(
        self,
        username: str,
        full_name: str,
        email: str,
        password: str,
        phone: str = "",
        role: str = "user",
        actor_id: Optional[int] = None,
    ) -> dict[str, Any]:
        username = validate_username(username)
        full_name = full_name.strip()
        if len(full_name) < 2:
            raise LibraryError("Ad və soyad ən azı 2 simvoldan ibarət olmalıdır.")
        email = validate_email(email)
        if role not in ("admin", "user"):
            raise LibraryError("Rol yalnız 'admin' və ya 'user' ola bilər.")
        pw_hash = hash_password(password)

        try:
            with self.connect() as conn:
                cursor = conn.execute(
                    """
                    INSERT INTO users (username, full_name, email, phone, password_hash, role)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (username, full_name, email, phone.strip() or None, pw_hash, role),
                )
                new_id = cursor.lastrowid
                self._log(
                    conn,
                    actor_id or new_id,
                    "USER_REGISTER",
                    f"Yeni istifadəçi yaradıldı: {username} (rol: {role})",
                )
                row = conn.execute(
                    "SELECT id, username, full_name, email, phone, role, is_active, created_at FROM users WHERE id = ?",
                    (new_id,),
                ).fetchone()
                return dict(row)
        except sqlite3.IntegrityError as exc:
            msg = str(exc).lower()
            if "username" in msg:
                raise LibraryError("Bu istifadəçi adı artıq mövcuddur.") from exc
            if "email" in msg:
                raise LibraryError("Bu e-poçt ünvanı artıq qeydiyyatdan keçib.") from exc
            raise LibraryError(f"Qeydiyyat xətası: {exc}") from exc

    def authenticate(self, username: str, password: str) -> dict[str, Any]:
        username = username.strip()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if row is None or not verify_password(password, row["password_hash"]):
                raise LibraryError("İstifadəçi adı və ya şifrə yanlışdır.")
            if row["is_active"] != 1:
                raise LibraryError("Bu hesab bloklanıb. Administratorla əlaqə saxlayın.")
            self._log(conn, row["id"], "USER_LOGIN", f"Sistemə giriş: {row['username']} ({row['role']})")
            return {
                "id": row["id"],
                "username": row["username"],
                "full_name": row["full_name"],
                "email": row["email"],
                "phone": row["phone"],
                "role": row["role"],
                "is_active": row["is_active"],
                "created_at": row["created_at"],
            }

    def get_user(self, user_id: int) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT id, username, full_name, email, phone, role, is_active, created_at FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_users(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    u.id,
                    u.username,
                    u.full_name,
                    u.email,
                    COALESCE(u.phone, '-') AS phone,
                    u.role,
                    u.is_active,
                    u.created_at,
                    SUM(CASE WHEN l.status = 'borrowed' THEN 1 ELSE 0 END) AS active_loans,
                    ROUND(COALESCE(SUM(l.fine_amount), 0), 2) AS total_fines
                FROM users u
                LEFT JOIN loans l ON l.user_id = u.id
                GROUP BY u.id
                ORDER BY u.role ASC, u.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def update_profile(self, user_id: int, full_name: str, email: str, phone: str) -> dict[str, Any]:
        full_name = full_name.strip()
        if len(full_name) < 2:
            raise LibraryError("Ad və soyad ən azı 2 simvoldan ibarət olmalıdır.")
        email = validate_email(email)
        try:
            with self.connect() as conn:
                conn.execute(
                    "UPDATE users SET full_name = ?, email = ?, phone = ? WHERE id = ?",
                    (full_name, email, phone.strip() or None, user_id),
                )
                self._log(conn, user_id, "PROFILE_UPDATE", "Profil məlumatları yeniləndi.")
                row = conn.execute(
                    "SELECT id, username, full_name, email, phone, role, is_active, created_at FROM users WHERE id = ?",
                    (user_id,),
                ).fetchone()
                return dict(row)
        except sqlite3.IntegrityError as exc:
            raise LibraryError("Bu e-poçt ünvanı başqa istifadəçiyə məxsusdur.") from exc

    def change_password(self, user_id: int, old_password: str, new_password: str) -> None:
        with self.connect() as conn:
            row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row or not verify_password(old_password, row["password_hash"]):
                raise LibraryError("Cari şifrə yanlışdır.")
            new_hash = hash_password(new_password)
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, user_id))
            self._log(conn, user_id, "PASSWORD_CHANGE", "İstifadəçi şifrəsini yenilədi.")

    def admin_reset_password(self, admin_id: int, target_user_id: int, new_password: str) -> None:
        new_hash = hash_password(new_password)
        with self.connect() as conn:
            target = conn.execute("SELECT username FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if not target:
                raise LibraryError("İstifadəçi tapılmadı.")
            conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (new_hash, target_user_id))
            self._log(conn, admin_id, "PASSWORD_RESET", f"Admin şifrəni sıfırladı: {target['username']}")

    def set_user_active(self, admin_id: int, target_user_id: int, is_active: bool) -> None:
        if admin_id == target_user_id and not is_active:
            raise LibraryError("Öz admin hesabınızı bloklaya bilməzsiniz.")
        with self.connect() as conn:
            target = conn.execute("SELECT username, role, is_active FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if not target:
                raise LibraryError("İstifadəçi tapılmadı.")
            if target["role"] == "admin" and not is_active:
                active_admins = conn.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
                ).fetchone()[0]
                if active_admins <= 1:
                    raise LibraryError("Sistemdə ən azı 1 aktiv admin qalmalıdır.")
            flag = 1 if is_active else 0
            conn.execute("UPDATE users SET is_active = ? WHERE id = ?", (flag, target_user_id))
            status_text = "aktiv edildi" if is_active else "bloklandı"
            self._log(conn, admin_id, "USER_STATUS", f"{target['username']} hesabı {status_text}.")

    def set_user_role(self, admin_id: int, target_user_id: int, new_role: str) -> None:
        if new_role not in ("admin", "user"):
            raise LibraryError("Rol yalnız 'admin' və ya 'user' ola bilər.")
        if admin_id == target_user_id and new_role != "admin":
            raise LibraryError("Özünüzün admin səlahiyyətinizi ləğv edə bilməzsiniz.")
        with self.connect() as conn:
            target = conn.execute("SELECT username, role FROM users WHERE id = ?", (target_user_id,)).fetchone()
            if not target:
                raise LibraryError("İstifadəçi tapılmadı.")
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, target_user_id))
            self._log(conn, admin_id, "USER_ROLE", f"{target['username']} rolu dəyişdirildi: {target['role']} -> {new_role}")

    # -----------------------------------------------------------------------
    # 2. KATEQORİYA ƏMƏLİYYATLARI
    # -----------------------------------------------------------------------

    def list_categories(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.id,
                    c.name,
                    COALESCE(c.description, '-') AS description,
                    COUNT(b.id) AS book_count
                FROM categories c
                LEFT JOIN books b ON b.category_id = c.id
                GROUP BY c.id
                ORDER BY c.id ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def add_category(self, admin_id: int, name: str, description: str = "") -> dict[str, Any]:
        name = name.strip()
        if not name:
            raise LibraryError("Kateqoriya adı boş ola bilməz.")
        try:
            with self.connect() as conn:
                cursor = conn.execute(
                    "INSERT INTO categories (name, description) VALUES (?, ?)",
                    (name, description.strip() or None),
                )
                self._log(conn, admin_id, "CATEGORY_ADD", f"Yeni kateqoriya: {name}")
                row = conn.execute("SELECT * FROM categories WHERE id = ?", (cursor.lastrowid,)).fetchone()
                return dict(row)
        except sqlite3.IntegrityError as exc:
            raise LibraryError("Bu adda kateqoriya artıq mövcuddur.") from exc

    def update_category(self, admin_id: int, category_id: int, name: str, description: str = "") -> None:
        name = name.strip()
        if not name:
            raise LibraryError("Kateqoriya adı boş ola bilməz.")
        try:
            with self.connect() as conn:
                cur = conn.execute(
                    "UPDATE categories SET name = ?, description = ? WHERE id = ?",
                    (name, description.strip() or None, category_id),
                )
                if cur.rowcount == 0:
                    raise LibraryError("Kateqoriya tapılmadı.")
                self._log(conn, admin_id, "CATEGORY_UPDATE", f"Kateqoriya yeniləndi (ID={category_id}): {name}")
        except sqlite3.IntegrityError as exc:
            raise LibraryError("Bu adda başqa kateqoriya artıq mövcuddur.") from exc

    def delete_category(self, admin_id: int, category_id: int) -> None:
        with self.connect() as conn:
            cat = conn.execute("SELECT name FROM categories WHERE id = ?", (category_id,)).fetchone()
            if not cat:
                raise LibraryError("Kateqoriya tapılmadı.")
            conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            self._log(conn, admin_id, "CATEGORY_DELETE", f"Kateqoriya silindi: {cat['name']}")

    # -----------------------------------------------------------------------
    # 3. KİTAB ƏMƏLİYYATLARI (CRUD + Axtarış)
    # -----------------------------------------------------------------------

    def list_books(
        self,
        search: str = "",
        category_id: Optional[int] = None,
        language: str = "",
        only_available: bool = False,
    ) -> list[dict[str, Any]]:
        query = "SELECT * FROM v_catalog WHERE 1=1"
        params: list[Any] = []

        if search.strip():
            like = f"%{search.strip()}%"
            query += " AND (title LIKE ? OR author LIKE ? OR isbn LIKE ? OR category_name LIKE ?)"
            params.extend([like, like, like, like])
        if category_id is not None:
            query += " AND id IN (SELECT id FROM books WHERE category_id = ?)"
            params.append(category_id)
        if language.strip():
            query += " AND LOWER(language) LIKE LOWER(?)"
            params.append(f"%{language.strip()}%")
        if only_available:
            query += " AND available_copies > 0"

        query += " ORDER BY id ASC"
        with self.connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_book(self, book_id: int) -> Optional[dict[str, Any]]:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM v_catalog WHERE id = ?", (book_id,)).fetchone()
            if not row:
                return None
            book = dict(row)
            raw = conn.execute("SELECT category_id FROM books WHERE id = ?", (book_id,)).fetchone()
            book["category_id"] = raw["category_id"] if raw else None
            return book

    def add_book(
        self,
        admin_id: int,
        title: str,
        author: str,
        category_id: Optional[int] = None,
        isbn: Optional[str] = None,
        published_year: Optional[int] = None,
        publisher: str = "",
        language: str = "Azərbaycanca",
        total_copies: int = 1,
        shelf_location: str = "",
        description: str = "",
    ) -> dict[str, Any]:
        title = title.strip()
        author = author.strip()
        if not title or not author:
            raise LibraryError("Kitabın adı və müəllifi mütləq doldurulmalıdır.")
        if total_copies < 0:
            raise LibraryError("Nüsxə sayı mənfi ola bilməz.")
        if published_year is not None and not (1450 <= published_year <= 2100):
            raise LibraryError("Nəşr ili 1450 ilə 2100 arasında olmalıdır.")

        clean_isbn = isbn.strip() if isbn and isbn.strip() else None
        try:
            with self.connect() as conn:
                if category_id is not None:
                    exists = conn.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone()
                    if not exists:
                        raise LibraryError("Seçilmiş kateqoriya mövcud deyil.")
                cursor = conn.execute(
                    """
                    INSERT INTO books (
                        isbn, title, author, category_id, published_year,
                        publisher, language, total_copies, available_copies,
                        shelf_location, description
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_isbn,
                        title,
                        author,
                        category_id,
                        published_year,
                        publisher.strip() or None,
                        language.strip() or "Azərbaycanca",
                        total_copies,
                        total_copies,
                        shelf_location.strip() or None,
                        description.strip() or None,
                    ),
                )
                book_id = cursor.lastrowid
                self._log(
                    conn,
                    admin_id,
                    "BOOK_ADD",
                    f"Kitab əlavə edildi (ID={book_id}): '{title}' - {author} ({total_copies} nüsxə)",
                )
                row = conn.execute("SELECT * FROM v_catalog WHERE id = ?", (book_id,)).fetchone()
                return dict(row)
        except sqlite3.IntegrityError as exc:
            if "isbn" in str(exc).lower():
                raise LibraryError("Bu ISBN nömrəsi ilə kitab artıq bazada mövcuddur.") from exc
            raise LibraryError(f"Kitab əlavə edilə bilmədi: {exc}") from exc

    def update_book(
        self,
        admin_id: int,
        book_id: int,
        title: Optional[str] = None,
        author: Optional[str] = None,
        category_id: Any = ...,
        isbn: Any = ...,
        published_year: Any = ...,
        publisher: Any = ...,
        language: Optional[str] = None,
        total_copies: Optional[int] = None,
        shelf_location: Any = ...,
        description: Any = ...,
    ) -> dict[str, Any]:
        try:
            with self.connect() as conn:
                current = conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
                if not current:
                    raise LibraryError("Yenilənməsi istənilən kitab tapılmadı.")

                new_title = current["title"] if title is None else title.strip()
                new_author = current["author"] if author is None else author.strip()
                if not new_title or not new_author:
                    raise LibraryError("Kitabın adı və müəllifi boş ola bilməz.")

                new_cat = current["category_id"] if category_id is ... else category_id
                if new_cat is not None:
                    if not conn.execute("SELECT 1 FROM categories WHERE id = ?", (new_cat,)).fetchone():
                        raise LibraryError("Seçilmiş kateqoriya tapılmadı.")

                new_isbn = current["isbn"] if isbn is ... else (isbn.strip() if isbn and isbn.strip() else None)
                new_year = current["published_year"] if published_year is ... else published_year
                if new_year is not None and not (1450 <= new_year <= 2100):
                    raise LibraryError("Nəşr ili 1450 ilə 2100 arasında olmalıdır.")

                new_pub = current["publisher"] if publisher is ... else (publisher.strip() or None if publisher else None)
                new_lang = current["language"] if language is None else (language.strip() or "Azərbaycanca")
                new_shelf = current["shelf_location"] if shelf_location is ... else (shelf_location.strip() or None if shelf_location else None)
                new_desc = current["description"] if description is ... else (description.strip() or None if description else None)

                borrowed_count = current["total_copies"] - current["available_copies"]
                new_total = current["total_copies"] if total_copies is None else total_copies
                if new_total < borrowed_count:
                    raise LibraryError(
                        f"Ümumi nüsxə sayı hal-hazırda oxucularda olan saydan ({borrowed_count}) az ola bilməz."
                    )
                new_available = new_total - borrowed_count

                conn.execute(
                    """
                    UPDATE books
                    SET isbn = ?, title = ?, author = ?, category_id = ?,
                        published_year = ?, publisher = ?, language = ?,
                        total_copies = ?, available_copies = ?,
                        shelf_location = ?, description = ?
                    WHERE id = ?
                    """,
                    (
                        new_isbn, new_title, new_author, new_cat,
                        new_year, new_pub, new_lang,
                        new_total, new_available,
                        new_shelf, new_desc, book_id,
                    ),
                )
                self._log(conn, admin_id, "BOOK_UPDATE", f"Kitab yeniləndi (ID={book_id}): '{new_title}'")
                row = conn.execute("SELECT * FROM v_catalog WHERE id = ?", (book_id,)).fetchone()
                return dict(row)
        except sqlite3.IntegrityError as exc:
            if "isbn" in str(exc).lower():
                raise LibraryError("Bu ISBN artıq başqa kitabda istifadə olunur.") from exc
            raise LibraryError(f"Kitab yenilənə bilmədi: {exc}") from exc

    def delete_book(self, admin_id: int, book_id: int) -> None:
        with self.connect() as conn:
            book = conn.execute("SELECT title FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                raise LibraryError("Kitab tapılmadı.")
            active_loans = conn.execute(
                "SELECT COUNT(*) FROM loans WHERE book_id = ? AND status = 'borrowed'",
                (book_id,),
            ).fetchone()[0]
            if active_loans > 0:
                raise LibraryError("Bu kitab hal-hazırda oxucudadır. Silməzdən əvvəl qaytarılmalıdır.")
            total_loans = conn.execute(
                "SELECT COUNT(*) FROM loans WHERE book_id = ?",
                (book_id,),
            ).fetchone()[0]
            if total_loans > 0:
                raise LibraryError(
                    "Bu kitabın icarə tarixçəsi mövcuddur. Tarixçəni qorumaq üçün silinmə bloklanıb "
                    "(əvəzinə nüsxə sayını 0 edə bilərsiniz)."
                )
            conn.execute("DELETE FROM books WHERE id = ?", (book_id,))
            self._log(conn, admin_id, "BOOK_DELETE", f"Kitab silindi (ID={book_id}): '{book['title']}'")

    # -----------------------------------------------------------------------
    # 4. İCARƏ (BORROW) VƏ QAYTARMA (RETURN)
    # -----------------------------------------------------------------------

    def borrow_book(
        self,
        user_id: int,
        book_id: int,
        loan_days: int = DEFAULT_LOAN_DAYS,
        actor_id: Optional[int] = None,
        notes: str = "",
    ) -> dict[str, Any]:
        if loan_days < 1 or loan_days > 90:
            raise LibraryError("İcarə müddəti 1 ilə 90 gün arasında olmalıdır.")

        borrow_dt = date.today()
        due_dt = borrow_dt + timedelta(days=loan_days)

        with self.connect() as conn:
            user = conn.execute("SELECT username, full_name, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
            if not user:
                raise LibraryError("İstifadəçi tapılmadı.")
            if user["is_active"] != 1:
                raise LibraryError("Bloklanmış istifadəçi kitab götürə bilməz.")

            book = conn.execute("SELECT id, title, available_copies FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                raise LibraryError("Kitab tapılmadı.")
            if book["available_copies"] <= 0:
                raise LibraryError("Bu kitabın hal-hazırda boş nüsxəsi yoxdur. Növbəyə (rezervasiya) yazıla bilərsiniz.")

            dup = conn.execute(
                "SELECT 1 FROM loans WHERE user_id = ? AND book_id = ? AND status = 'borrowed'",
                (user_id, book_id),
            ).fetchone()
            if dup:
                raise LibraryError("Bu kitab artıq bu istifadəçidədir. Eyni kitabı təkrar götürmək olmaz.")

            active_count = conn.execute(
                "SELECT COUNT(*) FROM loans WHERE user_id = ? AND status = 'borrowed'",
                (user_id,),
            ).fetchone()[0]
            if active_count >= MAX_ACTIVE_LOANS:
                raise LibraryError(f"Eyni anda maksimum {MAX_ACTIVE_LOANS} kitab götürmək olar.")

            # SQLite trigger (trg_loan_after_insert) available_copies sayını avtomatik 1 azaldacaq!
            cursor = conn.execute(
                """
                INSERT INTO loans (user_id, book_id, borrow_date, due_date, status, notes)
                VALUES (?, ?, ?, ?, 'borrowed', ?)
                """,
                (user_id, book_id, borrow_dt.isoformat(), due_dt.isoformat(), notes.strip() or None),
            )
            loan_id = cursor.lastrowid

            # Əgər bu istifadəçinin bu kitab üçün aktiv rezervasiyası vardısa, yerinə yetirildi et
            conn.execute(
                """
                UPDATE reservations
                SET status = 'fulfilled'
                WHERE user_id = ? AND book_id = ? AND status = 'active'
                """,
                (user_id, book_id),
            )
            self._log(
                conn,
                actor_id or user_id,
                "BOOK_BORROW",
                f"{user['username']} '{book['title']}' kitabını götürdü (son tarix: {due_dt.isoformat()}).",
            )
            return {
                "loan_id": loan_id,
                "book_title": book["title"],
                "borrow_date": borrow_dt.isoformat(),
                "due_date": due_dt.isoformat(),
            }

    def return_book(
        self,
        loan_id: int,
        user_id: Optional[int] = None,
        actor_id: Optional[int] = None,
    ) -> dict[str, Any]:
        """Kitabı qaytarılmış kimi qeyd edir, gecikmə cəriməsini hesablayır."""
        today = date.today()
        with self.connect() as conn:
            loan = conn.execute(
                """
                SELECT l.*, b.title AS book_title, u.username
                FROM loans l
                INNER JOIN books b ON b.id = l.book_id
                INNER JOIN users u ON u.id = l.user_id
                WHERE l.id = ?
                """,
                (loan_id,),
            ).fetchone()
            if not loan:
                raise LibraryError("İcarə qeydi tapılmadı.")
            if user_id is not None and loan["user_id"] != user_id:
                raise LibraryError("Yalnız özünüzün götürdüyünüz kitabı qaytara bilərsiniz.")
            if loan["status"] == "returned":
                raise LibraryError("Bu kitab artıq qaytarılıb.")

            due_dt = date.fromisoformat(loan["due_date"])
            overdue_days = max(0, (today - due_dt).days)
            fine = round(overdue_days * DAILY_FINE_AZN, 2)

            # SQLite trigger (trg_loan_after_return) available_copies sayını avtomatik 1 artıracaq!
            conn.execute(
                """
                UPDATE loans
                SET status = 'returned', return_date = ?, fine_amount = ?
                WHERE id = ?
                """,
                (today.isoformat(), fine, loan_id),
            )
            self._log(
                conn,
                actor_id or loan["user_id"],
                "BOOK_RETURN",
                f"{loan['username']} '{loan['book_title']}' kitabını qaytardı (gecikmə: {overdue_days} gün, cərimə: {fine:.2f} AZN).",
            )

            next_waiter = conn.execute(
                """
                SELECT u.username, u.full_name, u.email, r.reserved_at
                FROM reservations r
                INNER JOIN users u ON u.id = r.user_id
                WHERE r.book_id = ? AND r.status = 'active'
                ORDER BY r.reserved_at ASC
                LIMIT 1
                """,
                (loan["book_id"],),
            ).fetchone()

            return {
                "loan_id": loan_id,
                "book_title": loan["book_title"],
                "return_date": today.isoformat(),
                "overdue_days": overdue_days,
                "fine_amount": fine,
                "next_reservation": dict(next_waiter) if next_waiter else None,
            }

    def get_user_loans(self, user_id: int, only_active: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT
                l.id AS loan_id,
                l.book_id,
                b.title AS book_title,
                b.author,
                l.borrow_date,
                l.due_date,
                COALESCE(l.return_date, '-') AS return_date,
                l.status,
                l.fine_amount,
                CASE
                    WHEN l.status = 'borrowed' AND julianday(date('now', 'localtime')) > julianday(l.due_date)
                    THEN CAST(julianday(date('now', 'localtime')) - julianday(l.due_date) AS INTEGER)
                    ELSE 0
                END AS overdue_days,
                CASE
                    WHEN l.status = 'borrowed' AND julianday(date('now', 'localtime')) > julianday(l.due_date)
                    THEN ROUND((julianday(date('now', 'localtime')) - julianday(l.due_date)) * ?, 2)
                    ELSE l.fine_amount
                END AS current_fine
            FROM loans l
            INNER JOIN books b ON b.id = l.book_id
            WHERE l.user_id = ?
        """
        params: list[Any] = [DAILY_FINE_AZN, user_id]
        if only_active:
            query += " AND l.status = 'borrowed'"
        query += " ORDER BY l.status ASC, l.id DESC"
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(query, params).fetchall()]

    def list_active_loans(self, only_overdue: bool = False) -> list[dict[str, Any]]:
        query = "SELECT * FROM v_active_loans"
        if only_overdue:
            query += " WHERE overdue_days > 0"
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(query).fetchall()]

    def list_all_loans(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    l.id AS loan_id,
                    u.username,
                    u.full_name,
                    b.title AS book_title,
                    l.borrow_date,
                    l.due_date,
                    COALESCE(l.return_date, '-') AS return_date,
                    l.status,
                    l.fine_amount
                FROM loans l
                INNER JOIN users u ON u.id = l.user_id
                INNER JOIN books b ON b.id = l.book_id
                ORDER BY l.id DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    # -----------------------------------------------------------------------
    # 5. REZERVASİYA (NÖVBƏ)
    # -----------------------------------------------------------------------

    def reserve_book(self, user_id: int, book_id: int) -> dict[str, Any]:
        with self.connect() as conn:
            book = conn.execute("SELECT title, available_copies FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                raise LibraryError("Kitab tapılmadı.")
            if book["available_copies"] > 0:
                raise LibraryError("Bu kitab hal-hazırda mövcuddur — rezerv etməyə ehtiyac yoxdur, birbaşa götürə bilərsiniz.")
            has_loan = conn.execute(
                "SELECT 1 FROM loans WHERE user_id = ? AND book_id = ? AND status = 'borrowed'",
                (user_id, book_id),
            ).fetchone()
            if has_loan:
                raise LibraryError("Bu kitab artıq sizdədir.")
            dup = conn.execute(
                "SELECT 1 FROM reservations WHERE user_id = ? AND book_id = ? AND status = 'active'",
                (user_id, book_id),
            ).fetchone()
            if dup:
                raise LibraryError("Siz artıq bu kitab üçün aktiv növbədəsiniz.")
            cursor = conn.execute(
                "INSERT INTO reservations (user_id, book_id, status) VALUES (?, ?, 'active')",
                (user_id, book_id),
            )
            self._log(conn, user_id, "RESERVATION_ADD", f"Rezervasiya edildi: '{book['title']}'")
            return {"reservation_id": cursor.lastrowid, "book_title": book["title"]}

    def list_reservations(self, user_id: Optional[int] = None, only_active: bool = False) -> list[dict[str, Any]]:
        query = """
            SELECT
                r.id,
                r.user_id,
                u.username,
                u.full_name,
                r.book_id,
                b.title AS book_title,
                b.available_copies,
                r.reserved_at,
                r.status
            FROM reservations r
            INNER JOIN users u ON u.id = r.user_id
            INNER JOIN books b ON b.id = r.book_id
            WHERE 1=1
        """
        params: list[Any] = []
        if user_id is not None:
            query += " AND r.user_id = ?"
            params.append(user_id)
        if only_active:
            query += " AND r.status = 'active'"
        query += " ORDER BY r.reserved_at ASC"
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(query, params).fetchall()]

    def update_reservation_status(
        self,
        reservation_id: int,
        new_status: str,
        user_id: Optional[int] = None,
        actor_id: Optional[int] = None,
    ) -> None:
        if new_status not in ("cancelled", "fulfilled"):
            raise LibraryError("Yanlış rezervasiya statusu.")
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM reservations WHERE id = ?", (reservation_id,)).fetchone()
            if not row:
                raise LibraryError("Rezervasiya tapılmadı.")
            if user_id is not None and row["user_id"] != user_id:
                raise LibraryError("Yalnız öz rezervasiyanızı ləğv edə bilərsiniz.")
            if row["status"] != "active":
                raise LibraryError("Yalnız aktiv rezervasiyanın statusu dəyişdirilə bilər.")
            conn.execute("UPDATE reservations SET status = ? WHERE id = ?", (new_status, reservation_id))
            self._log(
                conn,
                actor_id or user_id or row["user_id"],
                "RESERVATION_UPDATE",
                f"Rezervasiya ID={reservation_id} statusu -> {new_status}",
            )

    # -----------------------------------------------------------------------
    # 6. RƏYLƏR VƏ REYTİNQ
    # -----------------------------------------------------------------------

    def add_or_update_review(self, user_id: int, book_id: int, rating: int, comment: str = "") -> None:
        if not (1 <= rating <= 5):
            raise LibraryError("Reytinq 1 ilə 5 arasında olmalıdır.")
        with self.connect() as conn:
            book = conn.execute("SELECT title FROM books WHERE id = ?", (book_id,)).fetchone()
            if not book:
                raise LibraryError("Kitab tapılmadı.")
            conn.execute(
                """
                INSERT INTO reviews (user_id, book_id, rating, comment)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(user_id, book_id)
                DO UPDATE SET rating = excluded.rating,
                              comment = excluded.comment,
                              created_at = datetime('now', 'localtime')
                """,
                (user_id, book_id, rating, comment.strip() or None),
            )
            self._log(conn, user_id, "REVIEW_SAVE", f"Rəy/reytinq yazıldı: '{book['title']}' ({rating}/5)")

    def list_reviews(self, book_id: Optional[int] = None) -> list[dict[str, Any]]:
        query = """
            SELECT
                r.id,
                r.book_id,
                b.title AS book_title,
                u.username,
                u.full_name,
                r.rating,
                COALESCE(r.comment, '-') AS comment,
                r.created_at
            FROM reviews r
            INNER JOIN books b ON b.id = r.book_id
            INNER JOIN users u ON u.id = r.user_id
        """
        params: list[Any] = []
        if book_id is not None:
            query += " WHERE r.book_id = ?"
            params.append(book_id)
        query += " ORDER BY r.created_at DESC"
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(query, params).fetchall()]

    def delete_review(self, admin_id: int, review_id: int) -> None:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
            if cur.rowcount == 0:
                raise LibraryError("Rəy tapılmadı.")
            self._log(conn, admin_id, "REVIEW_DELETE", f"Rəy silindi (ID={review_id}).")

    # -----------------------------------------------------------------------
    # 7. STATİSTİKA, JURNAL VƏ CSV İXRAC
    # -----------------------------------------------------------------------

    def get_dashboard_stats(self) -> dict[str, Any]:
        with self.connect() as conn:
            stats = dict(conn.execute("SELECT * FROM v_library_stats").fetchone())
            popular = conn.execute(
                """
                SELECT b.title, b.author, COUNT(l.id) AS loan_count
                FROM books b
                INNER JOIN loans l ON l.book_id = b.id
                GROUP BY b.id
                ORDER BY loan_count DESC, b.title ASC
                LIMIT 5
                """
            ).fetchall()
            by_category = conn.execute(
                """
                SELECT c.name, COUNT(b.id) AS titles, COALESCE(SUM(b.total_copies), 0) AS copies
                FROM categories c
                LEFT JOIN books b ON b.category_id = c.id
                GROUP BY c.id
                ORDER BY titles DESC, c.name ASC
                """
            ).fetchall()
            stats["popular_books"] = [dict(r) for r in popular]
            stats["by_category"] = [dict(r) for r in by_category]
            return stats

    def get_activity_logs(self, limit: int = 25) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    a.id,
                    COALESCE(u.username, 'system') AS username,
                    a.action,
                    a.details,
                    a.created_at
                FROM activity_logs a
                LEFT JOIN users u ON u.id = a.user_id
                ORDER BY a.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def export_csv(self, report_type: str, admin_id: int, output_dir: Optional[Path] = None) -> Path:
        target_dir = Path(output_dir) if output_dir else EXPORTS_DIR
        target_dir.mkdir(parents=True, exist_ok=True)
        stamp = date.today().isoformat()

        if report_type == "books":
            rows = self.list_books()
            headers = ["id", "isbn", "title", "author", "category_name", "published_year", "language", "total_copies", "available_copies", "shelf_location", "avg_rating"]
            path = target_dir / f"kitab_kataloqu_{stamp}.csv"
        elif report_type == "users":
            rows = self.list_users()
            headers = ["id", "username", "full_name", "email", "phone", "role", "is_active", "active_loans", "total_fines", "created_at"]
            path = target_dir / f"istifadeciler_{stamp}.csv"
        elif report_type == "loans":
            rows = self.list_all_loans()
            headers = ["loan_id", "username", "full_name", "book_title", "borrow_date", "due_date", "return_date", "status", "fine_amount"]
            path = target_dir / f"icare_tarixcesi_{stamp}.csv"
        else:
            raise LibraryError("Naməlum hesabat növü.")

        # utf-8-sig: Microsoft Excel-də Azərbaycan hərfləri düzgün açılsın
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

        with self.connect() as conn:
            self._log(conn, admin_id, "CSV_EXPORT", f"Hesabat ixrac edildi: {path.name} ({len(rows)} sətir)")
        return path
