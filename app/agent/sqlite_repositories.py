"""使用 SQLite（本地/桌面）或 PostgreSQL（部署环境）持久化业务数据。"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from app.schema import (
    ChatMessage,
    CourseQuizDraft,
    SessionListItem,
    PracticeQuizItem,
    SessionQuizItem,
    SessionState,
)
from app.runtime_paths import is_vercel, user_data_path


def default_database_path() -> Path:
    """返回本地 SQLite 文件路径；设置 DATABASE_URL 时连接层改用 PostgreSQL。"""
    return user_data_path("yunstack.sqlite3")


class ConnectionAdapter:
    """统一 sqlite3 与 psycopg 的 execute(sql, tuple) / Row 字典读取方式。"""

    def __init__(self, raw: Any, backend: str) -> None:
        self.raw = raw
        self.backend = backend

    def execute(self, sql: str, params: tuple | list = ()):
        if self.backend == "sqlite":
            return self.raw.execute(sql, params)
        # 仓库 SQL 仍用 qmark 参数，适配成 psycopg 的 %s。
        # 将 SQLite 时间函数改成 PostgreSQL 表达式，再转义 LIKE 等语句中的字面百分号。
        query = sql.replace(
            "strftime('%Y-%m-%d %H:%M:%f', 'now')", "CURRENT_TIMESTAMP::text"
        )
        query = query.replace("%", "%%").replace("?", "%s")
        query = query.replace(
            "DEFAULT CURRENT_TIMESTAMP", "DEFAULT (CURRENT_TIMESTAMP::text)"
        )
        return self.raw.execute(query, tuple(params))

    def commit(self) -> None:
        self.raw.commit()

    def rollback(self) -> None:
        self.raw.rollback()

    def close(self) -> None:
        self.raw.close()


@contextmanager
def connection(database_path: Path) -> Iterator[ConnectionAdapter]:
    """按环境连接 PostgreSQL 或 SQLite，并统一事务提交/回滚。"""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url:
        try:
            import psycopg
            from psycopg.rows import dict_row
        except ImportError as exc:
            raise RuntimeError("使用 PostgreSQL 需要安装 psycopg[binary] 依赖。") from exc
        raw = psycopg.connect(database_url, row_factory=dict_row, connect_timeout=10)
        conn = ConnectionAdapter(raw, "postgresql")
    else:
        if is_vercel():
            raise RuntimeError(
                "Vercel 部署必须配置托管 PostgreSQL 环境变量 DATABASE_URL；"
                "不能将 SQLite 临时文件用作持久化业务数据库。"
            )
        database_path.parent.mkdir(parents=True, exist_ok=True)
        raw = sqlite3.connect(str(database_path), timeout=10)
        raw.row_factory = sqlite3.Row
        conn = ConnectionAdapter(raw, "sqlite")

    try:
        yield conn
        conn.commit()
    except Exception as exc:
        conn.rollback()
        if conn.backend == "postgresql":
            import psycopg
            if isinstance(exc, psycopg.IntegrityError):
                raise sqlite3.IntegrityError(str(exc)) from exc
        raise
    finally:
        conn.close()


def _table_columns(conn: ConnectionAdapter, table_name: str) -> set[str]:
    """读取表字段名，兼容 SQLite 与 PostgreSQL。"""
    if conn.backend == "sqlite":
        rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
        return {row["name"] for row in rows}
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_schema = current_schema() AND table_name = ?",
        (table_name,),
    ).fetchall()
    return {row["column_name"] for row in rows}

def initialize_database(database_path: Path) -> None:
    """数据库和数据表不存在时自动创建。"""
    with connection(database_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                user_id TEXT,
                active_quiz_id TEXT,
                history_json TEXT NOT NULL DEFAULT '[]',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                deleted_at TEXT
            )
            """
        )
         # 兼容已存在的数据库：旧数据库不会因为 CREATE TABLE 自动增加新列。
        columns = _table_columns(conn, "sessions")

        if "user_id" not in columns:
            conn.execute(
                "ALTER TABLE sessions ADD COLUMN user_id TEXT"
            )

        if "summary" not in columns:
            conn.execute(
                "ALTER TABLE sessions "
                "ADD COLUMN summary TEXT NOT NULL DEFAULT ''"
            )

        if "summary_message_count" not in columns:
            conn.execute(
                "ALTER TABLE sessions "
                "ADD COLUMN summary_message_count INTEGER NOT NULL DEFAULT 0"
            )

        if "deleted_at" not in columns:
            conn.execute(
                "ALTER TABLE sessions "
                "ADD COLUMN deleted_at TEXT"
            )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS quizzes (
                quiz_id TEXT PRIMARY KEY,
                question_type TEXT NOT NULL,
                question TEXT NOT NULL,
                options_json TEXT,
                reference_answer TEXT NOT NULL,
                explanation TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS session_quizzes (
                session_id TEXT NOT NULL,
                quiz_id TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'unanswered',
                student_answer TEXT,
                correct INTEGER,
                feedback TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                answered_at TEXT,
                deleted_at TEXT,
                PRIMARY KEY (session_id, quiz_id),
                FOREIGN KEY (quiz_id) REFERENCES quizzes(quiz_id)
            )
            """
        )

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS practice_quizzes (
                practice_id TEXT PRIMARY KEY,
                user_id TEXT,
                quiz_id TEXT NOT NULL UNIQUE,
                source_session_id TEXT,
                status TEXT NOT NULL DEFAULT 'unanswered',
                student_answer TEXT,
                correct INTEGER,
                feedback TEXT,
                full_review TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                answered_at TEXT,
                deleted_at TEXT,
                FOREIGN KEY (quiz_id) REFERENCES quizzes(quiz_id)
            )
            """
        )

        practice_columns = _table_columns(conn, "practice_quizzes")
        if "user_id" not in practice_columns:
            conn.execute(
                "ALTER TABLE practice_quizzes ADD COLUMN user_id TEXT"
            )

        if "full_review" not in practice_columns:
            conn.execute(
                "ALTER TABLE practice_quizzes ADD COLUMN full_review TEXT"
            )

        # 将旧的 session_quizzes 记录迁移为独立练习记录；可重复执行。
        conn.execute(
            """
            INSERT INTO practice_quizzes (
                practice_id, quiz_id, source_session_id, status,
                student_answer, correct, feedback, created_at,
                answered_at, deleted_at
            )
            SELECT
                'legacy-' || sq.session_id || '-' || sq.quiz_id,
                sq.quiz_id,
                sq.session_id,
                sq.status,
                sq.student_answer,
                sq.correct,
                sq.feedback,
                sq.created_at,
                sq.answered_at,
                sq.deleted_at
            FROM session_quizzes AS sq
            WHERE 1 = 1
            ON CONFLICT (quiz_id) DO NOTHING
            """
        )

        # 兼容本次改造前已经生成、只写入会话历史的完整讲评。
        # 旧记录导入练习列表后，将历史中的 marker/助手回复回填到练习表；
        # WHERE full_review IS NULL 使这段迁移可重复执行且不会覆盖新内容。
        legacy_review_sessions = conn.execute(
            """
            SELECT session_id, user_id, history_json
            FROM sessions
            WHERE history_json LIKE '%YUNSTACK_FULL_REVIEW:%'
            """
        ).fetchall()
        marker_prefix = "[[YUNSTACK_FULL_REVIEW:"
        for session_row in legacy_review_sessions:
            try:
                history = json.loads(session_row["history_json"])
            except (TypeError, json.JSONDecodeError):
                continue
            for index, message in enumerate(history[:-1]):
                if message.get("role") != "user":
                    continue
                content = (message.get("content") or "").lstrip()
                if not content.startswith(marker_prefix):
                    continue
                marker_end = content.find("]]", len(marker_prefix))
                if marker_end < 0:
                    continue
                quiz_id = content[len(marker_prefix):marker_end].strip()
                assistant_message = history[index + 1]
                if not quiz_id or assistant_message.get("role") != "assistant":
                    continue
                review_text = (assistant_message.get("content") or "").strip()
                if not review_text:
                    continue
                # Avoid ``? IS NULL``: PostgreSQL cannot infer the type of a
                # parameter used only in a NULL check (psycopg raises
                # IndeterminateDatatype). Select the portable predicate in Python.
                user_id = session_row["user_id"]
                if user_id is None:
                    conn.execute(
                        """
                        UPDATE practice_quizzes
                        SET full_review = ?
                        WHERE quiz_id = ?
                          AND full_review IS NULL
                          AND user_id IS NULL
                        """,
                        (review_text, quiz_id),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE practice_quizzes
                        SET full_review = ?
                        WHERE quiz_id = ?
                          AND full_review IS NULL
                          AND user_id = ?
                        """,
                        (review_text, quiz_id, user_id),
                    )

class SQLiteSessionRepository:
    """将 SessionState 保存到 SQLite，并按用户隔离会话。"""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path or default_database_path())
        initialize_database(self.database_path)

    def get(self, session_id: str, user_id: str | None = None) -> SessionState | None:
        """读取会话；提供 user_id 时必须同时匹配会话归属。"""
        sql = """
            SELECT session_id, user_id, active_quiz_id, history_json,
                   summary, summary_message_count
            FROM sessions
            WHERE session_id = ?
              AND deleted_at IS NULL
        """
        params: list[str] = [session_id]
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)

        with connection(self.database_path) as conn:
            row = conn.execute(sql, tuple(params)).fetchone()

        if row is None:
            return None

        history_data = json.loads(row["history_json"])
        return SessionState(
            session_id=row["session_id"],
            user_id=row["user_id"],
            active_quiz_id=row["active_quiz_id"],
            history=[ChatMessage.model_validate(item) for item in history_data],
            summary=row["summary"],
            summary_message_count=row["summary_message_count"],
        )

    def get_latest(self, user_id: str | None = None) -> SessionState | None:
        """读取指定用户最近更新且至少有一轮对话的会话。"""
        sql = """
            SELECT session_id
            FROM sessions
            WHERE history_json <> '[]'
              AND deleted_at IS NULL
        """
        params: list[str] = []
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)
        sql += " ORDER BY updated_at DESC, session_id DESC LIMIT 1"

        with connection(self.database_path) as conn:
            row = conn.execute(sql, tuple(params)).fetchone()
        if row is None:
            return None
        return self.get(row["session_id"], user_id=user_id)

    def list_recent(self, limit: int = 30, user_id: str | None = None) -> list[SessionListItem]:
        """按更新时间倒序读取指定用户的会话摘要。"""
        sql = """
            SELECT session_id, history_json, updated_at
            FROM sessions
            WHERE history_json <> '[]'
              AND deleted_at IS NULL
        """
        params: list[str | int] = []
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)
        sql += " ORDER BY updated_at DESC, session_id DESC LIMIT ?"
        params.append(limit)

        with connection(self.database_path) as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()

        items: list[SessionListItem] = []
        for row in rows:
            history = json.loads(row["history_json"])
            first_user_message = next(
                (item.get("content", "").strip() for item in history if item.get("role") == "user"),
                "新对话",
            )
            last_message = history[-1].get("content", "").strip() if history else ""
            items.append(SessionListItem(
                session_id=row["session_id"],
                title=first_user_message[:40] + ("…" if len(first_user_message) > 40 else ""),
                preview=last_message[:120] + ("…" if len(last_message) > 120 else ""),
                updated_at=row["updated_at"],
                message_count=len(history),
            ))
        return items

    def save(self, session: SessionState, user_id: str | None = None) -> None:
        """保存会话；首次插入时写入归属，更新时不允许改变归属。"""
        owner_id = user_id if user_id is not None else session.user_id
        history_json = json.dumps(
            [message.model_dump(mode="json") for message in session.history],
            ensure_ascii=False,
        )
        with connection(self.database_path) as conn:
            existing = conn.execute(
                """
                SELECT user_id, deleted_at
                FROM sessions
                WHERE session_id = ?
                """,
                (session.session_id,),
            ).fetchone()
            if (
                existing is not None
                and existing["deleted_at"] is None
                and existing["user_id"] != owner_id
            ):
                raise PermissionError("不能写入其他用户的会话。")

            conn.execute(
                """
                INSERT INTO sessions (
                    session_id, user_id, active_quiz_id, history_json,
                    summary, summary_message_count
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    active_quiz_id = excluded.active_quiz_id,
                    history_json = excluded.history_json,
                    summary = excluded.summary,
                    summary_message_count = excluded.summary_message_count,
                    updated_at = strftime('%Y-%m-%d %H:%M:%f', 'now')
                WHERE sessions.deleted_at IS NULL
                """,
                (
                    session.session_id,
                    owner_id,
                    session.active_quiz_id,
                    history_json,
                    session.summary,
                    session.summary_message_count,
                ),
            )

    def soft_delete(self, session_id: str, user_id: str | None = None) -> bool:
        """软删除指定用户自己的会话。"""
        sql = """
            UPDATE sessions
            SET deleted_at = strftime('%Y-%m-%d %H:%M:%f', 'now')
            WHERE session_id = ?
              AND deleted_at IS NULL
        """
        params: list[str] = [session_id]
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)
        with connection(self.database_path) as conn:
            cursor = conn.execute(sql, tuple(params))
        return cursor.rowcount > 0


class SQLiteQuizRepository:
    """将 CourseQuizDraft 保存到 SQLite。"""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path or default_database_path())
        initialize_database(self.database_path)

    def get(self, quiz_id: str) -> CourseQuizDraft | None:
        """按题目编号读取题目；不存在时返回 None。"""
        with connection(self.database_path) as conn:
            row = conn.execute(
                """
                SELECT
                    question_type,
                    question,
                    options_json,
                    reference_answer,
                    explanation
                FROM quizzes
                WHERE quiz_id = ?
                """,
                (quiz_id,),
            ).fetchone()

        if row is None:
            return None

        options = (
            json.loads(row["options_json"])
            if row["options_json"] is not None
            else None
        )

        return CourseQuizDraft(
            question_type=row["question_type"],
            question=row["question"],
            options=options,
            reference_answer=row["reference_answer"],
            explanation=row["explanation"],
        )

    def save(self, quiz_id: str, quiz: CourseQuizDraft) -> None:
        """保存题目及其标准答案。"""
        options_json = (
            json.dumps(quiz.options, ensure_ascii=False)
            if quiz.options is not None
            else None
        )

        with connection(self.database_path) as conn:
            conn.execute(
                """
                INSERT INTO quizzes (
                    quiz_id,
                    question_type,
                    question,
                    options_json,
                    reference_answer,
                    explanation
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(quiz_id) DO UPDATE SET
                    question_type = excluded.question_type,
                    question = excluded.question,
                    options_json = excluded.options_json,
                    reference_answer = excluded.reference_answer,
                    explanation = excluded.explanation
                """,
                (
                    quiz_id,
                    quiz.question_type,
                    quiz.question,
                    options_json,
                    quiz.reference_answer,
                    quiz.explanation,
                ),
            )

class SQLiteSessionQuizRepository:
    """保存会话生成过的全部题目及公开答题状态。"""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path or default_database_path())
        initialize_database(self.database_path)

    def add(self, session_id: str, quiz_id: str) -> None:
        with connection(self.database_path) as conn:
            conn.execute(
                """
                INSERT INTO session_quizzes (session_id, quiz_id)
                VALUES (?, ?)
                ON CONFLICT(session_id, quiz_id) DO UPDATE SET
                    deleted_at = NULL
                """,
                (session_id, quiz_id),
            )

    def list_by_session(self, session_id: str) -> list[SessionQuizItem]:
        with connection(self.database_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    sq.session_id,
                    sq.quiz_id,
                    q.question_type,
                    q.question,
                    q.options_json,
                    sq.status,
                    sq.student_answer,
                    sq.correct,
                    sq.feedback,
                    sq.created_at,
                    sq.answered_at
                FROM session_quizzes AS sq
                JOIN quizzes AS q ON q.quiz_id = sq.quiz_id
                WHERE sq.session_id = ?
                  AND sq.deleted_at IS NULL
                ORDER BY sq.created_at ASC, sq.quiz_id ASC
                """,
                (session_id,),
            ).fetchall()

        items: list[SessionQuizItem] = []
        for row in rows:
            options = (
                json.loads(row["options_json"])
                if row["options_json"] is not None
                else None
            )
            items.append(
                SessionQuizItem(
                    session_id=row["session_id"],
                    quiz_id=row["quiz_id"],
                    question_type=row["question_type"],
                    question=row["question"],
                    options=options,
                    status=row["status"],
                    student_answer=row["student_answer"],
                    correct=(
                        None
                        if row["correct"] is None
                        else bool(row["correct"])
                    ),
                    feedback=row["feedback"],
                    created_at=row["created_at"],
                    answered_at=row["answered_at"],
                )
            )
        return items

    def list_all(self) -> list[SessionQuizItem]:
        """返回所有会话中未软删除的练习题，最新生成的排在前面。"""
        with connection(self.database_path) as conn:
            rows = conn.execute(
                """
                SELECT
                    sq.session_id,
                    sq.quiz_id,
                    q.question_type,
                    q.question,
                    q.options_json,
                    sq.status,
                    sq.student_answer,
                    sq.correct,
                    sq.feedback,
                    sq.created_at,
                    sq.answered_at
                FROM session_quizzes AS sq
                JOIN quizzes AS q ON q.quiz_id = sq.quiz_id
                WHERE sq.deleted_at IS NULL
                ORDER BY sq.created_at DESC, sq.quiz_id DESC
                """
            ).fetchall()

        items: list[SessionQuizItem] = []
        for row in rows:
            options = (
                json.loads(row["options_json"])
                if row["options_json"] is not None
                else None
            )
            items.append(
                SessionQuizItem(
                    session_id=row["session_id"],
                    quiz_id=row["quiz_id"],
                    question_type=row["question_type"],
                    question=row["question"],
                    options=options,
                    status=row["status"],
                    student_answer=row["student_answer"],
                    correct=(
                        None
                        if row["correct"] is None
                        else bool(row["correct"])
                    ),
                    feedback=row["feedback"],
                    created_at=row["created_at"],
                    answered_at=row["answered_at"],
                )
            )
        return items

    def update_grade(
        self,
        session_id: str,
        quiz_id: str,
        *,
        status: str,
        student_answer: str,
        correct: bool,
        feedback: str | None,
    ) -> None:
        with connection(self.database_path) as conn:
            cursor = conn.execute(
                """
                UPDATE session_quizzes
                SET
                    status = ?,
                    student_answer = ?,
                    correct = ?,
                    feedback = ?,
                    answered_at = strftime('%Y-%m-%d %H:%M:%f', 'now')
                WHERE session_id = ?
                  AND quiz_id = ?
                  AND deleted_at IS NULL
                """,
                (
                    status,
                    student_answer,
                    1 if correct else 0,
                    feedback,
                    session_id,
                    quiz_id,
                ),
            )
        if cursor.rowcount == 0:
            raise ValueError("题目不属于当前会话，或题目已经被删除。")

    def soft_delete(self, session_id: str, quiz_id: str) -> bool:
        with connection(self.database_path) as conn:
            cursor = conn.execute(
                """
                UPDATE session_quizzes
                SET deleted_at = strftime('%Y-%m-%d %H:%M:%f', 'now')
                WHERE session_id = ?
                  AND quiz_id = ?
                  AND deleted_at IS NULL
                """,
                (session_id, quiz_id),
            )
        return cursor.rowcount > 0


class SQLitePracticeQuizRepository:
    """保存跨聊天会话的独立课程练习记录。"""

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.database_path = Path(database_path or default_database_path())
        initialize_database(self.database_path)

    @staticmethod
    def _to_item(row: Any) -> PracticeQuizItem:
        options = (
            json.loads(row["options_json"])
            if row["options_json"] is not None
            else None
        )
        return PracticeQuizItem(
            practice_id=row["practice_id"],
            user_id=row["user_id"],
            source_session_id=row["source_session_id"],
            quiz_id=row["quiz_id"],
            question_type=row["question_type"],
            question=row["question"],
            options=options,
            status=row["status"],
            student_answer=row["student_answer"],
            correct=None if row["correct"] is None else bool(row["correct"]),
            feedback=row["feedback"],
            full_review=row["full_review"],
            created_at=row["created_at"],
            answered_at=row["answered_at"],
        )

    @staticmethod
    def _select_sql() -> str:
        return """
            SELECT
                pq.practice_id,
                pq.user_id,
                pq.quiz_id,
                pq.source_session_id,
                q.question_type,
                q.question,
                q.options_json,
                pq.status,
                pq.student_answer,
                pq.correct,
                pq.feedback,
                pq.full_review,
                pq.created_at,
                pq.answered_at
            FROM practice_quizzes AS pq
            JOIN quizzes AS q ON q.quiz_id = pq.quiz_id
        """

    def create(
        self,
        practice_id: str,
        quiz_id: str,
        *,
        source_session_id: str | None = None,
        user_id: str | None = None,
    ) -> None:
        with connection(self.database_path) as conn:
            conn.execute(
                """
                INSERT INTO practice_quizzes (
                    practice_id, user_id, quiz_id, source_session_id
                ) VALUES (?, ?, ?, ?)
                ON CONFLICT(quiz_id) DO UPDATE SET
                    source_session_id = COALESCE(
                        practice_quizzes.source_session_id,
                        excluded.source_session_id
                    ),
                    user_id = COALESCE(practice_quizzes.user_id, excluded.user_id),
                    deleted_at = NULL
                """,
                (practice_id, user_id, quiz_id, source_session_id),
            )

    def list_all(self, user_id: str | None = None) -> list[PracticeQuizItem]:
        sql = self._select_sql() + " WHERE pq.deleted_at IS NULL"
        params: tuple[str, ...] = ()
        if user_id is not None:
            sql += " AND pq.user_id = ?"
            params = (user_id,)
        sql += " ORDER BY pq.created_at DESC, pq.practice_id DESC"
        with connection(self.database_path) as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._to_item(row) for row in rows]

    def get(self, practice_id: str, user_id: str | None = None) -> PracticeQuizItem | None:
        sql = self._select_sql() + " WHERE pq.practice_id = ? AND pq.deleted_at IS NULL"
        params: tuple[str, ...] = (practice_id,)
        if user_id is not None:
            sql += " AND pq.user_id = ?"
            params += (user_id,)
        with connection(self.database_path) as conn:
            row = conn.execute(sql, params).fetchone()
        return None if row is None else self._to_item(row)

    def get_by_quiz_id(self, quiz_id: str, user_id: str | None = None) -> PracticeQuizItem | None:
        sql = self._select_sql() + " WHERE pq.quiz_id = ? AND pq.deleted_at IS NULL"
        params: tuple[str, ...] = (quiz_id,)
        if user_id is not None:
            sql += " AND pq.user_id = ?"
            params += (user_id,)
        with connection(self.database_path) as conn:
            row = conn.execute(sql, params).fetchone()
        return None if row is None else self._to_item(row)

    def update_grade(
        self,
        practice_id: str,
        *,
        status: str,
        student_answer: str,
        correct: bool,
        feedback: str | None,
        user_id: str | None = None,
    ) -> None:
        sql = """
            UPDATE practice_quizzes
            SET status = ?, student_answer = ?, correct = ?, feedback = ?,
                answered_at = strftime('%Y-%m-%d %H:%M:%f', 'now')
            WHERE practice_id = ? AND deleted_at IS NULL
        """
        params: list[str | int] = [
            status, student_answer, 1 if correct else 0, feedback, practice_id,
        ]
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)
        with connection(self.database_path) as conn:
            cursor = conn.execute(sql, tuple(params))
        if cursor.rowcount == 0:
            raise ValueError("练习记录不存在，或练习已经被删除。")

    def update_grade_by_quiz_id(
        self,
        quiz_id: str,
        *,
        status: str,
        student_answer: str,
        correct: bool,
        feedback: str | None,
        user_id: str | None = None,
    ) -> None:
        item = self.get_by_quiz_id(quiz_id, user_id=user_id)
        if item is None:
            raise ValueError("题目还没有对应的练习记录。")
        self.update_grade(
            item.practice_id,
            status=status,
            student_answer=student_answer,
            correct=correct,
            feedback=feedback,
            user_id=user_id,
        )

    def update_full_review(
        self,
        quiz_id: str,
        full_review: str,
        user_id: str | None = None,
    ) -> None:
        """保存完整讲评；按 quiz_id + user_id 更新，避免跨用户写入。"""
        sql = """
            UPDATE practice_quizzes
            SET full_review = ?
            WHERE quiz_id = ? AND deleted_at IS NULL
        """
        params: list[str] = [full_review, quiz_id]
        if user_id is not None:
            sql += " AND user_id = ?"
            params.append(user_id)
        with connection(self.database_path) as conn:
            cursor = conn.execute(sql, tuple(params))
        if cursor.rowcount == 0:
            raise ValueError("练习记录不存在，或练习已经被删除。")

    def soft_delete(self, practice_id: str, user_id: str | None = None) -> bool:
        sql = """
            UPDATE practice_quizzes
            SET deleted_at = strftime('%Y-%m-%d %H:%M:%f', 'now')
            WHERE practice_id = ? AND deleted_at IS NULL
        """
        params: tuple[str, ...] = (practice_id,)
        if user_id is not None:
            sql += " AND user_id = ?"
            params += (user_id,)
        with connection(self.database_path) as conn:
            cursor = conn.execute(sql, params)
        return cursor.rowcount > 0

