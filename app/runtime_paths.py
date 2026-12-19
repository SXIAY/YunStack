"""运行时路径管理。

开发模式下，资源和可写数据都位于项目目录；
PyInstaller onedir 模式下：
- 只读资源从 PyInstaller 解包目录读取；
- SQLite、日志等可写数据放在 EXE 同级目录，避免写入临时目录。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from dotenv import load_dotenv


def is_frozen() -> bool:
    """判断当前进程是否由 PyInstaller 运行。"""
    return bool(getattr(sys, "frozen", False))


def is_vercel() -> bool:
    """判断当前进程是否运行在 Vercel Functions。"""
    return os.getenv("VERCEL", "").strip() == "1"


def project_root() -> Path:
    """返回开发环境项目根目录。"""
    return Path(__file__).resolve().parents[1]


def bundle_root() -> Path:
    """返回只读资源根目录。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))
    return project_root()


def executable_root() -> Path:
    """返回 EXE 所在目录；开发环境返回项目根目录。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return project_root()


def resource_path(*parts: str) -> Path:
    """拼接只读资源路径，例如 frontend/dist 或 data/course。"""
    return bundle_root().joinpath(*parts)


def user_data_root() -> Path:
    """返回可写用户数据目录。

    Vercel Function 的项目目录只读，因此临时文件放在 /tmp。注意：
    Vercel 的 /tmp 不是持久化存储，正式用户数据应迁移到托管数据库。
    """
    if is_vercel():
        return Path(os.getenv("TMPDIR", "/tmp")) / "yunstack-data"
    return executable_root() / "data"


def user_data_path(*parts: str) -> Path:
    """拼接可写用户数据路径。"""
    return user_data_root().joinpath(*parts)


def load_environment() -> None:
    """加载运行配置。

    桌面版优先读取 EXE 同级 .env；开发版读取项目根目录 .env。
    不覆盖已经由系统环境变量提供的值。
    """
    candidates: list[Path] = []
    external_env = executable_root() / ".env"
    if external_env.is_file():
        candidates.append(external_env)

    project_env = project_root() / ".env"
    if project_env.is_file() and project_env not in candidates:
        candidates.append(project_env)

    for env_file in candidates:
        load_dotenv(env_file, override=False)
