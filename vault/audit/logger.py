import hashlib
import json
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from vault.database.local_repo import LocalRepository


class AuditLogger:
    """Tamper-evident application audit logger using SHA-256 hash chaining."""

    def __init__(self, repo: Optional[LocalRepository] = None):
        self.repo = repo or LocalRepository()

    @staticmethod
    def _compute_hash(entry: Dict[str, Any], prev_hash: str) -> str:
        payload = {
            "log_id": entry["log_id"],
            "timestamp": entry["timestamp"],
            "actor_id": entry["actor_id"],
            "action": entry["action"],
            "resource": entry["resource"],
            "outcome": entry["outcome"],
            "details": entry["details"],
            "ip_address": entry["ip_address"],
            "prev_hash": prev_hash,
        }
        raw = json.dumps(payload, sort_keys=True).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def log(
        self,
        actor_id: str,
        action: str,
        resource: str,
        outcome: str = "SUCCESS",
        details: str = "",
        ip_address: str = "127.0.0.1",
    ) -> Dict[str, Any]:
        logs = self.repo.read("audit_logs")
        prev_hash = logs[-1].get("entry_hash", "GENESIS") if logs else "GENESIS"
        entry = {
            "log_id": f"AUD-{uuid.uuid4().hex[:10].upper()}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor_id": actor_id or "anonymous",
            "action": action,
            "resource": resource,
            "outcome": outcome,
            "details": details,
            "ip_address": ip_address,
            "prev_hash": prev_hash,
        }
        entry["entry_hash"] = self._compute_hash(entry, prev_hash)
        return self.repo.append("audit_logs", entry)

    def verify_integrity(self) -> Dict[str, Any]:
        """Verify the entire audit log chain for unauthorized edits or deletions."""
        logs = self.repo.read("audit_logs")
        expected_prev = "GENESIS"
        for idx, entry in enumerate(logs):
            if entry.get("prev_hash") != expected_prev:
                return {"valid": False, "checked": len(logs), "broken_at": entry.get("log_id"), "reason": "Chain link mismatch"}
            recomputed = self._compute_hash(entry, expected_prev)
            if entry.get("entry_hash") != recomputed:
                return {"valid": False, "checked": len(logs), "broken_at": entry.get("log_id"), "reason": "Entry hash tampered"}
            expected_prev = entry.get("entry_hash")
        return {"valid": True, "checked": len(logs), "broken_at": None, "reason": "All entries intact"}

    def query(self, search: str = "", action: str = "", outcome: str = "") -> List[Dict[str, Any]]:
        logs = self.repo.read("audit_logs")
        result = []
        s = search.lower().strip()
        for entry in reversed(logs):
            if action and entry.get("action") != action:
                continue
            if outcome and entry.get("outcome") != outcome:
                continue
            if s:
                blob = " ".join(
                    str(entry.get(k, ""))
                    for k in ("log_id", "actor_id", "action", "resource", "details", "outcome")
                ).lower()
                if s not in blob:
                    continue
            result.append(entry)
        return result