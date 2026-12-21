"""CLI pipeline to initialize local storage, generate synthetic data, validate, categorize, and summarize."""
from pathlib import Path
from config import Config
from vault.analytics.engine import compute_aggregate_analytics
from vault.audit.logger import AuditLogger
from vault.auth.rbac import seed_default_users
from vault.categorization.engine import categorize_visits, seed_default_rules
from vault.data.generator import export_records_to_csv, generate_synthetic_records
from vault.database.local_repo import LocalRepository
from vault.validation.validator import validate_dataset


def main():
    Config.ensure_dirs()
    repo = LocalRepository()
    audit = AuditLogger(repo)
    seed_default_users(repo)
    seed_default_rules(repo)

    records = generate_synthetic_records(count=100, seed=42)
    csv_path = export_records_to_csv(records, Config.DATASET_DIR / "sample_synthetic_100.csv")
    result = validate_dataset(records)
    repo.extend("records", result["valid_records"])
    cat = categorize_visits(result["valid_records"], repo.read("rules"))
    analytics = compute_aggregate_analytics(result["valid_records"], k_threshold=Config.PRIVACY_K_THRESHOLD)
    audit.log("system-cli", "PIPELINE_RUN", str(csv_path.name), "SUCCESS", f"Valid: {result['valid_count']}")

    print(f"[OK] Generated & exported: {csv_path}")
    print(f"[OK] Valid records: {result['valid_count']} | Invalid: {result['invalid_count']}")
    print(f"[OK] Category distribution: {cat['distribution']}")
    print(f"[OK] Average visits: {analytics['avg_visits']} (k={analytics['k_threshold']})")


if __name__ == "__main__":
    main()
