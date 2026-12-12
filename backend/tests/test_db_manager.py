import os
import sqlite3
import tempfile
import unittest

import db_manager


class TestDbManager(unittest.TestCase):
    """Unit tests for SQLite schema setup, constraints, and cascades."""

    def setUp(self) -> None:
        """Create an isolated temporary database for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "unit_test.db")
        db_manager.setup_database(self.db_path)
        self.conn = db_manager.get_connection(self.db_path)

    def tearDown(self) -> None:
        """Close SQLite connection before removing temporary files."""
        self.conn.close()
        self.temp_dir.cleanup()

    def test_db_name_is_anchored_inside_backend(self) -> None:
        """DB_NAME must be an absolute path inside the backend folder."""
        self.assertTrue(os.path.isabs(db_manager.DB_NAME))
        self.assertEqual(
            os.path.dirname(db_manager.DB_NAME), db_manager.BACKEND_DIR
        )
        self.assertEqual(os.path.basename(db_manager.DB_NAME), "skate_contest.db")

    def test_setup_database_creates_all_tables_and_is_idempotent(self) -> None:
        """Create all 7 required tables and tolerate repeated setup calls."""
        db_manager.setup_database(self.db_path)
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name NOT LIKE 'sqlite_%'"
        )
        tables = {row[0] for row in cursor.fetchall()}
        expected_tables = {
            "competition",
            "category",
            "competitor",
            "pool",
            "pool_competitor",
            "run",
            "score",
        }
        self.assertEqual(tables, expected_tables)

    def test_deleting_competition_cascades_to_all_child_tables(self) -> None:
        """Ensure PRAGMA foreign_keys cascades deletes down to scores."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO competition (name, event_date) VALUES (?, ?)",
            ("Cascade Jam", "2026-11-29"),
        )
        comp_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO category (competition_id, name) VALUES (?, ?)",
            (comp_id, "Open U18 years old - Boys"),
        )
        cat_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO competitor "
            "(competition_id, first_name, last_name, category_id, nationality) "
            "VALUES (?, ?, ?, ?, ?)",
            (comp_id, "Tony", "Hawk", cat_id, "USA"),
        )
        skater_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO pool (competition_id, category_id, phase, name) "
            "VALUES (?, ?, ?, ?)",
            (comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        pool_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO pool_competitor (pool_id, competitor_id, start_order) "
            "VALUES (?, ?, ?)",
            (pool_id, skater_id, 1),
        )
        cursor.execute(
            "INSERT INTO run (competitor_id, phase, run_number, final_score) "
            "VALUES (?, ?, ?, ?)",
            (skater_id, "Qualifications", 1, 88.5),
        )
        run_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO score (run_id, judge_id, score_value) "
            "VALUES (?, ?, ?)",
            (run_id, 1, 88.5),
        )
        self.conn.commit()

        cursor.execute("DELETE FROM competition WHERE id = ?", (comp_id,))
        self.conn.commit()

        for table_name in (
            "category",
            "competitor",
            "pool",
            "pool_competitor",
            "run",
            "score",
        ):
            with self.subTest(table=table_name):
                cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                self.assertEqual(cursor.fetchone()[0], 0)

    def test_unique_constraints_enforced(self) -> None:
        """Verify UNIQUE constraints on category, competitor, pool, run, score."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO competition (name, event_date) VALUES (?, ?)",
            ("Unique Jam", "2026-11-29"),
        )
        comp_id = cursor.lastrowid
        cursor.execute(
            "INSERT INTO category (competition_id, name) VALUES (?, ?)",
            (comp_id, "U15 years old - Girls"),
        )
        cat_id = cursor.lastrowid

        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO category (competition_id, name) VALUES (?, ?)",
                (comp_id, "U15 years old - Girls"),
            )

        cursor.execute(
            "INSERT INTO competitor "
            "(competition_id, first_name, last_name, category_id, nationality) "
            "VALUES (?, ?, ?, ?, ?)",
            (comp_id, "Maya", "van de Straat", cat_id, "NLD"),
        )
        skater_id = cursor.lastrowid

        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO competitor "
                "(competition_id, first_name, last_name, category_id, "
                "nationality) VALUES (?, ?, ?, ?, ?)",
                (comp_id, "Maya", "van de Straat", cat_id, "NLD"),
            )

        cursor.execute(
            "INSERT INTO pool (competition_id, category_id, phase, name) "
            "VALUES (?, ?, ?, ?)",
            (comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO pool (competition_id, category_id, phase, name) "
                "VALUES (?, ?, ?, ?)",
                (comp_id, cat_id, "Qualifications", "Heat 1"),
            )

        cursor.execute(
            "INSERT INTO run (competitor_id, phase, run_number, final_score) "
            "VALUES (?, ?, ?, ?)",
            (skater_id, "Qualifications", 1, 80.0),
        )
        run_id = cursor.lastrowid
        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO run "
                "(competitor_id, phase, run_number, final_score) "
                "VALUES (?, ?, ?, ?)",
                (skater_id, "Qualifications", 1, 85.0),
            )

        cursor.execute(
            "INSERT INTO score (run_id, judge_id, score_value) "
            "VALUES (?, ?, ?)",
            (run_id, 1, 80.0),
        )
        with self.assertRaises(sqlite3.IntegrityError):
            cursor.execute(
                "INSERT INTO score (run_id, judge_id, score_value) "
                "VALUES (?, ?, ?)",
                (run_id, 1, 82.0),
            )

    def test_apply_migrations_preserves_existing_rows(self) -> None:
        """Add is_archived column idempotently without losing existing data."""
        cursor = self.conn.cursor()
        cursor.execute(
            "INSERT INTO competition (name, event_date) VALUES (?, ?)",
            ("Legacy Event", "2026-08-17"),
        )
        self.conn.commit()

        db_manager.initialize_database(self.db_path)
        db_manager.apply_migrations(self.db_path)

        cursor.execute("PRAGMA table_info(competition)")
        columns = {row[1] for row in cursor.fetchall()}
        self.assertIn("is_archived", columns)

        cursor.execute("SELECT name, is_archived FROM competition")
        self.assertEqual(cursor.fetchall(), [("Legacy Event", 0)])


if __name__ == "__main__":
    unittest.main()
