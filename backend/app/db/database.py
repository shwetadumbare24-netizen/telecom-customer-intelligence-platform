"""SQLite database connection management and schema initialization."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS datasets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    filename TEXT NOT NULL,
    source_type TEXT NOT NULL CHECK (source_type IN ('default_raw', 'uploaded', 'cleaned')),
    stage TEXT NOT NULL CHECK (stage IN ('raw', 'cleaned')),
    parent_dataset_id INTEGER REFERENCES datasets(id) ON DELETE SET NULL,
    file_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    column_count INTEGER NOT NULL,
    is_telco_schema INTEGER NOT NULL DEFAULT 0,
    missing_telco_columns_json TEXT NOT NULL DEFAULT '[]',
    extra_columns_json TEXT NOT NULL DEFAULT '[]',
    columns_metadata_json TEXT NOT NULL DEFAULT '[]',
    data_quality_score REAL,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_datasets_active ON datasets(is_active);
CREATE INDEX IF NOT EXISTS idx_datasets_sha_stage ON datasets(sha256, stage);

CREATE TABLE IF NOT EXISTS validation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    data_quality_score REAL NOT NULL,
    total_issues INTEGER NOT NULL,
    critical_count INTEGER NOT NULL DEFAULT 0,
    high_count INTEGER NOT NULL DEFAULT 0,
    medium_count INTEGER NOT NULL DEFAULT 0,
    low_count INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL DEFAULT '{}',
    issues_json TEXT NOT NULL,
    column_profiles_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_validation_dataset ON validation_runs(dataset_id);

CREATE TABLE IF NOT EXISTS cleaning_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    cleaned_dataset_id INTEGER REFERENCES datasets(id) ON DELETE SET NULL,
    options_json TEXT NOT NULL,
    before_summary_json TEXT NOT NULL,
    after_summary_json TEXT NOT NULL,
    actions_taken_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cleaning_source ON cleaning_runs(source_dataset_id);

CREATE TABLE IF NOT EXISTS model_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    training_batch_id TEXT NOT NULL DEFAULT '',
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    algorithm TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    target_column TEXT NOT NULL,
    test_size REAL NOT NULL,
    selection_score REAL NOT NULL DEFAULT 0.0,
    metrics_json TEXT NOT NULL,
    confusion_matrix_json TEXT NOT NULL,
    feature_importance_json TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    model_artifact_path TEXT NOT NULL,
    is_best_in_batch INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_model_dataset ON model_runs(dataset_id);

CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dataset_id INTEGER NOT NULL REFERENCES datasets(id) ON DELETE CASCADE,
    model_run_id INTEGER REFERENCES model_runs(id) ON DELETE SET NULL,
    report_type TEXT NOT NULL CHECK (report_type IN ('pdf', 'excel', 'cleaned_csv', 'cleaned_excel')),
    title TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_reports_dataset ON reports(dataset_id);
"""


def get_connection(db_path: Path) -> sqlite3.Connection:
    """Open a configured SQLite connection with foreign keys and Row factory."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session(db_path: Path) -> Iterator[sqlite3.Connection]:
    """Provide a transactional SQLite connection context manager."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path) -> None:
    """Create database tables and indexes if they do not exist."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)
        # Ensure summary_json column exists on databases initialized in Phase 1
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(validation_runs);").fetchall()
        }
        if "summary_json" not in cols:
            conn.execute(
                "ALTER TABLE validation_runs ADD COLUMN summary_json TEXT NOT NULL DEFAULT '{}';"
            )

        model_cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(model_runs);").fetchall()
        }
        model_migrations = {
            "training_batch_id": "TEXT NOT NULL DEFAULT ''",
            "display_name": "TEXT NOT NULL DEFAULT ''",
            "selection_score": "REAL NOT NULL DEFAULT 0.0",
            "details_json": "TEXT NOT NULL DEFAULT '{}'",
            "is_best_in_batch": "INTEGER NOT NULL DEFAULT 0",
        }
        for col_name, col_def in model_migrations.items():
            if col_name not in model_cols:
                conn.execute(f"ALTER TABLE model_runs ADD COLUMN {col_name} {col_def};")
