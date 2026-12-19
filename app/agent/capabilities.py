"""Agent Runtime 可以使用的固定能力接口。"""

from dataclasses import dataclass
from typing import AsyncGenerator, Protocol

from app.schema import (
    ChatMessage,
    ChatResponse,
    CourseQuizDraft,
    CourseQuizGradeRequest,
    CourseQuizGradeResponse,
    CourseQuizRequest,
    CourseQuizResponse,
    TurnDecision,
)


class CapabilityError(RuntimeError):
    """Capability 业务异常基类。"""


class CapabilityValidationError(CapabilityError):
    """请求或业务数据不满足要求。"""


class CapabilityNotFoundError(CapabilityError):
    """请求的数据不存在。"""


class CapabilityResponseError(CapabilityError):
    """模型返回的数据格式不符合要求。"""


class CapabilityUpstreamError(CapabilityError):
    """模型等上游服务暂时不可用。"""


class CapabilityInternalError(CapabilityError):
    """Capability 内部依赖发生异常。"""

# 识别意图
class IntentCapability(Protocol):
    async def aparse_turn(
        self,
        message: str,
        active_quiz: CourseQuizDraft | None,
        history: list[ChatMessage] | None = None,
    ) -> TurnDecision:
        """判断用户本轮意图。"""

# 普通聊天回复
class ChatCapability(Protocol):
    def areply_stream(
        self,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> AsyncGenerator[str, None]:
        """返回异步生成器，由调用方直接 async for 迭代。"""

    async def areply(
        self,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> str:
        """生成普通聊天回复。"""

# 课程问答、错题讲评
class CourseQuestionCapability(Protocol):
    def aanswer_events(
        self,
        question: str,
        history: list[ChatMessage] | None = None,
        initial_query: str | None = None,
    ) -> AsyncGenerator[dict, None]:
        """返回课程问答执行状态和最终结果事件。"""
        ...

    async def aanswer(
        self,
        question: str,
        history: list[ChatMessage] | None = None,
        initial_query: str | None = None,
    ) -> ChatResponse:
        """依据课件回答课程问题。initial_query 是意图识别提供的初始检索词。"""

    async def aexplain_wrong_answer(
        self,
        quiz: CourseQuizDraft,
        student_answer: str,
        history: list[ChatMessage] | None = None,
    ) -> ChatResponse:
        """结合课件讲解一道已经判定为错误的题。"""

    async def aexplain_wrong_answer_full(
        self,
        quiz: CourseQuizDraft,
        student_answer: str,
        history: list[ChatMessage] | None = None,
    ) -> ChatResponse:
        """独立生成一道错题的完整、结构化讲评。"""

# 出题、判分
class QuizCapability(Protocol):
    def generate(
        self,
        request: CourseQuizRequest,
    ) -> CourseQuizResponse | list[CourseQuizResponse]:
        """按数量生成一道题或多道题。"""

    async def agenerate(
        self,
        request: CourseQuizRequest,
        *,
        user_id: str | None = None,
    ) -> CourseQuizResponse | list[CourseQuizResponse]:
        """异步生成题目。"""

    def grade(
        self,
        request: CourseQuizGradeRequest,
    ) -> CourseQuizGradeResponse:
        """判定学生答案是否正确。"""


class TextGenerationCapability(Protocol):
    """供内部服务复用的纯文本生成能力。"""

    async def agenerate_text(
        self,
        system_prompt: str,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> str:
        """异步生成完整文本。"""

    def generate_text(
        self,
        system_prompt: str,
        message: str,
        history: list[ChatMessage] | None = None,
    ) -> str:
        """根据系统提示词和用户消息生成文本。"""


@dataclass(frozen=True)
class AgentCapabilities:
    """Runtime 的一次回合可以使用的全部能力。"""

    intent: IntentCapability
    chat: ChatCapability
    course_question: CourseQuestionCapability
    quiz: QuizCapability
    
    # 给内部任务使用的文本生成能力，例如生成会话摘要。
    text_generation: TextGenerationCapability



