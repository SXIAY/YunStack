"""Manual smoke test for the configured chat model relay.

Run with: python tests/model_test.py
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.agent.air_outer import headers_for_base_url
from app.config import load_settings

load_dotenv()


def main() -> None:
    config = load_settings()
    api_key = config.CHAT_API_KEY
    base_url = config.CHAT_API_URL
    model = config.CHAT_MODEL
    api_mode = config.CHAT_API_MODE
    if not api_key or not base_url or not model:
        raise SystemExit("请先配置 LOCAL_CHAT_*（本地）或 VERCEL_CHAT_*（Vercel）变量")

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
        default_headers=headers_for_base_url(base_url),
    )
    try:
        if api_mode == "chat_completions":
            response = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "你是谁？请用一句话介绍自己。"}],
                stream=False,
            )
            print(response.choices[0].message.content or "")
        else:
            for event in client.responses.create(
                model=model,
                input="你是谁？请用一句话介绍自己。",
                stream=True,
            ):
                if event.type == "response.output_text.delta":
                    print(event.delta, end="", flush=True)
            print()
    except Exception as exc:
        print(f"模型调用失败：{exc}")


if __name__ == "__main__":
    main()
