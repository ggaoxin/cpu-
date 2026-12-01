"""把现有 19 个算法的内部输出转换为 Vue 可视化需要的稳定结构。"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, List, Optional


def _list(value: Any) -> List[Any]:
    if isinstance(value, list):
        return value
    if value in (None, ""):
        return []
    return [value]


def strip_non_move_artifacts(text: str) -> str:
    """语步划分前剥离 URL/邮箱（2026-09-09 需求：它们不属于任何语步）。

    抽取层为忠实原文保留合法链接/邮箱（如"Code and pre-trained models at
    https://…"）；service 语步识别前清洗与 normalizer 句子对齐共用本函数同一
    口径——否则"service 已清、normalizer 按原文重对齐又拼回"会不一致。
    """
    import re as _re
    t = str(text or "")
    # URL 体字符集：遇空白、CJK 汉字（一-鿿）、CJK 标点（　-〿）、
    # 全角标点（＀-￯）即停。中文句中 URL 后无空格，裸 \S+ 会把 URL 之后
    # 整段中文吞掉（2026-10-08 同族问题：英文"空格分隔"假设套中文文本）。
    _U = r"[^\s一-鿿　-〿＀-￯]"
    # "Code/Source code …(填充词)… at/available at URL" 整短语清除（含悬空 at）
    t = _re.sub(
        r"(?i)\s*(?:code|project\s+page|source\s+code)\b[^.]{0,120}?\s"
        r"(?:is\s+)?(?:at|available(?:\s+(?:at|online))?|on\s+github)?\s*[:]?\s*https?://" + _U + r"+\.?",
        "", t)
    t = _re.sub(r"(?i)\s*https?://(?:www\.)?(github|gitlab|bitbucket|huggingface)\.co(?:m|\.io)/" + _U + r"+\.?", "", t)
    t = _re.sub(r"(?i)(?<=\s)(?:at|via|from|see|available\s+at|in)\s+https?://" + _U + r"+\.?", " ", t)
    t = _re.sub(r"https?://" + _U + r"+|www\." + _U + r"+\.\w{2,}", " ", t)
    # 邮箱同理限定 ASCII：\w 含汉字，"a@b.com中文"会把中文吞进邮箱尾段
    t = _re.sub(r"[A-Za-z0-9.+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.]{2,}", " ", t)
    # 代码开源/可获得性声明句（无 URL 形式）：不属于任何语步——曾被塞进
    # Conclusion（"Our code will be released."，24.pdf 2026-09-12）。短句
    # （≤14词/≤90字符）且只声明代码/模型发布，无实验/方法实义内容才删。
    _CODE_RELEASE = _re.compile(
        r"(?i)(?:^|(?<=[.!?。！？]\s))"
        r"(?:[A-Za-z][^.!?。！？]{0,70}?\b(?:our\s+)?(?:code|codes|source\s+code|models?)\b"
        r"[^.!?。！？]{0,70}?\b(?:will\s+be\s+released?|is\s+(?:now\s+)?(?:publicly\s+)?available|"
        r"will\s+be\s+(?:made\s+)?public(?:ly\s+available)?|are\s+publicly\s+(?:available|released?)|"
        r"has\s+been\s+released?)\b[^.!?。！？]*[.。])"
        r"|(?:^|(?<=[.!?。！？]\s))(?:我们的|我们|本文)?代码(?:和|与)?(?:模型|代码)?(?:将|已|即将)?(?:开源|公开|发布|随文公布|提供)[^.。！？]*[.。]?")
    def _drop_code_release(_m):
        _sent = _m.group(0).strip()
        _words = _sent.split()
        # 防误杀：含实验/方法实义词的长句不动
        if _re.search(r"(?i)\b(experiment|result|method|propose|achiev|improv|dataset)\b", _sent):
            return _sent
        if len(_sent) > 90 or len(_words) > 14:
            return _sent
        return ""
    t = _CODE_RELEASE.sub(_drop_code_release, t)
    t = _re.sub(r"[ \t]{2,}", " ", t)
    # 末句超短碎片修剪：URL/邮箱句被清除后可能暴露 ≤3 词残句（10.pdf "The COT."），
    # 不属于任何语步，整句剪掉。三重护栏防误杀中文整句（2026-10-08 在线测试事故：
    # 含"Vue Router"空格拉丁词的中文摘要按空格分词仅 2"词"、又含拉丁字母，整篇
    # 被当残句剪空 → GLM 收到空摘要报"未返回有效结果"）：
    # ① 仅前面步骤确实清除过内容才可能有残句，未清除不修剪；
    # ② 残句须拉丁字母开头（英文短语特征，中文句即使混排拉丁词也是汉字开头）；
    # ③ 字符上限 40，防止含空格拉丁词的中文长句分词后 ≤3"词"被整句误删。
    _cleaned_any = t != str(text or "")
    _terms = [m.end() for m in _re.finditer(r"(?<!\d)[.。!?](?=\s|$)", t)]
    if _cleaned_any and _terms:
        _start = _terms[-2] if len(_terms) >= 2 else 0
        _last_sent = t[_start:].strip()
        if (_last_sent and " " in _last_sent and _re.match(r"[A-Za-z]", _last_sent)
                and len(_last_sent) <= 40 and len(_last_sent.split()) <= 3):
            t = t[:_start].rstrip()
    # 只剥空格/逗号/分号，保留句末句点（原 strip(' ,.;') 会吃掉末句句号）
    return t.strip(" ,;")


def _confidence(item: Dict[str, Any], default: Optional[float] = None) -> Optional[float]:
    value = item.get("confidence", item.get("score", item.get("weight")))
    if value in (None, ""):
        return default
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return default


# ---------------------------------------------------------------------------
# 响应与可视化弹窗严格一致：按工具白名单收敛**公开响应** data 顶层字段。
# 弹窗渲染器（frontend/src/utils/prototypeVisualizationRenderers.js 与
# visualizationRenderers.js）只读取下列字段；引擎与归一化产生的其余顶层字段
# （检索中间产物、旧字段别名、重复统计、内部校验标记）一律不对外输出，
# 避免"响应里有、弹窗里没有"的不一致。
# 注意：收敛只发生在 presentation._vue_public_response 出口——归一化结果完整
# 落库，供投影表/导出/溯源等后端消费方使用；子对象内部字段不收敛（渲染器按需取用）。
# 新增顶层输出字段时须同步对应渲染器，或明确不进白名单。
# ---------------------------------------------------------------------------
_UNIVERSAL_VIZ_KEEP = frozenset({
    # 前端 recordsOf/结果标识/人工确认流程的通用字段
    "results", "status", "record_id", "file_name", "input",
    "document", "document_title", "project_name", "abstract",
})

_VIZ_KEEP_FIELDS: Dict[str, frozenset] = {
    # input_type 必须保留（2026-10-13 修复）：弹窗 renderFundMovePosition 按
    # input_type 分流位置口径——文件模式显示章节树、文本模式显示字符 X-Y。
    # 此前白名单漏了该键，公开响应被剥掉后前端一律按文本模式渲染，文件模式
    # 显示成"字符 1437-24208"且空值混杂
    "fund-move": frozenset({"moves", "input_type"}),
    "zh-abstract-move": frozenset({"moves", "sentence_count"}),
    "en-abstract-move": frozenset({"moves", "sentence_count"}),
    "zh-classify": frozenset({
        "classifications", "multilevel_classification_results",
        "domain_labels", "is_interdisciplinary",
        "classification_statistics_table",
    }),
    "en-classify": frozenset({
        "classifications", "multilevel_classification_results",
        "domain_labels", "is_interdisciplinary",
        "literature_distribution_analysis_report", "cross_language_mapping",
    }),
    "domain-classify": frozenset({
        "classifications", "multilevel_classification_results",
        "domain_labels",
        "domain_match_result", "selected_domain", "professional_domain",
        "classification_confidence", "training_data_effect",
    }),
    "zh-keyword": frozenset({"keywords"}),
    "en-keyword": frozenset({"keywords", "keywords_or_topic_phrases"}),
    "rq-detect": frozenset({
        "research_question_sentences", "question_sentences",
        "research_question_phrases", "question_phrases",
        "structured_research_questions", "research_questions",
        "research_question_statistics", "statistics", "input_summary",
    }),
    "citation-sentiment": frozenset({"citation_sentiment_results", "citations"}),
    "citation-intent": frozenset({"citation_intent_results", "citations"}),
    # domain_label/domain_name/csv_content/database_records/output_format 是
    # 需规参数（领域标签/输出格式要求）的产出（2026-10-14 修复：此前被白名单
    # 剥掉，参数在引擎层生效但公开响应看不到——csv/数据库格式完全失效）
    "definition-detect": frozenset({
        "definitions", "definition_results",
        "concept_definition_mappings", "mappings",
        "summary", "statistical_analysis_report",
        "domain_label", "domain_name", "csv_content", "database_records", "output_format",
    }),
    "general-ner": frozenset({"entities", "entity_results", "entity_mappings", "mappings", "summary", "selected_domain"}),
    "research-ner": frozenset({"entities", "entity_results", "standard_term_mappings", "mappings", "summary", "selected_domain"}),
    "domain-ner": frozenset({"entities", "entity_results", "ontology_mappings", "mappings", "summary", "selected_domain"}),
    "relation-extract": frozenset({
        "relation_triples", "triples", "relations", "relation_results",
        "dependency_parse", "dependencies", "dependency_analysis", "dependency_paths",
        "knowledge_network", "network", "summary",
    }),
    "deep-cluster": frozenset({
        "clusters", "semantic_projection", "clustering_quality",
        "theme_trend_analysis", "document_assignments",
        "input_summary", "cluster_dimension_name",
        "csv_content", "database_records", "output_format",
    }),
    "cluster-label": frozenset({
        "labels", "cluster_labels", "label_generation_process_report",
        "label_distinctiveness_optimization_result", "cluster_count",
        "generated_label_count", "statistics", "parameters", "task_id", "meta",
    }),
    "structured-review": frozenset({
        "tree", "review_tree", "cluster_induction_results", "problem_clusters",
        "trend_hotspot_distribution", "trends", "structured_report", "meta",
        "evidence_index", "statistics", "topic", "document_count",
    }),
}


def public_viz_result(tool_id: str, result: Any) -> Any:
    """公开响应出口用：按弹窗渲染器白名单返回收敛后的结果副本。

    仅对已梳理白名单的可视化工具生效；其余工具与非法输入原样返回。
    """
    keep = _UNIVERSAL_VIZ_KEEP | _VIZ_KEEP_FIELDS.get(tool_id, frozenset())
    if tool_id in _VIZ_KEEP_FIELDS and isinstance(result, dict):
        return {key: value for key, value in result.items() if key in keep}
    return result


def normalize_result(tool_id: str, raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    if tool_id in {"zh-abstract-move", "en-abstract-move", "fund-move"}:
        return _moves(raw, tool_id, payload)
    if tool_id in {"zh-classify", "en-classify"}:
        result = _classification(raw, tool_id)
        # 题目优先级（2026-09-19 修正）：用户手填题目 > 引擎从全文提取的真实论文
        # 题名 > 文件名兜底。文件模式 payload.document_title 是 _payload_for_group
        # 用 file_name setdefault 的兜底值——此前无条件覆盖，把引擎提取的论文题名
        # 挤掉导致弹窗题名列恒显示文件名；payload 题目与文件名相同时视为兜底不覆盖
        _pt = payload.get("document_title") or payload.get("title")
        if _pt:
            _is_fn_fallback = str(_pt) == str(payload.get("file_name") or "")
            if not _is_fn_fallback or not str(result.get("document_title") or "").strip():
                result["document_title"] = _pt
        result.setdefault("classification_confidence", _confidence(result.get("primary_classification") or {}, 0.0))
        if tool_id == "en-classify":
            if not result.get("literature_distribution_analysis_report"):
                report = _en_distribution_report(result)
                result["distribution_report"] = report
                result["literature_distribution_analysis_report"] = report
            if not result.get("cross_language_mapping"):
                result["cross_language_mapping"] = _en_cross_language_mapping(result, payload)
            # 用户独立映射规则命中 → 跨语言映射块只显示映射状态徽章（2026-09-19
            # 用户定稿：命中术语不进弹窗展示，明细留在 matched_details 供 API 查看）。
            # 双通道：词面子串命中（literal）/ 关键词语义命中（semantic，bge-m3）——
            # 有词面命中以词面为准，仅语义命中单独标注
            applied = result.get("user_mapping_applied")
            if isinstance(applied, dict) and applied.get("term"):
                clm = result["cross_language_mapping"]
                details = [d for d in (applied.get("matched_details") or []) if isinstance(d, dict)]
                has_literal = any(d.get("source") != "semantic" for d in details) or not details
                clm["status"] = "已映射（用户映射规则命中）" if has_literal \
                    else "已映射（用户映射规则·语义命中）"
                clm["mapping_source"] = "user_mapping_table"
                clm["matched_details"] = details
            # GLM 提取的应用场景/关键技术关键词折进跨语言映射块（弹窗可见提取质量）
            if isinstance(result.get("application_scenario_keywords"), list) \
                    or isinstance(result.get("key_technique_keywords"), list):
                clm2 = result["cross_language_mapping"]
                clm2["scenario_keywords"] = list(result.get("application_scenario_keywords") or [])
                clm2["technique_keywords"] = list(result.get("key_technique_keywords") or [])
            # 语义匹配单元来源（文献自带关键词直接用 / 无关键词时大模型提取）
            if isinstance(result.get("mapping_match_units"), dict):
                result["cross_language_mapping"]["match_units"] = result["mapping_match_units"]
        return result
    if tool_id == "domain-classify":
        return _domain_classification(raw, payload)
    if tool_id in {"zh-keyword", "en-keyword"}:
        return _keywords(raw, payload)
    if tool_id == "rq-detect":
        return _research_questions(raw, payload)
    if tool_id in {"citation-sentiment", "citation-intent"}:
        return _citations(raw, tool_id, payload)
    if tool_id == "definition-detect":
        data = raw if isinstance(raw, dict) else {}
        defs = _list(data.get("definitions") if data else raw)
        # 聚合格式检测（2026-10-11：引擎改为按概念聚合输出，同一概念多条定义
        # 聚合在一起，各定义的来源位置分开）。聚合条目含 definitions 嵌套列表
        _is_grouped = bool(defs and isinstance(defs[0], dict) and "definitions" in defs[0])
        if _is_grouped:
            # 聚合格式：从嵌套中提取平铺列表供 mappings/统计使用
            _flat = []
            for _g in defs:
                if isinstance(_g, dict):
                    for _d in (_g.get("definitions") or []):
                        if isinstance(_d, dict):
                            _flat.append({**_d, "concept": _g.get("concept")})
        else:
            _flat = defs
        # 定义句输出契约 = 弹窗读取字段：概念词/定义句/定义内容/置信度/复核状态/
        # 来源位置(positionLabel)。pattern(命中规则内部值)/normalized_concept/
        # context_before/context_after(引擎中间字段)弹窗不读取，不进公开响应
        # 字段清理 + source_position 提升（2026-11-30 用户实测 acc@k 来源未返回：
        # 引擎输出 source_position:{start,end} 嵌套对象，前端读顶层 start/end
        # 找不到 → "位置未返回"。_flat 是副本，输出返回的是 defs 原始结构——
        # 必须直接在 defs 的嵌套 definitions 上操作）
        for _d in _flat:
            if isinstance(_d, dict):
                for _drop in ("pattern", "normalized_concept", "context_before", "context_after"):
                    _d.pop(_drop, None)
        def _promote_source_position(item):
            if not isinstance(item, dict):
                return
            _sp = item.get("source_position")
            if isinstance(_sp, dict) and _sp.get("start") is not None:
                item.setdefault("start", _sp.get("start"))
                item.setdefault("end", _sp.get("end"))
                item.pop("source_position", None)
        if _is_grouped:
            for _g in defs:
                if isinstance(_g, dict):
                    for _d in (_g.get("definitions") or []):
                        _promote_source_position(_d)
                        if isinstance(_d, dict):
                            for _drop in ("pattern", "normalized_concept", "context_before", "context_after"):
                                _d.pop(_drop, None)
        else:
            for _d in defs:
                _promote_source_position(_d)
                if isinstance(_d, dict):
                    for _drop in ("pattern", "normalized_concept", "context_before", "context_after"):
                        _d.pop(_drop, None)
        mappings = _list(data.get("concept_definition_mappings") or data.get("mappings")) if data else []
        if not mappings:
            mappings = [{
                "concept": item.get("concept") or item.get("term") or "",
                "definition": item.get("definition") or item.get("definition_content") or item.get("sentence") or "",
            } for item in _flat if isinstance(item, dict)]
        report = data.get("statistical_analysis_report") if isinstance(data.get("statistical_analysis_report"), dict) else {
            "definition_sentence_count": len(_flat),
            "concept_count": len({item.get("concept") for item in mappings if isinstance(item, dict) and item.get("concept")}),
            "mapping_count": len(mappings),
            "section_distribution": [],
        }
        return {**data, "definitions": defs, "definition_results": defs,
                "mappings": mappings, "concept_definition_mappings": mappings,
                "statistics": report, "statistical_analysis_report": report,
                "document": {"title": payload.get("document_title") or payload.get("title") or ""},
                # 顶层 document_title 与其他工具同口径（2026-10-15 对齐修复：
                # 弹窗文献题名列与响应示例此前读不到顶层题目）
                "document_title": payload.get("document_title") or payload.get("title") or "",
                "input_type": payload.get("input_type")}
    if tool_id in {"general-ner", "research-ner", "domain-ner"}:
        return _entities(raw, payload)
    if tool_id == "relation-extract":
        data = raw if isinstance(raw, dict) else {}
        source = _list(data.get("triples", data.get("relations", [])) if data else raw)
        # 原文优先级：引擎透出的 original_sentence（真实全文）> payload.text。
        # 文件模式下 payload.text 是临时文件路径（实测 20 字符路径串被当原文
        # 切句，句子字符范围全部错位）——引擎值在前自然规避
        original_sentence = str(data.get("original_sentence") or payload.get("text") or "")
        # 句子切分 + 句号映射，用于为每条三元组分配 sentence_id 与上下文片段
        import re as _re
        sentences = [s.strip() for s in _re.split(r'(?<=[。！？!?])\s*|\n+', original_sentence) if s.strip()]

        def _sentence_id_of(text_a: str, text_b: str) -> str:
            for idx, sent in enumerate(sentences):
                if text_a and text_a in sent:
                    return f"SENT-{idx:03d}"
                if text_b and text_b in sent:
                    return f"SENT-{idx:03d}"
            return "SENT-000"

        triples = []
        for index, item in enumerate(source, 1):
            value = item if isinstance(item, dict) else {"relation": str(item)}
            head_text = value.get("subject") or value.get("source") or value.get("head")
            tail_text = value.get("object") or value.get("target") or value.get("tail")
            relation_str = value.get("relation")
            if isinstance(relation_str, dict):
                relation_str = relation_str.get("label") or relation_str.get("code")
            relation_str = relation_str or value.get("predicate") or value.get("type")
            triple_id = value.get("triple_id") or f"TRIPLE_{index:03d}"
            sentence_id = value.get("sentence_id") or _sentence_id_of(str(head_text or ""), str(tail_text or ""))
            # 上下文：优先用 LLM 给的 context，否则定位包含句
            context = value.get("context") or value.get("evidence") or value.get("sentence") or ""
            if not context:
                idx = int(sentence_id.split("-")[-1]) if sentence_id.startswith("SENT-") else 0
                if 0 <= idx < len(sentences):
                    context = sentences[idx]
                elif original_sentence:
                    context = original_sentence[:160]
            # 依存路径：优先用 LLM 给的，否则用触发词/关系词占位，确保非空（前端空时显示"未返回"）
            dep_path = value.get("dependency_path")
            if not dep_path:
                trigger = value.get("trigger") or (relation_str if isinstance(relation_str, str) else "")
                left = str(head_text or "")
                right = str(tail_text or "")
                dep_path = f"{left} ←[{trigger or '关系'}]→ {right}".strip()
            # 句子字符范围（2026-09-20 用户定调：弹窗句子位置列用字符区间表示，
            # 如"字符 128—203"，与 NER 实体位置同口径）：sentence_id 定位包含句
            # 在原文中的 span
            _sent_span = None
            # 2026-11-04 用户实测修复：GLM 偶发把句编号写成 S1/1/s2 等简写
            # （SENT- 前缀校验全挂 → 句子位置列整列空）。宽恕解析：取编号里的
            # 数字序列作句下标，SENt-000/S1/1 同语义
            _m = _re.search(r"(\d+)", str(sentence_id or ""))
            if _m:
                try:
                    _idx = int(_m.group(1))
                except ValueError:
                    _idx = -1
            else:
                _idx = -1
                if 0 <= _idx < len(sentences):
                    _sent_text = sentences[_idx]
                    _pos = original_sentence.find(_sent_text)
                    if _pos >= 0:
                        _sent_span = {"start": _pos, "end": _pos + len(_sent_text)}
            # 2026-11-04 用户定稿：句子位置字段撤出响应（sentence_id/
            # source_position 不再对外），内部 span 计算保留位置匹配能力
            triples.append({
                **{k: v for k, v in value.items() if k not in ("sentence_id", "source_position")},
                "triple_id": triple_id,
                "subject": head_text,
                "relation": relation_str,
                "object": tail_text,
                "trigger": value.get("trigger") or (relation_str if isinstance(relation_str, str) else ""),
                "context": context,
                "dependency_path": dep_path,
                "confidence": _confidence(value),
            })
        # GLM 偶发漏掉单条三元组的 confidence（2026-10-19 全库扫描实测空列）：
        # 兜底为同批有值三元组的均值（全空时 0.85）——与 NER 实体同口径
        _tp = [t.get("confidence") for t in triples if isinstance(t.get("confidence"), (int, float))]
        _tavg = round(sum(_tp) / len(_tp), 3) if _tp else 0.85
        for t in triples:
            if t.get("confidence") is None:
                t["confidence"] = _tavg
        dependency_parse = _list(data.get("dependency_parse") or data.get("dependencies"))
        # dependency_paths 兜底：从每条 triple 的 dependency_path 聚合
        dependency_paths = _list(data.get("dependency_paths"))
        if not dependency_paths:
            dependency_paths = [
                {"triple_id": t.get("triple_id"), "path": t.get("dependency_path")}
                for t in triples if t.get("dependency_path")
            ]
        # context_fragments 兜底：从每条 triple 的 sentence_id + context 聚合（按 sentence_id 去重）
        context_fragments = _list(data.get("context_fragments"))
        if not context_fragments:
            seen_sent = set()
            for t in triples:
                sid = t.get("sentence_id")
                if sid in seen_sent:
                    continue
                seen_sent.add(sid)
                context_fragments.append({"sentence_id": sid, "text": t.get("context") or ""})
        rdf = data.get("rdf_representation")
        if not rdf and triples:
            rdf = "\n".join(
                f'<urn:entity:{index}:subject> <urn:relation:{str(item.get("relation") or "related_to").replace(" ", "_")}> <urn:entity:{index}:object> .'
                for index, item in enumerate(triples, 1)
            )
        return {
            **data,
            "upstream_ner_record_id": payload.get("upstream_ner_record_id") or payload.get("upstream_entity_record_id"),
            "original_sentence": original_sentence,
            "dependency_parse_executed_internally": True,
            "dependency_parse": dependency_parse,
            "dependency_paths": dependency_paths,
            "source_records": data.get("source_records") or {
                "entity_record_id": payload.get("upstream_entity_record_id"),
                "dependency_record_id": payload.get("upstream_dependency_record_id"),
            },
            "triples": triples,
            "relation_triples": triples,
            "relation_results": triples,
            "relations": triples,
            "context_fragments": context_fragments,
            "rdf_representation": rdf or "",
            "statistics": data.get("statistics") or {"triple_count": len(triples)},
        }
    if tool_id == "deep-cluster":
        return _clusters(raw, payload)
    if tool_id == "cluster-label":
        return _labels(raw, payload)
    if tool_id == "structured-review":
        return _review(raw, payload)
    return raw if isinstance(raw, dict) else {"value": raw}


# 语步类别 → 规范化标签（中英文摘要语步识别的 GLM 输出是「类别→文本」扁平 dict，
# 不是 moves 列表；这里给出有序类别集合，供 _moves 把扁平 dict 还原成结构化 moves）。
_MOVE_CATEGORIES_ZH = ["研究背景", "研究目的", "研究方法", "研究结果", "研究结论"]
_MOVE_CATEGORIES_FUND = ["立项依据", "研究目标", "技术实施方案", "预期成果", "应用价值"]


def _title_text(*values: Any) -> str:
    """取第一个非空字符串作标题;批量模式 document_title 是列表,不能平铺当标题。"""
    for value in values:
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _detect_language(text: Any) -> str:
    """按字符构成判断文本主语言：CJK 汉字与拉丁字母数量比较。

    摘要语步工具的中英文页面共用引擎，document.language 不能按工具页面写死，
    要按输入文本实际语言输出（英文摘要进中文页 → language=en）。
    """
    if not isinstance(text, str) or not text.strip():
        return ""
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    if cjk == 0 and latin == 0:
        return ""
    return "zh" if cjk >= latin else "en"
_MOVE_CATEGORIES_EN = ["Background", "Objective", "Methods", "Results", "Conclusion"]
# 英文摘要语步输出统一中文标签（2026-10-15 用户定稿）：引擎按规则库产
# Background/Objective/…，公开响应的 label 与中文工具同口径显示中文五类
_MOVE_LABEL_EN_ZH = {
    "Background": "背景", "Objective": "目的", "Methods": "方法",
    "Results": "结果", "Conclusion": "结论",
}


def _move_label_zh(label: Any) -> Any:
    """en-abstract-move 语步标签 → 中文（其余工具原样返回）。"""
    return _MOVE_LABEL_EN_ZH.get(str(label).strip(), label)


# _move_char_range 去空白归一化的单槽缓存（键=源字符串对象 id+len），
# 同一原文的重复定位只做一次逐字符归一化（见函数内注释）
_NORM_CACHE: dict = {}


def _fund_heading_sections(text: str, pos) -> list:
    """文件模式章节回退（2026-10-13）：LLM 未给某语步 source_sections 时，
    按该语步内容在全文中的字符起点反查所在章节路径。

    章节标题形态（基金申请书通用）：
    一级「（一）立项依据：」/ 二级「1．研究背景与动机」/ 三级「3.1 xxx」。
    三级先判（"3.1" 也匹配二级的点号形态）；编号限制 1-2 位数字，
    排除专利号（202310427585.4）与年份（2024..）误判。
    路径拼接与 LLM 输出同款："（一）立项依据： / 2．研究意义"。
    """
    import re as _re
    if not text or pos is None or not isinstance(pos, int) or pos < 0 or pos >= len(text):
        return []
    _LEVELS = [
        (3, _re.compile(r"^\d{1,2}\.\d{1,2}\s*\S.{0,40}$")),
        (1, _re.compile(r"^[（(][一二三四五六七八九十]{1,3}[)）][^（）()]{1,30}[：:]?\s*$")),
        (2, _re.compile(r"^\d{1,2}[．.、]\s*\S.{0,40}$")),
    ]
    heads = []  # (offset, level, title) —— offset 按整串累计（含换行），与字符定位同口径
    offset = 0
    for line in text.split("\n"):
        s = line.strip()
        if 3 <= len(s) <= 45 and not s.endswith(("。", "；", "，", "！", "？")):
            for lv, pat in _LEVELS:
                if pat.match(s):
                    heads.append((offset, lv, s))
                    break
        offset += len(line) + 1
    before = [h for h in heads if h[0] <= pos]
    if not before:
        return []
    # 从最贴近的标题向上收集父链（层级严格递减）
    chain = []
    cur_level = None
    for off, lv, title in reversed(before):
        if cur_level is None or lv < cur_level:
            chain.append(title)
            cur_level = lv
            if lv == 1:
                break
    return [" / ".join(reversed(chain))]


def _locate_fund_move_span(abstract: str, content: str) -> tuple:
    """基金归纳语步的片段级回退定位（2026-10-13，文本位置为空修复）。

    基金语步文本是 LLM 归纳改写（增删「的/拟/项目」等虚词、语序微调），
    整段与逐句匹配（_move_char_range/_locate_spliced_move）都会落空。
    与前端 renderFundMoveContent 同款贪心片段匹配：从当前位置向下取最长
    可命中子串（≥4 字，含数字/英文 3 字起），命中段记录区间；结束取
    首尾命中段并成覆盖区间（该语步内容来源于原文的区段）。
    命中总长不足内容 30% 视为定位失败（避免只蹭到通用短语误定位）。
    性能护栏：单语步 find 尝试上限 3000 次（约 0.1s 量级），超限停止。
    """
    import re as _re
    if not abstract or not content:
        return None, None
    # 复用 _move_char_range 的归一化缓存（同源文本多语步共享一次归一化）
    _move_char_range(abstract, "\x00预热缓存")
    cache = _NORM_CACHE
    norm_abs, map_to_original = cache["norm"], cache["map"]
    if not norm_abs or not map_to_original:
        return None, None
    lower_abs = norm_abs.lower()
    _flat = lambda s: "".join(ch for ch in s if not ch.isspace() and ch != "　")
    flat_content = _flat(content)
    if not flat_content:
        return None, None

    def _min_len(seg: str) -> int:
        return 3 if any(c.isdigit() or (c.isascii() and c.isalpha()) for c in seg) else 4

    def _find(seg: str):
        pos = norm_abs.find(seg)
        if pos < 0:
            pos = lower_abs.find(seg.lower())
        return pos

    i, n = 0, len(content)
    spans = []
    matched_total = 0
    attempts = 0
    while i < n and attempts < 3000:
        matched_len = 0
        for ln in range(n - i, 2, -1):
            attempts += 1
            if attempts >= 3000:
                break
            seg = _flat(content[i:i + ln])
            if len(seg) < _min_len(seg):
                continue
            pos = _find(seg)
            if pos >= 0:
                matched_len = ln
                s0 = map_to_original[pos]
                s1 = map_to_original[min(pos + len(seg) - 1, len(map_to_original) - 1)] + 1
                spans.append((s0, s1))
                matched_total += len(seg)
                break
        if matched_len:
            i += matched_len
        else:
            rest = content[i:]
            m = _re.search(r"[。！？；，、：]", rest)
            i += m.end() if m else len(rest)
    if not spans or matched_total < 0.3 * len(flat_content):
        return None, None
    spans.sort()
    return spans[0][0], spans[-1][1]


def _move_char_range(abstract: str, text: str) -> tuple:
    """语步文本在摘要中的字符范围（与前端 charRange 同款两级匹配）。

    ① 精确 indexOf；② 去空白差异匹配（GLM 切分可能增减空格/换行）并映射回原始下标。
    语步句子在摘要中不相邻时（拼接文本非连续子串）返回 (None, None)，
    由 sentence_indices 承担定位。返回 (start, end)，end 为开区间。
    """
    idx = abstract.find(text)
    if idx >= 0:
        return idx, idx + len(text)
    # 去空白归一化按源文本缓存（id+len 双键防 id 复用）：同一次归一化里同一原文
    # 会被多个语步/多句拼接反复定位，逐字符归一化 21M 级文本单次 ~4s，重复调用
    # 累计几十分钟不返回（2026-09-22 49MB txt 卡死根因之一）；缓存后只算一次
    global _NORM_CACHE
    cached = _NORM_CACHE.get("src")
    if cached is None or cached is not abstract or _NORM_CACHE.get("len") != len(abstract):
        norm_chars, map_to_original = [], []
        for i, ch in enumerate(abstract):
            if not ch.isspace() and ch != "　":
                norm_chars.append(ch)
                map_to_original.append(i)
        _NORM_CACHE = {"src": abstract, "len": len(abstract),
                       "norm": "".join(norm_chars), "map": map_to_original}
    # 固定读取单槽对象：async 批量线程可能并发重建全局缓存，避免 norm/map 跨版本错配
    cache = _NORM_CACHE
    norm_abs = cache["norm"]
    norm_text = "".join(ch for ch in text if not ch.isspace() and ch != "　")
    if not norm_text:
        return None, None
    n_start = norm_abs.find(norm_text)
    if n_start < 0:
        n_start = norm_abs.lower().find(norm_text.lower())
    if n_start < 0:
        return None, None
    map_to_original = cache["map"]
    start_idx = map_to_original[n_start]
    last_idx = map_to_original[min(n_start + len(norm_text) - 1, len(map_to_original) - 1)]
    return start_idx, (last_idx if last_idx is not None else start_idx) + 1


def _locate_spliced_move(abstract: str, spliced_text: str) -> tuple:
    """非连续拼接语步的兜底定位：按句切分逐句在原文定位。

    LLM 输出的语步文本可能是原文中不相邻句子的拼接（如 Background=句1,2,4,5），
    且拼接处常丢失句间空格（"systems.This approach"）。处理：
    ① 把拼接文本按句末标点切分，逐句（去空白对比）在原文定位；
    ② 命中的句子用原文原样（含正确空格）按原文字符顺序重组 text；
    ③ 返回 (首句start, 首句end, 重组text)；一句都定位不到则返回 (None, None, 原text)。
    """
    if not abstract or not spliced_text:
        return None, None, spliced_text
    # 按句末标点切分（LLM 拼接丢空格，句点后直接跟大写字母也算句界）
    import re as _re
    parts = [p.strip() for p in _re.split(r"(?<=[.!?。！？])\s*", spliced_text) if p.strip()]
    if len(parts) < 2:
        return None, None, spliced_text
    hits = []  # (start, end, 原文句子)
    for part in parts:
        st, en = _move_char_range(abstract, part)
        if st is not None:
            hits.append((st, en, abstract[st:en]))
    if not hits:
        return None, None, spliced_text
    hits.sort(key=lambda x: x[0])
    # 至少两句命中才认定是拼接场景（单句直接走 _move_char_range 已处理）
    if len(hits) < 2:
        return None, None, spliced_text
    first_start, first_end = hits[0][0], hits[0][1]
    # 原文句子重组：句间补一个空格（英文摘要原文句间即空格；中文无空格也兼容）
    rebuilt = hits[0][2]
    for _, _, sent in hits[1:]:
        rebuilt += (" " if not sent[:1].isspace() and not rebuilt[-1:].isspace() else "") + sent
    return first_start, first_end, rebuilt


_CLAUSE_BOUNDARY_RE = None


def _first_locatable_clause_range(abstract: str, text: str):
    """小句级兜底定位：拼接语步文本按小句切分，返回首个可在原文定位的小句区间。

    句内挖段拼接（"鉴于此，本文将X聚类分析，" + "提出了…方法。"——句子3挖掉
    中段）与跨句拼段（句子3的中段小句 + 句子4~8）都不过句级切分这一关，
    _locate_spliced_move 按句切只有 1 段而失败。改按小句（逗号/分号）切分
    逐段定位，取首段区间（与多段语步"位置取首段"的既有约定一致）。
    一段都定位不到返回 None。
    """
    if not abstract or not text:
        return None
    # 两轮：先找 ≥6 字的实义小句（"鉴于此，"/"首先，"类 ≤5 字标记小句代表性差），
    # 全都定位不到再放宽到任意可定位小句
    for _min_len in (6, 1):
        for _s, _e in _split_clauses(text):
            _clause = text[_s:_e]
            if len(_clause.strip()) < _min_len:
                continue
            st, en = _move_char_range(abstract, _clause)
            if st is not None:
                return st, en
    return None


def _split_clauses(text: str) -> list:
    """按句读标点（。！？；，：等）把原文切成小句，返回 [(start, end)]，含标点。

    分句级语义片段对齐的原子单元（2026-11-06 用户定稿）：一个长句常含多个
    语步功能（"本文针对X问题，采用Y策略" = 目的+方法），句子级对齐会把整句
    判给重叠更多的单一语步、其余语步置空，片段被吞。以小句为原子单元后，
    片段可在逗号/分号处切分归属不同语步。枚举顿号（、）不切，保持列举项
    完整；半角逗号按"后非数字"切（中文摘要的"实验表明,该方法"无后随空白也要
    切，仅千分位 3,400 不切）；其余英文半角标点需后随空白才断（避免小数 1.5
    与缩写 e.g. 被切）。与 training.rule_engine._CLAUSE_BOUNDARY_RE 手工同步。
    """
    import re as _re
    global _CLAUSE_BOUNDARY_RE
    if _CLAUSE_BOUNDARY_RE is None:
        _CLAUSE_BOUNDARY_RE = _re.compile(
        r"[。！？；，：]|[,](?!\d)|[!?;:](?=\s)|\.(?=[\s\"'”’\)\]]|$)"
        # "by + 方法动名词"语义边界：与 training.rule_engine._CLAUSE_BOUNDARY_RE
        # 手工同步（2026-11-07：by 前无逗号的 "addresses X by employing Y" 拆分）
        r"|\s(?=by\s+(?:employing|using|adopting|applying|introducing|combining|"
        r"leveraging|utilizing|incorporating|integrating|designing|developing|"
        r"training|proposing)\b)"
        # "and finds/shows/discovers that"发现声明边界（2026-11-30 用户实测：
        # "This study compares X and finds that Y"无逗号——一个不可分小句
        # 被赢家通吃。在 "and finds that" 前切分允许目的/结果分属不同语步）
        r"|\s(?=and\s+(?:finds?|discovers?|shows?|reveals?|demonstrates?)\s+that\b)")
    spans = []
    start = 0
    for m in _CLAUSE_BOUNDARY_RE.finditer(text):
        end = m.end()
        # 边界标点后的收尾引号/括号并入本小句
        while end < len(text) and text[end] in "”’\"')]}":
            end += 1
        seg = text[start:end]
        if seg.strip():
            spans.append((start, end))
        start = end
    if start < len(text) and text[start:].strip():
        spans.append((start, len(text)))
    return spans


def _align_moves_to_clauses(moves: list, abstract: str) -> None:
    """摘要语步小句级对齐与重建：以小句（逗号/分号级片段）为原子单元重组各语步。

    分句级语义片段（2026-11-06 用户定稿）：允许不完整句子，一个长句内的语义
    转折处（逗号/分号）可拆给不同语步。LLM 常见三类缺陷仍在此统一修复：
    ① 半截切断——片段从词语/数字中间断开（"…降低 61%、56、" + "42%，系统…"），
       对齐到最近小句边界自动修复；
    ② 漏句——五段拼接没有覆盖原文全部内容（漏掉的连接性小句就近归并，不丢弃）；
    ③ 拼接丢空格——非连续小句拼接处无空格导致定位失败（重组用原文切片，天然恢复）。
    规则：
    ① 无位置的语步先补定位（indexOf + 去空白两级）；
    ② 小句归属：分给 [start,end) 与其重叠最多的语步；
    ③ 未被认领的小句延续归属给原文中前一小句的语步（就近归并不丢弃）；
    ④ 按原文顺序用连续小句段重组各语步 text，位置取首段；非连续段拼接保留原文；
    ⑤ 参与竞争但没赢得任何小句的语步置空；始终定位不到的语步保留原文摘录不动。
    """
    if not abstract or not moves:
        return
    sents = _split_clauses(abstract)
    if not sents:
        return

    def _overlap(a0, a1, b0, b1):
        return max(0, min(a1, b1) - max(a0, b0))

    # 定位失败的语步先补定位；仍失败的标记为不参与竞争
    _competing = []
    for mi, mv in enumerate(moves):
        if (mv.get("start") is None or mv.get("end") is None) and mv.get("text"):
            st, en = _move_char_range(abstract, str(mv["text"]))
            if st is not None:
                mv["start"], mv["end"] = st, en
        if mv.get("start") is not None and mv.get("end") is not None:
            _competing.append(mi)

    # 每句归属：句子分给重叠最多的参与语步
    owners = {}  # sent_idx -> move_idx
    for si, (s0, s1) in enumerate(sents):
        best_mi, best_ov = None, 0
        for mi in _competing:
            mv = moves[mi]
            ov = _overlap(mv["start"], mv["end"], s0, s1)
            if ov > best_ov:
                best_mi, best_ov = mi, ov
        if best_mi is not None:
            owners[si] = best_mi
    # 未认领句子延续归属：按原文顺序，归给前一个已认领句的语步
    # （LLM 漏句时不丢句子，就近并入前一语步——move 连续区段假设）
    _last_owner = None
    for si in range(len(sents)):
        if si in owners:
            _last_owner = owners[si]
        elif _last_owner is not None:
            owners[si] = _last_owner
    # 首部未认领句（第一个认领句之前）：归给第一个有内容的语步
    if owners:
        _first_claimed = min(owners)
        if _first_claimed > 0:
            _first_move = next((mi for mi, mv in enumerate(moves) if mv.get("text")), None)
            if _first_move is not None:
                for si in range(_first_claimed):
                    owners[si] = _first_move
    # 按语步重组：每个语步的小句集合（保持原文顺序），重算 text/start/end
    by_move = {}
    for si, mi in owners.items():
        by_move.setdefault(mi, []).append(si)
    for mi, mv in enumerate(moves):
        sis = by_move.get(mi)
        if not sis:
            # 参与了竞争但没赢得任何小句（定位失败或整段被邻居覆盖）→ 置空；
            # 未参与竞争（定位不到原文，如文件模式摘要抽取失败）→ 保留原文摘录不动
            if mi in _competing:
                mv["text"] = ""
                mv["start"] = None
                mv["end"] = None
                # 小句被邻居全部吞并的语步：其句序号已不代表最终归属，一并清除，
                # 避免前端字符范围列给空语步显示过期的句序号
                mv.pop("sentence_indices", None)
            continue
        # 按原文顺序重组：上方"首部未认领句"补派会在 owners 插入序尾部追加更小的
        # 句序号（如 [1,2,0]），不排序则 s0>s1 → 空切片 → 语步被误清空（2026-10-09
        # 测试人员"有语步结果但没有句子位置/结果变空"根因之一）
        sis = sorted(sis)
        # 连续小句段合并（相邻小句在原文中首尾相接）；段间断开时（LLM 给出交错
        # 片段，如方法=小句0+2、目的=小句1）各段分别取原文切片再拼接，保证
        # text 始终是原文逐字内容
        runs = []
        for si in sis:
            s0, s1 = sents[si]
            if runs and runs[-1][1] == s0:
                runs[-1][1] = s1
            else:
                runs.append([s0, s1])
        raw_seg = "".join(abstract[s0:s1] for s0, s1 in runs)
        stripped = raw_seg.strip()
        if not stripped:
            mv["text"], mv["start"], mv["end"] = "", None, None
            # 与上方置空分支同口径：句序号随文本一并清除，防止空语步残留过期句序号
            mv.pop("sentence_indices", None)
            continue
        # 位置覆盖首段（strip 首尾空白但保留边界标点），并同步重算精确字符范围
        _first_raw = abstract[runs[0][0]:runs[0][1]]
        _last_raw = abstract[runs[-1][0]:runs[-1][1]]
        lead = len(_first_raw) - len(_first_raw.lstrip())
        trail = len(_last_raw) - len(_last_raw.rstrip())
        mv["start"] = runs[0][0] + lead
        mv["end"] = runs[-1][1] - trail
        mv["text"] = stripped


def _moves(raw: Any, tool_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    # 题名透出（2026-09-21）：文件模式 _result_payload 已把提取的真实标题放
    # payload.document_title，_moves 此前不读 → 弹窗题名列恒显示文件名
    _ptitle = str(payload.get("document_title") or payload.get("title") or "").strip()
    if _ptitle and not str(data.get("document_title") or "").strip():
        data["document_title"] = _ptitle
    overall_confidence = data.get("confidence")
    move_confidence = data.pop("move_confidence", None) or {}
    # 引擎的句序号（每语步句子在摘要原句序中的位置列表）：非连续语步（句子在原文中
    # 不相邻，拼接文本无法做字符级定位）唯一忠实的定位方式，供前端字符范围列降级
    # 展示（charRange 的 sentence_indices 终极回退）。2026-10-09 前只整体 pop 丢弃，
    # 前端降级通道断裂，非连续语步的字符范围恒显示"—"。
    _sent_idx_by_move = data.pop("sentence_indices_by_move", None) or {}
    # en-abstract-move 标签中文化（2026-10-15）：置信度/句序号/统计的键都是引擎
    # 英文标签，先统一映射成中文，下方两处 append 的 label 查找/输出才能对上
    if tool_id == "en-abstract-move":
        move_confidence = {_move_label_zh(k): v for k, v in move_confidence.items()}
        _sent_idx_by_move = {_move_label_zh(k): v for k, v in _sent_idx_by_move.items()}
        if isinstance(data.get("move_statistics"), dict):
            data["move_statistics"] = {_move_label_zh(k): v for k, v in data["move_statistics"].items()}
    # source 分流须按 raw 自身是否 dict，不能用 data 真值：上方题名透出可能已往
    # 空 data 写入 document_title 使其变真值 → 引擎返回列表形态（如 fund 引擎的
    # moves 数组）时 source 恒空、moves 全部丢失（2026-11-07 CI 存量失败根因，
    # 五工具集成测试 fund/zh/file 实测复现）
    source = _list(raw.get("moves", raw.get("spans", [])) if isinstance(raw, dict) else raw)
    moves = []
    # GLM 按规则库 output_schema 直接输出「类别→文本」扁平 dict（如 {研究方法: "..."}），
    # 既无 moves 也无 spans。此时按有序类别集合还原成结构化 moves，否则 moves 恒为空、
    # 前端与 move_segments 投影表都拿不到数据。
    if not source and isinstance(raw, dict):
        categories = (_MOVE_CATEGORIES_EN if tool_id == "en-abstract-move"
                   else _MOVE_CATEGORIES_FUND if tool_id == "fund-move"
                   else _MOVE_CATEGORIES_ZH)
        # 引擎输出的 sentence_indices_by_move（每语步句序号）是内部定位数据，
        # 不进公开响应（下方 data.pop 一并清除），定位由 start/end 表达
        # 摘要原文（优先 document.abstract，文件模式由 _result_payload 回填）
        abstract_text = ""
        document_data = data.get("document") if isinstance(data.get("document"), dict) else {}
        if document_data.get("abstract"):
            abstract_text = str(document_data["abstract"])
        elif isinstance(payload.get("text"), str):
            abstract_text = payload["text"]
        # 对齐源与引擎同口径截断 300k（preparsed 文件模式 payload.text 是全量解析文本，
        # 49MB 级会到 21M 字符；引擎只处理了前 300k，语步文本在 300k 之外必然定位
        # 失败——每次 miss 触发全文逐字符归一化（21M 约 4s），拼接兜底按句循环调用
        # 累计几十分钟不返回，2026-09-22 zh-abstract-move 49MB 卡死根因）
        abstract_text = abstract_text[:300000]
        # 定位/对齐同源（2026-11-06 斜拉索篇实测修复）：摘要先过 strip_non_move_artifacts
        # 再定位。此前定位用原始 payload（含 PDF 行距换行/空白），下方小句对齐却用
        # 清洗后的 document.abstract——两套坐标系偏移不一致（实测 693 vs 596 字），
        # 小句归属按错误偏移竞争 → 语步在逗号处被整段错分（目的/方法互换、结论丢失）。
        # 先清洗后定位，两阶段同文本同坐标，返回前端的 document.abstract 与 moves
        # start/end 也严格一致
        abstract_text = strip_non_move_artifacts(abstract_text)
        for label in categories:
            text = raw.get(label)
            has_text = text not in (None, "")
            start = end = None
            if has_text and abstract_text:
                start, end = _move_char_range(abstract_text, str(text))
                if start is None:
                    # 非连续拼接定位失败（语步句子在原文中不相邻，或 LLM 拼接时丢空格）：
                    # 按句切分逐句定位，用原文句子重组 text（恢复句间空格），位置取首句
                    start, end, text = _locate_spliced_move(abstract_text, str(text))
            # 英文类别 → 中文标签（raw 取值仍用英文键，输出统一中文）
            _label_out = _move_label_zh(label)
            moves.append({
                # moves 输出契约 = 弹窗四要素：语步类别(label) + 原文片段(text) +
                # 句子位置(start/end) + 置信度评分(confidence)。move_code/move_name
                # 与 label 同值冗余，不输出；句序号等内部定位数据同样不进公开响应
                "label": _label_out,
                "text": text or "",
                "start": start,
                "end": end,
                # 空语步置信度：判空本身是有确信度的分类决策（引擎已在 move_confidence
                # 给出判空确信度，见 semantic_service 空语步缺失置信度），不置 None；
                # 取不到时回退整体置信度。2026-10-09 前曾置 None，与引擎设计相抵触
                "confidence": move_confidence.get(_label_out, overall_confidence),
                **({"sentence_indices": list(_sent_idx_by_move[_label_out])}
                   if has_text and _sent_idx_by_move.get(_label_out) else {}),
            })
    # fund-move 文本模式：语步内容在原文中的字符位置（与摘要平铺分支同款定位逻辑）。
    # 基金工具文本字段是 project_document_text（text 是其他工具的键；文件模式
    # preparsed 后 text 为全量解析文本）——2026-10-13 修复：此前只读 text，
    # 文本模式定位源恒空 → moves[].start/end 全 None → 弹窗「文本位置」列全空
    _fund_src_text = str(payload.get("text") or payload.get("project_document_text") or "").strip() if tool_id == "fund-move" else ""

    for index, item in enumerate(source):
        if not isinstance(item, dict):
            item = {"text": str(item)}
        label = item.get("label") or item.get("move_name") or item.get("move_type") or item.get("move") or item.get("type")
        # 英文摘要语步 spans 路径同样中文化（键已在上方统一重映射）
        label = _move_label_zh(label)
        content = item.get("content") or item.get("text") or item.get("sentence") or ""
        _f_start = _f_end = None
        if _fund_src_text and content:
            _f_start, _f_end = _move_char_range(_fund_src_text, str(content))
            if _f_start is None:
                # 基金语步是 LLM 归纳改写文本，整段匹配常落空 → 片段级贪心回退
                _f_start, _f_end = _locate_fund_move_span(_fund_src_text, str(content))
        # 章节回退：LLM 未给该语步 source_sections（如应用价值常缺）→ 按内容
        # 字符起点反查所在章节路径，文件模式弹窗「文本位置」不再落空
        _f_sections = _list(item.get("source_sections") or item.get("source_section"))
        if not _f_sections and _fund_src_text and _f_start is not None:
            _f_sections = _fund_heading_sections(_fund_src_text, _f_start)
        moves.append({
            **item,
            "start": item.get("start") if item.get("start") is not None else _f_start,
            "end": item.get("end") if item.get("end") is not None else _f_end,
            "label": label,
            "text": content,
            # sentence_index/sentence_indices/position 为内部定位数据，弹窗不展示，
            # 不进公开响应；定位信息统一由 start/end + source_sections 表达
            "source_sections": _f_sections,
            "confidence": _confidence(item, move_confidence.get(label, overall_confidence)),
        })
        # 引擎/上游中间字段不进公开响应：move_code/move_name(与 label 同值冗余)、
        # content/move_type(已被 text/label 替代)、sources(source_sections 同值副本)、
        # n_fragments(内部聚合计数)、sentence 定位系列
        for _drop in ("move_code", "move_name", "content", "move_type", "move", "type",
                      "sources", "n_fragments", "sentence_index", "sentence_indices", "position"):
            moves[-1].pop(_drop, None)
    statistics = data.get("move_statistics")
    # sentence_indices_by_move 已在上方 pop，并按语步分发为 moves[].sentence_indices
    if not statistics:
        # 5 类语步框架完整统计：空语步也以 0 出现，而非被丢弃
        _counter = Counter(item["label"] for item in moves if item.get("label") and item.get("text"))
        statistics = {}
        for item in moves:
            lbl = item.get("label")
            if lbl and lbl not in statistics:
                statistics[lbl] = _counter.get(lbl, 0)
    document = data.get("document") if isinstance(data.get("document"), dict) else {}
    # 题名 = 用户提供的题目/项目名称优先（2026-11-04 用户实测修复，同 2026-10-18
    # 关键词工具定稿口径）：引擎自提取标题是内容分析副产物（基金文本会把"一、
    # 立项依据 …"开头当标题），setdefault 挡不住引擎错值 → document.title 变成
    # 正文开头。用户提供时直接覆盖
    _user_title = _title_text(payload.get("project_name"), payload.get("document_title"), payload.get("title"))
    if _user_title:
        document["title"] = _user_title
        # 顶层 document_title 同步用户题名（2026-11-10 测试用例 TC-053/059：基金传
        # project_name 后 document.title 正确、顶层 document_title 仍回显文件名）
        data["document_title"] = _user_title
    else:
        document.setdefault("title", "")
    # language 按输入文本实际语言判定（而非按工具页面写死）；引擎已显式给出时保留引擎值
    _detected_lang = _detect_language(document.get("abstract") or payload.get("text") or payload.get("project_document_text") or payload.get("abstract"))
    document.setdefault("language", _detected_lang or ("en" if tool_id == "en-abstract-move" else "zh"))
    # 摘要原文：引擎输出不回传输入文本，这里从请求 payload 补回，供前端可视化弹窗
    # 按字符范围定位每个语步（move.text 在 abstract 内 indexOf 算起止）。
    # 单篇 text / 基金项目 project_document_text；data.document.abstract 优先。
    if not document.get("abstract"):
        document["abstract"] = (payload.get("text") or payload.get("project_document_text")
                                or payload.get("abstract") or data.get("abstract") or "")
        # 响应体积护栏：preparsed 文件模式 payload.text 是全量解析文本（49MB txt 达
        # 21M 字符），整段回传前端会拖垮弹窗渲染与接口传输；定位对齐已在 300k 内
        # 完成，此处与对齐源同口径截断（真实摘要远小于此，截断只影响病态超长输入）
        if len(str(document["abstract"])) > 300000:
            document["abstract"] = str(document["abstract"])[:300000]
    # 基金语步的原文片段来自申报书全文（文件模式下 abstract 只是摘要，匹配会大面积
    # 失败）：用引擎传出的内部全文（source_full_text，不进公开响应）作为高亮定位源
    if tool_id == "fund-move":
        _full = str(data.get("source_full_text") or "")
        if _full and len(_full) > len(str(document.get("abstract") or "")):
            document["abstract"] = _full
        data.pop("source_full_text", None)
    # 摘要语步小句级对齐（2026-11-06 分句级语义片段定稿）：允许不完整句子，
    # 一个长句内的语义转折处（逗号/分号）可拆给不同语步；对齐只修复半截切断
    # （片段从词/数中间断开时吸附到最近小句边界）与漏句，不再把整句强制归并
    # 给单一语步。基金语步是归纳性文本不做对齐。
    # 对齐源先过 URL/邮箱剥离（与 service 语步清洗同口径），防止清掉的链接
    # 句子在对齐重组时被拼回语步。
    if tool_id in {"zh-abstract-move", "en-abstract-move"} and document.get("abstract"):
        document["abstract"] = strip_non_move_artifacts(str(document["abstract"]))
        _align_moves_to_clauses(moves, str(document["abstract"]))
        # 实验结果句从 Methods 归位到 Results（2026-11-30 用户实测：小句对齐后
        # "Experiments on X show Y" 句仍留在 Methods——引擎 F2 规则拆出的
        # Results 是非连续拼接文本，归一化层 locate 失败后该小句无主、就近
        # 落回 Methods。这里在最终文本上做确定性搬迁兜底）
        if tool_id == "en-abstract-move":
            _mv_methods = next((m for m in moves if m.get("label") == "方法"), None)
            _mv_results = next((m for m in moves if m.get("label") == "结果"), None)
            if _mv_methods and _mv_results and _mv_methods.get("text"):
                import re as _re_exp
                _exp_start = _re_exp.compile(
                    r"^(?:Experiments?|Experimental results?|Results?|Evaluations?|Ablations?|Benchmark)",
                    _re_exp.IGNORECASE)
                _demo_verb = _re_exp.compile(
                    r"\b(?:show|demonstrate|demonstrates|reveal|reveals|achieve|achieves|"
                    r"outperform|outperforms|improve|improves)\b", _re_exp.IGNORECASE)
                _sents = _re_exp.split(r"(?<=[.!?])\s+", _mv_methods["text"])
                _moved_exp = [s.strip() for s in _sents
                              if _exp_start.match(s.strip()) and _demo_verb.search(s)]
                if _moved_exp:
                    _kept_exp = [s.strip() for s in _sents
                                 if not (_exp_start.match(s.strip()) and _demo_verb.search(s))]
                    _mv_methods["text"] = " ".join(s for s in _kept_exp if s)
                    _existing = (_mv_results.get("text") or "").strip()
                    _mv_results["text"] = (_existing + " " if _existing else "") + " ".join(_moved_exp)
                    # 位置覆盖更新：Methods 取首句位置（非连续时归一化层多段拼接兜底）
                    if _mv_methods["text"]:
                        _s2, _e2 = _move_char_range(str(document["abstract"]), _mv_methods["text"])
                        if _s2 is not None:
                            _mv_methods["start"], _mv_methods["end"] = _s2, _e2
                    else:
                        _mv_methods["start"] = _mv_methods["end"] = None
        # 非空语步位置兜底（2026-12-01 用户定稿：有文本的语步必须返回字符区间，
        # 句序号不能作为唯一定位）：句内挖段/跨句拼段语步句级定位失败时按小句
        # 兜底取首段区间；文本保持原样不被改写（前端另有多段区间展示）
        for _mv in moves:
            if _mv.get("text") and (_mv.get("start") is None or _mv.get("end") is None):
                _range = _first_locatable_clause_range(
                    str(document["abstract"]), str(_mv["text"]))
                if _range is not None:
                    _mv["start"], _mv["end"] = _range
    result = {
        **data,
        "document": document,
        "moves": moves,
        "move_count": len(moves),
        "sentence_count": data.get("sentence_count") or len(moves),
        "input_type": payload.get("input_type"),
        "move_statistics": statistics,
        "move_confidence": move_confidence,
    }
    # 精简：删除顶层平铺的「类别→文本」字段（GLM 原始输出残留，与 moves 数组重复；
    # 前端专用渲染与 move_segments 投影均只读 moves 数组，不读顶层平铺）。
    for _cat in _MOVE_CATEGORIES_ZH + _MOVE_CATEGORIES_EN:
        result.pop(_cat, None)
    # 跨语言输入提示：中文页收到纯英文文本(或反向)时告知用户切换识别页
    if _detected_lang and tool_id in {"zh-abstract-move", "en-abstract-move"}:
        _expected_lang = "en" if tool_id == "en-abstract-move" else "zh"
        if _detected_lang != _expected_lang:
            _lang_name = "英文" if _detected_lang == "en" else "中文"
            _page_name = "英文摘要语步识别" if _detected_lang == "en" else "中文摘要语步识别"
            result["language_mismatch"] = f"检测到输入文本为{_lang_name}，请切换到{_page_name}功能页后重新识别"
    if tool_id == "fund-move":
        result.setdefault("writeback", {"status": "not_requested", "project_record_id": None, "performance_evaluation_task_id": None})
    return result


def _cap_classification_to_three_levels(item: Dict[str, Any]) -> Dict[str, Any]:
    """分类结果统一截断到前三级（一级 / 二级 / 三级）。

    匹配可深于三级（如 R473 完整链 R>R4>R47>R473）；专业领域分类的输出
    （level_1/2/3、classification_path、classification_code）只保留前三级，
    分类号上溯到三级码（R473→R47），保证响应各层级字段与弹窗三级展示一致、
    不出现"四级链 vs 三级表"或"跳级"矛盾。
    """
    pc = _list(item.get("path_codes"))
    if len(pc) <= 3:
        return item
    pn = _list(item.get("path_names"))
    return {
        **item,
        "clc_code": pc[2],
        "clc_name": pn[2] if len(pn) > 2 else item.get("clc_name"),
        "path_codes": pc[:3],
        "path_names": pn[:3],
    }


def _domain_classification(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """专业领域分类：按 Vue 契约输出 document/selected_domain/domain_match_result/
    multilevel_classification_results/classification_confidence/domain_labels/
    candidate_classifications/manual_confirmation/data_distribution_report。"""
    data = raw if isinstance(raw, dict) else {}

    # 1. document — 从 payload 取真实输入
    # language 按输入文本实际语言判定（2026-11-30 修复：此前恒 null）
    _doc_text = str(payload.get("text") or payload.get("abstract") or "")
    document = {
        "document_id": None,
        "title": str(payload.get("title") or ""),
        "abstract": str(payload.get("abstract") or payload.get("text") or "")[:300000],
        "keywords": [str(k) for k in _list(payload.get("keywords")) if k],
        "language": _detect_language(_doc_text),
        "source_file": payload.get("file_name"),
    }

    # 2. selected_domain
    domain_code = str(data.get("domain_code") or "")
    domain_name = str(data.get("domain_name") or "")
    selected_domain = {"code": domain_code, "name": domain_name,
                       "auto_judged": bool(data.get("domain_auto_judged"))}

    # 3. domain_match_result — 根据分类号是否解析成功判定匹配
    clc = _cap_classification_to_three_levels(data.get("clc_classification") or {})
    clc_resolved = bool(clc.get("clc_code"))
    match_status = "matched" if clc_resolved else "mismatched"
    # 用主分类真实置信度（检索佐证度）作领域匹配分，不再写死 0.9；clc 未解析才给低分
    match_score = (clc.get("confidence") or 0.5) if clc_resolved else 0.3
    domain_match_result = {
        "selected_domain": selected_domain,
        "status": match_status,
        "match_score": match_score,
        "message": f"文献分类号{'已成功解析' if clc_resolved else '未能解析'}，与所选领域「{domain_name}」{'匹配' if clc_resolved else '可能不匹配'}",
        "evidence": document["keywords"][:5],
    }

    # 4. multilevel_classification_results — 从 clc_classification 拆层级
    multilevel = []
    if clc:
        pn = clc.get("path_names") or []
        pc = clc.get("path_codes") or []
        cpath = [f"{c} {n}" for c, n in zip(pc, pn)] if pc and pn else []
        l1 = cpath[0] if cpath else ""
        l2 = cpath[1] if len(cpath) > 1 else l1
        l3 = cpath[-1] if cpath else l1
        # 分类对象输出契约 = 弹窗读取字段：classification_path/level_1-3/confidence/role。
        # order(内部排序)/classification_code(候选 optionKey 只读 candidate_classifications)/
        # evidence(恒空)弹窗不读取，不进公开响应
        multilevel.append({
            "role": "main",
            "level_1": l1, "level_2": l2, "level_3": l3,
            "classification_path": cpath,
            # 主表字段（2026-10-19 修复：classifications 复用 multilevel，弹窗
            # 主表读 clc_code/category_name，此前两键缺失 → 主表分类号/名称全空，
            # 用户误以为训练标签未生效）
            "clc_code": clc.get("clc_code") or (pc[-1] if pc else ""),
            "category_name": pn[-1] if pn else l3,
            "confidence": clc.get("confidence", 0.0),
        })

    # 5. classification_confidence
    overall = clc.get("confidence", 0.0) if clc else 0.0
    classification_confidence = {"overall": overall, "level_1": overall, "level_2": overall, "level_3": overall}

    # 6. domain_labels
    domain_labels = []
    if domain_name:
        domain_labels.append({"label": domain_name, "confidence": match_score})
    if clc.get("clc_name"):
        domain_labels.append({"label": clc["clc_name"], "confidence": overall})

    # 7. candidate_classifications — 首条为主分类（与"专业领域多层级分类结果"一致），
    #    其后追加检索候选（按 clc_code 去重，跳过与主分类重复者）。
    cands_raw = _list(data.get("rag_top_k_candidates"))[:5]
    candidate_classifications = []
    main_code = clc.get("clc_code") if clc else None
    _seen_codes = set()
    # 首选 = 主分类路径（与上方多层级分类结果表第一行一致）
    if clc and main_code:
        m = multilevel[0] if multilevel else {}
        candidate_classifications.append({
            "candidate_id": "cand_main",
            "rank": 1,
            "role": "main",
            "classification_code": main_code,
            "level_1": m.get("level_1", ""),
            "level_2": m.get("level_2", ""),
            "level_3": m.get("level_3", ""),
            "classification_path": m.get("classification_path", []),
            "confidence": clc.get("confidence", 0.0),
            "evidence": [],
        })
        _seen_codes.add(main_code)
    for i, cand in enumerate(cands_raw):
        cand = _cap_classification_to_three_levels(cand)
        code = cand.get("clc_code")
        if not code or code in _seen_codes:
            continue
        score = cand.get("score")
        try:
            score = float(score) if score is not None else None
        except (TypeError, ValueError):
            score = None
        # 候选规则：置信度 ≥0.8 且严格低于主分类置信度（候选须比主结果小；低于0.8不进候选区）
        if score is None or score < 0.8:
            continue
        if overall and score >= overall:
            continue
        _seen_codes.add(code)
        cpn = cand.get("path_names") or []
        cpc = cand.get("path_codes") or []
        cpath = [f"{c} {n}" for c, n in zip(cpc, cpn)] if cpc and cpn else []
        candidate_classifications.append({
            "candidate_id": f"cand_{i + 1}",
            "rank": cand.get("rank", len(candidate_classifications) + 1),
            "role": "main",
            "classification_code": code,
            "level_1": cpath[0] if cpath else "",
            "level_2": cpath[1] if len(cpath) > 1 else (cpath[0] if cpath else ""),
            "level_3": cpath[-1] if cpath else "",
            "classification_path": cpath,
            "confidence": round(score, 2),
            "evidence": [],
        })

    # 8. manual_confirmation
    manual_confirmation = {
        "status": "pending",
        "confirmed_candidate_id": None,
        "confirmed_path": None,
        "candidate_count": len(candidate_classifications),
        "confirmed_by": None,
        "confirmed_at": None,
    }

    # 9. data_distribution_report（单篇也返回统一结构）
    l2_label = multilevel[0]["level_2"] if multilevel else ""
    l3_label = multilevel[0]["level_3"] if multilevel else ""
    data_distribution_report = {
        "document_count": 1,
        "classified_document_count": 1 if multilevel else 0,
        "classification_assignment_count": len(multilevel),
        "by_level_2": [{"category": l2_label, "assignment_count": 1, "document_count": 1, "percentage": 100.0}] if l2_label else [],
        "by_level_3": [{"category": l3_label, "assignment_count": 1, "document_count": 1, "percentage": 100.0}] if l3_label else [],
    }

    return {
        **data,
        "document": document,
        "selected_domain": selected_domain,
        "professional_domain": domain_name or selected_domain.get("name") or "",
        "domain_match_result": domain_match_result,
        "multilevel_classification_results": multilevel,
        "classification_confidence": classification_confidence,
        "domain_labels": domain_labels,
        "data_distribution_report": data_distribution_report,
        "taxonomy_version": data.get("taxonomy_version"),
        "classifications": multilevel,
        "levels": multilevel,
        "primary_classification": multilevel[0] if multilevel else None,
    }


def _derive_application_domain(primary: Any) -> List[Dict[str, Any]]:
    """领域标签从中图分类路径派生（2026-10-13 定稿）：一律取二级类名。

    一级类里"文化、科学、教育、体育 / 工业技术 / 数理科学和化学"等是人为聚合
    大类，二级才是学科边界（G8 体育 / TP 自动化技术、计算机技术 / O4 物理…）；
    单一学科大类的二级信息量也更足（I2 中国文学 / Q3 遗传学），故不再区分
    聚合/单一，统一取 path_names[1]。路径只判到一级时退一级（全库 939 处路径
    实测仅"T 工业技术"级保守输出出现过 2 次）；空路径 0 次，不做更深兜底。
    """
    src = primary if isinstance(primary, dict) else {}
    path_names = _list(src.get("path_names"))
    label = ""
    if len(path_names) >= 2:
        label = str(path_names[1]).strip()
    elif path_names:
        label = str(path_names[0]).strip()
    if not label:
        return []
    return [{"label": label, "confidence": _confidence(src)}]


def _avg(values: List[Any]) -> Optional[float]:
    nums = [v for v in values if isinstance(v, (int, float))]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 4)


def _en_distribution_report(result: Dict[str, Any]) -> Dict[str, Any]:
    """en-classify 文献分布分析报告：从归一化后的 classifications + domain_labels 汇总。

    镜像前端 renderClassification 的 fallback 逻辑（visualizationRenderers.js:213-244），
    让契约字段 literature_distribution_analysis_report 被真实数据填充而非恒空。
    en-classify 为单篇输入，document_count=1。
    """
    items = _list(result.get("classifications"))
    domains = _list(result.get("domain_labels"))

    cat_map: Dict[str, Dict[str, Any]] = {}
    for item in items:
        code = str(item.get("clc_code") or item.get("code") or "").strip()
        if not code:
            continue
        entry = cat_map.setdefault(code, {
            "clc_code": code,
            "category_name": str(item.get("clc_name") or item.get("label") or "").strip(),
            "classification_path": _list(item.get("classification_path")) or _list(item.get("path_names")),
            "document_count": 0,
            "confidences": [],
        })
        entry["document_count"] += 1
        conf = _confidence(item)
        if conf is not None:
            entry["confidences"].append(conf)
    by_clc_category = []
    for entry in cat_map.values():
        confs = entry.pop("confidences")
        entry["document_ratio"] = round(entry["document_count"] / max(len(items), 1), 4)
        entry["document_percentage"] = round(entry["document_ratio"] * 100, 1)
        entry["average_confidence"] = _avg(confs)
        by_clc_category.append(entry)

    dom_map: Dict[str, Dict[str, Any]] = {}
    for dom in domains:
        name = str(dom.get("label") or dom.get("name") or "").strip() if isinstance(dom, dict) else str(dom or "").strip()
        if not name:
            continue
        entry = dom_map.setdefault(name, {"label": name, "document_count": 0, "confidences": []})
        entry["document_count"] += 1
        if isinstance(dom, dict):
            conf = _confidence(dom)
            if conf is not None:
                entry["confidences"].append(conf)
    by_domain_label = []
    for entry in dom_map.values():
        confs = entry.pop("confidences")
        entry["document_percentage"] = round(entry["document_count"] / max(len(domains), 1) * 100, 1)
        entry["average_confidence"] = _avg(confs)
        by_domain_label.append(entry)

    return {
        "document_count": 1,
        "classified_document_count": 1 if items else 0,
        "clc_category_count": len(by_clc_category),
        "domain_label_count": len(by_domain_label),
        "by_clc_category": by_clc_category,
        "by_domain_label": by_domain_label,
        "domain_label_scope": "primary_only",
    }


def _en_cross_language_mapping(result: Dict[str, Any], payload: Dict[str, Any]) -> Dict[str, Any]:
    """en-classify 跨语言映射：英文文献必然经 英文→中文CLC 跨语言检索，分类成功即"已映射"。

    前端 enMappingCell 只读 status 与 source_terms[].label（visualizationRenderers.js:158）。
    内置向量映射时不列源术语（2026-09-19 用户定稿：论文题目在题名列已有，作为
    "映射源术语"显示在状态上方是噪声）；仅用户映射规则命中时才列命中术语。
    """
    primary = result.get("primary_classification") or {}
    pair = result.get("cross_language_pair") if isinstance(result.get("cross_language_pair"), dict) else {}
    pair_sec = result.get("cross_language_pair_secondary") if isinstance(result.get("cross_language_pair_secondary"), dict) else {}
    aux = result.get("auxiliary_classifications") or []
    sec_obj = aux[0] if aux and isinstance(aux[0], dict) else {}
    out = {
        # 2026-09-15 用户定稿：区分映射来源——内置向量永远在映射，"已映射"无信息量；
        # 内置显示机制名（内置向量映射），用户映射规则命中才显示"已映射（…命中）"
        "status": "内置向量映射",
        "source_language": "en",
        "target_language": "zh",
        "source_terms": [],
        # 跨语言代表术语对（2026-10-14 定稿）：最能代表文献中图分类的
        # "英文源术语—标准中文术语"（如 structural health monitoring—结构健康监测），
        # 引擎按用户表命中（显式翻译）或 GLM 选取+译名给出
        "source_term": str(pair.get("source_term") or ""),
        "zh_term": str(pair.get("zh_term") or ""),
    }
    # 交叉学科（B 方案 2026-10-14）：次分类自己的代表术语对，弹窗次分类行显示。
    # 只给"英文源术语—标准中文术语"本身，不带目标类目（分类号/类目名已在
    # classifications 列，映射格里重复是噪声）
    if pair_sec and sec_obj:
        out["secondary"] = {
            "source_term": str(pair_sec.get("source_term") or ""),
            "zh_term": str(pair_sec.get("zh_term") or ""),
        }
    return out


def _classification(raw: Any, tool_id: str) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    items = []
    if tool_id == "domain-classify":
        main = data.get("clc_classification")
        if main:
            items.append({**main, "role": "primary", "clc_code": main.get("clc_code") or main.get("code"), "label": main.get("clc_name") or main.get("label"), "confidence": main.get("score", main.get("confidence"))})
        domain_name = data.get("domain_name")
        domains = [{"code": data.get("domain_code"), "label": domain_name}] if domain_name else []
    else:
        main = data.get("main_classification")
        if main:
            items.append({**main, "role": "primary", "clc_code": main.get("clc_code") or main.get("code"), "label": main.get("clc_name") or main.get("label"), "confidence": main.get("score", main.get("confidence"))})
        for aux in _list(data.get("auxiliary_classifications")):
            items.append({**aux, "role": "secondary", "clc_code": aux.get("clc_code") or aux.get("code"), "label": aux.get("clc_name") or aux.get("label"), "confidence": aux.get("score", aux.get("confidence"))})
        domains = _list(data.get("domain_labels"))
    candidates_raw = _list(data.get("rag_top_k_candidates"))[:5]
    primary = items[0] if items else None
    # 应用场景领域：主分类派生（ac_zh/en-classify 后端不产出 domain_labels），
    # 一律取二级类名（_derive_application_domain，2026-10-13 定稿）
    if not domains and primary:
        domains = _derive_application_domain(primary)
        # 交叉学科：次分类同样派生领域标签 → 主领域+次领域双标签（同名去重）。
        # 非交叉的次分类与主分类同域，不额外加标签
        secondary = items[1] if len(items) > 1 else None
        if secondary and data.get("is_interdisciplinary"):
            _have = {str(d.get("label")) for d in domains if isinstance(d, dict)}
            domains = domains + [d for d in _derive_application_domain(secondary)
                                 if isinstance(d, dict) and str(d.get("label")) not in _have]

    # 候选分类（供前端"候选分类与人工确认"下拉框）：以 (主,次) 组合为单元。
    # 后端 _execute_classification 产出 candidate_combinations（1-3 组）；旧结果无此字段时
    # 从 main_classification + auxiliary_classifications 合成 1 组，保证下拉框永不空。
    combos = _list(data.get("candidate_combinations"))
    if not combos:
        combos = [{
            "rank": 1,
            "main_classification": data.get("main_classification"),
            "auxiliary_classifications": _list(data.get("auxiliary_classifications")),
            "is_interdisciplinary": bool(data.get("is_interdisciplinary", False)),
            "confidence": _confidence(primary) if primary else None,
            "reason": data.get("selection_reason", ""),
        }]

    def _path_of(obj: Any) -> List[str]:
        """从分类对象构建 "code name" 路径列表。"""
        src = obj if isinstance(obj, dict) else {}
        cpc = _list(src.get("path_codes"))
        cpn = _list(src.get("path_names"))
        if cpc and cpn:
            return [f"{c} {n}" for c, n in zip(cpc, cpn)]
        return _list(src.get("classification_path"))

    def _code_of(obj: Any) -> str:
        src = obj if isinstance(obj, dict) else {}
        return str(src.get("clc_code") or src.get("code") or "").strip()

    def _name_of(obj: Any) -> str:
        src = obj if isinstance(obj, dict) else {}
        return str(src.get("clc_name") or src.get("label") or "").strip()

    candidate_classifications = []
    # 主结果置信度：rank==1 的首选组合；候选须严格低于此值且 >0.6 才进下拉框
    _primary_conf = None
    for _c in combos:
        if isinstance(_c, dict) and _c.get("rank") == 1:
            _primary_conf = _confidence(_c)
            if _primary_conf is None:
                _primary_conf = _confidence(_c.get("main_classification"))
            break
    _seen_combos = set()
    for combo in combos:
        main_obj = combo.get("main_classification") if isinstance(combo, dict) else None
        if not main_obj:
            continue
        m_code = _code_of(main_obj)
        if not m_code:
            continue
        aux_list = _list(combo.get("auxiliary_classifications")) if isinstance(combo, dict) else []
        aux_obj = aux_list[0] if aux_list else None
        a_code = _code_of(aux_obj) if aux_obj else ""

        # 复合去重键：主+次组合
        combo_key = f"{m_code}+{a_code}" if a_code else m_code
        if combo_key in _seen_combos:
            continue
        _seen_combos.add(combo_key)

        # 候选规则：非首选候选须置信度 ≥0.8 且严格低于主结果置信度；首选(rank==1)作为主结果始终保留（低于0.8不进候选区）
        combo_conf = _confidence(combo) if _confidence(combo) is not None else _confidence(main_obj)
        if combo.get("rank") not in (None, 1):
            if combo_conf is None or combo_conf < 0.8:
                continue
            if _primary_conf is not None and combo_conf >= _primary_conf:
                continue

        m_path = _path_of(main_obj)
        a_path = _path_of(aux_obj) if aux_obj else []
        m_path_str = " > ".join(m_path) if m_path else f"{m_code} {_name_of(main_obj)}".strip()
        a_path_str = " > ".join(a_path) if a_path else (f"{a_code} {_name_of(aux_obj)}".strip() if a_code else "")
        if a_code:
            # 下拉框只显示"类号+名称"（完整路径在上方明细表展示）
            label = f"主：{m_code} {_name_of(main_obj)} ／ 次：{a_code} {_name_of(aux_obj)}"
            class_path = [f"主：{m_path_str}", f"次：{a_path_str}"]
            combined_code = f"{m_code}+{a_code}"
        else:
            label = f"主：{m_code} {_name_of(main_obj)}"
            class_path = m_path if m_path else [m_code]
            combined_code = m_code

        rank = combo.get("rank") if isinstance(combo, dict) else None
        candidate_classifications.append({
            "candidate_id": f"combo_{rank}",
            "rank": rank,
            "role": "combination",
            "classification_code": combined_code,
            "main_code": m_code,
            "main_name": _name_of(main_obj),
            "main_path": m_path,
            "aux_code": a_code or None,
            "aux_name": _name_of(aux_obj) if aux_obj else None,
            "aux_path": a_path or None,
            "level_1": m_path[0] if m_path else "",
            "level_2": m_path[1] if len(m_path) > 1 else (m_path[0] if m_path else ""),
            "level_3": m_path[-1] if m_path else "",
            "classification_path": class_path,
            "label": label,
            "confidence": _confidence(combo) if _confidence(combo) is not None else _confidence(main_obj),
            "is_interdisciplinary": bool(combo.get("is_interdisciplinary")) if isinstance(combo, dict) else False,
            "evidence": [{"reason": combo.get("reason", "")}] if isinstance(combo, dict) else [],
        })

    # 检索候选补充：把检索 top-K 候选作为"仅主分类"候选单元加入下拉框（去重 + 置信度阈值过滤）。
    # 检索候选是知识库真实类号、有检索依据；按检索相似度 score 过滤，低于阈值的不进下拉框。
    _seen_mains = {c.get("main_code") for c in candidate_classifications if c.get("main_code")}
    for cand in candidates_raw:
        score = _confidence(cand)  # 检索候选的 score 字段
        # 候选规则：置信度 ≥0.8 且严格低于主结果置信度（候选须比主结果小；低于0.8不进候选区）
        if score is None or score < 0.8:
            continue
        if _primary_conf is not None and score >= _primary_conf:
            continue
        code = _code_of(cand)
        if not code or code in _seen_mains:
            continue
        _seen_mains.add(code)
        cpath = _path_of(cand)
        rank = cand.get("rank")
        candidate_classifications.append({
            "candidate_id": f"rag_{rank}" if rank else f"rag_{len(candidate_classifications) + 1}",
            "rank": None,
            "role": "retrieval",
            "classification_code": code,
            "main_code": code,
            "main_name": _name_of(cand),
            "main_path": cpath,
            "aux_code": None,
            "aux_name": None,
            "aux_path": None,
            "level_1": cpath[0] if cpath else "",
            "level_2": cpath[1] if len(cpath) > 1 else (cpath[0] if cpath else ""),
            "level_3": cpath[-1] if cpath else "",
            "classification_path": cpath if cpath else [code],
            "label": f"主：{code} {_name_of(cand)}",
            "confidence": score,
            "is_interdisciplinary": False,
            "evidence": [{"reason": "语义检索候选（CLC 知识库）"}],
        })

    # 分类对象输出契约 = 弹窗读取字段：label/clc_code/classification_path/confidence/role
    # （+ 渲染降级链 code/category_name/path）。path_codes/path_names 已被 _path_of 收敛进
    # classification_path；rag_entry_id(检索命中内部ID)/clc_name(与 label 同值)等
    # 引擎中间字段弹窗不读取，不进公开响应
    _cls_keep = ("role", "label", "confidence", "classification_path",
                 "clc_code", "code", "category_name", "path", "level_1", "level_2", "level_3")
    for _c in items:
        if not _c.get("classification_path"):
            _p = _path_of(_c)
            if _p:
                _c["classification_path"] = _p
        for _k in list(_c):
            if _k not in _cls_keep:
                _c.pop(_k)

    manual_confirmation = {
        "status": "pending",
        "confirmed_candidate_id": None,
        "confirmed_path": None,
        "candidate_count": len(candidate_classifications),
        "confirmed_by": None,
        "confirmed_at": None,
    }
    result = {
        **data,
        "classifications": items,
        "primary_classification": primary,
        "candidates": candidates_raw,
        "candidate_classifications": candidate_classifications,
        "manual_confirmation": manual_confirmation,
        "domain_labels": domains,
        "confirmation_status": "pending" if items else "not_applicable",
    }
    if tool_id == "domain-classify":
        result.setdefault("selected_domain", {
            "code": data.get("domain_code"),
            "name": data.get("domain_name"),
        })
        result.setdefault("levels", items)
    return result


def _keywords(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    source = _list(data.get("keywords", data.get("keyword_results", [])) if data else raw)
    items = []
    for index, item in enumerate(source):
        value = item if isinstance(item, dict) else {"keyword": str(item)}
        term = value.get("keyword") or value.get("term") or ""
        items.append({
            **value,
            "keyword": term,
            "term": term,
            "normalized_term": value.get("normalized_term") or term,
            "score": _confidence(value),
            "confidence": _confidence(value),
            "rank": value.get("rank", index + 1),
            "terminology_source": value.get("terminology_source") or value.get("source"),
        })
        # 关键词输出契约 = 弹窗读取字段：关键词/标准词/排名/置信度/术语来源/
        # 分类映射/词典命中/权重调整/来源库。score(排序内部分)/weight(原始权重)、
        # matched_dictionary_term_id(词典条目内部ID)/type/source_position(无位置列)
        # 弹窗不读取，不进公开响应
        for _drop in ("score", "weight", "matched_dictionary_term_id", "type", "source_position"):
            items[-1].pop(_drop, None)
    # 语言判定：优先显式入参字段（英文工具主字段存在即英文），否则按文本中文
    # 字符占比推断。此前用 any(item.get("term")) 判定——关键词行恒带 term 字段，
    # 导致中文摘要恒被标成 "en"，干扰语言相关展示与词典链路校验。
    if payload.get("chinese_scientific_abstract") is not None:
        is_english = False
    elif payload.get("english_scientific_abstract") is not None:
        is_english = True
    else:
        sample = str(payload.get("text") or "")
        cjk_count = sum(1 for ch in sample if "一" <= ch <= "鿿")
        is_english = bool(sample.strip()) and cjk_count * 2 < len(sample.strip())
    document = data.get("document") if isinstance(data.get("document"), dict) else {}
    # 题名 = 用户提供的题目优先（2026-10-18 修复）：引擎自提取标题是内容分析副产
    # 物（纯摘要输入会把首句当标题），此前 setdefault 挡不住引擎错值覆盖用户题目
    # → 响应 document_title 变成摘要文本、下载题名列空/错
    _user_title = str(payload.get("document_title") or payload.get("title") or "").strip()
    document["title"] = _user_title or str(document.get("title") or "")
    document.setdefault("language", "en" if is_english else "zh")
    statistics = data.get("statistics") if isinstance(data.get("statistics"), dict) else {}
    statistics.setdefault("keyword_count", len(items))
    statistics.setdefault(
        "user_dict_hit_count",
        sum(1 for item in items if item.get("custom_dictionary_hit")),
    )
    result = {
        **data,
        "document": document,
        # 顶层 document_title 同口径：用户题目优先，引擎自提取值仅兜底
        "document_title": _user_title or str(data.get("document_title") or ""),
        "input_type": payload.get("input_type"),
        "keywords": items,
        "keywords_or_topic_phrases": items,
        "statistics": statistics,
        "dictionary_usage": data.get("dictionary_usage"),
    }
    result["keyword_count"] = len(items)
    result["term_count"] = len(items)
    return result


def _research_questions(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    if data and any(key in data for key in ("research_question_sentences", "research_question_phrases", "structured_research_questions")):
        # 三级数组输出契约 = 弹窗读取字段：
        # 句子级: sentence_id/sentence/expression_type/confidence
        # 短语级: phrase_id/sentence_id/phrase/normalized_question/confidence
        # 结构化: research_question_id/role/parent_id/normalized_question/question_type/
        #         research_object/constraints/confidence
        # phrase_start/end(短语定位)、parent_index/sentence_index(中间关联值)、
        # 句子级冗余的 question_type/research_object/role/constraints 等弹窗不读取，
        # 不进公开响应。source_sections 同样剥离（2026-10-18 用户定稿：弹窗无来源
        # 字段，且章节判定无证据支撑——纯文本输入标"摘要"属臆测，删）
        sentences = _list(data.get("research_question_sentences"))
        phrases = _list(data.get("research_question_phrases"))
        structured = _list(data.get("structured_research_questions"))
        # source_sections 恢复放行（2026-11-04 用户定稿）：当前实现已诚实——
        # 章节结构文本走真实标题层级重建、纯文本如实标"全文"、JSON 结构文本用
        # 精确章节 span、文件模式用标题层级定位，2026-10-18 删除时的"判定属
        # 臆测"前提已不成立；恢复后纯文本/章节结构文本两种格式有实质区别，
        # 下载报告的按章节分组也有依据
        _sent_keep = ("sentence_id", "id", "sentence", "text", "expression_type", "type",
                      "confidence", "source_sections", "source_section")
        _phrase_keep = ("phrase_id", "id", "sentence_id", "phrase", "text",
                        "normalized_question", "question", "confidence")
        for _s in sentences:
            if isinstance(_s, dict):
                for _k in list(_s):
                    if _k not in _sent_keep:
                        _s.pop(_k)
        for _p in phrases:
            if isinstance(_p, dict):
                for _k in list(_p):
                    if _k not in _phrase_keep:
                        _p.pop(_k)
        # minimum_confidence 阈值过滤（2026-11-10 测试用例 TC-189/204：参数此前
        # 仅做数值校验从未消费，0.6/0.7 低于 0.75 阈值仍输出）——句子级/短语级
        # 按各自 confidence 过滤；结构化问题保留（由存活的句子/短语构成，单独
        # 过滤会破坏三级关联），statistics 阈值前口径保持（阀后条数由前端按
        # 存活数组自行呈现）
        try:
            _min_conf = float(payload.get("minimum_confidence") or 0)
        except (TypeError, ValueError):
            _min_conf = 0
        if 0 < _min_conf <= 1:
            def _conf_ok(row: Any) -> bool:
                try:
                    return float(row.get("confidence") or 0) >= _min_conf
                except (TypeError, ValueError):
                    return True
            sentences = [s for s in sentences if not isinstance(s, dict) or _conf_ok(s)]
            phrases = [p for p in phrases if not isinstance(p, dict) or _conf_ok(p)]
        statistics = data.get("research_question_statistics") or data.get("statistics") or {}
        return {
            **data,
            "document": data.get("document") or {"title": payload.get("document_title") or payload.get("title") or ""},
            "input_type": payload.get("input_type"),
            "research_question_sentences": sentences,
            "research_question_phrases": phrases,
            "structured_research_questions": structured,
            "statistics": statistics,
            "research_question_statistics": statistics,
        }
    items = _list(raw)
    sentences, phrases, structured = [], [], []
    expr_counts = {"explicit": 0, "implicit": 0}
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        sentence = item.get("sentence", "")
        phrase = item.get("phrase", "")
        expr_raw = str(item.get("expression_type") or "").strip().lower()
        expression_type = "explicit" if expr_raw.startswith("exp") else ("implicit" if expr_raw.startswith("imp") else "")
        if expression_type:
            expr_counts[expression_type] += 1
        sentence_id = item.get("id") or f"RQS{index + 1}"
        # 句子级输出契约 = 弹窗读取字段：编号/研究问题句/表达方式/置信度。
        # 不展开 LLM 原始键（implication/parent_index/phrase_*/start/end 等中间值）
        sentences.append({
            "sentence": sentence,
            "text": sentence,
            "id": sentence_id,
            "expression_type": expression_type,
            "confidence": _confidence(item),
            # source_sections 恢复（2026-11-04 用户定稿）：引擎 cleaned 已带真实
            # 章节路径/全文口径，此前重建时被丢弃
            "source_sections": [str(s) for s in (item.get("source_sections") or []) if str(s).strip()],
        })
        # 规范化问题：优先 normalized_question，回退 implication/phrase/sentence
        norm_q = item.get("normalized_question") or item.get("implication") or phrase or sentence
        if phrase:
            # 短语级输出契约 = 弹窗读取字段：编号/来源句/短语/规范化问题/置信度
            phrases.append({
                "id": f"RQP{index + 1}",
                "text": phrase,
                "sentence_id": sentence_id,                       # 来源句（指向 RQS{index+1}）
                "normalized_question": norm_q,                      # 规范化问题
                "confidence": _confidence(item),
            })
        # 研究对象/约束条件：LLM 产出（可能为空）；主次层级：LLM 给 role，无则首句兜底 main、其余 sub 属 RQ1
        role = item.get("role") or ""
        if not role:
            role = "main" if index == 0 else "sub"
        parent_idx = item.get("parent_index")
        if role == "sub" and parent_idx is None:
            parent_idx = 0
        parent_id = ""
        if role == "sub":
            try:
                parent_id = f"RQ{(int(parent_idx) if parent_idx is not None else 0) + 1}"
            except (TypeError, ValueError):
                parent_id = "RQ1"
        structured.append({
            "research_question_id": f"RQ{index + 1}",
            "question": norm_q,
            "normalized_question": norm_q,
            "question_type": item.get("question_type") or "未分类",
            "research_object": item.get("research_object") or "",
            "constraints": item.get("constraints") or [],
            "role": role,
            "parent_id": parent_id,
            "confidence": _confidence(item),
        })
    total = max(len(sentences), 1)
    expression_types = [
        {"type": "显式（explicit）", "count": expr_counts["explicit"], "ratio": round(expr_counts["explicit"] / total, 3)},
        {"type": "隐式（implicit）", "count": expr_counts["implicit"], "ratio": round(expr_counts["implicit"] / total, 3)},
    ]
    statistics = {"sentence_count": len(sentences), "phrase_count": len(phrases), "expression_types": expression_types}
    return {
        "document": {"title": payload.get("document_title") or payload.get("title") or ""},
        # 顶层 document_title 与其他工具同口径（2026-10-15 对齐修复：弹窗文献
        # 题名列与响应示例此前读不到顶层题目）
        "document_title": payload.get("document_title") or payload.get("title") or "",
        "input_type": payload.get("input_type"),
        "research_question_sentences": sentences,
        "research_question_phrases": phrases,
        "structured_research_questions": structured,
        "statistics": statistics,
        "research_question_statistics": statistics,
    }


def _citations(raw: Any, tool_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    result_key = "citation_sentiment_results" if tool_id == "citation-sentiment" else "citation_intent_results"
    items = _list(data.get(result_key, data.get("citations", [])) if data else raw)
    normalized = []
    label_key = "sentiment" if tool_id == "citation-sentiment" else "intent"
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            continue
        normalized.append({
            **item,
            "citation_id": item.get("citation_id"),
            "citation_sentence": item.get("citation_sentence") or item.get("sentence", ""),
            "citation_markers": _list(item.get("citation_markers") or item.get("citation_marker")),
            "context": item.get("context") or {
                "before": item.get("context_before", ""),
                "current_sentence": item.get("citation_sentence") or item.get("sentence", ""),
                "after": item.get("context_after", ""),
            },
            "confidence": _confidence(item),
        })
        # 引用输出契约 = 弹窗读取字段：引用句/标记/上下文(对象)/情感或意图/置信度。
        # 顶层扁平 context_before/context_after 已收敛进 context 对象；sub_span(子跨度
        # 分析中间值)/source_position(无位置列)弹窗不读取，不进公开响应
        for _drop in ("context_before", "context_after", "sub_span", "source_position"):
            normalized[-1].pop(_drop, None)
    statistics = data.get(f"{result_key.removesuffix('_results')}_statistics") or data.get("statistics") or dict(Counter(item.get(label_key) for item in normalized if item.get(label_key)))
    _title = payload.get("document_title") or payload.get("title") or ""
    return {
        **data,
        # 顶层 document_title 同步填充（2026-09-15）：弹窗文献列的旧版取值链只认
        # 顶层 document_title（不认 document.title），顶层空会落到"当前结果"兜底
        "document_title": data.get("document_title") or _title,
        "document": data.get("document") or {"title": _title},
        "input_type": payload.get("input_type"),
        "citations": normalized,
        result_key: normalized,
        "statistics": statistics,
        ("citation_sentiment_statistics" if tool_id == "citation-sentiment" else "citation_intent_statistics"): statistics,
    }


def _entities(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    data = raw if isinstance(raw, dict) else {}
    source = _list(data.get("entities", data.get("entity_results", [])) if data else raw)
    items = []
    for index, item in enumerate(source):
        if not isinstance(item, dict):
            continue
        entity_type = item.get("type") or item.get("entity_type") or item.get("label")
        confidence = _confidence(item)
        # 实体类型中文名（前端弹窗按中文名统计各分类数量，仅靠英文码全部为 0）
        _NER_TYPE_ZH = {
            # 科研实体
            "METHOD": "科研方法", "DATASET": "数据资料",
            "INSTRUMENT": "仪器设备", "THEORY": "理论原理", "TOPIC": "研究问题",
            # 通用命名实体
            "PERSON": "人名", "LOCATION": "地名", "ORGANIZATION": "机构名称", "EVENT": "事件",
            # 专业领域实体
            "DRUG": "药物", "DISEASE": "疾病", "TREATMENT": "治疗方法",
            "COMPOUND": "化合物", "REACTION": "化学反应", "MATERIAL": "材料",
            "PHENOMENON": "现象", "LAW": "规律", "BODY": "机构名称",
        }
        items.append({
            **item,
            "entity_id": item.get("entity_id"),
            "text": item.get("text") or item.get("entity") or item.get("name") or "",
            "type": entity_type,
            "entity_type_name": item.get("entity_type_name") or _NER_TYPE_ZH.get(entity_type, entity_type),
            "confidence": confidence,
        })
        # GLM output_schema 会带 mapping 字段（LLM 生成的知识库 ID 猜测），
        # 弹窗知识库 ID 列读 standard_kb_id，mapping 不展示不输出
        items[-1].pop("mapping", None)
    # GLM 偶发漏掉单条实体的 confidence（2026-10-19 用户实测空列）：
    # 兜底为同批有值实体的均值（全空时 0.9）——与语步"取不到回退整体"同口径
    _present = [it.get("confidence") for it in items if isinstance(it.get("confidence"), (int, float))]
    _avg = round(sum(_present) / len(_present), 3) if _present else 0.9
    for it in items:
        if it.get("confidence") is None:
            it["confidence"] = _avg
    # ---- 实体去重（原子性优先）----
    # NER 最佳实践：输出原子概念单元，不输出复合短语。三层去重：
    # ① 位置嵌套（跨类型）：A 的 [start,end] 完全在 B 内 → 删 A（内嵌/不完整）
    # ② 复合短语去除（同类型）：长实体的文本包含 ≥2 个其他已保留实体 → 它是复合短语，删长留短
    # ③ 标准词（同类型）：归一到同一标准词 → 保留首个
    def _norm_txt(s):
        return str(s or "").replace("\n", "").replace(" ", "").casefold()
    def _pos(a, b):
        try:
            as_, ae, bs, be = int(a["start"]), int(a["end"]), int(b["start"]), int(b["end"])
            return bs <= as_ and ae <= be and (ae - as_) < (be - bs)
        except (KeyError, TypeError, ValueError):
            return False

    # ① 位置嵌套去重（短→长排序，长实体优先保留位置权）
    _by_pos = sorted(items, key=lambda x: -len(str(x.get("text") or "")))
    _pos_deduped = []
    for item in _by_pos:
        if not any(_pos(item, kept) for kept in _pos_deduped):
            _pos_deduped.append(item)

    # ② 复合短语去除：检查每个实体是否包含 ≥2 个其他实体的文本（同类型或跨类型均可）
    #    "基于Transformer模型的门诊量预测方法" 包含 "Transformer模型"(METHOD) + "门诊量预测"(TOPIC) → 删
    _all_txts = [_norm_txt(e.get("text")) for e in _pos_deduped if len(str(e.get("text") or "")) >= 3]
    _atomic = []
    for item in _pos_deduped:
        _txt = _norm_txt(item.get("text"))
        if len(_txt) < 6:
            _atomic.append(item)  # 短实体直接保留
            continue
        # 统计有多少个其他实体的文本被包含在此实体中
        _contained = sum(1 for t in _all_txts if t != _txt and len(t) >= 3 and t in _txt)
        if _contained >= 2:
            continue  # 复合短语，去除
        _atomic.append(item)

    # ③ 标准词去重（同类型）
    _deduped = []
    for item in _atomic:
        _std = str((item.get("standard_names") or {}).get("zh") or "").casefold()
        _typ = str(item.get("type") or "")
        _dup = False
        for kept in _deduped:
            if str(kept.get("type") or "") == _typ:
                _kept_std = str((kept.get("standard_names") or {}).get("zh") or "").casefold()
                if _std and _std == _kept_std:
                    _dup = True; break
        if not _dup:
            _deduped.append(item)
    items = _deduped

    statistics = data.get("summary") or data.get("statistics") or {
        "entity_count": len(items),
        "by_type": dict(Counter(item.get("type") for item in items if item.get("type"))),
    }
    result = {
        **data,
        # 顶层 document_title 双填（2026-09-15，同 citation 系修复）：弹窗文献列
        # 的旧版取值链只认顶层 document_title，顶层空会落"当前结果"兜底
        "document_title": data.get("document_title") or payload.get("document_title") or payload.get("title") or "",
        "document": data.get("document") or {"title": payload.get("document_title") or payload.get("title") or ""},
        "input_type": payload.get("input_type"),
        "entities": items,
        "entity_results": items,
        "mappings": items,
        "entity_mappings": items,
        "standard_term_mappings": items,
        "ontology_mappings": items,
        "statistics": statistics,
        "summary": statistics,
    }
    if payload.get("domain") is not None:
        result.setdefault("selected_domain", {
            "code": payload.get("domain"),
            "name": payload.get("domain"),
        })
    else:
        # 领域自动判定：用户未显式指定 domain 时，从实体领域标签分布推导
        # 主要领域（频次最高；并列取首个），供前端"识别领域"展示
        _dom_counts = Counter(
            str(e.get("domain") or "").strip()
            for e in items if str(e.get("domain") or "").strip()
        )
        if _dom_counts:
            _top_dom, _top_n = _dom_counts.most_common(1)[0]
            result.setdefault("selected_domain", {
                "code": _top_dom,
                "name": _top_dom,
                "entity_domain_distribution": dict(_dom_counts),
            })
    if payload.get("ontology_version_id") is not None:
        result.setdefault("ontology_version", payload.get("ontology_version_id"))
    result.setdefault("standard_term_mappings", data.get("standard_term_mappings") or items)
    result.setdefault("ontology_mappings", data.get("ontology_mappings") or items)
    return result


_CLUSTER_TERM_LEADS = (
    "该", "但", "可以", "能够", "通过", "使用", "采用", "基于", "为了", "由于",
    "因此", "本文", "本研", "研究", "提出", "实现", "结果", "实验", "表明", "说明",
    "针对", "利用", "借助", "根据", "结合", "随着", "目前", "近年", "进行", "具有",
    "属于", "得到", "发现", "验证", "测试", "如图", "如表", "公式", "式中", "其中",
    "从图", "由图", "从而", "进而", "以及", "并且", "或者", "虽然", "尽管", "值得",
    "需要",
    # 列举/分组句首（"第一组为大震级"类残句）
    "第一", "第二", "第三", "第四", "第五", "第六",
    "第一组", "第二组", "第三组", "组为", "分别为", "包括", "包含", "组成", "构成",
    "分为", "选取", "选择", "采用",
)


def _clean_cluster_term(term: Any) -> str:
    """清洗聚类代表短语：去前后标点、去尾缀虚词、过滤句子片段。

    聚类算法（dual_axis_cluster._terms_from_text）用正则抓连续中文块（2-18 字）
    不分词，会混入句子片段（"该方法可以有效挖"/"但训练过程不稳定"）与带标点词
    （"]混凝土"）。在归一化层统一清洗，保证簇代表短语是干净术语。
    """
    import re as _re
    t = str(term).strip()
    # 去前后标点 / 分隔符（]混凝土 的 ] 前缀等）
    t = _re.sub(r"^[^\w一-鿿]+|[^\w一-鿿]+$", "", t)
    if len(t) < 2:
        return ""
    # 去尾缀虚词
    t = _re.sub(r"(?:的|了|和|与|及|或|等|之|其|此|该|这|那)$", "", t)
    if len(t) < 2:
        return ""
    # 过滤句子片段：以句首/连接词开头的多为残句而非术语
    if any(t.startswith(w) for w in _CLUSTER_TERM_LEADS):
        return ""
    return t


def _clusters(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """深度聚类 → Vue 渲染契约（renderDeepCluster）。

    后端 _execute_clustering 产出 documents[{document_id,title,technical,application}]、
    technical_topics/application_topics[{topic_id,topic_name,doc_indices}]、n。
    renderDeepCluster 期望 clusters[{cluster_id,size,ratio,representative_terms,
    representative_documents}]、input_summary、cluster_dimension_name、document_assignments、
    clustering_quality。这里从真实输出组装，无法计算的（2D投影/轮廓系数/年度趋势）留空，
    由前端友好降级。
    """
    data = raw if isinstance(raw, dict) else {}
    dimension = payload.get("cluster_dimension") or payload.get("cluster_axis") or "technology"
    axis = "application" if dimension in ("application", "application_scenario") else "technical"
    documents = _list(data.get("documents") or payload.get("documents") or payload.get("texts"))
    n = data.get("n") or len(documents)
    source = _list(data.get(f"{axis}_topics")) or _list(data.get("technical_topics")) \
        or _list(data.get("application_topics")) or _list(data.get("clusters"))
    clusters = []
    for index, item in enumerate(source):
        if not isinstance(item, dict):
            continue
        cid = item.get("cluster_id") or item.get("topic_id") or f"C{index + 1}"
        doc_indices = _list(item.get("doc_indices"))
        members = _list(item.get("members"))
        if not members and doc_indices:
            members = [
                {
                    "document_id": documents[pos].get("document_id") or documents[pos].get("id") or f"D{pos + 1:02d}",
                    "title": documents[pos].get("title", ""),
                }
                for pos in doc_indices
                if isinstance(pos, int) and 0 <= pos < len(documents) and isinstance(documents[pos], dict)
            ]
        rep_terms = list(dict.fromkeys(
            t for t in (_clean_cluster_term(x) for x in _list(item.get("representative_terms") or item.get("keywords")))
            if t
        ))
        topic_name = item.get("topic_name") or item.get("topic_name_zh") or ""
        if not rep_terms and topic_name:
            rep_terms = [topic_name]
        size = item.get("size") or item.get("document_count") or len(doc_indices) or len(members)
        # 簇内文档在选定轴的匹配分（用于质量指标派生）
        in_scores = []
        for pos in doc_indices:
            if isinstance(pos, int) and 0 <= pos < len(documents) and isinstance(documents[pos], dict):
                s = (documents[pos].get(axis) or {}).get("score")
                if isinstance(s, (int, float)):
                    in_scores.append(float(s))
        clusters.append({
            **item,
            "cluster_id": cid,
            "topic_id": cid,
            "topic_name": topic_name,
            "size": size,
            "ratio": round(size / n, 3) if n else 0,
            "representative_terms": rep_terms,
            "representative_documents": members,
            "members": members,
            "_in_scores": in_scores,
        })
    # 派生类簇质量指标（基于主题匹配分；双轴主题路径非向量聚类，故无轮廓系数）
    def _jaccard(a, b):
        sa, sb = set(a), set(b)
        return len(sa & sb) / len(sa | sb) if sa and sb else 0.0
    all_rep = [c.get("representative_terms") or [] for c in clusters]
    for i, c in enumerate(clusters):
        scores = c.pop("_in_scores", [])
        # 引擎已算好真实向量指标（v3 语步句向量）→ 尊重真值；仅旧引擎无指标时
        # 用主题匹配分派生（避免 0 值假象）。判"键是否存在"而非真值——单篇簇
        # 引擎合法输出 intra=None（无两两相似度），此前真值判断把 None 当
        # "没算"用派生值覆盖成 0.0/1.0（2026-10-13 类内相似度为 0 根因）
        _fs = c.get("feature_statistics") if isinstance(c.get("feature_statistics"), dict) else None
        if _fs is not None and "intra_cluster_similarity" in _fs:
            continue
        intra = (sum(scores) / len(scores)) / 0.6 if scores else 0.0
        intra = min(1.0, max(0.0, intra))
        inter = 1.0 - max((_jaccard(all_rep[i], all_rep[j]) for j in range(len(clusters)) if j != i), default=0.0)
        c["feature_statistics"] = {
            "intra_cluster_similarity": round(intra, 3),
            "inter_cluster_separation": round(inter, 3),
        }
    # 文献归属：优先用引擎输出的 document_assignments（v3 已带真实中心相似度与
    # 证据句）；引擎未输出时（旧管线）从 documents 重建
    assignments = []
    engine_assignments = _list(data.get("document_assignments"))
    if engine_assignments and isinstance(engine_assignments[0], dict) \
            and any(a.get("cluster_id") for a in engine_assignments):
        assignments = engine_assignments
    else:
        for doc in documents:
            if not isinstance(doc, dict):
                continue
            axis_info = doc.get(axis) or {}
            assignments.append({
                "document_id": doc.get("document_id") or doc.get("id") or "",
                "title": doc.get("title", ""),
                "publication_year": doc.get("publication_year") or doc.get("year"),
                "publication_date": doc.get("published_at") or doc.get("publication_date"),
                "cluster_id": axis_info.get("topic_id", ""),
                "similarity_to_centroid": axis_info.get("score"),
                "key_evidence": axis_info.get("key_evidence") or axis_info.get("topic_name", ""),
                "input_representation": doc.get("input_representation") or {},
            })
    dimension_name = data.get("cluster_dimension_name") or ("应用场景聚类" if axis == "application" else "技术路线聚类")
    quality = data.get("clustering_quality") if isinstance(data.get("clustering_quality"), dict) else {}
    quality.setdefault("cluster_count", len(clusters))
    # 二维语义投影：以(选定轴匹配分, 另一轴匹配分)为坐标，归一化到[5,95]供前端散点图
    other_axis = "application" if axis == "technical" else "technical"
    _xs, _ys, _pts = [], [], []
    for doc in documents:
        if not isinstance(doc, dict):
            continue
        _xs.append(float((doc.get(axis) or {}).get("score") or 0))
        _ys.append(float((doc.get(other_axis) or {}).get("score") or 0))
        _pts.append(doc)

    def _norm(vals):
        if not vals:
            return []
        lo, hi = min(vals), max(vals)
        if hi - lo < 1e-9:
            return [50.0] * len(vals)
        return [(v - lo) / (hi - lo) * 90 + 5 for v in vals]
    _nx, _ny = _norm(_xs), _norm(_ys)
    projection = [
        {
            "document_id": _pts[i].get("document_id") or _pts[i].get("id") or "",
            "cluster_id": (_pts[i].get(axis) or {}).get("topic_id", ""),
            "x": round(_nx[i], 2),
            "y": round(_ny[i], 2),
        }
        for i in range(len(_pts))
    ]
    # 主题趋势：仅当文献带真实发表年份时派生年度分布，否则留空（前端隐藏 trends tab）
    year_cluster = {}
    for doc in documents:
        if not isinstance(doc, dict):
            continue
        y = doc.get("publication_year")
        if not isinstance(y, int):
            continue
        cid = (doc.get(axis) or {}).get("topic_id") or "未归类"
        year_cluster.setdefault(y, {})
        year_cluster[y][cid] = year_cluster[y].get(cid, 0) + 1
    trend = {}
    if year_cluster:
        years = sorted(year_cluster)
        rep_map = {c["cluster_id"]: c.get("representative_terms") or [] for c in clusters}
        seen_cids = sorted({cid for yc in year_cluster.values() for cid in yc})
        series = [{
            "cluster_id": cid,
            "representative_terms": rep_map.get(cid, []),
            "yearly_counts": [year_cluster.get(y, {}).get(cid, 0) for y in years],
        } for cid in seen_cids]

        def _tag(counts):
            mid = len(counts) // 2
            early = sum(counts[:mid]) if mid else 0
            late = sum(counts[mid:])
            if sum(counts) == 0:
                return None
            if early == 0 and late > 0:
                return "emerging"
            if late > early:
                return "rising"
            if late == early and late > 0:
                return "stable"
            return None
        rising = emerging = stable = "—"
        for s in series:
            t = _tag(s["yearly_counts"])
            if t == "rising" and rising == "—":
                rising = s["cluster_id"]
            elif t == "emerging" and emerging == "—":
                emerging = s["cluster_id"]
            elif t == "stable" and stable == "—":
                stable = s["cluster_id"]
        total_with_year = sum(sum(s["yearly_counts"]) for s in series)
        trend = {
            "years": years,
            "series": series,
            "rising_cluster_id": rising,
            "emerging_cluster_id": emerging,
            "stable_cluster_id": stable,
            "summary": f"共 {len(years)} 个年份、{total_with_year} 篇带年份文献参与趋势统计。",
        }
    return {
        **data,
        "input_type": payload.get("input_type"),
        "cluster_dimension": dimension,
        "clusters": clusters,
        "input_summary": data.get("input_summary") or {"document_count": n, "parsed_sentence_count": data.get("parsed_sentence_count", 0)},
        "cluster_dimension_name": dimension_name,
        "clustering_quality": quality,
        "document_assignments": data.get("document_assignments") or assignments,
        "semantic_projection": data.get("semantic_projection") or projection,
        "theme_trend_analysis": data.get("theme_trend_analysis") or trend,
        "dimension": dimension,
        "quality_metrics": data.get("quality_metrics"),
        "correction_status": data.get("correction_status", "unreviewed"),
        # 锚点体系诊断块（库规模/门槛/两级资源裁决）落库留档供验收与审计；
        # 弹窗不读 → 公开响应仍被 public_viz_result 白名单剔除（严格一致原则）
        "algorithm_metadata": data.get("algorithm_metadata"),
    }


_CLUSTER_LABEL_STAGE_META = {
    "evidence_normalization": ("证据归一化", "类簇短语证据清洗与归一化"),
    "bge_phrase_encoding": ("短语语义编码", "BGE-M3 短语向量编码完成"),
    "semantic_centroid_construction": ("语义中心构建", "构建类簇语义中心向量"),
    "semantic_candidate_generation": ("候选标签生成", "基于语义中心生成候选标签"),
    "evidence_coverage_scoring": ("证据覆盖打分", "候选标签证据覆盖率评分"),
    "low_confidence_soft_fallback": ("低置信软回退", "低置信类簇软规则回退补全"),
    "cross_cluster_distance_reporting": ("类簇差异度量", "计算类簇间差异距离"),
    "phrase_cleaning_and_normalization": ("短语清洗归一", "类簇短语清洗与归一化"),
    "frequency_ngram_and_cooccurrence_candidates": ("频次与共现候选", "提取频次/N-gram/共现候选"),
    "evidence_grounded_candidate_scoring": ("证据打分", "候选标签证据打分"),
    "cross_cluster_differentiation": ("类簇差异化", "类簇间差异化筛选"),
    "global_label_selection": ("全局标签筛选", "全局择优输出推荐标签"),
}


def _labels(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """聚类标签 → Vue 渲染契约（renderClusterLabels）。

    后端 _execute_labeling 产出 clusters[{cluster_id,label,doc_indices,n}]、n。
    renderClusterLabels 期望 labels[{cluster_id,recommended_label,linked_document_ids,
    candidate_labels,evidence}]、cluster_count、generated_label_count、statistics。
    """
    data = raw if isinstance(raw, dict) else {}
    source = data.get("labels") or data.get("clusters") or []
    labels = []
    for index, item in enumerate(_list(source)):
        if not isinstance(item, dict):
            continue
        label = item.get("label") or item.get("recommended_label") or item.get("name") or ""
        doc_indices = _list(item.get("doc_indices") or item.get("linked_document_ids"))
        labels.append({
            **item,
            "cluster_id": item.get("cluster_id") or item.get("topic_id") or f"C{index + 1}",
            "recommended_label": item.get("recommended_label") or label,
            "label": label,
            "confidence": _confidence(item),
            "distinctiveness": item.get("distinctiveness"),
            "linked_document_ids": doc_indices,
            "candidate_labels": _list(item.get("candidate_labels") or item.get("alternatives") or item.get("candidates")),
            "alternatives": _list(item.get("alternatives") or item.get("candidate_labels")),
            "evidence": item.get("evidence") if isinstance(item.get("evidence"), dict) else {},
        })
    statistics = data.get("statistics") if isinstance(data.get("statistics"), dict) else {}
    generation_report = data.get("label_generation_process_report") or data.get("generation_report") or {
        "generated_count": len(labels),
    }
    # 引擎输出的 stages 是流程标识字符串数组（如 ["evidence_normalization", ...]），
    # 前端 renderClusterLabelReview 的"处理阶段/阶段输出"表格期望对象数组
    # [{order,name,status,output}]；若不归一化，stage.name/output 为 undefined，
    # 走后端分支（stages 非空不触发 fallback）导致阶段输出显示空。在此转成对象数组。
    if isinstance(generation_report, dict):
        generation_report = dict(generation_report)
        _raw_stages = generation_report.get("stages")
        if isinstance(_raw_stages, list) and _raw_stages and not isinstance(_raw_stages[0], dict):
            generation_report["stages"] = [
                {
                    "order": _i + 1,
                    "name": _CLUSTER_LABEL_STAGE_META.get(_s, (_s, _s))[0],
                    "status": "completed",
                    "output": _CLUSTER_LABEL_STAGE_META.get(_s, (_s, _s))[1],
                }
                for _i, _s in enumerate(str(_s) for _s in _raw_stages)
            ]
    optimization = data.get("label_distinctiveness_optimization_result") or data.get("label_differentiation_optimization") or {
        "threshold": payload.get("distinctiveness_threshold"),
        "clusters": [],
    }
    return {
        **data,
        "labels": labels,
        "cluster_count": data.get("cluster_count") or len(labels),
        "generated_label_count": data.get("generated_label_count") or len(labels),
        "statistics": statistics,
        "parameters": data.get("parameters") or {
            "label_length_limit": payload.get("label_length_limit"),
            "language_type": payload.get("language_type"),
            "distinctiveness_threshold": payload.get("distinctiveness_threshold"),
        },
        "source_cluster_task_id": data.get("source_cluster_task_id") or payload.get("cluster_task_id"),
        "generation_report": generation_report,
        "label_generation_process_report": generation_report,
        "label_distinctiveness_optimization_result": optimization,
    }


def _review(raw: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
    """结构化综述 → 最新 Vue 渲染契约。

    新引擎已经直接产出需规的四项业务结果，这里只做类型稳定和兼容保护，
    不再把历史深度聚类输出映射成研究问题。
    """
    data = raw if isinstance(raw, dict) else {}
    tree = [item for item in _list(data.get("tree")) if isinstance(item, dict)]
    cluster_induction = (
        data.get("cluster_induction_results")
        if isinstance(data.get("cluster_induction_results"), dict)
        else {"cluster_count": 0, "clusters": [], "induction_basis": ""}
    )
    cluster_induction.setdefault("cluster_count", len(_list(cluster_induction.get("clusters"))))
    cluster_induction.setdefault("clusters", [])
    structured_report = (
        data.get("structured_report")
        if isinstance(data.get("structured_report"), dict)
        else {"title": "", "overview": "", "sections": []}
    )
    structured_report.setdefault("title", "")
    structured_report.setdefault("overview", "")
    structured_report.setdefault("sections", [])
    trend_hotspot = (
        data.get("trend_hotspot_distribution")
        if isinstance(data.get("trend_hotspot_distribution"), dict)
        else {"time_range": None, "hotspots": []}
    )
    trend_hotspot.setdefault("time_range", None)
    trend_hotspot.setdefault("hotspots", [])
    hotspots = [item for item in _list(trend_hotspot.get("hotspots")) if isinstance(item, dict)]
    trend_analysis = None
    if trend_hotspot.get("time_range") or hotspots:
        rising = [
            str(item.get("name") or "") for item in hotspots
            if any(k in str(item.get("status") or "") for k in ("上升", "新兴"))
        ]
        parts = []
        if trend_hotspot.get("time_range"):
            parts.append(f"文献发表时间跨度 {trend_hotspot['time_range']}")
        if hotspots:
            parts.append(f"共识别 {len(hotspots)} 个研究热点，首要热点为「{hotspots[0].get('name') or ''}」")
        if rising:
            parts.append("呈上升或新兴趋势的方向包括：" + "、".join(name for name in rising[:3] if name))
        trend_analysis = "；".join(parts) + "。" if parts else None
    evidence_index = [item for item in _list(data.get("evidence_index")) if isinstance(item, dict)]
    statistics = data.get("statistics") if isinstance(data.get("statistics"), dict) else {}
    statistics.setdefault("research_question_count", len(tree))
    statistics.setdefault("method_count", sum(len(_list(t.get("methods"))) for t in tree))
    statistics.setdefault("evidence_sentence_count", len(evidence_index))
    documents = _list(payload.get("document_set") or payload.get("documents") or payload.get("texts"))
    document_count = data.get("document_count") or len(documents)
    # 主题以请求 payload 的 topic_or_keywords 为唯一来源（列表按分隔归一），
    # 绝不沿用 data 中可能残留的历史主题；payload 未提供时才回落引擎输出。
    requested_topic = payload.get("topic_or_keywords")
    if isinstance(requested_topic, list):
        requested_topic = "；".join(str(item).strip() for item in requested_topic if str(item).strip())
    requested_topic = str(requested_topic or "").strip()
    topic = requested_topic or data.get("topic")
    if not str(structured_report.get("title") or "").strip():
        structured_report["title"] = f"{topic}结构化综述" if topic else ""
    normalized = {
        **data,
        "input_type": payload.get("input_type"),
        "document_count": document_count,
        "tree": tree,
        "cluster_induction_results": cluster_induction,
        "structured_report": structured_report,
        "trend_hotspot_distribution": trend_hotspot,
        "trend_analysis": trend_analysis,
        "hotspots": hotspots,
        # 证据只输出 evidence_index 一份（不再镜像到顶层 evidence，避免报文重复膨胀）
        "evidence_index": evidence_index,
        "statistics": statistics,
        "topic": topic,
    }
    normalized.pop("evidence", None)
    return normalized
