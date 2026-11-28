"""Repository functions for SQLite persistence."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any

from app.db.database import db_session


def utc_now_iso() -> str:
    """Return an ISO-8601 UTC timestamp string."""
    return datetime.now(timezone.utc).isoformat()


def _row_to_dataset_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Deserialize a datasets table row into a domain dictionary."""
    data = dict(row)
    data["is_telco_schema"] = bool(data["is_telco_schema"])
    data["is_active"] = bool(data["is_active"])
    data["missing_telco_columns"] = json.loads(data.pop("missing_telco_columns_json", "[]"))
    data["extra_columns"] = json.loads(data.pop("extra_columns_json", "[]"))
    data["columns_metadata"] = json.loads(data.pop("columns_metadata_json", "[]"))
    return data


class DatasetRepository:
    """Data-access layer for dataset metadata and analysis history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_dataset(
        self,
        *,
        name: str,
        filename: str,
        source_type: str,
        stage: str,
        file_path: str,
        file_size_bytes: int,
        sha256: str,
        row_count: int,
        column_count: int,
        is_telco_schema: bool,
        missing_telco_columns: list[str],
        extra_columns: list[str],
        columns_metadata: list[dict[str, Any]],
        parent_dataset_id: int | None = None,
        data_quality_score: float | None = None,
        activate: bool = False,
    ) -> dict[str, Any]:
        """Insert a new dataset record and optionally mark it active."""
        created_at = utc_now_iso()
        with db_session(self.db_path) as conn:
            if activate:
                conn.execute("UPDATE datasets SET is_active = 0;")
            cursor = conn.execute(
                """
                INSERT INTO datasets (
                    name, filename, source_type, stage, parent_dataset_id,
                    file_path, file_size_bytes, sha256, row_count, column_count,
                    is_telco_schema, missing_telco_columns_json, extra_columns_json,
                    columns_metadata_json, data_quality_score, is_active, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    name,
                    filename,
                    source_type,
                    stage,
                    parent_dataset_id,
                    file_path,
                    file_size_bytes,
                    sha256,
                    row_count,
                    column_count,
                    int(is_telco_schema),
                    json.dumps(missing_telco_columns),
                    json.dumps(extra_columns),
                    json.dumps(columns_metadata),
                    data_quality_score,
                    int(activate),
                    created_at,
                ),
            )
            dataset_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
            return _row_to_dataset_dict(row)

    def get_by_id(self, dataset_id: int) -> dict[str, Any] | None:
        """Fetch a dataset record by ID."""
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
            return _row_to_dataset_dict(row) if row else None

    def get_by_sha256_and_source(self, sha256: str, source_type: str, stage: str) -> dict[str, Any] | None:
        """Find an existing dataset with matching checksum, source type, and stage."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM datasets
                WHERE sha256 = ? AND source_type = ? AND stage = ?
                ORDER BY id DESC LIMIT 1;
                """,
                (sha256, source_type, stage),
            ).fetchone()
            return _row_to_dataset_dict(row) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        """List all registered datasets ordered by active status then newest first."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM datasets ORDER BY is_active DESC, id DESC;"
            ).fetchall()
            return [_row_to_dataset_dict(row) for row in rows]

    def get_active(self) -> dict[str, Any] | None:
        """Return the currently active dataset, if any."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM datasets WHERE is_active = 1 ORDER BY id DESC LIMIT 1;"
            ).fetchone()
            return _row_to_dataset_dict(row) if row else None

    def set_active(self, dataset_id: int) -> dict[str, Any] | None:
        """Mark the specified dataset as active and deactivate others."""
        with db_session(self.db_path) as conn:
            existing = conn.execute("SELECT * FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
            if existing is None:
                return None
            conn.execute("UPDATE datasets SET is_active = 0;")
            conn.execute("UPDATE datasets SET is_active = 1 WHERE id = ?;", (dataset_id,))
            updated = conn.execute("SELECT * FROM datasets WHERE id = ?;", (dataset_id,)).fetchone()
            return _row_to_dataset_dict(updated)

    def get_default_raw(self) -> dict[str, Any] | None:
        """Return the registered default_raw dataset if present."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM datasets WHERE source_type = 'default_raw' ORDER BY id DESC LIMIT 1;"
            ).fetchone()
            return _row_to_dataset_dict(row) if row else None

    def get_latest_cleaned(self, parent_dataset_id: int | None = None) -> dict[str, Any] | None:
        """Return the most recently created cleaned dataset (optionally for a parent ID)."""
        with db_session(self.db_path) as conn:
            if parent_dataset_id is not None:
                row = conn.execute(
                    """
                    SELECT * FROM datasets
                    WHERE stage = 'cleaned' AND parent_dataset_id = ?
                    ORDER BY id DESC LIMIT 1;
                    """,
                    (parent_dataset_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM datasets WHERE stage = 'cleaned' ORDER BY id DESC LIMIT 1;"
                ).fetchone()
            return _row_to_dataset_dict(row) if row else None

    def count_datasets(self) -> int:
        """Return total number of registered datasets."""
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM datasets;").fetchone()
            return int(row["cnt"])

    def list_table_names(self) -> list[str]:
        """Return existing SQLite table names (used for diagnostics and tests)."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name;"
            ).fetchall()
            return [str(row["name"]) for row in rows]

    def update_quality_score(self, dataset_id: int, score: float) -> None:
        """Persist the latest validation quality score on the dataset metadata row."""
        with db_session(self.db_path) as conn:
            conn.execute(
                "UPDATE datasets SET data_quality_score = ? WHERE id = ?;",
                (float(score), dataset_id),
            )


class ValidationRepository:
    """Data-access layer for validation runs and quality history."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_run(
        self,
        *,
        dataset_id: int,
        data_quality_score: float,
        total_issues: int,
        critical_count: int,
        high_count: int,
        medium_count: int,
        low_count: int,
        summary: dict[str, Any],
        issues: list[dict[str, Any]],
        column_profiles: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Insert a validation run record and return the deserialized row."""
        created_at = utc_now_iso()
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO validation_runs (
                    dataset_id, data_quality_score, total_issues,
                    critical_count, high_count, medium_count, low_count,
                    summary_json, issues_json, column_profiles_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dataset_id,
                    float(data_quality_score),
                    int(total_issues),
                    int(critical_count),
                    int(high_count),
                    int(medium_count),
                    int(low_count),
                    json.dumps(summary),
                    json.dumps(issues),
                    json.dumps(column_profiles),
                    created_at,
                ),
            )
            run_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM validation_runs WHERE id = ?;", (run_id,)).fetchone()
            return self._row_to_dict(row)

    def get_by_id(self, run_id: int) -> dict[str, Any] | None:
        """Fetch a validation run by ID."""
        with db_session(self.db_path) as conn:
            row = conn.execute("SELECT * FROM validation_runs WHERE id = ?;", (run_id,)).fetchone()
            return self._row_to_dict(row) if row else None

    def get_latest_for_dataset(self, dataset_id: int) -> dict[str, Any] | None:
        """Fetch the most recent validation run for a given dataset."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM validation_runs WHERE dataset_id = ? ORDER BY id DESC LIMIT 1;",
                (dataset_id,),
            ).fetchone()
            return self._row_to_dict(row) if row else None

    def list_runs(self, dataset_id: int | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """List recent validation runs optionally filtered by dataset_id."""
        with db_session(self.db_path) as conn:
            if dataset_id is not None:
                rows = conn.execute(
                    """
                    SELECT v.id AS run_id, v.dataset_id, d.name AS dataset_name,
                           v.data_quality_score, v.total_issues,
                           v.critical_count, v.high_count, v.medium_count, v.low_count, v.created_at
                    FROM validation_runs v
                    LEFT JOIN datasets d ON d.id = v.dataset_id
                    WHERE v.dataset_id = ?
                    ORDER BY v.id DESC LIMIT ?;
                    """,
                    (dataset_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT v.id AS run_id, v.dataset_id, d.name AS dataset_name,
                           v.data_quality_score, v.total_issues,
                           v.critical_count, v.high_count, v.medium_count, v.low_count, v.created_at
                    FROM validation_runs v
                    LEFT JOIN datasets d ON d.id = v.dataset_id
                    ORDER BY v.id DESC LIMIT ?;
                    """,
                    (limit,),
                ).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["summary"] = json.loads(data.pop("summary_json", "{}"))
        data["issues"] = json.loads(data.pop("issues_json", "[]"))
        data["column_profiles"] = json.loads(data.pop("column_profiles_json", "[]"))
        return data


class CleaningRepository:
    """Data-access layer for non-destructive cleaning runs."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_run(
        self,
        *,
        source_dataset_id: int,
        cleaned_dataset_id: int | None,
        options: dict[str, Any],
        before_summary: dict[str, Any],
        after_summary: dict[str, Any],
        actions_taken: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Insert a cleaning audit record and return the deserialized row."""
        created_at = utc_now_iso()
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO cleaning_runs (
                    source_dataset_id, cleaned_dataset_id, options_json,
                    before_summary_json, after_summary_json, actions_taken_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_dataset_id,
                    cleaned_dataset_id,
                    json.dumps(options),
                    json.dumps(before_summary),
                    json.dumps(after_summary),
                    json.dumps(actions_taken),
                    created_at,
                ),
            )
            run_id = cursor.lastrowid
            return self.get_by_id_conn(conn, run_id)

    def get_by_id(self, run_id: int) -> dict[str, Any] | None:
        """Fetch a single cleaning run with source/cleaned dataset names."""
        with db_session(self.db_path) as conn:
            return self.get_by_id_conn(conn, run_id)

    def get_by_id_conn(self, conn: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
        row = conn.execute(
            """
            SELECT c.*, sd.name AS source_dataset_name, cd.name AS cleaned_dataset_name
            FROM cleaning_runs c
            LEFT JOIN datasets sd ON sd.id = c.source_dataset_id
            LEFT JOIN datasets cd ON cd.id = c.cleaned_dataset_id
            WHERE c.id = ?;
            """,
            (run_id,),
        ).fetchone()
        return self._row_to_dict(row) if row else None

    def list_runs(self, dataset_id: int | None = None, limit: int = 20) -> list[dict[str, Any]]:
        """List recent cleaning runs optionally filtered by source or cleaned dataset ID."""
        with db_session(self.db_path) as conn:
            if dataset_id is not None:
                rows = conn.execute(
                    """
                    SELECT c.*, sd.name AS source_dataset_name, cd.name AS cleaned_dataset_name
                    FROM cleaning_runs c
                    LEFT JOIN datasets sd ON sd.id = c.source_dataset_id
                    LEFT JOIN datasets cd ON cd.id = c.cleaned_dataset_id
                    WHERE c.source_dataset_id = ? OR c.cleaned_dataset_id = ?
                    ORDER BY c.id DESC LIMIT ?;
                    """,
                    (dataset_id, dataset_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT c.*, sd.name AS source_dataset_name, cd.name AS cleaned_dataset_name
                    FROM cleaning_runs c
                    LEFT JOIN datasets sd ON sd.id = c.source_dataset_id
                    LEFT JOIN datasets cd ON cd.id = c.cleaned_dataset_id
                    ORDER BY c.id DESC LIMIT ?;
                    """,
                    (limit,),
                ).fetchall()
            return [self._row_to_dict(row) for row in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["options"] = json.loads(data.pop("options_json", "{}"))
        data["before_summary"] = json.loads(data.pop("before_summary_json", "{}"))
        data["after_summary"] = json.loads(data.pop("after_summary_json", "{}"))
        data["actions_taken"] = json.loads(data.pop("actions_taken_json", "[]"))
        return data


class ModelRepository:
    """Data-access layer for persisted ML training runs and active model tracking."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_run(
        self,
        *,
        training_batch_id: str,
        dataset_id: int,
        algorithm: str,
        display_name: str,
        target_column: str,
        test_size: float,
        selection_score: float,
        metrics: dict[str, Any],
        confusion_matrix: dict[str, Any],
        feature_importance: list[dict[str, Any]],
        details: dict[str, Any],
        model_artifact_path: str,
        is_best_in_batch: bool,
        activate: bool,
    ) -> dict[str, Any]:
        """Insert a model training run and optionally set it as active."""
        created_at = utc_now_iso()
        with db_session(self.db_path) as conn:
            if activate:
                conn.execute("UPDATE model_runs SET is_active = 0;")
            cursor = conn.execute(
                """
                INSERT INTO model_runs (
                    training_batch_id, dataset_id, algorithm, display_name,
                    target_column, test_size, selection_score,
                    metrics_json, confusion_matrix_json, feature_importance_json,
                    details_json, model_artifact_path, is_best_in_batch, is_active, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    training_batch_id,
                    dataset_id,
                    algorithm,
                    display_name,
                    target_column,
                    float(test_size),
                    float(selection_score),
                    json.dumps(metrics),
                    json.dumps(confusion_matrix),
                    json.dumps(feature_importance),
                    json.dumps(details),
                    model_artifact_path,
                    int(is_best_in_batch),
                    int(activate),
                    created_at,
                ),
            )
            run_id = cursor.lastrowid
            return self._get_by_id_conn(conn, run_id)

    def get_by_id(self, run_id: int) -> dict[str, Any] | None:
        """Fetch a model run by ID."""
        with db_session(self.db_path) as conn:
            return self._get_by_id_conn(conn, run_id)

    def get_active(self) -> dict[str, Any] | None:
        """Return the currently active trained model run, if any."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT m.*, d.name AS dataset_name
                FROM model_runs m
                LEFT JOIN datasets d ON d.id = m.dataset_id
                WHERE m.is_active = 1
                ORDER BY m.id DESC LIMIT 1;
                """
            ).fetchone()
            return self._row_to_dict(row) if row else None

    def set_active(self, run_id: int) -> dict[str, Any] | None:
        """Activate a specific trained model run."""
        with db_session(self.db_path) as conn:
            existing = conn.execute("SELECT id FROM model_runs WHERE id = ?;", (run_id,)).fetchone()
            if existing is None:
                return None
            conn.execute("UPDATE model_runs SET is_active = 0;")
            conn.execute("UPDATE model_runs SET is_active = 1 WHERE id = ?;", (run_id,))
            return self._get_by_id_conn(conn, run_id)

    def list_runs(self, dataset_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """List model training runs ordered newest first."""
        with db_session(self.db_path) as conn:
            if dataset_id is not None:
                rows = conn.execute(
                    """
                    SELECT m.*, d.name AS dataset_name
                    FROM model_runs m
                    LEFT JOIN datasets d ON d.id = m.dataset_id
                    WHERE m.dataset_id = ?
                    ORDER BY m.id DESC LIMIT ?;
                    """,
                    (dataset_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT m.*, d.name AS dataset_name
                    FROM model_runs m
                    LEFT JOIN datasets d ON d.id = m.dataset_id
                    ORDER BY m.id DESC LIMIT ?;
                    """,
                    (limit,),
                ).fetchall()
            return [self._row_to_dict(row) for row in rows]

    def list_by_batch(self, training_batch_id: str) -> list[dict[str, Any]]:
        """Return all models trained within a single comparison batch."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT m.*, d.name AS dataset_name
                FROM model_runs m
                LEFT JOIN datasets d ON d.id = m.dataset_id
                WHERE m.training_batch_id = ?
                ORDER BY m.selection_score DESC, m.id ASC;
                """,
                (training_batch_id,),
            ).fetchall()
            return [self._row_to_dict(row) for row in rows]

    def _get_by_id_conn(self, conn: sqlite3.Connection, run_id: int) -> dict[str, Any] | None:
        row = conn.execute(
            """
            SELECT m.*, d.name AS dataset_name
            FROM model_runs m
            LEFT JOIN datasets d ON d.id = m.dataset_id
            WHERE m.id = ?;
            """,
            (run_id,),
        ).fetchone()
        return self._row_to_dict(row) if row else None

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        data = dict(row)
        data["is_best_in_batch"] = bool(data.get("is_best_in_batch", 0))
        data["is_active"] = bool(data.get("is_active", 0))
        data["metrics"] = json.loads(data.pop("metrics_json", "{}"))
        data["confusion_matrix"] = json.loads(data.pop("confusion_matrix_json", "{}"))
        data["feature_importance"] = json.loads(data.pop("feature_importance_json", "[]"))
        data["details"] = json.loads(data.pop("details_json", "{}"))
        return data


class ReportRepository:
    """Data-access layer for generated PDF and Excel report artifacts."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def create_report(
        self,
        *,
        dataset_id: int,
        model_run_id: int | None,
        report_type: str,
        title: str,
        file_path: str,
        file_size_bytes: int,
    ) -> dict[str, Any]:
        """Insert a generated report record and return it with dataset name."""
        created_at = utc_now_iso()
        with db_session(self.db_path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO reports (
                    dataset_id, model_run_id, report_type, title, file_path, file_size_bytes, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dataset_id,
                    model_run_id,
                    report_type,
                    title,
                    file_path,
                    int(file_size_bytes),
                    created_at,
                ),
            )
            report_id = cursor.lastrowid
            return self._get_by_id_conn(conn, report_id)

    def get_by_id(self, report_id: int) -> dict[str, Any] | None:
        """Fetch a single report record by ID."""
        with db_session(self.db_path) as conn:
            return self._get_by_id_conn(conn, report_id)

    def list_reports(self, dataset_id: int | None = None, limit: int = 30) -> list[dict[str, Any]]:
        """List generated reports ordered newest first."""
        with db_session(self.db_path) as conn:
            if dataset_id is not None:
                rows = conn.execute(
                    """
                    SELECT r.*, d.name AS dataset_name
                    FROM reports r
                    LEFT JOIN datasets d ON d.id = r.dataset_id
                    WHERE r.dataset_id = ?
                    ORDER BY r.id DESC LIMIT ?;
                    """,
                    (dataset_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT r.*, d.name AS dataset_name
                    FROM reports r
                    LEFT JOIN datasets d ON d.id = r.dataset_id
                    ORDER BY r.id DESC LIMIT ?;
                    """,
                    (limit,),
                ).fetchall()
            return [dict(row) for row in rows]

    @staticmethod
    def _get_by_id_conn(conn: sqlite3.Connection, report_id: int) -> dict[str, Any] | None:
        row = conn.execute(
            """
            SELECT r.*, d.name AS dataset_name
            FROM reports r
            LEFT JOIN datasets d ON d.id = r.dataset_id
            WHERE r.id = ?;
            """,
            (report_id,),
        ).fetchone()
        return dict(row) if row else None
