"""把现有 Agent 和课程问答实现适配成统一 Capability 接口。"""

import logging
from contextlib import aclosing
from typing import AsyncGenerator

from app.agent.capabilities import (
    CapabilityInternalError,
    CapabilityUpstreamError,
)
from app.agent.core import AgentServiceError, YunStackAgent
from app.agent.course_answer import CourseAnswerError, CourseRunner
from app.schema import (
    ChatMessage,
    ChatResponse,
    CourseQuizDraft,
    TurnDecision,
)


logger = logging.getLogger(__name__)


class AgentCapabilityService:
    """为意图识别、普通聊天和文本生成提供统一异常边界。"""

    def __init__(self, agent: YunStackAgent) -> None:
        self._agent = agent

    async def aparse_turn(
        self,
        message: str,
        active_quiz: CourseQuizDraft | None,
        history: list[ChatMessage] | None = None,
    ) -> TurnDecision:
        try:
            return await self._agent.aparse_turn(
                message=message,
                active_quiz=active_quiz,
                history=history,
            )
        except AgentServiceError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("意图识别 Capability 执行失败")
            raise CapabilityInternalError(
                "意图识别服务内部错误，请稍后重试。"
            ) from e

    async def areply(
        self,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> str:
        try:
            return await self._agent.areply(message=message, history=history)
        except AgentServiceError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("普通聊天 Capability 执行失败")
            raise CapabilityInternalError(
                "聊天服务内部错误，请稍后重试。"
            ) from e

    async def areply_stream(
        self,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> AsyncGenerator[str, None]:
        try:
            async with aclosing(self._agent.areply_stream(message=message, history=history)) as stream:
                async for part in stream:
                    yield part
        except AgentServiceError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("普通聊天流式 Capability 执行失败")
            raise CapabilityInternalError(
                "聊天服务内部错误，请稍后重试。"
            ) from e

    def generate_text(
        self,
        system_prompt: str,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> str:
        try:
            return self._agent.ask_model(
                system_prompt=system_prompt,
                message=message,
                history=history,
            )
        except AgentServiceError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("文本生成 Capability 执行失败")
            raise CapabilityInternalError(
                "文本生成服务内部错误，请稍后重试。"
            ) from e

    async def agenerate_text(
        self,
        system_prompt: str,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> str:
        try:
            return await self._agent.aask_model(
                system_prompt=system_prompt,
                message=message,
                history=history,
            )
        except AgentServiceError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("文本生成 Capability 执行失败")
            raise CapabilityInternalError(
                "文本生成服务内部错误，请稍后重试。"
            ) from e


class CourseQuestionCapabilityService:
    """把 CourseRunner 的课程问答异常转换成 Capability 异常。"""

    def __init__(self, course_runner: CourseRunner) -> None:
        self._course_runner = course_runner

    async def aanswer_events(
        self,
        question: str,
        history: list[ChatMessage] | None = None,
        initial_query: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        try:
            stream = self._course_runner.aanswer_events(
                question=question,
                history=history,
                initial_query=initial_query,
            )
            async with aclosing(stream):
                async for item in stream:
                    yield item
        except CourseAnswerError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("课程问答事件流 Capability 执行失败")
            raise CapabilityInternalError(
                "课程问答服务内部错误，请稍后重试。"
            ) from e

    async def aanswer(
        self,
        question: str,
        history: list[ChatMessage] | None = None,
        initial_query: str | None = None,
    ) -> ChatResponse:
        try:
            return await self._course_runner.aanswer(
                question=question,
                history=history,
                initial_query=initial_query,
            )
        except CourseAnswerError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("课程问答 Capability 执行失败")
            raise CapabilityInternalError(
                "课程问答服务内部错误，请稍后重试。"
            ) from e

    async def aexplain_wrong_answer(
        self,
        quiz: CourseQuizDraft,
        student_answer: str,
        history: list[ChatMessage] | None = None,
    ) -> ChatResponse:
        try:
            return await self._course_runner.aexplain_wrong_answer(
                quiz=quiz,
                student_answer=student_answer,
                history=history,
            )
        except CourseAnswerError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("错题讲评 Capability 执行失败")
            raise CapabilityInternalError(
                "错题讲评服务内部错误，请稍后重试。"
            ) from e

    async def aexplain_wrong_answer_full(
        self,
        quiz: CourseQuizDraft,
        student_answer: str,
        history: list[ChatMessage] | None = None,
    ) -> ChatResponse:
        try:
            return await self._course_runner.aexplain_wrong_answer_full(
                quiz=quiz,
                student_answer=student_answer,
                history=history,
            )
        except CourseAnswerError as e:
            raise CapabilityUpstreamError(str(e)) from e
        except Exception as e:
            logger.exception("错题完整讲评 Capability 执行失败")
            raise CapabilityInternalError(
                "错题完整讲评服务内部错误，请稍后重试。"
            ) from e
