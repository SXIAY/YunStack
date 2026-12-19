"""Manual smoke test for the configured Responses API relay.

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

load_dotenv()


def main() -> None:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    base_url = os.getenv("OPENROUTER_API_URL", "").strip()
    model = os.getenv("OPENROUTER_MODEL", "").strip()
    if not api_key or not base_url or not model:
        raise SystemExit("请先在 .env 中配置 OPENROUTER_API_KEY、OPENROUTER_API_URL 和 OPENROUTER_MODEL")

    client = OpenAI(
        base_url=base_url,
        api_key=api_key,
        default_headers=headers_for_base_url(base_url),
    )
    try:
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
