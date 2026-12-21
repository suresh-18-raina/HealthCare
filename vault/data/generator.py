import csv
import random
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional
from faker import Faker

fake = Faker()

AGE_GROUPS = ["18-29", "30-44", "45-59", "60-74", "75+"]
DEPARTMENTS = ["Cardiology", "Neurology", "Orthopedics", "Oncology", "Pediatrics", "General Medicine"]
COHORTS = ["Cohort-A", "Cohort-B", "Cohort-C", "Control-Group"]


def generate_synthetic_records(
    count: int = 100,
    seed: Optional[int] = None,
    age_groups: Optional[List[str]] = None,
    departments: Optional[List[str]] = None,
    cohorts: Optional[List[str]] = None,
    min_visits: int = 1,
    max_visits: int = 18,
    days_back: int = 180,
) -> List[Dict]:
    """Generate exclusively synthetic, non-diagnostic healthcare research records with custom filters."""
    if count <= 0 or count > 5000:
        raise ValueError("Count must be between 1 and 5000.")
    if min_visits < 1 or max_visits < min_visits or max_visits > 100:
        raise ValueError("Visit count range must be within 1 to 100 (min <= max).")

    selected_ages = [a for a in (age_groups or AGE_GROUPS) if a in AGE_GROUPS] or AGE_GROUPS
    selected_depts = [d for d in (departments or DEPARTMENTS) if d in DEPARTMENTS] or DEPARTMENTS
    selected_cohorts = [c for c in (cohorts or COHORTS) if c in COHORTS] or COHORTS

    rng = random.Random(seed)
    base_time = datetime.now(timezone.utc) - timedelta(days=days_back)
    records = []
    for _ in range(count):
        ts = base_time + timedelta(
            days=rng.randint(0, days_back),
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )
        records.append({
            "record_id": f"SYN-{uuid.uuid4().hex[:8].upper()}",
            "age_group": rng.choice(selected_ages),
            "department": rng.choice(selected_depts),
            "visit_count": rng.randint(min_visits, max_visits),
            "cohort": rng.choice(selected_cohorts),
            "synthetic_timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
        })
    return records


def export_records_to_csv(records: List[Dict], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["record_id", "age_group", "department", "visit_count", "cohort", "synthetic_timestamp"]
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow({k: r.get(k, "") for k in fieldnames})
    return output_path