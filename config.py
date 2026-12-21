import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-vault-secret-key-change-in-prod-2026")
    STORAGE_MODE = os.getenv("STORAGE_MODE", "local").lower()
    PRIVACY_K_THRESHOLD = int(os.getenv("PRIVACY_K_THRESHOLD", "5"))
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "10")) * 1024 * 1024
    ALLOWED_EXTENSIONS = {"csv"}

    # Directories
    DATASET_DIR = BASE_DIR / "dataset"
    STORAGE_DIR = BASE_DIR / "storage"
    OUT_DIR = BASE_DIR / "out"

    # Session security
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "false").lower() == "true"

    # AWS Configuration (used when STORAGE_MODE=aws)
    AWS_REGION = os.getenv("AWS_REGION", "ap-south-1")
    DYNAMODB_RECORDS_TABLE = os.getenv("DYNAMODB_RECORDS_TABLE", "SyntheticHealthcareRecords")
    DYNAMODB_QUARANTINE_TABLE = os.getenv("DYNAMODB_QUARANTINE_TABLE", "QuarantinedRecords")
    DYNAMODB_USERS_TABLE = os.getenv("DYNAMODB_USERS_TABLE", "ApplicationUsers")
    DYNAMODB_AUDIT_TABLE = os.getenv("DYNAMODB_AUDIT_TABLE", "AuditLogs")
    DYNAMODB_RULES_TABLE = os.getenv("DYNAMODB_RULES_TABLE", "CategorizationRules")
    DYNAMODB_REPORTS_TABLE = os.getenv("DYNAMODB_REPORTS_TABLE", "AggregateReports")

    @classmethod
    def ensure_dirs(cls):
        cls.DATASET_DIR.mkdir(parents=True, exist_ok=True)
        cls.STORAGE_DIR.mkdir(parents=True, exist_ok=True)
        cls.OUT_DIR.mkdir(parents=True, exist_ok=True)
