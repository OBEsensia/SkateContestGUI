import os
import sys
import tempfile
import unittest

from competition_manager import (
    CompetitorRegistration,
    PoolCreateData,
    assign_competitor_to_pool,
    create_competition,
    create_pool,
    delete_competitions,
    list_competitions,
    register_competitor_manually,
    set_competitions_archived,
)
from db_manager import get_connection, initialize_database, setup_database

REPO_ROOT: str = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

import update  # noqa: E402


class TestCompetitionManagement(unittest.TestCase):
    """Unit tests for listing, archiving, deleting, and schema updates."""

    def setUp(self) -> None:
        """Create an isolated migrated database and export directories."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "manage_test.db")
        self.logo_dir = os.path.join(self.temp_dir.name, "logos")
        self.export_dir = os.path.join(self.temp_dir.name, "exports")
        os.makedirs(self.logo_dir, exist_ok=True)
        os.makedirs(self.export_dir, exist_ok=True)
        initialize_database(self.db_path)
        self.conn = get_connection(self.db_path)

    def tearDown(self) -> None:
        """Close SQLite connection before cleaning up temporary directory."""
        self.conn.close()
        self.temp_dir.cleanup()

    def _create_populated_competition(self, name: str) -> int:
        """Create a competition with category, skater, pool, run, and files."""
        comp_id = create_competition(self.conn, name, "2026-12-12")
        skater_id = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                comp_id, "Alex", "Rider", "Open Boy", "FRA"
            ),
        )
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id FROM category WHERE competition_id = ?", (comp_id,)
        )
        cat_id = cursor.fetchone()[0]
        pool_id = create_pool(
            self.conn,
            PoolCreateData(comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        assign_competitor_to_pool(self.conn, pool_id, skater_id, 1)
        cursor.execute(
            "INSERT INTO run (competitor_id, phase, run_number, final_score) "
            "VALUES (?, 'Qualifications', 1, 82.0)",
            (skater_id,),
        )
        run_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO score (run_id, judge_id, score_value) "
            "VALUES (?, 1, 82.0)",
            (run_id,),
        )
        self.conn.commit()

        files = [
            os.path.join(self.logo_dir, f"comp_{comp_id}_logo.png"),
            os.path.join(self.export_dir, f"export_competition_{comp_id}.xlsx"),
            os.path.join(self.export_dir, f"ranking_{comp_id}_1_Final.pdf"),
            os.path.join(
                self.export_dir, f"startlist_{comp_id}_1_Qualifications.pdf"
            ),
        ]
        for file_path in files:
            with open(file_path, "wb") as handle:
                handle.write(b"artifact")
        return comp_id

    def test_list_competitions_counts_and_archive_filter(self) -> None:
        """Return skater/category counts and filter archived competitions."""
        c1 = self._create_populated_competition("Test 1")
        c2 = create_competition(self.conn, "Official Event", "2026-12-13")

        self.assertEqual(set_competitions_archived(self.conn, [], True), 0)
        self.assertEqual(set_competitions_archived(self.conn, [c2], True), 1)

        active = list_competitions(self.conn, include_archived=False)
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["id"], c1)
        self.assertFalse(active[0]["is_archived"])
        self.assertEqual(active[0]["skater_count"], 1)
        self.assertEqual(active[0]["category_count"], 1)

        all_items = list_competitions(self.conn, include_archived=True)
        self.assertEqual([item["id"] for item in all_items], [c2, c1])
        self.assertTrue(all_items[0]["is_archived"])
        self.assertEqual(all_items[0]["skater_count"], 0)
        self.assertEqual(all_items[0]["category_count"], 0)

        self.assertEqual(set_competitions_archived(self.conn, [c2], False), 1)
        self.assertEqual(len(list_competitions(self.conn)), 2)

    def test_delete_competitions_cascades_and_protects_archived(self) -> None:
        """Delete active competitions and files; skip archived ones."""
        c_delete = self._create_populated_competition("Old Test")
        c_keep = self._create_populated_competition("Archived Official")
        set_competitions_archived(self.conn, [c_keep], True)

        empty_res = delete_competitions(
            self.conn, [], self.logo_dir, self.export_dir
        )
        self.assertEqual(empty_res.deleted_ids, [])
        self.assertEqual(empty_res.skipped_archived_ids, [])
        self.assertEqual(empty_res.removed_files, 0)

        result = delete_competitions(
            self.conn, [c_delete, c_keep], self.logo_dir, self.export_dir
        )
        self.assertEqual(result.deleted_ids, [c_delete])
        self.assertEqual(result.skipped_archived_ids, [c_keep])
        self.assertEqual(result.removed_files, 4)

        cursor = self.conn.cursor()
        cursor.execute("SELECT id FROM competition")
        self.assertEqual(cursor.fetchall(), [(c_keep,)])

        for table in ("category", "competitor", "pool", "run", "score"):
            with self.subTest(table=table):
                cursor.execute(f"SELECT COUNT(*) FROM {table}")
                self.assertEqual(cursor.fetchone()[0], 1)

        self.assertFalse(
            os.path.exists(
                os.path.join(self.logo_dir, f"comp_{c_delete}_logo.png")
            )
        )
        self.assertTrue(
            os.path.exists(
                os.path.join(self.logo_dir, f"comp_{c_keep}_logo.png")
            )
        )

    def test_update_logical_schema_detects_migration_and_backup_path(
        self,
    ) -> None:
        """Verify update.py logical schema diff and backup collision guard."""
        base_db = os.path.join(self.temp_dir.name, "base.db")
        setup_database(base_db)
        before = update._get_logical_schema(base_db)

        initialize_database(base_db)
        after = update._get_logical_schema(base_db)
        self.assertNotEqual(before, after)

        comp_cols_before = {col[0] for col in before["competition"]}
        comp_cols_after = {col[0] for col in after["competition"]}
        self.assertNotIn("is_archived", comp_cols_before)
        self.assertIn("is_archived", comp_cols_after)

        first_backup = update._get_unique_backup_path(
            self.temp_dir.name, "v1.3.1"
        )
        with open(first_backup, "wb") as handle:
            handle.write(b"backup")
        second_backup = update._get_unique_backup_path(
            self.temp_dir.name, "v1.3.1"
        )
        self.assertNotEqual(first_backup, second_backup)
        self.assertTrue(second_backup.endswith("skate_contest_v1.3.1_1.db"))


if __name__ == "__main__":
    unittest.main()
