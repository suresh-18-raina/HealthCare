from collections import Counter, defaultdict
from typing import Any, Dict, List


def apply_k_suppression(counts: Dict[str, int], k: int = 5) -> Dict[str, Any]:
    """Suppress groups with fewer than k records to reduce re-identification risk."""
    suppressed = {}
    suppressed_count = 0
    for key, val in sorted(counts.items()):
        if val < k:
            suppressed[key] = {"count": None, "display": f"<{k} (Suppressed)", "suppressed": True}
            suppressed_count += 1
        else:
            suppressed[key] = {"count": val, "display": str(val), "suppressed": False}
    return {
        "k_threshold": k,
        "groups": suppressed,
        "suppressed_groups": suppressed_count,
    }


def compute_aggregate_analytics(records: List[Dict[str, Any]], k_threshold: int = 5) -> Dict[str, Any]:
    total = len(records)
    if total == 0:
        return {
            "total_records": 0,
            "k_threshold": k_threshold,
            "avg_visits": 0.0,
            "departments": {"k_threshold": k_threshold, "groups": {}, "suppressed_groups": 0},
            "cohorts": {"k_threshold": k_threshold, "groups": {}, "suppressed_groups": 0},
            "age_groups": {"k_threshold": k_threshold, "groups": {}, "suppressed_groups": 0},
            "monthly_trends": {},
            "privacy_note": "Aggregation and small-group suppression reduce, but do not eliminate, disclosure risks.",
        }

    dept_counts = Counter(r.get("department", "Unknown") for r in records)
    cohort_counts = Counter(r.get("cohort", "Unknown") for r in records)
    age_counts = Counter(r.get("age_group", "Unknown") for r in records)
    visits = [int(r.get("visit_count", 0) or 0) for r in records]
    monthly = defaultdict(int)
    for r in records:
        ts = str(r.get("synthetic_timestamp", ""))
        if len(ts) >= 7:
            monthly[ts[:7]] += 1

    return {
        "total_records": total,
        "k_threshold": k_threshold,
        "avg_visits": round(sum(visits) / total, 2),
        "departments": apply_k_suppression(dict(dept_counts), k_threshold),
        "cohorts": apply_k_suppression(dict(cohort_counts), k_threshold),
        "age_groups": apply_k_suppression(dict(age_counts), k_threshold),
        "monthly_trends": dict(sorted(monthly.items())),
        "privacy_note": "Aggregation and small-group suppression reduce, but do not eliminate, disclosure risks.",
    }
def compute_bias_metrics(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Detect representation imbalances across age groups, departments, and cohorts."""
    total = len(records)
    if total == 0:
        return {"total": 0, "dimensions": {}, "warnings": []}

    results = {}
    warnings = []
    for dim in ("age_group", "department", "cohort"):
        counts = Counter(r.get(dim, "Unknown") for r in records)
        expected = 100.0 / max(len(counts), 1)
        breakdown = {}
        for grp, cnt in sorted(counts.items()):
            pct = round((cnt / total) * 100, 1)
            deviation = round(pct - expected, 1)
            status = "Imbalanced" if abs(deviation) > 10.0 else "Balanced"
            if status == "Imbalanced":
                warnings.append(f"{dim} '{grp}' is {pct}% (expected ~{round(expected, 1)}%)")
            breakdown[grp] = {"count": cnt, "percent": pct, "deviation": deviation, "status": status}
        results[dim] = breakdown

    return {"total": total, "dimensions": results, "warnings": warnings}
