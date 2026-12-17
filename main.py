"""
Kitabxana İdarəetmə Sistemi (Library Management System) - Konsol İnterfeysi
Müəllif: Nihad Məmmədli

İşə salmaq üçün:
    python main.py
(Heç bir əlavə kitabxana quraşdırmaq lazım deyil — yalnız Python 3 standart modulları!)
"""

from __future__ import annotations

import getpass
import sys
from typing import Any, Optional

from database import DAILY_FINE_AZN, DEFAULT_LOAN_DAYS, LibraryDB, LibraryError

# Windows konsollarında Azərbaycan hərflərinin düzgün görünməsi üçün
for stream in (sys.stdout, sys.stderr):
    try:
        stream.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass


# ---------------------------------------------------------------------------
# Köməkçi Çap və Giriş Funksiyaları
# ---------------------------------------------------------------------------

def line(char: str = "=", length: int = 76) -> None:
    print(char * length)


def header(title: str) -> None:
    print()
    line("=")
    print(f"  {title}")
    line("=")


def pause() -> None:
    try:
        input("\nDavam etmək üçün Enter basın...")
    except EOFError:
        pass


def ask(prompt: str, required: bool = False, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        val = input(f"{prompt}{suffix}: ").strip()
        if not val and default:
            return default
        if required and not val:
            print("  [!] Bu sahə boş buraxıla bilməz.")
            continue
        return val


def ask_int(
    prompt: str,
    required: bool = False,
    min_val: Optional[int] = None,
    max_val: Optional[int] = None,
    default: Optional[int] = None,
) -> Optional[int]:
    suffix = f" [{default}]" if default is not None else ""
    while True:
        raw = input(f"{prompt}{suffix}: ").strip()
        if not raw:
            if default is not None:
                return default
            if not required:
                return None
            print("  [!] Rəqəm daxil etməlisiniz.")
            continue
        try:
            num = int(raw)
        except ValueError:
            print("  [!] Zəhmət olmasa yalnız tam ədəd daxil edin.")
            continue
        if min_val is not None and num < min_val:
            print(f"  [!] Ən azı {min_val} olmalıdır.")
            continue
        if max_val is not None and num > max_val:
            print(f"  [!] Ən çox {max_val} ola bilər.")
            continue
        return num


def ask_password(prompt: str = "Şifrə") -> str:
    # Real terminalda gizli şifrə, IDE / test konsollarında adi giriş
    if sys.stdin.isatty():
        try:
            return getpass.getpass(f"{prompt}: ")
        except Exception:
            pass
    return input(f"{prompt}: ")


def confirm(prompt: str) -> bool:
    ans = input(f"{prompt} (b/x): ").strip().lower()
    return ans in ("b", "bəli", "beli", "y", "yes")


def truncate(value: Any, max_len: int) -> str:
    text = "-" if value is None or value == "" else str(value)
    text = text.replace("\n", " ")
    if len(text) <= max_len:
        return text
    return text[: max(1, max_len - 3)] + "..."


def print_table(headers: list[str], rows: list[list[Any]], widths: list[int]) -> None:
    if not rows:
        print("  (Məlumat tapılmadı.)")
        return
    hdr = " | ".join(truncate(h, w).ljust(w) for h, w in zip(headers, widths))
    sep = "-+-".join("-" * w for w in widths)
    print(hdr)
    print(sep)
    for row in rows:
        print(" | ".join(truncate(val, w).ljust(w) for val, w in zip(row, widths)))


def show_books_table(books: list[dict[str, Any]]) -> None:
    rows = [
        [
            b["id"],
            b["title"],
            b["author"],
            b["category_name"],
            b["published_year"] or "-",
            f"{b['available_copies']}/{b['total_copies']}",
            f"{b['avg_rating']:.1f}★" if b["review_count"] > 0 else "-",
        ]
        for b in books
    ]
    print_table(
        ["ID", "Kitabın adı", "Müəllif", "Kateqoriya", "İl", "Mövcud", "Reytinq"],
        rows,
        [4, 28, 22, 22, 6, 7, 7],
    )


def show_book_details(db: LibraryDB, book_id: int) -> None:
    book = db.get_book(book_id)
    if not book:
        print("  [!] Bu ID ilə kitab tapılmadı.")
        return
    header(f"KİTAB MƏLUMATLARI (ID: {book['id']})")
    print(f"  Adı           : {book['title']}")
    print(f"  Müəllif       : {book['author']}")
    print(f"  Kateqoriya    : {book['category_name']}")
    print(f"  ISBN          : {book['isbn']}")
    print(f"  Nəşr ili      : {book['published_year'] or '-'}")
    print(f"  Nəşriyyat     : {book['publisher'] or '-'}")
    print(f"  Dil           : {book['language']}")
    print(f"  Rəf yeri      : {book['shelf_location'] or '-'}")
    print(f"  Nüsxə sayı    : {book['available_copies']} mövcud / {book['total_copies']} cəmi")
    rating_info = f"{book['avg_rating']:.1f}/5 ({book['review_count']} rəy)" if book["review_count"] else "Hələ rəy yoxdur"
    print(f"  Orta reytinq  : {rating_info}")
    print(f"  Təsvir        : {book['description'] or '-'}")

    reviews = db.list_reviews(book_id)
    if reviews:
        print("\n  --- Oxucu Rəyləri ---")
        for r in reviews:
            print(f"  • {r['full_name']} ({r['rating']}/5 ★) [{r['created_at']}]: {r['comment']}")


def select_category(db: LibraryDB, allow_none: bool = True) -> Optional[int]:
    cats = db.list_categories()
    print("\n  Kateqoriyalar:")
    for c in cats:
        print(f"    {c['id']:>2}. {c['name']} ({c['book_count']} kitab)")
    if allow_none:
        print("     0. Kateqoriyasız / Hamısı")
    cid = ask_int("Kateqoriya ID", required=not allow_none, min_val=0 if allow_none else 1)
    if cid in (None, 0):
        return None
    return cid


# ---------------------------------------------------------------------------
# Ortaq Kataloq & Axtarış Əməliyyatları
# ---------------------------------------------------------------------------

def action_view_catalog(db: LibraryDB) -> None:
    header("BÜTÜN KİTABLAR (KATALOQ)")
    books = db.list_books()
    show_books_table(books)
    print(f"\n  Cəmi: {len(books)} kitab")


def action_search_books(db: LibraryDB) -> None:
    header("KİTAB AXTARIŞI VƏ FİLTR")
    keyword = ask("Açar söz (ad, müəllif, ISBN, kateqoriya - boş buraxa bilərsiniz)")
    use_cat = confirm("Kateqoriyaya görə filtrlənsin?")
    category_id = select_category(db, allow_none=True) if use_cat else None
    language = ask("Dil (məs: Azərbaycanca / İngiliscə - boş: hamısı)")
    only_avail = confirm("Yalnız mövcud nüsxəsi olanlar göstərilsin?")

    books = db.list_books(
        search=keyword,
        category_id=category_id,
        language=language,
        only_available=only_avail,
    )
    print()
    show_books_table(books)
    print(f"\n  Tapıldı: {len(books)} kitab")


def action_book_details(db: LibraryDB) -> None:
    book_id = ask_int("Baxmaq istədiyiniz kitabın ID-si", required=True, min_val=1)
    if book_id is not None:
        show_book_details(db, book_id)


def action_profile(db: LibraryDB, user: dict[str, Any]) -> dict[str, Any]:
    while True:
        header(f"PROFİLİM — {user['full_name']} (@{user['username']})")
        print(f"  E-poçt : {user['email']}")
        print(f"  Telefon: {user['phone'] or '-'}")
        print(f"  Rol    : {'Administrator' if user['role'] == 'admin' else 'Oxucu'}")
        print(f"  Qeydiyyat: {user['created_at']}")
        print("\n  1. Məlumatları yenilə")
        print("  2. Şifrəni dəyiş")
        print("  0. Geri qayıt")
        choice = ask("Seçim")
        if choice == "1":
            try:
                full_name = ask("Ad və soyad", required=True, default=user["full_name"])
                email = ask("E-poçt", required=True, default=user["email"])
                phone = ask("Telefon", default=user["phone"] or "")
                user = db.update_profile(user["id"], full_name, email, phone)
                print("  [+] Profil məlumatları uğurla yeniləndi.")
            except LibraryError as exc:
                print(f"  [!] {exc}")
        elif choice == "2":
            try:
                old_pw = ask_password("Cari şifrə")
                new_pw = ask_password("Yeni şifrə (min 4 simvol)")
                new_pw2 = ask_password("Yeni şifrə (təkrar)")
                if new_pw != new_pw2:
                    raise LibraryError("Yeni şifrələr uyğun gəlmir.")
                db.change_password(user["id"], old_pw, new_pw)
                print("  [+] Şifrəniz uğurla dəyişdirildi.")
            except LibraryError as exc:
                print(f"  [!] {exc}")
        elif choice == "0":
            return user
        else:
            print("  [!] Yanlış seçim.")


# ---------------------------------------------------------------------------
# İstifadəçi (Oxucu) Menyusu
# ---------------------------------------------------------------------------

def user_menu(db: LibraryDB, user: dict[str, Any]) -> None:
    while True:
        header(f"OXUCU PANELİ | {user['full_name']} (@{user['username']})")
        print("   1. Bütün kitablara bax (Kataloq)")
        print("   2. Kitab axtar və filtrlə")
        print("   3. Kitab haqqında ətraflı məlumat və rəylər")
        print("   4. Kitab götür (İcarəyə al)")
        print("   5. Kitab qaytar")
        print("   6. Götürdüyüm kitablar və tarixçəm")
        print("   7. Rezervasiya (növbəyə yazıl / bax / ləğv et)")
        print("   8. Kitaba reytinq və rəy yaz")
        print("   9. Profilim və şifrəni dəyiş")
        print("   0. Hesabdan çıx (Logout)")
        choice = ask("Seçiminiz")

        try:
            if choice == "1":
                action_view_catalog(db)
            elif choice == "2":
                action_search_books(db)
            elif choice == "3":
                action_book_details(db)
            elif choice == "4":
                header("KİTAB GÖTÜR")
                action_view_catalog(db)
                book_id = ask_int("\nGötürmək istədiyiniz kitabın ID-si", required=True, min_val=1)
                days = ask_int("Neçə günlüyə götürürsünüz?", default=DEFAULT_LOAN_DAYS, min_val=1, max_val=90)
                if book_id is not None and days is not None:
                    res = db.borrow_book(user["id"], book_id, loan_days=days)
                    print(
                        f"\n  [+] '{res['book_title']}' uğurla sizə verildi! "
                        f"Son qaytarma tarixi: {res['due_date']} "
                        f"(gecikmə cəriməsi: {DAILY_FINE_AZN:.2f} AZN/gün)."
                    )
            elif choice == "5":
                header("KİTAB QAYTAR")
                active = db.get_user_loans(user["id"], only_active=True)
                if not active:
                    print("  Hal-hazırda sizdə qaytarılmalı kitab yoxdur.")
                else:
                    rows = [
                        [l["loan_id"], l["book_title"], l["borrow_date"], l["due_date"], l["overdue_days"], f"{l['current_fine']:.2f}"]
                        for l in active
                    ]
                    print_table(["İcarə#", "Kitab", "Götürülüb", "Son tarix", "Gecikmə", "Cərimə"], rows, [7, 28, 12, 12, 8, 8])
                    loan_id = ask_int("\nQaytarmaq istədiyiniz İcarə# ID-si", required=True, min_val=1)
                    if loan_id is not None:
                        res = db.return_book(loan_id, user_id=user["id"])
                        print(f"\n  [+] '{res['book_title']}' uğurla qaytarıldı!")
                        if res["overdue_days"] > 0:
                            print(f"  [!] Gecikmə: {res['overdue_days']} gün | Hesablanan cərimə: {res['fine_amount']:.2f} AZN")
                        if res["next_reservation"]:
                            print(f"  [i] Bu kitab üçün növbədə gözləyən var: {res['next_reservation']['full_name']}.")
            elif choice == "6":
                header("GÖTÜRDÜYÜM KİTABLAR VƏ TARİXÇƏ")
                loans = db.get_user_loans(user["id"])
                rows = [
                    [
                        l["loan_id"],
                        l["book_title"],
                        l["borrow_date"],
                        l["due_date"],
                        l["return_date"],
                        "Aktiv" if l["status"] == "borrowed" else "Qaytarılıb",
                        f"{l['current_fine']:.2f} AZN",
                    ]
                    for l in loans
                ]
                print_table(["İcarə#", "Kitab", "Götürülüb", "Son tarix", "Qaytarılıb", "Status", "Cərimə"], rows, [7, 24, 11, 11, 11, 10, 10])
            elif choice == "7":
                header("REZERVASİYALAR (NÖVBƏ)")
                print("  1. Bitmiş kitabı rezerv et")
                print("  2. Rezervasiyalarıma bax")
                print("  3. Aktiv rezervasiyanı ləğv et")
                sub = ask("Seçim")
                if sub == "1":
                    unavailable = [b for b in db.list_books() if b["available_copies"] == 0]
                    if not unavailable:
                        print("  Hal-hazırda bütün kitabların boş nüsxəsi var — birbaşa götürə bilərsiniz.")
                    else:
                        show_books_table(unavailable)
                        bid = ask_int("Rezerv etmək istədiyiniz kitabın ID-si", required=True, min_val=1)
                        if bid is not None:
                            res = db.reserve_book(user["id"], bid)
                            print(f"  [+] '{res['book_title']}' üçün növbəyə yazıldınız (Rezerv ID: {res['reservation_id']}).")
                elif sub == "2":
                    items = db.list_reservations(user_id=user["id"])
                    rows = [[r["id"], r["book_title"], r["available_copies"], r["reserved_at"], r["status"]] for r in items]
                    print_table(["ID", "Kitab", "Mövcud", "Tarix", "Status"], rows, [4, 28, 7, 20, 10])
                elif sub == "3":
                    items = db.list_reservations(user_id=user["id"], only_active=True)
                    rows = [[r["id"], r["book_title"], r["reserved_at"], r["status"]] for r in items]
                    print_table(["ID", "Kitab", "Tarix", "Status"], rows, [4, 30, 20, 10])
                    if items:
                        rid = ask_int("Ləğv ediləcək Rezerv ID", required=True, min_val=1)
                        if rid is not None:
                            db.update_reservation_status(rid, "cancelled", user_id=user["id"])
                            print("  [+] Rezervasiya ləğv edildi.")
            elif choice == "8":
                header("REYTİNQ VƏ RƏY YAZ")
                action_view_catalog(db)
                bid = ask_int("Kitab ID", required=True, min_val=1)
                rating = ask_int("Reytinq (1-5)", required=True, min_val=1, max_val=5)
                comment = ask("Rəyiniz (istəyə bağlı)")
                if bid is not None and rating is not None:
                    db.add_or_update_review(user["id"], bid, rating, comment)
                    print("  [+] Rəyiniz və reytinqiniz yadda saxlanıldı.")
            elif choice == "9":
                user = action_profile(db, user)
                continue
            elif choice == "0":
                print("  Hesabdan çıxış edildi.")
                return
            else:
                print("  [!] Yanlış seçim, yenidən cəhd edin.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


# ---------------------------------------------------------------------------
# Admin Paneli Alt Menyuları
# ---------------------------------------------------------------------------

def admin_stats_view(db: LibraryDB) -> None:
    header("KİTABXANA STATİSTİKASI (DASHBOARD)")
    s = db.get_dashboard_stats()
    print(f"  Müxtəlif kitab sayı   : {s['total_titles']}")
    print(f"  Ümumi nüsxə sayı      : {s['total_copies']} (mövcud: {s['available_copies']}, icarədə: {s['total_copies'] - s['available_copies']})")
    print(f"  Kateqoriya sayı       : {s['total_categories']}")
    print(f"  Aktiv oxucular        : {s['active_readers']} | Aktiv adminlər: {s['active_admins']}")
    print(f"  Aktiv icarələr        : {s['active_loans']} (gecikmiş: {s['overdue_loans']})")
    print(f"  Tamamlanmış icarələr  : {s['completed_loans']}")
    print(f"  Aktiv rezervasiyalar  : {s['active_reservations']}")
    print(f"  Toplanmış cərimələr   : {s['total_collected_fines']:.2f} AZN")

    print("\n  --- Ən Çox İcarəyə Götürülən Kitablar ---")
    pop_rows = [[p["title"], p["author"], p["loan_count"]] for p in s["popular_books"]]
    print_table(["Kitab", "Müəllif", "İcarə sayı"], pop_rows, [32, 26, 10])

    print("\n  --- Kateqoriya üzrə Bölgü ---")
    cat_rows = [[c["name"], c["titles"], c["copies"]] for c in s["by_category"]]
    print_table(["Kateqoriya", "Kitab", "Nüsxə"], cat_rows, [30, 8, 8])


def admin_books_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    while True:
        header("KİTAB İDARƏETMƏSİ (ADMIN)")
        print("  1. Bütün kitablara bax")
        print("  2. Yeni kitab əlavə et")
        print("  3. Kitab məlumatlarını yenilə")
        print("  4. Kitabı sil")
        print("  5. Kitab axtar")
        print("  6. Kitab detalları və rəylər")
        print("  0. Geri")
        choice = ask("Seçim")
        try:
            if choice == "1":
                action_view_catalog(db)
            elif choice == "2":
                header("YENİ KİTAB ƏLAVƏ ET")
                title = ask("Kitabın adı", required=True)
                author = ask("Müəllif", required=True)
                cat_id = select_category(db, allow_none=True)
                isbn = ask("ISBN (boş buraxa bilərsiniz)")
                year = ask_int("Nəşr ili (1450-2100)", min_val=1450, max_val=2100)
                publisher = ask("Nəşriyyat")
                language = ask("Dil", default="Azərbaycanca")
                total_copies = ask_int("Nüsxə sayı", required=True, min_val=0, default=1)
                shelf = ask("Rəf yeri (məs: A2-04)")
                desc = ask("Qısa təsvir")
                book = db.add_book(
                    admin["id"], title, author, cat_id, isbn or None,
                    year, publisher, language, total_copies or 0, shelf, desc,
                )
                print(f"\n  [+] Kitab uğurla əlavə edildi! ID: {book['id']} — '{book['title']}'")
            elif choice == "3":
                header("KİTABI YENİLƏ")
                action_view_catalog(db)
                bid = ask_int("Yenilənəcək kitabın ID-si", required=True, min_val=1)
                if bid is None:
                    continue
                current = db.get_book(bid)
                if not current:
                    print("  [!] Kitab tapılmadı.")
                    continue
                print("  (Dəyişmək istəmədiyiniz sahələrdə Enter basın)")
                title = ask("Yeni ad", default=current["title"])
                author = ask("Yeni müəllif", default=current["author"])
                change_cat = confirm("Kateqoriyanı dəyişmək istəyirsiniz?")
                cat_arg = select_category(db, allow_none=True) if change_cat else ...
                isbn_raw = ask("Yeni ISBN (silmək üçün '-')", default=current["isbn"] if current["isbn"] != "-" else "")
                isbn_arg = None if isbn_raw == "-" else (isbn_raw or None)
                year_raw = ask("Yeni nəşr ili (boş: dəyişmə)", default=str(current["published_year"] or ""))
                year_arg = int(year_raw) if year_raw.isdigit() else ...
                publisher = ask("Yeni nəşriyyat", default=current["publisher"] or "")
                language = ask("Yeni dil", default=current["language"])
                copies = ask_int("Yeni ümumi nüsxə sayı", default=current["total_copies"], min_val=0)
                shelf = ask("Yeni rəf yeri", default=current["shelf_location"] or "")
                desc = ask("Yeni təsvir", default=current["description"] or "")
                updated = db.update_book(
                    admin["id"], bid,
                    title=title, author=author, category_id=cat_arg,
                    isbn=isbn_arg, published_year=year_arg,
                    publisher=publisher, language=language,
                    total_copies=copies, shelf_location=shelf, description=desc,
                )
                print(f"  [+] '{updated['title']}' uğurla yeniləndi (mövcud: {updated['available_copies']}/{updated['total_copies']}).")
            elif choice == "4":
                header("KİTABI SİL")
                action_view_catalog(db)
                bid = ask_int("Silinəcək kitabın ID-si", required=True, min_val=1)
                if bid is not None and confirm(f"ID={bid} olan kitabı silməyə əminsiniz?"):
                    db.delete_book(admin["id"], bid)
                    print("  [+] Kitab silindi.")
            elif choice == "5":
                action_search_books(db)
            elif choice == "6":
                action_book_details(db)
            elif choice == "0":
                return
            else:
                print("  [!] Yanlış seçim.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


def admin_categories_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    while True:
        header("KATEQORİYA İDARƏETMƏSİ")
        cats = db.list_categories()
        rows = [[c["id"], c["name"], c["book_count"], c["description"]] for c in cats]
        print_table(["ID", "Kateqoriya", "Kitab", "Təsvir"], rows, [4, 26, 6, 34])
        print("\n  1. Yeni kateqoriya əlavə et")
        print("  2. Kateqoriyanı yenilə")
        print("  3. Kateqoriyanı sil")
        print("  0. Geri")
        choice = ask("Seçim")
        try:
            if choice == "1":
                name = ask("Kateqoriya adı", required=True)
                desc = ask("Qısa təsvir")
                cat = db.add_category(admin["id"], name, desc)
                print(f"  [+] Kateqoriya əlavə edildi: {cat['name']} (ID={cat['id']})")
            elif choice == "2":
                cid = ask_int("Kateqoriya ID", required=True, min_val=1)
                if cid is not None:
                    name = ask("Yeni ad", required=True)
                    desc = ask("Yeni təsvir")
                    db.update_category(admin["id"], cid, name, desc)
                    print("  [+] Kateqoriya yeniləndi.")
            elif choice == "3":
                cid = ask_int("Silinəcək kateqoriya ID", required=True, min_val=1)
                if cid is not None and confirm("Kateqoriya silinsin? (kitablar kateqoriyasız qalacaq)"):
                    db.delete_category(admin["id"], cid)
                    print("  [+] Kateqoriya silindi.")
            elif choice == "0":
                return
            else:
                print("  [!] Yanlış seçim.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


def admin_users_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    while True:
        header("İSTİFADƏÇİ İDARƏETMƏSİ")
        users = db.list_users()
        rows = [
            [
                u["id"], u["username"], u["full_name"], u["role"],
                "Aktiv" if u["is_active"] else "Blok", u["active_loans"], f"{u['total_fines']:.2f}",
            ]
            for u in users
        ]
        print_table(["ID", "Username", "Ad Soyad", "Rol", "Status", "Aktiv", "Cərimə"], rows, [4, 14, 22, 7, 7, 6, 8])
        print("\n  1. Yeni istifadəçi / admin yarat")
        print("  2. İstifadəçini blokla / aktiv et")
        print("  3. İstifadəçi rolunu dəyiş (user <-> admin)")
        print("  4. İstifadəçinin şifrəsini sıfırla")
        print("  0. Geri")
        choice = ask("Seçim")
        try:
            if choice == "1":
                uname = ask("İstifadəçi adı", required=True)
                fname = ask("Ad və soyad", required=True)
                email = ask("E-poçt", required=True)
                phone = ask("Telefon")
                role = ask("Rol (user/admin)", default="user").lower()
                pw = ask_password("Şifrə (min 4 simvol)")
                created = db.register_user(uname, fname, email, pw, phone, role=role, actor_id=admin["id"])
                print(f"  [+] İstifadəçi yaradıldı: @{created['username']} ({created['role']})")
            elif choice == "2":
                uid = ask_int("İstifadəçi ID", required=True, min_val=1)
                if uid is not None:
                    target = db.get_user(uid)
                    if not target:
                        raise LibraryError("İstifadəçi tapılmadı.")
                    new_state = not bool(target["is_active"])
                    db.set_user_active(admin["id"], uid, new_state)
                    print(f"  [+] @{target['username']} indi {'aktivdir' if new_state else 'bloklanıb'}.")
            elif choice == "3":
                uid = ask_int("İstifadəçi ID", required=True, min_val=1)
                role = ask("Yeni rol (admin/user)", required=True).lower()
                if uid is not None:
                    db.set_user_role(admin["id"], uid, role)
                    print("  [+] Rol uğurla dəyişdirildi.")
            elif choice == "4":
                uid = ask_int("İstifadəçi ID", required=True, min_val=1)
                new_pw = ask_password("Yeni şifrə (min 4 simvol)")
                if uid is not None:
                    db.admin_reset_password(admin["id"], uid, new_pw)
                    print("  [+] Şifrə sıfırlandı.")
            elif choice == "0":
                return
            else:
                print("  [!] Yanlış seçim.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


def admin_loans_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    while True:
        header("İCARƏ VƏ GECİKMƏ NƏZARƏTİ")
        print("  1. Bütün aktiv icarələr")
        print("  2. Yalnız gecikmiş kitablar")
        print("  3. İstifadəçi adına kitab ver")
        print("  4. Kitabı qaytarılmış kimi qeyd et")
        print("  5. Bütün icarə tarixçəsi")
        print("  0. Geri")
        choice = ask("Seçim")
        try:
            if choice == "1" or choice == "2":
                items = db.list_active_loans(only_overdue=(choice == "2"))
                rows = [
                    [i["loan_id"], i["username"], i["book_title"], i["borrow_date"], i["due_date"], i["overdue_days"], f"{i['estimated_fine']:.2f}"]
                    for i in items
                ]
                print_table(["İcarə#", "Oxucu", "Kitab", "Götürülüb", "Son tarix", "Gecikmə", "Cərimə"], rows, [7, 12, 24, 11, 11, 8, 8])
            elif choice == "3":
                uid = ask_int("Oxucu ID", required=True, min_val=1)
                bid = ask_int("Kitab ID", required=True, min_val=1)
                days = ask_int("İcarə müddəti (gün)", default=DEFAULT_LOAN_DAYS, min_val=1, max_val=90)
                if uid is not None and bid is not None and days is not None:
                    res = db.borrow_book(uid, bid, loan_days=days, actor_id=admin["id"])
                    print(f"  [+] '{res['book_title']}' oxucuya verildi (İcarə#{res['loan_id']}, son tarix: {res['due_date']}).")
            elif choice == "4":
                lid = ask_int("Qaytarılan İcarə# ID", required=True, min_val=1)
                if lid is not None:
                    res = db.return_book(lid, actor_id=admin["id"])
                    print(f"  [+] '{res['book_title']}' qaytarıldı. Gecikmə: {res['overdue_days']} gün | Cərimə: {res['fine_amount']:.2f} AZN")
                    if res["next_reservation"]:
                        print(f"  [i] Növbədə gözləyən var: {res['next_reservation']['full_name']} ({res['next_reservation']['email']})")
            elif choice == "5":
                items = db.list_all_loans()
                rows = [
                    [i["loan_id"], i["username"], i["book_title"], i["borrow_date"], i["return_date"], i["status"], f"{i['fine_amount']:.2f}"]
                    for i in items
                ]
                print_table(["İcarə#", "Oxucu", "Kitab", "Götürülüb", "Qaytarılıb", "Status", "Cərimə"], rows, [7, 12, 24, 11, 11, 9, 8])
            elif choice == "0":
                return
            else:
                print("  [!] Yanlış seçim.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


def admin_reservations_reviews_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    while True:
        header("REZERVASİYALAR VƏ RƏYLƏR")
        print("  1. Aktiv rezervasiyalar")
        print("  2. Rezervasiyanı ləğv et / yerinə yetirildi et")
        print("  3. Bütün rəylərə bax")
        print("  4. Uyğunsuz rəyi sil")
        print("  0. Geri")
        choice = ask("Seçim")
        try:
            if choice == "1":
                items = db.list_reservations(only_active=True)
                rows = [[r["id"], r["username"], r["book_title"], r["available_copies"], r["reserved_at"]] for r in items]
                print_table(["ID", "Oxucu", "Kitab", "Mövcud", "Tarix"], rows, [4, 14, 28, 7, 20])
            elif choice == "2":
                rid = ask_int("Rezervasiya ID", required=True, min_val=1)
                status = ask("Yeni status (fulfilled/cancelled)", required=True).lower()
                if rid is not None:
                    db.update_reservation_status(rid, status, actor_id=admin["id"])
                    print("  [+] Status yeniləndi.")
            elif choice == "3":
                items = db.list_reviews()
                rows = [[r["id"], r["book_title"], r["username"], f"{r['rating']}/5", r["comment"]] for r in items]
                print_table(["ID", "Kitab", "Oxucu", "Bal", "Rəy"], rows, [4, 22, 12, 5, 32])
            elif choice == "4":
                rid = ask_int("Silinəcək rəy ID", required=True, min_val=1)
                if rid is not None and confirm("Rəy silinsin?"):
                    db.delete_review(admin["id"], rid)
                    print("  [+] Rəy silindi.")
            elif choice == "0":
                return
            else:
                print("  [!] Yanlış seçim.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


def admin_export_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    header("CSV HESABAT İXRACI (EXCEL ÜÇÜN)")
    print("  1. Kitab kataloqu (kitab_kataloqu_YYYY-MM-DD.csv)")
    print("  2. İstifadəçilər siyahısı")
    print("  3. İcarə tarixçəsi")
    print("  0. Geri")
    choice = ask("Seçim")
    mapping = {"1": "books", "2": "users", "3": "loans"}
    if choice in mapping:
        path = db.export_csv(mapping[choice], admin["id"])
        print(f"  [+] Hesabat hazırdır: {path}")
    elif choice != "0":
        print("  [!] Yanlış seçim.")


def admin_menu(db: LibraryDB, admin: dict[str, Any]) -> None:
    while True:
        header(f"ADMIN PANELİ | {admin['full_name']} (@{admin['username']})")
        print("   1. Ümumi statistika (Dashboard)")
        print("   2. Kitab idarəetməsi (Əlavə et / Yenilə / Sil / Axtar)")
        print("   3. Kateqoriya idarəetməsi")
        print("   4. İstifadəçi idarəetməsi (Rol, Blok, Şifrə sıfırlama)")
        print("   5. İcarə və gecikmə nəzarəti")
        print("   6. Rezervasiyalar və rəylər")
        print("   7. Hesabatları CSV olaraq ixrac et")
        print("   8. Əməliyyat jurnalı (Activity Logs)")
        print("   9. Profilim və şifrəni dəyiş")
        print("   0. Hesabdan çıx (Logout)")
        choice = ask("Seçiminiz")

        try:
            if choice == "1":
                admin_stats_view(db)
            elif choice == "2":
                admin_books_menu(db, admin)
                continue
            elif choice == "3":
                admin_categories_menu(db, admin)
                continue
            elif choice == "4":
                admin_users_menu(db, admin)
                continue
            elif choice == "5":
                admin_loans_menu(db, admin)
                continue
            elif choice == "6":
                admin_reservations_reviews_menu(db, admin)
                continue
            elif choice == "7":
                admin_export_menu(db, admin)
            elif choice == "8":
                header("SON ƏMƏLİYYAT JURNALI")
                logs = db.get_activity_logs(limit=25)
                rows = [[g["id"], g["created_at"], g["username"], g["action"], g["details"]] for g in logs]
                print_table(["ID", "Tarix", "İstifadəçi", "Əməliyyat", "Təfərrüat"], rows, [4, 19, 11, 16, 36])
            elif choice == "9":
                admin = action_profile(db, admin)
                continue
            elif choice == "0":
                print("  Admin hesabından çıxış edildi.")
                return
            else:
                print("  [!] Yanlış seçim, yenidən cəhd edin.")
        except LibraryError as exc:
            print(f"  [!] Xəta: {exc}")
        pause()


# ---------------------------------------------------------------------------
# Əsas Giriş Ekranı
# ---------------------------------------------------------------------------

def main() -> None:
    db = LibraryDB()
    while True:
        header("KİTABXANA İDARƏETMƏ SİSTEMİ (Python + SQLite/SQL)")
        print("  Demo hesablar:")
        print("    • Admin : admin / admin123")
        print("    • Oxucu : elvin / elvin123  |  aylin / aylin123")
        line("-")
        print("  1. Daxil ol (Login)")
        print("  2. Qeydiyyatdan keç (Yeni oxucu hesabı)")
        print("  3. Kataloqa qonaq kimi bax")
        print("  4. Kitab axtar (Qonaq rejimi)")
        print("  0. Proqramdan çıx")
        choice = ask("Seçiminiz")

        if choice == "1":
            try:
                username = ask("İstifadəçi adı", required=True)
                password = ask_password("Şifrə")
                user = db.authenticate(username, password)
                print(f"\n  [+] Xoş gəldiniz, {user['full_name']}!")
                if user["role"] == "admin":
                    admin_menu(db, user)
                else:
                    user_menu(db, user)
            except LibraryError as exc:
                print(f"  [!] {exc}")
                pause()
        elif choice == "2":
            try:
                header("YENİ OXUCU QEYDİYYATI")
                username = ask("İstifadəçi adı (min 3 simvol)", required=True)
                full_name = ask("Ad və soyad", required=True)
                email = ask("E-poçt", required=True)
                phone = ask("Telefon (istəyə bağlı)")
                pw = ask_password("Şifrə (min 4 simvol)")
                pw2 = ask_password("Şifrə təkrarı")
                if pw != pw2:
                    raise LibraryError("Şifrələr uyğun gəlmir.")
                new_user = db.register_user(username, full_name, email, pw, phone)
                print(f"\n  [+] Qeydiyyat tamamlandı! Xoş gəldiniz, {new_user['full_name']}.")
                if confirm("İndi daxil olmaq istəyirsiniz?"):
                    user_menu(db, new_user)
            except LibraryError as exc:
                print(f"  [!] {exc}")
                pause()
        elif choice == "3":
            action_view_catalog(db)
            pause()
        elif choice == "4":
            action_search_books(db)
            pause()
        elif choice == "0":
            print("\n  Proqramdan istifadə etdiyiniz üçün təşəkkürlər. Sağ olun!\n")
            break
        else:
            print("  [!] Yanlış seçim.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n  Proqram dayandırıldı.")
