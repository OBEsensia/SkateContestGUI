import os
import tempfile
import unittest

import openpyxl

from competition_manager import (
    ExcelImportResult,
    _build_category_name,
    _find_column_index,
    _normalize_gender,
    _strip_emojis,
    create_competition,
    import_competitors_from_excel,
)
from db_manager import get_connection, setup_database


class TestExcelHelpers(unittest.TestCase):
    """Unit tests for text sanitization, gender normalization, and headers."""

    def test_strip_emojis_removes_flags_and_preserves_accents(self) -> None:
        """Strip emojis/symbols and extra spaces while keeping accents."""
        self.assertEqual(
            _strip_emojis("Belgium  \U0001f1e7\U0001f1ea "),
            "Belgium",
        )
        self.assertEqual(
            _strip_emojis("Skate\ufe0f\u200d\u2b50  Park"),
            "Skate Park",
        )
        self.assertEqual(
            _strip_emojis("Sobková Dąbrowska Völker Simão Curaçao"),
            "Sobková Dąbrowska Völker Simão Curaçao",
        )

    def test_normalize_gender_variants(self) -> None:
        """Map French and English gender values to Boys or Girls."""
        girls_cases = [
            "Filles / Girls",
            "Fille",
            "Girl",
            "Girls",
            "Femme",
            "Female",
            "Woman",
            "F",
        ]
        for raw in girls_cases:
            with self.subTest(raw=raw):
                self.assertEqual(_normalize_gender(raw), "Girls")

        boys_cases = [
            "Garçons / Boys",
            "Garçon",
            "Garcon",
            "Boy",
            "Boys",
            "Homme",
            "Male",
            "Man",
            "M",
            "H",
        ]
        for raw in boys_cases:
            with self.subTest(raw=raw):
                self.assertEqual(_normalize_gender(raw), "Boys")

        self.assertEqual(_normalize_gender("Non-Binary"), "Non-Binary")
        self.assertEqual(_normalize_gender("\U0001f6f9"), "")

    def test_build_category_name_preserves_label_and_avoids_duplication(
        self,
    ) -> None:
        """Combine age label and gender with ' - ' separator when needed."""
        self.assertEqual(
            _build_category_name("Open U18 years old", "Garçons / Boys"),
            "Open U18 years old - Boys",
        )
        self.assertEqual(
            _build_category_name("Open U18 years old", "Filles / Girls"),
            "Open U18 years old - Girls",
        )
        self.assertEqual(
            _build_category_name("U15 years old", "Filles / Girls"),
            "U15 years old - Girls",
        )
        self.assertEqual(_build_category_name("U12 Boy", None), "U12 Boy")
        self.assertEqual(
            _build_category_name("Open U18 years old BOYS", "Garçons / Boys"),
            "Open U18 years old BOYS",
        )
        self.assertEqual(
            _build_category_name("", "Garçons / Boys"),
            "Open - Boys",
        )

    def test_find_column_index_excludes_payer_and_avoids_prenom_for_nom(
        self,
    ) -> None:
        """Prefer participant columns even when payer columns come first."""
        headers = {
            1: "Nom payeur",
            2: "Prénom payeur",
            3: "Prénom participant",
            4: "Nom participant",
        }
        first_idx = _find_column_index(
            headers,
            ["first", "prenom", "prénom", "name"],
            exclude_terms=["payeur", "payer"],
            prefer_terms=["participant"],
        )
        last_idx = _find_column_index(
            headers,
            ["last", "nom", "family"],
            exclude_terms=["payeur", "payer"],
            prefer_terms=["participant"],
        )
        self.assertEqual(first_idx, 3)
        self.assertEqual(last_idx, 4)

        headers_no_prefer = {1: "Prénom", 2: "Nom"}
        self.assertEqual(
            _find_column_index(headers_no_prefer, ["nom"]),
            2,
        )


class TestExcelImport(unittest.TestCase):
    """Unit tests for Excel competitor import workflows."""

    def setUp(self) -> None:
        """Set up a temporary database and working directory."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "excel_test.db")
        setup_database(self.db_path)
        self.conn = get_connection(self.db_path)
        self.comp_id = create_competition(
            self.conn, "HelloAsso Test", "2026-11-29"
        )

    def tearDown(self) -> None:
        """Close SQLite connection before cleaning up temp directory."""
        self.conn.close()
        self.temp_dir.cleanup()

    def test_helloasso_two_column_import(self) -> None:
        """Import HelloAsso sheet with payer, status, duplicate, and emojis."""
        xlsx_path = os.path.join(self.temp_dir.name, "helloasso.xlsx")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(
            [
                "Nom payeur",
                "Prénom payeur",
                "Statut de la commande",
                "Nom participant",
                "Prénom participant",
                "Genre / Gender",
                "Catégorie / Category : 1 par/per person",
                "Nationalité / Nationality",
            ]
        )
        # Valid rows
        ws.append(
            [
                "ParentA",
                "Alice",
                "Validé",
                "Haerbos",
                "Rafi",
                "Garçons / Boys",
                "Open U18 years old",
                "Belgium \U0001f1e7\U0001f1ea",
            ]
        )
        ws.append(
            [
                "ParentB",
                "Bob",
                "Validé",
                "van de Straat",
                "Maya",
                "Filles / Girls",
                "Open U18 years old",
                "",
            ]
        )
        ws.append(
            [
                "ParentC",
                "Carl",
                "Validé",
                "Farrouilh ",
                "Margaux ",
                "Filles / Girls",
                "U12 years old",
                "Française",
            ]
        )
        # Cancelled and refunded rows
        ws.append(
            [
                "ParentD",
                "Dan",
                "Annulé",
                "Sobková",
                "Ella",
                "Filles / Girls",
                "U15 years old",
                "Czech Republic",
            ]
        )
        ws.append(
            [
                "ParentE",
                "Eve",
                "Remboursé",
                "Bernard",
                "Marco",
                "Garçons / Boys",
                "U15 years old",
                "France",
            ]
        )
        # Duplicate valid row
        ws.append(
            [
                "ParentA",
                "Alice",
                "Validé",
                "Haerbos",
                "Rafi",
                "Garçons / Boys",
                "Open U18 years old",
                "Belgium \U0001f1e7\U0001f1ea",
            ]
        )
        # Empty row
        ws.append([None, None, "Validé", None, None, None, None, None])
        wb.save(xlsx_path)

        result: ExcelImportResult = import_competitors_from_excel(
            self.conn, xlsx_path, self.comp_id
        )
        self.assertEqual(result.imported_count, 3)
        self.assertEqual(result.skipped_cancelled, 2)
        self.assertEqual(result.skipped_duplicates, 1)
        self.assertEqual(result.categories_detected, 3)

        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT c.first_name, c.last_name, cat.name, c.nationality
            FROM competitor c
            JOIN category cat ON c.category_id = cat.id
            WHERE c.competition_id = ?
            ORDER BY c.id ASC
            """,
            (self.comp_id,),
        )
        rows = cursor.fetchall()
        self.assertEqual(
            rows,
            [
                ("Rafi", "Haerbos", "Open U18 years old - Boys", "BELGIUM"),
                ("Maya", "van de Straat", "Open U18 years old - Girls", "FRA"),
                ("Margaux", "Farrouilh", "U12 years old - Girls", "FRANÇAISE"),
            ],
        )

    def test_legacy_single_column_import(self) -> None:
        """Keep full compatibility with legacy 1-column category exports."""
        xlsx_path = os.path.join(self.temp_dir.name, "legacy.xlsx")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["First Name", "Last Name", "Category", "Nationality"])
        ws.append(["Leo", "Poli", "U12 Boy", "ita"])
        wb.save(xlsx_path)

        result = import_competitors_from_excel(
            self.conn, xlsx_path, self.comp_id
        )
        self.assertEqual(result.imported_count, 1)
        self.assertEqual(result.categories_detected, 1)

        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT name FROM category WHERE competition_id = ?",
            (self.comp_id,),
        )
        self.assertEqual(cursor.fetchone()[0], "U12 Boy")

    def test_missing_name_columns_raises_key_error(self) -> None:
        """Raise KeyError when first or last name column is absent."""
        xlsx_path = os.path.join(self.temp_dir.name, "missing_cols.xlsx")
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Category", "Nationality"])
        ws.append(["U12 Boy", "FRA"])
        wb.save(xlsx_path)

        with self.assertRaises(KeyError):
            import_competitors_from_excel(self.conn, xlsx_path, self.comp_id)

    def test_corrupted_file_raises_value_error(self) -> None:
        """Raise ValueError when uploaded file is not a valid Excel file."""
        bad_path = os.path.join(self.temp_dir.name, "not_excel.xlsx")
        with open(bad_path, "w", encoding="utf-8") as handle:
            handle.write("not an xlsx archive")

        with self.assertRaises(ValueError):
            import_competitors_from_excel(self.conn, bad_path, self.comp_id)


if __name__ == "__main__":
    unittest.main()
