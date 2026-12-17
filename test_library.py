"""
Kitabxana İdarəetmə Sistemi - Avtomatik Unit Testlər
İşə salmaq üçün:
    python -m unittest test_library.py -v
"""

from __future__ import annotations

import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from database import LibraryDB, LibraryError


class TestLibrarySystem(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_library.db"
        self.db = LibraryDB(db_path=self.db_path)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_seed_data_and_triggers_initialized_correctly(self) -> None:
        stats = self.db.get_dashboard_stats()
        self.assertEqual(stats["total_titles"], 15)
        self.assertEqual(stats["active_loans"], 2)
        self.assertEqual(stats["overdue_loans"], 1)
        # Trigger 'Atomic Habits' (id=7, total=1) üçün available_copies=0 etmiş olmalıdır
        atomic = self.db.get_book(7)
        self.assertIsNotNone(atomic)
        self.assertEqual(atomic["available_copies"], 0)
        # Trigger 'Clean Code' (id=1, total=3) üçün available_copies=2 etmiş olmalıdır
        clean = self.db.get_book(1)
        self.assertEqual(clean["available_copies"], 2)

    def test_authentication_success_and_failure(self) -> None:
        admin = self.db.authenticate("admin", "admin123")
        self.assertEqual(admin["role"], "admin")

        elvin = self.db.authenticate("ELVIN", "elvin123")
        self.assertEqual(elvin["role"], "user")

        with self.assertRaises(LibraryError):
            self.db.authenticate("admin", "wrongpass")

    def test_register_and_duplicate_checks(self) -> None:
        user = self.db.register_user("leyla_m", "Leyla Məmmədova", "leyla@mail.az", "pass1234", "+994501234567")
        self.assertEqual(user["role"], "user")
        with self.assertRaises(LibraryError):
            self.db.register_user("leyla_m", "Başqa Ad", "other@mail.az", "pass1234")
        with self.assertRaises(LibraryError):
            self.db.register_user("unique_u", "Başqa Ad", "leyla@mail.az", "pass1234")

    def test_book_crud_and_copy_constraints(self) -> None:
        admin = self.db.authenticate("admin", "admin123")
        book = self.db.add_book(
            admin["id"],
            title="Test Python Book",
            author="Test Author",
            category_id=3,
            isbn="9780000000001",
            published_year=2025,
            total_copies=2,
            shelf_location="Z1-01",
        )
        self.assertEqual(book["available_copies"], 2)

        updated = self.db.update_book(admin["id"], book["id"], total_copies=5, title="Test Python Book v2")
        self.assertEqual(updated["title"], "Test Python Book v2")
        self.assertEqual(updated["available_copies"], 5)

        # Duplicate ISBN
        with self.assertRaises(LibraryError):
            self.db.add_book(admin["id"], "Dup", "Auth", isbn="9780000000001")

        # Tarixçəsi olmayan kitabı silmək mümkündür
        self.db.delete_book(admin["id"], book["id"])
        self.assertIsNone(self.db.get_book(book["id"]))

        # Aktiv icarəsi olan kitabı silmək olmaz
        with self.assertRaises(LibraryError):
            self.db.delete_book(admin["id"], 7)

    def test_borrow_return_trigger_and_overdue_fine(self) -> None:
        elvin = self.db.authenticate("elvin", "elvin123")
        before = self.db.get_book(2)["available_copies"]
        loan = self.db.borrow_book(elvin["id"], 2, loan_days=14)
        after_borrow = self.db.get_book(2)["available_copies"]
        self.assertEqual(after_borrow, before - 1)

        # Eyni kitabı təkrar götürmək olmaz
        with self.assertRaises(LibraryError):
            self.db.borrow_book(elvin["id"], 2)

        # Gecikmə cəriməsini test etmək üçün due_date-i 5 gün əvvələ çəkirik
        five_days_ago = (date.today() - timedelta(days=5)).isoformat()
        twenty_days_ago = (date.today() - timedelta(days=20)).isoformat()
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE loans SET borrow_date = ?, due_date = ? WHERE id = ?",
                (twenty_days_ago, five_days_ago, loan["loan_id"]),
            )

        ret = self.db.return_book(loan["loan_id"], user_id=elvin["id"])
        self.assertEqual(ret["overdue_days"], 5)
        self.assertAlmostEqual(ret["fine_amount"], 2.50, places=2)
        after_return = self.db.get_book(2)["available_copies"]
        self.assertEqual(after_return, before)

    def test_reservation_and_review_workflow(self) -> None:
        user = self.db.register_user("murad", "Murad Quliyev", "murad@mail.az", "secret1")
        # Atomic Habits (id=7) hal-hazırda 0 nüsxədir
        res = self.db.reserve_book(user["id"], 7)
        self.assertIn("reservation_id", res)

        # Eyni kitabı təkrar rezerv etmək olmaz
        with self.assertRaises(LibraryError):
            self.db.reserve_book(user["id"], 7)

        # Mövcud kitabı rezerv etmək olmaz
        with self.assertRaises(LibraryError):
            self.db.reserve_book(user["id"], 8)

        # Rəy və yeniləmə (UPSERT)
        self.db.add_or_update_review(user["id"], 8, 4, "Yaxşı kitabdır.")
        self.db.add_or_update_review(user["id"], 8, 5, "Yenidən oxudum, əladır!")
        reviews = [r for r in self.db.list_reviews(8) if r["username"] == "murad"]
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["rating"], 5)

    def test_admin_guards_and_csv_export(self) -> None:
        admin = self.db.authenticate("admin", "admin123")
        elvin = self.db.authenticate("elvin", "elvin123")

        # Özünü bloklaya və ya rolunu endirə bilməz
        with self.assertRaises(LibraryError):
            self.db.set_user_active(admin["id"], admin["id"], False)
        with self.assertRaises(LibraryError):
            self.db.set_user_role(admin["id"], admin["id"], "user")

        # Elvini bloklayanda giriş edə bilməməlidir
        self.db.set_user_active(admin["id"], elvin["id"], False)
        with self.assertRaises(LibraryError):
            self.db.authenticate("elvin", "elvin123")
        self.db.set_user_active(admin["id"], elvin["id"], True)
        self.assertEqual(self.db.authenticate("elvin", "elvin123")["username"], "elvin")

        # CSV ixracı
        export_dir = Path(self.tmpdir.name) / "exports"
        for kind in ("books", "users", "loans"):
            out = self.db.export_csv(kind, admin["id"], output_dir=export_dir)
            self.assertTrue(out.exists())
            self.assertGreater(out.stat().st_size, 50)


if __name__ == "__main__":
    unittest.main()
