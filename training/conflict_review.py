"""冲突二次审核（rule.pdf 第11条：规则与 LLM 冲突时，把结构化证据送二次审核 prompt）。

仅对后置引擎标记为冲突的句子调用一次 GLM，在"LLM 原判 vs 规则建议"间裁定。
证据不足时不破坏 LLM 原判（回退到 llm_label）。
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from infrastructure.llm.glm_client import glm_client
from training.config import GLM_TEMPERATURE
from training.profile import get_profile

logger = logging.getLogger(__name__)

# 审核标签同义簇（2026-12-19 验收修复）：GLM 审核偶发不在给定标签集内作答，
# 返回同义/近形写法（如合法集是论文五分类时返回"结果"简写、英文集时返回
# "Result" 单数）。簇内多写法互认同，映射目标必须唯一命中合法集才采用。
_LABEL_SYNONYM_CLUSTERS: list = [
    {"研究背景", "背景", "background"},
    {"研究目的", "目的", "objective", "objectives", "aim", "purpose"},
    {"研究方法", "方法", "methods", "method", "methodology", "materials and methods"},
    {"研究结果", "结果", "results", "result", "finding", "findings"},
    {"研究结论", "结论", "conclusion", "conclusions", "summary"},
    {"支持", "支持性", "正面", "肯定"},
    {"中立", "客观", "客观陈述"},
    {"有局限性", "局限性", "不足", "指出了不足"},
]


def _map_review_label(final: str, allowed) -> str:
    """把审核返回的越界标签映射回合法集；唯一命中才返回，否则空串。

    顺序：空白归一 → 大小写不敏感精确 → 同义簇 → 唯一子串（如"结果"↔
    "研究结果"、"Result"↔"Results"）。子串/簇命中不唯一时宁可放弃（回退
    原判），不做语义硬翻译。
    """
    import re as _re

    def _norm(s: str) -> str:
        return _re.sub(r"\s+", "", str(s)).strip()

    f = _norm(final)
    if not f:
        return ""
    low = f.lower()
    by_low: dict = {}
    for a in allowed:
        by_low.setdefault(_norm(a).lower(), a)
    if low in by_low:
        return by_low[low]
    for cluster in _LABEL_SYNONYM_CLUSTERS:
        cn = {_norm(c).lower() for c in cluster}
        if low in cn:
            hits = {a for a in allowed if _norm(a).lower() in cn}
            if len(hits) == 1:
                return hits.pop()
            return ""  # 簇内多义（如合法集同时含"研究目的"和"目的"）不猜
    substr_hits = {a for a in allowed if _norm(a) and (_norm(a) in f or f in _norm(a))}
    if len(substr_hits) == 1:
        return substr_hits.pop()
    return ""


def review(
    sentence: str,
    context: Optional[List[str]] = None,
    llm_label: str = "",
    rule_suggestion: str = "",
    evidence: Optional[List[Dict[str, Any]]] = None,
    temperature: float = GLM_TEMPERATURE,
    client=None,
    strict: bool = False,
    review_system: str = "",
    valid_labels: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """对冲突句做二次审核。

    返回 {final_label, reason}。审核失败（GLM 调用异常/返回非法标签）时回退
    LLM 原判并留痕，不向上抛错（2026-12-19 验收修复：单句审核问题不应让
    整个任务失败；strict 参数保留兼容旧调用方，不再触发 raise）。
    """
    context = context or []
    evidence = evidence or []

    ev_lines = []
    for e in evidence:
        ev_lines.append(
            f"- 规则 {e.get('rule')} 建议判【{e.get('target')}】"
            f"（证据维度：{e.get('dims')}，等级：{e.get('level')}）：{e.get('description')}"
        )
    ev_text = "\n".join(ev_lines) if ev_lines else "（无规则证据）"

    ctx_text = ""
    if context:
        ctx_text = "上下文（前后句）：\n" + "\n".join(context) + "\n\n"

    user_prompt = (
        f"{ctx_text}"
        f"待判定句子：{sentence}\n\n"
        f"模型原判：【{llm_label or '未判定'}】\n"
        f"规则建议：【{rule_suggestion or '无'}】\n"
        f"规则证据：\n{ev_text}\n\n"
        f"请裁定该句最终语步标签。"
    )

    try:
        system_prompt = review_system or get_profile().review_system
        data = (client or glm_client).chat_json(system_prompt, user_prompt, temperature=temperature)
    except Exception as exc:  # noqa: BLE001
        # 2026-12-19 验收修复：strict 不再向上抛。审核是"锦上添花"环节，
        # 单句审核失败（网络抖动/限流重试耗尽）不应让整个任务 500——
        # 回退 LLM 原判并留痕（聚合并发实测：偶发失败全部源自审核 raise）
        logger.warning("冲突审核 GLM 调用失败，回退 LLM 原判 %s: %s", llm_label, exc)
        return {"final_label": llm_label, "reason": "审核失败，回退 LLM 原判"}

    if isinstance(data, dict) and "data" in data and isinstance(data["data"], dict):
        data = data["data"]

    final = str(data.get("final_label", "")).strip() if isinstance(data, dict) else ""
    reason = str(data.get("reason", "")).strip() if isinstance(data, dict) else ""

    allowed_labels = set(valid_labels or get_profile().moves)
    if final not in allowed_labels:
        mapped = _map_review_label(final, allowed_labels)
        if mapped:
            logger.warning("冲突审核返回同义标签 %r，已映射为 %r", final, mapped)
            final = mapped
        else:
            # 2026-12-19 验收修复：映射不中回退 LLM 原判（不再 raise）。
            # 根因侧已由请求级 profile 快照消灭并发竞态（合法集被切错曾让
            # 合法的 '研究结果' 被误判非法 raise）；此处兜底覆盖模型真越界
            logger.warning("冲突审核返回非法标签 %r（合法集 %s），回退 LLM 原判 %s",
                           final, sorted(allowed_labels), llm_label)
            return {"final_label": llm_label, "reason": f"审核返回非法标签，回退原判。{reason}"}

    return {"final_label": final, "reason": reason}


if __name__ == "__main__":
    # 不实际调用 GLM，仅打印 prompt 样例
    user = (
        "上下文（前后句）：\n已有研究表明，图神经网络能够处理非欧氏数据。\n\n"
        "待判定句子：已有研究表明，图神经网络能够处理非欧氏数据。\n\n"
        "模型原判：【研究结果】\n规则建议：【研究背景】\n"
        "规则证据：\n- 规则 MR-ZH-002 建议判【研究背景】（证据维度：['research_actor','evidence_type']，等级：soft）\n\n"
        "请裁定该句最终语步标签。"
    )
    print("=== 二次审核 user prompt 样例 ===")
    print(user)
