"""出题数据在完成通知前可见，且练习接口不缓存用户列表。"""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.agent.quiz_capability import QuizCapabilityService
from app.agent.runtime import AgentRuntime
from app.agent.sqlite_repositories import (
    SQLitePracticeQuizRepository,
    SQLiteQuizRepository,
    SQLiteSessionQuizRepository,
    SQLiteSessionRepository,
)
from app.schema import CourseQuizDraft, TurnDecision


@pytest.mark.parametrize("count", [1, 3])
def test_chat_quizzes_are_persisted_before_metadata_and_reply(tmp_path, monkeypatch, count):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("VERCEL", raising=False)
    path = tmp_path / "practice.sqlite3"
    quizzes = SQLiteQuizRepository(path)
    sessions = SQLiteSessionRepository(path)
    links = SQLiteSessionQuizRepository(path)
    practices = SQLitePracticeQuizRepository(path)
    drafts = [
        CourseQuizDraft(
            question_type="true_false", question=question,
            reference_answer="true", explanation="测试解析",
        )
        for question in ["RPM 用于管理软件包。", "Nginx 可以分配后端请求。", "Linux 使用文件系统保存数据。"][:count]
    ]

    class Generator:
        async def agenerate_text(self, prompt, message):
            data = [draft.model_dump() for draft in drafts]
            return json.dumps(data[0] if count == 1 else data, ensure_ascii=False)

    class Intent:
        async def aparse_turn(self, *args, **kwargs):
            return TurnDecision(intent="generate_quiz", topic="Linux", question_type="true_false", count=count)

    service = QuizCapabilityService(
        text_generator=Generator(), quiz_repository=quizzes,
        session_quiz_repository=links, practice_quiz_repository=practices,
    )
    monkeypatch.setattr(service, "_quiz_message", lambda request: "合成测试课件")
    runtime = AgentRuntime(
        capabilities=SimpleNamespace(intent=Intent(), quiz=service),
        quiz_repository=quizzes, session_repository=sessions,
        session_quiz_repository=links, practice_quiz_repository=practices,
    )

    async def collect():
        events = []
        async for event in runtime.astream_chat("请出题", None, user_id="owner"):
            events.append(event)
            if event["event"] == "metadata":
                payload = event["data"]
                generated = payload.get("quizzes") or [payload["quiz"]]
                assert len(generated) == count
                # 使用另一个仓储/连接读取，证明已经提交，而不是进程内缓存。
                stored = SQLitePracticeQuizRepository(path).list_all(user_id="owner")
                assert {q.quiz_id for q in stored} == {q["quiz_id"] for q in generated}
                assert {q.practice_id for q in stored} == {q["practice_id"] for q in generated}
                assert all(q.status == "unanswered" for q in stored)
                assert practices.list_all(user_id="other") == []
                public = json.dumps(payload)
                assert "reference_answer" not in public
                assert "explanation" not in public
        return events

    events = asyncio.run(collect())
    names = [event["event"] for event in events]
    assert names.count("metadata") == 1
    assert names.index("metadata") < names.index("token") < names.index("done")
    assert names[-1] == "done"


def test_practice_endpoint_disables_cache_and_reads_each_request(monkeypatch):
    import app.main as main

    calls = []

    class Practices:
        def list_all(self, user_id):
            calls.append(user_id)
            return []

    monkeypatch.setattr(main, "practice_quiz_repository", Practices())
    # 覆盖鉴权仅限此测试，不访问真实用户数据库或模型。
    monkeypatch.setitem(
        main.app.dependency_overrides, main.get_current_user,
        lambda: SimpleNamespace(user_id="owner"),
    )
    with TestClient(main.app) as client:
        for _ in range(2):
            response = client.get("/api/practice/quizzes")
            assert response.status_code == 200
            assert response.json() == {"quizzes": []}
            assert "no-store" in response.headers["cache-control"]
            assert "private" in response.headers["cache-control"]
            assert response.headers["pragma"] == "no-cache"
            assert response.headers["expires"] == "0"
    assert calls == ["owner", "owner"]
