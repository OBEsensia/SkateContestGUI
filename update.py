import os
import shutil
import sqlite3
import subprocess
from typing import Any, Dict, List, Tuple


def run_command(command: str, cwd: str = None) -> None:
    """Executes a shell command and prints the output."""
    print(f"\n---> Running: {command}")
    subprocess.run(command, shell=True, check=True, cwd=cwd)


def get_current_git_tag() -> str:
    """Retrieves the most recent Git tag before any updates."""
    try:
        tag = subprocess.check_output("git describe --tags --abbrev=0", shell=True, text=True).strip()
        return tag
    except subprocess.CalledProcessError:
        # Fallback if no tags exist in the repository yet
        return "v0.0.0"


def _get_logical_schema(db_path: str) -> Dict[str, List[Tuple[Any, ...]]]:
    """Read table names and column definitions via PRAGMA table_info."""
    connection = None
    try:
        connection = sqlite3.connect(db_path)
        cursor = connection.cursor()
        cursor.execute(
            "SELECT name FROM sqlite_master "
            "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )
        table_names = [row[0] for row in cursor.fetchall()]
        schema: Dict[str, List[Tuple[Any, ...]]] = {}
        for table_name in table_names:
            cursor.execute(f"PRAGMA table_info({table_name})")
            schema[table_name] = [
                (col[1], col[2], col[3], col[4], col[5])
                for col in cursor.fetchall()
            ]
        return schema
    finally:
        if connection is not None:
            connection.close()


def _get_unique_backup_path(backend_dir: str, old_tag: str) -> str:
    """Return a non-colliding backup path inside backend_dir."""
    base_name = f"skate_contest_{old_tag}.db"
    candidate = os.path.join(backend_dir, base_name)
    if not os.path.exists(candidate):
        return candidate
    suffix = 1
    while True:
        candidate = os.path.join(
            backend_dir, f"skate_contest_{old_tag}_{suffix}.db"
        )
        if not os.path.exists(candidate):
            return candidate
        suffix += 1


def check_and_backup_database(old_tag: str) -> None:
    """Compare logical DB schema and apply additive migrations in-place."""
    backend_dir = "backend"
    db_path = os.path.join(backend_dir, "skate_contest.db")
    temp_db_path = os.path.join(backend_dir, "temp_schema_check.db")

    if not os.path.exists(db_path):
        print("\n---> No existing database found. Fresh start.")
        return

    current_schema = _get_logical_schema(db_path)

    # Generate expected schema using the updated db_manager.py
    inline_temp_script = (
        "import sys; sys.path.append('.'); "
        "from db_manager import initialize_database; "
        f"initialize_database('{os.path.basename(temp_db_path)}')"
    )
    subprocess.run(
        ["python", "-c", inline_temp_script], check=True, cwd=backend_dir
    )

    try:
        expected_schema = _get_logical_schema(temp_db_path)
    finally:
        if os.path.exists(temp_db_path):
            os.remove(temp_db_path)

    if current_schema == expected_schema:
        print("\n---> Database structure is identical. No backup needed.")
        return

    backup_path = _get_unique_backup_path(backend_dir, old_tag)
    print("\n---> [INFO] Database structure changed.")
    print(f"---> Creating safety backup: {os.path.basename(backup_path)}")
    shutil.copy2(db_path, backup_path)

    # Apply additive migrations directly on the existing database
    inline_migrate_script = (
        "import sys; sys.path.append('.'); "
        "from db_manager import initialize_database; "
        "initialize_database('skate_contest.db')"
    )
    subprocess.run(
        ["python", "-c", inline_migrate_script], check=True, cwd=backend_dir
    )

    migrated_schema = _get_logical_schema(db_path)
    if migrated_schema == expected_schema:
        print(
            "---> Database migrated in-place without data loss. "
            f"Safety backup kept at {os.path.basename(backup_path)}."
        )
        return

    print(
        "---> [WARNING] Incompatible schema change detected. "
        f"Resetting database; previous data preserved in "
        f"{os.path.basename(backup_path)}."
    )
    os.remove(db_path)


def main() -> None:
    print("=== SKATE CONTEST UPDATE SCRIPT ===")

    # Step 1: Capture the old tag BEFORE pulling new changes
    old_tag = get_current_git_tag()
    print(f"Current recorded version: {old_tag}")

    # Step 2: Git updates
    try:
        run_command("git fetch")
        run_command("git rebase")
    except subprocess.CalledProcessError:
        print("Git operation failed. Please check your working tree or network.")
        return

    # Step 3: Update and build Frontend
    if os.path.exists("frontend"):
        run_command("npm install", cwd="frontend")
        run_command("npm run build", cwd="frontend")
    else:
        print("Frontend directory not found. Skipping UI build.")

    # Step 4: Install/Update Python Backend dependencies
    if os.path.exists("pyproject.toml"):
        run_command("python -m pip install -e .", cwd=None)
    elif os.path.exists(os.path.join("backend", "pyproject.toml")):
        run_command("python -m pip install -e .", cwd="backend")
    else:
        print("pyproject.toml not found. Skipping pip install.")

    # Step 5: Check Database Schema and Backup if necessary
    if os.path.exists("backend"):
        check_and_backup_database(old_tag)

    print("\n=== UPDATE COMPLETE ===")
    print("You can now safely run the server.")


if __name__ == "__main__":
    main()
