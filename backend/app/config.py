"""Central application configuration and filesystem paths."""

from dataclasses import dataclass, field
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent

EXPECTED_TELCO_COLUMNS: tuple[str, ...] = (
    "customerID",
    "gender",
    "SeniorCitizen",
    "Partner",
    "Dependents",
    "tenure",
    "PhoneService",
    "MultipleLines",
    "InternetService",
    "OnlineSecurity",
    "OnlineBackup",
    "DeviceProtection",
    "TechSupport",
    "StreamingTV",
    "StreamingMovies",
    "Contract",
    "PaperlessBilling",
    "PaymentMethod",
    "MonthlyCharges",
    "TotalCharges",
    "Churn",
)

DEFAULT_RAW_CANDIDATES: tuple[str, ...] = (
    "WA_Fn-UseC_-Telco-Customer-Churn.csv",
    "telco_customer_churn.csv",
    "Telco-Customer-Churn.csv",
    "telco-customer-churn.csv",
)


@dataclass
class Settings:
    """Runtime settings for filesystem storage, database, and API behavior."""

    app_name: str = "Telecom Customer Intelligence Platform"
    app_version: str = "0.1.0"
    base_dir: Path = BACKEND_ROOT
    data_dir: Path | None = None
    models_dir: Path | None = None
    reports_dir: Path | None = None
    db_path: Path | None = None
    max_upload_size_mb: int = 50
    allowed_extensions: tuple[str, ...] = (".csv", ".xlsx", ".xls")
    cors_origins: list[str] = field(
    default_factory=lambda: [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://telecom-customer-intelligence-platf.vercel.app",
    ]
)

    def __post_init__(self) -> None:
        if self.data_dir is None:
            self.data_dir = self.base_dir / "data"
        if self.models_dir is None:
            self.models_dir = self.base_dir / "models"
        if self.reports_dir is None:
            self.reports_dir = self.base_dir / "reports"
        if self.db_path is None:
            self.db_path = self.data_dir / "app.db"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def cleaned_dir(self) -> Path:
        return self.data_dir / "cleaned"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        for directory in (
            self.data_dir,
            self.raw_dir,
            self.uploads_dir,
            self.cleaned_dir,
            self.models_dir,
            self.reports_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)


def get_default_settings() -> Settings:
    """Return a default Settings instance rooted at the backend directory."""
    return Settings()
