import os
import re
import secrets
from pathlib import Path
from werkzeug.utils import secure_filename


ALLOWED_EXTENSIONS = {"csv"}


def allowed_file(filename: str) -> bool:
    if not filename or "." not in filename:
        return False
    return filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def safe_filename(filename: str) -> str:
    cleaned = secure_filename(filename or "")
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", cleaned)
    return cleaned or f"upload_{secrets.token_hex(4)}.csv"


def safe_join(base_dir: Path, filename: str) -> Path:
    """Prevent path traversal attacks."""
    target = (base_dir / safe_filename(filename)).resolve()
    base = base_dir.resolve()
    if not str(target).startswith(str(base)):
        raise ValueError("Invalid file path detected.")
    return target


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def sanitize_text(value: str, max_len: int = 200) -> str:
    if value is None:
        return ""
    cleaned = str(value).strip()
    cleaned = re.sub(r"[<>]", "", cleaned)
    return cleaned[:max_len]
