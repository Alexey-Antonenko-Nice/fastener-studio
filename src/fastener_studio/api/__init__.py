"""HTTP API blueprint for Fastener Studio."""

from flask import Blueprint

api_bp = Blueprint("api", __name__, url_prefix="/api")

# Imported for its side effect of registering routes on ``api_bp``.
from . import routes  # noqa: E402,F401

__all__ = ["api_bp"]
