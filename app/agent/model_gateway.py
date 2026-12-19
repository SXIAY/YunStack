"""统一模型网关：适配 OpenAI 兼容中转的 Responses / Chat Completions 协议。"""

import json
import logging
import time
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Iterator

from openai import AsyncOpenAI, OpenAI

logger = logging.getLogger(__name__)


def _field(value: Any, name: str, default: Any = None) -> Any:
    """同时读取 OpenAI SDK 对象和中转返回的字典。"""
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [str(key) for key in value.keys()]
    try:
        return [str(key) for key in vars(value).keys()]
    except TypeError:
        return []


def _text_value(value: Any) -> str:
    """兼容字符串以及 content=[{"type":"text","text":"..."}] 结构。"""
    if isinstance(value, str):
        return value
    if not isinstance(value, list):
        return ""
    parts: list[str] = []
    for item in value:
        text = _field(item, "text")
        if isinstance(text, str):
            parts.append(text)
        elif isinstance(_field(item, "content"), str):
            parts.append(_field(item, "content"))
    return "".join(parts)


RAW_BODY_LOG_LIMIT = 1200
SECRET_HEADERS = {"authorization", "api-key", "x-api-key", "cookie"}


def _redact(headers: Any) -> dict[str, str]:
    """记录请求头时隐藏密钥，只保留排查需要的标识。"""
    result: dict[str, str] = {}
    for key, value in dict(headers or {}).items():
        name = str(key)
        result[name] = "***" if name.lower() in SECRET_HEADERS else str(value)
    return result


def _safe_json(text: str) -> Any:
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return None


def _upstream_message(payload: Any) -> str:
    """从中转返回体里取出上游错误信息，用于日志和报错。"""
    if not isinstance(payload, dict):
        return ""
    error = payload.get("error")
    if isinstance(error, dict):
        message = error.get("message") or error.get("code") or error
        return str(message)
    if isinstance(error, str) and error:
        return error
    for name in ("message", "detail", "incomplete_details"):
        value = payload.get(name)
        if value:
            return str(value)
    return ""


def _body_of(error: Exception) -> str:
    """异常里附带的原始响应体，兼容不同 SDK 版本。"""
    body = getattr(error, "body", None)
    if body:
        return str(body)[:RAW_BODY_LOG_LIMIT]
    response = getattr(error, "response", None)
    text = getattr(response, "text", None)
    return str(text)[:RAW_BODY_LOG_LIMIT] if text else ""


WAF_SIGNATURES = ("aliyun_waf", "<!doctype html", "acw_sc__v2", "captcha")


def _waf_challenge(text: str) -> bool:
    """判断返回体是不是 WAF 的 JS 校验页，而不是接口响应。

    中转前置的阿里云 WAF 会对机房 IP 返回 HTTP 200 + HTML 校验页，
    SDK 解析不到 output/choices，表现成「模型返回空结果」。这种情况
    换协议重试没有意义，必须直接报错并提示更换出口 IP 或中转。
    """
    head = (text or "")[:600].lower()
    return any(signature in head for signature in WAF_SIGNATURES)


def _waf_error(base_url: str) -> "ModelGatewayError":
    return ModelGatewayError(
        f"中转 {base_url} 返回了 WAF 校验页面（HTTP 200 的 HTML），"
        "说明当前服务器出口 IP 被中转的风控拦截，模型请求没有真正发出。"
        "请把后端部署到非机房 IP 的服务器、更换中转，或联系中转方加白名单。"
    )


class ModelGatewayError(RuntimeError):
    """模型服务调用异常。"""


@dataclass(frozen=True)
class ModelToolCall:
    id: str
    type: str
    name: str
    arguments: str


@dataclass(frozen=True)
class ModelResponse:
    content: str | None
    tool_calls: tuple[ModelToolCall, ...] = ()


class _ResponseBuilder:
    """一次请求一个收集器。同步、异步请求共用相同的工具参数拼接规则。"""

    def __init__(self, protocol: str) -> None:
        self.protocol = protocol
        self.text_parts: list[str] = []
        self.output_items: list[Any] = []
        self.calls: dict[int, dict[str, str]] = {}
        self.event_types: list[str] = []

    @staticmethod
    def text_delta(protocol: str, event: Any) -> str:
        if protocol == "responses":
            if getattr(event, "type", None) != "response.output_text.delta":
                return ""
            text = getattr(event, "delta", None)
        elif event.choices:
            text = getattr(event.choices[0].delta, "content", None)
        else:
            return ""
        return text if isinstance(text, str) else ""

    def add(self, event: Any) -> None:
        text = self.text_delta(self.protocol, event)
        if text:
            self.text_parts.append(text)
        if self.protocol == "responses":
            event_type = getattr(event, "type", None)
            self.event_types.append(str(event_type))
            if event_type == "response.output_item.done":
                item = getattr(event, "item", None)
                if item is not None:
                    self.output_items.append(item)
            elif event_type == "response.completed":
                response = getattr(event, "response", None)
                self.output_items = getattr(response, "output", None) or self.output_items
            elif event_type in {"response.failed", "error"}:
                logger.error("responses 协议返回失败事件：%r", event)
            return

        if not event.choices:
            return
        delta = event.choices[0].delta
        for call in getattr(delta, "tool_calls", None) or []:
            entry = self.calls.setdefault(call.index, {"id": "", "name": "", "arguments": ""})
            if call.id:
                entry["id"] = call.id
            function = getattr(call, "function", None)
            if function:
                entry["name"] += getattr(function, "name", None) or ""
                entry["arguments"] += getattr(function, "arguments", None) or ""

    def add_response(self, response: Any) -> None:
        """解析非流式 API 返回的完整响应对象。"""
        if self.protocol == "responses":
            self.output_items = list(_field(response, "output", None) or [])
            text = _text_value(_field(response, "output_text"))
            if text:
                self.text_parts.append(text)
            # 一些兼容中转不会填充 output_text，而是把文本放在 output.message.content。
            if not text:
                for item in self.output_items:
                    if _field(item, "type") != "message":
                        continue
                    item_text = _text_value(_field(item, "content"))
                    if item_text:
                        self.text_parts.append(item_text)
            logger.info(
                "responses 原始响应结构：response_keys=%s output_count=%d "
                "output_text_type=%s output_text_length=%d",
                _keys(response)[:30],
                len(self.output_items),
                type(_field(response, "output_text")).__name__,
                len(text),
            )
            return

        choices = _field(response, "choices", None) or []
        if not choices:
            logger.warning(
                "chat 原始响应没有 choices：response_type=%s response_keys=%s",
                type(response).__name__,
                _keys(response)[:30],
            )
            return
        message = _field(choices[0], "message")
        if message is None:
            logger.warning(
                "chat 原始响应没有 message：choice_type=%s choice_keys=%s",
                type(choices[0]).__name__,
                _keys(choices[0])[:30],
            )
            return
        content = _field(message, "content")
        content_text = _text_value(content)
        reasoning = _field(message, "reasoning_content")
        logger.info(
            "chat 原始响应结构：finish_reason=%s message_keys=%s "
            "content_type=%s content_length=%d reasoning_type=%s reasoning_length=%d",
            _field(choices[0], "finish_reason"),
            _keys(message)[:30],
            type(content).__name__,
            len(content_text),
            type(reasoning).__name__,
            len(reasoning) if isinstance(reasoning, str) else 0,
        )
        if content_text:
            self.text_parts.append(content_text)
        for call in _field(message, "tool_calls", None) or []:
            function = _field(call, "function")
            if function is None:
                continue
            self.calls[len(self.calls)] = {
                "id": _field(call, "id", "") or "",
                "name": _field(function, "name", "") or "",
                "arguments": _field(function, "arguments", "") or "{}",
            }

    def build(self) -> ModelResponse:
        if self.protocol == "responses":
            calls = tuple(
                ModelToolCall(
                    id=getattr(item, "call_id", ""), type="function",
                    name=getattr(item, "name", ""), arguments=getattr(item, "arguments", ""),
                )
                for item in self.output_items if getattr(item, "type", None) == "function_call"
            )
            if not calls and not self.text_parts:
                # 某些 OpenAI 兼容中转会对 /responses 返回 HTTP 200，
                # 但不给出可解析的 output。auto/responses 模式会随后回退到
                # /chat/completions，因此这里是协议兼容性告警，不是最终调用失败。
                logger.warning(
                    "responses 协议返回空结果：event_types=%s output_types=%s",
                    sorted(set(self.event_types)),
                    [getattr(item, "type", None) for item in self.output_items],
                )
        else:
            calls = tuple(
                ModelToolCall(type="function", **call)
                for _, call in sorted(self.calls.items())
            )
        return ModelResponse(content="".join(self.text_parts) or None, tool_calls=calls)


class ModelGateway:
    """屏蔽各家 OpenAI 兼容中转的接口差异。"""

    MODES = {"auto", "responses", "chat_completions"}

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        api_mode: str = "auto",
        default_headers: dict[str, str] | None = None,
    ) -> None:
        self.api_key = ""
        self.base_url = ""
        self.model = ""
        self.api_mode = "auto"
        self._default_headers: dict[str, str] = {}
        self._client: OpenAI | None = None
        self._async_client: AsyncOpenAI | None = None
        self.configure(
            api_key=api_key,
            base_url=base_url,
            model=model,
            api_mode=api_mode,
            default_headers=default_headers,
        )

    @property
    def has_api_key(self) -> bool:
        return bool(self.api_key)

    def configure(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        api_mode: str = "auto",
        default_headers: dict[str, str] | None = None,
    ) -> None:
        api_key = api_key.strip()
        base_url = base_url.strip().rstrip("/")
        model = model.strip()
        api_mode = api_mode.strip().lower()
        if api_mode not in self.MODES:
            raise ValueError("接口协议必须是 auto、responses 或 chat_completions。")
        if not base_url.startswith(("https://", "http://")):
            raise ValueError("中转地址必须以 http:// 或 https:// 开头。")
        if not model:
            raise ValueError("模型名称不能为空。")
        # 切换中转时完整替换额外请求头，避免把上一家供应商的标识带过去。
        headers = dict(default_headers or {})
        # 更改设置时复用连接池；已经发出的请求继续持有原有的客户端配置。
        options = {
            "api_key": api_key or "not-configured",
            "base_url": base_url,
        }
        client = (
            self._client.with_options(**options, set_default_headers=headers)
            if self._client is not None
            else OpenAI(**options, default_headers=headers)
        )
        async_client = (
            self._async_client.with_options(**options, set_default_headers=headers)
            if self._async_client is not None
            else AsyncOpenAI(**options, default_headers=headers)
        )
        self._default_headers = headers
        self.api_key, self.base_url, self.model, self.api_mode = api_key, base_url, model, api_mode
        self._client, self._async_client = client, async_client

    def open(self) -> None:
        """同一个应用重新启动时，不复用上个事件循环已关闭的连接。"""
        if self._client is None or self._async_client is None:
            self.configure(
                api_key=self.api_key,
                base_url=self.base_url,
                model=self.model,
                api_mode=self.api_mode,
                default_headers=self._default_headers,
            )

    async def aclose(self) -> None:
        """Web 服务关闭时释放两个客户端的连接池。"""
        if self._async_client is not None:
            await self._async_client.close()
            self._async_client = None
        if self._client is not None:
            self._client.close()
            self._client = None

    def _ensure_async_ready(self) -> AsyncOpenAI:
        self._ensure_ready()
        if self._async_client is None:
            raise ModelGatewayError("模型中转尚未配置。")
        return self._async_client

    def _ensure_ready(self) -> OpenAI:
        if not self.api_key:
            raise ModelGatewayError("请先在右上角「模型设置」中填写中转 API Key。")
        if self._client is None:
            raise ModelGatewayError("模型中转尚未配置。")
        return self._client

    @staticmethod
    def _fallback_allowed(error: Exception) -> bool:
        status = getattr(error, "status_code", None)
        if status in {404, 405, 501}:
            return True
        message = str(error).lower()
        return any(term in message for term in (
            "responses api is not supported", "responses endpoint is not supported",
            "unknown endpoint", "unsupported endpoint", "route not found",
            "not implemented", "only chat/completions", "chat completions only",
            "unsupported protocol", "unsupported api",
        ))

    def _protocols(self) -> list[str]:
        if self.api_mode in {"auto", "responses"}:
            # 部分 OpenAI 兼容中转可以访问 /responses，但对工具调用的
            # 返回格式不完整；Responses 为空时用同一模型回退到 Chat Completions。
            return ["responses", "chat_completions"]
        return ["chat_completions"]

    def _request(
        self,
        protocol: str,
        messages: list[dict],
        tools=None,
        tool_choice=None,
        *,
        stream: bool = True,
    ) -> dict[str, Any]:
        # 最终回答需要流式输出；意图识别等完整结果请求使用 stream=false。
        request: dict[str, Any] = {"model": self.model, "stream": stream}
        if protocol == "responses":
            request["input"] = self._to_responses_input(messages)
            if tools is not None:
                request["tools"] = [self._to_responses_tool(tool) for tool in tools]
            if tool_choice is not None:
                request["tool_choice"] = self._to_responses_tool_choice(tool_choice)
        else:
            request["messages"] = messages
            if tools is not None:
                request["tools"] = tools
            if tool_choice is not None:
                request["tool_choice"] = tool_choice
        logger.info(
            "model_request protocol=%s base_url=%s model=%s tools=%d tool_choice=%s "
            "stream=%s extra_headers=%s",
            protocol,
            self.base_url,
            self.model,
            len(tools or []),
            request.get("tool_choice"),
            stream,
            _redact(self._default_headers),
        )
        return request

    @staticmethod
    def _raise_call_error(protocol: str, error: Exception) -> None:
        logger.exception("模型调用失败（协议：%s）", protocol)
        raise ModelGatewayError("模型服务暂时不可用，请检查中转地址、协议和模型名称。") from error

    @staticmethod
    def _raw_parts(raw_response: Any) -> tuple[str, Any, dict[str, str]]:
        """从 with_raw_response 的返回值里取出响应体、状态码和响应头。"""
        http = getattr(raw_response, "http_response", None) or getattr(raw_response, "response", None)
        status = getattr(http, "status_code", None) or getattr(raw_response, "status_code", None)
        headers = _redact(getattr(http, "headers", None) or getattr(raw_response, "headers", None))
        try:
            text = http.text if http is not None else ""
        except Exception:  # 响应体不可重复读取时放弃原文，解析结果仍然可用。
            text = ""
        return text or "", status, headers

    def _log_raw(self, protocol: str, text: str, status: Any, headers: dict[str, str]) -> None:
        """记录中转的原始返回，这是排查「HTTP 200 但内容为空」的唯一可靠依据。"""
        logger.info(
            "model_raw protocol=%s status=%s response_headers=%s body=%s",
            protocol,
            status,
            headers,
            text[:RAW_BODY_LOG_LIMIT],
        )

    def _empty_result_detail(self, text: str, status: Any) -> str:
        message = _upstream_message(_safe_json(text))
        snippet = (text or "").strip().replace("\n", " ")[:300]
        parts = [f"HTTP {status}" if status else "", f"上游信息：{message}" if message else "",
                 f"返回体片段：{snippet}" if snippet else ""]
        return "；".join(part for part in parts if part)

    def _call(self, endpoint: Any, request: dict[str, Any]) -> tuple[Any, str, Any, dict[str, str]]:
        """发起非流式请求，同时保留原始响应体；SDK 不支持时退回普通调用。"""
        raw_endpoint = getattr(endpoint, "with_raw_response", None)
        if raw_endpoint is None:
            return endpoint.create(**request), "", None, {}
        raw_response = raw_endpoint.create(**request)
        text, status, headers = self._raw_parts(raw_response)
        return raw_response.parse(), text, status, headers

    async def _acall(self, endpoint: Any, request: dict[str, Any]) -> tuple[Any, str, Any, dict[str, str]]:
        raw_endpoint = getattr(endpoint, "with_raw_response", None)
        if raw_endpoint is None:
            return await endpoint.create(**request), "", None, {}
        raw_response = await raw_endpoint.create(**request)
        text, status, headers = self._raw_parts(raw_response)
        return raw_response.parse(), text, status, headers

    def complete(self, messages: list[dict], *, tools: list[dict] | None = None,
                 tool_choice: str | dict | None = None) -> ModelResponse:
        client = self._ensure_ready()
        protocols = self._protocols()
        for protocol in protocols:
            try:
                request = self._request(
                    protocol, messages, tools, tool_choice, stream=False
                )
                endpoint = client.responses if protocol == "responses" else client.chat.completions
                builder = _ResponseBuilder(protocol)
                raw_response, raw_text, status, headers = self._call(endpoint, request)
                self._log_raw(protocol, raw_text, status, headers)
                if _waf_challenge(raw_text):
                    logger.error("中转返回 WAF 校验页面（协议：%s），停止重试", protocol)
                    raise _waf_error(self.base_url)
                builder.add_response(raw_response)
                response = builder.build()
                logger.info(
                    "model_response protocol=%s content_length=%d tool_calls=%d",
                    protocol,
                    len(response.content or ""),
                    len(response.tool_calls),
                )
                if not response.content and not response.tool_calls:
                    detail = self._empty_result_detail(raw_text, status)
                    if protocol != protocols[-1]:
                        logger.warning(
                            "模型返回空结果（%s），切换协议重试（%s -> 下一个）",
                            detail or "无原始响应体", protocol,
                        )
                        continue
                    raise ModelGatewayError(
                        f"模型通过 {protocol} 协议返回了空响应（{detail or '无原始响应体'}），"
                        "请检查中转协议兼容性或模型配置。"
                    )
                return response
            except ModelGatewayError:
                raise
            except Exception as error:
                error_body = _body_of(error)
                logger.error("模型调用异常（协议：%s）原始响应：%s", protocol, error_body)
                if _waf_challenge(error_body):
                    raise _waf_error(self.base_url) from error
                if protocol == protocols[-1] or not self._fallback_allowed(error):
                    self._raise_call_error(protocol, error)
        raise ModelGatewayError("模型中转尚未配置。")

    async def acomplete(self, messages: list[dict], *, tools: list[dict] | None = None,
                        tool_choice: str | dict | None = None) -> ModelResponse:
        """异步等待完整结果：需要完整文本或工具参数的场景使用。"""
        client = self._ensure_async_ready()
        protocols = self._protocols()
        for protocol in protocols:
            try:
                request = self._request(
                    protocol, messages, tools, tool_choice, stream=False
                )
                endpoint = client.responses if protocol == "responses" else client.chat.completions
                builder = _ResponseBuilder(protocol)
                raw_response, raw_text, status, headers = await self._acall(endpoint, request)
                self._log_raw(protocol, raw_text, status, headers)
                if _waf_challenge(raw_text):
                    logger.error("中转返回 WAF 校验页面（协议：%s），停止重试", protocol)
                    raise _waf_error(self.base_url)
                builder.add_response(raw_response)
                response = builder.build()
                logger.info(
                    "model_response protocol=%s content_length=%d tool_calls=%d",
                    protocol,
                    len(response.content or ""),
                    len(response.tool_calls),
                )
                if not response.content and not response.tool_calls:
                    detail = self._empty_result_detail(raw_text, status)
                    if protocol != protocols[-1]:
                        logger.warning(
                            "模型返回空结果（%s），切换协议重试（%s -> 下一个）",
                            detail or "无原始响应体", protocol,
                        )
                        continue
                    raise ModelGatewayError(
                        f"模型通过 {protocol} 协议返回了空响应（{detail or '无原始响应体'}），"
                        "请检查中转协议兼容性或模型配置。"
                    )
                return response
            except ModelGatewayError:
                raise
            except Exception as error:
                error_body = _body_of(error)
                logger.error("模型调用异常（协议：%s）原始响应：%s", protocol, error_body)
                if _waf_challenge(error_body):
                    raise _waf_error(self.base_url) from error
                if protocol == protocols[-1] or not self._fallback_allowed(error):
                    self._raise_call_error(protocol, error)
        raise ModelGatewayError("模型中转尚未配置。")

    async def aprobe(self, messages: list[dict], *, tools: list[dict] | None = None,
                     tool_choice: str | dict | None = None) -> list[dict]:
        """诊断用：逐个协议发起请求并返回原始响应，不做任何解析和回退。"""
        client = self._ensure_async_ready()
        results: list[dict] = []
        for protocol in self._protocols():
            request = self._request(protocol, messages, tools, tool_choice, stream=False)
            endpoint = client.responses if protocol == "responses" else client.chat.completions
            started = time.perf_counter()
            entry: dict[str, Any] = {
                "protocol": protocol,
                "base_url": self.base_url,
                "model": self.model,
                "request_headers": _redact(self._default_headers),
                "request": {key: value for key, value in request.items() if key != "api_key"},
            }
            try:
                _, raw_text, status, headers = await self._acall(endpoint, request)
                entry.update({
                    "status": status,
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                    "response_headers": headers,
                    "raw_body": raw_text[:2000],
                    "upstream_message": _upstream_message(_safe_json(raw_text)),
                    "waf_challenge": _waf_challenge(raw_text),
                })
            except Exception as error:
                entry.update({
                    "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
                    "error": repr(error)[:500],
                    "raw_body": _body_of(error),
                })
            results.append(entry)
        return results

    @staticmethod
    def _log_stream(stage: str, protocol: str, started: float, outcome: str = "") -> None:
        logger.info(
            "agent_timing stage=%s protocol=%s duration_ms=%.1f%s",
            stage, protocol, (time.perf_counter() - started) * 1000,
            f" outcome={outcome}" if outcome else "",
        )

    def stream_text(self, messages: list[dict]) -> Iterator[str]:
        client = self._ensure_ready()
        protocols = self._protocols()
        for protocol in protocols:
            started = time.perf_counter()
            sent = False
            try:
                endpoint = client.responses if protocol == "responses" else client.chat.completions
                for event in endpoint.create(**self._request(protocol, messages)):
                    text = _ResponseBuilder.text_delta(protocol, event)
                    if not text:
                        continue
                    if not sent:
                        self._log_stream("model_first_token", protocol, started)
                        sent = True
                    yield text
                self._log_stream("model_stream_total", protocol, started, "success")
                if not sent and protocol != protocols[-1]:
                    logger.warning("模型流式返回空内容，切换协议重试（%s -> 下一个）", protocol)
                    continue
                return
            except Exception as error:
                self._log_stream("model_stream_total", protocol, started, "error")
                error_body = _body_of(error)
                if _waf_challenge(error_body):
                    logger.error("中转返回 WAF 校验页面（协议：%s），停止重试", protocol)
                    raise _waf_error(self.base_url) from error
                if sent or protocol == protocols[-1] or not self._fallback_allowed(error):
                    self._raise_call_error(protocol, error)

    async def astream_text(self, messages: list[dict]) -> AsyncGenerator[str, None]:
        """普通聊天逐段返回；已经发送内容后禁止切换协议重新生成。"""
        client = self._ensure_async_ready()
        protocols = self._protocols()
        for protocol in protocols:
            started = time.perf_counter()
            sent = False
            try:
                endpoint = client.responses if protocol == "responses" else client.chat.completions
                stream = await endpoint.create(**self._request(protocol, messages))
                async with stream:
                    async for event in stream:
                        text = _ResponseBuilder.text_delta(protocol, event)
                        if not text:
                            continue
                        if not sent:
                            self._log_stream("model_first_token", protocol, started)
                            sent = True
                        yield text
                self._log_stream("model_stream_total", protocol, started, "success")
                if not sent and protocol != protocols[-1]:
                    logger.warning("模型流式返回空内容，切换协议重试（%s -> 下一个）", protocol)
                    continue
                return
            except Exception as error:
                self._log_stream("model_stream_total", protocol, started, "error")
                error_body = _body_of(error)
                if _waf_challenge(error_body):
                    logger.error("中转返回 WAF 校验页面（协议：%s），停止重试", protocol)
                    raise _waf_error(self.base_url) from error
                if sent or protocol == protocols[-1] or not self._fallback_allowed(error):
                    self._raise_call_error(protocol, error)

    @staticmethod
    def _to_responses_input(messages: list[dict]) -> list[dict]:
        converted = []
        for message in messages:
            role = message.get("role")
            if role == "tool":
                converted.append({"type": "function_call_output", "call_id": message.get("tool_call_id", ""),
                                  "output": message.get("content", "")})
                continue
            content = message.get("content")
            if role == "assistant" and message.get("tool_calls"):
                if content:
                    converted.append({"role": "assistant", "content": content})
                for call in message["tool_calls"]:
                    function = call.get("function", {})
                    converted.append({"type": "function_call", "call_id": call.get("id", ""),
                                      "name": function.get("name", ""),
                                      "arguments": function.get("arguments", "{}")})
                continue
            converted.append({"role": role, "content": content or ""})
        return converted

    @staticmethod
    def _to_responses_tool(tool: dict) -> dict:
        if tool.get("type") == "function" and "function" in tool:
            return {"type": "function", **tool["function"]}
        return tool

    @staticmethod
    def _to_responses_tool_choice(choice: str | dict) -> str | dict:
        if isinstance(choice, dict) and choice.get("type") == "function":
            # Air Outer 的 Responses 兼容层将 tool_choice 定义为字符串，
            # 不接受 OpenAI 原生 Responses API 的对象形式
            # {"type": "function", "name": "..."}。这里使用 required
            # 继续强制模型调用函数；当前意图解析请求只有一个函数工具。
            return "required"
        return choice
