"""Vercel entrypoint.

Vercel's Python runtime discovers this file and serves the FastAPI ASGI app for
every route, including the static chat UI mounted by ``backend.main``.
"""

from backend.main import app

__all__ = ["app"]
