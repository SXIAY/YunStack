from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.agent.air_outer import CLIENT_HEADERS, headers_for_base_url
from app.agent.model_gateway import ModelGateway, ModelGatewayError


def make_gateway():
    gateway = ModelGateway(api_key="test-key", base_url="https://example.test/v1", model="gpt-6.1-sol")
    gateway._client = SimpleNamespace(responses=SimpleNamespace(create=Mock()))
    return gateway


def test_complete_uses_responses_api_and_converts_tool_call():
    gateway = make_gateway()
    gateway._client.responses.create.return_value = SimpleNamespace(
        output=[
            SimpleNamespace(
                type="function_call",
                call_id="call-1",
                name="lookup",
                arguments='{"q":"x"}',
            ),
        ],
        output_text="",
    )
    messages = [{"role": "user", "content": "find x"}]
    tools = [{"type": "function", "function": {"name": "lookup", "description": "find", "parameters": {"type": "object"}}}]

    result = gateway.complete(messages, tools=tools, tool_choice={"type": "function", "function": {"name": "lookup"}})

    sent = gateway._client.responses.create.call_args.kwargs
    assert sent["input"] == [{"role": "user", "content": "find x"}]
    assert sent["tools"] == [{"type": "function", "name": "lookup", "description": "find", "parameters": {"type": "object"}}]
    assert sent["tool_choice"] == "required"
    assert sent["stream"] is False
    assert result.tool_calls[0].id == "call-1"
    assert result.tool_calls[0].name == "lookup"


def test_complete_converts_tool_history_for_responses():
    gateway = make_gateway()
    gateway._client.responses.create.return_value = SimpleNamespace(
        output=[],
        output_text="done",
    )
    messages = [
        {"role": "assistant", "content": None, "tool_calls": [{"id": "call-1", "type": "function", "function": {"name": "lookup", "arguments": "{}"}}]},
        {"role": "tool", "tool_call_id": "call-1", "content": "result"},
    ]

    gateway.complete(messages)

    assert gateway._client.responses.create.call_args.kwargs["input"] == [
        {"type": "function_call", "call_id": "call-1", "name": "lookup", "arguments": "{}"},
        {"type": "function_call_output", "call_id": "call-1", "output": "result"},
    ]


def test_acomplete_uses_non_streaming_responses_response():
    gateway = make_gateway()
    gateway._async_client = SimpleNamespace(responses=SimpleNamespace(create=AsyncMock(return_value=
        SimpleNamespace(output=[SimpleNamespace(
            type="function_call",
            call_id="call-2",
            name="lookup",
            arguments='{"q":"async"}',
        )], output_text="")
    )))

    import asyncio

    result = asyncio.run(
        gateway.acomplete(
            [{"role": "user", "content": "find async"}],
            tools=[{"type": "function", "function": {"name": "lookup"}}],
            tool_choice={"type": "function", "function": {"name": "lookup"}},
        )
    )

    sent = gateway._async_client.responses.create.call_args.kwargs
    assert sent["stream"] is False
    assert result.tool_calls[0].id == "call-2"
    assert result.tool_calls[0].arguments == '{"q":"async"}'


def test_stream_text_yields_responses_text_deltas():
    gateway = make_gateway()
    gateway._client.responses.create.return_value = [
        SimpleNamespace(type="response.output_text.delta", delta="hello"),
        SimpleNamespace(type="response.completed"),
        SimpleNamespace(type="response.output_text.delta", delta=" world"),
    ]

    assert list(gateway.stream_text([{"role": "user", "content": "hi"}])) == ["hello", " world"]
    assert gateway._client.responses.create.call_args.kwargs["stream"] is True


def test_explicit_responses_falls_back_to_chat_completions_when_empty():
    gateway = make_gateway()
    gateway._client.responses.create.return_value = SimpleNamespace(output=[], output_text="")
    gateway._client.chat = SimpleNamespace(completions=SimpleNamespace(create=Mock(return_value=
        SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="fallback works", tool_calls=[]),
        )])
    )))

    result = gateway.complete([{"role": "user", "content": "hello"}])

    assert result.content == "fallback works"
    assert gateway._client.chat.completions.create.call_args.kwargs["stream"] is False


def test_auto_falls_back_to_chat_completions_when_responses_is_missing():
    gateway = make_gateway()
    missing_endpoint = RuntimeError("route not found")
    missing_endpoint.status_code = 404
    gateway._client.responses.create.side_effect = missing_endpoint
    gateway._client.chat = SimpleNamespace(completions=SimpleNamespace(create=Mock(return_value=
        SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="fallback works", tool_calls=[]),
        )])
    )))

    result = gateway.complete([{"role": "user", "content": "hello"}])

    assert result.content == "fallback works"
    assert gateway._client.chat.completions.create.call_args.kwargs["stream"] is False


def test_explicit_chat_completions_mode_skips_responses():
    gateway = make_gateway()
    gateway.api_mode = "chat_completions"
    gateway._client.chat = SimpleNamespace(completions=SimpleNamespace(create=Mock(return_value=
        SimpleNamespace(choices=[SimpleNamespace(
            message=SimpleNamespace(content="chat protocol", tool_calls=[]),
        )])
    )))

    result = gateway.complete([{"role": "user", "content": "hello"}])

    gateway._client.responses.create.assert_not_called()
    assert result.content == "chat protocol"


def test_extra_headers_are_specific_to_air_outer():
    assert headers_for_base_url("https://ps.air-outer.com/v1") == CLIENT_HEADERS
    assert headers_for_base_url("https://api.example.com/v1") == {}


def test_configure_removes_headers_from_previous_relay():
    gateway = ModelGateway(
        api_key="test-key",
        base_url="https://ps.air-outer.com/v1",
        model="deepseek-v4.1-flash",
        default_headers=CLIENT_HEADERS,
    )

    gateway.configure(
        api_key="other-key",
        base_url="https://api.example.com/v1",
        model="other-model",
        api_mode="chat_completions",
        default_headers={},
    )

    assert gateway._client._custom_headers == {}
    assert gateway._async_client._custom_headers == {}

    gateway._client.close()


def test_complete_raises_when_all_protocols_return_empty():
    gateway = make_gateway()
    gateway._client.chat = SimpleNamespace(
        completions=SimpleNamespace(
            create=Mock(return_value=SimpleNamespace(choices=[]))
        )
    )
    gateway._client.responses.create.return_value = SimpleNamespace(
        output=[], output_text=""
    )

    with pytest.raises(ModelGatewayError, match="返回了空响应"):
        gateway.complete([{"role": "user", "content": "hello"}])


def test_acomplete_raises_when_all_protocols_return_empty():
    gateway = make_gateway()
    gateway._async_client = SimpleNamespace(
        responses=SimpleNamespace(
            create=AsyncMock(return_value=SimpleNamespace(output=[], output_text=""))
        ),
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=AsyncMock(return_value=SimpleNamespace(choices=[]))
            )
        ),
    )

    import asyncio

    with pytest.raises(ModelGatewayError, match="返回了空响应"):
        asyncio.run(gateway.acomplete([{"role": "user", "content": "hello"}]))


def test_waf_challenge_page_is_reported_as_ip_block():
    """中转前置 WAF 返回 HTTP 200 + HTML 校验页时，必须直接报错而不是回退协议。"""
    from app.agent.model_gateway import _waf_challenge

    waf_page = (
        '<!doctype html> <meta charset="UTF-8"> '
        '<meta name="aliyun_waf_aa" content="ff92"> <title></title> <script>/* v2.0.1 */</script>'
    )
    assert _waf_challenge(waf_page) is True
    assert _waf_challenge('{"choices": []}') is False

    class _RawEndpoint:
        """模拟 with_raw_response：HTTP 200，但响应体是 WAF 校验页。"""

        def create(self, **kwargs):
            return SimpleNamespace(
                http_response=SimpleNamespace(status_code=200, headers={}, text=waf_page),
                parse=lambda: SimpleNamespace(output=[], output_text=""),
            )

    gateway = make_gateway()
    gateway._client.responses = SimpleNamespace(with_raw_response=_RawEndpoint())
    gateway._client.chat = SimpleNamespace(completions=SimpleNamespace(create=Mock()))

    with pytest.raises(ModelGatewayError, match="WAF"):
        gateway.complete([{"role": "user", "content": "hello"}])

    gateway._client.chat.completions.create.assert_not_called()
