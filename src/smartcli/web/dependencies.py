"""FastAPI dependencies for Smart AI Assistant web routes."""

from __future__ import annotations

from fastapi import Request, Response

from smartcli.config import Settings, load_settings
from smartcli.web.session import SessionStore, WebSession

SESSION_COOKIE_NAME = "smartcli_session"
_session_store = SessionStore()


def get_session_store() -> SessionStore:
    """Return the singleton thread-safe session store."""
    return _session_store


def get_app_settings() -> Settings:
    """Load current application settings from environment/.env."""
    return load_settings()


def resolve_session(request: Request, response: Response) -> WebSession:
    """Retrieve the caller's isolated session or create a new one with an HttpOnly cookie."""
    cookie_id = request.cookies.get(SESSION_COOKIE_NAME)
    session, is_new = _session_store.get_or_create(cookie_id)
    if is_new:
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=session.session_id,
            httponly=True,
            samesite="lax",
            secure=False,  # Localhost HTTP
        )
    return session
