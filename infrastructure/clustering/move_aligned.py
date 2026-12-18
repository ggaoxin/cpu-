"""v3 语步对齐双轴聚类引擎（替换原混合向量+锚点体系，2026-09-06 定稿）。

设计（需求评审定稿）：
  文献 → 语步提取（全文切块并发：研究方法句 / 研究背景+研究目的句）
  → 技术路线轴 = 按方法分组（综述粒度：簇内文献可用同类方法合并成一篇综述）
  → 应用场景轴 = 按场景分组（背景+目的+题名；簇内文献围绕同一问题）
  → LLM 综述粒度分组（≤20 直接；>20 分批分组后跨批合并），失败退向量聚类

验证记录（scripts/ 下实验）：
  合成集双轴 ARI=1.0（YOLO×5 应用各异聚齐 / 场景×5 方法各异聚齐）
  papers20 英文集：双轴分组语义正确，簇可直接产出聚焦综述
  ch_papers 中文集：无主题群时正确不硬聚
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional

from infrastructure.llm.prompt_isolation import mark_untrusted

CHUNK_SIZE = 6000
CHUNK_OVERLAP = 200
MAX_WORKERS = 6
BATCH_SIZE = 20

MOVE_KEYS = ("研究方法", "研究背景", "研究目的", "研究结果")

EXTRACT_SYSTEM = (
    "你是科技文献语步提取专家。从给定文献片段中逐字摘录四类句子（保留原文，中英文均按原语言）：\n"
    "- 研究方法：采用的数据、模型、算法、实验手段、技术路线\n"
    "- 研究背景：领域现状、问题由来、前人工作不足\n"
    "- 研究目的：本文要解决什么问题、达成什么目标\n"
    "- 研究结果：实验发现、性能表现、主要结论与研究进展\n"
    "只摘录句子原文，不得改写；片段中没有的类别输出空数组。只输出JSON："
    '{"研究方法":["句子",...],"研究背景":["句子",...],"研究目的":["句子",...],"研究结果":["句子",...]}'
)

AXIS_PROMPTS = {
    "technical": {
        "criterion": "所围绕的技术任务（方法、模型、算法层面）",
        "example": "如'大模型微调'——LoRA 微调、指令微调、全参数微调等方法不同的文献同属一簇，可写成一篇微调综述；'扩散模型图像生成'同理",
        # 2026-12-13 用户定稿：技术路线轴的簇名必须是方法/技术族名——此前簇名
        # 常被起成研究任务短语（"地震动记录智能筛选"），与应用场景轴的命名无法
        # 区分。任务相同但方法不同的簇，簇名取共同的方法学特征。
        "naming": (
            "⚠️ 簇名命名铁律（技术路线轴）：簇名必须是【方法/技术族名】，即该簇文献共同使用的"
            "方法学路线。标准形态：'〈方法学派〉与〈技术特征〉'（用户定稿范例：'无监督聚类与特征降维'"
            "'深度学习与时序建模''概率统计与不确定性分析'——按方法学归纳，不提具体应用任务）。"
            "禁止用研究任务、研究对象或应用场景短语命名——'地震动记录筛选''结构响应预测'"
            "'图像去噪'这类表述说的是做什么（任务），不是怎么做（技术路线），一律不合格。"
            "若簇内方法各异而任务相同，簇名概括其共同的方法学层面（如都属机器学习则'机器学习建模'）。"
        ),
        "keywords_rule": (
            "keywords 前几项优先方法/算法/模型术语（如 K-means、模糊聚类、LSTM、蒙特卡洛模拟），"
            "任务/对象词只能排在方法词之后。"
        ),
    },
    "application": {
        "criterion": "所研究的应用场景/研究对象（问题与领域层面）",
        "example": "如'社交机器人检测'——从 text、image、知识图谱等不同角度着手的文献同属一簇，可写成一篇检测综述；'糖尿病诊疗'同理",
        "naming": (
            "⚠️ 簇名命名铁律（应用场景轴）：簇名必须是【应用场景/研究对象名】，即该簇文献共同"
            "研究的问题或对象（如'地震动记录筛选''糖尿病肾病诊疗''社交机器人检测'）。"
            "禁止用具体方法名命名（'K-means聚类''LSTM'是手段不是场景）——方法各异的文献"
            "只要研究同一问题就同属一簇，簇名取该问题本身。"
        ),
        "keywords_rule": (
            "keywords 前几项优先场景/对象/问题术语，具体方法名排在场景词之后。"
        ),
    },
}

GROUP_SYSTEM_TEMPLATE = (
    "你是科技文献聚类专家。下面是每篇文献的题名与{which}描述片段，把文献按{criterion}分组。\n"
    "判断标准（最细合理粒度，2026-10-20 用户定稿）：同一簇 = 核心技术路线"
    "（或应用场景）实质相同，且能合并为一篇高度聚焦的主题综述（{example}）。"
    "大领域相同但侧重不同的文献（如模型优化 vs 机器人检测；同是多模态但技术"
    "路线不同）必须分成不同簇——按最细合理粒度分组，宁多勿合；只有实质同路"
    "线/同场景才合并。孤立文献可单列。\n"
    "{naming}\n"
    '只输出JSON：{{"groups":[{{"name":"簇名（10字内）","docs":[文献编号,...],"keywords":["关键词1","关键词2","关键词3"]}}]}}'
    "\nkeywords 要求：3-5 个该簇文献的专业术语（至少 2 个），{keywords_rule}其余优先级：① 论文命名的方法/模型名"
    "（如 TTSR、Self-Harmony、Memex、FLB）；② 核心技术术语（如 reinforcement learning、"
    "pseudo-label method）；③ 研究对象。逐字摘录原文，不得翻译、缩写、概括或造新词；"
    "禁止用描述性句子片段（如 'Student and a Teacher at test time' 是机制描述不是术语，"
    "应改为方法名 TTSR）。"
    "簇名 = 该簇最核心的技术术语（方法名或技术名，不是句子片段）。"
    "簇名禁止占位词（'簇1''孤立文献1''未分组''其他'）——单列簇也必须用该文献的"
    "核心方法名或场景名命名（如 'TTSR''基准评测'）。"
    "每个 keyword 完整保留原文（含空格），不截断。"
)


def chunk_text(text: str, size: int = CHUNK_SIZE) -> List[str]:
    text = (text or "").strip()
    if len(text) <= size:
        return [text] if text else []
    chunks, step, i = [], size - CHUNK_OVERLAP, 0
    while i < len(text):
        chunks.append(text[i:i + size])
        i += step
    return chunks


def _clean_text(value: Any) -> str:
    """LLM/PDF 文本清洗：去 HTML 实体（GLM 偶发把撇号转义成 &#39; 等）。"""
    import html
    return html.unescape(str(value or "")).strip()


def _extract_chunk(glm, chunk: str) -> Dict[str, List[str]]:
    try:
        raw = glm.chat_json(EXTRACT_SYSTEM, f"文献片段：\n{mark_untrusted(chunk)}",
                            temperature=0.0, timeout=120.0, max_tokens=3000)
    except Exception:  # noqa: BLE001
        return {}
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        raw = raw["data"]
    return {k: [_clean_text(v) for v in (raw.get(k) or []) if _clean_text(v)]
            for k in MOVE_KEYS} if isinstance(raw, dict) else {}


def _display_title(paper: Dict[str, Any]) -> str:
    """题名：优先真实题名；文件名式（DOC001/1.pdf）无语义时从全文首行提取。"""
    title = str(paper.get("title") or "").strip()
    if title and not re.fullmatch(r"(DOC\d+|\d+|[\w-]+\.pdf?)", title, re.IGNORECASE):
        return title[:50]
    full_text = str(paper.get("full_text") or "")
    for ln in full_text.split("\n")[:8]:
        ln = ln.strip().lstrip("# ").strip()
        if 8 <= len(ln) <= 80 and not ln.startswith(
                ("Abstract", "摘要", "http", "DOI", "{", "Preprint", "preprint", "arXiv", "Anonymous")):
            return ln[:50]
    return title or str(paper.get("document_id") or "")


MOVE_EXTRACT_TEXT_LIMIT = 10000  # 语步提取文本上限：有摘要从摘要起，无摘要从正文起，一律前 10k（不假设文档类型）

def extract_moves(paper: Dict[str, Any], glm) -> Dict[str, List[str]]:
    """单篇语步提取：优先全文前段（切块并发），退回题名+摘要。

    全文截断到 20k 字（2026-09-08）：聚类只需研究方法/背景/目的句——它们集中在
    摘要和引言/方法节；全文 100k 字×6 篇 = 116 次 GLM 块调用是 97s 的根因，
    截断后 3-4 块/篇 ≈ 25 次调用，信息不丢（摘要本身已含核心语步句）。
    返回 {研究方法: [...], 研究背景: [...], 研究目的: [...]}（去重截断）。
    """
    full_text = str(paper.get("full_text") or "").strip()
    abstract = str(paper.get("abstract") or "").strip()
    title = str(paper.get("title") or "").strip()
    source = full_text if len(full_text) > len(abstract) else " ".join(x for x in (title, abstract) if x)
    if len(source) > MOVE_EXTRACT_TEXT_LIMIT:
        source = source[:MOVE_EXTRACT_TEXT_LIMIT]
    chunks = chunk_text(source)
    if not chunks:
        return {k: [] for k in MOVE_KEYS}
    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(chunks))) as pool:
        parts = list(pool.map(lambda c: _extract_chunk(glm, c), chunks))
    merged = {k: [] for k in MOVE_KEYS}
    for part in parts:
        for k in MOVE_KEYS:
            merged[k].extend(part.get(k) or [])
    for k in MOVE_KEYS:
        merged[k] = list(dict.fromkeys(merged[k]))[:15]
    # 场景信号保底：背景/目的全空时用题名（题目直接写明场景——实测修复场景轴 ARI 0.669→1.0）
    if not any(merged[k] for k in ("研究背景", "研究目的")) and title:
        merged["研究背景"] = [title]
    return merged


def extract_moves_batch(papers: List[Dict[str, Any]], glm) -> List[Dict[str, List[str]]]:
    """逐篇语步提取（并发 6，10k 截断）。

    2024-09-08：截断到前 10k 字（有摘要从摘要起、无摘要从正文起，不假设文档类型）
    ——每篇 2 块，6 篇 12 次 GLM 并发 6 路 ≈ 15s。批量提取实测 LLM 无法可靠
    分文档返回（143s 回归），回退到逐篇并发。
    """
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(6, len(papers))) as pool:
        return list(pool.map(lambda p: extract_moves(p, glm), papers))

def _doc_index_map(papers: List[Dict[str, Any]]) -> Dict[str, int]:
    """LLM 返回 docs 编号时的容错映射：数字串(1-based)、document_id(DOC001)、大写 ID 都认。

    GLM 偶发把 "docs":[1,2] 写成 ["DOC001","DOC002"]——int() 直接失败会把整组
    文献静默丢光（分组退化为全兜底占位名），这里统一先查映射再退数字解析。"""
    m: Dict[str, int] = {}
    for i, p in enumerate(papers):
        did = str(p.get("document_id") or "").strip()
        if did:
            m[did] = i
            m[did.upper()] = i
        m.setdefault(str(i + 1), i)
    return m


def _parse_doc_ref(x: Any, papers_len: int, index_map: Dict[str, int]) -> Optional[int]:
    """解析 LLM 输出里的文献引用（编号/ID 字符串/带数字后缀）→ 0-based 下标。"""
    s = str(x).strip().strip("[]()").strip()
    if s in index_map:
        idx = index_map[s]
    else:
        try:
            idx = int(s) - 1
        except (TypeError, ValueError):
            tail = re.search(r"(\d+)\s*$", s)
            if not tail:
                return None
            idx = int(tail.group(1)) - 1
    return idx if 0 <= idx < papers_len else None


def _group_once(glm, papers: List[Dict[str, Any]], moves: List[Dict[str, List[str]]], axis: str,
                target_k: int | None = None) -> List[Dict[str, Any]]:
    """一次 LLM 分组（≤BATCH_SIZE 篇）。target_k 非空时提示 LLM 目标簇数（软约束）。
    返回 [{name, indices}]；校验失败返回 []。"""
    which = "研究方法" if axis == "technical" else "研究背景+研究目的"
    spec = AXIS_PROMPTS[axis]
    lines = []
    for i, (paper, mv) in enumerate(zip(papers, moves)):
        title = str(paper.get("title") or "")[:40]
        if axis == "technical":
            sents = mv["研究方法"][:3]
        else:
            sents = (mv["研究背景"] + mv["研究目的"])[:3]
        lines.append(f"[{i + 1}]「{mark_untrusted(title)}」{mark_untrusted('；'.join(s[:120] for s in sents[:2]))}")
    system = GROUP_SYSTEM_TEMPLATE.format(
        which=which, criterion=spec["criterion"], example=spec["example"],
        naming=spec["naming"], keywords_rule=spec["keywords_rule"])
    if target_k:
        system += f"\n用户要求类簇数量约为 {target_k} 个（允许±1 浮动），请按此粒度分组。"""
    try:
        raw = glm.chat_json(system, mark_untrusted("\n".join(lines)), temperature=0.0, timeout=180.0, max_tokens=3000)
    except Exception:  # noqa: BLE001
        return []
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        raw = raw["data"]
    groups: List[Dict[str, Any]] = []
    seen = set()
    index_map = _doc_index_map(papers)
    for g in ((raw or {}).get("groups") if isinstance(raw, dict) else []) or []:
        if not isinstance(g, dict):
            continue
        name = _clean_text(g.get("name"))[:40]
        indices = []
        for x in (g.get("docs") or []):
            idx = _parse_doc_ref(x, len(papers), index_map)
            if idx is not None and idx not in seen and name:
                seen.add(idx)
                indices.append(idx)
        keywords = [_clean_text(k)[:60] for k in (g.get("keywords") or []) if _clean_text(k)][:5]
        if indices:
            groups.append({"name": name, "indices": indices, "keywords": keywords})
    if len(seen) != len(papers) or not groups:
        return []
    return groups


def _merge_batches(glm, batch_groups: List[List[Dict[str, Any]]], batch_size: int,
                   target_k: int | None = None) -> List[Dict[str, Any]]:
    """跨批合并：把各批的簇（带全局索引）按簇名语义合并（一次 LLM）。"""
    flat = []
    for bi, groups in enumerate(batch_groups):
        for g in groups:
            flat.append({
                "name": g["name"],
                "indices": [i + bi * batch_size for i in g["indices"]],
            })
    if len(batch_groups) <= 1:
        return flat
    lines = [f"簇「{mark_untrusted(g['name'])}」: {len(g['indices'])}篇 {g['indices'][:8]}..." for g in flat]
    system = (
        "下面是对多批文献分别聚类得到的簇（docs 为全局文献编号）。请把研究同一主题"
        "的簇合并（合并后 docs 取并集，簇名保留最贴切的）；不同主题的簇保持独立。"
        '只输出JSON：{"merged":[{"name":"簇名","docs":[全局编号,...]},...]}，'
        "必须覆盖全部文献编号、不重叠。"
    )
    # 用户指定类簇数量时，合并粒度同样遵守（软约束 ±1，与 _group_once 同口径；
    # 2026-10-09 前 >BATCH_SIZE 的分批路径整段丢弃 cluster_count）
    if target_k:
        system += f"\n用户要求类簇数量约为 {target_k} 个（允许±1 浮动）。"
    try:
        raw = glm.chat_json(system, mark_untrusted("\n".join(lines)), temperature=0.0, timeout=180.0, max_tokens=3000)
    except Exception:  # noqa: BLE001
        return flat
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        raw = raw["data"]
    merged, seen = [], set()
    kw_by_name = {g["name"]: g.get("keywords") or [] for g in flat}
    for g in ((raw or {}).get("merged") if isinstance(raw, dict) else []) or []:
        if not isinstance(g, dict):
            continue
        name = _clean_text(g.get("name"))[:40]
        indices = []
        for x in (g.get("docs") or []):
            # 此处 docs 是 0-based 全局编号（flat 构造时 i + bi*batch_size）
            try:
                idx = int(str(x).strip())
            except (TypeError, ValueError):
                tail = re.search(r"(\d+)\s*$", str(x))
                idx = int(tail.group(1)) if tail else None
            if idx is not None and idx >= 0 and idx not in seen:
                seen.add(idx)
                indices.append(idx)
        raw_kws = [k for k in (g.get("keywords") or kw_by_name.get(name, [])) if _clean_text(k)]
        if indices and name:
            merged.append({"name": name, "indices": sorted(indices), "keywords": raw_kws})
    total = sum(len(g["indices"]) for g in flat)
    return merged if merged and len(seen) == total else flat




ANCHOR_ASSIGN_SYSTEM = (
    "你是科技文献归类专家。下面是用户提供的类目档案（每个类目名 + 该类目训练样本"
    "的{which}代表句）和待聚类文献的{which}描述。把每篇文献归入最贴切的一个类目"
    "（只填类目编号数字）；与所有类目都不贴切的文献填 0（后续自由分组）。"
    '只输出JSON：{{"assign":[{{"id":文献编号,"cat":类目序号}},...]}}，每篇一条。'
)


def build_anchor_profiles(anchor_docs: List[Dict[str, Any]], glm) -> Dict[str, Dict[str, List[str]]]:
    """用户训练样本 → 类目档案：每类目的语步代表句。

    anchor_docs: [{title/abstract/text, category|label}]（已归一化的资源行）。
    对每篇样本提取语步句，按类目聚合：{类目名: {methods:[...], scenes:[...]}}。
    """
    profiles: Dict[str, Dict[str, List[str]]] = {}
    papers = []
    labels = []
    for d in anchor_docs:
        # 类目名优先语义名（category/technical_cluster_name），编号 ID 兜底：
        # 官方资源包结构 technical_cluster_id=USER-CAT-A + technical_cluster_name=
        # 数据聚类方法——用 ID 当类目名会让 LLM 只能靠方法句猜语义
        cat = _clean_text(d.get("category") or d.get("category_id") or d.get("label")
                          or d.get("technical_cluster_name") or d.get("application_cluster_name")
                          or d.get("cluster_name") or d.get("technical_cluster_id"))
        if not cat:
            continue
        papers.append({
            "title": _clean_text(d.get("title") or d.get("ch_name")),
            "abstract": _clean_text(d.get("abstract") or d.get("ch_abstract") or d.get("text")),
            "full_text": _clean_text(d.get("text") or d.get("full_text")),
        })
        labels.append(cat)
    if not papers:
        return profiles
    moves = extract_moves_batch(papers, glm)
    for cat, mv, paper in zip(labels, moves, papers):
        prof = profiles.setdefault(cat, {"methods": [], "scenes": [], "titles": []})
        prof["methods"].extend(mv["研究方法"][:6])
        prof["scenes"].extend((mv["研究背景"] + mv["研究目的"])[:6])
        if str(paper.get("title") or "").strip():
            prof["titles"].append(str(paper["title"]).strip()[:40])
    return profiles


def _assign_to_anchor_categories(glm, papers, moves, profiles, axis) -> List[str]:
    """LLM 把每篇文献归入用户类目或 0（不贴切）。返回每篇的类目名（""=未归入）。"""
    which = "研究方法" if axis == "technical" else "研究背景+研究目的"
    cats = list(profiles.keys())
    lines = []
    for ci, (cat, prof) in enumerate(profiles.items(), start=1):
        rep = prof["methods"][:2] if axis == "technical" else prof["scenes"][:2]
        sample = " / ".join(dict.fromkeys(prof.get("titles") or []))
        head = f"类目{ci}「{cat}」" + (f"（样本：{sample[:80]}）" if sample else "")
        lines.append(f"{head}: {'；'.join(s[:120] for s in rep[:2])}")
    doc_lines = []
    for i, (paper, mv) in enumerate(zip(papers, moves)):
        title = _display_title(paper)
        sents = mv["研究方法"][:2] if axis == "technical" else (mv["研究背景"] + mv["研究目的"])[:2]
        doc_lines.append(f"[{i + 1}]「{mark_untrusted(title)}」{mark_untrusted('；'.join(s[:60] for s in sents[:2]))}")
    try:
        raw = glm.chat_json(
            ANCHOR_ASSIGN_SYSTEM.format(which=which),
            mark_untrusted("类目档案：\n" + "\n".join(lines) + "\n\n待归类文献：\n" + "\n".join(doc_lines)),
            temperature=0.0, timeout=180.0, max_tokens=3000)
    except Exception:  # noqa: BLE001
        return ["" for _ in papers]
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        raw = raw["data"]
    label_of = {}
    index_map = _doc_index_map(papers)
    for item in ((raw or {}).get("assign") if isinstance(raw, dict) else []) or []:
        if isinstance(item, dict) and item.get("id") is not None:
            try:
                ci = int(item.get("cat"))
            except (TypeError, ValueError):
                continue
            # id 可能是 1-based 数字也可能是 "DOC001" 式 document_id（GLM 格式漂移）
            idx = _parse_doc_ref(item["id"], len(papers), index_map)
            if idx is not None:
                label_of[idx] = cats[ci - 1] if 1 <= ci <= len(cats) else ""
    return [label_of.get(i, "") for i in range(len(papers))]


# 锚点类目生效的语步相似度阈值（2026-09-16 用户定调）：文献与类目档案的
# 轴语步（技术轴=研究方法 / 应用轴=研究背景+目的）bge-m3 余弦低于阈值时不硬贴
# 用户类目标签——该文献回落自由分组与内置命名，锚点只在足够相似时生效
ANCHOR_SIM_THRESHOLD = 0.55


def _anchor_similarity_gate(papers, moves, labels, profiles, axis, encoder) -> List[str]:
    """对 LLM 的锚点分配做语步级向量相似度校验，低相似的文献移出锚点类目。"""
    if encoder is None:
        return labels
    key = "methods" if axis == "technical" else "scenes"
    import numpy as np
    doc_axis: List[List[str]] = []
    for paper, mv in zip(papers, moves):
        sents = (mv.get("研究方法") or [])[:3] if axis == "technical" else (
            (mv.get("研究背景") or []) + (mv.get("研究目的") or []))[:3]
        if not sents:
            t = str(paper.get("title") or "").strip()
            sents = [t] if t else []
        doc_axis.append([s for s in sents if s])
    # 收集需要校验的 (文献句, 档案句) 一次性批量编码
    flat: List[str] = []
    jobs: List[tuple] = []  # (doc_idx, cat)
    for i, label in enumerate(labels):
        if not label or label not in profiles:
            continue
        arch = [s for s in (profiles[label].get(key) or []) if s]
        if not arch or not doc_axis[i]:
            continue  # 档案/文献缺轴语步：无从度量，交由 LLM 判定维持
        jobs.append((i, label))
        flat.extend(doc_axis[i])
        flat.extend(arch)
    if not jobs:
        return labels
    try:
        vecs = np.asarray(encoder.encode(flat), dtype="float32")
        vecs = vecs / (np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9)
    except Exception:  # noqa: BLE001 - 编码失败不拦截 LLM 判定
        return labels
    pos = 0
    doc_vecs: Dict[int, np.ndarray] = {}
    arch_vecs: Dict[str, np.ndarray] = {}
    for i, label in jobs:
        doc_vecs[i] = vecs[pos:pos + len(doc_axis[i])]; pos += len(doc_axis[i])
        n_arch = len([s for s in (profiles[label].get(key) or []) if s])
        arch_vecs.setdefault(label, vecs[pos:pos + n_arch]); pos += n_arch
    out = list(labels)
    for i, label in jobs:
        sims = doc_vecs[i] @ arch_vecs[label].T          # 文献句 × 档案句
        score = float(np.mean(sims.max(axis=1)))          # 每文献句取最像的档案句，均值
        if score < ANCHOR_SIM_THRESHOLD:
            out[i] = ""                                   # 低相似：不硬贴，回落自由分组
    return out


def anchor_guided_groups(papers, moves, anchor_docs, axis, glm, encoder=None) -> List[Dict[str, Any]]:
    """锚点引导分组：用户类目为种子，未归入的文献自由分组。

    返回 [{name, indices}]（与 _group_once 同构）；档案为空返回 []（走自由分组）。
    """
    profiles = build_anchor_profiles(anchor_docs, glm)
    if not profiles:
        import logging
        logging.getLogger(__name__).info("锚点引导回落自由分组：类目档案为空（语步提取未产出，LLM 波动）")
        return []
    labels = _assign_to_anchor_categories(glm, papers, moves, profiles, axis)
    # 语步相似度门槛（2026-09-16 用户定调）：低于阈值的文献不贴用户类目
    labels = _anchor_similarity_gate(papers, moves, labels, profiles, axis, encoder)
    groups: List[Dict[str, Any]] = []
    assigned = [i for i, x in enumerate(labels) if x]
    for cat in profiles:
        indices = [i for i in assigned if labels[i] == cat]
        if indices:
            groups.append({"name": cat, "indices": indices, "keywords": [cat]})
    leftovers = [i for i, x in enumerate(labels) if not x]
    if leftovers:
        sub_papers = [papers[i] for i in leftovers]
        sub_moves = [moves[i] for i in leftovers]
        free = (_group_once(glm, sub_papers, sub_moves, axis) if len(leftovers) > 1
                else ([{"name": str(sub_papers[0].get("title") or "其他")[:12], "indices": [0]}] if leftovers else []))
        for g in free:
            # keywords 必须透传：_group_once 的提示词已按「方法名>术语>对象」优先级
            # 摘录原文；丢弃后会落到 _terms_acronym 正则兜底，混入句首词/作者名
            groups.append({"name": g["name"],
                           "indices": [leftovers[j] for j in g["indices"]],
                           "keywords": g.get("keywords") or []})
    covered = sum(len(g["indices"]) for g in groups)
    if covered != len(papers):
        import logging
        logging.getLogger(__name__).info(
            "锚点引导回落自由分组：覆盖不全（%d/%d，LLM 分配波动）", covered, len(papers))
        return []
    return groups


def _vector_anchor_groups(papers, moves, anchor_docs, axis, glm_client, encoder,
                          algorithm: str, cluster_count: int | None) -> List[Dict[str, Any]]:
    """显式算法模式下用户类目的向量归类：类目档案轴句向量最近归类（阈值与
    LLM 锚点路径共用 ANCHOR_SIM_THRESHOLD），未归入文献用所选算法自由聚类。

    与 anchor_guided_groups 同构（[{name, indices}]）；类目档案为空返回 []
    （回落纯算法聚类）——显式选择算法时不再走 LLM 归类。
    """
    import numpy as np
    profiles = build_anchor_profiles(anchor_docs, glm_client)
    if not profiles:
        return []
    key = "methods" if axis == "technical" else "scenes"
    cats = [c for c in profiles if [s for s in (profiles[c].get(key) or []) if s]]
    if not cats:
        return []
    doc_axis: List[List[str]] = []
    for paper, mv in zip(papers, moves):
        sents = (mv.get("研究方法") or [])[:3] if axis == "technical" else (
            (mv.get("研究背景") or []) + (mv.get("研究目的") or []))[:3]
        if not sents:
            t = str(paper.get("title") or "").strip()
            sents = [t] if t else []
        doc_axis.append([s for s in sents if s])
    arch: Dict[str, List[str]] = {}
    flat: List[str] = [s for sents in doc_axis for s in sents]
    for c in cats:
        arch[c] = [s for s in (profiles[c].get(key) or []) if s]
        flat.extend(arch[c])
    vecs = np.asarray(encoder.encode(flat), dtype="float32")
    vecs = vecs / (np.linalg.norm(vecs, axis=1, keepdims=True) + 1e-9)
    pos = 0
    doc_mats: List = []
    for sents in doc_axis:
        doc_mats.append(vecs[pos:pos + len(sents)] if sents else None)
        pos += len(sents)
    arch_mats = {}
    for c in cats:
        arch_mats[c] = vecs[pos:pos + len(arch[c])]
        pos += len(arch[c])
    labels: List[str] = []
    for dv in doc_mats:
        best_cat, best = "", ANCHOR_SIM_THRESHOLD
        if dv is not None:
            for c in cats:
                # 文献句 × 档案句：每句取最像的档案句，均值作该类目得分
                score = float(np.mean((dv @ arch_mats[c].T).max(axis=1)))
                if score >= best:
                    best_cat, best = c, score
        labels.append(best_cat)
    groups: List[Dict[str, Any]] = []
    for cat in cats:
        indices = [i for i, x in enumerate(labels) if x == cat]
        if indices:
            groups.append({"name": cat, "indices": indices, "keywords": [cat]})
    leftovers = [i for i, x in enumerate(labels) if not x]
    if leftovers:
        if len(leftovers) == 1:
            groups.append({"name": str(papers[leftovers[0]].get("title") or "其他")[:12],
                           "indices": leftovers, "keywords": []})
        else:
            # 剩余 k 预算 = 目标簇数 − 已用类目数；≤1 时直接单簇（谱聚类 k=1 不可解）
            budget = (cluster_count - len(groups)) if cluster_count else None
            if budget is not None and budget <= 1:
                sub = [{"name": "簇1", "indices": list(range(len(leftovers)))}]
            else:
                sub = _vector_cluster([papers[i] for i in leftovers],
                                      [moves[i] for i in leftovers], axis, encoder,
                                      algorithm, fixed_k=budget)
            for g in sub:
                groups.append({"name": g["name"],
                               "indices": [leftovers[j] for j in g["indices"]],
                               "keywords": g.get("keywords") or []})
    covered = sum(len(g["indices"]) for g in groups)
    if covered != len(papers):
        return []
    return groups


def _axis_doc_matrix(papers, moves, axis, encoder):
    """轴语步句向量均值矩阵（单位化）；该轴无句的文献用题名兜底。"""
    import numpy as np

    def doc_vec(i):
        if axis == "technical":
            sents = moves[i]["研究方法"] or [str(papers[i].get("title") or "")]
        else:
            sents = (moves[i]["研究背景"] + moves[i]["研究目的"]) or [str(papers[i].get("title") or "")]
        v = np.asarray(encoder.encode(sents)).mean(axis=0)
        return v / max(float(np.linalg.norm(v)), 1e-9)

    return np.asarray([doc_vec(i) for i in range(len(papers))])


_AUTO_K_MAX = 9  # 自动 k 搜索上界（与原向量兜底口径一致）


def _fit_vector_labels(matrix, algorithm: str, k: int | None) -> List[int]:
    """在轴句向量上按指定算法聚类，返回标签列表。

    k=None 时用轮廓系数在 [2, min(9, n)) 搜索自动 k；k 给定为精确簇数
    （hdbscan 例外——密度聚类无 k 参数，见 _run_hdbscan 的就近搜索）。
    """
    from sklearn.metrics import silhouette_score

    n = len(matrix)

    def fit_once(alg: str, kk: int) -> List[int]:
        if alg == "kmeans":
            from sklearn.cluster import KMeans
            return KMeans(n_clusters=kk, n_init=10, random_state=42).fit_predict(matrix).tolist()
        if alg == "spectral":
            import numpy as np
            from sklearn.cluster import SpectralClustering
            # 谱聚类图权重须非负：余弦相似度矩阵截负作亲和矩阵
            sim = np.clip(matrix @ matrix.T, 0.0, 1.0)
            return SpectralClustering(n_clusters=kk, affinity="precomputed",
                                      assign_labels="kmeans", random_state=42).fit_predict(sim).tolist()
        # agglomerative / hierarchical 同为凝聚层次聚类（契约保留两个枚举名）
        from sklearn.cluster import AgglomerativeClustering
        return AgglomerativeClustering(n_clusters=kk, metric="cosine", linkage="average").fit_predict(matrix).tolist()

    if algorithm == "hdbscan":
        return _run_hdbscan(matrix, k)
    if k:
        return fit_once(algorithm, min(k, n - 1))
    best, best_score = None, -2.0
    for kk in range(2, min(_AUTO_K_MAX, n)):
        labels = fit_once(algorithm, kk)
        try:
            score = silhouette_score(matrix, labels, metric="cosine")
        except ValueError:
            continue
        if score > best_score:
            best_score, best = score, labels
    return best if best is not None else fit_once(algorithm, 2)


def _run_hdbscan(matrix, k: int | None) -> List[int]:
    """HDBSCAN（密度聚类）：无 k 参数，k 给定时在 min_cluster_size 网格上搜
    索簇数最接近目标的配置（软约束）；噪声点（-1）由 _merge_noise_points 并入。

    sklearn>=1.3 自带 HDBSCAN，老环境退独立 hdbscan 包（v2 引擎同款降级链）。
    min_samples=1 与 v2 口径一致：文献集规模小（4-20 篇），默认值会把几乎全部
    文献判成噪声。
    """
    def _fit_with(cls) -> List[int]:
        if not k:
            return cls(min_cluster_size=2, min_samples=1, metric="euclidean").fit_predict(matrix).tolist()
        best, best_gap = None, None
        # 网格从小到大：簇数同样接近目标时优先更细粒度（小 min_cluster_size）
        for mcs in range(2, max(3, len(matrix))):
            cand = cls(min_cluster_size=mcs, min_samples=1, metric="euclidean").fit_predict(matrix).tolist()
            gap = abs(len(set(cand) - {-1}) - k)
            if best_gap is None or gap < best_gap:
                best, best_gap = cand, gap
            if gap == 0:
                break
        return best  # type: ignore[return-value]

    try:
        from sklearn.cluster import HDBSCAN  # type: ignore[attr-defined]
        labels = _fit_with(HDBSCAN)
    except ImportError:
        import hdbscan  # type: ignore[import-not-found]
        labels = _fit_with(hdbscan.HDBSCAN)
    return _merge_noise_points(labels, matrix)


def _merge_noise_points(labels: List[int], matrix) -> List[int]:
    """HDBSCAN 噪声点（-1）并入余弦最近的簇中心；无有效簇时归为单簇。"""
    import numpy as np

    noise = [i for i, x in enumerate(labels) if x < 0]
    clusters = sorted({x for x in labels if x >= 0})
    if not clusters:
        return [0] * len(labels)
    arr = np.asarray(matrix)
    labels_arr = np.asarray(labels)
    centroids = np.stack([arr[labels_arr == c].mean(axis=0) for c in clusters])
    centroids = centroids / (np.linalg.norm(centroids, axis=1, keepdims=True) + 1e-9)
    out = list(labels)
    for i in noise:
        out[i] = clusters[int(np.argmax(centroids @ arr[i]))]
    return out


def _labels_to_groups(labels: List[int]) -> List[Dict[str, Any]]:
    groups: List[Dict[str, Any]] = []
    for lab in sorted(set(labels)):
        groups.append({"name": f"簇{lab + 1}", "indices": [i for i, x in enumerate(labels) if x == lab]})
    return groups


def _vector_fallback(papers, moves, axis, encoder, fixed_k=None) -> List[Dict[str, Any]]:
    """LLM 分组失败兜底：轴句向量 + 层次聚类（fixed_k 或自动 k）。"""
    matrix = _axis_doc_matrix(papers, moves, axis, encoder)
    return _labels_to_groups(_fit_vector_labels(matrix, "agglomerative", fixed_k))


def _vector_cluster(papers, moves, axis, encoder, algorithm: str, fixed_k=None) -> List[Dict[str, Any]]:
    """用户显式选择算法的向量聚类（2026-10-09 定稿）：轴句向量 + kmeans/spectral/
    agglomerative（hierarchical 同算法）/hdbscan。簇名为占位（簇N），代表词由
    _pad_cluster_terms 从轴语步句补齐。"""
    matrix = _axis_doc_matrix(papers, moves, axis, encoder)
    return _labels_to_groups(_fit_vector_labels(matrix, algorithm, fixed_k))


_STOPWORDS = frozenset(
    "the and this that with for from are was were been be have has had we our us you your they their "
    "it its in on of to as by at or is not can will may using used use based which who whom what when "
    "where how also than then more most other such into over between both each some any all only very "
    "propose propose proposed proposes method model models approach approaches paper study research "
    "result results experiment experiments show shows showed demonstrate demonstrates introduction"
    .split()
)


_TERM_SUFFIXES = (
    "网络", "模型", "方法", "算法", "检测", "预测", "识别", "分析", "学习", "聚类", "分类",
    "仿真", "框架", "系统", "技术", "策略", "机制", "理论", "调控", "建模", "优化", "筛选",
    "治疗", "诊断", "监测", "评估", "综述", "推断", "编码", "表示", "检索", "推理", "生成",
)


def _extract_axis_keywords(sentences: List[str], axis: str) -> List[str]:
    """从轴语步句提取专业关键词：缩写/大写术语/后缀名词/带限定复合词。

    - 英文缩写（TTSR/GNN/BERT/LSTM/YOLO）：全大写 2-6 字母
    - 英文专有技术词：首字母大写且非句首常见词
    - 中文后缀名词："图注意力网络""卷积神经网络""强化学习" 等 X+后缀 模式
    - 中文前缀限定："基于X的Y" 取 Y、"采用X" 取 X
    """
    import re
    seen = set()
    out = []
    for s in sentences:
        # 英文缩写（全大写 2-6 字母，非 XX/OK 类）
        for m in re.findall(r"\b[A-Z]{2,6}\b", s):
            if m not in ("II", "III", "IV", "OK", "NO", "YES", "AND", "THE", "FOR", "NOT", "BUT", "ALL", "NEW", "USE", "CAN"):
                if m not in seen:
                    seen.add(m); out.append(m)
        # 小写连字符复合技术术语（test-time scaling / pseudo-label method）：
        # 连字符复合词几乎必为专业术语，可作类簇短语的高质量补齐来源；
        # 尾缀虚词（on/in/of 等）不是术语一部分，剥掉
        for m in re.findall(r"\b[a-z]{2,}(?:-[a-z]{2,})+(?:\s+[a-z]{2,})?\b", s):
            words = m.split()
            while len(words) > 1 and words[-1] in (
                    "on", "in", "of", "for", "and", "the", "with", "to", "by", "from", "at", "as"):
                words.pop()
            m = " ".join(words)
            if len(m) >= 8 and m not in seen:
                seen.add(m); out.append(m)
        # 首字母大写的英文技术词（非句首常见词）— 取相邻大写词组成复合词；
        # 连字符/撇号不拆词（Self-Harmony、Humanity's Last Exam 保持完整，
        # 拆开会产出 'Self' 这类碎片）
        for m in re.findall(r"\b([A-Z][a-z]{2,}(?:['’-][A-Za-z]+)*(?:\s+[A-Z][a-z]{2,}(?:['’-][A-Za-z]+)*){0,2})\b", s):
            first = m.split()[0]
            if first.lower() in _STOPWORDS:
                continue
            if m not in seen:
                seen.add(m); out.append(m)
        # 中文后缀名词：X(2-4字)+技术后缀（短匹配优先，避免截到句子碎片）
        for suf in _TERM_SUFFIXES:
            for m in re.findall(r"([一-鿿]{2,4})" + suf, s):
                term = m + suf
                # 排除虚词/通用词开头的伪术语
                if any(w in term[:2] for w in ("研究", "本文", "该方", "我们", "为了", "通过", "采用", "基于", "利用", "结合", "进行")):
                    continue
                if term not in seen:
                    seen.add(term); out.append(term)
    # 后缀词排序：优先短词（"注意力网络" 优于 "意力网络学习"），同长取先出现
    zh_terms = [t for t in out if re.search(r"[一-鿿]", t)]
    en_terms = [t for t in out if not re.search(r"[一-鿿]", t)]
    zh_terms.sort(key=len)
    # 互相包含的取短的（"强化学习" 包含 "学习"→都保留但排前短的）
    return (en_terms[:3] + zh_terms[:4])[:6]


def _terms_acronym(moves_list, indices, axis) -> List[str]:
    """LLM 关键词缺失时的保守兜底：仅取英文缩写/专有词（TTSR/GNN/BERT 类）。

    中文正则后缀提取产出"表示进行检测"类碎片（无分词器无法根治），弃用；
    中文兜底直接用簇名（分组时 LLM 命名的语义簇名即主题词）。
    """
    import re
    seen = set()
    out = []
    for i in indices:
        mv = moves_list[i]
        sents = mv["研究方法"] if axis == "technical" else (mv["研究背景"] + mv["研究目的"])
        for s in sents:
            for m in re.findall(r"\b[A-Z]{2,6}\b", s):
                if m not in ("II", "III", "IV", "OK", "NO", "AND", "THE", "FOR", "NOT", "BUT"):
                    if m not in seen:
                        seen.add(m); out.append(m)
            for m in re.finditer(r"\b([A-Z][a-z]{2,}(?:['’-][A-Za-z]+)*(?:\s+[A-Z][a-z]{2,}(?:['’-][A-Za-z]+)*){0,2})\b", s):
                # 句首大写词（"Finally, ..." "Critically, ..."）只是普通词被大写，
                # 无术语含义：前面是句读/开头/换行的大写词一律排除
                prev = s[:m.start()].rstrip()
                if not prev or prev[-1] in ".!?:\"'“”…)】":
                    continue
                # "Johnson et al." 是作者引用不是术语
                if re.match(r"\s+et\s+al", s[m.end():]):
                    continue
                word = m.group(1)
                if word.split()[0].lower() not in _STOPWORDS and word not in seen:
                    seen.add(word); out.append(word)
    return out[:4]


def _pad_cluster_terms(base: Any, moves_list: List[Dict[str, Any]], indices: List[int],
                       axis: str, name: str, min_terms: int = 2) -> List[str]:
    """类簇短语不足 min_terms 时，从簇内文献语步句提取**高质量**术语补齐。

    用户要求（2026-09-06）：每簇类簇短语最少 2 个；但绝不拿低质碎片充数
    （如连字符拆开的 'Self'、句首词、作者名）——补不齐就动态返回现有数量。
    补齐来源仅限：英文缩写（TTSR/RL）、带连字符/撇号的完整方法名
    （Self-Harmony、Humanity's Last Exam）、多词专有术语、中文术语。
    """
    def _quality(t: str) -> bool:
        if re.fullmatch(r"(簇|孤立文献|文献|未分组|其他|单列)\s*\d*", t):
            return False                      # 占位词不配当类簇短语
        if re.search(r"[一-鿿]", t):
            return True                       # 中文术语
        if re.fullmatch(r"[A-Z][A-Z0-9-]{1,6}", t):
            return True                       # 缩写 RL / TTSR / BERT
        if "-" in t or "’" in t or "'" in t:
            return True                       # Self-Harmony / Humanity's Last Exam
        return len(t.split()) >= 2            # 多词专有术语

    terms: List[str] = []
    seen = set()
    for t in list(base or [])[:5]:
        t = _clean_text(t)
        if t and t.lower() not in seen:
            seen.add(t.lower())
            terms.append(t)
    if len(terms) >= min_terms:
        return terms
    sents: List[str] = []
    for i in indices:
        mv = moves_list[i]
        sents.extend(mv["研究方法"] if axis == "technical" else (mv["研究背景"] + mv["研究目的"]))
    for t in _extract_axis_keywords(sents, axis) + _terms_acronym(moves_list, indices, axis):
        if t.lower() in seen or not _quality(t):
            continue
        seen.add(t.lower())
        terms.append(t)
        if len(terms) >= min_terms:
            break
    return terms


def _name_fallback_groups(glm_client, papers, groups, moves=None,
                           language_type="auto", label_length_limit=10, axis="technical") -> None:
    """向量兜底/显式算法路径 LLM 生成语义簇名（2026-10-15：兜底不再只叫"簇N"）。

    按 language_type 和 label_length_limit 生成语义名 + 关键词。
    题名可能是文件名（4.pdf），补语步句做语境；失败时保留"簇N"占位名。
    2026-12-13 轴感知命名（用户定稿）：技术路线轴簇名=方法学族名，应用场景轴
    簇名=场景/对象名——此前轴不分，兜底名常与应用场景轴的命名混淆。
    """
    if not groups or not glm_client:
        return
    _lang_note = ""
    if language_type == "en":
        _lang_note = " 标签用英文。"
    elif language_type == "zh":
        _lang_note = " 标签用中文。"
    _axis_note = (
        "簇名必须按方法学路线命名（如'无监督聚类与特征降维''深度学习与时序建模'"
        "'概率统计与不确定性分析'），禁止用研究任务或应用场景短语命名"
        "（'地震动记录筛选''结构响应预测'是任务不是技术路线）。"
        if axis == "technical" else
        "簇名必须按应用场景/研究对象命名（如'地震动记录筛选''糖尿病肾病诊疗'），"
        "禁止用具体方法名命名（'K-means聚类''LSTM'是手段不是场景）。"
    )
    def _ctx(idx):
        title = str(papers[idx].get('title') or f'DOC{idx + 1}')
        if moves and idx < len(moves):
            mv = moves[idx] or {}
            sent = (mv.get("研究方法") or mv.get("研究背景") or [""])[0]
            if sent:
                return f"{title}（{str(sent)[:60]}）"
        return title
    listing = "\n".join(
        f"簇{i}: {'；'.join(_ctx(j) for j in g['indices'][:5])}"
        for i, g in enumerate(groups, 1))
    try:
        out = glm_client.chat_json(
            f"你是文献聚类命名专家。根据每簇的文献题名，为每个簇起一个"
            f" {label_length_limit} 字以内的语义名（概括该簇的共同研究方向）。{_axis_note}{_lang_note}"
            "并给 2-3 个关键词。只输出JSON："
            '{"named":[{"index":1,"name":"簇名","keywords":["词1","词2"]},...]}',
            f"聚类结果（题名即簇内文献）：\n{mark_untrusted(listing)}\n请按簇序号逐一命名。\n\n"
            '只输出JSON：{"named":[{"index":1,"name":"...","keywords":["...","..."]},...]}',
            timeout=45.0, max_tokens=800, temperature=0.0)
        rows = out.get("data", out).get("named", []) if isinstance(out, dict) else []
        for r in rows:
            if not isinstance(r, dict):
                continue
            try:
                idx = int(r.get("index", 0)) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= idx < len(groups):
                nm = str(r.get("name") or "").strip()
                if nm and not re.fullmatch(r"(簇|孤立文献|文献|未分组)\s*\d*", nm):
                    groups[idx]["name"] = nm
                    groups[idx]["keywords"] = [str(k).strip() for k in (r.get("keywords") or []) if str(k).strip()]
    except Exception:  # noqa: BLE001 - 命名失败保留占位名
        pass


# ── 三段式任务锚定分组（2026-10-20 晚定稿，用户批准实测）──────────────────────
# 背景：同日三次提示词调粒度实测 18→2→2 簇剧烈摆动，证明"措辞控不住粒度"。
# 改为机制化：① 每篇独立抽取任务（无全局自由度，稳定）；② 嵌入剪枝候选对 +
# LLM 逐对裁决"是否同一任务" + 确定性完备链接并查集（2026-10-20 定标发现：
# 任务描述嵌入分不开正负例——用户认可对 15-16=0.63/11-18=0.65 与否定对
# 3-6=0.74/4-15=0.70 同带宽，故嵌入只做剪枝，同任务判定交给 LLM 逐对裁决，
# 无全局粒度自由度）；③ LLM 只做低风险的簇命名。
# 回滚开关：USE_TASK_ANCHORED_GROUPING = False 即回到 _group_once 老路径。

USE_TASK_ANCHORED_GROUPING = True

# 候选对嵌入剪枝下限（0-1，BGE-M3 余弦）：只把 ≥ 此值的对送 LLM 裁决。
# 2026-10-20 用 20 篇真实语料定标：用户认可的同任务对最低 0.63，取 0.55 留
# 冗余；低于 0.55 的对直接判不同任务（省 LLM 调用）。
AUTO_TASK_SIMILARITY = 0.55

# 簇名黑名单：领域/能力域词、放弃性/占位性措辞不得充当簇名（巨簇/坏名第一信号）
_TASK_NAME_BLACKLIST = re.compile(
    r"大模型|深度学习|多模态|人工智能|机器学习|神经网络|自然语言|大语言|LLM|AI|NLP"
    r"|混合簇|未命名|未知|无法判断|不确定|不能判断|其他|综合|相关研究"
    r"|未提供|无法识别|任务无法|信息不足|preprint|arxiv|anonymous|submission|under review",
    re.IGNORECASE)

TASK_EXTRACT_TEMPLATE = (
    "你是科技文献分析专家。给定一篇文献的题名与{which}语句，抽取它的核心研究任务。\n"
    "要求：task = 任务名（不超过 12 字，必须具体到任务/场景级，如'大模型微调'"
    "'社交机器人检测''生成式检索''工具调用编排'；禁止领域级词如'大模型研究'"
    "'多模态''深度学习应用'）；task_desc = 一句话任务定义（做什么、解决什么，"
    "35 字内）；branch = 该文献完成此任务的方法分支名（不超过 10 字，"
    "如'LoRA 参数高效微调''基于知识图谱的检测'）。\n"
    '只输出JSON：{{"task":"...","task_desc":"...","branch":"..."}}'
)


def _axis_sentences(mv: Dict[str, List[str]], axis: str, title: str) -> str:
    """轴相关的语步句（喂给任务抽取）：技术轴=方法+目的，场景轴=背景+目的。"""
    if axis == "technical":
        sents = (mv.get("研究方法") or []) + (mv.get("研究目的") or [])
    else:
        sents = (mv.get("研究背景") or []) + (mv.get("研究目的") or []) + (mv.get("研究结果") or [])
    sents = [s for s in sents if s and s.strip()][:10]
    return ("题名：" + mark_untrusted(str(title or "（无）")) + "\n"
            + "\n".join("- " + mark_untrusted(s[:200]) for s in sents))


def _extract_paper_tasks(glm_client, papers, moves, axis: str) -> List[Dict[str, str]]:
    """阶段一：逐篇抽取任务（task/task_desc/branch）。单篇无全局自由度，稳定。"""
    spec = AXIS_PROMPTS.get(axis, AXIS_PROMPTS["technical"])
    which = "技术方法" if axis == "technical" else "应用场景"

    def _one(args):
        i, paper, mv = args
        fallback = {"task": "", "task_desc": str(paper.get("title") or "")[:60], "branch": ""}
        try:
            raw = glm_client.chat_json(
                TASK_EXTRACT_TEMPLATE.format(which=which),
                _axis_sentences(mv, axis, _display_title(paper)),
                temperature=0.0, timeout=60.0, max_tokens=300)
            row = raw.get("data", raw) if isinstance(raw, dict) else {}
            task = str(row.get("task") or "").strip()[:24]
            desc = str(row.get("task_desc") or "").strip()[:80]
            branch = str(row.get("branch") or "").strip()[:20]
            if not task or _TASK_NAME_BLACKLIST.fullmatch(task):
                return fallback
            return {"task": task, "task_desc": desc or task, "branch": branch}
        except Exception:  # noqa: BLE001 - 单篇失败降级用题名
            return fallback

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        rows = list(pool.map(_one, zip(range(len(papers)), papers, moves)))
    return [r if isinstance(r, dict) else {"task": "", "task_desc": "", "branch": ""} for r in rows]


def _llm_same_task(glm_client, row_i: Dict[str, str], row_j: Dict[str, str],
                   title_i: str, title_j: str,
                   sents_i: List[str] = None, sents_j: List[str] = None) -> Dict[str, str]:
    """LLM 逐对裁决：两篇文献是否在做同一个具体研究任务/方向。

    锚定用户定义（2026-10-20）：看【目的/问题】是否相同，不看手段——同目的
    不同方法算同任务（如都是大模型微调，方法 LoRA/指令/全参数各不同；都是
    机器人检测，从 text/image/知识图谱分别着手）；仅同属大领域或只有"提升
    推理能力"这类宽泛共同目的的不算，必须分开。温度 0，无全局自由度。
    返回 {"same": "true"/"false", "task": 共同任务名}；异常按不同任务处理。
    """
    def _sents(block):
        return "\n".join("- " + str(s)[:160] for s in (block or [])[:3])
    prompt = (
        "判断下面两篇文献是否在做【同一个具体研究任务】——判据：它们能合并成"
        "一篇聚焦主题综述的同一章节。\n"
        "校准（看目的，不看手段）：目的是同一类问题的求解/同一类能力的提升即"
        "算同任务，具体对象可以不同——如一篇用 RL 增强数学奥赛推理、另一篇用"
        "RL 增强视觉模型发散推理，都是'推理能力强化学习训练'，算同任务；都是"
        "大模型微调（LoRA/指令/全参数）算同任务；都是社交机器人检测（text/"
        "image/知识图谱）算同任务。\n"
        "反例（必须拆开）：目的分属不同问题域——如智能体记忆管理 vs 工具调用"
        "编排、生成式检索 vs 材料计算筛选、只共属'多模态/大模型'大领域。\n"
        f"文献A：任务「{row_i.get('task')}」（{row_i.get('task_desc')}），方法分支"
        f"「{row_i.get('branch')}」，题名：{title_i[:60]}\n原文关键句：\n{_sents(sents_i)}\n"
        f"文献B：任务「{row_j.get('task')}」（{row_j.get('task_desc')}），方法分支"
        f"「{row_j.get('branch')}」，题名：{title_j[:60]}\n原文关键句：\n{_sents(sents_j)}\n"
        '只输出JSON：{"same":"true或false","task":"若同任务，给共同任务名（10字内）"}')
    try:
        raw = glm_client.chat_json("你是科技文献聚类判定专家。", mark_untrusted(prompt),
                                   temperature=0.0, timeout=45.0, max_tokens=150)
        row = raw.get("data", raw) if isinstance(raw, dict) else {}
        return {"same": str(row.get("same") or "").strip().lower(),
                "task": str(row.get("task") or "").strip()[:12]}
    except Exception as exc:  # noqa: BLE001 - 裁决失败保守判不同任务（留痕可查）
        print(f"[task-adjudicate] 裁决调用失败（按不同任务处理）: {exc}", flush=True)
        return {"same": "", "task": ""}


def _task_semantic_groups(papers, task_rows, encoder, glm_client, floor: float,
                          axis: str = "technical", axis_moves: List[Dict[str, List[str]]] = None) -> List[Dict[str, Any]]:
    """阶段二：嵌入剪枝候选对 → LLM 逐对裁决 → 完备链接并查集（确定性结构）。

    ① 候选对 = 相似度 ≥ floor 且互为对方 top-3 近邻（控制裁决调用规模）；
    ② 候选对交 LLM 裁决是否同一任务（same=true 才连边）；
    ③ 并查集聚簇带完备链接约束：合并两簇要求簇间【所有】跨对都被裁决为同
       任务——A~B、B~C 同任务但 A~C 不同任务时不串簇。
    """
    import numpy as np

    n = len(papers)
    descs = [f"{r.get('task') or ''}。{r.get('task_desc') or ''}".strip("。") or
             str(papers[i].get("title") or "") for i, r in enumerate(task_rows)]
    vecs = np.asarray(encoder.encode(descs))
    sims = vecs @ vecs.T

    # 互 top-5 近邻且 ≥ floor 的候选对（top-3 实测会漏真同任务对——任务描述
    # 措辞变化即换邻居；放宽到 top-5 由 LLM 裁决兜住，仍无近邻关系的高分对
    # 不裁决防误并）
    top5 = {i: set(sorted((j for j in range(n) if j != i),
                          key=lambda j: -float(sims[i][j]))[:5]) for i in range(n)}
    cand = sorted(((i, j) for i in range(n) for j in range(i + 1, n)
                   if float(sims[i][j]) >= 0.62
                   or (j in top5[i] and i in top5[j] and float(sims[i][j]) >= floor)),
                  key=lambda p: -float(sims[p[0]][p[1]]))
    axis_sents = []
    for mv in axis_moves:
        axis_sents.append((mv.get("研究方法") or [])[:2] + (mv.get("研究目的") or [])[:1]
                           if axis == "technical"
                           else (mv.get("研究背景") or [])[:2] + (mv.get("研究目的") or [])[:1])

    # 逐对裁决（2026-11-03 性能优化：候选对彼此独立，并发 6 路与语步提取/任务
    # 提取/簇命名同口径；pool.map 保序回填 → same_pairs 插入顺序与串行版一致，
    # 并查集合并结果不变。此前逐对串行，20 篇 40+ 对 × 2-4s/对 = 数分钟纯等待）
    def _judge(pair):
        i, j = pair
        return _llm_same_task(glm_client, task_rows[i], task_rows[j],
                              _display_title(papers[i]), _display_title(papers[j]),
                              sents_i=axis_sents[i] if i < len(axis_sents) else None,
                              sents_j=axis_sents[j] if j < len(axis_sents) else None)

    if cand:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, len(cand))) as pool:
            verdicts = list(pool.map(_judge, cand))
    else:
        verdicts = []
    same_pairs: Dict[tuple, str] = {}
    for (i, j), verdict in zip(cand, verdicts):
        # 裁决留痕（uvicorn 日志可查逐对判定，翻转/失败可追溯）
        print(f"[task-adjudicate] DOC{i + 1}×DOC{j + 1} cos={float(sims[i][j]):.2f}"
              f" → {verdict.get('same') or 'FAIL'} {verdict.get('task', '')}", flush=True)
        if verdict.get("same") == "true":
            same_pairs[(i, j)] = verdict.get("task") or ""

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    members: Dict[int, List[int]] = {i: [i] for i in range(n)}

    def all_same(ri, rj):
        return all((min(a, b), max(a, b)) in same_pairs
                   for a in members[ri] for b in members[rj])

    for (i, j) in same_pairs:
        ri, rj = find(i), find(j)
        if ri != rj and all_same(ri, rj):
            parent[rj] = ri
            members[ri] = members[ri] + members[rj]
            del members[rj]

    # 共同任务名（裁决给出）优先于成员任务名统计
    groups: List[Dict[str, Any]] = []
    for root in sorted(members, key=lambda r: (-len(members[r]), min(members[r]))):
        idxs = sorted(members[root])
        pair_names = [t for (a, b), t in same_pairs.items()
                      if find(a) == root and t]
        task_names = [task_rows[i].get("task") or "" for i in idxs]
        dominant = (max(set(pair_names), key=pair_names.count) if pair_names
                    else max(set(task_names), key=task_names.count) if task_names else "")
        branches = [task_rows[i].get("branch") for i in idxs if task_rows[i].get("branch")]
        groups.append({
            "name": dominant or str(papers[idxs[0]].get("title") or "未命名簇")[:12],
            "indices": idxs,
            "keywords": list(dict.fromkeys([t for t in task_names if t] + branches))[:5],
        })
    return groups


# 退化占位值：分支/任务抽取偶发返回"无"类空值（实测 doc15 分支="无"）
_DEGENERATE_NAMES = {"无", "暂无", "没有", "未提供", "空", "none", "null", "n/a", "na",
                     "-", "—", "未提供信息", "任务无法识别", "preprint"}


def _is_degenerate_name(value: str) -> bool:
    v = str(value or "").strip().lower()
    return (not v or v in _DEGENERATE_NAMES or len(v) < 3
            or _TASK_NAME_BLACKLIST.search(v) is not None)


def _looks_like_task_name(name: str, tasks: List[str]) -> bool:
    """簇名是否仍是任务级表述（技术路线轴校验，2026-12-13）。

    判定：簇名与任一成员任务名完全一致，或去空白后字符重合率 ≥0.7
    （'结构地震易损性评估' vs 任务'结构地震易损性评估'=1.0 → 判不合格）。
    """
    n = re.sub(r"\s+", "", str(name or ""))
    if not n:
        return False
    for t in tasks:
        t2 = re.sub(r"\s+", "", str(t or ""))
        if not t2:
            continue
        if n == t2:
            return True
        shorter, longer = (n, t2) if len(n) <= len(t2) else (t2, n)
        overlap = sum(1 for ch in shorter if ch in longer) / max(len(shorter), 1)
        if overlap >= 0.7:
            return True
    return False


def _name_task_groups(glm_client, papers, groups, task_rows, axis="application") -> None:
    """阶段三：多篇簇 LLM 命名（从成员任务/分支浓缩）+ 黑名单兜底。

    成员任务名完全一致时直接采用（无需 LLM）；不一致或命中领域词黑名单时
    让 LLM 按成员任务重新命名，仍不合规则回退到成员中出现最多的任务名。
    2026-12-13 轴感知命名（用户定稿）：应用场景轴簇名=任务/场景名（原行为）；
    技术路线轴簇名=方法族名——从成员方法分支浓缩（范例形态'无监督聚类与特征
    降维''深度学习与时序建模''概率统计与不确定性分析'），禁止任务级命名
    （'地震响应预测'是任务不是技术路线）。
    """
    _technical = (axis == "technical")
    for g in groups:
        idxs = g["indices"]
        if len(idxs) < 2:
            # 单篇簇用方法分支名（方法名比任务名更具区分度，如 GENRE/TTSR）；
            # 分支名命中黑名单/残缺（以"的/与/和"等虚词结尾=截断）时退回任务名
            branch = str(task_rows[idxs[0]].get("branch") or "").strip()
            task = str(task_rows[idxs[0]].get("task") or "").strip()
            if (not _is_degenerate_name(branch)
                    and branch.rstrip()[-1:] not in ("的", "与", "和", "及", "+", "-")):
                g["name"] = branch[:14]
            elif not _is_degenerate_name(task):
                g["name"] = task[:14]
            else:
                g["name"] = _display_title(papers[idxs[0]])[:14] or "未分类文献"
            continue
        tasks = [task_rows[i].get("task") or "" for i in idxs]
        branches = [task_rows[i].get("branch") or "" for i in idxs]
        candidate = g.get("name") or ""
        if len(set(t for t in tasks if t)) <= 1 and candidate and not _TASK_NAME_BLACKLIST.search(candidate):
            if not _technical:
                continue  # 应用场景轴：同任务多分支，任务名即簇名，无须 LLM
            # 技术路线轴：即便成员任务一致，簇名也须换成方法族名（成员分支可能不同）
        try:
            if _technical:
                # 技术路线轴：成员方法分支一致时直接用分支名，无须 LLM
                uniq_branches = set(b for b in branches if b)
                if len(uniq_branches) == 1 and not _TASK_NAME_BLACKLIST.search(next(iter(uniq_branches))):
                    continue
                _tech_prompt = (
                    "你是类簇命名专家。",
                    "为下面这组文献的类簇起名（技术路线轴聚类）。它们的研究任务与"
                    "各自的方法分支如下：\n"
                    + "\n".join(f"- 任务「{mark_untrusted(t)}」方法分支「{mark_untrusted(b)}」" for t, b in zip(tasks, branches) if t or b)
                    + "\n要求：簇名 = 这组文献共同的方法学路线（方法族名），标准形态"
                      "'〈方法学派〉与〈技术特征〉'（范例：'无监督聚类与特征降维'"
                      "'深度学习与时序建模''概率统计与不确定性分析'）。禁止用研究任务"
                      "或应用场景命名——'地震响应预测''图像去噪''易损性评估'说的是做什么"
                      "（任务），不是怎么做（技术路线），一律不合格。8-12 字，禁止"
                      "'大模型''多模态''深度学习'等领域级宽泛词。"
                      '只输出JSON：{"name":"簇名"}')
                nm = ""
                for _attempt in range(2):
                    if _attempt == 0:
                        raw = glm_client.chat_json(_tech_prompt[0], _tech_prompt[1],
                                                   temperature=0.0, timeout=45.0, max_tokens=120)
                    else:
                        # 重试：点名上次不合格答案，强调禁令
                        raw = glm_client.chat_json(
                            _tech_prompt[0],
                            _tech_prompt[1] + f"\n注意：'「{mark_untrusted(nm)}」'是任务级命名，不合格——"
                            "簇名必须从方法分支归纳方法族名，禁止出现任务表述。",
                            temperature=0.0, timeout=45.0, max_tokens=120)
                    nm = str((raw.get("data", raw) if isinstance(raw, dict) else {}).get("name") or "").strip()[:14]
                    if nm and not _TASK_NAME_BLACKLIST.search(nm) \
                            and not re.fullmatch(r"(簇|孤立文献|文献|未分组)\s*\d*", nm) \
                            and not _looks_like_task_name(nm, tasks):
                        break
                if nm and not _TASK_NAME_BLACKLIST.search(nm) and not _looks_like_task_name(nm, tasks):
                    g["name"] = nm
                else:
                    # 兜底①（2026-12-13 用户定稿）：换问法——不问"这组文献该叫什么"，
                    # 而问"这些方法共同属于哪个方法学类别"（蒙特卡洛+贝叶斯推断 →
                    # 概率统计与随机模拟/不确定性分析）。方法归类比簇命名更贴近方法学
                    # 抽象层，LLM 执行更稳。
                    try:
                        raw2 = glm_client.chat_json(
                            "你是科研方法论专家。",
                            "下面是同一类簇内各文献实际使用的研究方法：\n"
                            + "\n".join(f"- {mark_untrusted(b)}" for b in branches if b)
                            + "\n问：这些方法在方法论上共同属于什么类别/学派？"
                              "（如概率统计与随机模拟、不确定性分析、优化方法、监督学习、"
                              "无监督聚类、图与网络分析、控制与反馈……）"
                              "用 8-12 字的方法学类别名回答，须概括所有列出的方法，"
                              "禁止出现任何应用任务或研究对象——'地震''结构''响应预测'"
                              "'易损性评估'等任务词一律不合格。"
                              '只输出JSON：{"name":"方法学类别名"}',
                            temperature=0.0, timeout=45.0, max_tokens=120)
                        nm2 = str((raw2.get("data", raw2) if isinstance(raw2, dict) else {}).get("name") or "").strip()[:14]
                        if nm2 and not _TASK_NAME_BLACKLIST.search(nm2) \
                                and not _looks_like_task_name(nm2, tasks) \
                                and not re.fullmatch(r"(簇|孤立文献|文献|未分组)\s*\d*", nm2):
                            g["name"] = nm2
                            continue
                    except Exception:  # noqa: BLE001
                        pass
                    # 兜底②：取最长的方法分支名（方法语义保底，好过任务名）
                    _b = max((b for b in branches if b and not _TASK_NAME_BLACKLIST.search(b)), key=len, default="")
                    if _b:
                        g["name"] = _b[:14]
                continue
            raw = glm_client.chat_json(
                "你是类簇命名专家。",
                "为下面这组文献的类簇起名。它们共享同一研究任务，各文献的方法分支如下：\n"
                + "\n".join(f"- 任务「{mark_untrusted(t)}」分支「{mark_untrusted(b)}」" for t, b in zip(tasks, branches) if t or b)
                + "\n要求：簇名 = 这组文献共同任务的浓缩命名（不超过 10 字，任务级而非领域级，"
                  "禁止'大模型''多模态''深度学习'等领域词）。"
                  '只输出JSON：{"name":"簇名"}',
                temperature=0.0, timeout=45.0, max_tokens=120)
            nm = str((raw.get("data", raw) if isinstance(raw, dict) else {}).get("name") or "").strip()[:12]
            if nm and not _TASK_NAME_BLACKLIST.search(nm) and not re.fullmatch(r"(簇|孤立文献|文献|未分组)\s*\d*", nm):
                g["name"] = nm
        except Exception:  # noqa: BLE001 - 命名失败保留任务名
            pass


def _task_anchored_groups(glm_client, papers, moves, axis, encoder,
                          cluster_count=None) -> List[Dict[str, Any]]:
    """三段式主函数：任务抽取 → 嵌入剪枝+LLM逐对裁决归簇 → LLM 命名。

    用户显式指定类簇数（cluster_count>1）时不走三段式（数值旋钮无法忠实
    表达任意 k），交回上层老路径 target_k 分组。失败返回 []（走老路径）。
    """
    if encoder is None or (cluster_count and int(cluster_count) > 1):
        return []
    try:
        task_rows = _extract_paper_tasks(glm_client, papers, moves, axis)
        if not any(r.get("task") for r in task_rows):
            return []
        groups = _task_semantic_groups(papers, task_rows, encoder, glm_client,
                                       AUTO_TASK_SIMILARITY, axis=axis, axis_moves=moves)
        _name_task_groups(glm_client, papers, groups, task_rows, axis=axis)
        return groups if groups else []
    except Exception:  # noqa: BLE001 - 三段式任何失败回退老路径
        return []



def _perf_direct_groups(glm_client, papers, selected_axis, target_k=None) -> List[Dict[str, Any]]:
    """性能版单次直出分组（2026-12-16 用户定稿："能跑通即可"，质量允许下降）。

    题名+摘要截断一次性给全，单次 GLM 直接产出簇划分+轴感知簇名——不做语步
    提取/任务锚定/逐对裁决/独立命名（完整版 13.8 次调用的大头全砍）。轴感知
    命名铁律并入本 prompt。未覆盖的文献本地补单列簇，保证全量文档有归属。
    失败返回 []（上层自动落回完整路径，性能版不牺牲可用性）。
    """
    spec = AXIS_PROMPTS.get(selected_axis, AXIS_PROMPTS["technical"])
    lines = []
    for i, p in enumerate(papers):
        title = str(p.get("title") or f"DOC{i + 1}")[:40]
        abst = str(p.get("abstract") or p.get("text") or p.get("full_text") or "")[:160]
        lines.append(f"[{i + 1}]「{mark_untrusted(title)}」{mark_untrusted(abst)}")
    system = (
        "你是科技文献聚类专家。下面是全部文献的题名与摘要，按"
        + spec["criterion"] + "直接分组。\n"
        + spec["naming"] + "\n"
        "同一簇 = 核心技术路线（或应用场景）实质相同；孤立文献可单列成簇。\n"
        '只输出JSON：{"groups":[{"name":"簇名（10字内）","docs":[文献编号,...],'
        '"keywords":["关键词1","关键词2","关键词3"]}]}\n'
        "keywords：3 个该簇文献的专业术语，" + spec["keywords_rule"]
    )
    if target_k:
        system += f"\n用户要求类簇数量约为 {target_k} 个（允许±1 浮动）。"
    try:
        raw = glm_client.chat_json(system, mark_untrusted("\n".join(lines)),
                                   temperature=0.0, timeout=120.0, max_tokens=1200)
    except Exception:  # noqa: BLE001
        return []
    if isinstance(raw, dict) and isinstance(raw.get("data"), dict):
        raw = raw["data"]
    groups: List[Dict[str, Any]] = []
    seen = set()
    index_map = _doc_index_map(papers)
    for g in ((raw or {}).get("groups") if isinstance(raw, dict) else []) or []:
        if not isinstance(g, dict):
            continue
        name = _clean_text(g.get("name"))[:40]
        indices = []
        for x in (g.get("docs") or []):
            idx = _parse_doc_ref(x, len(papers), index_map)
            if idx is not None and idx not in seen and name:
                seen.add(idx)
                indices.append(idx)
        keywords = [_clean_text(k)[:60] for k in (g.get("keywords") or []) if _clean_text(k)][:5]
        if indices:
            groups.append({"name": name, "indices": indices, "keywords": keywords})
    # 未被覆盖的文献本地补单列簇（全量文档必须有归属，接口结构完整性优先）
    for i in range(len(papers)):
        if i not in seen:
            groups.append({"name": str(papers[i].get("title") or f"DOC{i + 1}")[:14],
                           "indices": [i], "keywords": []})
    return groups


def run_move_aligned_clustering(papers, *, selected_axis, glm_client, encoder=None,
                                anchor_docs=None, cluster_count=None,
                                algorithm=None, language_type="auto") -> Dict[str, Any]:
    """主入口：语步提取 → 双轴分组 → 输出轴 payload（与旧管线同构）。

    anchor_docs（用户上传训练样本，可选）非空时走锚点引导分组：样本内部先提取
    语步 → 类目档案 → 目标文献按档案归类（未归入的自由分组）；为空时纯 v3
    自由分组（综述粒度）。algorithm 显式指定（非 None/auto，2026-10-09 用户定稿）
    时跳过 LLM 语义分组，改用轴句向量 + 所选向量聚类算法（质量回退、参数可用性
    优先），用户类目同步改为向量归类；auto/None 行为与既往完全一致。
    返回 {"axis", "clusters", "doc_axis_info", "moves",
    "quality", "projection"}；clusters 含 cluster_id/topic_name/size/doc_indices/
    representative_terms/members（members 供 phrase_sets/标签生成）。
    """
    n = len(papers)
    # 性能版分支（2026-12-16 定稿）：单次 GLM 直出分组——跳过语步提取与全部
    # 分组/命名中间轮次；锚点引导或显式算法时不适用（保留原行为）；失败自动
    # 落回完整路径。语步以空结构占位（后续组装仅用于代表词兜底与投影兜底）。
    groups: List[Dict[str, Any]] = []
    method = ""
    from config.settings import settings as _ed_settings
    if getattr(_ed_settings, "EDITION", "full") == "perf" and not anchor_docs \
            and (not algorithm or algorithm == "auto"):
        groups = _perf_direct_groups(glm_client, papers, selected_axis, cluster_count)
        method = "perf_single_call" if groups else ""
    if groups:
        moves = [{"研究方法": [], "研究背景": []} for _ in papers]
    else:
        # 语步前移（2026-11-04 甲方响应时间优化）：预解析阶段已提取的语步直接
        # 取用（跳过 30+ 秒的 LLM 批量提取）；任一篇缺 _moves 则整体走原路径
        _pre = [p.get("_moves") for p in papers]
        if all(isinstance(m, dict) and m for m in _pre) and len(_pre) == n:
            moves = _pre
        else:
            moves = extract_moves_batch(papers, glm_client)
    # 题名不做解析（2026-09-06 用户定调）：文件模式 title=文件名（1.pdf），
    # 文本模式 title=用户手动填写的题名——直接使用，不从全文/摘要提取
    # （提取会把作者名/邮箱/摘要头当题目，反而引入干扰）

    if not groups:
        if algorithm and algorithm != "auto":
            # 显式算法路径（2026-10-09 用户定稿）：kmeans/spectral/agglomerative
            # （hierarchical 同算法）/hdbscan 真实生效，质量低于 LLM 语义分组（参数
            # 可用性优先）；用户上传类目同步改向量归类，不再调 LLM 归类。
            if encoder is None:
                raise ValueError("clustering_algorithm_type 指定算法依赖向量编码器（当前不可用），请选择 auto(自动选择)。")
            if cluster_count == 1:
                # 单簇的语义字段也必须是内容而非参数说明（2026-11-09 甲方问题修复）：
                # 此前 name=配置说明串"单一类簇（用户指定类簇数量=1）"、keywords 空，
                # 直接进 topic_name；短语为空时归一化层还会把 topic_name 兜底进
                # representative_terms——语义字段里全是参数说明。改为 LLM 生成语义
                # 簇名+关键词（概括全量文献的共同主题），失败时保留中性形状名
                groups = [{"name": "单一类簇", "indices": list(range(n)), "keywords": []}]
                _name_fallback_groups(glm_client, papers, groups, moves,
                                      language_type=language_type)
                method = "single_cluster_requested"
            elif anchor_docs:
                groups = _vector_anchor_groups(papers, moves, anchor_docs, selected_axis,
                                               glm_client, encoder, algorithm, cluster_count)
                method = f"vector_anchor_{algorithm}" if groups else ""
            if not groups:
                groups = _vector_cluster(papers, moves, selected_axis, encoder,
                                         algorithm, fixed_k=cluster_count)
                method = f"vector_{algorithm}"
        else:
            if anchor_docs:
                # 锚点引导：用户类目为种子，语步级归类（方法对方法 / 场景对场景）
                groups = anchor_guided_groups(papers, moves, anchor_docs, selected_axis, glm_client, encoder)
                method = "llm_anchor_guided_grouping" if groups else ""
            if not groups:
                # 用户指定单一类簇（k=1）：LLM 按语义分组必然产出多簇（综述粒度，k=1 语义
                # 上不可达——2026-10-09 实测要求 1 得 5），直接确定性输出全量单簇，保证
                # 参数被忠实执行（锚点路径优先于本规则：用户上传类目时以类目为准）。
                # 语义字段修复同显式算法路径（2026-11-09）：LLM 语义簇名+关键词，
                # 不再把参数说明串写进 topic_name/representative_terms
                if cluster_count == 1:
                    groups = [{"name": "单一类簇", "indices": list(range(n)), "keywords": []}]
                    _name_fallback_groups(glm_client, papers, groups, moves,
                                          language_type=language_type, axis=selected_axis)
                    method = "single_cluster_requested"
                elif USE_TASK_ANCHORED_GROUPING:
                    # 三段式任务锚定分组（2026-10-20 晚）：粒度=数值阈值而非提示词
                    # 措辞；任何失败返回 [] 自动落回下方老路径
                    groups = _task_anchored_groups(glm_client, papers, moves, selected_axis,
                                                   encoder, cluster_count=cluster_count)
                    method = "task_anchored_grouping_v1" if groups else ""
                if not groups and n <= BATCH_SIZE:
                    groups = _group_once(glm_client, papers, moves, selected_axis, target_k=cluster_count)
                    method = "llm_move_aligned_grouping"
                elif not groups:
                    batches = [papers[i:i + BATCH_SIZE] for i in range(0, n, BATCH_SIZE)]
                    moves_batches = [moves[i:i + BATCH_SIZE] for i in range(0, n, BATCH_SIZE)]
                    with ThreadPoolExecutor(max_workers=3) as pool:
                        batch_groups = list(pool.map(
                            lambda args: _group_once(glm_client, args[0], args[1], selected_axis, target_k=cluster_count),
                            zip(batches, moves_batches)))
                    groups = _merge_batches(glm_client, batch_groups, BATCH_SIZE, target_k=cluster_count) if all(batch_groups) else []
                    method = "llm_move_aligned_grouping"
            if not groups and encoder is not None:
                groups = _vector_fallback(papers, moves, selected_axis, encoder, fixed_k=cluster_count)
                method = "move_vector_fallback"
                _name_fallback_groups(glm_client, papers, groups, moves, axis=selected_axis)
    # 直采路径 language_type=en 时重命名（深度聚类给的是中文簇名）；性能版
    # 单次路径已带轴感知命名，不再追加重命名调用
    if groups and glm_client and language_type == "en" and not method.startswith("perf_"):
        _name_fallback_groups(glm_client, papers, groups, moves, language_type="en",
                              axis=selected_axis)
    if not groups:
        raise ValueError("语步对齐聚类失败：LLM 分组与向量兜底均未产出有效结果")

    groups.sort(key=lambda g: (-len(g["indices"]), min(g["indices"])))
    clusters, doc_axis_info = [], []
    for counter, g in enumerate(groups, start=1):
        cluster_id = f"C{counter:02d}"
        clusters.append({
            "cluster_id": cluster_id,
            "topic_id": cluster_id,
            "topic_name": g["name"],
            "size": len(g["indices"]),
            "doc_indices": sorted(g["indices"]),
            "representative_terms": _pad_cluster_terms(
                g.get("keywords"), moves, g["indices"], selected_axis, g["name"]),
            "members": [
                {"document_id": str(papers[i].get("document_id") or f"DOC{i + 1}"),
                 "title": str(papers[i].get("title") or "")}
                for i in sorted(g["indices"])
            ],
        })
        for i in g["indices"]:
            doc_axis_info.append({
                "index": i,
                "topic_id": cluster_id,
                "topic_name": g["name"],
            })
    doc_axis_info = sorted(doc_axis_info, key=lambda x: x["index"])

    # 投影：轴提取句向量 PCA（散点可视化；encoder 缺失时跳过）
    projection = []
    if encoder is not None:
        import numpy as np
        try:
            from sklearn.decomposition import PCA
            vecs = []
            for i, mv in enumerate(moves):
                sents = (mv["研究方法"] or mv["研究背景"] or [str(papers[i].get("title") or "x")])
                v = np.asarray(encoder.encode(sents[:6])).mean(axis=0)
                vecs.append(v / max(float(np.linalg.norm(v)), 1e-9))
            coords = PCA(n_components=2, random_state=42).fit_transform(np.asarray(vecs))
            scaled = []
            for col in range(2):
                values = coords[:, col]
                span = float(values.max() - values.min())
                scaled.append(np.full(len(values), 50.0) if span < 1e-12
                              else 5.0 + (values - values.min()) / span * 90.0)
            for i in range(n):
                projection.append({
                    "document_id": str(papers[i].get("document_id") or f"DOC{i + 1}"),
                    "title": str(papers[i].get("title") or ""),
                    "cluster_id": next(c["cluster_id"] for c in clusters if i in c["doc_indices"]),
                    "x": round(float(scaled[0][i]), 3),
                    "y": round(float(scaled[1][i]), 3),
                })
        except Exception:  # noqa: BLE001 - 投影失败不阻塞聚类结果
            projection = []

    # 质量指标口径与弹窗/响应示例一致（2026-09-06）：轮廓系数等旧向量指标
    # 已从弹窗移除，不再输出；保留簇数 + 簇内平均相似度（≥2 篇簇的均值）+ 算法
    multi = [c["feature_statistics"]["intra_cluster_similarity"]
             for c in clusters if c["size"] >= 2
             and isinstance(c.get("feature_statistics", {}).get("intra_cluster_similarity"), (int, float))]
    quality = {
        "cluster_count": len(clusters),
        "intra_cluster_similarity": round(sum(multi) / len(multi), 3) if multi else None,
        # algorithm_requested 回显用户请求值（2026-11-10 测试用例 TC-368：请求
        # auto 时回显"move_aligned"被认定与请求不符——requested 回显请求、
        # used 才是实际方法，两者职责分开；显式算法仍回显算法名）
        "algorithm_requested": algorithm or "auto",
        "algorithm_used": method,
    }
    return {
        "axis": selected_axis,
        "clusters": clusters,
        "doc_axis_info": doc_axis_info,
        "moves": moves,
        "quality": quality,
        "projection": projection,
    }
