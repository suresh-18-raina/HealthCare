from functools import wraps
from typing import Dict, List
from flask import abort, flash, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from vault.audit.logger import AuditLogger
from vault.database.local_repo import LocalRepository

ROLES: Dict[str, List[str]] = {
    "Administrator": [
        "view_dashboard",
        "generate_data",
        "upload_data",
        "validate_data",
        "manage_quarantine",
        "manage_rules",
        "view_analytics",
        "export_aggregate",
        "view_individual_records",
        "manage_users",
        "manage_permissions",
        "view_audit_logs",
        "manage_settings",
        "view_governance",
    ],
    "Data Analyst": [
        "view_dashboard",
        "generate_data",
        "upload_data",
        "validate_data",
        "manage_quarantine",
        "manage_rules",
        "view_analytics",
        "export_aggregate",
        "view_individual_records",
        "view_governance",
    ],
    "Researcher": [
        "view_dashboard",
        "view_analytics",
        "export_aggregate",
        "view_governance",
    ],
}


def has_permission(role: str, permission: str) -> bool:
    return permission in ROLES.get(role, [])


def seed_default_users(repo: LocalRepository) -> None:
    users = repo.read("users")
    if users:
        return
    defaults = [
        {
            "user_id": "USR-ADMIN",
            "username": "admin",
            "full_name": "Vault Administrator",
            "email": "admin@vault.local",
            "role": "Administrator",
            "password_hash": generate_password_hash("Admin@Vault2026"),
            "active": True,
        },
        {
            "user_id": "USR-ANALYST",
            "username": "analyst",
            "full_name": "Research Data Analyst",
            "email": "analyst@vault.local",
            "role": "Data Analyst",
            "password_hash": generate_password_hash("Analyst@Vault2026"),
            "active": True,
        },
        {
            "user_id": "USR-RESEARCHER",
            "username": "researcher",
            "full_name": "Academic Researcher",
            "email": "researcher@vault.local",
            "role": "Researcher",
            "password_hash": generate_password_hash("Research@Vault2026"),
            "active": True,
        },
    ]
    repo.write("users", defaults)


def authenticate_user(repo: LocalRepository, username: str, password: str):
    users = repo.read("users")
    for u in users:
        if u.get("username") == username and u.get("active", True):
            if check_password_hash(u.get("password_hash", ""), password):
                return u
    return None


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Authentication required"}), 401
            flash("Please sign in to access the vault.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return wrapper


def permission_required(permission: str):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Authentication required"}), 401
                return redirect(url_for("login"))
            role = session.get("role", "")
            if not has_permission(role, permission):
                AuditLogger().log(
                    actor_id=session.get("username", "unknown"),
                    action="ACCESS_DENIED",
                    resource=request.path,
                    outcome="DENIED",
                    details=f"Missing permission '{permission}' for role '{role}'",
                    ip_address=request.remote_addr or "127.0.0.1",
                )
                if request.path.startswith("/api/"):
                    return jsonify({"error": "Forbidden: insufficient permissions"}), 403
                abort(403)
            return f(*args, **kwargs)
        return wrapper
    return decorator
