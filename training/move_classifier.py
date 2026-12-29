"""语步分类器（分层式混合架构）。

流程（rule.pdf 第11条：规则不直接覆盖 LLM，只调分/触发复核）：
  摘要 → [Prompt: 抽象原则] → GLM 主调用 → 5 段划分
       → [后置规则引擎: 确定性校验 + pattern 证据 + 调分 + 冲突检测]
       → 冲突句 → [二次审核: 结构化证据送 GLM 裁定]
       → 重拼最终 spans + 证据 + 置信度
"""
from __future__ import annotations
import re

import json
import logging
from typing import Any, Dict, List, Optional

from infrastructure.llm.glm_client import glm_client
from training.config import GLM_TEMPERATURE
from training.conflict_review import review as conflict_review
from training.profile import get_profile
from training.rule_engine import reassemble_spans, repair_span_verbatim, verify_and_adjust
from training.rule_lib import RuleLib
from infrastructure.security.log_safe import log_safe  # 扫描加固(2026-12-18)

import os  # 2026-12-29 内联净化依赖

logger = logging.getLogger(__name__)

# LLM 摘录标点修复（2026-11-30 用户实测：GLM 偶发丢摘录中的逗号——"本文从
# PEER 数据库选取地震动记录先利用…"丢"记录，"后的逗号——非逐字子串导致
# 逐字校验/小句切分/原文定位全链失守：方法段 start/end=null 前端降级显示
# 句序号、背景被小句对齐层顺势吞并方法内容）。修复：去空白+去标点后在
# 原文做唯一窗口匹配，命中则回写原文切片（含紧邻尾标点），歧义/未命中
# 原样返回不硬修）
def _call_llm(abstract: str, rule_lib: RuleLib, temperature: float, client=None,
              profile=None) -> tuple:
    """GLM 主调用（prompt 只含抽象判定原则，不逐条拼规则）。

    返回 (spans, ok)。GLM 调用失败时直接抛出异常，不使用本地规则代替。
    profile: 请求级 Profile 快照。并发下多请求共享进程时 get_profile() 全局
    单例会被并发切换（zh/en 互踩，GLM 主调用 2-4s 窗口内被切走后 moves 键
    错乱、审核合法集错判 → 任务级 500，2026-12-19 聚合并发实测复现），
    由 classify_full 请求入口快照后显式传入。
    """
    p = profile or get_profile()
    system_prompt = rule_lib.render_principles_prompt() + rule_lib.render_few_shot()
    user_prompt = p.classify_user_prompt.format(abstract=abstract)
    model_client = client or glm_client
    # 模型偶发返回合法 JSON 但五个语步全空（结构漂移/整串双重编码/极低概率抖动，
    # 2026-10-08 在线测试实测约 1/26 概率）：旧逻辑静默置空，上层只能报
    # "GLM 未返回有效结果"且无现场可查。这里先拆常见包裹结构，仍全空则原参
    # 重试一次，并记录原始结构片段供事后定位。
    data: Any = {}
    spans: Dict[str, str] = {}
    for attempt in range(2):
        data = model_client.chat_json(system_prompt, user_prompt, temperature=temperature)
        if isinstance(data, str):  # json_object 模式下偶发整串再包一层引号
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                data = {}
        if isinstance(data, dict) and "data" in data and isinstance(data["data"], dict):
            data = data["data"]
        if (isinstance(data, dict) and isinstance(data.get("spans"), dict)
                and not any(m in data for m in p.moves)):
            data = data["spans"]
        spans = {}
        for m in p.moves:
            v = data.get(m, "") if isinstance(data, dict) else ""
            spans[m] = str(v).strip() if v else ""
        if any(spans.values()):
            break
        logger.warning("GLM 返回全空语步（attempt %d/2），原始结构片段：%s", attempt + 1, re.sub(r"[\x00-\x1f]", " ", str(data))[:300])
    # LLM 自评的语步级置信度（含判空确信度），作为梯度置信度的基础分，替代固定 0.70
    llm_conf = data.get("move_confidence", {}) if isinstance(data, dict) else {}
    if not isinstance(llm_conf, dict):
        llm_conf = {}
    llm_conf = {m: float(llm_conf[m]) for m in p.moves
                if isinstance(llm_conf.get(m), (int, float)) and 0.0 <= float(llm_conf[m]) <= 1.0}
    ok = any(spans.values())
    return spans, ok, llm_conf


def classify_full(
    abstract: str,
    rule_lib: RuleLib,
    temperature: float = GLM_TEMPERATURE,
    do_review: bool = True,
    domain: Optional[str] = None,
    client=None,
    profile=None,
) -> Dict[str, Any]:
    """完整分类流程，返回 spans + 证据 + 置信度。

    do_review: 是否对冲突句触发二次审核（训练批量评估时可关闭以省调用，
               但默认开启以测量真实系统效果）。
    profile:   请求级 Profile 快照（防并发全局切换竞态，见 _call_llm 注释）。
               不传时回退读全局（训练/单测等单线程场景行为不变）。
    """
    p = profile or get_profile()
    model_client = client or glm_client
    spans_llm, llm_ok, llm_conf = _call_llm(abstract, rule_lib, temperature, model_client,
                                            profile=p)
    # 标点修复（2026-11-30）：LLM 摘录偶发丢逗号 → 非逐字 → 下游逐字校验/
    # 小句切分/定位全链失守。出仓前统一修复回原文切片（唯一命中才修）
    spans_llm = {m: repair_span_verbatim(v, abstract) for m, v in spans_llm.items()}
    res = verify_and_adjust(abstract, spans_llm, rule_lib, domain=domain, profile=p)

    sent_analysis = res["sentences"]
    sentences = p.seg.segment(abstract)
    final_labels: List[str] = [sa["llm_label"] for sa in sent_analysis]

    n_conflicts = 0
    n_reviewed = 0
    if do_review and res["conflicts"]:
        for i in res["conflicts"]:
            sa = sent_analysis[i]
            ctx = sentences[max(0, i - 1): i + 2]
            r = conflict_review(
                sentence=sa["text"],
                context=ctx,
                llm_label=sa["llm_label"],
                rule_suggestion=sa["rule_suggestion"],
                evidence=sa["evidence"],
                temperature=temperature,
                client=model_client,
                strict=True,
                # 合法标签集用请求入口的快照，不走全局（并发竞态会把
                # zh 请求的合法判集切到 en，'研究结果' 被误判非法 raise）
                valid_labels=p.moves,
            )
            final_labels[i] = r["final_label"]
            sa["review_label"] = r["final_label"]
            sa["review_reason"] = r["reason"]
            n_reviewed += 1
            if r["final_label"] != sa["llm_label"]:
                n_conflicts += 1
    else:
        # 未触发审核时，冲突标记仍保留供诊断
        n_conflicts = len(res["conflicts"])

    # 口径校准（需求评审）：结果段末尾连续的总结性句子（"……能力得到显著提升"类
    # 数据+总结落点复合句被分句器切开后的尾子句）改判研究结论。LLM 与冲突审核对
    # 该落点判定不稳定，按确定规则校准；英文 profile 无此语步对则跳过。
    from training.rule_engine import relocate_summary_tail_sentences
    _n_relocated = relocate_summary_tail_sentences(sentences, final_labels, profile=p)
    if _n_relocated:
        res.setdefault("deterministic_issues", []).append(
            f"结果段末 {_n_relocated} 个总结性句子已按口径改判研究结论")

    final_spans = reassemble_spans(abstract, final_labels, profile=p)
    # 分句级语义片段保留（2026-11-06 用户定稿）：reassemble_spans 按整句重组
    # 会把 LLM 拆好的片段（如"本文针对X问题"=目的 / "采用Y策略"=方法）合并
    # 回整句归单一语步。LLM 片段覆盖语步数 ≥ 重组结果时优先 LLM 片段输出
    # （相也要优先：语步数相同但片段粒度更细；仅当引擎裁决/复核救回了 LLM
    # 漏掉的语步（重组非空更多）才用整句重组）。前提：每个非空片段都是
    # 原文的逐字子串（去空白比较），否则回退重组版由归一化层吸附到小句边界
    _p = p  # 请求级快照（防并发全局切换）
    _llm_nonempty = sum(1 for v in spans_llm.values() if v and v.strip())
    _reassembled_nonempty = sum(1 for v in final_spans.values() if v and v.strip())
    if _llm_nonempty and _llm_nonempty >= _reassembled_nonempty:
        _flat = re.sub(r'\s+', '', abstract)
        _all_verbatim = all(
            (not v or not v.strip()) or re.sub(r'\s+', '', v) in _flat
            for v in spans_llm.values()
        )
        if _all_verbatim:
            final_spans = {m: spans_llm.get(m, '') for m in _p.moves}
    # 分句级片段口径校准（2026-11-06 20 篇实测浮动收敛）：片段保留路径跳过了
    # 句级 relocate_summary_tail_sentences 等校准，这里在最终 spans（无论来自
    # LLM 片段还是整句重组）上补齐同口径的小句级规则：结果尾部总结性小句→结论、
    # 背景尾部宣言小句→目的、目的中步骤小句→方法
    from training.rule_engine import relocate_fragment_tails
    final_spans, _frag_notes = relocate_fragment_tails(final_spans, abstract, profile=p)
    if _frag_notes:
        res.setdefault("deterministic_issues", []).extend(_frag_notes)
    n_sent = max(1, len(sentences))
    confidence = round((n_sent - len(res["conflicts"])) / n_sent, 3)

    return {
        "spans": final_spans,
        "evidence": sent_analysis,
        "confidence": confidence,
        "n_conflicts": n_conflicts,
        "n_reviewed": n_reviewed,
        "deterministic_issues": res["deterministic_issues"],
        "llm_spans": spans_llm,
        "llm_confidence": llm_conf,
        "failed": not llm_ok,
    }


def classify(abstract: str, rule_lib: RuleLib, temperature: float = GLM_TEMPERATURE,
             do_review: bool = True) -> Dict[str, str]:
    """向后兼容：只返回 spans。"""
    return classify_full(abstract, rule_lib, temperature=temperature, do_review=do_review)["spans"]


def make_predict_fn(rule_lib: RuleLib, temperature: float = GLM_TEMPERATURE,
                    do_review: bool = True):
    """返回闭包 predict_fn(abstract)->spans，供 evaluator 使用。"""
    def _predict(abstract: str) -> Dict[str, str]:
        return classify(abstract, rule_lib, temperature=temperature, do_review=do_review)
    return _predict
