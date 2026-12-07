"""Thread-safe in-memory session management for the Smart AI Assistant web app."""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from smartcli.models.schemas import DocumentContent


@dataclass
class HistoryEntry:
    """Lightweight session history record (no document contents or secrets)."""

    id: str
    operation: str
    document_name: str
    timestamp: str
    available: bool = True
    summary_preview: str | None = None


@dataclass
class WebSession:
    """Isolated per-browser session state."""

    session_id: str
    document: DocumentContent | None = None
    file_size_bytes: int | None = None
    uploaded_at: str | None = None
    history: list[HistoryEntry] = field(default_factory=list)
    last_result: dict[str, Any] | None = None

    def add_history(self, operation: str, document_name: str) -> HistoryEntry:
        entry = HistoryEntry(
            id=secrets.token_hex(6),
            operation=operation,
            document_name=document_name,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            available=True,
        )
        self.history.insert(0, entry)
        # Keep history bounded per session
        if len(self.history) > 50:
            self.history = self.history[:50]
        return entry


class SessionStore:
    """Thread-safe store mapping random session tokens to WebSession objects."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, WebSession] = {}

    def get_or_create(self, session_id: str | None) -> tuple[WebSession, bool]:
        with self._lock:
            if session_id and session_id in self._sessions:
                return self._sessions[session_id], False
            new_id = secrets.token_urlsafe(32)
            session = WebSession(session_id=new_id)
            self._sessions[new_id] = session
            return session, True

    def clear_document(self, session_id: str) -> None:
        with self._lock:
            session = self._sessions.get(session_id)
            if session is not None:
                session.document = None
                session.file_size_bytes = None
                session.uploaded_at = None
