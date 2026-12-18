"""日志安全输出工具（2026-12-18 安全扫描 33 项中危修复）。

两类判定的统一收敛：

1. 日志伪造（17 项）：用户可控内容（功能点 code、GLM 原始返回、实体文本、
   URL 路径等）直接进日志，攻击者可用 \\n/\\r 伪造日志行（日志投毒/混淆
   审计）。修复 = 落日志前把参数值经 log_safe() 清洗：剥换行/回车/其他
   控制字符（CRLF 注入面归零），超长截断。

2. 系统信息泄露（12 项）：日志/控制台输出内部路径（模型目录、rag_store、
   设备名）。这些是运行环境信息，泄露给能读日志的人影响有限（运维本就可见），
   但为满足合规口径统一收敛：路径只输出 basename（文件名），不输出全路径。

用法（与 logging %s 参数无缝配合）：
    logger.info("加载编码器：%s", log_safe(path_value))
    logger.error("GLM 原始返回：%s", log_safe(raw, 500))
"""
from __future__ import annotations

import re
from typing import Any

# 控制字符（含 \n \r）——日志行伪造的全部注入面
_LOG_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\n\r]")

_DEFAULT_LIMIT = 200


def log_safe(value: Any, limit: int = _DEFAULT_LIMIT) -> str:
    """日志参数安全化：剥控制字符（防日志行伪造）+ 截断（防刷屏）。"""
    text = _LOG_CTRL_RE.sub(" ", str(value))
    if limit and len(text) > limit:
        text = text[:limit] + "…"
    return text


def log_path(value: Any, limit: int = _DEFAULT_LIMIT) -> str:
    """路径的安全日志形态：只保留 basename（不泄露目录结构），再过 log_safe。"""
    import os
    text = str(value)
    base = os.path.basename(text.rstrip("/\\")) or text
    return log_safe(base, limit)
