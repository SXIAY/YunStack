"""聊天模型默认配置和供应商兼容逻辑。

配置层根据 ``VERCEL=1`` 自动选择：
- 本地/桌面：LOCAL_CHAT_*
- Vercel：VERCEL_CHAT_*

本模块只处理聊天模型，不读取 Embedding 配置。
"""

from urllib.parse import urlparse

from app.agent.model_gateway import ModelGateway
from app.config import load_settings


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
    """根据运行环境创建聊天模型网关。

    本地读取 LOCAL_CHAT_*，Vercel 读取 VERCEL_CHAT_*；具体选择已在
    :func:`app.config.load_settings` 中完成。
    """
    config = load_settings()
    if not config.CHAT_API_KEY:
        prefix = "VERCEL_CHAT" if config.environment == "vercel" else "LOCAL_CHAT"
        raise ValueError(f"请先配置 {prefix}_API_KEY。")

    return ModelGateway(
        api_key=config.CHAT_API_KEY,
        base_url=config.CHAT_API_URL or UPSTREAM_BASE_URL,
        model=config.CHAT_MODEL or MODEL,
        api_mode=config.CHAT_API_MODE or "auto",
        default_headers=headers_for_base_url(config.CHAT_API_URL),
    )


# 兼容已有测试和导入；新代码统一使用 create_model_gateway。
create_air_outer_gateway = create_model_gateway
