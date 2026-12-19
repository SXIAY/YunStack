# 定义输入输出
from typing import Optional,Literal
from pydantic import BaseModel, ConfigDict, Field

# 定义请求格式
class ChatRequest(BaseModel):
     message: str = Field(min_length=1,max_length=2000)

     # 同一个聊天会话使用相同的 session_id；首次请求可以不传。
     session_id: Optional[str] = None



# Literal 限定接口只接受这四个题型，避免把拼错的类型交给模型。
QuizType = Literal["single_choice", "true_false", "fill_blank", "short_answer"]

# 一道题在某个会话中的生命周期状态。
SessionQuizStatus = Literal[
     "unanswered",
     "answered_correct",
     "answered_wrong",
]

# 模型只输出用户的这一轮意图，不直接决定执行哪个业务函数。
QuizIntent = Literal[
     "submit_answer",
     "generate_quiz",
     "course_question",
     "chat",
     "clarify",
]

class TurnDecision(BaseModel):
     # 额外字段直接报错，防止模型偷偷返回未定义的控制参数。
     model_config = ConfigDict(extra="forbid")

     intent: QuizIntent
     answer: Optional[str] = None
     topic: Optional[str] = None
     query: Optional[str] = None
     question_type: Optional[QuizType] = None

     # 一次生成的题目数量；默认 1 以兼容原有调用。
     count: int = Field(default=1, ge=1, le=5)

# 展示给模型的历史记录
class ChatMessage(BaseModel):
     role: Literal["user", "assistant"]
     content: str = Field(min_length=1,max_length=4000)

# 会话只记录当前题号，不保存题目答案或完整聊天历史。
class SessionState(BaseModel):
     session_id: str
     # 登录用户归属；匿名/历史旧会话可以为空，但新业务会话必须由后端写入当前用户。
     user_id: Optional[str] = None
     active_quiz_id: Optional[str] = None

     # 添加对话历史记录字段
     history: list[ChatMessage] = Field(default_factory=list)
     
     # 较早对话摘要
     summary: str = ""
     # 记录history中生成摘要的消息条数
     summary_message_count: int = 0 

class CourseQuizRequest(BaseModel):
     # 根据主题生成题目
     topic: str = Field(min_length=1,max_length=100)

     # 可选：把通过接口生成的题目关联到某个会话。
     session_id: Optional[str] = None

     # 没有指定主题，则根据课件随机生成题目
     question_type: Optional[QuizType] = None

     # 一次生成的题目数量；默认 1 以兼容原有调用。
     count: int = Field(default=1, ge=1, le=5)

# 后端和学生都需要看的内容：题型、题干、选项
class CourseQuizQuestion(BaseModel):
     # 生成的题目类型
     question_type: QuizType
     # 题目题干
     question: str

     # 只有单选题需要选项，例如 {"A": "选项内容", ...}。
     # 不设置答案字段，这一步只负责出题。
     options: Optional[dict[str, str]] = None

# 模型生成的完整题目，答案不返回给接口
class CourseQuizDraft(CourseQuizQuestion):
     # 标准答案和解析只保存在后端，不属于出题接口的公开响应。
     reference_answer: str
     explanation: str = Field(min_length=1, max_length=500)

# 学生拿到的题目编号，交卷时用它告诉后端答的是哪题
class CourseQuizResponse(CourseQuizQuestion):
     # 题目编号
     quiz_id: str
     # 独立练习记录编号；旧数据/旧调用可以没有。
     practice_id: Optional[str] = None


class SessionQuizItem(CourseQuizResponse):
     """已生成的一道题及其公开答题状态。"""

     # 全局练习列表通过该来源会话关联题目，供前端判分和删除时使用。
     session_id: Optional[str] = None
     status: SessionQuizStatus
     student_answer: Optional[str] = None
     correct: Optional[bool] = None
     # 只保存错题讲评或简短反馈，不包含 reference_answer 字段。
     feedback: Optional[str] = None
     # 生成后固定保存的错题完整讲评；为空表示尚未生成。
     full_review: Optional[str] = None
     created_at: Optional[str] = None
     answered_at: Optional[str] = None


class PracticeQuizItem(CourseQuizResponse):
     """全局课程练习列表中的一条记录。"""

     practice_id: str
     user_id: Optional[str] = None
     source_session_id: Optional[str] = None
     status: SessionQuizStatus
     student_answer: Optional[str] = None
     correct: Optional[bool] = None
     feedback: Optional[str] = None
     # 完整讲评生成后持久化，刷新或切换题目后直接复用。
     full_review: Optional[str] = None
     created_at: Optional[str] = None
     answered_at: Optional[str] = None


class PracticeQuizListResponse(BaseModel):
     """跨聊天会话的全局课程练习列表。"""
     quizzes: list[PracticeQuizItem] = Field(default_factory=list)


class SessionRestoreResponse(BaseModel):
     """刷新页面后恢复最近一次聊天所需的公开数据。"""
     session_id: str
     history: list[ChatMessage] = Field(default_factory=list)
     # 只返回学生可见的题目字段，不能把标准答案或解析暴露出去。
     active_quiz: Optional[CourseQuizResponse] = None
     # 当前会话生成过的全部题目；已答对、答错的题也保留在这里。
     quizzes: list[SessionQuizItem] = Field(default_factory=list)


class SessionListItem(BaseModel):
     """对话侧边栏使用的轻量摘要，不包含整段聊天历史。"""
     session_id: str
     title: str
     preview: str
     updated_at: Optional[str] = None
     message_count: int


class SessionListResponse(BaseModel):
     conversations: list[SessionListItem] = Field(default_factory=list)




class CourseQuizGradeRequest(BaseModel):
     # 新调用优先使用独立练习记录编号；保留 quiz_id 兼容旧前端。
    practice_id: Optional[str] = None
    quiz_id: Optional[str] = None

     # 可选：通过独立判分接口提交时，用它把结果写入会话题目记录。
    session_id: Optional[str] = None

     # 单选题传 "A" 到 "D"，判断题传字符串 "true" 或 "false"。
    answer: str = Field(min_length=1, max_length=2000)

class CourseQuizGradeResponse(BaseModel):
    quiz_id: str
    # True 表示答对，False 表示答错。
    correct: bool
    # 仅答错时返回；正确答案和解析不在出题接口中公开。
    correct_answer: Optional[str] = None
    explanation: Optional[str] = None

# 定义响应格式
class ChatResponse(BaseModel):
     # 返回给前端的会话编号，后续请求原样带回。
     session_id: Optional[str] = None

     reply: str # Agent的回复

     # 把回答找到的引用内容返回
     sources: Optional[dict[str, str]] = None

     # 只有Agent出题时返回题目，返回的题目不包含答案。
     quiz: Optional[CourseQuizResponse] = None
     # 一次出多道题时使用；保留 quiz 字段兼容单题调用。
     quizzes: Optional[list[CourseQuizResponse]] = None

     # Agent判断答对还是答错
     grade: Optional[CourseQuizGradeResponse] = None



EmbeddingProvider = Literal["openrouter", "local"]


class EmbeddingConfigRequest(BaseModel):
     """Embedding 配置；与聊天模型配置分开管理。"""
     provider: EmbeddingProvider
     openrouter_url: str = Field(default="https://openrouter.ai/api/v1", min_length=8, max_length=500)
     openrouter_model: str = Field(default="", max_length=200)
     # 留空表示保留后端当前已经保存的密钥，接口不会回显密钥。
     openrouter_api_key: str = Field(default="", max_length=500)
     local_model_path: str = Field(default="", max_length=1000)
     local_device: str = Field(default="auto", max_length=50)
     local_batch_size: int = Field(default=16, ge=1, le=256)


class EmbeddingTestResponse(BaseModel):
     ok: bool
     provider: EmbeddingProvider
     model: str
     dimension: int | None = None
     message: str


class RegisterRequest(BaseModel):
     username: str = Field(min_length=2, max_length=50)
     email: Optional[str] = Field(default=None, max_length=200)
     password: str = Field(min_length=8, max_length=128)
     display_name: Optional[str] = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
     username_or_email: str = Field(min_length=1, max_length=200)
     password: str = Field(min_length=1, max_length=128)


class UserPublic(BaseModel):
     user_id: str
     username: str
     email: Optional[str] = None
     display_name: Optional[str] = None
     created_at: Optional[str] = None


class AuthResponse(BaseModel):
     access_token: str
     token_type: str = "bearer"
     expires_at: str
     user: UserPublic


class CurrentUserResponse(BaseModel):
     user: UserPublic
