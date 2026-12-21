import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from vault.database.local_repo import LocalRepository
from vault.validation.validator import validate_record


class QuarantineManager:
    def __init__(self, repo: Optional[LocalRepository] = None):
        self.repo = repo or LocalRepository()

    def quarantine_items(self, invalid_items: List[Dict[str, Any]], source_dataset: str) -> int:
        now = datetime.now(timezone.utc).isoformat()
        entries = []
        for item in invalid_items:
            entries.append({
                "quarantine_id": f"QRN-{uuid.uuid4().hex[:8].upper()}",
                "source_dataset": source_dataset,
                "quarantined_at": now,
                "status": "QUARANTINED",
                "record": item["record"],
                "errors": item["errors"],
                "history": [{"timestamp": now, "action": "QUARANTINED", "note": "; ".join(item["errors"])}],
            })
        if entries:
            self.repo.extend("quarantine", entries)
        return len(entries)

    def list_items(self) -> List[Dict[str, Any]]:
        return self.repo.read("quarantine")

    def revalidate_item(self, quarantine_id: str, updated_record: Dict[str, Any], actor: str) -> Dict[str, Any]:
        items = self.repo.read("quarantine")
        now = datetime.now(timezone.utc).isoformat()
        for entry in items:
            if entry["quarantine_id"] == quarantine_id:
                is_valid, errors = validate_record(updated_record)
                entry["record"] = updated_record
                entry["errors"] = errors
                if is_valid:
                    entry["status"] = "RESOLVED"
                    entry["history"].append({"timestamp": now, "action": "REVALIDATED_PASS", "actor": actor})
                    self.repo.append("records", updated_record)
                else:
                    entry["status"] = "QUARANTINED"
                    entry["history"].append({"timestamp": now, "action": "REVALIDATED_FAIL", "actor": actor, "note": "; ".join(errors)})
                self.repo.write("quarantine", items)
                return {"found": True, "valid": is_valid, "errors": errors, "entry": entry}
        return {"found": False, "valid": False, "errors": ["Quarantine ID not found"]}
