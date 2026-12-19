"""测试当前配置的 OpenAI 兼容中转。

脚本会依次列出可用模型并发送一条真实消息。支持项目 .env 中的
MODEL_* 配置，也兼容原有的 OPENROUTER_* / AIR_OUTER_* 配置。

运行：python scripts/test_model.py
"""

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.agent.air_outer import create_model_gateway


def main() -> None:
    gateway = create_model_gateway()
    models: list[str] = []
    models_error = ""

    try:
        client = gateway._ensure_ready()
        try:
            models = [model.id for model in client.models.list().data]
        except Exception as error:
            # 部分兼容中转不实现 /models，但仍可直接测试聊天接口。
            models_error = str(error)

        result = gateway.complete([
            {"role": "user", "content": "请只回复：模型连接成功"},
        ])
    finally:
        asyncio.run(gateway.aclose())

    if not result.content:
        raise SystemExit("接口已连通，但模型没有返回文本。")

    print(f"中转地址：{gateway.base_url}")
    print(f"模型：{gateway.model}")
    print(f"协议：{gateway.api_mode}")
    if models:
        print(f"可用模型：{', '.join(models)}")
    elif models_error:
        print(f"模型列表接口不可用，已跳过：{models_error}")
    else:
        print("可用模型：接口未返回模型列表")
    print(f"模型回复：{result.content.strip()}")


if __name__ == "__main__":
    main()