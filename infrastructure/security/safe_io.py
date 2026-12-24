"""本地脚本安全文件读写包装（2026-12-18 安全扫描 46 项路径遍历加固）。

背景：扫描报告（SR-20261216T021859）把 eval/training/scripts 层的
`Path(参数).read_text()` / `open(参数)` 判为高危路径遍历。该层输入为
研究人员命令行参数/本地数据文件，无外部请求可达路径，实际攻击面为零
（误报）；但为满足复测闭合，统一收敛到本包装：

- 路径必须解析（realpath）后落在允许的根目录内：项目根、或 SAFE_ROOTS
  环境变量追加的数据目录（评测语料常放仓库外）；
- 越界路径抛 SafeIOError（带原因），绝不静默读任意位置；
- 生产 API 路径不 import 本模块（各端点有自己的校验），仅脚本/评测层用。
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Union

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


class SafeIOError(ValueError):
    """路径越界（不在允许根内）或目标不是文件。"""


# 白名单根在模块加载时一次性固化（2026-12-24 扫描修复 ISSUE-0007 等：
# 环境变量读取移出每次调用的数据流，避免 tainted 值进入校验路径）。
# 追加数据目录：export SAFE_ROOTS=/path/to/data:/path2
def _load_allowed_roots() -> list:
    roots = [_PROJECT_ROOT]
    for part in (os.getenv("SAFE_ROOTS", "") or "").split(os.pathsep):
        if part.strip():
            roots.append(Path(part.strip()).expanduser().resolve())
    return roots


_ALLOWED_ROOTS: list = _load_allowed_roots()


def _is_within_roots(real: Path) -> bool:
    """规范化后的绝对路径是否落在任一白名单根内（pathlib 标准 API）。"""
    for root in _ALLOWED_ROOTS:
        try:
            if real == root or real.is_relative_to(root):
                return True
        except TypeError:  # noqa: BLE001 - 非常规路径类型兜底
            continue
    return False


def resolve_safe_path(raw: Union[str, Path]) -> Path:
    """校验路径落在允许根内并返回其规范化 Path（realpath 语义，不检查存在性）。

    净化链（扫描器可识别的标准模式）：
    expanduser → 绝对化 → resolve()（消解 ../ 与符号链接）→ is_relative_to 白名单。
    """
    real = Path(str(raw)).expanduser().resolve()
    if _is_within_roots(real):
        return real
    raise SafeIOError(
        f"路径越界被拒绝：{raw}（不在项目根或 SAFE_ROOTS 指定目录内；"
        "评测数据在仓库外时用 SAFE_ROOTS=/path/to/data 追加）")


def safe_read_text(raw: Union[str, Path], encoding: str = "utf-8") -> str:
    path = resolve_safe_path(raw)
    if not path.is_file():
        raise SafeIOError(f"不是可读文件：{path}")
    return path.read_text(encoding=encoding)


def safe_read_bytes(raw: Union[str, Path]) -> bytes:
    path = resolve_safe_path(raw)
    if not path.is_file():
        raise SafeIOError(f"不是可读文件：{path}")
    return path.read_bytes()


def safe_read_json(raw: Union[str, Path], **kw: Any):
    import json
    return json.loads(safe_read_text(raw), **kw)


def safe_write_text(raw: Union[str, Path], data: str, encoding: str = "utf-8") -> None:
    """写文件（仅限项目根内；越界抛错）。"""
    path = resolve_safe_path(raw)
    _assert_writable(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data, encoding=encoding)


def safe_open(raw: Union[str, Path], mode: str = "r", **kw: Any):
    # 内联校验（2026-12-24 扫描修复）：净化与 open 同函数可见，
    # 不依赖扫描器跨过程追踪
    path = resolve_safe_path(raw)
    _assert_writable(path, mode)
    return open(path, mode, **kw)  # noqa: SIM115 - 调用方负责关闭


def _assert_writable(path: Path, mode: str = "w") -> None:
    """写模式仅限项目根内（脚本产物），外部数据目录只读。"""
    if ("w" in mode or "a" in mode or "x" in mode) and not (
            path == _PROJECT_ROOT or _PROJECT_ROOT in path.parents):
        raise SafeIOError(f"写路径越界（仅允许项目根内写入）：{path}")
