"""YunStackAgent 桌面版启动入口（第一版使用系统浏览器）。"""
from __future__ import annotations

import logging
import threading
import time
import urllib.error
import urllib.request
import webbrowser

import uvicorn

from app.main import app
from app.runtime_paths import user_data_root

HOST = "127.0.0.1"
PORT = 8765
URL = f"http://{HOST}:{PORT}/"


def main() -> None:
    data_dir = user_data_root()
    data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=data_dir / "yunstack.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        encoding="utf-8",
    )

    config = uvicorn.Config(
        app,
        host=HOST,
        port=PORT,
        log_level="info",
        reload=False,
    )
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="yunstack-api", daemon=True)
    thread.start()

    health_url = f"http://{HOST}:{PORT}/health"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if not thread.is_alive():
            raise RuntimeError("YunStack 服务启动失败，请查看 data/yunstack.log。")
        try:
            with urllib.request.urlopen(health_url, timeout=1) as response:
                if response.status == 200:
                    webbrowser.open(URL)
                    break
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(0.5)
    else:
        server.should_exit = True
        raise TimeoutError("YunStack 启动超时，请查看 data/yunstack.log。")

    print(f"YunStack 已启动：{URL}")
    print("关闭此窗口即可停止服务。")
    try:
        while thread.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        server.should_exit = True
        thread.join(timeout=10)


if __name__ == "__main__":
    main()
