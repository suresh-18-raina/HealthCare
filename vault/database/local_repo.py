import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional
from config import Config

_LOCK = threading.RLock()


class LocalRepository:
    """Thread-safe JSON-backed repository mirroring DynamoDB tables for local dev."""

    TABLES = {
        "records": "records.json",
        "quarantine": "quarantine.json",
        "users": "users.json",
        "audit_logs": "audit_logs.json",
        "rules": "rules.json",
        "reports": "reports.json",
        "datasets": "datasets.json",
        "settings": "settings.json",
    }

    def __init__(self, storage_dir: Optional[Path] = None):
        self.storage_dir = Path(storage_dir) if storage_dir else Config.STORAGE_DIR
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._init_files()

    def _path(self, table: str) -> Path:
        return self.storage_dir / self.TABLES[table]

    def _init_files(self):
        with _LOCK:
            for name in self.TABLES:
                p = self._path(name)
                if not p.exists():
                    default = {} if name == "settings" else []
                    p.write_text(json.dumps(default, indent=2), encoding="utf-8")

    def read(self, table: str) -> Any:
        with _LOCK:
            p = self._path(table)
            if not p.exists():
                return {} if table == "settings" else []
            return json.loads(p.read_text(encoding="utf-8"))

    def write(self, table: str, data: Any) -> None:
        with _LOCK:
            p = self._path(table)
            p.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")

    def append(self, table: str, item: Dict[str, Any]) -> Dict[str, Any]:
        with _LOCK:
            data = self.read(table)
            data.append(item)
            self.write(table, data)
            return item

    def extend(self, table: str, items: List[Dict[str, Any]]) -> None:
        with _LOCK:
            data = self.read(table)
            data.extend(items)
            self.write(table, data)

    def get_settings(self) -> Dict[str, Any]:
        s = self.read("settings")
        if not s:
            s = {
                "privacy_k_threshold": Config.PRIVACY_K_THRESHOLD,
                "storage_mode": Config.STORAGE_MODE,
                "max_upload_mb": Config.MAX_CONTENT_LENGTH // (1024 * 1024),
                "retention_days": 365,
                "app_name": "Synthetic Healthcare Data Governance Vault",
            }
            self.write("settings", s)
        return s

    def update_settings(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        with _LOCK:
            s = self.get_settings()
            s.update(updates)
            self.write("settings", s)
            return s
