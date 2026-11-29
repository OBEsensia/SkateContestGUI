from contextlib import closing
import logging
import os
import sqlite3
from typing import List

import openpyxl

from competition_manager import (
    CompetitorRegistration,
    ExcelImportResult,
    PoolCreateData,
    assign_competitor_to_pool,
    auto_generate_qualifications,
    create_competition,
    create_pool,
    export_ranking_pdf,
    export_startlist_pdf,
    import_competitors_from_excel,
    register_competitor_manually,
)
from db_manager import get_connection, setup_database
from score_calculator import ROUNDING_PRECISION, process_run

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TEST_DB: str = "test_contest.db"
TEST_HELLOASSO_XLSX: str = "test_helloasso_import.xlsx"
TEST_LEGACY_XLSX: str = "test_legacy_import.xlsx"
TEST_STARTLIST_PDF: str = "test_startlist_unicode.pdf"
TEST_RANKING_PDF: str = "test_ranking_unicode.pdf"


def _cleanup_files(paths: List[str]) -> None:
    """Remove temporary test artifacts if they exist."""
    for path in paths:
        if os.path.exists(path):
            os.remove(path)


def _test_helloasso_excel_import(connection: sqlite3.Connection) -> None:
    """Verify 2-column HelloAsso Excel import, filtering, and sanitization."""
    logger.info("--- 7. Testing HelloAsso 2-Column Excel Import ---")
    comp_id = create_competition(
        connection,
        competition_name="Teenage Rampage Test",
        date_str="2026-11-29",
    )

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(
        [
            "Statut de la commande",
            "Nom payeur",
            "Prénom payeur",
            "Nom participant",
            "Prénom participant",
            "Genre / Gender",
            "Catégorie / Category : 1 par/per person",
            "Nationalité / Nationality",
        ]
    )
    ws.append(
        [
            "Validé",
            "Haerbos",
            "Parent",
            "Haerbos",
            "Rafi",
            "Garçons / Boys",
            "Open U18 years old",
            "Belgium \U0001f1e7\U0001f1ea",
        ]
    )
    ws.append(
        [
            "Validé",
            "Lukes",
            "Karel",
            "Lukeš",
            "Karel",
            "Garçons / Boys",
            "Open U18 years old",
            "Czechia",
        ]
    )
    ws.append(
        [
            "Validé",
            "van de Straat",
            "Maya",
            "van de Straat",
            "Maya",
            "Filles / Girls",
            "Open U18 years old",
            "Netherlands",
        ]
    )
    ws.append(
        [
            "Validé",
            "Dabrowski",
            "Remigiusz",
            "Dąbrowska",
            "Blanka",
            "Filles / Girls",
            "U15 years old",
            "Polska",
        ]
    )
    ws.append(
        [
            "Validé",
            "Tap",
            "Adriana",
            "Adriaans Tap",
            "Adam",
            "Garçons / Boys",
            "U15 years old",
            "Curaçao",
        ]
    )
    ws.append(
        [
            "Validé",
            "Voelker",
            "Katharina",
            "Völker",
            "Richard",
            "Garçons / Boys",
            "U12 years old",
            "Germany",
        ]
    )
    ws.append(
        [
            "Validé",
            "Simao",
            "Mariana",
            "Simão",
            "Mariana",
            "Filles / Girls",
            "Open U18 years old",
            "Portugaise",
        ]
    )
    # Cancelled entry must be skipped
    ws.append(
        [
            "Annulé",
            "Sobková",
            "Ella",
            "Sobková",
            "Ella",
            "Filles / Girls",
            "U15 years old",
            "Czech Republic",
        ]
    )
    # Duplicate entry must be counted as skipped_duplicates
    ws.append(
        [
            "Validé",
            "Haerbos",
            "Parent",
            "Haerbos",
            "Rafi",
            "Garçons / Boys",
            "Open U18 years old",
            "Belgium \U0001f1e7\U0001f1ea",
        ]
    )
    wb.save(TEST_HELLOASSO_XLSX)

    result: ExcelImportResult = import_competitors_from_excel(
        connection, TEST_HELLOASSO_XLSX, comp_id
    )
    assert result.imported_count == 7, f"Expected 7, got {result.imported_count}"
    assert result.skipped_cancelled == 1, (
        f"Expected 1 cancelled, got {result.skipped_cancelled}"
    )
    assert result.skipped_duplicates == 1, (
        f"Expected 1 duplicate, got {result.skipped_duplicates}"
    )
    assert result.categories_detected == 5, (
        f"Expected 5 categories, got {result.categories_detected}"
    )

    cursor = connection.cursor()
    cursor.execute(
        """
        SELECT c.first_name, c.last_name, cat.name, c.nationality
        FROM competitor c
        JOIN category cat ON c.category_id = cat.id
        WHERE c.competition_id = ?
        ORDER BY c.id ASC
        """,
        (comp_id,),
    )
    rows = cursor.fetchall()
    assert rows[0] == (
        "Rafi",
        "Haerbos",
        "Open U18 years old - Boys",
        "BELGIUM",
    ), f"Unexpected first row: {rows[0]}"
    assert rows[2][2] == "Open U18 years old - Girls", (
        f"Unexpected girls category: {rows[2]}"
    )
    assert rows[3][2] == "U15 years old - Girls", (
        f"Unexpected U15 girls category: {rows[3]}"
    )
    assert rows[4][2] == "U15 years old - Boys", (
        f"Unexpected U15 boys category: {rows[4]}"
    )
    assert rows[5][2] == "U12 years old - Boys", (
        f"Unexpected U12 boys category: {rows[5]}"
    )
    assert all(r[0] != "Parent" for r in rows), "Payer name leaked!"
    assert all(r[1] != "Sobková" for r in rows), "Cancelled row imported!"

    # Verify auto-qualifications creates pools separated by Boys / Girls
    cursor.execute(
        "SELECT id FROM category WHERE competition_id = ? AND name = ?",
        (comp_id, "Open U18 years old - Boys"),
    )
    u18_boys_id = cursor.fetchone()[0]
    pools_created = auto_generate_qualifications(
        connection, comp_id, u18_boys_id
    )
    assert pools_created == 1, f"Expected 1 pool, got {pools_created}"
    logger.info("SUCCESS! HelloAsso 2-column import verified.")


def _test_legacy_excel_import(connection: sqlite3.Connection) -> None:
    """Verify backwards compatibility with 1-column category Excel files."""
    logger.info("--- 8. Testing Legacy 1-Column Excel Import ---")
    comp_id = create_competition(
        connection,
        competition_name="Legacy Contest",
        date_str="2026-11-29",
    )
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["First Name", "Last Name", "Category", "Nationality"])
    ws.append(["Leo", "Poli", "U12 Boy", "ITA"])
    wb.save(TEST_LEGACY_XLSX)

    result = import_competitors_from_excel(
        connection, TEST_LEGACY_XLSX, comp_id
    )
    assert result.imported_count == 1
    cursor = connection.cursor()
    cursor.execute(
        "SELECT name FROM category WHERE competition_id = ?", (comp_id,)
    )
    cat_name = cursor.fetchone()[0]
    assert cat_name == "U12 Boy", f"Expected 'U12 Boy', got {cat_name}"
    logger.info("SUCCESS! Legacy 1-column import verified.")


def _test_unicode_pdf_exports(connection: sqlite3.Connection) -> None:
    """Verify Start List & Ranking PDFs succeed with emojis & Unicode chars."""
    logger.info("--- 9. Testing Unicode & Emoji PDF Exports ---")
    comp_id = create_competition(
        connection,
        competition_name="PDF Unicode Test \U0001f6f9",
        date_str="2026-11-29",
    )
    dirty_skater = CompetitorRegistration(
        competition_id=comp_id,
        first_name="Rafi",
        last_name="Haerbos",
        category="Open U18 years old - Boys",
        nationality="BELGIUM \U0001f1e7\U0001f1ea",
    )
    skater1_id = register_competitor_manually(connection, dirty_skater)
    skater2_id = register_competitor_manually(
        connection,
        CompetitorRegistration(
            competition_id=comp_id,
            first_name="Karel",
            last_name="Žáčková-Dąbrowska-Lukeš",
            category="Open U18 years old - Boys",
            nationality="CZE",
        ),
    )

    cursor = connection.cursor()
    cursor.execute(
        "SELECT id FROM category WHERE competition_id = ?", (comp_id,)
    )
    cat_id = cursor.fetchone()[0]

    pool_id = create_pool(
        connection,
        PoolCreateData(
            competition_id=comp_id,
            category_id=cat_id,
            phase="Qualifications",
            name="Heat 1",
        ),
    )
    assign_competitor_to_pool(connection, pool_id, skater1_id, 1)
    assign_competitor_to_pool(connection, pool_id, skater2_id, 2)

    cursor.execute(
        """
        INSERT INTO run (competitor_id, phase, run_number, final_score)
        VALUES (?, 'Qualifications', 1, 88.5)
        """,
        (skater1_id,),
    )
    connection.commit()

    export_startlist_pdf(
        connection,
        comp_id,
        cat_id,
        "Qualifications",
        TEST_STARTLIST_PDF,
        logo_dir="uploads/logos",
    )
    export_ranking_pdf(
        connection,
        comp_id,
        cat_id,
        "Qualifications",
        TEST_RANKING_PDF,
        logo_dir="uploads/logos",
    )

    for pdf_path in (TEST_STARTLIST_PDF, TEST_RANKING_PDF):
        assert os.path.exists(pdf_path), f"Missing PDF: {pdf_path}"
        with open(pdf_path, "rb") as handle:
            header = handle.read(5)
        assert header == b"%PDF-", f"Invalid PDF header in {pdf_path}"

    logger.info("SUCCESS! Unicode & emoji PDF exports verified.")


def run_integration_test() -> None:
    """
    Runs a full integration test on the backend core modules.
    Ensures DB creation, registration with new identity fields,
    math logic on a 0-100 scale, and error handling work together.
    """
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)

    logger.info("--- 1. Testing Database Setup ---")
    setup_database(TEST_DB)

    with closing(get_connection(TEST_DB)) as connection:
        logger.info("--- 2. Testing Competition Creation ---")
        comp_id: int = create_competition(
            connection,
            competition_name="Summer Jam 2026",
            date_str="2026-08-14"
        )

        logger.info("--- 3. Testing Competitor Registration ---")
        skater = CompetitorRegistration(
            competition_id=comp_id,
            first_name="Tony",
            last_name="Hawk",
            category="Open Boy",
            nationality="USA"
        )
        skater_id: int = register_competitor_manually(connection, skater)

        logger.info("--- 4. Testing Score Calculation (5 Judges - Scale 0-100) ---")
        raw_scores_five: List[float] = [85.0, 90.0, 70.0, 88.0, 95.0]
        result_five = process_run(skater_id, run_number=1, scores=raw_scores_five)

        # Dropped: 70.0, 95.0. Kept: 85.0, 88.0, 90.0.
        expected_raw_score_five: float = (85.0 + 88.0 + 90.0) / 3.0
        expected_score_five: float = round(expected_raw_score_five, ROUNDING_PRECISION)

        if result_five.final_score == expected_score_five:
            logger.info(
                f"SUCCESS! 5 Judges final score is correct: "
                f"{result_five.final_score:.{ROUNDING_PRECISION}f}"
            )
        else:
            logger.error(
                f"FAIL! Expected "
                f"{expected_score_five:.{ROUNDING_PRECISION}f}, "
                f"got {result_five.final_score:.{ROUNDING_PRECISION}f}"
            )

        logger.info("--- 5. Testing Score Calculation (3 Judges - No Drop) ---")
        raw_scores_three: List[float] = [85.0, 90.0, 88.0]
        result_three = process_run(skater_id, run_number=2, scores=raw_scores_three)

        expected_raw_score_three: float = (85.0 + 90.0 + 88.0) / 3.0
        expected_score_three: float = round(expected_raw_score_three, ROUNDING_PRECISION)

        if result_three.final_score == expected_score_three:
            logger.info(
                f"SUCCESS! 3 Judges final score is correct: "
                f"{result_three.final_score:.{ROUNDING_PRECISION}f}"
            )
        else:
            logger.error(
                f"FAIL! Expected "
                f"{expected_score_three:.{ROUNDING_PRECISION}f}, "
                f"got {result_three.final_score:.{ROUNDING_PRECISION}f}"
            )

        logger.info("--- 6. Testing Exception Handling (Empty Scores) ---")
        try:
            invalid_scores: List[float] = []
            process_run(skater_id, run_number=3, scores=invalid_scores)
            logger.error("FAIL! Should have raised ValueError for empty scores.")
            raise AssertionError("Should have raised ValueError for empty scores.")
        except ValueError as e:
            logger.info(f"SUCCESS! Caught expected ValueError: {e}")

        _test_helloasso_excel_import(connection)
        _test_legacy_excel_import(connection)
        _test_unicode_pdf_exports(connection)


if __name__ == "__main__":
    try:
        run_integration_test()
    finally:
        _cleanup_files(
            [
                TEST_DB,
                TEST_HELLOASSO_XLSX,
                TEST_LEGACY_XLSX,
                TEST_STARTLIST_PDF,
                TEST_RANKING_PDF,
            ]
        )
