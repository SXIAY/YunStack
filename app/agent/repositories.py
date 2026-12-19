"""会话与题目的存储接口及内存实现。"""

from typing import Protocol

from app.schema import CourseQuizDraft, PracticeQuizItem, SessionListItem, SessionQuizItem, SessionState


class SessionRepository(Protocol):
    """会话状态的存取接口。"""

    def get(self, session_id: str, user_id: str | None = None) -> SessionState | None:
        """按会话编号读取会话；不存在时返回 None。"""
        ...

    def get_latest(self, user_id: str | None = None) -> SessionState | None:
        """读取最近更新且至少有一轮对话的会话。"""
        ...

    def list_recent(self, limit: int = 30, user_id: str | None = None) -> list[SessionListItem]:
        """按更新时间倒序返回最近会话的摘要。"""
        ...

    def save(self, session: SessionState, user_id: str | None = None) -> None:
        """保存会话的最新完整状态。"""
        ...

    def soft_delete(self, session_id: str, user_id: str | None = None) -> bool:
        """软删除会话；删除成功返回 True。"""
        ...


class QuizRepository(Protocol):
    """题目草稿和标准答案的存取接口。"""

    def get(self, quiz_id: str) -> CourseQuizDraft | None:
        """按题目编号读取题目；不存在时返回 None。"""
        ...

    def save(self, quiz_id: str, quiz: CourseQuizDraft) -> None:
        """保存题目及其标准答案。"""
        ...


class SessionQuizRepository(Protocol):
    """保存题目与会话之间的关系，以及该题在会话中的答题状态。"""

    def add(self, session_id: str, quiz_id: str) -> None:
        ...

    def list_by_session(self, session_id: str) -> list[SessionQuizItem]:
        ...

    def list_all(self) -> list[SessionQuizItem]:
        """返回所有未删除的练习题，按创建时间倒序排列。"""
        ...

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
        ...

    def soft_delete(self, session_id: str, quiz_id: str) -> bool:
        ...


class PracticeQuizRepository(Protocol):
    """独立于聊天会话保存课程练习记录。"""

    def create(
        self,
        practice_id: str,
        quiz_id: str,
        *,
        source_session_id: str | None = None,
        user_id: str | None = None,
    ) -> None:
        ...

    def list_all(self, user_id: str | None = None) -> list[PracticeQuizItem]:
        ...

    def get(self, practice_id: str, user_id: str | None = None) -> PracticeQuizItem | None:
        ...

    def get_by_quiz_id(self, quiz_id: str, user_id: str | None = None) -> PracticeQuizItem | None:
        ...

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
        ...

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
        ...

    def update_full_review(
        self,
        quiz_id: str,
        full_review: str,
        user_id: str | None = None,
    ) -> None:
        """保存一道题的完整讲评，后续请求直接读取，不重复调用模型。"""
        ...

    def soft_delete(self, practice_id: str, user_id: str | None = None) -> bool:
        ...


class InMemorySessionRepository:
    """使用内存字典保存会话，适合当前单进程开发环境。"""

    def __init__(self) -> None:
        self._sessions: dict[str, SessionState] = {}
        self._deleted_session_ids: set[str] = set()

    def get(self, session_id: str, user_id: str | None = None) -> SessionState | None:
        if session_id in self._deleted_session_ids:
            return None
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if user_id is not None and session.user_id != user_id:
            return None

        # 返回快照，调用方必须显式 save 才能更新仓库。
        return session.model_copy(deep=True)

    def get_latest(self, user_id: str | None = None) -> SessionState | None:
        for session in reversed(list(self._sessions.values())):
            if session.session_id in self._deleted_session_ids:
                continue
            if user_id is not None and session.user_id != user_id:
                continue
            if session.history:
                return session.model_copy(deep=True)
        return None

    def list_recent(self, limit: int = 30, user_id: str | None = None) -> list[SessionListItem]:
        items: list[SessionListItem] = []
        for session in reversed(list(self._sessions.values())):
            if session.session_id in self._deleted_session_ids:
                continue
            if user_id is not None and session.user_id != user_id:
                continue
            if not session.history:
                continue
            first_user = next(
                (message.content.strip() for message in session.history if message.role == "user"),
                "新对话",
            )
            latest_message = session.history[-1].content.strip()
            items.append(SessionListItem(
                session_id=session.session_id,
                title=first_user[:40] + ("…" if len(first_user) > 40 else ""),
                preview=latest_message[:120] + ("…" if len(latest_message) > 120 else ""),
                message_count=len(session.history),
            ))
            if len(items) >= limit:
                break
        return items

    def save(self, session: SessionState, user_id: str | None = None) -> None:
        if session.session_id in self._deleted_session_ids:
            return
        owner_id = user_id if user_id is not None else session.user_id
        existing = self._sessions.get(session.session_id)
        if existing is not None and existing.user_id != owner_id:
            raise PermissionError("不能写入其他用户的会话。")
        session = session.model_copy(update={"user_id": owner_id})
        # 让字典顺序也反映最近更新顺序，便于内存实现与 SQLite 行为一致。
        self._sessions.pop(session.session_id, None)
        self._sessions[session.session_id] = session.model_copy(deep=True)

    def soft_delete(self, session_id: str, user_id: str | None = None) -> bool:
        session = self._sessions.get(session_id)
        if session is None or session_id in self._deleted_session_ids:
            return False
        if user_id is not None and session.user_id != user_id:
            return False
        self._deleted_session_ids.add(session_id)
        return True


class InMemoryQuizRepository:
    """使用内存字典保存题目，适合当前单进程开发环境。"""

    def __init__(self) -> None:
        self._quizzes: dict[str, CourseQuizDraft] = {}

    def get(self, quiz_id: str) -> CourseQuizDraft | None:
        quiz = self._quizzes.get(quiz_id)
        if quiz is None:
            return None

        # 返回快照，避免调用方直接修改仓库中的标准答案。
        return quiz.model_copy(deep=True)

    def save(self, quiz_id: str, quiz: CourseQuizDraft) -> None:
        self._quizzes[quiz_id] = quiz.model_copy(deep=True)
