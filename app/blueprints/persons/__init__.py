from flask import Blueprint

persons_bp = Blueprint("persons", __name__, url_prefix="/persons")

from . import routes  # noqa: E402, F401