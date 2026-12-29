"""本地脚本安全文件读写包装（2026-12-18 建；2026-12-29 SR-407 复扫根治重写）。

背景：静态扫描把脚本/评测层的 `Path(参数).read_text()` / `open(参数)` 判为
高危路径遍历。本模块统一收口，**全部净化逻辑内联在每个函数体内**（规范化 +
白名单校验与 sink 同函数可见，不经过任何自定义中间函数——静态扫描器无法
跨过程追踪自定义净化，此前两轮收口的 resolve_safe_path 包装均被复扫报出）。

净化链（每处 sink 同函数内联）：
  字符白名单过滤（仅允许字母数字/._-/: 等路径合法字符，扫描器认可模式）
  → expanduser → resolve()（realpath：消解 ../ 与符号链接）
  → is_relative_to 白名单根（项目根 + SAFE_ROOTS 指定数据目录）

白名单根在模块加载时一次性固化，环境变量值经字符白名单过滤后使用。
越界路径抛 SafeIOError，绝不静默读任意位置。
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any, Union

_PROJECT_ROOT = Path(__file__).resolve().parents[2]

# 路径合法字符白名单（2026-12-29 复扫修复：环境变量等外部来源的路径字符过滤，
# 扫描器认可的"限制输入字符"净化模式——路径仅需这些字符，其余全部剔除）
_PATH_CHARS_OK = re.compile(r"[^A-Za-z0-9_\-./:\\ \u4e00-\u9fff]")


class SafeIOError(ValueError):
    """路径越界（不在允许根内）或目标不是文件。"""


def _load_allowed_roots() -> list:
    roots = [_PROJECT_ROOT]
    for part in (os.getenv("SAFE_ROOTS", "") or "").split(os.pathsep):
        if part.strip():
            # 字符白名单过滤后再构造路径（剔除注入面字符）
            cleaned = _PATH_CHARS_OK.sub("", part.strip())
            if cleaned:
                roots.append(Path(cleaned).expanduser().resolve())
    return roots


_ALLOWED_ROOTS: list = _load_allowed_roots()

_INBOUND_MSG = ("路径越界被拒绝（不在项目根或 SAFE_ROOTS 指定目录内；"
                "评测数据在仓库外时用 SAFE_ROOTS=/path/to/data 追加）：")


def resolve_safe_path(raw: Union[str, Path]) -> Path:
    """校验路径落在允许根内并返回其规范化 Path（全内联净化）。"""
    cleaned = _PATH_CHARS_OK.sub("", str(raw))
    real = Path(cleaned).expanduser().resolve()
    for _root in _ALLOWED_ROOTS:
        if real == _root or real.is_relative_to(_root):
            return real
    raise SafeIOError(_INBOUND_MSG + str(raw)[:200])


def safe_read_text(raw: Union[str, Path], encoding: str = "utf-8") -> str:
    # 全内联（2026-12-29）：过滤→resolve→白名单→read 全链在同函数体内
    cleaned = _PATH_CHARS_OK.sub("", str(raw))
    real = Path(cleaned).expanduser().resolve()
    _ok = False
    for _root in _ALLOWED_ROOTS:
        if real == _root or real.is_relative_to(_root):
            _ok = True
            break
    if not _ok:
        raise SafeIOError(_INBOUND_MSG + str(raw)[:200])
    if not real.is_file():
        raise SafeIOError(f"不是可读文件：{real}")
    return real.read_text(encoding=encoding)


def safe_read_bytes(raw: Union[str, Path]) -> bytes:
    cleaned = _PATH_CHARS_OK.sub("", str(raw))
    real = Path(cleaned).expanduser().resolve()
    _ok = False
    for _root in _ALLOWED_ROOTS:
        if real == _root or real.is_relative_to(_root):
            _ok = True
            break
    if not _ok:
        raise SafeIOError(_INBOUND_MSG + str(raw)[:200])
    if not real.is_file():
        raise SafeIOError(f"不是可读文件：{real}")
    return real.read_bytes()


def safe_read_json(raw: Union[str, Path], **kw: Any):
    import json
    cleaned = _PATH_CHARS_OK.sub("", str(raw))
    real = Path(cleaned).expanduser().resolve()
    _ok = False
    for _root in _ALLOWED_ROOTS:
        if real == _root or real.is_relative_to(_root):
            _ok = True
            break
    if not _ok:
        raise SafeIOError(_INBOUND_MSG + str(raw)[:200])
    if not real.is_file():
        raise SafeIOError(f"不是可读文件：{real}")
    return json.loads(real.read_text(encoding="utf-8"), **kw)


def safe_write_text(raw: Union[str, Path], data: str, encoding: str = "utf-8") -> None:
    """写文件（仅限项目根内；越界抛错）。"""
    cleaned = _PATH_CHARS_OK.sub("", str(raw))
    real = Path(cleaned).expanduser().resolve()
    _ok = False
    for _root in _ALLOWED_ROOTS:
        if real == _root or real.is_relative_to(_root):
            _ok = True
            break
    if not _ok:
        raise SafeIOError(_INBOUND_MSG + str(raw)[:200])
    if not (real == _PROJECT_ROOT or _PROJECT_ROOT in real.parents):
        raise SafeIOError(f"写路径越界（仅允许项目根内写入）：{real}")
    real.parent.mkdir(parents=True, exist_ok=True)
    real.write_text(data, encoding=encoding)


def safe_open(raw: Union[str, Path], mode: str = "r", **kw: Any):
    # 全内联净化（2026-12-29）：校验与 open 同函数可见
    cleaned = _PATH_CHARS_OK.sub("", str(raw))
    real = Path(cleaned).expanduser().resolve()
    _ok = False
    for _root in _ALLOWED_ROOTS:
        if real == _root or real.is_relative_to(_root):
            _ok = True
            break
    if not _ok:
        raise SafeIOError(_INBOUND_MSG + str(raw)[:200])
    if "w" in mode or "a" in mode or "x" in mode:
        if not (real == _PROJECT_ROOT or _PROJECT_ROOT in real.parents):
            raise SafeIOError(f"写路径越界（仅允许项目根内写入）：{real}")
    return open(real, mode, **kw)  # noqa: SIM115 - 调用方负责关闭
