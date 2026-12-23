import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

from config import Config

COLLECTIONS = (
    "users",
    "rules",
    "records",
    "quarantine",
    "datasets",
    "audit_logs",
    "reports",
)

PERSON_FIELDS = (
    "person_uid",
    "full_name",
    "gender",
    "date_of_birth",
    "age",
    "blood_group",
    "phone_number",
    "email",
    "address",
    "city",
    "state",
    "postal_code",
    "has_insurance",
    "insurance_provider",
    "insurance_policy_number",
    "insurance_plan_type",
    "insurance_coverage_amount",
    "insurance_valid_until",
    "emergency_contact_name",
    "emergency_contact_phone",
    "department",
    "primary_diagnosis",
    "record_source",
    "dataset_name",
    "created_at",
)

DEFAULT_SETTINGS = {
    "privacy_k_threshold": int(getattr(Config, "PRIVACY_K_THRESHOLD", 5)),
    "retention_days": 365,
}


def _to_dynamo(value: Any) -> Any:
    """Convert Python floats to Decimal recursively for boto3 DynamoDB resource API."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {str(k): _to_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value: Any) -> Any:
    """Convert DynamoDB Decimal values back to Python int/float recursively."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value


def _normalize_person(item: dict) -> dict:
    clean = {field: item.get(field) for field in PERSON_FIELDS}
    clean["has_insurance"] = 1 if clean.get("has_insurance") else 0
    if not clean.get("record_source"):
        clean["record_source"] = "MANUAL"
    clean["id"] = clean["person_uid"]
    return clean


class LocalRepository:
    """
    Unified Database Repository (zero JSON files on disk).
    - Local mode (STORAGE_MODE=local/sqlite): stores every table in storage/vault.db
    - Cloud mode (STORAGE_MODE=dynamodb/aws): stores every table in Amazon DynamoDB
    """

    def __init__(self, storage_dir: Path | None = None):
        mode = os.environ.get("STORAGE_MODE", getattr(Config, "STORAGE_MODE", "local")).strip().lower()
        self.mode = "dynamodb" if mode in ("dynamodb", "aws") else "sqlite"

        # SQLite config
        base_storage = Path(storage_dir or getattr(Config, "STORAGE_DIR", Path(__file__).resolve().parents[2] / "storage"))
        base_storage.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(os.environ.get("SQLITE_DB_PATH", str(base_storage / "vault.db")))

        # DynamoDB config (lazy import so local SQLite works even without boto3)
        self.region = os.environ.get("AWS_REGION", os.environ.get("AWS_DEFAULT_REGION", "ap-south-1"))
        self.table_prefix = os.environ.get("DYNAMODB_TABLE_PREFIX", "hc_vault")
        self._dynamodb = None

        if self.mode == "dynamodb":
            import boto3
            self._dynamodb = boto3.resource("dynamodb", region_name=self.region)
        else:
            self._init_sqlite()

    # ---------- Internal Helpers ----------
    def _table_name(self, collection: str) -> str:
        return f"{self.table_prefix}_{collection}"

    def _ddb_table(self, collection: str):
        return self._dynamodb.Table(self._table_name(collection))

    def _scan_all_ddb(self, table) -> list[dict]:
        items: list[dict] = []
        kwargs: dict[str, Any] = {}
        while True:
            resp = table.scan(**kwargs)
            items.extend(resp.get("Items", []))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                break
            kwargs["ExclusiveStartKey"] = last_key
        return items

    def _conn(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_sqlite(self) -> None:
        conn = self._conn()
        try:
            for col in COLLECTIONS:
                conn.execute(
                    f"""
                    CREATE TABLE IF NOT EXISTS {col} (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        item_id TEXT UNIQUE NOT NULL,
                        payload TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    setting_key TEXT PRIMARY KEY,
                    setting_value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS persons (
                    person_uid TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    gender TEXT NOT NULL,
                    date_of_birth TEXT,
                    age INTEGER,
                    blood_group TEXT,
                    phone_number TEXT NOT NULL,
                    email TEXT,
                    address TEXT,
                    city TEXT,
                    state TEXT,
                    postal_code TEXT,
                    has_insurance INTEGER NOT NULL DEFAULT 0,
                    insurance_provider TEXT,
                    insurance_policy_number TEXT,
                    insurance_plan_type TEXT,
                    insurance_coverage_amount REAL,
                    insurance_valid_until TEXT,
                    emergency_contact_name TEXT,
                    emergency_contact_phone TEXT,
                    department TEXT,
                    primary_diagnosis TEXT,
                    record_source TEXT NOT NULL DEFAULT 'MANUAL',
                    dataset_name TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
        finally:
            conn.close()

    def _validate_collection(self, collection: str) -> str:
        if collection == "settings":
            return collection
        if collection not in COLLECTIONS and collection != "persons":
            raise ValueError(f"Unsupported collection: {collection}")
        return collection

    # ---------- Generic Collection Operations (Used by Existing Vault Modules) ----------
    def read(self, collection: str):
        self._validate_collection(collection)
        if collection == "settings":
            return self.get_settings()
        if collection == "persons":
            return self.list_persons()

        if self.mode == "dynamodb":
            items = self._scan_all_ddb(self._ddb_table(collection))
            items.sort(key=lambda x: int(x.get("seq", 0)))
            return [_from_dynamo(x.get("payload", {})) for x in items]

        conn = self._conn()
        try:
            rows = conn.execute(f"SELECT payload FROM {collection} ORDER BY id ASC").fetchall()
            return [json.loads(r["payload"]) for r in rows]
        finally:
            conn.close()

    def write(self, collection: str, data: Any) -> None:
        self._validate_collection(collection)
        if collection == "settings" and isinstance(data, dict):
            self.update_settings(data)
            return

        items = list(data or [])
        now_iso = datetime.now(timezone.utc).isoformat()

        if self.mode == "dynamodb":
            table = self._ddb_table(collection)
            existing = self._scan_all_ddb(table)
            with table.batch_writer() as batch:
                for old in existing:
                    batch.delete_item(Key={"item_id": old["item_id"]})
                for idx, item in enumerate(items):
                    batch.put_item(
                        Item={
                            "item_id": f"{collection}-{idx:08d}-{uuid.uuid4().hex[:6]}",
                            "seq": idx,
                            "payload": _to_dynamo(item),
                            "created_at": now_iso,
                        }
                    )
            return

        conn = self._conn()
        try:
            conn.execute(f"DELETE FROM {collection}")
            rows = [
                (f"{collection}-{idx:08d}-{uuid.uuid4().hex[:6]}", json.dumps(item), now_iso)
                for idx, item in enumerate(items)
            ]
            if rows:
                conn.executemany(
                    f"INSERT INTO {collection} (item_id, payload, created_at) VALUES (?, ?, ?)",
                    rows,
                )
            conn.commit()
        finally:
            conn.close()

    # Common method aliases for existing vault/* helpers
    save = write
    save_all = write
    overwrite = write
    replace = write

    def append(self, collection: str, item: dict) -> None:
        self.extend(collection, [item])

    def extend(self, collection: str, items: list[dict]) -> None:
        self._validate_collection(collection)
        if not items:
            return
        now_iso = datetime.now(timezone.utc).isoformat()

        if self.mode == "dynamodb":
            table = self._ddb_table(collection)
            base_seq = time.time_ns()
            with table.batch_writer() as batch:
                for idx, item in enumerate(items):
                    batch.put_item(
                        Item={
                            "item_id": uuid.uuid4().hex,
                            "seq": base_seq + idx,
                            "payload": _to_dynamo(item),
                            "created_at": now_iso,
                        }
                    )
            return

        conn = self._conn()
        try:
            rows = [
                (uuid.uuid4().hex, json.dumps(item), now_iso)
                for item in items
            ]
            conn.executemany(
                f"INSERT INTO {collection} (item_id, payload, created_at) VALUES (?, ?, ?)",
                rows,
            )
            conn.commit()
        finally:
            conn.close()

    def delete_where(self, collection: str, field: str, value: Any) -> int:
        items = self.read(collection)
        kept = [it for it in items if it.get(field) != value]
        removed = len(items) - len(kept)
        if removed > 0:
            self.write(collection, kept)
        return removed

    def clear_collection(self, collection: str) -> None:
        self._validate_collection(collection)
        if collection == "settings":
            self.update_settings(DEFAULT_SETTINGS)
            return
        if self.mode == "dynamodb":
            table = self._ddb_table(collection)
            pk = "person_uid" if collection == "persons" else "item_id"
            existing = self._scan_all_ddb(table)
            with table.batch_writer() as batch:
                for old in existing:
                    batch.delete_item(Key={pk: old[pk]})
            return
        conn = self._conn()
        try:
            conn.execute(f"DELETE FROM {collection}")
            conn.commit()
        finally:
            conn.close()

    # ---------- Settings ----------
    def get_settings(self) -> dict:
        merged = dict(DEFAULT_SETTINGS)
        if self.mode == "dynamodb":
            items = self._scan_all_ddb(self._ddb_table("settings"))
            for row in items:
                merged[row["setting_key"]] = _from_dynamo(row["setting_value"])
            return merged

        conn = self._conn()
        try:
            rows = conn.execute("SELECT setting_key, setting_value FROM settings").fetchall()
            for r in rows:
                merged[r["setting_key"]] = json.loads(r["setting_value"])
            return merged
        finally:
            conn.close()

    def update_settings(self, updates: dict) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        if self.mode == "dynamodb":
            table = self._ddb_table("settings")
            with table.batch_writer() as batch:
                for k, v in updates.items():
                    batch.put_item(
                        Item={
                            "setting_key": str(k),
                            "setting_value": _to_dynamo(v),
                            "updated_at": now_iso,
                        }
                    )
            return

        conn = self._conn()
        try:
            for k, v in updates.items():
                conn.execute(
                    """
                    INSERT INTO settings (setting_key, setting_value, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(setting_key) DO UPDATE SET
                        setting_value = excluded.setting_value,
                        updated_at = excluded.updated_at
                    """,
                    (str(k), json.dumps(v), now_iso),
                )
            conn.commit()
        finally:
            conn.close()

    # ---------- Persons Table CRUD ----------
    def add_person(self, record: dict) -> None:
        self.bulk_add_persons([record])

    def bulk_add_persons(self, records: list[dict]) -> None:
        if not records:
            return
        if self.mode == "dynamodb":
            table = self._ddb_table("persons")
            with table.batch_writer() as batch:
                for rec in records:
                    clean = _normalize_person(rec)
                    clean.pop("id", None)
                    batch.put_item(Item=_to_dynamo(clean))
            return

        rows = [
            tuple(_normalize_person(rec).get(f) for f in PERSON_FIELDS)
            for rec in records
        ]
        placeholders = ", ".join(["?"] * len(PERSON_FIELDS))
        cols = ", ".join(PERSON_FIELDS)
        conn = self._conn()
        try:
            conn.executemany(
                f"INSERT OR REPLACE INTO persons ({cols}) VALUES ({placeholders})",
                rows,
            )
            conn.commit()
        finally:
            conn.close()

    def list_persons(self, search: str = "") -> list[dict]:
        q = (search or "").strip().lower()
        if self.mode == "dynamodb":
            raw = self._scan_all_ddb(self._ddb_table("persons"))
            persons = [_normalize_person(_from_dynamo(r)) for r in raw]
            persons.sort(key=lambda p: str(p.get("created_at") or ""), reverse=True)
            if not q:
                return persons
            searchable = (
                "person_uid",
                "full_name",
                "phone_number",
                "insurance_provider",
                "insurance_policy_number",
                "city",
                "dataset_name",
            )
            return [
                p for p in persons
                if any(q in str(p.get(k) or "").lower() for k in searchable)
            ]

        conn = self._conn()
        try:
            if q:
                like = f"%{q}%"
                rows = conn.execute(
                    """
                    SELECT * FROM persons
                    WHERE LOWER(person_uid) LIKE ?
                       OR LOWER(full_name) LIKE ?
                       OR LOWER(phone_number) LIKE ?
                       OR LOWER(COALESCE(insurance_provider, '')) LIKE ?
                       OR LOWER(COALESCE(insurance_policy_number, '')) LIKE ?
                       OR LOWER(COALESCE(city, '')) LIKE ?
                       OR LOWER(COALESCE(dataset_name, '')) LIKE ?
                    ORDER BY created_at DESC, rowid DESC
                    """,
                    (like, like, like, like, like, like, like),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM persons ORDER BY created_at DESC, rowid DESC"
                ).fetchall()
            return [_normalize_person(dict(r)) for r in rows]
        finally:
            conn.close()

    def get_person(self, person_uid: str) -> dict | None:
        if self.mode == "dynamodb":
            resp = self._ddb_table("persons").get_item(Key={"person_uid": person_uid})
            item = resp.get("Item")
            return _normalize_person(_from_dynamo(item)) if item else None

        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM persons WHERE person_uid = ?", (person_uid,)).fetchone()
            return _normalize_person(dict(row)) if row else None
        finally:
            conn.close()

    def delete_person(self, person_uid: str) -> bool:
        if self.mode == "dynamodb":
            existing = self.get_person(person_uid)
            if not existing:
                return False
            self._ddb_table("persons").delete_item(Key={"person_uid": person_uid})
            return True

        conn = self._conn()
        try:
            cur = conn.execute("DELETE FROM persons WHERE person_uid = ?", (person_uid,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def person_stats(self) -> dict:
        persons = self.list_persons()
        total = len(persons)
        insured = sum(1 for p in persons if p.get("has_insurance"))
        return {"total": total, "insured": insured, "uninsured": total - insured}

    def health_check(self) -> dict:
        if self.mode == "dynamodb":
            try:
                status = self._ddb_table("persons").table_status
                return {"connected": True, "mode": "dynamodb", "region": self.region, "table_status": status}
            except Exception as exc:
                return {"connected": False, "mode": "dynamodb", "region": self.region, "error": str(exc)}
        return {"connected": True, "mode": "sqlite", "db_path": str(self.db_path)}