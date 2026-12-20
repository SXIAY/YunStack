from __future__ import annotations

import json
import sqlite3

import pytest

from app.agent.sqlite_repositories import initialize_database


@pytest.mark.parametrize("user_id", [None, "user-123"])
def test_initialize_database_backfills_legacy_review_for_nullable_user(
    tmp_path, monkeypatch, user_id: str | None
) -> None:
    """The migration must work for both anonymous and owned sessions."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    database_path = tmp_path / "test.sqlite3"
    initialize_database(database_path)

    quiz_id = "quiz-123"
    session_id = "session-123"
    history = [
        {
            "role": "user",
            "content": f"[[YUNSTACK_FULL_REVIEW:{quiz_id}]]\n请详细讲评",
        },
        {"role": "assistant", "content": "这是保存下来的完整讲评。"},
    ]
    with sqlite3.connect(database_path) as conn:
        conn.execute(
            "INSERT INTO sessions (session_id, user_id, history_json) VALUES (?, ?, ?)",
            (session_id, user_id, json.dumps(history, ensure_ascii=False)),
        )
        conn.execute(
            """
            INSERT INTO quizzes (
                quiz_id, question_type, question, reference_answer, explanation
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (quiz_id, "short_answer", "question", "answer", "explanation"),
        )
        conn.execute(
            "INSERT INTO practice_quizzes (practice_id, user_id, quiz_id) VALUES (?, ?, ?)",
            ("practice-123", user_id, quiz_id),
        )

    # Re-running initialization executes the legacy backfill, as on Vercel cold start.
    initialize_database(database_path)

    with sqlite3.connect(database_path) as conn:
        row = conn.execute(
            "SELECT full_review FROM practice_quizzes WHERE quiz_id = ?", (quiz_id,)
        ).fetchone()

    assert row is not None
    assert row[0] == "这是保存下来的完整讲评。"
