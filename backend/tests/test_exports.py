import os
import tempfile
import unittest
from unittest.mock import patch

import openpyxl

from competition_manager import (
    CompetitorRegistration,
    PoolCreateData,
    assign_competitor_to_pool,
    create_competition,
    create_pool,
    export_phase_results_to_excel,
    export_ranking_pdf,
    export_startlist_pdf,
    register_competitor_manually,
)
from db_manager import get_connection, setup_database


class TestExports(unittest.TestCase):
    """Unit tests for Excel results export and Unicode-safe PDF exports."""

    def setUp(self) -> None:
        """Create an isolated temporary database and competition."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "exports_test.db")
        self.logo_dir = os.path.join(self.temp_dir.name, "logos")
        os.makedirs(self.logo_dir, exist_ok=True)
        setup_database(self.db_path)
        self.conn = get_connection(self.db_path)
        self.comp_id = create_competition(
            self.conn, "Export Jam \U0001f6f9", "2026-11-29"
        )

    def tearDown(self) -> None:
        """Close SQLite connection before cleaning up temporary files."""
        self.conn.close()
        self.temp_dir.cleanup()

    def _seed_sample_data(self) -> int:
        """Populate a category with Unicode/emoji skaters, runs, and Semi."""
        s1 = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                self.comp_id,
                "Rafi",
                "Haerbos",
                "Open U18 years old - Boys",
                "BELGIUM \U0001f1e7\U0001f1ea",
            ),
        )
        s2 = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                self.comp_id,
                "Karel",
                "Žáčková-Dąbrowska-Lukeš",
                "Open U18 years old - Boys",
                "CZE",
            ),
        )
        s3 = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                self.comp_id,
                "Marco",
                "Bernard",
                "Open U18 years old - Boys",
                "FRA",
            ),
        )

        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id FROM category WHERE competition_id = ?",
            (self.comp_id,),
        )
        cat_id = cursor.fetchone()[0]

        q_pool = create_pool(
            self.conn,
            PoolCreateData(self.comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        assign_competitor_to_pool(self.conn, q_pool, s1, 1)
        assign_competitor_to_pool(self.conn, q_pool, s2, 2)
        assign_competitor_to_pool(self.conn, q_pool, s3, 3)

        semi_pool = create_pool(
            self.conn,
            PoolCreateData(self.comp_id, cat_id, "Semi-Final", "Heat 1"),
        )
        assign_competitor_to_pool(self.conn, semi_pool, s1, 1)

        cursor.execute(
            """
            INSERT INTO run (competitor_id, phase, run_number, final_score)
            VALUES (?, 'Qualifications', 1, 91.25),
                   (?, 'Qualifications', 2, 85.0),
                   (?, 'Qualifications', 1, 78.5),
                   (?, 'Qualifications', 1, -1.0)
            """,
            (s1, s1, s2, s3),
        )
        self.conn.commit()
        return cat_id

    def test_excel_export_empty_competition_creates_no_results_sheet(
        self,
    ) -> None:
        """Create a 'No Results' sheet when no pools have competitors."""
        out_xlsx = os.path.join(self.temp_dir.name, "empty_export.xlsx")
        export_phase_results_to_excel(self.conn, self.comp_id, out_xlsx)

        wb = openpyxl.load_workbook(out_xlsx)
        self.assertEqual(wb.sheetnames, ["No Results"])

    def test_excel_export_score_modes_and_qualification_status(self) -> None:
        """Verify all score_mode layouts, DNS cells, and next-phase info."""
        self._seed_sample_data()

        expected_headers = {
            "all": [
                "Rank",
                "First Name",
                "Last Name",
                "Nationality",
                "Best Score",
                "Run 1",
                "Run 2",
                "Qualified for Semi-Final?",
                "Heat (Semi-Final)",
                "Order (Semi-Final)",
            ],
            "best_only": [
                "Rank",
                "First Name",
                "Last Name",
                "Nationality",
                "Best Score",
                "Qualified for Semi-Final?",
                "Heat (Semi-Final)",
                "Order (Semi-Final)",
            ],
            "runs_only": [
                "Rank",
                "First Name",
                "Last Name",
                "Nationality",
                "Run 1",
                "Run 2",
                "Qualified for Semi-Final?",
                "Heat (Semi-Final)",
                "Order (Semi-Final)",
            ],
            "none": [
                "Rank",
                "First Name",
                "Last Name",
                "Nationality",
                "Qualified for Semi-Final?",
                "Heat (Semi-Final)",
                "Order (Semi-Final)",
            ],
        }

        for mode, headers in expected_headers.items():
            with self.subTest(score_mode=mode):
                out_xlsx = os.path.join(
                    self.temp_dir.name, f"export_{mode}.xlsx"
                )
                export_phase_results_to_excel(
                    self.conn, self.comp_id, out_xlsx, score_mode=mode
                )
                wb = openpyxl.load_workbook(out_xlsx)
                sheet = wb["Open U18 years _Qualifications"]
                actual_headers = [cell.value for cell in sheet[1]]
                self.assertEqual(actual_headers, headers)

                if mode == "all":
                    row_s1 = [cell.value for cell in sheet[2]]
                    self.assertEqual(
                        row_s1,
                        [
                            1,
                            "Rafi",
                            "Haerbos",
                            "BELGIUM \U0001f1e7\U0001f1ea",
                            91.25,
                            91.25,
                            85.0,
                            "YES",
                            "Heat 1",
                            1,
                        ],
                    )
                    row_dns = [cell.value for cell in sheet[4]]
                    self.assertEqual(row_dns[0], "-")
                    self.assertEqual(row_dns[4], "DNS")
                    self.assertEqual(row_dns[5], "DNS")
                    self.assertEqual(row_dns[7], "NO")

    def test_pdf_exports_with_unicode_and_emoji_data(self) -> None:
        """Generate valid PDFs for start list and ranking across score modes."""
        cat_id = self._seed_sample_data()

        startlist_pdf = os.path.join(self.temp_dir.name, "startlist.pdf")
        export_startlist_pdf(
            self.conn,
            self.comp_id,
            cat_id,
            "Qualifications",
            startlist_pdf,
            self.logo_dir,
        )
        with open(startlist_pdf, "rb") as handle:
            self.assertEqual(handle.read(5), b"%PDF-")

        for mode in ("all", "best_only", "runs_only", "none"):
            with self.subTest(score_mode=mode):
                ranking_pdf = os.path.join(
                    self.temp_dir.name, f"ranking_{mode}.pdf"
                )
                export_ranking_pdf(
                    self.conn,
                    self.comp_id,
                    cat_id,
                    "Qualifications",
                    ranking_pdf,
                    self.logo_dir,
                    score_mode=mode,
                    cut_threshold=2,
                )
                with open(ranking_pdf, "rb") as handle:
                    self.assertEqual(handle.read(5), b"%PDF-")

    def test_pdf_exports_fallback_to_helvetica_without_crashing(self) -> None:
        """Ensure core-font fallback still generates PDFs without errors."""
        cat_id = self._seed_sample_data()
        startlist_pdf = os.path.join(self.temp_dir.name, "fallback_start.pdf")
        ranking_pdf = os.path.join(self.temp_dir.name, "fallback_rank.pdf")

        with patch(
            "competition_manager._find_unicode_font_paths",
            return_value=None,
        ):
            export_startlist_pdf(
                self.conn,
                self.comp_id,
                cat_id,
                "Qualifications",
                startlist_pdf,
                self.logo_dir,
            )
            export_ranking_pdf(
                self.conn,
                self.comp_id,
                cat_id,
                "Qualifications",
                ranking_pdf,
                self.logo_dir,
            )

        for path in (startlist_pdf, ranking_pdf):
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(5), b"%PDF-")


if __name__ == "__main__":
    unittest.main()
