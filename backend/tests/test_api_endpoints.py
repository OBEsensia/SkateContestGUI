from io import BytesIO
import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse
import openpyxl

from competition_manager import PoolCreateData, assign_competitor_to_pool, create_pool
from db_manager import get_connection, initialize_database
import main


class TestApiEndpoints(unittest.TestCase):
    """Unit tests for FastAPI endpoint handler functions in main.py."""

    def setUp(self) -> None:
        """Set up an isolated database and temp directory for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "api_test.db")
        self.logo_dir = os.path.join(self.temp_dir.name, "logos")
        os.makedirs(self.logo_dir, exist_ok=True)
        initialize_database(self.db_path)
        self.conn = get_connection(self.db_path)

    def tearDown(self) -> None:
        """Close SQLite connection before cleaning up temporary files."""
        self.conn.close()
        self.temp_dir.cleanup()

    def test_competition_category_and_competitor_endpoints(self) -> None:
        """Create competition, register skater, and reject duplicates."""
        created = main.create_new_competition(
            main.CompetitionCreate(name="API Jam", event_date="2026-11-29"),
            db_conn=self.conn,
        )
        comp_id = created["competition_id"]

        competitions = main.get_all_competitions(db_conn=self.conn)
        self.assertEqual(len(competitions), 1)
        self.assertEqual(competitions[0]["name"], "API Jam")

        payload = main.CompetitorCreate(
            first_name="Tony",
            last_name="Hawk",
            category="Open U18 years old - Boys",
            nationality="USA",
        )
        res = main.register_competitor(comp_id, payload, db_conn=self.conn)
        self.assertIsInstance(res["competitor_id"], int)

        with self.assertRaises(HTTPException) as ctx:
            main.register_competitor(comp_id, payload, db_conn=self.conn)
        self.assertEqual(ctx.exception.status_code, 400)

        categories = main.get_categories(comp_id, db_conn=self.conn)
        self.assertEqual(
            [c["name"] for c in categories],
            ["Open U18 years old - Boys"],
        )

        competitors = main.get_competitors_for_competition(
            comp_id, db_conn=self.conn
        )
        self.assertEqual(len(competitors), 1)
        self.assertEqual(competitors[0]["first_name"], "Tony")

    def test_upload_competitors_excel_endpoint(self) -> None:
        """Validate Excel upload response counters and invalid extension."""
        comp_id = main.create_new_competition(
            main.CompetitionCreate(name="Upload Jam", event_date="2026-11-29"),
            db_conn=self.conn,
        )["competition_id"]

        bad_upload = UploadFile(file=BytesIO(b"hello"), filename="bad.csv")
        with self.assertRaises(HTTPException) as ctx:
            main.upload_competitors_excel(
                comp_id, file=bad_upload, db_conn=self.conn
            )
        self.assertEqual(ctx.exception.status_code, 400)

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(
            [
                "Statut de la commande",
                "Prénom participant",
                "Nom participant",
                "Genre / Gender",
                "Catégorie",
                "Nationalité",
            ]
        )
        ws.append(
            [
                "Validé",
                "Rafi",
                "Haerbos",
                "Garçons / Boys",
                "Open U18 years old",
                "Belgium \U0001f1e7\U0001f1ea",
            ]
        )
        ws.append(
            [
                "Annulé",
                "Ella",
                "Sobková",
                "Filles / Girls",
                "U15 years old",
                "Czech Republic",
            ]
        )
        buffer = BytesIO()
        wb.save(buffer)
        buffer.seek(0)

        valid_upload = UploadFile(file=buffer, filename="nested/export.xlsx")
        with patch.object(main, "BASE_DIR", self.temp_dir.name):
            summary = main.upload_competitors_excel(
                comp_id, file=valid_upload, db_conn=self.conn
            )

        self.assertEqual(
            summary,
            {
                "imported_count": 1,
                "skipped_cancelled": 1,
                "skipped_duplicates": 0,
                "categories_detected": 1,
            },
        )
        self.assertFalse(
            os.path.exists(os.path.join(self.temp_dir.name, "temp_export.xlsx"))
        )

    def test_reorder_pool_and_pdf_export_endpoints(self) -> None:
        """Reorder pool competitors and verify PDF FileResponse endpoints."""
        comp_id = main.create_new_competition(
            main.CompetitionCreate(name="PDF Jam", event_date="2026-11-29"),
            db_conn=self.conn,
        )["competition_id"]

        s1 = main.register_competitor(
            comp_id,
            main.CompetitorCreate(
                first_name="Rafi",
                last_name="Haerbos",
                category="Open U18 years old - Boys",
                nationality="BELGIUM \U0001f1e7\U0001f1ea",
            ),
            db_conn=self.conn,
        )["competitor_id"]
        s2 = main.register_competitor(
            comp_id,
            main.CompetitorCreate(
                first_name="Karel",
                last_name="Lukeš",
                category="Open U18 years old - Boys",
                nationality="CZE",
            ),
            db_conn=self.conn,
        )["competitor_id"]

        cat_id = main.get_categories(comp_id, db_conn=self.conn)[0]["id"]
        pool_id = create_pool(
            self.conn,
            PoolCreateData(comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        assign_competitor_to_pool(self.conn, pool_id, s1, 1)
        assign_competitor_to_pool(self.conn, pool_id, s2, 2)

        reorder_res = main.reorder_pool_endpoint(
            main.ReorderPoolRequest(pool_id=pool_id, competitor_ids=[s2, s1]),
            db_conn=self.conn,
        )
        self.assertEqual(reorder_res, {"status": "success"})

        pools = main.get_pools_for_category(
            comp_id, cat_id, phase="Qualifications", db_conn=self.conn
        )
        self.assertEqual(
            [c["competitor_id"] for c in pools[0]["competitors"]],
            [s2, s1],
        )

        with (
            patch.object(main, "BASE_DIR", self.temp_dir.name),
            patch.object(main, "LOGOS_DIR", self.logo_dir),
        ):
            start_resp = main.export_startlist_pdf_endpoint(
                comp_id, cat_id, phase="Qualifications", db_conn=self.conn
            )
            rank_resp = main.export_ranking_pdf_endpoint(
                comp_id, cat_id, phase="Qualifications", db_conn=self.conn
            )

        for resp in (start_resp, rank_resp):
            self.assertIsInstance(resp, FileResponse)
            self.assertEqual(resp.media_type, "application/pdf")
            with open(resp.path, "rb") as handle:
                self.assertEqual(handle.read(5), b"%PDF-")

        self.assertEqual(
            start_resp.filename,
            "StartList_Open_U18_years_old-Boys_Qualifications.pdf",
        )

    def test_sanitize_filename_part(self) -> None:
        """Sanitize category and phase labels for safe downloaded filenames."""
        self.assertEqual(
            main._sanitize_filename_part("Open U18 years old - Boys"),
            "Open_U18_years_old-Boys",
        )
        self.assertEqual(
            main._sanitize_filename_part("U15 / Girls : Test"),
            "U15_Girls_Test",
        )
        self.assertEqual(
            main._sanitize_filename_part("Semi-Final \U0001f6f9"),
            "Semi-Final",
        )

    def test_archive_filter_and_delete_competitions_endpoints(self) -> None:
        """Verify include_archived filtering, archive toggle, and deletion."""
        c1 = main.create_new_competition(
            main.CompetitionCreate(name="Active Test", event_date="2026-12-01"),
            db_conn=self.conn,
        )["competition_id"]
        c2 = main.create_new_competition(
            main.CompetitionCreate(name="Keep Me", event_date="2026-12-02"),
            db_conn=self.conn,
        )["competition_id"]

        logo_c1 = os.path.join(self.logo_dir, f"comp_{c1}_logo.png")
        pdf_c1 = os.path.join(self.temp_dir.name, f"ranking_{c1}_1_Final.pdf")
        logo_c2 = os.path.join(self.logo_dir, f"comp_{c2}_logo.png")
        for path in (logo_c1, pdf_c1, logo_c2):
            with open(path, "wb") as handle:
                handle.write(b"data")

        arch_res = main.archive_competitions_endpoint(
            main.CompetitionArchiveRequest(competition_ids=[c2], archived=True),
            db_conn=self.conn,
        )
        self.assertEqual(arch_res, {"updated_count": 1, "archived": True})

        active_only = main.get_all_competitions(
            include_archived=False, db_conn=self.conn
        )
        self.assertEqual([c["id"] for c in active_only], [c1])

        all_comps = main.get_all_competitions(
            include_archived=True, db_conn=self.conn
        )
        self.assertEqual([c["id"] for c in all_comps], [c2, c1])

        with (
            patch.object(main, "BASE_DIR", self.temp_dir.name),
            patch.object(main, "LOGOS_DIR", self.logo_dir),
        ):
            del_res = main.delete_competitions_endpoint(
                main.CompetitionDeleteRequest(competition_ids=[c1, c2]),
                db_conn=self.conn,
            )

        self.assertEqual(
            del_res,
            {
                "deleted_ids": [c1],
                "deleted_count": 1,
                "skipped_archived_ids": [c2],
                "removed_files": 2,
            },
        )
        self.assertFalse(os.path.exists(logo_c1))
        self.assertFalse(os.path.exists(pdf_c1))
        self.assertTrue(os.path.exists(logo_c2))


if __name__ == "__main__":
    unittest.main()
