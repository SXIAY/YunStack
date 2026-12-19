"""模型中转默认配置和供应商兼容逻辑。

项目支持任意 OpenAI 兼容中转。Air Outer 会校验客户端标识，因此只有它的
地址会自动携带 ``originator: codex_cli_rs`` 请求头；其他中转不发送该标识。
"""

import os
from urllib.parse import urlparse

from app.agent.model_gateway import ModelGateway
from app.runtime_paths import load_environment


UPSTREAM_BASE_URL = "https://ps.air-outer.com/v1"
MODEL = "deepseek-v4.1-flash"
CLIENT_HEADERS = {"originator": "codex_cli_rs"}


def headers_for_base_url(base_url: str) -> dict[str, str]:
    """返回指定中转需要的额外请求头，不使用 CC Switch 本地配置。"""
    hostname = (urlparse(base_url).hostname or "").lower()
    if hostname == "ps.air-outer.com":
        return dict(CLIENT_HEADERS)
    return {}


def create_model_gateway() -> ModelGateway:
    """从项目环境变量创建默认网关，供任意 OpenAI 兼容中转使用。"""
    load_environment()
    api_key = (
        os.getenv("MODEL_API_KEY", "").strip()
        or os.getenv("AIR_OUTER_API_KEY", "").strip()
        or os.getenv("OPENROUTER_API_KEY", "").strip()
    )
    base_url = (
        os.getenv("MODEL_API_URL", "").strip()
        or os.getenv("OPENROUTER_API_URL", "").strip()
        or UPSTREAM_BASE_URL
    )
    model = (
        os.getenv("MODEL_NAME", "").strip()
        or os.getenv("OPENROUTER_MODEL", "").strip()
        or MODEL
    )
    if not api_key:
        raise ValueError("请先在项目 .env 中设置 MODEL_API_KEY 或 OPENROUTER_API_KEY。")

    return ModelGateway(
        api_key=api_key,
        base_url=base_url,
        model=model,
        api_mode=(
            os.getenv("MODEL_API_MODE", "").strip()
            or os.getenv("AIR_OUTER_API_MODE", "").strip()
            or os.getenv("OPENAI_API_MODE", "").strip()
            or "auto"
        ),
        default_headers=headers_for_base_url(base_url),
    )


# 兼容已有测试和导入；新代码统一使用 create_model_gateway。
create_air_outer_gateway = create_model_gateway
