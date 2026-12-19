"""Unit tests for conversation reset logic and endpoint gating (no live DB or network)."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from sqlalchemy.sql.dml import Delete

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:pass@localhost:5432/testdb")
os.environ.setdefault("OPENROUTER_API_KEY", "sk-or-v1-test-dummy")

import crud  # noqa: E402
import main  # noqa: E402
from database import get_db  # noqa: E402


class _FakeResult:
    def __init__(self, scalar: Any = None, rowcount: int = 0) -> None:
        self._scalar = scalar
        self.rowcount = rowcount

    def scalar_one_or_none(self) -> Any:
        return self._scalar


class _FakeAsyncSession:
    """Minimal in-memory fake verifying reset SQL targets and single-commit semantics."""

    def __init__(self, *, exists: bool, reply_logs: int = 0, agent_ai_messages: int = 0) -> None:
        self.exists = exists
        self.reply_logs = reply_logs
        self.agent_ai_messages = agent_ai_messages
        self.statements: list[Any] = []
        self.commit_count = 0

    async def execute(self, stmt: Any) -> _FakeResult:
        self.statements.append(stmt)
        if not isinstance(stmt, Delete):
            return _FakeResult(scalar=1 if self.exists else None)

        table_name = stmt.table.name
        if table_name == "reply_logs":
            deleted = self.reply_logs
            self.reply_logs = 0
            return _FakeResult(rowcount=deleted)
        if table_name == "messages":
            deleted = self.agent_ai_messages
            self.agent_ai_messages = 0
            return _FakeResult(rowcount=deleted)
        raise AssertionError(f"Unexpected DELETE on table: {table_name}")

    async def commit(self) -> None:
        self.commit_count += 1


def _post_reset(conversation_id: int, fake_db: _FakeAsyncSession) -> httpx.Response:
    async def override_get_db():
        yield fake_db

    main.app.dependency_overrides[get_db] = override_get_db

    async def _run() -> httpx.Response:
        transport = httpx.ASGITransport(app=main.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.post(f"/conversations/{conversation_id}/reset")

    try:
        return asyncio.run(_run())
    finally:
        main.app.dependency_overrides.clear()


def test_crud_reset_deletes_reply_logs_and_agent_ai_messages_only() -> None:
    fake_db = _FakeAsyncSession(exists=True, reply_logs=3, agent_ai_messages=2)

    result = asyncio.run(crud.reset_conversation(fake_db, 1))

    assert result == {"deleted_reply_logs": 3, "deleted_messages": 2}
    assert fake_db.commit_count == 1
    delete_stmts = [s for s in fake_db.statements if isinstance(s, Delete)]
    assert [s.table.name for s in delete_stmts] == ["reply_logs", "messages"]

    # Ensure messages delete restricts sender to agent/ai (never customer)
    compiled_msg_delete = str(delete_stmts[1].compile(compile_kwargs={"literal_binds": True}))
    assert "'agent'" in compiled_msg_delete
    assert "'ai'" in compiled_msg_delete
    assert "customer" not in compiled_msg_delete


def test_crud_reset_returns_none_for_unknown_conversation() -> None:
    fake_db = _FakeAsyncSession(exists=False)

    result = asyncio.run(crud.reset_conversation(fake_db, 9999))

    assert result is None
    assert fake_db.commit_count == 0
    assert [s for s in fake_db.statements if isinstance(s, Delete)] == []


def test_reset_endpoint_returns_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_DEMO_RESET", "true")
    fake_db = _FakeAsyncSession(exists=True, reply_logs=2, agent_ai_messages=1)

    response = _post_reset(1, fake_db)

    assert response.status_code == 200
    assert response.json() == {"deleted_reply_logs": 2, "deleted_messages": 1}


def test_reset_endpoint_returns_404_for_unknown_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_DEMO_RESET", "true")
    fake_db = _FakeAsyncSession(exists=False)

    response = _post_reset(9999, fake_db)

    assert response.status_code == 404
    assert response.json() == {"detail": "Conversation not found"}


def test_reset_endpoint_returns_403_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENABLE_DEMO_RESET", "false")
    fake_db = _FakeAsyncSession(exists=True, reply_logs=5, agent_ai_messages=4)

    response = _post_reset(1, fake_db)

    assert response.status_code == 403
    assert "disabled" in response.json()["detail"].lower()
    assert fake_db.statements == []
    assert fake_db.commit_count == 0
