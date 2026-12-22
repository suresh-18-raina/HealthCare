from flask import render_template
from app.models import AuditLog
from app.services.audit_service import verify_audit_chain
from . import audit_bp


@audit_bp.route("/logs")
def view_logs():
    logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).limit(200).all()
    is_valid, checked_count = verify_audit_chain()
    return render_template("audit/logs.html", logs=logs, is_valid=is_valid, checked_count=checked_count)