from collections import Counter
from typing import Any, Dict, List, Optional
from vault.database.local_repo import LocalRepository

DEFAULT_RULES = [
    {
        "rule_id": "RULE-LOW",
        "version": "1.0",
        "category": "Low Engagement",
        "min_visits": 1,
        "max_visits": 4,
        "description": "Non-diagnostic operational tier for 1 to 4 synthetic research visits.",
    },
    {
        "rule_id": "RULE-MOD",
        "version": "1.0",
        "category": "Moderate Engagement",
        "min_visits": 5,
        "max_visits": 10,
        "description": "Non-diagnostic operational tier for 5 to 10 synthetic research visits.",
    },
    {
        "rule_id": "RULE-HIGH",
        "version": "1.0",
        "category": "High Engagement",
        "min_visits": 11,
        "max_visits": 100,
        "description": "Non-diagnostic operational tier for 11+ synthetic research visits.",
    },
]


def seed_default_rules(repo: LocalRepository) -> None:
    if not repo.read("rules"):
        repo.write("rules", DEFAULT_RULES)


def categorize_visits(records: List[Dict[str, Any]], rules: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    active_rules = rules or DEFAULT_RULES
    counts = Counter()
    categorized = []

    for rec in records:
        visits = int(rec.get("visit_count", 0) or 0)
        assigned = "Uncategorized"
        explanation = f"visit_count={visits} did not match any active rule range."
        for r in active_rules:
            if r["min_visits"] <= visits <= r["max_visits"]:
                assigned = r["category"]
                explanation = (
                    f"Matched {r['rule_id']} (v{r['version']}): "
                    f"visit_count={visits} is within [{r['min_visits']}, {r['max_visits']}]."
                )
                break
        counts[assigned] += 1
        item = dict(rec)
        item["engagement_category"] = assigned
        item["rule_explanation"] = explanation
        categorized.append(item)

    return {
        "distribution": dict(counts),
        "total": len(records),
        "rules_version": active_rules[0]["version"] if active_rules else "1.0",
        "categorized_records": categorized,
    }
