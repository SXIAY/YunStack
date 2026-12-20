import json
import logging
import os
import time
from pathlib import Path
from contextlib import aclosing, asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.agent.air_outer import create_model_gateway, headers_for_base_url
from app.agent.auth_repository import SQLiteAuthRepository
from app.agent.auth_service import (
    AuthConflictError,
    AuthError,
    AuthInvalidCredentialsError,
    AuthService,
    AuthTokenError,
)
from app.agent.capabilities import (
    AgentCapabilities,
    CapabilityError,
    CapabilityInternalError,
    CapabilityNotFoundError,
    CapabilityResponseError,
    CapabilityUpstreamError,
    CapabilityValidationError,
)
from app.agent.capability_adapters import (
    AgentCapabilityService,
    CourseQuestionCapabilityService,
)
from app.agent.core import YunStackAgent
from app.agent.course_retrieval import get_vector_index_status
from app.agent.course_tools import load_chunks
from app.agent.embeddings import EmbeddingError, configure_embedding, embed_query, get_embedding_runtime_config
from app.agent.course_answer import CourseRunner
from app.agent.quiz_capability import QuizCapabilityService
from app.agent.sqlite_repositories import (
    SQLitePracticeQuizRepository,
    SQLiteQuizRepository,
    SQLiteSessionQuizRepository,
    SQLiteSessionRepository,
)
from app.agent.runtime import AgentRuntime
from app.runtime_paths import executable_root, resource_path
from app.schema import (
    ChatRequest,
    CourseQuizGradeRequest,
    CourseQuizGradeResponse,
    CourseQuizRequest,
    CourseQuizResponse,
    EmbeddingConfigRequest,
    EmbeddingTestResponse,
    CurrentUserResponse,
    AuthResponse,
    LoginRequest,
    PracticeQuizListResponse,
    RegisterRequest,
    UserPublic,
    SessionListResponse,
    SessionRestoreResponse,
)


# 本地开发时保证 INFO 级耗时日志显示在启动服务的终端。
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    gateway = agent.model_gateway
    gateway.open()
    try:
        yield
    finally:
        await gateway.aclose()


app = FastAPI(
    lifespan=lifespan,
    title="YunStackAgent",
    description="云计算期末复习Agent",
    version="1.0",
)

# 前端和后端是两个独立的 Vercel 项目时，浏览器跨域请求需要允许前端域名。
# 可在 Vercel 后端项目中用逗号分隔的 CORS_ALLOWED_ORIGINS 覆盖默认值。
cors_allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ALLOWED_ORIGINS",
        "https://yun-stack.vercel.app,http://localhost:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "YunStackAgent",
        "version": "1.0",
    }


def _public_user(user) -> UserPublic:
    """把认证仓库对象转换成不包含密码哈希的公开用户对象。"""
    return UserPublic(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        display_name=user.display_name,
        created_at=user.created_at,
    )


def get_bearer_token(
    authorization: str | None = Header(default=None),
) -> str:
    if not authorization:
        raise HTTPException(status_code=401, detail="缺少登录凭证。")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="登录凭证格式不正确。")
    return token.strip()


def get_current_user(token: str = Depends(get_bearer_token)):
    try:
        return auth_service.authenticate_token(token)
    except AuthTokenError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@app.post("/api/auth/register", response_model=AuthResponse)
def register(
    request: RegisterRequest,
    http_request: Request,
) -> AuthResponse:
    try:
        user = auth_service.register(
            username=request.username,
            email=request.email,
            password=request.password,
            display_name=request.display_name,
        )
        # 注册成功后直接创建登录会话，前端可以马上进入应用。
        result = auth_service.login(
            username_or_email=request.username,
            password=request.password,
            user_agent=http_request.headers.get("user-agent"),
            ip_address=http_request.client.host if http_request.client else None,
        )
    except AuthConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except AuthError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return AuthResponse(
        access_token=result.access_token,
        expires_at=result.expires_at,
        user=_public_user(user),
    )


@app.post("/api/auth/login", response_model=AuthResponse)
def login(
    request: LoginRequest,
    http_request: Request,
) -> AuthResponse:
    try:
        result = auth_service.login(
            username_or_email=request.username_or_email,
            password=request.password,
            user_agent=http_request.headers.get("user-agent"),
            ip_address=http_request.client.host if http_request.client else None,
        )
    except AuthInvalidCredentialsError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error

    return AuthResponse(
        access_token=result.access_token,
        expires_at=result.expires_at,
        user=_public_user(result.user),
    )


@app.get("/api/auth/me", response_model=CurrentUserResponse)
def current_user(user=Depends(get_current_user)) -> CurrentUserResponse:
    return CurrentUserResponse(user=_public_user(user))


@app.post("/api/auth/logout")
def logout(token: str = Depends(get_bearer_token)):
    auth_service.logout(token)
    return {"ok": True}


@app.get("/api/sessions", response_model=SessionListResponse)
def list_sessions(
    limit: int = Query(default=30, ge=1, le=100),
    user=Depends(get_current_user),
) -> SessionListResponse:
    """返回最近对话的轻量摘要，供前端对话列表使用。"""
    return SessionListResponse(
        conversations=session_repository.list_recent(
            limit=limit,
            user_id=user.user_id,
        ),
    )


@app.get("/api/practice/quizzes", response_model=PracticeQuizListResponse)
def list_practice_quizzes(
    response: Response,
    user=Depends(get_current_user),
) -> PracticeQuizListResponse:
    """实时读取当前用户的全局练习列表，不允许浏览器或代理缓存。"""
    response.headers["Cache-Control"] = "private, no-store, no-cache, must-revalidate"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return PracticeQuizListResponse(
        quizzes=practice_quiz_repository.list_all(user_id=user.user_id),
    )


def _restore_active_quiz(session, user_id: str | None = None) -> CourseQuizResponse | None:
    """将当前待答题转换为公开对象，不暴露答案和解析。"""
    if not session.active_quiz_id:
        return None
    quiz = quiz_repository.get(session.active_quiz_id)
    if quiz is None:
        return None
    practice_item = practice_quiz_repository.get_by_quiz_id(
        session.active_quiz_id,
        user_id=user_id,
    )
    return CourseQuizResponse(
        quiz_id=session.active_quiz_id,
        practice_id=practice_item.practice_id if practice_item else None,
        question_type=quiz.question_type,
        question=quiz.question,
        options=quiz.options,
    )


@app.get("/api/sessions/latest", response_model=SessionRestoreResponse)
def restore_latest_session(user=Depends(get_current_user)) -> SessionRestoreResponse:
    """供前端刷新后恢复最近一次有对话内容的会话。"""
    session = session_repository.get_latest(user_id=user.user_id)
    if session is None:
        raise HTTPException(status_code=404, detail="没有可恢复的历史会话。")

    return SessionRestoreResponse(
        session_id=session.session_id,
        history=session.history,
        active_quiz=_restore_active_quiz(session, user.user_id),
        quizzes=session_quiz_repository.list_by_session(session.session_id),
    )


@app.get("/api/sessions/{session_id}", response_model=SessionRestoreResponse)
def restore_session(
    session_id: str,
    user=Depends(get_current_user),
) -> SessionRestoreResponse:
    """按会话编号恢复指定对话，供用户从对话列表打开历史会话。"""
    session = session_repository.get(session_id, user_id=user.user_id)
    if session is None:
        raise HTTPException(status_code=404, detail="找不到该会话。")

    return SessionRestoreResponse(
        session_id=session.session_id,
        history=session.history,
        active_quiz=_restore_active_quiz(session, user.user_id),
        quizzes=session_quiz_repository.list_by_session(session.session_id),
    )



@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str, user=Depends(get_current_user)):
    """用户主动删除整个会话；数据库采用软删除。"""
    deleted = session_repository.soft_delete(
        session_id,
        user_id=user.user_id,
    )
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="找不到该会话，或该会话已经被删除。",
        )

    return {"ok": True, "session_id": session_id}


@app.delete("/api/practice/quizzes/{practice_id}")
def delete_practice_quiz(practice_id: str, user=Depends(get_current_user)):
    """删除独立练习记录，不删除题目内容，也不影响聊天会话。"""
    deleted = practice_quiz_repository.soft_delete(
        practice_id,
        user_id=user.user_id,
    )
    if not deleted:
        raise HTTPException(status_code=404, detail="找不到该练习记录，或练习已经被删除。")
    return {"ok": True, "practice_id": practice_id}


@app.delete("/api/sessions/{session_id}/quizzes/{quiz_id}")
def delete_session_quiz(
    session_id: str,
    quiz_id: str,
    user=Depends(get_current_user),
):
    """用户主动删除会话中的题目；数据库采用软删除。"""
    session = session_repository.get(session_id, user_id=user.user_id)
    if session is None:
        raise HTTPException(status_code=404, detail="找不到该会话。")

    deleted = session_quiz_repository.soft_delete(session_id, quiz_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="找不到该会话中的题目。")

    if session.active_quiz_id == quiz_id:
        session.active_quiz_id = None
        session_repository.save(session)

    return {"ok": True, "session_id": session_id, "quiz_id": quiz_id}


def _embedding_settings_payload() -> dict:
    """返回 Embedding 设置页所需的状态，不返回 API Key。"""
    config = get_embedding_runtime_config()
    local_path = Path(config.local_model_path).expanduser() if config.local_model_path else None
    if local_path is not None and not local_path.is_absolute():
        local_path = executable_root() / local_path

    try:
        index_status = get_vector_index_status(load_chunks())
    except Exception as error:
        index_status = {
            "vector_enabled": False,
            "mode": "bm25",
            "message": "当前无法检查向量索引，将自动退回 BM25 关键词检索。",
            "reason": str(error),
        }

    if config.provider == "local":
        provider_label = "本地 Embedding 模型"
        model = config.local_model_path
        configured = bool(local_path and local_path.is_dir())
        provider_notice = (
            "课件文本在本机生成向量，不消耗 API 额度；需要保留本地模型文件并占用本机 CPU/内存。"
        )
    else:
        provider_label = "OpenRouter Embedding API"
        model = config.openrouter_model
        configured = bool(
            config.openrouter_url
            and config.openrouter_model
            and config.openrouter_api_key
        )
        provider_notice = (
            "依赖网络和服务商额度；一次 API 请求可能包含多个文本，具体免费额度以服务商规则为准。"
        )

    return {
        "provider": config.provider,
        "provider_label": provider_label,
        "model": model,
        "openrouter_url": config.openrouter_url,
        "openrouter_model": config.openrouter_model,
        "has_api_key": config.provider == "openrouter" and bool(config.openrouter_api_key),
        "openrouter_has_api_key": bool(config.openrouter_api_key),
        "local_model_path": config.local_model_path,
        "local_model_exists": bool(local_path and local_path.is_dir()),
        "local_device": config.local_device,
        "local_batch_size": config.local_batch_size,
        "configured": configured,
        "vector_enabled": bool(index_status.get("vector_enabled")),
        "retrieval_mode": index_status.get("mode", "bm25"),
        "index_status": index_status,
        "notice": provider_notice,
        "restart_notice": "设置只保存在当前后端进程；重启后恢复 .env 默认值。",
    }


@app.get("/api/settings/embedding")
def get_embedding_settings():
    return _embedding_settings_payload()


@app.put("/api/settings/embedding")
def update_embedding_settings(request: EmbeddingConfigRequest):
    try:
        config = configure_embedding(
            provider=request.provider,
            openrouter_url=request.openrouter_url,
            openrouter_api_key=request.openrouter_api_key or None,
            openrouter_model=request.openrouter_model or None,
            local_model_path=request.local_model_path or None,
            local_device=request.local_device,
            local_batch_size=request.local_batch_size,
        )
    except (ValueError, TypeError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    logger.info("Embedding 配置已切换：provider=%s model=%s", config.provider, config.openrouter_model if config.provider == "openrouter" else config.local_model_path)
    return {"ok": True, **_embedding_settings_payload()}


@app.post("/api/settings/embedding/test", response_model=EmbeddingTestResponse)
def test_embedding_settings():
    config = get_embedding_runtime_config()
    try:
        vector = embed_query("云计算 Embedding 配置连通性测试")
    except EmbeddingError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return EmbeddingTestResponse(
        ok=True,
        provider=config.provider,
        model=(config.openrouter_model if config.provider == "openrouter" else config.local_model_path),
        dimension=len(vector),
        message=(
            "Embedding 测试成功；向量检索仍需确认索引模型一致。"
        ),
    )


class ModelConfigRequest(BaseModel):
    base_url: str = Field(min_length=8, max_length=500)
    model: str = Field(min_length=1, max_length=200)
    api_mode: str = "auto"
    api_key: str = ""


@app.get("/api/settings/model")
def get_model_settings():
    gateway = agent.model_gateway
    return {
        "base_url": gateway.base_url,
        "model": gateway.model if gateway.model != "未配置" else "",
        "api_mode": gateway.api_mode,
        "has_api_key": gateway.has_api_key,
    }


@app.put("/api/settings/model")
async def update_model_settings(request: ModelConfigRequest):
    gateway = agent.model_gateway
    if request.base_url.strip().rstrip("/") != gateway.base_url and not request.api_key.strip():
        raise HTTPException(status_code=422, detail="更换中转地址时请填写该地址对应的密钥。")
    api_key = request.api_key.strip() or gateway.api_key
    try:
        gateway.configure(
            api_key=api_key,
            base_url=request.base_url,
            model=request.model,
            api_mode=request.api_mode,
            default_headers=headers_for_base_url(request.base_url),
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {"ok": True, "has_api_key": gateway.has_api_key}


@app.post("/api/settings/model/test")
async def test_model_settings():
    try:
        result = await agent.model_gateway.acomplete([
            {"role": "user", "content": "请只回复：连接成功"},
        ])
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error

    # 模型测试必须确认确实收到了可用内容，不能把空响应伪装成成功。
    # 目前测试请求不携带工具，因此只接受文本作为成功标志。
    if not result.content:
        raise HTTPException(
            status_code=502,
            detail="模型返回了空响应，请检查接口协议、模型名称或中转兼容性。",
        )
    return {"ok": True, "reply": result.content}


@app.get("/api/settings/model/debug")
async def debug_model_settings():
    """诊断用：按当前意图识别请求原样调用中转，返回原始响应体。

    线上出现「HTTP 200 但内容为空」时，用它直接看到中转真实返回了什么，
    不需要翻日志。排查完成后建议删除或加鉴权，避免被他人消耗模型额度。
    """
    intent_request = agent._intent_request("什么是虚拟机？", None, None)
    try:
        results = await agent.model_gateway.aprobe(**intent_request)
    except Exception as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"ok": True, "results": results}


def create_agent() -> YunStackAgent:
    """创建默认网关；前端可在运行时切换到任意 OpenAI 兼容中转。"""
    gateway = create_model_gateway()
    logger.info("模型网关：%s，模型：%s", gateway.base_url, gateway.model)
    return YunStackAgent(model_gateway=gateway)


# 启动时创建一次，所有业务能力复用同一个模型入口。
agent = create_agent()
course_runner = CourseRunner(agent)

quiz_repository = SQLiteQuizRepository()
session_repository = SQLiteSessionRepository()
session_quiz_repository = SQLiteSessionQuizRepository()
practice_quiz_repository = SQLitePracticeQuizRepository()
# 认证仓库与聊天会话仓库分开：refresh_tokens 只保存登录状态。
auth_repository = SQLiteAuthRepository()
auth_service = AuthService(auth_repository)
# 具体实现先包装成 Capability，Runtime 只依赖接口。
agent_capability = AgentCapabilityService(agent)
course_question_capability = CourseQuestionCapabilityService(course_runner)
quiz_capability = QuizCapabilityService(
    text_generator=agent_capability,
    quiz_repository=quiz_repository,
    session_quiz_repository=session_quiz_repository,
    practice_quiz_repository=practice_quiz_repository,
)

capabilities = AgentCapabilities(
    intent=agent_capability,
    chat=agent_capability,
    course_question=course_question_capability,
    quiz=quiz_capability,
    text_generation = agent_capability
)

agent_runtime = AgentRuntime(
    capabilities=capabilities,
    quiz_repository=quiz_repository,
    session_repository=session_repository,
    session_quiz_repository=session_quiz_repository,
    practice_quiz_repository=practice_quiz_repository,
)


def capability_error_to_http(error: CapabilityError) -> HTTPException:
    """在 HTTP 边界把 Capability 异常统一映射为状态码。"""
    if isinstance(error, CapabilityValidationError):
        status_code = 422
    elif isinstance(error, CapabilityNotFoundError):
        status_code = 404
    elif isinstance(error, CapabilityResponseError):
        status_code = 502
    elif isinstance(error, CapabilityUpstreamError):
        status_code = 503
    elif isinstance(error, CapabilityInternalError):
        status_code = 500
    else:
        status_code = 500

    return HTTPException(status_code=status_code, detail=str(error))


# 聊天统一使用 SSE 流式响应
@app.post("/api/chat")
async def chat_stream(
    request: ChatRequest,
    user=Depends(get_current_user),
):
    """统一 Agent SSE 入口，Runtime 按事件逐步返回结果。"""
    async def events():
        request_started = time.perf_counter()
        try:
            # 先发送一个很小的 SSE 事件，避免模型调用或数据库读取期间，
            # 浏览器只能看到 200 响应头而不知道请求是否已经进入后端。
            # 这不是模型推理结果，只表示 SSE 通道已经建立。
            yield (
                "event: status\n"
                'data: {"stage":"request","state":"running",'
                '"message":"已连接，正在处理你的问题..."}\n\n'
            )
            # 在 try 内迭代生成器，意图识别和业务执行阶段的异常也能转为 SSE。
            stream = agent_runtime.astream_chat(
                message=request.message,
                session_id=request.session_id,
                user_id=user.user_id,
            )
            async with aclosing(stream):
                async for event in stream:
                    event_name = event["event"]
                    # event 用作 SSE 事件名，其余字段作为 JSON 数据发送。
                    payload = json.dumps(
                        {key: value for key, value in event.items() if key != "event"},
                        ensure_ascii=False,
                    )
                    yield f"event: {event_name}\ndata: {payload}\n\n"
        except CapabilityError as e:
            logger.warning("Agent 能力执行失败：%s", e)
            payload = json.dumps({"message": str(e)}, ensure_ascii=False)
            yield f"event: error\ndata: {payload}\n\n"
        except Exception:
            logger.exception("Agent 流式请求失败")
            payload = json.dumps(
                {"message": "聊天服务内部错误，请稍后重试。"},
                ensure_ascii=False,
            )
            yield f"event: error\ndata: {payload}\n\n"
        finally:
            logger.info(
                "agent_timing stage=stream_request_total duration_ms=%.1f",
                (time.perf_counter() - request_started) * 1000,
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )

@app.post(
    "/api/course/quiz",
    response_model=CourseQuizResponse | list[CourseQuizResponse],
    response_model_exclude_none=True,
)
async def create_course_quiz(
    request: CourseQuizRequest,
    user=Depends(get_current_user),
) -> CourseQuizResponse | list[CourseQuizResponse]:
    if request.session_id and session_repository.get(
        request.session_id,
        user_id=user.user_id,
    ) is None:
        raise HTTPException(status_code=404, detail="找不到该会话，或该会话已经被删除。")
    try:
        return await quiz_capability.agenerate(
            request,
            user_id=user.user_id,
        )
    except CapabilityError as e:
        raise capability_error_to_http(e) from e


@app.post(
    "/api/course/quiz/grade",
    response_model=CourseQuizGradeResponse,
    response_model_exclude_none=True,
)
def grade_course_quiz(
    request: CourseQuizGradeRequest,
    user=Depends(get_current_user),
) -> CourseQuizGradeResponse:
    try:
        # 新调用可以只传 practice_id；旧调用仍可传 quiz_id。
        practice_item = None
        quiz_id = (request.quiz_id or "").strip()
        if request.practice_id:
            practice_item = practice_quiz_repository.get(
                request.practice_id.strip(),
                user_id=user.user_id,
            )
            if practice_item is None:
                raise HTTPException(status_code=404, detail="找不到该练习记录，或练习已经被删除。")
            quiz_id = practice_item.quiz_id
        if not quiz_id:
            raise HTTPException(status_code=422, detail="必须提供 practice_id 或 quiz_id。")

        result = quiz_capability.grade(
            CourseQuizGradeRequest(
                practice_id=request.practice_id,
                quiz_id=quiz_id,
                session_id=request.session_id,
                answer=request.answer,
            )
        )

        status = "answered_correct" if result.correct else "answered_wrong"
        # 独立练习记录是新的权威状态来源。
        if practice_item is not None:
            practice_quiz_repository.update_grade(
                practice_id=practice_item.practice_id,
                status=status,
                student_answer=request.answer.strip(),
                correct=result.correct,
                feedback=result.explanation,
                user_id=user.user_id,
            )
        else:
            practice_item = practice_quiz_repository.get_by_quiz_id(
                result.quiz_id,
                user_id=user.user_id,
            )
            if practice_item is None:
                # 不能只凭 quiz_id 判分；必须先证明题目属于当前用户的练习记录。
                raise HTTPException(
                    status_code=404,
                    detail="找不到该练习记录，或练习不属于当前用户。",
                )
            practice_quiz_repository.update_grade(
                practice_id=practice_item.practice_id,
                status=status,
                student_answer=request.answer.strip(),
                correct=result.correct,
                feedback=result.explanation,
                user_id=user.user_id,
            )

        # 兼容旧前端/旧数据：如果传入 session_id，仍同步旧会话关联。
        if request.session_id:
            session = session_repository.get(
                request.session_id,
                user_id=user.user_id,
            )
            if session is None:
                raise HTTPException(status_code=404, detail="找不到该会话。")
            if session.active_quiz_id == result.quiz_id:
                session_quiz_repository.add(request.session_id, result.quiz_id)
            session_quiz_repository.update_grade(
                session_id=request.session_id,
                quiz_id=result.quiz_id,
                status=status,
                student_answer=request.answer.strip(),
                correct=result.correct,
                feedback=result.explanation,
            )
            if session.active_quiz_id == result.quiz_id:
                session.active_quiz_id = None
                session_repository.save(session, user_id=user.user_id)
        return result
    except CapabilityError as e:
        raise capability_error_to_http(e) from e



# 桌面版和本地生产模式由 FastAPI 直接托管 Vite 构建产物。
# API 路由先注册，最后再注册前端资源与 SPA fallback，避免吞掉 /api 路由。
frontend_dist = resource_path("frontend", "dist")
if frontend_dist.is_dir():
    assets_dir = frontend_dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

    @app.get("/{frontend_path:path}", include_in_schema=False)
    def serve_frontend(frontend_path: str):
        requested_file = (frontend_dist / frontend_path).resolve()
        # 允许直接访问 favicon 等构建文件；阻止路径穿越。
        try:
            requested_file.relative_to(frontend_dist.resolve())
        except ValueError:
            raise HTTPException(status_code=404, detail="Not found")
        if requested_file.is_file():
            return FileResponse(requested_file)
        return FileResponse(frontend_dist / "index.html")
