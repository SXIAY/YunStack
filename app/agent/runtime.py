"""Agent 单回合运行控制。

Runtime 只负责会话、意图分派和状态更新：业务能力通过 Capability 调用，
状态通过 Repository 存取，不直接依赖具体 Agent、存储实现或 HTTP 框架。
"""

import asyncio
import json
import logging
import re
import time
from contextlib import aclosing
from dataclasses import dataclass
from typing import AsyncGenerator
from uuid import uuid4
from weakref import WeakValueDictionary

from app.agent.capabilities import (
    AgentCapabilities,
    CapabilityError,
    CapabilityNotFoundError,
    CapabilityValidationError,
)
from app.agent.repositories import (
    PracticeQuizRepository,
    QuizRepository,
    SessionQuizRepository,
    SessionRepository,
)
from app.schema import (
    ChatMessage,
    ChatResponse,
    CourseQuizDraft,
    CourseQuizGradeRequest,
    CourseQuizRequest,
    SessionState,
    TurnDecision,
)


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _FullReviewRequest:
    """前端内部讲评请求的最小结构。"""

    quiz_id: str
    student_answer: str | None = None


_FULL_REVIEW_PATTERN = re.compile(
    r"\A[ \t]*\[\[YUNSTACK_FULL_REVIEW:(?P<quiz_id>[^\]\s]+)\]\]"
)
_STUDENT_ANSWER_PATTERN = re.compile(
    r"^学生答案：(?P<answer>.*?)(?=^\s*系统判定的正确答案：|\Z)",
    re.MULTILINE | re.DOTALL,
)


class AgentRuntime:
    """管理一次完整的聊天回合。"""

    def __init__(
        self,
        *,
        capabilities: AgentCapabilities,
        quiz_repository: QuizRepository,
        session_repository: SessionRepository,
        session_quiz_repository: SessionQuizRepository,
        practice_quiz_repository: PracticeQuizRepository | None = None,
        max_history_messages: int = 10,
    ) -> None:
        self.capabilities = capabilities
        self.quiz_repository = quiz_repository
        self.session_repository = session_repository
        self.session_quiz_repository = session_quiz_repository
        self.practice_quiz_repository = practice_quiz_repository
        self.max_history_messages = max_history_messages

        # 只串行化同一会话的写入，防止两个请求用旧快照相互覆盖。
        # 不同会话互不等待；最后一个使用者离开后，锁可以被回收。
        self._session_locks: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()

    def _session_lock(self, session_id: str) -> asyncio.Lock:
        lock = self._session_locks.get(session_id)
        if lock is None:
            lock = asyncio.Lock()
            self._session_locks[session_id] = lock
        return lock

    @staticmethod
    def _parse_full_review_request(message: str) -> _FullReviewRequest | None:
        """识别前端的内部讲评标记，不调用模型做第二次意图识别。"""
        marker = _FULL_REVIEW_PATTERN.match(message)
        if marker is None:
            return None

        answer_match = _STUDENT_ANSWER_PATTERN.search(message)
        answer = answer_match.group("answer").strip() if answer_match else None
        return _FullReviewRequest(
            quiz_id=marker.group("quiz_id").strip(),
            student_answer=answer or None,
        )

    def _load_session(
        self,
        current_session_id: str,
        *,
        create_if_missing: bool,
        user_id: str | None = None,
    ) -> tuple[SessionState, CourseQuizDraft | None]:
        session = self.session_repository.get(current_session_id, user_id=user_id)

        if session is None and not create_if_missing:
            raise CapabilityNotFoundError(
                "找不到该会话，或该会话已经被删除。"
            )

        if session is None:
            session = SessionState(session_id=current_session_id, user_id=user_id)
            self.session_repository.save(session, user_id=user_id)

            print("-" * 40)
            print(f"第一次创建的session_id: {current_session_id}")
            print("-" * 40)
            print("-" * 40)
            print(f"第一次创建的session: {session}")
            print("-" * 40)

        # 2. 找到会话当前指向的题
        active_quiz_id = session.active_quiz_id
        active_quiz = None

        if active_quiz_id is not None:
            active_quiz = self.quiz_repository.get(active_quiz_id)

            # 兼容改造前已经生成、但还没有 session_quizzes 关联记录的题目。
            if active_quiz is not None:
                self.session_quiz_repository.add(
                    session_id=session.session_id,
                    quiz_id=active_quiz_id,
                )

            # 服务重启或题号失效时，清除无效状态。
            if active_quiz is None:
                session.active_quiz_id = None
                self.session_repository.save(session, user_id=user_id)

            print("-" * 40)
            print(f"active_quiz: {active_quiz}")
            print("-" * 40)

        return session, active_quiz

    async def _decide(
        self, message: str, session: SessionState, active_quiz: CourseQuizDraft | None,
    ) -> TurnDecision:
        stage_started = time.perf_counter()
        decision = await self.capabilities.intent.aparse_turn(
            message,
            active_quiz,
            history=self._history_for_model(session),
        )
        logger.info(
            "agent_timing stage=intent_parse duration_ms=%.1f intent=%s",
            (time.perf_counter() - stage_started) * 1000,
            decision.intent,
        )
        return decision

    async def astream_chat(
        self,
        message: str,
        session_id: str | None,
        user_id: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        """逐步输出真实执行状态；普通聊天逐段输出，课程问答返回完整正文。"""
        provided_session_id = (session_id or "").strip()
        current_session_id = provided_session_id or str(uuid4())
        async with self._session_lock(current_session_id):
            session, active_quiz = self._load_session(
                current_session_id,
                create_if_missing=not bool(provided_session_id),
                user_id=user_id,
            )
            # 检查历史是否达到摘要阈值
            await self.maybe_update_summary(session)
            yield {"event": "session", "session_id": current_session_id}

            # 完整讲评是前端明确发出的内部请求：先处理它，不能让普通意图
            # 识别把它误判成 course_question，也不需要再调用一次意图模型。
            full_review = self._parse_full_review_request(message)
            if full_review is not None:
                yield {
                    "event": "status",
                    "stage": "review",
                    "state": "running",
                    "message": "正在生成错题完整讲评...",
                }

                if self.practice_quiz_repository is not None:
                    practice_item = self.practice_quiz_repository.get_by_quiz_id(
                        full_review.quiz_id,
                        user_id=user_id,
                    )
                    if practice_item is None:
                        raise CapabilityNotFoundError(
                            "找不到该练习记录，或练习不属于当前用户。"
                        )
                else:
                    practice_item = None

                quiz = self.quiz_repository.get(full_review.quiz_id)
                if quiz is None:
                    raise CapabilityNotFoundError("找不到需要讲评的题目。")

                # 完整讲评是幂等资源：只要数据库已经保存，就直接返回，
                # 不再次调用模型。这样切换题目、刷新页面都不会重新生成。
                if practice_item is not None and practice_item.full_review:
                    yield {
                        "event": "status",
                        "stage": "review",
                        "state": "completed",
                        "message": "已读取保存的错题完整讲评",
                    }
                    yield {"event": "token", "text": practice_item.full_review}
                    yield {"event": "done"}
                    return

                if practice_item is not None:
                    if (
                        practice_item.status != "answered_wrong"
                        and practice_item.correct is not False
                    ):
                        raise CapabilityValidationError(
                            "只有已经判错的题目才能生成错题完整讲评。"
                        )
                    student_answer = (
                        practice_item.student_answer or ""
                    ).strip()
                else:
                    student_answer = ""

                # 旧数据可能没有保存 student_answer，才回退到前端请求中的值；
                # 新数据始终以数据库里的答题记录为准，避免客户端篡改答案。
                if not student_answer:
                    student_answer = (full_review.student_answer or "").strip()
                if not student_answer:
                    raise CapabilityValidationError(
                        "找不到这道题的学生答案，无法生成完整讲评。"
                    )

                response = await self.capabilities.course_question.aexplain_wrong_answer_full(
                    quiz=quiz,
                    student_answer=student_answer,
                    history=self._history_for_model(session),
                )
                if not response.reply.strip():
                    raise CapabilityError("错题完整讲评返回了空内容。")

                # 模型成功返回后立即持久化。之后的请求会命中上面的缓存分支。
                if self.practice_quiz_repository is not None:
                    self.practice_quiz_repository.update_full_review(
                        full_review.quiz_id,
                        response.reply,
                        user_id=user_id,
                    )

                # 保存内部请求和讲评结果，刷新会话时由前端 quiz-state.ts
                # 根据标记重新挂回对应题目的完整讲评，不把内部请求显示到聊天框。
                self._append_history(
                    session=session,
                    user_message=message,
                    assistant_message=response.reply,
                )
                self.session_repository.save(session, user_id=user_id)

                yield {
                    "event": "status",
                    "stage": "review",
                    "state": "completed",
                    "message": "错题完整讲评已生成",
                }
                yield {"event": "token", "text": response.reply}
                if response.sources:
                    yield {"event": "sources", "sources": response.sources}
                yield {"event": "done"}
                return

            yield {
                "event": "status",
                "stage": "intent",
                "state": "running",
                "message": "正在理解你的问题...",
            }
            decision = await self._decide(message, session, active_quiz)
            yield {
                "event": "status",
                "stage": "intent",
                "state": "completed",
                "message": "已理解你的问题",
            }

            if decision.intent == "chat":
                print("-" * 40)
                print(f"decision: {decision}")
                print("-" * 40)

                stage_started = time.perf_counter()
                parts: list[str] = []
                yield {
                    "event": "status",
                    "stage": "answering",
                    "state": "running",
                    "message": "正在生成回答...",
                }
                stream = self.capabilities.chat.areply_stream(message, history=session.history)
                async with aclosing(stream):
                    async for part in stream:
                        parts.append(part)
                        yield {"event": "token", "text": part}

                full_reply = "".join(parts)
                if not full_reply.strip():
                    raise CapabilityError("模型服务返回了空内容，请稍后重试。")
                yield {
                    "event": "status",
                    "stage": "answering",
                    "state": "completed",
                    "message": "回答已生成",
                }

                # 完整生成成功后才记录本轮，异常或中断不保存半截回答。
                self._append_history(
                    session=session,
                    user_message=message,
                    assistant_message=full_reply,
                )
                self.session_repository.save(session, user_id=user_id)
                logger.info(
                    "agent_timing stage=plain_chat_total duration_ms=%.1f",
                    (time.perf_counter() - stage_started) * 1000,
                )
            elif decision.intent == "course_question":
                print("-" * 40)
                print(f"decision: {decision}")
                print("-" * 40)

                response: ChatResponse | None = None
                stream = self.capabilities.course_question.aanswer_events(
                    question=message,
                    history=session.history,
                    initial_query=(decision.query or "").strip() or None,
                )
                async with aclosing(stream):
                    async for item in stream:
                        if item["event"] == "status":
                            yield item
                        elif item["event"] == "result":
                            response = item["response"]

                if response is None:
                    raise CapabilityError("课程问答没有返回最终结果。")

                # 完整生成成功后才保存历史，不重复调用 _execute_turn。
                self._append_history(
                    session=session,
                    user_message=message,
                    assistant_message=response.reply,
                )
                self.session_repository.save(session, user_id=user_id)
                if response.reply:
                    yield {"event": "token", "text": response.reply}
                if response.sources:
                    yield {"event": "sources", "sources": response.sources}

            elif decision.intent == "submit_answer" and session.active_quiz_id is not None and active_quiz is not None and (decision.answer or "").strip():
                # 答案先由 Python 判分，并立即通过独立 SSE 事件通知前端；
                # 错题讲评属于后续步骤，不阻塞判分结果的发送。
                answer = (decision.answer or "").strip()
                stage_started = time.perf_counter()
                try:
                    grade = self.capabilities.quiz.grade(
                        CourseQuizGradeRequest(
                            quiz_id=session.active_quiz_id,
                            answer=answer,
                        )
                    )
                except CapabilityError as error:
                    logger.info(
                        "agent_timing stage=quiz_grade outcome=error duration_ms=%.1f",
                        (time.perf_counter() - stage_started) * 1000,
                    )
                    yield {"event": "token", "text": str(error)}
                    self._append_history(
                        session=session,
                        user_message=message,
                        assistant_message=str(error),
                    )
                    self.session_repository.save(session, user_id=user_id)
                else:
                    logger.info(
                        "agent_timing stage=quiz_grade duration_ms=%.1f correct=%s",
                        (time.perf_counter() - stage_started) * 1000,
                        grade.correct,
                    )
                    yield {"event": "grade", "data": grade.model_dump()}

                    # 先保存“已答题”的状态，再生成可能较慢的错题讲评。
                    # 这样答对/答错的结果都不会因为讲评失败而丢失。
                    quiz_status = (
                        "answered_correct"
                        if grade.correct
                        else "answered_wrong"
                    )
                    self.session_quiz_repository.update_grade(
                        session_id=session.session_id,
                        quiz_id=grade.quiz_id,
                        status=quiz_status,
                        student_answer=answer,
                        correct=grade.correct,
                        feedback=None,
                    )
                    self._update_practice_grade(
                        quiz_id=grade.quiz_id,
                        status=quiz_status,
                        student_answer=answer,
                        correct=grade.correct,
                        feedback=None,
                        user_id=user_id,
                    )
                    if session.active_quiz_id == grade.quiz_id:
                        session.active_quiz_id = None
                    self.session_repository.save(session, user_id=user_id)

                    sources = None
                    if grade.correct:
                        reply = "答对了。"
                    else:
                        try:
                            feedback_started = time.perf_counter()
                            feedback = await self.capabilities.course_question.aexplain_wrong_answer(
                                quiz=active_quiz,
                                student_answer=answer,
                                history=session.history,
                            )
                            reply = feedback.reply
                            sources = feedback.sources
                            logger.info(
                                "agent_timing stage=wrong_answer_feedback duration_ms=%.1f",
                                (time.perf_counter() - feedback_started) * 1000,
                            )
                        except CapabilityError:
                            logger.info(
                                "agent_timing stage=wrong_answer_feedback outcome=error duration_ms=%.1f",
                                (time.perf_counter() - feedback_started) * 1000,
                            )
                            # 讲评失败不撤销已发送的判分结果。
                            reply = "这次没答对，错题讲评暂时不可用，请稍后再试。"

                    if reply:
                        yield {"event": "token", "text": reply}
                    if sources:
                        yield {"event": "sources", "sources": sources}

                    # 错题讲评完成后只补写公开 feedback；标准答案仍只在 quizzes 表中。
                    self.session_quiz_repository.update_grade(
                        session_id=session.session_id,
                        quiz_id=grade.quiz_id,
                        status=quiz_status,
                        student_answer=answer,
                        correct=grade.correct,
                        feedback=reply,
                    )
                    self._update_practice_grade(
                        quiz_id=grade.quiz_id,
                        status=quiz_status,
                        student_answer=answer,
                        correct=grade.correct,
                        feedback=reply,
                        user_id=user_id,
                    )

                    self._append_history(
                        session=session,
                        user_message=message,
                        assistant_message=reply,
                    )
                    self.session_repository.save(session, user_id=user_id)
            else:
                # 直接复用本轮会话和决策，不再读取一次会话或重复识别意图。
                result = await self._execute_turn(message, session, active_quiz, decision, user_id=user_id)

                # _execute_turn 已完成题目、练习记录和会话的持久化。
                # 出题时先发结构化题目，再发回复文字，避免先显示完成提示，
                # 用户点击进入练习时前端却还没有拿到题目数据。
                metadata = result.model_dump(
                    exclude={"reply", "sources", "session_id"},
                    exclude_none=True,
                )
                has_quizzes = result.quiz is not None or bool(result.quizzes)
                if metadata and has_quizzes:
                    yield {"event": "metadata", "data": metadata}

                if result.reply:
                    yield {"event": "token", "text": result.reply}
                if result.sources:
                    yield {"event": "sources", "sources": result.sources}

                # 非出题分支保留原来的事件顺序，避免影响判分等已有调用。
                if metadata and not has_quizzes:
                    yield {"event": "metadata", "data": metadata}

        yield {"event": "done"}

    async def ahandle_chat(
        self,
        message: str,
        session_id: str | None,
        decision: TurnDecision | None = None,
        user_id: str | None = None,
    ) -> ChatResponse:
        """普通接口仍返回完整 JSON，与流式入口共享会话锁和业务分派。"""
        provided_session_id = (session_id or "").strip()
        current_session_id = provided_session_id or str(uuid4())
        async with self._session_lock(current_session_id):
            session, active_quiz = self._load_session(
                current_session_id,
                create_if_missing=not bool(provided_session_id),
                user_id=user_id,
            )
            if decision is None:
                decision = await self._decide(message, session, active_quiz)
            return await self._execute_turn(
                message, session, active_quiz, decision, user_id=user_id
            )

    async def _execute_turn(
        self,
        message: str,
        session: SessionState,
        active_quiz: CourseQuizDraft | None,
        decision: TurnDecision,
        *,
        user_id: str | None = None,
    ) -> ChatResponse:
        active_quiz_id = session.active_quiz_id
        print("-" * 40)
        print(f"decision: {decision}")
        print("-" * 40)

        # 4. Python 根据意图执行固定业务
        if decision.intent == "submit_answer":
            answer = (decision.answer or "").strip()

            if active_quiz_id is None or active_quiz is None:
                result = ChatResponse(
                    reply="当前没有待答的题，先让我出一道题吧。",
                )
            elif not answer:
                result = ChatResponse(
                    reply="没有识别到你的答案，请再说一次。",
                )
            else:
                try:
                    stage_started = time.perf_counter()
                    grade = self.capabilities.quiz.grade(
                        CourseQuizGradeRequest(
                            quiz_id=active_quiz_id,
                            answer=answer,
                        )
                    )
                    logger.info(
                        "agent_timing stage=quiz_grade duration_ms=%.1f correct=%s",
                        (time.perf_counter() - stage_started) * 1000,
                        grade.correct,
                    )
                except CapabilityError as e:
                    logger.info(
                        "agent_timing stage=quiz_grade outcome=error duration_ms=%.1f",
                        (time.perf_counter() - stage_started) * 1000,
                    )
                    result = ChatResponse(reply=str(e))
                else:
                    if grade.correct:
                        result = ChatResponse(
                            reply="答对了。",
                            grade=grade,
                        )
                    else:
                        try:
                            stage_started = time.perf_counter()
                            feedback = await self.capabilities.course_question.aexplain_wrong_answer(
                                quiz=active_quiz,
                                student_answer=answer,
                                history=session.history,
                            )
                            logger.info(
                                "agent_timing stage=wrong_answer_feedback duration_ms=%.1f",
                                (time.perf_counter() - stage_started) * 1000,
                            )
                        except CapabilityError:
                            logger.info(
                                "agent_timing stage=wrong_answer_feedback outcome=error duration_ms=%.1f",
                                (time.perf_counter() - stage_started) * 1000,
                            )
                            # 讲评失败时仍然保留判分结果，不影响学生继续回答。
                            result = ChatResponse(
                                reply="这次没答对，可以再试一次。",
                                grade=grade,
                            )
                        else:
                            result = ChatResponse(
                                reply=feedback.reply,
                                sources=feedback.sources,
                                grade=grade,
                            )

        elif decision.intent == "generate_quiz":
            topic = (decision.topic or "").strip()
            question_type = decision.question_type or "single_choice"

            if not topic:
                result = ChatResponse(
                    reply="请告诉我你想练习哪个知识点。",
                )
            elif question_type == "short_answer":
                result = ChatResponse(
                    reply="简答题暂未开放，目前可以出单选、判断或填空题。",
                )
            else:
                stage_started = time.perf_counter()
                try:
                    quiz = await self.capabilities.quiz.agenerate(
                        CourseQuizRequest(
                            topic=topic,
                            question_type=question_type,
                            count=decision.count,
                            session_id=session.session_id,
                        ),
                        user_id=user_id,
                    )
                except CapabilityError:
                    logger.info(
                        "agent_timing stage=quiz_generation outcome=error duration_ms=%.1f",
                        (time.perf_counter() - stage_started) * 1000,
                    )
                    raise
                logger.info(
                    "agent_timing stage=quiz_generation duration_ms=%.1f",
                    (time.perf_counter() - stage_started) * 1000,
                )
                if isinstance(quiz, list):
                    first_quiz = quiz[0]
                    result = ChatResponse(
                        reply=first_quiz.question,
                        quiz=first_quiz,
                        quizzes=quiz,
                    )
                else:
                    result = ChatResponse(
                        reply=quiz.question,
                        quiz=quiz,
                    )

        elif decision.intent == "course_question":
            # 意图识别阶段提取的 query 直接作为固定课程检索流程的检索词。
            initial_query = (decision.query or "").strip() or None
            result = await self.capabilities.course_question.aanswer(
                question=message,
                history=session.history,
                initial_query=initial_query,
            )

        elif decision.intent == "chat":
            result = ChatResponse(
                reply=await self.capabilities.chat.areply(
                    message,
                    history=session.history,
                ),
            )

        else:
            # 当前只剩 clarify 会进入这里。
            result = ChatResponse(
                reply=(
                    "你是想提交当前题答案、出题，"
                    "还是询问课件知识？请再说具体一点。"
                ),
            )

        # 5. 保存本轮可见对话
        self._append_history(
            session=session,
            user_message=message,
            assistant_message=result.reply,
        )

        # 6. 保存本会话生成过的题目关联。
        generated_quizzes = result.quizzes or ([result.quiz] if result.quiz is not None else [])
        for generated_quiz in generated_quizzes:
            self.session_quiz_repository.add(
                session_id=session.session_id,
                quiz_id=generated_quiz.quiz_id,
            )

        # 7. 更新当前待答题状态。题目历史仍在 session_quizzes 中保留。
        if result.quiz is not None:
            session.active_quiz_id = result.quiz.quiz_id
        elif result.grade is not None:
            self.session_quiz_repository.update_grade(
                session_id=session.session_id,
                quiz_id=result.grade.quiz_id,
                status=(
                    "answered_correct"
                    if result.grade.correct
                    else "answered_wrong"
                ),
                student_answer=(decision.answer or "").strip(),
                correct=result.grade.correct,
                feedback=result.reply,
            )
            self._update_practice_grade(
                quiz_id=result.grade.quiz_id,
                status=(
                    "answered_correct"
                    if result.grade.correct
                    else "answered_wrong"
                ),
                student_answer=(decision.answer or "").strip(),
                correct=result.grade.correct,
                feedback=result.reply,
                user_id=user_id,
            )
            if result.grade.quiz_id == session.active_quiz_id:
                session.active_quiz_id = None

        # 7. 返回会话编号并保存最新状态
        result.session_id = session.session_id
        self.session_repository.save(session, user_id=user_id)

        print("-" * 40)
        print(f"返回的内容result: {result}")
        print("-" * 40)

        return result

    def _update_practice_grade(
        self,
        *,
        quiz_id: str,
        status: str,
        student_answer: str,
        correct: bool,
        feedback: str | None,
        user_id: str | None = None,
    ) -> None:
        """同步更新独立练习记录；没有新表记录时兼容旧数据。"""
        if self.practice_quiz_repository is None:
            return
        item = self.practice_quiz_repository.get_by_quiz_id(quiz_id, user_id=user_id)
        if item is None:
            return
        self.practice_quiz_repository.update_grade(
            item.practice_id,
            status=status,
            student_answer=student_answer,
            correct=correct,
            feedback=feedback,
            user_id=user_id,
        )

    def _append_history(
        self,
        *,
        session: SessionState,
        user_message: str,
        assistant_message: str,
    ) -> None:
        """保存本轮可见对话，并删除过旧的历史。"""
        session.history.extend(
            [
                ChatMessage(role="user", content=user_message[:4000]),
                ChatMessage(role="assistant", content=assistant_message[:4000]),
            ]
        )

    async def maybe_update_summary(self, session: SessionState) -> None:
        """历史过长时，将较早的消息压缩到会话摘要中。"""
        pending_count = len(session.history) - session.summary_message_count
        logger.info(
            "summary_check session_id=%s history_count=%d summarized_count=%d pending_count=%d",
            session.session_id,
            len(session.history),
            session.summary_message_count,
            pending_count,
        )

        # 已有摘要之后，每次触发都保留最近 20 条原始消息。
        # 第一次生成摘要前，先积累到 30 条未总结消息，避免太早总结。
        keep_messages = 20
        trigger_messages = 30

        # 未达到触发门槛时直接返回，避免后续引用尚未赋值的 summarize_count。
        if pending_count < trigger_messages:
            return

        # 从未总结的历史中选较早的一部分进行摘要，同时保留最近 20 条。
        # 按两条一组处理，避免把一轮对话拆成半轮。
        summarize_count = pending_count - keep_messages
        summarize_count -= summarize_count % 2
        if summarize_count <= 0:
            return

        end_index = session.summary_message_count + summarize_count
        messages_to_summarize = session.history[
            session.summary_message_count:end_index
        ]
        prompt = """
你负责更新一个聊天会话的长期摘要。

要求：
1. 只保留对后续交流有帮助的信息：用户目标、明确偏好、已完成的决定、待解决的问题。
2. 只总结对话里明确说过的事实，不要猜测、推断或编造。
3. 新摘要必须包含旧摘要中仍然有效的信息。
4. 如果新旧信息冲突，优先保留用户最近明确表达的信息。
5. 不要把题目的正确答案、当前判分状态等业务数据当作长期记忆。
6. 用简洁中文输出摘要，不要加标题、解释或 Markdown。
7. 摘要控制在 1500 字以内。
""".strip()

        content = {
            "旧摘要": session.summary,
            "新增历史": [
                {"role": item.role, "content": item.content}
                for item in messages_to_summarize
            ],
        }
        logger.info(
            "summary_generate session_id=%s summarize_count=%d",
            session.session_id,
            summarize_count,
        )
        try:
            new_summary = await self.capabilities.text_generation.agenerate_text(
                system_prompt=prompt,
                message=json.dumps(content, ensure_ascii=False),
            )
        except CapabilityError:
            # 摘要失败不能让本轮聊天失败，也不能移动进度标记。
            logger.exception("会话摘要生成失败，本轮继续使用已有历史")
            return

        new_summary = new_summary.strip()
        if not new_summary:
            logger.warning("模型返回空摘要，本轮不更新摘要")
            return

        session.summary = new_summary[:1500]
        session.summary_message_count = end_index
        logger.info(
            "summary_saved session_id=%s summary_message_count=%d",
            session.session_id,
            session.summary_message_count,
        )
        # 保存摘要和进度；history 原文仍然完整保留。
        self.session_repository.save(session, user_id=session.user_id)

    # 提供历史对话记录给模型
    def _history_for_model(self, session: SessionState) -> list[ChatMessage]:
        """组合摘要和未摘要的近期对话，作为模型上下文。"""

        if session.summary:
            # 摘要作为背景信息加入历史；完整原始对话仍在 SQLite 中。
            summary_message = ChatMessage(
                role="assistant",
                content=(
                    "【会话背景摘要，仅用于理解上下文，不代表本轮新回复】\n"
                    + session.summary
                ),
            )
            recent_history = session.history[-20:]
            return [summary_message, *recent_history]

        # 尚无摘要时，最多把最近 30 条消息传给模型。
        return session.history[-30:]

    
    

