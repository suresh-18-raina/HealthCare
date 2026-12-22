import hashlib
from flask import request
from app.models import db, AuditLog


def _compute_hash(prev_hash: str, timestamp_str: str, actor: str, action: str, resource_id: str, details: str) -> str:
    payload = f"{prev_hash}|{timestamp_str}|{actor}|{action}|{resource_id}|{details}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def log_event(actor: str, action: str, resource_type: str, resource_id: str = "", status: str = "SUCCESS", details: str = "", role: str = "Administrator"):
    last_entry = AuditLog.query.order_by(AuditLog.id.desc()).first()
    prev_hash = last_entry.entry_hash if last_entry else "GENESIS_0000000000000000"

    ip_addr = request.remote_addr if request else "127.0.0.1"
    entry = AuditLog(
        actor=actor,
        role=role,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id),
        status=status,
        details=details,
        ip_address=ip_addr,
        prev_hash=prev_hash,
        entry_hash="PENDING",
    )
    db.session.add(entry)
    db.session.flush()  # assigns timestamp & id

    entry.entry_hash = _compute_hash(
        prev_hash,
        entry.timestamp.isoformat(),
        entry.actor,
        entry.action,
        entry.resource_id or "",
        entry.details or "",
    )
    db.session.commit()
    return entry


def verify_audit_chain() -> tuple[bool, int]:
    entries = AuditLog.query.order_by(AuditLog.id.asc()).all()
    expected_prev = "GENESIS_0000000000000000"
    for entry in entries:
        if entry.prev_hash != expected_prev:
            return False, entry.id
        recomputed = _compute_hash(
            entry.prev_hash,
            entry.timestamp.isoformat(),
            entry.actor,
            entry.action,
            entry.resource_id or "",
            entry.details or "",
        )
        if entry.entry_hash != recomputed:
            return False, entry.id
        expected_prev = entry.entry_hash
    return True, len(entries)