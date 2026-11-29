"""
Configuration centralisée du backend Attack Watcher.
Définit les chemins absolus, les contraintes opérationnelles et les variables d'environnement.
"""

import os
from pathlib import Path
from typing import ClassVar

DEFAULT_GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
DEFAULT_TOKENINFO_TIMEOUT_SECONDS = 5
DEFAULT_STUDENT_SAMPLE_SIZE = 150
DEFAULT_DAILY_SUBMIT_LIMIT = 5
BYTES_PER_MB = 1024 * 1024
DEFAULT_MAX_UPLOAD_MB = 50
DEFAULT_TP_MAX_UPLOAD_MB = 5
EXPECTED_FEATURE_COUNT = 9
EXPECTED_TP_FORMAT = "tp-ai-cyber-3.0"
EXPECTED_SKLEARN_VERSION = "1.6.1"
METRIC_TOLERANCE = 0.0001
METRIC_PRECISION_DIGITS = 4
CONFIDENCE_PRECISION_DIGITS = 2
IMPORTANCE_PRECISION_DIGITS = 6
PERCENTAGE_PRECISION_DIGITS = 1
PERCENT_MULTIPLIER = 100.0
TOP_SUSPICIOUS_LIMIT = 20
HISTOGRAM_BIN_COUNT = 10
SEED_HEX_PREFIX_LENGTH = 8
HEX_BASE = 16
STATS_WINDOW_HOURS = 24
HTTP_STATUS_OK = 200
REQUIRED_OAUTH_SCOPES: frozenset[str] = frozenset(("openid", "email"))
BEARER_PREFIX = "bearer "
ANONYMOUS_ACTOR = "anonymous"
TRAIN_SAMPLE_FILENAME = "echantillon_entrainement_2017.csv"
DEFAULT_MODEL_NAME = "RandomForestClassifier (Pipeline avec SimpleImputer)"
DEFAULT_CLASSES_MAP: dict[str, str] = {"0": "Normal", "1": "DDoS"}


def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return []
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


class Settings:
    PROJECT_NAME: str = "Attack Watcher API"
    PROJECT_VERSION: str = "1.3.0"
    API_PREFIX: str = "/api"

    BACKEND_DIR: Path = Path(__file__).resolve().parent.parent
    ROOT_DIR: Path = BACKEND_DIR.parent
    ARTIFACTS_DIR: Path = (ROOT_DIR / "ml" / "artifacts").resolve()

    MODEL_PATH: Path = (ARTIFACTS_DIR / "model.joblib").resolve()
    FEATURES_PATH: Path = (ARTIFACTS_DIR / "features.json").resolve()

    MAX_UPLOAD_SIZE: int = DEFAULT_MAX_UPLOAD_MB * BYTES_PER_MB
    TP_MAX_UPLOAD_SIZE: int = DEFAULT_TP_MAX_UPLOAD_MB * BYTES_PER_MB

    TP_DAILY_SUBMIT_LIMIT: int = DEFAULT_DAILY_SUBMIT_LIMIT
    TP_STUDENT_SAMPLE_SIZE: int = DEFAULT_STUDENT_SAMPLE_SIZE

    GOOGLE_TOKENINFO_URL: str = os.getenv(
        "GOOGLE_TOKENINFO_URL", DEFAULT_GOOGLE_TOKENINFO_URL
    )
    GOOGLE_TOKENINFO_TIMEOUT_SECONDS: int = DEFAULT_TOKENINFO_TIMEOUT_SECONDS

    SEANCE_CODE: str = os.getenv("SEANCE_CODE", "")
    SEANCE_VALID_UNTIL: str = os.getenv("SEANCE_VALID_UNTIL", "")
    SEANCE_SALT: str = os.getenv("SEANCE_SALT", "")

    ADMIN_TOKEN: str = os.getenv("ADMIN_TOKEN", "")
    TP_LABELS_PATH: str = os.getenv("TP_LABELS_PATH", "")
    TP_LABELS_JSON: str = os.getenv("TP_LABELS_JSON", "")
    TP_TRAIN_REPO: str = os.getenv("TP_TRAIN_REPO", "")
    TP_TRAIN_FILE: str = os.getenv("TP_TRAIN_FILE", "")
    HF_TOKEN: str = os.getenv("HF_TOKEN", "")
    TP_DB_PATH: Path = Path(
        os.getenv("TP_DB_PATH", str((ROOT_DIR / "data" / "tp_tracking.db").resolve()))
    )

    CORS_ORIGINS: ClassVar[list[str]] = _parse_cors_origins()


settings = Settings()
