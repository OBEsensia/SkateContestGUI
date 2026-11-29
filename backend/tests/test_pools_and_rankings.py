import os
import tempfile
import unittest
from typing import Dict

from competition_manager import (
    CompetitorRegistration,
    PoolCreateData,
    assign_competitor_to_pool,
    auto_generate_qualifications,
    create_competition,
    create_pool,
    generate_next_phase,
    get_global_ranking,
    get_individual_scores,
    get_phase_ranking,
    get_pools_with_competitors,
    register_competitor_manually,
    unassign_competitor_from_phase,
    update_run_scores,
)
from db_manager import get_connection, setup_database


class TestPoolsAndRankings(unittest.TestCase):
    """Unit tests for pools, heat generation, rankings, and score editing."""

    def setUp(self) -> None:
        """Create an isolated temporary database and competition."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.temp_dir.name, "pools_test.db")
        setup_database(self.db_path)
        self.conn = get_connection(self.db_path)
        self.comp_id = create_competition(
            self.conn, "Pools & Rankings Test", "2026-11-29"
        )

    def tearDown(self) -> None:
        """Close SQLite connection before cleaning up temporary files."""
        self.conn.close()
        self.temp_dir.cleanup()

    def _get_category_id(self, name: str) -> int:
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT id FROM category WHERE competition_id = ? AND name = ?",
            (self.comp_id, name),
        )
        return cursor.fetchone()[0]

    def _record_run(
        self,
        competitor_id: int,
        phase: str,
        run_number: int,
        final_score: float,
        judge_scores: Dict[int, float] = None,
    ) -> None:
        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO run (competitor_id, phase, run_number, final_score)
            VALUES (?, ?, ?, ?)
            """,
            (competitor_id, phase, run_number, final_score),
        )
        run_id = cursor.lastrowid
        if judge_scores:
            for judge_id, score_val in judge_scores.items():
                cursor.execute(
                    """
                    INSERT INTO score (run_id, judge_id, score_value)
                    VALUES (?, ?, ?)
                    """,
                    (run_id, judge_id, score_val),
                )
        self.conn.commit()

    def test_register_and_create_pool_duplicate_errors(self) -> None:
        """Reject duplicate skater registrations and duplicate pool names."""
        reg = CompetitorRegistration(
            self.comp_id, "Tony", "Hawk", "Open Boy", "USA"
        )
        register_competitor_manually(self.conn, reg)
        with self.assertRaises(ValueError):
            register_competitor_manually(self.conn, reg)

        cat_id = self._get_category_id("Open Boy")
        pool_data = PoolCreateData(
            self.comp_id, cat_id, "Qualifications", "Heat 1"
        )
        create_pool(self.conn, pool_data)
        with self.assertRaises(ValueError):
            create_pool(self.conn, pool_data)

    def test_assign_reassign_and_unassign_competitor(self) -> None:
        """Move skaters across pools cleanly without duplicate rows."""
        skater_id = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                self.comp_id, "Leo", "Poli", "U12 Boy", "ITA"
            ),
        )
        cat_id = self._get_category_id("U12 Boy")
        pool1_id = create_pool(
            self.conn,
            PoolCreateData(self.comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        pool2_id = create_pool(
            self.conn,
            PoolCreateData(self.comp_id, cat_id, "Qualifications", "Heat 2"),
        )

        assign_competitor_to_pool(self.conn, pool1_id, skater_id, 1)
        assign_competitor_to_pool(self.conn, pool2_id, skater_id, 1)

        pools = get_pools_with_competitors(
            self.conn, self.comp_id, cat_id, "Qualifications"
        )
        self.assertEqual(len(pools[0]["competitors"]), 0)
        self.assertEqual(len(pools[1]["competitors"]), 1)
        self.assertEqual(pools[1]["competitors"][0]["competitor_id"], skater_id)

        unassign_competitor_from_phase(self.conn, skater_id, "Qualifications")
        pools_after = get_pools_with_competitors(
            self.conn, self.comp_id, cat_id, "Qualifications"
        )
        self.assertEqual(len(pools_after[1]["competitors"]), 0)

    def test_auto_generate_qualifications_sizing_and_category_isolation(
        self,
    ) -> None:
        """Generate balanced heats per category and purge prior heats."""
        empty_cat_cursor = self.conn.cursor()
        empty_cat_cursor.execute(
            "INSERT INTO category (competition_id, name) VALUES (?, ?)",
            (self.comp_id, "Empty Cat"),
        )
        empty_cat_id = empty_cat_cursor.lastrowid
        self.conn.commit()
        self.assertEqual(
            auto_generate_qualifications(self.conn, self.comp_id, empty_cat_id),
            0,
        )

        # Register 4 girls -> should create 1 heat
        for i in range(4):
            register_competitor_manually(
                self.conn,
                CompetitorRegistration(
                    self.comp_id,
                    f"Girl{i}",
                    "Skater",
                    "Open U18 years old - Girls",
                    "FRA",
                ),
            )
        # Register 10 boys -> should create 3 heats of sizes [4, 3, 3]
        for i in range(10):
            register_competitor_manually(
                self.conn,
                CompetitorRegistration(
                    self.comp_id,
                    f"Boy{i}",
                    "Skater",
                    "Open U18 years old - Boys",
                    "FRA",
                ),
            )

        girls_id = self._get_category_id("Open U18 years old - Girls")
        boys_id = self._get_category_id("Open U18 years old - Boys")

        self.assertEqual(
            auto_generate_qualifications(self.conn, self.comp_id, girls_id), 1
        )
        self.assertEqual(
            auto_generate_qualifications(self.conn, self.comp_id, boys_id), 3
        )

        boys_pools = get_pools_with_competitors(
            self.conn, self.comp_id, boys_id, "Qualifications"
        )
        self.assertEqual([len(p["competitors"]) for p in boys_pools], [4, 3, 3])

        girls_pools = get_pools_with_competitors(
            self.conn, self.comp_id, girls_id, "Qualifications"
        )
        self.assertEqual([len(p["competitors"]) for p in girls_pools], [4])

        # Re-running purges previous pools and runs cleanly
        first_boy_id = boys_pools[0]["competitors"][0]["competitor_id"]
        self._record_run(first_boy_id, "Qualifications", 1, 77.0)
        self.assertEqual(
            auto_generate_qualifications(self.conn, self.comp_id, boys_id), 3
        )
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM run WHERE competitor_id = ?",
            (first_boy_id,),
        )
        self.assertEqual(cursor.fetchone()[0], 0)

    def test_get_pools_with_competitors_includes_run_score(self) -> None:
        """Return current_run_score only when run_number is specified."""
        s1 = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                self.comp_id, "Skater", "One", "U15 Boy", "FRA"
            ),
        )
        cat_id = self._get_category_id("U15 Boy")
        pool_id = create_pool(
            self.conn,
            PoolCreateData(self.comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        assign_competitor_to_pool(self.conn, pool_id, s1, 1)
        self._record_run(s1, "Qualifications", 1, 84.2)

        without_run = get_pools_with_competitors(
            self.conn, self.comp_id, cat_id, "Qualifications"
        )
        self.assertIsNone(
            without_run[0]["competitors"][0]["current_run_score"]
        )

        with_run = get_pools_with_competitors(
            self.conn, self.comp_id, cat_id, "Qualifications", run_number=1
        )
        self.assertEqual(
            with_run[0]["competitors"][0]["current_run_score"], 84.2
        )

    def test_phase_ranking_next_phase_and_global_ranking(self) -> None:
        """Validate ranking order, DNS handling, reverse cut, global rank."""
        ids = []
        for idx in range(1, 6):
            ids.append(
                register_competitor_manually(
                    self.conn,
                    CompetitorRegistration(
                        self.comp_id,
                        f"Skater{idx}",
                        "Test",
                        "Open Boy",
                        "FRA",
                    ),
                )
            )
        cat_id = self._get_category_id("Open Boy")
        auto_generate_qualifications(self.conn, self.comp_id, cat_id)

        # s1: 90.0, s2: 80.0, s3: 70.0, s4: DNS (-1.0), s5: unscored (0.0)
        self._record_run(ids[0], "Qualifications", 1, 85.0)
        self._record_run(ids[0], "Qualifications", 2, 90.0)
        self._record_run(ids[1], "Qualifications", 1, 80.0)
        self._record_run(ids[2], "Qualifications", 1, 70.0)
        self._record_run(ids[3], "Qualifications", 1, -1.0)

        ranking = get_phase_ranking(
            self.conn, self.comp_id, cat_id, "Qualifications"
        )
        self.assertEqual(
            [(r["competitor_id"], r["rank"]) for r in ranking],
            [
                (ids[0], 1),
                (ids[1], 2),
                (ids[2], 3),
                (ids[4], 4),
                (ids[3], "-"),
            ],
        )

        # Generate Final with top_n=4: excludes DNS and unscored -> 3 skaters
        # Reversed order -> s3 (3rd), s2 (2nd), s1 (1st)
        pool_ids = generate_next_phase(
            self.conn,
            self.comp_id,
            cat_id,
            current_phase="Qualifications",
            next_phase="Final",
            top_n=4,
            pools_count=2,
        )
        self.assertEqual(len(pool_ids), 2)
        final_pools = get_pools_with_competitors(
            self.conn, self.comp_id, cat_id, "Final"
        )
        order_in_final = [
            c["competitor_id"]
            for p in final_pools
            for c in p["competitors"]
        ]
        self.assertEqual(order_in_final, [ids[2], ids[1], ids[0]])

        # Record Final scores where s3 wins Final over s1
        self._record_run(ids[2], "Final", 1, 95.0)
        self._record_run(ids[0], "Final", 1, 88.0)
        self._record_run(ids[1], "Final", 1, -1.0)

        global_rank = get_global_ranking(self.conn, self.comp_id, cat_id)
        self.assertEqual(
            [
                (r["competitor_id"], r["highest_phase"], r["rank"])
                for r in global_rank
            ],
            [
                (ids[2], "Final", 1),
                (ids[0], "Final", 2),
                (ids[1], "Final", "-"),
                (ids[4], "Qualifications", 3),
                (ids[3], "Qualifications", "-"),
            ],
        )

    def test_get_and_update_individual_scores(self) -> None:
        """Update judge scores and recompute run.final_score average."""
        skater_id = register_competitor_manually(
            self.conn,
            CompetitorRegistration(
                self.comp_id, "Edit", "Tester", "Open Boy", "FRA"
            ),
        )
        cat_id = self._get_category_id("Open Boy")
        pool_id = create_pool(
            self.conn,
            PoolCreateData(self.comp_id, cat_id, "Qualifications", "Heat 1"),
        )
        assign_competitor_to_pool(self.conn, pool_id, skater_id, 1)
        self._record_run(
            skater_id,
            "Qualifications",
            1,
            80.0,
            judge_scores={1: 78.0, 2: 80.0, 3: 82.0},
        )

        scores = get_individual_scores(
            self.conn, skater_id, "Qualifications", 1
        )
        self.assertEqual(scores, {1: 78.0, 2: 80.0, 3: 82.0})

        new_avg = update_run_scores(
            self.conn,
            skater_id,
            "Qualifications",
            1,
            {1: 90.0, 2: 85.0, 3: 95.0},
        )
        self.assertEqual(new_avg, 90.0)
        updated = get_individual_scores(
            self.conn, skater_id, "Qualifications", 1
        )
        self.assertEqual(updated, {1: 90.0, 2: 85.0, 3: 95.0})

        with self.assertRaises(ValueError):
            update_run_scores(
                self.conn, skater_id, "Final", 1, {1: 50.0, 2: 50.0, 3: 50.0}
            )


if __name__ == "__main__":
    unittest.main()
