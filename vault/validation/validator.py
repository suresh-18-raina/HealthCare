from datetime import datetime
from typing import Any, Dict, List, Tuple

REQUIRED_FIELDS = [
    "record_id",
    "age_group",
    "department",
    "visit_count",
    "cohort",
    "synthetic_timestamp",
]

ALLOWED_AGE_GROUPS = {"18-29", "30-44", "45-59", "60-74", "75+"}
ALLOWED_DEPARTMENTS = {
    "Cardiology",
    "Neurology",
    "Orthopedics",
    "Oncology",
    "Pediatrics",
    "General Medicine",
}
ALLOWED_COHORTS = {"Cohort-A", "Cohort-B", "Cohort-C", "Control-Group"}


def validate_record(record: Dict[str, Any]) -> Tuple[bool, List[str]]:
    errors: List[str] = []

    for field in REQUIRED_FIELDS:
        val = record.get(field)
        if val is None or str(val).strip() == "":
            errors.append(f"Missing or empty required field: {field}")

    rec_id = str(record.get("record_id", "")).strip()
    if rec_id and not rec_id.startswith("SYN-"):
        errors.append("record_id must use synthetic prefix 'SYN-'")

    age = str(record.get("age_group", "")).strip()
    if age and age not in ALLOWED_AGE_GROUPS:
        errors.append(f"Invalid age_group '{age}'")

    dept = str(record.get("department", "")).strip()
    if dept and dept not in ALLOWED_DEPARTMENTS:
        errors.append(f"Invalid department '{dept}'")

    cohort = str(record.get("cohort", "")).strip()
    if cohort and cohort not in ALLOWED_COHORTS:
        errors.append(f"Invalid cohort '{cohort}'")

    vc_raw = record.get("visit_count")
    if vc_raw is not None and str(vc_raw).strip() != "":
        try:
            vc = int(float(vc_raw))
            if vc < 1 or vc > 100:
                errors.append(f"visit_count out of permitted range (1-100): {vc}")
            else:
                record["visit_count"] = vc
        except (ValueError, TypeError):
            errors.append(f"visit_count must be an integer, got '{vc_raw}'")

    ts = str(record.get("synthetic_timestamp", "")).strip()
    if ts:
        parsed_dt = None
        for fmt in (
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M",
            "%Y-%m-%d",
            "%d-%m-%Y %H:%M:%S",
            "%d-%m-%Y %H:%M",
            "%d-%m-%Y",
        ):
            try:
                parsed_dt = datetime.strptime(ts[:19], fmt)
                break
            except ValueError:
                continue
        if parsed_dt is None:
            errors.append(f"Invalid synthetic_timestamp format: '{ts}'")
        else:
            record["synthetic_timestamp"] = parsed_dt.strftime("%Y-%m-%d %H:%M:%S")

    return len(errors) == 0, errors


def validate_dataset(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    valid_records = []
    invalid_records = []
    seen_ids = set()

    for idx, rec in enumerate(records, start=1):
        row = dict(rec)
        is_valid, errors = validate_record(row)
        rec_id = str(row.get("record_id", "")).strip()
        if rec_id and rec_id in seen_ids:
            is_valid = False
            errors.append(f"Duplicate record_id: {rec_id}")
        elif rec_id:
            seen_ids.add(rec_id)

        if is_valid:
            valid_records.append(row)
        else:
            invalid_records.append({
                "row_number": idx,
                "record": row,
                "errors": errors,
            })

    total = len(records)
    valid_count = len(valid_records)
    invalid_count = len(invalid_records)
    quality_score = round((valid_count / total) * 100, 2) if total > 0 else 100.0
    grade = (
        "Excellent" if quality_score >= 95
        else "Good" if quality_score >= 85
        else "Fair" if quality_score >= 70
        else "Poor"
    )

    return {
        "total": total,
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "quality_score": quality_score,
        "quality_grade": grade,
        "valid_records": valid_records,
        "invalid_records": invalid_records,
    }