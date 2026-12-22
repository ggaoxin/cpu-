"""后置规则引擎（运行时 + 训练共用，确定性、零 GLM 调用）。

LLM 输出 5 段划分后，本引擎做：
1. 确定性校验：标签合法、原文逐字未改、无遗漏/重复句子、语步顺序异常
2. 逐句 pattern 规则匹配 → 收集证据 → 对 5 语步分数做有限调整（受等级上限约束）
3. 冲突检测：规则建议 ≠ LLM 判定 且超过阈值 → 标记待二次审核

设计原则（rule.pdf 第11/15条）：
- 规则不直接覆盖 LLM，只调分数或触发复核
- 改标签需 ≥2 个独立证据维度共识
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from training.profile import get_profile
from training.rule_lib import Rule, RuleLib

# LLM 判定的基础分（代表 LLM 的选择，规则在其上做有限调整）
LLM_BASE_SCORE = 0.70
# 冲突触发：非 LLM 标签的备选 move 获得共识支持且加分超过此值 → 触发二次审核
# （规则不与 LLM 比拼绝对分数高低，而是看是否有共识证据反对 LLM 判定）
CONFLICT_MIN_SUPPORT = 0.12
# 共识要求：至少 N 个独立证据维度支持才视为强建议
CONSENSUS_MIN_DIMS = 2


def match_condition(cond: Dict[str, Any], sentence: str, feats: Dict[str, str],
                    ctx: Dict[str, Any]) -> bool:
    """判定单个条件是否满足。"""
    kind = cond.get("kind", "")
    if kind == "keyword":
        if "any_of" in cond:
            return any(w in sentence for w in (cond["any_of"] or []))
        if "all_of" in cond:
            return all(w in sentence for w in (cond["all_of"] or []))
        return False
    if kind == "regex":
        return re.search(cond.get("pattern", ""), sentence) is not None
    if kind == "feature":
        dim = cond.get("dim", "")
        val = feats.get(dim, "unknown")
        if "in" in cond:
            return val in (cond["in"] or [])
        if "not_in" in cond:
            return val not in (cond["not_in"] or [])
        return False
    if kind == "position":
        if "after_move" in cond:
            return ctx["seen_moves"].get(cond["after_move"], False)
        if "before_move" in cond:
            return not ctx["seen_moves"].get(cond["before_move"], False)
        if "rel_min" in cond or "rel_max" in cond:
            rel = ctx["rel_pos"]
            lo = cond.get("rel_min", 0.0)
            hi = cond.get("rel_max", 1.0)
            return lo <= rel <= hi
        return False
    return False


def rule_fires(rule: Rule, sentence: str, feats: Dict[str, str], ctx: Dict[str, Any]) -> bool:
    """规则命中：所有必要条件满足 且 无排除条件命中。"""
    if not all(match_condition(c, sentence, feats, ctx) for c in rule.necessary_conditions):
        return False
    if any(match_condition(c, sentence, feats, ctx) for c in rule.exclusion_conditions):
        return False
    return True


def matched_sources(rule: Rule, sentence: str, feats: Dict[str, str], ctx: Dict[str, Any]) -> set:
    """返回该规则命中的必要条件所提供的"证据来源"集合。

    用于共识判定（rule.pdf 第15条：改标签需≥2独立证据维度）：
    - feature 条件贡献其 dim（如 research_actor）
    - keyword/regex/position 条件贡献其 kind
    不同来源视为独立证据维度。
    """
    sources: set = set()
    for c in rule.necessary_conditions:
        if not match_condition(c, sentence, feats, ctx):
            continue
        if c.get("kind") == "feature":
            sources.add(c.get("dim", "feature"))
        else:
            sources.add(c.get("kind", ""))
    return sources


_SUMMARY_TAIL_RE = re.compile(
    r"(能力|性能|效果|精度|鲁棒性|抗扰|泛化)(能力)?(得到|获得)?(显著|明显|大幅|有效)?(提升|改善|提高|增强)"
)

# ── 分句级片段口径校准（2026-11-06，20 篇实测 LLM 判断层浮动收敛）──────────
# 与 result_normalizer._split_clauses 同口径的小句切分（层间不互相 import：
# training 不依赖 application，正则保持手工同步）。半角逗号按"后非数字"切
# （"实验表明,该方法"这类中文摘要的半角逗号无后随空白也要切；仅千分位
# "3,400" 不切）
_CLAUSE_BOUNDARY_RE = re.compile(
    r"[。！？；，：]|[,](?!\d)|[!?;:](?=\s)|\.(?=[\s\"'”’\)\]]|$)"
    # "by + 方法动名词"语义边界（2026-11-07 用户实测：This study addresses X
    # by employing Y 在 by 前无逗号，纯标点切分把目的+方法并成一个不可分小句，
    # 对齐赢家通吃导致目的空置）——仅匹配高精度方法引导词，防 "by 15%" 类误切
    r"|\s(?=by\s+(?:employing|using|adopting|applying|introducing|combining|"
    r"leveraging|utilizing|incorporating|integrating|designing|developing|"
    r"training|proposing)\b)")

# 总结性收尾小句（比 _SUMMARY_TAIL_RE 宽：另覆盖"为…提供/具有…价值/验证了…
# 潜力/实现…匹配"等收尾形态——实测轨道交通"实现运力资源对突发需求的精准动态
# 匹配"、WGCNA"为DN的精准诊疗提供了新思路"等被判进结果尾部）
_FRAG_SUMMARY_RE = re.compile(
    r"为[^，。；]{0,28}(?:提供|奠定|支撑|参考|依据|途径|思路|基础|借鉴|保障)"
    r"|具有(?:较[好大]|重要|一定|很高?)?的?[^，。；]{0,12}(?:价值|意义|潜力|前景)"
    r"|验证了?[^，。；]{0,30}(?:能力|潜力|有效性|可行性)"
    r"|(?:能力|性能|效率|水平|鲁棒性|泛化[化性]?|抗扰[动性]?)(?:得到|获得)?(?:显著|明显|大幅|有效)?(?:提升|改善|提高|增强)"
    r"|(?:显著|有效)提升(?:了)?(?:模型|系统|框架)?的?(?:科学性|可解释性|稳定性|可靠性)"
    r"|实现了?[^，。；]{0,24}(?:匹配|协同|统一|一体化|均衡|闭环|落地|应用)"
)
# 目的段中的步骤小句（"首先，在模型中设计了…模块"——宣言归目的、步骤归方法）
_FRAG_STEP_RE = re.compile(r"^(?:首先|其次|再次|然后|接着|最后|进一步|同时)[，,]")
_FRAG_METHOD_VERB_RE = re.compile(r"设计|引入|构建|采用|建立|搭建|开发|研制|训练|提出|结合|利用|部署|融合|优化")
# 无逗号步骤标记（"先利用…/再通过…/随后采用…"）及其方法动词判定（2026-11-30）
_FRAG_STEP_NOCOMMA_RE = re.compile(r"^(?:先|再|随后|然后|接着|最后)")
_FRAG_STEP_NOCOMMA_VERB_RE = re.compile(
    r"设计|引入|构建|采用|建立|搭建|开发|研制|训练|结合|利用|部署|融合|优化"
    r"|通过|分析|应用|使用|选取|计算|提取|集成")
# 背景尾部宣言小句（"针对该问题，提出了一种…模型"——痛点归背景、宣言归目的；
# re.S：PDF 抽取文本小句内常带换行，`.` 需跨行匹配）
_FRAG_DECL_RE = re.compile(
    r"^(?:针对(?:该|这些|上述)?(?:问题|困境|挑战|不足|缺陷|需求)|为此|鉴于此|因此|基于此)[，,]"
    r".{0,80}?(?:提出|构建|设计|建立|开发|研制|形成)", re.S
)
# 第三方主语词（背景里描述他人工作时出现——宣言改判必须排除，防止把
# "针对该问题，Smith 等提出了 X"误搬进目的）
_FRAG_THIRD_PARTY_RE = re.compile(r"已有|传统|现有|先前|早期|近年|文献|学者|他人|et al")
# 宣言动词 + 成果名词（"提出了一种…模型/构建了…框架"——本文首次宣言形态）
_FRAG_DECL_VERB_RE = re.compile(
    r"(?:提出|构建|设计|建立|开发|研制|形成)了?[^，。；]{0,40}(?:模型|方法|框架|策略|系统|方案|机制|体系)")


_REPAIR_WS_RE = re.compile(r"\s+")
_REPAIR_PUNCT = set("，。；、：！？,.;:!?()（）［］[]【】{}\"'“”‘’—…·《》<>")

def repair_span_verbatim(text: str, abstract: str) -> str:
    """LLM 语步摘录的标点级修复：丢/多标点时对齐回原文逐字切片。"""
    if not text:
        return text
    if _REPAIR_WS_RE.sub("", text) in _REPAIR_WS_RE.sub("", abstract):
        return text  # 去空白后已逐字（含正常情况）
    abs_kept = [(i, ch) for i, ch in enumerate(abstract)
                if not ch.isspace() and ch not in _REPAIR_PUNCT]
    span_kept = [ch for ch in text if not ch.isspace() and ch not in _REPAIR_PUNCT]
    if not span_kept or len(abs_kept) < len(span_kept):
        return text
    n, m = len(abs_kept), len(span_kept)
    hit = None
    for s in range(n - m + 1):
        if abs_kept[s][1] != span_kept[0]:
            continue
        if all(abs_kept[s + k][1] == span_kept[k] for k in range(1, m)):
            if hit is not None:
                return text  # 多处命中（歧义）不修
            hit = (abs_kept[s][0], abs_kept[s + m - 1][0])
    if hit is None:
        return text  # 未命中不硬修
    st, en = hit
    while en + 1 < len(abstract) and abstract[en + 1] in "，。、；,.;":
        en += 1  # 恢复紧邻的尾标点（逗号/句号等行内标点）
    return abstract[st:en + 1]


def _split_span_clauses(text: str) -> List[str]:
    """按句读标点把 span 文本切成小句串（含边界标点），供片段级口径校准。"""
    if not text:
        return []
    out: List[str] = []
    start = 0
    for m in _CLAUSE_BOUNDARY_RE.finditer(text):
        end = m.end()
        while end < len(text) and text[end] in "”’\"')]}":
            end += 1
        seg = text[start:end]
        if seg.strip():
            out.append(seg)
        start = end
    if start < len(text) and text[start:].strip():
        out.append(text[start:])
    return out


def relocate_fragment_tails(spans: Dict[str, str], abstract: str, profile=None) -> tuple:
    """分句级语步片段的确定性口径校准（与 relocate_summary_tail_sentences 同一
    需求评审口径的片段粒度版）。

    背景：片段保留路径（LLM spans ≥ 重组非空时优先）会跳过句级的
    relocate_summary_tail_sentences 等校准，实测 20 篇出现三类 LLM 判断层浮动：
    ① 结果段末总结性小句未拆出（"实现…精准动态匹配""为…提供了新思路"留在
       结果尾部、结论空置）；
    ② 背景尾部吞并宣言句（"针对该问题，提出了一种…模型"留在背景、目的错拿
       方法步骤）；
    ③ 目的段含"首先，设计了…模块"类步骤小句。
    三条规则（高置信确定性模式 + 空语步守卫，改判记录进 deterministic_issues）：
    A 结果尾部连续 ≤2 个无数字总结性小句 → 研究结论（仅结论为空时）；
    B 背景尾部宣言小句 → 研究目的（仅目的为空且无第三方主语时）；
    C 目的中步骤小句 → 研究方法（按原文顺序归并）。
    D 方法段尾部贡献宣言小句 → 研究目的（仅目的为空时）。
    E 目的段"运用X方法，旨在Y"融合句拆分。
    英文 profile 走 _relocate_fragment_tails_en（2026-11-30 用户实测：两类
    英文浮动——"This study compares X and finds Y"整句被归 Results 导致
    Objective 空置；"Experiments show Y"被归 Methods）。
    返回 (调整后 spans, 改判说明列表)；无此语步的 profile 原样返回。
    profile: 请求级快照（防并发全局切换竞态，2026-12-19；不传回退读全局，
    训练/单测等单线程场景行为不变）。
    """
    p = profile or get_profile()
    need = ("研究背景", "研究目的", "研究方法", "研究结果", "研究结论")
    en_need = ("Background", "Objective", "Methods", "Results", "Conclusion")
    if all(m in p.moves for m in en_need):
        return _relocate_fragment_tails_en(spans, abstract)
    if not all(m in p.moves for m in need):
        return spans, []
    notes: List[str] = []
    flat = re.sub(r"\s+", "", abstract)

    def _pos(clause: str) -> int:
        return flat.find(re.sub(r"\s+", "", clause))

    def _merge_by_doc_order(dst: List[str], moved: List[str]) -> List[str]:
        # 搬迁小句按原文位置插入目标段（位置取不到的排尾部），保持各段 text
        # 是原文小句的按序拼接（跨段非连续时由归一化层多段拼接兜底定位）
        allc = dst + moved
        allc.sort(key=lambda c: _pos(c) if _pos(c) >= 0 else 10 ** 9)
        return allc

    # C: 目的段中的步骤小句 → 研究方法。步骤标记"首先，"后的逗号即切分点，
    # 标记小句与方法动词分属相邻小句——标记小句（≤4 字纯标记）与其后小句
    # 合并成一个判定单元，命中则两小句一并搬迁（按索引处理，避免同名小句
    # 误删）
    purpose_cl = _split_span_clauses(spans.get("研究目的") or "")
    step_idx = set()
    for i, c in enumerate(purpose_cl):
        cs = c.strip()
        if _FRAG_STEP_RE.match(cs):
            if _FRAG_METHOD_VERB_RE.search(cs):
                step_idx.add(i)
            elif (len(re.sub(r"[，,。\s]", "", cs)) <= 4 and i + 1 < len(purpose_cl)
                  and _FRAG_METHOD_VERB_RE.search(purpose_cl[i + 1])):
                step_idx.update((i, i + 1))
        elif (_FRAG_STEP_NOCOMMA_RE.match(cs)
              and _FRAG_STEP_NOCOMMA_VERB_RE.search(cs)):
            # 无逗号步骤标记（2026-11-30 用户实测变体：LLM 把整段宣言归目的、
            # 方法空置——"先利用模糊聚类分析…"，"再通过主成分分析…"以 先/再/
            # 随后 开头且携带方法动词，是步骤小句，须拆出到方法）
            step_idx.add(i)
    if step_idx:
        moved = [c for i, c in enumerate(purpose_cl) if i in step_idx]
        spans["研究目的"] = "".join(c for i, c in enumerate(purpose_cl) if i not in step_idx)
        spans["研究方法"] = "".join(_merge_by_doc_order(
            _split_span_clauses(spans.get("研究方法") or ""), moved))
        notes.append(f"目的段 {len(moved)} 个步骤小句按口径改判研究方法")

    # B: 背景尾部宣言小句 → 研究目的（目的为空时）。"针对该问题，提出了X模型"
    # 会被逗号切成"针对该问题，"+"提出了…模型。"两小句——尾部小句命中宣言
    # 模式、其前是 ≤8 字的 针对/为此/鉴于此 类标记小句时，两小句一并搬迁
    bg_cl = _split_span_clauses(spans.get("研究背景") or "")
    if bg_cl and not (spans.get("研究目的") or "").strip():
        tail = bg_cl[-1].strip()
        decl_hit = bool(_FRAG_DECL_VERB_RE.search(tail)) and not _FRAG_THIRD_PARTY_RE.search(tail)
        take = 1
        if decl_hit and len(bg_cl) >= 2:
            prev = bg_cl[-2].strip()
            if (len(re.sub(r"[，,。\s]", "", prev)) <= 8
                    and re.match(r"^(?:针对|为此|鉴于此|因此|基于此)", prev)
                    and not _FRAG_THIRD_PARTY_RE.search(prev)):
                take = 2
        if decl_hit:
            moved_bg = bg_cl[-take:]
            spans["研究背景"] = "".join(bg_cl[:-take])
            spans["研究目的"] = "".join(moved_bg)
            notes.append("背景段尾部宣言小句按口径改判研究目的")

    # G: 目的段头部方法动作小句 → 并回研究方法（2026-11-30/12-01 用户定稿口径：
    # "从数据库获取数据"与"将X进行聚类分析"都是方法步骤（怎么做），不是研究
    # 目的（做什么）。两类头部小句：① 数据获取（本文从X数据库选取/获取…）；
    # ② 处理动作（本文/研究/文章 将/对/把 X … 进行聚类/分析/融合…）。头部前有
    # ≤6 字衔接标记小句（鉴于此/为此/因此…）时随动作小句一并搬迁）
    purpose_cl_g = _split_span_clauses(spans.get("研究目的") or "")
    if purpose_cl_g and (spans.get("研究方法") or "").strip():
        _acq_head_re = re.compile(
            r"^(?:本文|本研究|本课题|本工作|该研究|笔者|我们|文章|论文)"
            r"|^研究(?!对象|内容|方法|结果|结论|表明|显示|发现|领域|范围|团队|者|生)")
        _acq_data_re = re.compile(r"数据库|数据集|语料库")
        _acq_verb_re = re.compile(r"获取|选取|收集|下载|提取|调取|筛选")
        _act_prep_re = re.compile(r"(?:将|对|把)")
        _act_verb_re = re.compile(
            r"进行[^，。；]{0,15}?(?:分析|聚类|排序|分类|训练|评估|融合|挖掘|识别|预测|建模|优化|对比|验证|控制|管理)"
            r"|(?:分析|聚类|排序|分类|训练|评估|融合|挖掘|识别|预测|建模|优化|构建|建立|设计|实施)")
        _g_marker = re.compile(r"^(?:鉴于此|为此|因此|所以|于是|针对此|据此|基于此)")
        _gi = 0
        while (_gi < len(purpose_cl_g)
               and len(re.sub(r"[，,。；\s]", "", purpose_cl_g[_gi])) <= 6
               and _g_marker.match(purpose_cl_g[_gi].strip())):
            _gi += 1
        head_g = purpose_cl_g[_gi].strip() if _gi < len(purpose_cl_g) else ""
        if head_g and _acq_head_re.search(head_g) and not _FRAG_THIRD_PARTY_RE.search(head_g):
            _is_acq = bool(_acq_data_re.search(head_g) and _acq_verb_re.search(head_g))
            _is_action = bool(_act_prep_re.search(head_g) and _act_verb_re.search(head_g))
            if _is_acq or _is_action:
                _moved_g = [c for c in purpose_cl_g[:_gi + 1]]
                spans["研究目的"] = "".join(purpose_cl_g[_gi + 1:])
                spans["研究方法"] = "".join(_merge_by_doc_order(
                    _split_span_clauses(spans.get("研究方法") or ""), _moved_g))
                notes.append("目的段头部方法动作小句按口径并回研究方法")

    # G2: 目的段整段皆方法动作 → 整段并回研究方法（2026-12-01 用户实测蒲兴梅
    # BOPPPS 篇：LLM 把 "文章对多源数据信息…进行融合,结合聚类分析与关联规则
    # 体系,对数据挖掘与预测模型算法实施有效控制与管理。" 整段给目的——无主语
    # 连续动作小句（结合/对…实施…）G 头部模式覆盖不到。判据：整段无任何真
    # 目的标记（为了/旨在/探究/揭示/验证假设…）且每个小句都命中方法动词 →
    # 整段搬迁，目的置空。真目的句（gold-2 "本研究探究…"）因含目的标记不触发）
    _g2_purpose = (spans.get("研究目的") or "").strip()
    if _g2_purpose:
        _g2_aim_re = re.compile(
            r"为了|旨在|以[期便达]|目的[是所在]|探究|探索|揭示|阐明|试图|力求|聚焦|致力于|回答.{0,12}问题|验证.{0,12}假设")
        _g2_method_verb_re = re.compile(
            r"结合|采用|利用|通过|基于|运用|构建|建立|设计|实施|融合|分析|聚类|排序|分类|评估|管理|控制|挖掘|训练|选取|获取|提取|筛选|提出|形成|开发|研制|对比|验证")
        if (not _g2_aim_re.search(_g2_purpose)
                and not _FRAG_THIRD_PARTY_RE.search(_g2_purpose)
                and all(_g2_method_verb_re.search(c.strip())
                        for c in _split_span_clauses(_g2_purpose) if c.strip())
                and len(_split_span_clauses(_g2_purpose)) >= 1):
            spans["研究方法"] = "".join(_merge_by_doc_order(
                _split_span_clauses(spans.get("研究方法") or ""),
                _split_span_clauses(_g2_purpose)))
            spans["研究目的"] = ""
            notes.append("目的段整段方法动作按口径并回研究方法")

    # D'（2026-12-01 用户定稿，替代 D：提出/形成 X方法宣言 = 方法内容，不再
    # 改判研究目的——与英文 F4「proposes 宣言归 Methods」口径对齐）：目的剩余
    # 部分若整段纯为贡献宣言（"提出了一种…选取方法。"/"形成X模型。"），
    # 并回研究方法，目的置空（目的留给 为了/旨在/探究 型真目的句）
    _rem_d = (spans.get("研究目的") or "").strip()
    if _rem_d and (spans.get("研究方法") or "").strip():
        _decl_whole_re = re.compile(
            r"^(?:鉴于此|为此|因此|据此|基于此)?[^，。；]{0,8}"
            r"(?:提出|形成|构建|建立|开发|设计|研制)了?"
            r"[^，。；]{0,60}(?:方法|框架|体系|系统|模型|策略|方案|机制)。?$")
        if (_decl_whole_re.match(_rem_d)
                and not _FRAG_THIRD_PARTY_RE.search(_rem_d)
                and len(re.sub(r"[，,。\s]", "", _rem_d)) >= 6):
            spans["研究方法"] = "".join(_merge_by_doc_order(
                _split_span_clauses(spans.get("研究方法") or ""), [_rem_d]))
            spans["研究目的"] = ""
            notes.append("目的段提出宣言按口径并回研究方法")

    # E: 目的段含"运用X方法，旨在Y"反序融合 → 拆分（2026-11-30 用户实测：
    # "本研究运用文献资料法、逻辑分析法等研究方法，旨在探究…提高公共服务效能。"
    # ——LLM 把整句归目的，方法空置。"运用X方法"子句应在"旨在"前的逗号处
    # 拆出归研究方法，"旨在…"及后续归研究目的）
    purpose_cl_e = _split_span_clauses(spans.get("研究目的") or "")
    if len(purpose_cl_e) >= 2:
        _method_lead_e = re.compile(
            r"(?:本研究|本文|研究)?(?:运用|采用|使用|通过|综合)[^，。；]{2,50}"
            r"(?:方法|研究方法|分析法|手段|工具|技术)")
        _aim_marker_e = re.compile(r"^(?:旨在|聚焦|致力于|试图|希望|力求|探求)")
        _aim_idx = next((i for i, c in enumerate(purpose_cl_e)
                         if _aim_marker_e.match(c.strip())), None)
        if _aim_idx is not None and _aim_idx > 0:
            _method_part = purpose_cl_e[:_aim_idx]
            if any(_method_lead_e.search(c) for c in _method_part):
                _purpose_part = purpose_cl_e[_aim_idx:]
                spans["研究目的"] = "".join(_purpose_part)
                spans["研究方法"] = "".join(_merge_by_doc_order(
                    _split_span_clauses(spans.get("研究方法") or ""), _method_part))
                notes.append("目的段'方法+旨在'融合句按口径拆分（方法部分归研究方法）")

    # A: 结果尾部总结性小句 → 研究结论（结论为空时）。守卫：候选小句不得以
    # 结果引导词开头（"实验表明/结果表明"类是结果本体）、不含数字（带数据的是
    # 结果不是结论）。结果段单小句且整句是总结形态时允许整段搬迁（[斜拉索]
    # 实测：结果段仅"验证了…潜力。"一句，结论空置）
    res_cl = _split_span_clauses(spans.get("研究结果") or "")
    if res_cl and not (spans.get("研究结论") or "").strip():
        _result_lead_re = re.compile(r"^(?:实验|相关)?(?:表明|显示|发现|结果|测试|分析)")
        moved: List[str] = []
        for c in reversed(res_cl[-2:]):
            cs = c.strip()
            core_len = len(re.sub(r"[，。；、,.;:\s]", "", cs))
            if (core_len >= 6 and not re.search(r"\d", c)
                    and not _result_lead_re.match(cs)
                    and _FRAG_SUMMARY_RE.search(cs)):
                moved.insert(0, c)
        if moved:
            spans["研究结果"] = "".join(c for c in res_cl if c not in moved)
            spans["研究结论"] = "".join(moved)
            notes.append(f"结果段末 {len(moved)} 个总结性小句按口径改判研究结论")

    # 出口标点兜底（2026-11-30 用户实测：LLM 目的头小句不带尾逗号时，G 拼接
    # 接缝丢逗号——"…选取地震动记录"+"先利用…"连成"记录先利用"。规则搬迁/
    # 拼接产生的 span 统一过标点修复，还原为原文逐字切片，保住下游定位）
    spans = {m: (repair_span_verbatim(v, abstract) if v else v) for m, v in spans.items()}
    return spans, notes


# ── 英文 profile 的分句级确定性校准（2026-11-30）─────────────────────────
_EN_STUDY_VERB_RE = re.compile(
    r"^(?:This (?:study|paper|work|research)|We|In this (?:study|paper))\s+"
    r"(?:compares?|investigates?|examines?|analyzes?|explores?|studies?|evaluates?)",
    re.IGNORECASE)
_EN_FINDING_RE = re.compile(
    r"\b(?:and\s+)?(?:finds?|found|discovers?|discovered|shows?|showed|reveals?|revealed)\s+that\b",
    re.IGNORECASE)
_EN_EXPERIMENTS_RE = re.compile(
    r"^(?:Experiments?|Experimental results?|Results?|Evaluations?|Ablations?|Benchmark)",
    re.IGNORECASE)
_EN_DEMO_VERB_RE = re.compile(
    r"\b(?:show|demonstrate|demonstrates|reveal|reveals|achieve|achieves|outperform|outperforms|improve|improves)\b",
    re.IGNORECASE)
# F4 判据用：英文"提出宣言"动词（proposes/presents/introduces/develops…）。
# 与 _EN_STUDY_VERB_RE（compares/investigates/examines…探究型）相对——
# 2026-11-30 用户定稿口径：探究型宣言=目的（做什么），提出型宣言=方法（怎么做）
_EN_PROPOSAL_DECL_RE = re.compile(
    r"^(?:This\s+(?:study|paper|work|research)|In\s+this\s+(?:study|paper)|We)\s+"
    r"(?:propos\w+|present\w+|introduc\w+|develop\w+|design\w+|build\w+|construct\w+|creat\w+)\b",
    re.IGNORECASE)
# F3 判据用：英文谓语动词词形表（只配动词屈折形态 s/es/ed/ing——名词派生
# -tion/-ment/-ence/-ity 等天然不匹配，避免 consistency/detection/segmentation/
# classification 这类技术枚举尾段高频名词误判为谓语。误配只会放弃合并（安全
# 方向），漏配才可能误合并，故收词宁全勿缺）
_EN_SPAN_VERB_RE = re.compile(
    r"\b(?:is|are|was|were|be|been|being|am|has|have|had|do|does|did|"
    r"can|could|may|might|will|would|shall|should|must|"
    r"show(?:s|ed|ing)?|demonstrat(?:e|es|ed|ing)|reveal(?:s|ed|ing)?|"
    r"achiev(?:e|es|ed|ing)|improv(?:e|es|ed|ing)|outperform(?:s|ed|ing)?|"
    r"surpass(?:es|ed|ing)?|increas(?:e|es|ed|ing)|decreas(?:e|es|ed|ing)|"
    r"reduc(?:e|es|ed|ing)|reach(?:es|ed|ing)?|yield(?:s|ed|ing)?|"
    r"obtain(?:s|ed|ing)?|attain(?:s|ed|ing)?|"
    r"provid(?:e|es|ed|ing)|lead(?:s|ing)?|enabl(?:e|es|ed|ing)|"
    r"allow(?:s|ed|ing)?|support(?:s|ed|ing)?|confirm(?:s|ed|ing)?|"
    r"suggest(?:s|ed|ing)?|indicat(?:e|es|ed|ing)|report(?:s|ed|ing)?|"
    r"find(?:s|ing)?|found|observ(?:e|es|ed|ing)|record(?:s|ed|ing)?|"
    r"propos(?:e|es|ed|ing)|present(?:s|ed|ing)?|introduc(?:e|es|ed|ing)|"
    r"develop(?:s|ed|ing)?|design(?:s|ed|ing)?|build(?:s|ing)?|built|"
    r"construct(?:s|ed|ing)?|creat(?:e|es|ed|ing)|generat(?:e|es|ed|ing)|"
    r"produc(?:e|es|ed|ing)|"
    r"use(?:d|s)?|utiliz(?:e|es|ed|ing)|employ(?:s|ed|ing)?|adopt(?:s|ed|ing)?|"
    r"appl(?:y|ies|ied|ying)|combin(?:e|es|ed|ing)|integrat(?:e|es|ed|ing)|"
    r"incorporat(?:e|es|ed|ing)|includ(?:e|es|ed|ing)|consist(?:s|ed|ing)?|"
    r"compris(?:e|es|ed|ing)|cover(?:s|ed|ing)?|involv(?:e|es|ed|ing)|"
    r"contain(?:s|ed|ing)?|"
    r"train(?:s|ed|ing)?|evaluat(?:e|es|ed|ing)|test(?:s|ed|ing)?|"
    r"validat(?:e|es|ed|ing)|verif(?:y|ies|ied|ying)|compar(?:e|es|ed|ing)|"
    r"conduct(?:s|ed|ing)?|perform(?:s|ed|ing)?|implement(?:s|ed|ing)?|"
    r"optimiz(?:e|es|ed|ing)|"
    r"captur(?:e|es|ed|ing)|detect(?:s|ed|ing)?|segment(?:s|ed|ing)?|"
    r"classif(?:y|ies|ied|ying)|cluster(?:s|ed|ing)?|predict(?:s|ed|ing)?|"
    r"forecas(?:t|ts|ted|ting)|estimat(?:e|es|ed|ing)|measur(?:e|es|ed|ing)|"
    r"monitor(?:s|ed|ing)?|track(?:s|ed|ing)?|learn(?:s|ed|ing)?|"
    r"extend(?:s|ed|ing)?|expand(?:s|ed|ing)?|explor(?:e|es|ed|ing)|"
    r"investigat(?:e|es|ed|ing)|examin(?:e|es|ed|ing)|analyz(?:e|es|ed|ing)|"
    r"analys(?:e|es|ed|ing)|stud(?:y|ies|ied|ying)|focus(?:es|ed|ing)?|"
    r"address(?:es|ed|ing)?|solv(?:e|es|ed|ing)|handl(?:e|es|ed|ing)|"
    r"tackl(?:e|es|ed|ing)|"
    r"bas(?:e|es|ed|ing)|deriv(?:e|es|ed|ing)|form(?:s|ed|ing)?|"
    r"defin(?:e|es|ed|ing)|describ(?:e|es|ed|ing)|characteriz(?:e|es|ed|ing)|"
    r"represent(?:s|ed|ing)?|simulat(?:e|es|ed|ing)|"
    r"aim(?:s|ed|ing)?|seek(?:s|ing)?|sought|attempt(?:s|ed|ing)?|"
    r"serv(?:e|es|ed|ing)|model(?:s|ed|ling)?|play(?:s|ed|ing)?|"
    r"target(?:s|ed|ing)?|function(?:s|ed|ing)?)\b",
    re.IGNORECASE)


def _relocate_fragment_tails_en(spans: Dict[str, str], abstract: str) -> tuple:
    """英文摘要语步片段的确定性口径校准。

    两类 LLM 浮动（2026-11-30 用户实测）：
    F1 "This study compares X and finds that Y" 整句被归 Results → Objective 空置。
       拆分："This study [verb] X" → Objective；"and finds that Y" → Results。
    F2 "Experiments on X show Y" 被归 Methods → Results 丢失。
       搬迁：含实验结果动词的句子从 Methods 移到 Results。
    """
    notes: List[str] = []
    flat = re.sub(r"\s+", " ", abstract)

    # F1: Results 段开头含 "This study [verb]... and finds that..." → 拆出目的
    results_text = (spans.get("Results") or "").strip()
    if results_text and not (spans.get("Objective") or "").strip():
        m = _EN_FINDING_RE.search(results_text)
        if m and _EN_STUDY_VERB_RE.match(results_text):
            purpose_part = results_text[:m.start()].rstrip().rstrip(",").rstrip()
            finding_part = results_text[m.start():].lstrip(", ").lstrip("and ").strip()
            if purpose_part and finding_part:
                spans["Objective"] = purpose_part
                spans["Results"] = finding_part
                notes.append("Results span: 'This study + finds' split → Objective + Results")

    # F1b: Objective 段含 "and finds/discovers/shows that" → 拆出发现部分到 Results
    # LLM 有时把整句 "This study compares X and finds that Y" 放 Objective——
    # 目的宣言部分留在 Objective，研究发现部分拆到 Results
    objective_text = (spans.get("Objective") or "").strip()
    if objective_text:
        m = _EN_FINDING_RE.search(objective_text)
        if m:
            purpose_part = objective_text[:m.start()].rstrip().rstrip(",").rstrip()
            finding_part = objective_text[m.start():].lstrip(", ").lstrip("and ").strip()
            if purpose_part and finding_part and len(finding_part) >= 15:
                spans["Objective"] = purpose_part
                existing_results = (spans.get("Results") or "").strip()
                spans["Results"] = (existing_results + " " if existing_results else "") + finding_part
                notes.append("Objective span: 'and finds that' split → finding part to Results")

    # F2: Methods 段中含 "Experiments... show..." 句 → 移到 Results
    methods_text = (spans.get("Methods") or "").strip()
    if methods_text:
        sentences = re.split(r"(?<=[.!?])\s+", methods_text)
        moved = []
        kept = []
        for sent in sentences:
            if _EN_EXPERIMENTS_RE.match(sent.strip()) and _EN_DEMO_VERB_RE.search(sent):
                moved.append(sent.strip())
            else:
                kept.append(sent)
        if moved:
            spans["Methods"] = " ".join(kept)
            existing_results = (spans.get("Results") or "").strip()
            spans["Results"] = (existing_results + " " if existing_results else "") + " ".join(moved)
            notes.append(f"Methods span: {len(moved)} experiment-result sentence(s) moved to Results")

    # F3: 悬垂尾段合并（2026-11-30 用户实测：LLM 把提出宣言句 "This study
    # proposes a temporal graph framework that combines adaptive dependency
    # learning, multi-scale temporal encoding and consistency regularization."
    # 拆成 Objective=宣言短语 + Methods=续段，normalizer 小句对齐再按逗号重切、
    # 近似对半的重叠竞争把宣言子句判给 Objective、方法只剩悬垂枚举尾段）。
    # 两类合并判据（公共前提：原文相邻——去空白后 前段 + 至多一个 , 或 ; +
    # 后段；句号不算相邻不跨句并；后段小写字母开头）：
    #   F3a 枚举尾段：后段不含任何谓语动词（_EN_SPAN_VERB_RE 只配动词屈折
    #      形态——合法片段几乎都有谓语，如 "test results show…" /
    #      "providing reference…"，携带动词即不并）；
    #   F3b 定语从句：后段以关系代词 that/which/who/whose/where 开头且前段
    #      不以句末标点（.!?:;）结尾——关系从句语法上依附前段名词，是宣言
    #      内容的组成部分而非独立语步（"that combines A, B and C" 类）。
    # 满足则后段并回前段所属语步（提出宣言整句归 Objective，符合中文 gold
    # 「基于LSTM，提出一种…方法」= 研究目的 的同款口径），原语步置空。
    flat_ns = re.sub(r"\s+", "", abstract)
    merged = True
    while merged:
        merged = False
        nonempty = [(m, (spans.get(m) or "").strip()) for m in spans if (spans.get(m) or "").strip()]
        for mx, tx in nonempty:
            tx_ns = re.sub(r"\s+", "", tx)
            tx_terminal = tx.rstrip()[-1:] in ".!?:;"
            for my, ty in nonempty:
                if my == mx or not ty[:1].islower():
                    continue
                f3a = _EN_SPAN_VERB_RE.search(ty) is None
                f3b = (not tx_terminal) and re.match(
                    r"(?:that|which|who|whom|whose|where|when)\b", ty, re.IGNORECASE) is not None
                if not (f3a or f3b):
                    continue
                pat = re.escape(tx_ns) + r"[,;]?" + re.escape(re.sub(r"\s+", "", ty))
                if not re.search(pat, flat_ns):
                    continue
                # 分隔符以原文为准：原文缝隙里有逗号才补逗号（枚举切开处），
                # 词边界切开处（F3b）原文无逗号——不能凭空注入
                has_comma = re.search(re.escape(tx_ns) + "," + re.escape(re.sub(r"\s+", "", ty)), flat_ns) is not None
                joiner = " " if (tx.endswith((",", ", ")) or not has_comma) else ", "
                spans[mx] = (tx + joiner + ty).strip()
                spans[my] = ""
                kind = "Relative-clause" if (f3b and not f3a) else "Enumeration-comma"
                notes.append(f"{kind} merge: dangling tail '{ty[:48]}...' merged into {mx}")
                merged = True
                break
            if merged:
                break

    # F4: 提出宣言句 Objective → Methods（2026-11-30 用户定稿口径：英文
    # "This study proposes/presents/introduces/develops X" 是对所用方法的陈述
    # （怎么做），归方法；目的是探究型宣言（"This study compares/investigates/
    # examines X [and finds Y]"，模式 (a)）或 to-address 类目标句。LLM 常把
    # 提出宣言整句给 Objective——整体搬迁到 Methods，Objective 置空）
    obj_text_f4 = (spans.get("Objective") or "").strip()
    if obj_text_f4 and _EN_PROPOSAL_DECL_RE.match(obj_text_f4):
        existing_m = (spans.get("Methods") or "").strip()
        spans["Methods"] = (existing_m + " " if existing_m else "") + obj_text_f4
        spans["Objective"] = ""
        notes.append("Proposal-declaration sentence moved Objective → Methods")

    # 出口标点兜底（与中文 relocate_fragment_tails 同款）：合并接缝的标点
    # 由原文还原，保证 span 逐字可定位
    spans = {m: (repair_span_verbatim(v, abstract) if v else v) for m, v in spans.items()}
    return spans, notes


def relocate_summary_tail_sentences(sentences: List[str], final_labels: List[str],
                                    profile=None) -> int:
    """确定性口径校准：结果段末尾连续的总结性句子改判研究结论（需求评审口径）。

    "结果表明：数据A%；即使引入误差，数据B%，系统能力得到显著提升。"这类复合句
    分号被分句器切开后，尾子句（数据+总结性评价）的落点是总体性评价——按口径归
    研究结论。LLM 与冲突审核对该落点判定不稳定，此处按确定规则校准：
    仅从句子序列末尾向前扫描"研究结果"标签的连续块，命中总结性模式的句子改判
    "研究结论"（中间命中的结果句不动，避免误伤）；英文 profile 无此二语步则跳过。
    返回改判句数。
    profile: 请求级快照（防并发全局切换竞态，2026-12-19）。
    """
    p = profile or get_profile()
    if "研究结论" not in p.moves or "研究结果" not in p.moves:
        return 0
    changed = 0
    for i in range(len(sentences) - 1, -1, -1):
        if final_labels[i] == "研究结果":
            if _SUMMARY_TAIL_RE.search(sentences[i]):
                final_labels[i] = "研究结论"
                changed += 1
            else:
                break  # 尾部连续结果块结束（纯数据句是边界）
        elif final_labels[i] == "研究结论":
            continue  # 已是结论的尾句跳过，继续向前找结果句块
        else:
            break
    return changed


def _deterministic_checks(abstract: str, sentences: List[str], spans: Dict[str, str],
                          profile=None) -> List[str]:
    """确定性校验，返回发现的问题清单（可自动修正的在此处修正并记录）。"""
    p = profile or get_profile()
    moves = p.moves
    issues: List[str] = []
    # 1. 标签合法
    bad = [k for k in spans if k not in moves]
    if bad:
        issues.append(f"非法语步键: {bad}")
    # 2. 原文逐字未改（span 应为 abstract 子串，忽略空白）
    abs_norm = re.sub(r"\s+", "", abstract)
    for m, sp in spans.items():
        if sp and re.sub(r"\s+", "", sp) not in abs_norm:
            issues.append(f"{m} 段非原文逐字摘录（可能被改写）")
    # 3. 遗漏句子：所有句应被某段覆盖
    covered = [False] * len(sentences)
    for i, s in enumerate(sentences):
        s_norm = s.strip()
        for sp in spans.values():
            if sp and s_norm and s_norm in sp:
                covered[i] = True
                break
    missing = [sentences[i] for i, c in enumerate(covered) if not c]
    if missing:
        issues.append(f"遗漏句子({len(missing)}句): {missing[:2]}")
    # 4. 重复句子：一句出现在多段
    for i, s in enumerate(sentences):
        s_norm = s.strip()
        cnt = sum(1 for sp in spans.values() if sp and s_norm and s_norm in sp)
        if cnt > 1:
            issues.append(f"句子重复出现在多段: {s_norm[:20]}")
    # 5. 语步顺序：结论不应在结果之前出现（moves[-1]=结论, moves[-2]=结果）
    order_idx: Dict[str, int] = {}
    for i, s in enumerate(sentences):
        s_norm = s.strip()
        for m, sp in spans.items():
            if sp and s_norm and s_norm in sp and m not in order_idx:
                order_idx[m] = i
    conc, res = moves[-1], moves[-2]
    if conc in order_idx and res in order_idx and order_idx[conc] < order_idx[res]:
        issues.append(f"语步顺序异常：{conc}出现在{res}之前")
    return issues


def verify_and_adjust(
    abstract: str,
    llm_output: Dict[str, str],
    rule_lib: RuleLib,
    domain: Optional[str] = None,
    profile=None,
) -> Dict[str, Any]:
    """主入口：校验 + 调分 + 冲突检测。

    返回:
      final_spans: 确定性修正后的 spans（不含规则覆盖；规则覆盖经冲突审核后由调用方回填）
      sentences: 逐句分析 [{text, llm_label, rule_suggestion, scores, evidence, conflict, consensus, adjustments}]
      conflicts: 待二次审核的句子索引列表
      deterministic_issues: 确定性校验发现的问题
    profile: 请求级 Profile 快照（防并发全局切换竞态，2026-12-19：zh/en 请求
    共享 worker 进程时全局单例会被互切，本函数在 GLM 主调用 2-4s 之后执行，
    恰在竞态窗口内——moves/分句器/特征被切错会错判语步甚至任务级 500）。
    """
    p = profile or get_profile()
    moves = p.moves
    spans = {m: (llm_output.get(m) or "") for m in moves}
    sentences = p.seg.segment(abstract)
    n = len(sentences)
    llm_labels = p.seg.assign_sentences_to_spans(sentences, spans)
    feats_list = p.features.extract_for_sentences(sentences)
    rules = rule_lib.engine_rules(domain)

    seen_moves: Dict[str, bool] = {}
    sent_analysis: List[Dict[str, Any]] = []
    conflicts: List[int] = []

    for i, (sent, feats, llm_lab) in enumerate(zip(sentences, feats_list, llm_labels)):
        rel_pos = (i / n) if n else 0.0
        ctx = {"seen_moves": seen_moves, "rel_pos": rel_pos, "idx": i, "n": n}

        # 初始分数：LLM 判定给基础分
        scores: Dict[str, float] = {m: 0.0 for m in moves}
        if llm_lab in scores:
            scores[llm_lab] = LLM_BASE_SCORE

        evidence: List[Dict[str, Any]] = []
        support_sources: Dict[str, set] = {m: set() for m in moves}
        penalize_sources: Dict[str, set] = {m: set() for m in moves}
        adjustments: List[Dict[str, Any]] = []

        for rule in rules:
            if not rule_fires(rule, sent, feats, ctx):
                continue
            tm = rule.target_move
            w = rule.effective_weight
            src = matched_sources(rule, sent, feats, ctx)
            if rule.action == "+score" and tm in scores:
                scores[tm] += w
                support_sources[tm].update(src)
                adjustments.append({"rule": rule.id, "action": "+score", "move": tm, "delta": round(w, 3)})
            elif rule.action == "-score" and tm in scores:
                scores[tm] -= w
                penalize_sources[tm].update(src)
                adjustments.append({"rule": rule.id, "action": "-score", "move": tm, "delta": round(-w, 3)})
            elif rule.action == "review":
                adjustments.append({"rule": rule.id, "action": "review", "move": tm})
            evidence.append({"rule": rule.id, "target": tm, "sources": sorted(src),
                             "level": rule.level, "description": rule.description})

        rule_suggestion = max(scores, key=scores.get)
        rule_score = scores[rule_suggestion]
        # 备选 move = 除 LLM 标签外得分最高的 move
        alt_candidates = {m: v for m, v in scores.items() if m != llm_lab}
        alt_move = max(alt_candidates, key=alt_candidates.get) if alt_candidates else rule_suggestion
        alt_support = alt_candidates.get(alt_move, 0.0)
        alt_consensus = len(support_sources.get(alt_move, set())) >= CONSENSUS_MIN_DIMS
        # 规则对 LLM 标签的净惩罚（-score 之和）及其共识
        llm_penalty = sum(-a["delta"] for a in adjustments
                          if a.get("action") == "-score" and a.get("move") == llm_lab)
        llm_pen_consensus = len(penalize_sources.get(llm_lab, set())) >= CONSENSUS_MIN_DIMS
        # 冲突 = 有共识证据支持别的 move，或共识证据惩罚 LLM 的 move
        conflict = (alt_consensus and alt_move != llm_lab and alt_support >= CONFLICT_MIN_SUPPORT) \
            or (llm_pen_consensus and llm_penalty >= CONFLICT_MIN_SUPPORT)
        consensus = alt_consensus or llm_pen_consensus
        # 冲突时，规则建议指向共识支持的备选 move（供二次审核参考）
        if conflict:
            rule_suggestion = alt_move

        sent_analysis.append({
            "text": sent,
            "llm_label": llm_lab,
            "rule_suggestion": rule_suggestion,
            "scores": {m: round(v, 3) for m, v in scores.items()},
            "evidence": evidence,
            "adjustments": adjustments,
            "consensus": consensus,
            "conflict": conflict,
        })
        if conflict:
            conflicts.append(i)

        if llm_lab:
            seen_moves[llm_lab] = True

    issues = _deterministic_checks(abstract, sentences, spans, profile=p)

    return {
        "final_spans": spans,            # 确定性修正后（暂未做规则覆盖）
        "sentences": sent_analysis,
        "conflicts": conflicts,
        "deterministic_issues": issues,
    }


def reassemble_spans(abstract: str, sentence_labels: List[str], profile=None) -> Dict[str, str]:
    """按逐句标签重新拼装 spans（冲突审核回填后用）。保持句子原序。"""
    p = profile or get_profile()
    sentences = p.seg.segment(abstract)
    buckets: Dict[str, List[str]] = {m: [] for m in p.moves}
    for s, lab in zip(sentences, sentence_labels):
        if lab in buckets:
            buckets[lab].append(s)
    return {m: "".join(buckets[m]) for m in p.moves}


if __name__ == "__main__":
    from pathlib import Path
    lib = RuleLib.load(Path("rules/move_recognition/mr_zh_abstract.yaml"))
    abstract = ("已有研究表明，图神经网络能够处理非欧氏数据。"
                "针对泛化能力不足的问题，本文提出一种多尺度网络。"
                "实验结果显示，该模型使F1值提高了3.2%。"
                "据此，本文建议在更多任务中验证该方法。")
    llm_out = {"研究背景": "已有研究表明，图神经网络能够处理非欧氏数据。",
               "研究目的": "针对泛化能力不足的问题，",
               "研究方法": "本文提出一种多尺度网络。",
               "研究结果": "实验结果显示，该模型使F1值提高了3.2%。",
               "研究结论": "据此，本文建议在更多任务中验证该方法。"}
    res = verify_and_adjust(abstract, llm_out, lib)
    print("确定性问题:", res["deterministic_issues"])
    print("冲突句:", res["conflicts"])
    for sa in res["sentences"]:
        flag = " ⚠冲突" if sa["conflict"] else ""
        print(f"  [{sa['llm_label']}→{sa['rule_suggestion']}{flag}] {sa['text'][:30]}")
        if sa["adjustments"]:
            print("      调整:", sa["adjustments"])
