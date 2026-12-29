"""面向 Vue 的任务编排服务：输入适配、算法调用、结果归一化与持久化。"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import threading
from threading import Event
from typing import Any, Dict, List, Optional, Tuple

from application.dto.common_dto import SemanticRequest
import logging

logger = logging.getLogger(__name__)

from application.service.result_normalizer import normalize_result, _clean_cluster_term
from application.service.semantic_service import SemanticApplicationService
from config.settings import settings
from config.tool_contracts import ToolContract, get_contract
from config.vue_contracts import get_vue_contract
from domain.entity.analysis_task import AnalysisTask, ResultRecord, TaskStatus
from infrastructure.database.task_repository import DatabaseTaskRepository, task_repository
from infrastructure.database.resource_repository import DatabaseResourceRepository
from infrastructure.llm.prompt_isolation import mark_untrusted


DOMAIN_CODE_MAP = {
    "biomedical_informatics": "10",
    "medical_imaging": "10",
    "materials_science": "14",
    "new_energy": "20",
    "agricultural_technology": "12",
    "intelligent_manufacturing": "18",
    "environmental_science": "32",
}

# ------------------------------------------------------------------ #
# 引用句识别文本模式自动派生：文献文本 + 参考文献条目 → 引用句上下文 + 被引元数据
# ------------------------------------------------------------------ #
_CITE_MARKER_RE = re.compile(r"\[([1-9]\d*(?:\s*[,，\-–~]\s*[1-9]\d*)*)\]")
# 短编号标题整行（"0 引 言"/"1 绪论"）：数字+空格+短中文、无标点，
# PyMuPDF 硬换行下若不识别会粘连进正文句首
_SHORT_HEADING_RE = re.compile(r"\d{1,2}(?:\.\d{1,2}){0,2}\s+[一-鿿][一-鿿\s]{1,11}")
# 整行作者署名（全行仅人名[+星号/括号单位]，逗号分隔）："蒲兴梅,熊成艳*,陈秋媛(单位)"
# fullmatch 防误杀：正文"不断积累,护理实习生的学习…"含谓语余文不匹配
_AUTHOR_LINE_RE = re.compile(
    r"[一-鿿]{2,4}[*\s]*(?:[,，、]\s*[一-鿿]{2,4}[*\s]*)+[,，。]?\s*(?:[\(（].*|\*.*)?")


def _split_sentences_for_citation(text: str) -> list:
    """中英混排分句(句末标点)，供引用句定位与上下文截取。

    不按裸换行分句（2026-09-10，BOPPS.pdf 案例）：PyMuPDF 文本硬换行，
    原 ``|\\n+`` 会把句尾碎片当独立句——"…技能熟\\n练度提出了较高要求[1]”被
    切成"练度提出了较高要求[1]"，引用句/上下文全成碎片。改为只按句末标点
    分句；markdown 标题/#编号行/参考文献条目行([n]开头)保留独立成句，
    其余换行并入上一句续接。与引擎内 _extract_citations 的分句口径一致。
    """
    # 缩写句点保护（与引擎 _extract_citations 同款）：et al./Fig./Eq. 等的句点
    # 不是句边界——35.pdf "Shumailov et al. [2024] that…" 曾在 et al. 处断成
    # "[2024] that…" 碎片句。先替换占位符，分完句再还原。
    for _abbr in ("et al.", "et al．", "Fig.", "Eq.", "No.", "Vol.", "pp.", "cf.", "i.e.", "e.g.", "w.r.t."):
        text = text.replace(_abbr, _abbr.replace(".", "§"))
    parts = re.split(r"(?<=[。！？!?])\s*|(?<=\.)\s+", text)
    # 期刊首页元数据行（收稿日期/基金项目/作者简介等）：整行丢弃，不进句流
    # ——否则无句末标点的元数据块会向前/向后粘连污染引用句（BOPPS.pdf 案例）。
    # 不能加 re.IGNORECASE：^[a-z]+[A-Z]（驼峰粘连 ofTraditional…）忽略大小写
    # 后退化成"任意两字母"，会误杀所有英文正文行（35.pdf 踩过）；大小写
    # 变体（doi/www/Keywords）在模式里显式枚举。
    _meta_line = re.compile(
        r"^[\[【（(]?\s*(收稿日期|网络首发|基金项目|作者简介|通信作者|作者单位|单位地址|"
        r"中图分类号|文献标识码|文章编号|引用格式|[dD][oO][iI]|ISSN|CN\s?\d|https?://|[wW][wW][wW]\.)"
        r"|^\*?\*?基金|^[Kk]eywords?\s*[:：]|^KEYWORDS\s*[:：]|^关键词\s*[:：]"
        # 期刊首页非正文行：页脚（—932—/纯数字）、作者署名列表（"名,名,*"）、
        # 括号单位行（"(xx大学/医院…550000)"）——无句末标点，会向前粘连污染引用句
        r"|^—\d+—$|^\d{1,4}$"
        r"|^[—–]+\s*\*?"
        # 英文脚注/作者/单位行（"* CHEN…" / "Department of…" / "…University"）：
        # 无句末标点会向后粘进摘要首句
        r"|^\*+\s*[A-Za-z]"
        r"|^(Department|College|School|Hospital|Institute|Faculty)\s+(of|in)\b"
        r"|[A-Za-z]{2,}(University|Hospital|College|Institute)\b"
        r"|^[a-z]+[A-Z]"
        r"|^[\(（].{0,60}?(大学|学院|医院|研究所|中心|实验室|附属医院).*\d{4,}"
        r"|^\*{1,2}通信作者|^〔\(（]通信作者")
    out: list = []
    for part in parts:
        first_line_of_part = True
        last_line_boundary = False
        for line in part.split("\n"):
            line = line.strip()
            if not line or _meta_line.match(line) or _AUTHOR_LINE_RE.fullmatch(line):
                continue
            # 行首边界：markdown #、[n] 参考文献条目、"1.1/1．/1、"编号标题、
            # 摘要/关键词段标——这些行独立成句，后续正文行不与其粘连
            starts_new = bool(re.match(
                r"^#{1,6}\s"
                # [n] 行首：仅当 ] 后是正常文字（参考文献条目）；] 后紧跟
                # 逗号/顿号/句号 = PDF 换行恰落在句中标记前，是续行并入上一句
                r"|^\[\d+(?:[-–,，]\d+)*\]\s*[^，,、。；;]"
                r"|^\d+(?:[.．、]|\.\d+)"
                r"|^[【\[]?\s*(?:摘\s*要|Abstract|ABSTRACT)\s*[】\]]?\s*[:：]?", line))
            # 行首 [n] 且上一行未结句（last_line_boundary=False）= PDF 硬换行
            # 恰好落在句中标记前（35.pdf "Dey and Donoho\n[2024] provide…"），
            # 是续行并入上一句，不是参考文献条目；行首 ] 是括号跨行，同理。
            # 参考文献条目（"[2]杨发奋…"）总在上一句结束后出现——那时它是
            # 标点切分后新 part 的首行，走 first_line_of_part 分支独立成句。
            if out and not first_line_of_part and not last_line_boundary and (
                    re.match(r"^\[\d+(?:[-–,，]\d+)*\]", line)
                    or line.startswith(("]", "］"))):
                starts_new = False
            # 短编号标题整行（"0 引 言"：数字+空格+短中文、无标点）= 句边界
            if _SHORT_HEADING_RE.fullmatch(line):
                starts_new = True
            if out and not first_line_of_part and not starts_new and not last_line_boundary:
                # 普通硬换行：续接上一句。英文词间补空格防粘连（CJK 不需要）
                if out[-1] and line and out[-1][-1].isascii() and out[-1][-1].isalnum() \
                        and line[0].isascii() and line[0].isalnum():
                    out[-1] += " " + line
                else:
                    out[-1] += line
            else:
                out.append(line)
            first_line_of_part = False
            # 行尾冒号/分号（如"…如公式(3)所示:"）后常跟公式/图表段，
            # 保守视为句边界，防止跨段粘连成超长句
            last_line_boundary = starts_new or line.endswith(("：", ":", "；", ";"))
    return [s.replace("§", ".") for s in out]


def _marker_nums_of(marker: str) -> list:
    """单个引用标记文本(如 "[4-6]"/"[1,3]"/"[2]")展开为文献编号列表。
    区间 [4-6] 展开为 4,5,6（findall 只能取到端点 4/6，会漏区间内编号）。"""
    nums: list = []
    for part in re.split(r"[,，]", marker.strip().lstrip("[").rstrip("]")):
        part = part.strip()
        if re.fullmatch(r"\d+\s*[-–~]\s*\d+", part):
            a, b = re.split(r"[-–~]", part)
            nums.extend(range(int(a), int(b) + 1))
        elif part.isdigit():
            nums.append(int(part))
    return nums


def _citation_sub_span(sentence: str, marker_num: int) -> str:
    """句内多引用拆分的局部子片段：[num] 标记所在子句(按，,；;切分)去掉全部
    引用标记后的语义片段；所在子句去标记后为空时回退整句去标记。
    [n,m] 复合标记内的逗号不是子句边界(扫描时跳过方括号内的分隔符)。"""
    marker_re = re.compile(r"\[\d+(?:\s*[,，\-–~]\s*\d+)*\]")
    target_pos = -1
    for m in marker_re.finditer(sentence):
        if marker_num in _marker_nums_of(m.group()):
            target_pos = m.start()
            break
    if target_pos < 0:
        return ""
    start, end = 0, len(sentence)
    in_bracket = False
    for i, ch in enumerate(sentence):
        if ch == "[":
            in_bracket = True
        elif ch == "]":
            in_bracket = False
        elif ch in "，,；;" and not in_bracket and i < target_pos:
            start = i + 1
    in_bracket = False
    for i in range(target_pos, len(sentence)):
        ch = sentence[i]
        if ch == "[":
            in_bracket = True
        elif ch == "]":
            in_bracket = False
        elif ch in "，,；;" and not in_bracket:
            end = i
            break
    def _clean(fragment: str) -> str:
        return re.sub(r"\s+", " ", marker_re.sub("", fragment)).strip().rstrip("。．.!！?？；;，,、").strip()
    return _clean(sentence[start:end]) or _clean(sentence)


def _is_table_or_formula_line(sent: str) -> bool:
    """表格体/公式残留行（2026-10-20 用户实测 socialbot.pdf：MinerU 把表4
    性能对比黏成一行，"VCDN[13]98.6298.95…"整行被当引用句）。

    四信号任一命中即判非引用句：① 黏连小数——小数点后直接跟下一段数字
    （"98.6298.95"，正文数字必有分隔符）；② 引用标记后紧跟数字 ≥2 次
    （"[13]98.62"，正文标记后为标点/文字）；③ LaTeX 残留（\\mathrm/\\left[）；
    ④ 中文表格空占位"一一"与标记共存。
    """
    s = re.sub(r"\s+", "", sent)
    if len(re.findall(r"\d{1,3}\.\d{2,}(?=\d)", s)) >= 2:
        return True
    if len(re.findall(r"[\]］]\d", s)) >= 2:
        return True
    if re.search(r"\\mathrm|\\left\s*\[|\\right\s*\]|\$\{|\\mathbf|\\frac|\\text|\\Delta", sent):
        return True
    # ⑦ 公式/算法块黏连残渣（2026-12-01 用户实测 19.pdf："7 5 , 1 }
    # 1duetoitshigherUCTscore);(2)Expansion:applydiffusionLLMdenoising…"）：
    # 花括号 + 词内大小写黏连 ≥2 处（正文英文不会在同一词内变大小写）
    if ("}" in s or "{" in s) and len(re.findall(r"[a-z][A-Z]", s)) >= 2:
        return True
    if re.search(r"一一", s) and re.search(r"[\[［]\s*\d", s):
        return True
    # ⑤ 黏连综述表（2026-10-20 用户实测表5：方法/描述/特征/数据四列黏成 1371
    # 字单"句"、12 个标记组、无小数无 LaTeX——①~④全躲过）：单句标记组 ≥5 且
    # 长度 ≥250 字判表格块（正文枚举句带 5 标记时通常 ≤150 字）
    if len(re.findall(r"[\[［]\s*\d+(?:\s*[-–,，]\s*\d+)*\s*[\]］]", sent)) >= 5 and len(sent) >= 250:
        return True
    # ⑥ 表头英文黏连（MinerU 去空格拼接列头）："ModelDescription""Key featuresData"
    return bool(re.search(r"(?:Model|Method|Dataset|Approach|Framework)(?:Description|Features|Data|Used)", s))


# 枚举守卫用：圆括号数字组的前置枚举语境（冒号/逗号/分号或 and/or 结尾）
_ENUM_PREV_RE = re.compile(r"(?:[:,;，；]\s*|(?:and|or|以及|和)\s*)$")
# 公式/图表/章节编号守卫用："Eq. (5)"/"Figure (3)" 的前置编号指引词
_EQREF_PREV_RE = re.compile(
    r"(?:Eq|Eqs|Equation|Fig|Figs|Figure|Table|Tab|Step|Algorithm|Section|Sec|Chapter)\.?\s*$",
    re.IGNORECASE)


def _extract_citation_contexts(document_text: str, limit: int = 30) -> list:
    """定位引用句并取前句/后句为上下文（2026-11-04 评测驱动重构）。

    识别三类标记形态（SciCite 8190 条语料评测：旧版只认方括号、覆盖 34.6%）：
    ① 方括号 [1]/[2,3]/[4-6]；② 作者-年份 Hickey et al. (2012)/Smith and
    Jones (2012)；③ 句中圆括号数字 (12)/(12,15)——不取句首组（公式引用
    "(66) we can get…" 常见于句首）。表格/公式行仍按既有信号过滤。

    判定粒度：整句一条卡片（citation_marker=首个标记，citation_markers=全部，
    _marker_nums=全部编号供元数据匹配）——旧版按编号拆多条+citation_sub_span
    局部片段判定，实测比整句判定低 15-25 个百分点（多标记句 38.5% vs 整句
    卡片路径 83.3%），与用户手工卡片口径对齐后统一走整句。
    """
    # 全角标记归一化（与引擎 _extract_citations 同款）：中文期刊 PDF 常用
    # ［1］/［1-2］/［1，2］，_CITE_MARKER_RE 只认半角（LSTM.pdf 34 处全角
    # 曾全部漏抽，掉进引擎全文兜底）。仅归一化纯数字/连字符/逗号内容。
    document_text = re.sub(
        r"［\s*([0-9\-–,，\s]+?)\s*］",
        lambda m: "[" + m.group(1).replace("，", ",") + "]", document_text)
    # 作者-年份引用（大小写姓首字母大写，允许 and/& 连接、et al.；年份带括号）
    author_year_re = re.compile(
        r"\b[A-Z][a-z]+(?:[-'’][A-Z][a-z]+)?"
        r"(?:\s+(?:and|&)\s+[A-Z][a-z]+|\s+et\s+al\.?)?"
        r"\s*\(\s*(?:19|20)\d{2}[a-z]?\s*,?\s*\)")
    # 括号式作者-年份引注组（SciCite 语料主流形态，100/102 未命中属此类）：
    # "(Korobova et al., 2013)"、"(Simon, 1996)"、"(Tuxen et al, 1995; Meyer
    # and Rustin, 2000)"——整组在圆括号内、以大写姓名开头、以年份结尾。
    # 要求以大写字母开头排除 "(established in 2012)" 类叙述括号
    paren_author_year_re = re.compile(
        r"\(\s*[A-Z][A-Za-z'’\-]+[^()]{0,80}?\b(?:19|20)\d{2}[a-z]?\s*\)")
    # 中文姓名-年份（与 cr_intent.yaml 引用模式同款）：张三(2020)、李四等(2019)、
    # 王五（2021）——中文文献常用形态
    zh_author_year_re = re.compile(
        r"[一-鿿]{2,6}等?\s*[\(（]\s*(?:19|20)\d{2}\s*[\)）]")
    # 句中圆括号数字组（非 4 位年份；限制句中位置防公式引用误报）。
    # 编号从 1 起（2026-12-01 用户实测 19.pdf："t∈(0,1)" 数学区间被误判引用——
    # 引用编号无 0，0 起点的圆括号数字组一律不认）
    paren_num_re = re.compile(r"\(\s*[1-9]\d{0,2}(?:\s*[,;，]\s*[1-9]\d{0,2})*\s*\)")
    # 文后参考文献区截断（2026-12-01 用户实测余洪涛篇：参考文献条目行
    # "[2]魏宁.高校数字化校园建设与大学流程再造[J].教育现代化,2017,4(38)."
    # 以 [n] 开头命中标记正则被当引用句抽出——参考文献条目不是正文引用句。
    # 在分句前把参考文献标题之后的整段丢弃（中英文/分散空格/Markdown 标题
    # 均覆盖））
    m_ref = re.search(
        r"(?:^|\n)[ \t#>*]*(?:参\s*考\s*文\s*献|文\s*后\s*参\s*考\s*文\s*献"
        r"|References|REFERENCES|Bibliography)\s*[:：]?\s*(?:\n|$)",
        document_text)
    if m_ref:
        document_text = document_text[:m_ref.start()]
    # 参考文献条目行防线（标题没截干净的散落条目）：以 [n] 开头且含文献类型
    # 标识 [J]/[D]/[M]/[C]/[N]/[G]/[EB/OL] 或 "期刊,年份" 形态 → 条目行不抽
    _ref_entry_re = re.compile(
        r"^\s*[\[［]\d{1,3}[\]］][^\n]{0,120}?"
        r"(?:\[[JDMCNG]\]|\[EB/OL\]|,(?:19|20)\d{2}|，(?:19|20)\d{2})")
    sentences = _split_sentences_for_citation(document_text)
    contexts = []
    for i, sent in enumerate(sentences):
        if _is_table_or_formula_line(sent):
            continue  # 表格体/公式残留行不作为引用句（2026-10-20 socialbot 实测）
        if _ref_entry_re.match(sent):
            continue  # 参考文献条目行（2026-12-01 余洪涛篇实测）
        markers = _CITE_MARKER_RE.findall(sent)
        if markers:
            nums = []
            for m in markers:
                nums.extend(_marker_nums_of(m))
            if not nums:
                continue
            # findall 返回组内容（"1,2-3"），补回方括号作标记文本
            marker_text = f"[{markers[0]}]"
            citation_markers = [f"[{m}]" for m in markers]
        else:
            ay = (author_year_re.search(sent) or paren_author_year_re.search(sent)
                  or zh_author_year_re.search(sent))
            if ay:
                nums, marker_text, citation_markers = [], ay.group(), [ay.group()]
            else:
                pn = None
                # 公式/图表/章节编号引用守卫（2026-12-01 用户实测 19.pdf）：
                # "Eq. (5)" 指公式编号、"Figure (3)" 指图号——前置 Eq/Equation/
                # Fig/Figure/Table/Step/Algorithm/Section 的圆括号数字不是文献引用
                _pgroups = [
                    m for m in paren_num_re.finditer(sent)
                    if m.start() >= 25   # 句首圆括号数字多为公式/图表引用，不判
                    and not _EQREF_PREV_RE.search(sent[max(0, m.start() - 14):m.start()])
                ]
                # 行内枚举守卫（2026-12-01 用户实测 19.pdf）："advantages: (1) the
                # ability …, and (2) an iterative …" 的行内枚举不是引用——
                # ① 句中 ≥2 个圆括号数字组、编号全部 ≤20 且含 1 → 枚举组；
                # ② 单组小编号（≤3）且前置冒号/逗号/分号或 and/or、后接小写词
                #   → 枚举开头（"(1) the ability"），真引用 "(12) showed" 前置是
                #   正文词不命中
                _pnums = [int(x) for m in _pgroups for x in re.findall(r"\d+", m.group())]
                _is_enum = (
                    len(_pgroups) >= 2 and _pnums and all(n <= 20 for n in _pnums) and 1 in _pnums
                ) or (
                    len(_pgroups) == 1 and _pnums and all(n <= 3 for n in _pnums)
                    and _ENUM_PREV_RE.search(sent[max(0, _pgroups[0].start() - 12):_pgroups[0].start()])
                    and re.match(r"\s+[a-z]", sent[_pgroups[0].end():])
                )
                if not _is_enum and _pgroups:
                    pn = _pgroups[0]   # 句首圆括号数字多为公式/图表引用，不判（上方 ≥25 过滤）
                if not pn:
                    continue
                nums, marker_text, citation_markers = [], pn.group(), [pn.group()]
        contexts.append({
            # 句内空白规范化（2026-11-10 测试用例 TC-229：标题行无句末标点会与
            # 正文首句并成同一段，段内换行被压扁后 context.before 显示为
            # "…图像分类研究本文围绕…"粘连——统一压成单空格，至少词界可读）
            "citation_sentence": re.sub(r"\s+", " ", sent).strip(),
            "previous_context": (re.sub(r"\s+", " ", sentences[i - 1]).strip()
                                 if i > 0 else "（文档开头，无上文）"),
            "next_context": (re.sub(r"\s+", " ", sentences[i + 1]).strip()
                             if i + 1 < len(sentences) else "（文档结尾，无下文）"),
            "citation_marker": marker_text,
            "citation_markers": citation_markers,
            "_marker_nums": sorted(set(nums)),
            "_card_index": len(contexts) + 1,
        })
        if len(contexts) >= limit:
            return contexts
    return contexts


def _parse_reference_entries(entries_raw: str) -> list:
    """GLM 解析参考文献条目原文 → 结构化元数据列表(按条目序号)。

    兼容逐行条目与单行长文本(按 [n]/n. 序号切分),单次 GLM 调用批量解析,
    上限 60 条。解析结果带 reference_index 供引用标记匹配。
    """
    from infrastructure.llm.glm_client import glm_client
    lines = [l.strip() for l in entries_raw.splitlines() if l.strip()]
    if len(lines) <= 1 and entries_raw.strip():
        lines = [s.strip() for s in re.split(r"(?=\[\d+\])|(?=\d+[.、]\s)", entries_raw) if s.strip()]
    if not lines:
        return []
    lines = lines[:60]
    system = ("你是参考文献解析器。把用户给出的每条参考文献条目解析为结构化字段，"
              "严格按条目原文，不得编造。返回 JSON {data:[{index, authors, title, year, venue, doi}]}："
              "index=条目序号(条目开头的[n]或n.的数字,无序号按顺序1起)；authors=作者数组(原文人名)；"
              "title=题名；year=发表年份整数(无则null)；venue=期刊/会议/出版社；doi=DOI(无则空串)。")
    user = "解析以下参考文献条目：\n" + "\n".join(lines)
    out = glm_client.chat_json(system, mark_untrusted(user), timeout=90.0, max_tokens=4000)
    data = out.get("data", out) if isinstance(out, dict) else []
    metadata = []
    for pos, item in enumerate(data if isinstance(data, list) else [], start=1):
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("index") or pos)
        except (TypeError, ValueError):
            idx = pos
        metadata.append({
            "citation_id": f"cite-{idx}",
            "reference_index": idx,
            "authors": item.get("authors") if isinstance(item.get("authors"), list) else
                       ([str(item.get("authors"))] if item.get("authors") else []),
            "title": str(item.get("title") or ""),
            "year": item.get("year"),
            "venue": str(item.get("venue") or ""),
            "doi": str(item.get("doi") or ""),
        })
    return metadata

# Public V7.74 field used as the actual document/text input for each tool.
# These names are intentionally duplicated from config.vue_contracts only as a
# defensive adapter table: the public request is preserved in the task record,
# while the internal aliases below keep the existing algorithms unchanged.
PRIMARY_TEXT_FIELDS = {
    "zh-abstract-move": "chinese_scientific_abstract",
    "en-abstract-move": "english_scientific_abstract",
    "fund-move": "project_document_text",
    "zh-classify": "chinese_scientific_document_text",
    "en-classify": "english_scientific_document_text",
    "domain-classify": "domain_scientific_literature_data",
    "zh-keyword": "chinese_scientific_abstract",
    "en-keyword": "english_scientific_abstract",
    "rq-detect": "scientific_document_fragment",
    "citation-sentiment": "scientific_document_full_text",
    "citation-intent": "scientific_document_full_text",
    "definition-detect": "scientific_document_fragment_or_batch_text",
    "general-ner": "bilingual_scientific_document_text",
    "research-ner": "academic_abstract_or_technical_report_text",
    "domain-ner": "domain_scientific_document_text",
    "deep-cluster": "scientific_document_texts",
    "structured-review": "document_set",
}

REQUIRED_RESOURCE_FIELDS = {
    "zh-classify": ("clc_labeled_data",),
    "en-classify": ("clc_labeled_data",),  # zh/en 共用同一份 CLC 资源（DB 一行、下拉一致、建库一次）
    "domain-classify": ("domain_classification_rules", "manually_labeled_training_data"),
    "en-keyword": ("domain_terminology_library", "classification_standard_mapping_table"),
    "citation-intent": ("preprocessed_training_set",),
    "general-ner": ("general_domain_annotated_corpus",),
    "research-ner": ("multi_domain_scientific_corpus", "manually_labeled_data"),
    "domain-ner": ("ontology_classification_system", "domain_labeled_training_data"),
}

SEMANTIC_RESOURCE_FIELDS = frozenset(field for fields in REQUIRED_RESOURCE_FIELDS.values() for field in fields)


def _extract_domain_term_entries(payload: Dict[str, Any]) -> list:
    """解包"领域术语资源"嵌套格式为词典条目列表 [{term, weight}]。

    支持格式：
    {
      "domain_term_resource": {"材料科学": {"term_list": ["晶格缺陷", ...], "base_weight": 1.7}, ...},
      "general_sci_term": ["实验结果", ...],
      "general_weight": 1.0
    }
    """
    entries: list = []
    resource = payload.get("domain_term_resource")
    if isinstance(resource, dict):
        for _domain, spec in resource.items():
            if not isinstance(spec, dict):
                continue
            weight = spec.get("base_weight")
            for term in spec.get("term_list") or []:
                text = str(term or "").strip()
                if text:
                    entries.append({"term": text, "weight": weight})
    general = payload.get("general_sci_term")
    if isinstance(general, list):
        general_weight = payload.get("general_weight")
        for term in general:
            text = str(term or "").strip()
            if text:
                entries.append({"term": text, "weight": general_weight})
    return entries


_TASK_EXECUTOR = ThreadPoolExecutor(max_workers=settings.ASYNC_WORKERS, thread_name_prefix="semantic-task")

# 异步提交背压（2026-11-24 漏洞修复）：ThreadPoolExecutor 的内部队列无界，
# 20 个并发重任务即可让全平台异步提交以裸 500 拒绝且部分任务仍被创建。
# 修复：①提交前检查排队深度（TASK_MAX_PENDING，默认 64）满则抛
# TaskQueueBusyError → 控制器映射 HTTP 429；②创建超时改为 cancel future
# 再抛 TaskQueueBusyError，消除"500 却已建任务"的幽灵副作用。
_TASK_PENDING = {"count": 0}
_TASK_PENDING_LOCK = threading.Lock()


class TaskQueueBusyError(RuntimeError):
    """异步任务排队超限/创建超时。控制器应映射为 HTTP 429，而非裸 500。"""


def _task_pending_inc() -> bool:
    """占用一个排队名额；满则返回 False（仅在启用上限时计数）。"""
    if settings.TASK_MAX_PENDING <= 0:
        return True
    with _TASK_PENDING_LOCK:
        if _TASK_PENDING["count"] >= settings.TASK_MAX_PENDING:
            return False
        _TASK_PENDING["count"] += 1
        return True


def _task_pending_dec() -> None:
    if settings.TASK_MAX_PENDING <= 0:
        return
    with _TASK_PENDING_LOCK:
        _TASK_PENDING["count"] = max(0, _TASK_PENDING["count"] - 1)


# ---- 输入卫生（2026-11-24 漏洞修复）----
# 孤立代理对（\ud800-\udfff）不是合法 Unicode 字符，MySQL utf8mb4 / HTTP 编码
# 都无法处理：此前穿透全部校验层，19 个文本端点 100% 触发网关裸 500。
# 合法输入不可能包含孤立代理对，递归清洗为空串无副作用。
_SURROGATE_RE = re.compile(r"[\ud800-\udfff]")

# 内部异常文本里的文件系统路径（/tmp/xxx、C:\xxx）不外泄给客户端
_PATH_LEAK_RE = re.compile(r"(?:/[\w.-]+){2,}|[A-Za-z]:\\[^\s'\"]+")


def strip_lone_surrogates(value):
    """递归清除载荷中的孤立代理对（str/dict/list 深度遍历）。"""
    if isinstance(value, str):
        return _SURROGATE_RE.sub("", value)
    if isinstance(value, dict):
        return {key: strip_lone_surrogates(item) for key, item in value.items()}
    if isinstance(value, list):
        return [strip_lone_surrogates(item) for item in value]
    return value


def scrub_internal_details(text: str) -> str:
    """错误消息脱敏：文件路径替换为〈路径〉（2026-11-24 漏洞修复 V7③）。"""
    return _PATH_LEAK_RE.sub("〈路径〉", str(text or ""))

# 进程级 GLM 并发闸口：解决 _TASK_EXECUTOR(4) × group线程池(6) 嵌套导致的线程爆炸。
# 多个批量任务同时跑时，全进程在途 GLM 调用总数不超过此值，钳制 GLM QPS 不超限。
# 阻塞在信号量上的线程不占 CPU（OS 级 wait），仅占线程栈内存。

# ---- 批量执行进程池 worker（fork 继承，无需 pickle service）----
_FORK_SERVICE: Any = None
_FORK_LOCK = threading.Lock()
_FORK_ACTIVE = 0          # 当前活跃 fork 子进程数（防多任务同时批量时进程爆炸）
_FORK_MAX_TOTAL = 12      # 全局 fork 子进程上限（6 worker × 2 任务 = 12 已饱和 8 核）

def _fork_execute_group(args: tuple) -> Dict[str, Any]:
    """子进程 worker：重新初始化 DB 连接（fork 的连接已失效），执行单篇。

    fork 语义：子进程继承父进程全部内存（含 _FORK_SERVICE=ToolIntegrationService
    实例，内含 GLM client / semantic_service 等），只需重建 DB 连接。
    args = (index, group_dicts, params, payload, tool_id, contract_tuple, task_id)
    """
    (index, group_dicts, params, payload, tool_id, backend_code, task_id) = args
    service = _FORK_SERVICE
    if service is None:
        return {"index": index, "status": "failed", "error": "fork service 未初始化",
                "item_id": None, "record_id": None, "input_id": None,
                "file_name": None, "source": {}, "result": {}}
    # DB 连接 fork 后失效：重建（SQLAlchemy 连接池不可跨进程）
    try:
        from infrastructure.database.connection import database as _db
        _db.dispose()
        _db.initialize()
        service.repository = type(service.repository)()
    except Exception:  # noqa: BLE001
        pass
    # OpenAI SDK httpx 连接池 fork 后 TCP 连接失效（实测 RemoteProtocolError:
    # Server disconnected）——子进程重建 GLM client
    try:
        from infrastructure.llm.glm_client import GLMClient
        service.semantic_service._glm = GLMClient()
    except Exception:  # noqa: BLE001
        pass
    # 构造 InputItem（dict → NamedTuple）
    group = [InputItem(**d) if isinstance(d, dict) else d for d in group_dicts]
    contract = get_contract(tool_id)
    try:
        result = service._execute_group_once(
            task_id=task_id, tool_id=tool_id, contract=contract,
            index=index, group=group, params=params, payload=payload,
            cancelled=threading.Event(),  # fork 无跨进程取消，空 Event 即不取消
        )
        return result
    except Exception as exc:  # noqa: BLE001
        return {"index": index, "status": "failed", "error": f"进程执行异常: {exc}",
                "item_id": None, "record_id": None, "input_id": None,
                "file_name": None, "source": {}, "result": {}}

_GLM_SEMAPHORE = threading.BoundedSemaphore(settings.GLM_MAX_CONCURRENCY)


def _today_str() -> str:
    """当前日期 YYYY-MM-DD(发表时间不得晚于今天的一致判据)。"""
    from datetime import date
    return date.today().isoformat()


def _id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def _now() -> str:
    # 北京时间（+08:00）：记录/展示统一用标准北京时间，不再存 UTC
    return datetime.now(ZoneInfo("Asia/Shanghai")).isoformat()


@dataclass
class InputItem:
    input_id: str
    text: str
    source: Dict[str, Any]


class ToolIntegrationService:
    def __init__(
        self,
        semantic_service: SemanticApplicationService,
        repository: Optional[DatabaseTaskRepository] = None,
        resource_repository: Optional[DatabaseResourceRepository] = None,
    ) -> None:
        self.semantic_service = semantic_service
        self.repository = repository or task_repository
        self.resource_repository = resource_repository or DatabaseResourceRepository(self.repository.db)

    def execute(
        self,
        tool_id: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        file_inputs: Optional[List[Dict[str, str]]] = None,
        workspace_id: Optional[str] = None,
        _task_id: Optional[str] = None,
        _created_event: Optional[Event] = None,
    ) -> Dict[str, Any]:
        try:
            return self._run_execute(
                tool_id,
                payload,
                file_inputs=file_inputs,
                workspace_id=workspace_id,
                _task_id=_task_id,
                _created_event=_created_event,
            )
        finally:
            self._cleanup_temp_files(file_inputs)
            # 一次性上传语义（2026-09-04 用户定调）：用户上传的资源随本次测试结束即删
            # （数据库行 + 磁盘文件），不保存复用；内置 bundled 资源不受影响
            try:
                self._cleanup_request_resources(payload)
            except Exception:  # noqa: BLE001 - 清理失败不影响结果返回
                logger.warning("一次性上传资源清理失败", exc_info=True)

    def _cleanup_request_resources(self, payload: Optional[Dict[str, Any]]) -> None:
        """删除本次请求引用的全部用户上传型资源（行 + 文件）。

        递归收集 payload 里的 resource_id（含 {source:'upload'} 描述符与
        {source:'database', resource_id} 两种形态），逐个查库：source_type='upload'
        才删（内置 bundled 永不删）。同步 execute 与异步 submit（经执行器最终也走
        execute）都在 finally 触发，保证测试结束即清理。
        """
        from pathlib import Path as _P
        ids: set = set()

        def _walk(value: Any) -> None:
            if isinstance(value, dict):
                rid = value.get("resource_id")
                if isinstance(rid, str) and rid.startswith("res_"):
                    ids.add(rid)
                for v in value.values():
                    _walk(v)
            elif isinstance(value, (list, tuple)):
                for v in value:
                    _walk(v)

        _walk(payload or {})
        for rid in sorted(ids):
            row = self.resource_repository.get_semantic_resource(rid)
            if not row or row.get("source_type") != "upload":
                continue
            uri = str(row.get("storage_uri") or "")
            if uri:
                path = _P(uri.removeprefix("project://")) if uri.startswith("project://") else _P(uri)
                # 建库任务待执行时不可删 json（2026-09-19 甲方"构建中点测试报错"根因：
                # 排队中的建库任务 open() 已被 unlink 的资源文件 → No such file 失败，
                # 进度环永远到不了 100%；索引建成/无任务时才走一次性删除）
                _pending_build = False
                try:
                    from infrastructure.rag.clc_user_index_service import has_pending_build
                    _pending_build = has_pending_build(uri)
                except Exception:  # noqa: BLE001
                    _pending_build = False
                if _pending_build:
                    logger.info("资源 %s 的建库任务待执行，保留 json 供构建读取", path.name)
                else:
                    try:
                        if "semantic_resources" in path.parts and path.is_file():
                            path.unlink()
                    except OSError:
                        logger.warning("一次性资源文件删除失败: %s", path, exc_info=True)
            self.resource_repository.delete_semantic_resource(rid)
            logger.info("一次性上传资源已清理: %s (%s)", rid, row.get("name"))

    @staticmethod
    def _cleanup_temp_files(file_inputs: Optional[List[Dict[str, str]]]) -> None:
        """清理 save_uploads_to_temp 落盘的临时上传文件（_temp 标记）。"""
        for item in file_inputs or []:
            path = item.get("path") if isinstance(item, dict) else None
            if path and item.get("_temp"):
                try:
                    os.unlink(path)
                except OSError:
                    pass

    def _run_execute(
        self,
        tool_id: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        file_inputs: Optional[List[Dict[str, str]]] = None,
        workspace_id: Optional[str] = None,
        _task_id: Optional[str] = None,
        _created_event: Optional[Event] = None,
    ) -> Dict[str, Any]:
        started = time.perf_counter()
        request_id = _id("req")
        contract = get_contract(tool_id)
        # 输入卫生（2026-11-24 漏洞修复 V7①）：递归清洗孤立代理对——合法输入不含
        # 此类字符，而它们会让 MySQL utf8mb4 编码抛 UnicodeEncodeError → 网关裸 500
        payload = strip_lone_surrogates(dict(payload or {}))
        payload = self._adapt_vue_payload(contract, payload)
        # 引用工具文本模式自动派生：文献文本+参考文献条目 → 引用句上下文+被引元数据
        # （用户只需提供两项输入；手动提供 citation_sentence_and_context 时不覆盖）。
        # 文件/批量文件模式的 PDF 解析与引用句拆分在 _semantic_request 内完成
        # （路径透传延迟解析后才能拿到全文，详见 citation- 分支）。
        if tool_id.startswith("citation-") and str(payload.get("input_type") or "text") == "text":
            try:
                self._derive_citation_inputs(payload)
            except ValueError as exc:
                fallback_type = str(payload.get("input_type") or "text")
                return self._validation_error(contract, request_id, fallback_type, started, str(exc))
            except Exception as exc:  # noqa: BLE001 - 派生失败回落手动输入校验
                logger.warning("引用句自动派生异常：%s", exc)
        workspace_id = workspace_id or settings.DEFAULT_WORKSPACE_ID
        if workspace_id != settings.DEFAULT_WORKSPACE_ID:
            # 密钥派生的新工作区首次建任务前登记行（外键 fk_tasks_workspace）
            from infrastructure.database.resource_repository import ensure_workspace
            ensure_workspace(self.repository.db, workspace_id)
        input_type = str(payload.get("input_type") or ("files" if file_inputs else "text"))
        # 跨任务引用属主校验（2026-11-24 漏洞修复 V1 第二层）：
        # cluster-label 的 from-cluster-task 模式引用上游聚类任务触发计算，
        # 报告实测可零凭据盗用他人结果与算力——上游任务必须属于同一工作区。
        if tool_id == "cluster-label":
            upstream_id = str(payload.get("cluster_task_id") or "").strip()
            if upstream_id:
                upstream = self.repository.get_task(upstream_id)
                if upstream and upstream.get("workspace_id") \
                        and str(upstream.get("workspace_id")) != str(workspace_id):
                    return self._validation_error(
                        contract, request_id, input_type, started,
                        "上游聚类任务不存在或无权访问")
        try:
            params = self._parameters(contract, payload)
        except ValueError as exc:
            return self._validation_error(contract, request_id, input_type, started, str(exc))
        payload_error = self._payload_error(contract, payload)
        if payload_error:
            return self._validation_error(contract, request_id, input_type, started, payload_error)
        try:
            inputs = self._inputs(contract, payload, file_inputs or [])
        except ValueError as exc:
            return self._validation_error(contract, request_id, input_type, started, str(exc))
        if not inputs:
            return self._validation_error(contract, request_id, input_type, started, "没有可处理的输入数据")
        minimum = 1 if input_type in {"cluster_task", "upstream_records"} else contract.min_items
        if len(inputs) < minimum:
            detail = f"（当前 {len(inputs)} 项）"
            if input_type == "collection":
                detail = f"（指定文献集仅包含 {len(inputs)} 篇）"
            return self._validation_error(
                contract, request_id, input_type, started, f"至少需要 {minimum} 项输入数据{detail}",
            )
        if len(inputs) > contract.max_items:
            return self._validation_error(contract, request_id, input_type, started, f"输入数据不能超过 {contract.max_items} 项")
        # cluster_count 预检：非法值在任务创建前拦截（服务层校验保留为兜底），
        # 避免"任务已创建、执行后才失败"。
        if contract.tool_id == "deep-cluster":
            cluster_count_error = self._cluster_count_error(payload.get("cluster_count"), len(inputs))
            if cluster_count_error:
                return self._validation_error(contract, request_id, input_type, started, cluster_count_error)

        task_id = _task_id or _id("tsk")
        task = AnalysisTask(
            id=task_id,
            workspace_id=workspace_id,
            tool_id=tool_id,
            backend_code=contract.backend_code,
            input_type=input_type,
            total=1 if contract.collection_tool else len(inputs),
            parameters=params,
            request_payload=self._safe_payload(payload, file_inputs or []),
            model_version=settings.MODEL_VERSION,
        )
        self.repository.create_task(task)
        if _created_event:
            _created_event.set()
        self.repository.update_task_status(task_id, TaskStatus.RUNNING, progress=1)

        results: List[Dict[str, Any]] = []
        success_count = 0
        failed_count = 0
        execution_groups = [inputs] if contract.collection_tool else [[item] for item in inputs]
        total = len(execution_groups)

        # 并发启用条件：逐篇工具 + group 数 ≥ 2 + 并发配置 > 1。
        # collection_tool（整体一个 group）和单篇输入走串行，避免线程池开销。
        use_concurrent = (
            not contract.collection_tool
            and total >= 2
            and settings.GLM_MAX_CONCURRENCY > 1
        )

        if use_concurrent:
            success_count, failed_count = self._run_groups_concurrent(
                task_id=task_id, tool_id=tool_id, contract=contract,
                execution_groups=execution_groups, params=params, payload=payload,
                results_out=results,
            )
        else:
            cancelled_event = threading.Event()
            for index, group in enumerate(execution_groups):
                if self._task_cancelled(task_id):
                    break
                result = self._execute_group_once(
                    task_id=task_id, tool_id=tool_id, contract=contract, index=index,
                    group=group, params=params, payload=payload, cancelled=cancelled_event,
                )
                results.append(result)
                if result["status"] == "succeeded":
                    success_count += 1
                elif result["status"] == "failed":
                    failed_count += 1
                if self._task_cancelled(task_id):
                    cancelled_event.set()
                    break
                self.repository.update_task_status(
                    task_id,
                    TaskStatus.RUNNING,
                    progress=min(95, max(1, int((index + 1) / total * 95))),
                    success_count=success_count,
                    failed_count=failed_count,
                )

        current_task = self.repository.get_task(task_id)
        if current_task and current_task.get("status") == TaskStatus.CANCELLED.value:
            status = TaskStatus.CANCELLED
        elif success_count == total:
            status = TaskStatus.SUCCEEDED
        elif success_count:
            status = TaskStatus.PARTIAL_FAILED
        else:
            status = TaskStatus.FAILED
        error_summary = next((item.get("error") for item in results if item.get("error")), None)
        # 引用工具文件模式整批解析失败（损坏/扫描 PDF）：升级为 42201 业务响应，
        # 在线测试页直接展示 message（业务提示文案由 _semantic_request 注入），
        # 不以 50001/"failed" 暴露给用户；部分失败维持逐条 failed 明细
        if (
            status is TaskStatus.FAILED
            and tool_id.startswith("citation-")
            and input_type in {"file", "files"}
            and error_summary
            and str(error_summary).startswith("文件解析失败")
        ):
            self.repository.update_task_status(
                task_id, TaskStatus.FAILED, progress=100,
                success_count=success_count, failed_count=failed_count,
                error_summary=error_summary,
            )
            return self._validation_error(contract, request_id, input_type, started, str(error_summary))

        # 全部失败且错误同类（2026-09-10 用户需求）：批量上传整批同类错误（如英文论文
        # 全部进中文工具的语言不匹配）不逐条重复 6 次，直接返回一条干净的错误提示；
        # "未在文件…未检测到摘要"（2026-11-07 无摘要文献）同款升级 42201
        if status is TaskStatus.FAILED and results:
            _all_errors = [str(r.get("error") or "") for r in results if r.get("error")]
            _common_prefixes = ("语言不匹配", "文件解析失败", "预解析结果已过期", "未在文件")
            for _prefix in _common_prefixes:
                if _all_errors and all(e.startswith(_prefix) for e in _all_errors):
                    self.repository.update_task_status(
                        task_id, TaskStatus.FAILED, progress=100,
                        success_count=0, failed_count=failed_count,
                        error_summary=_all_errors[0],
                    )
                    return self._validation_error(
                        contract, request_id, input_type, started, _all_errors[0])
        self.repository.update_task_status(
            task_id, status, progress=100,
            success_count=success_count, failed_count=failed_count,
            error_summary=error_summary,
        )
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "code": 0 if status != TaskStatus.FAILED else 50001,
            "message": status.value,
            "data": {
                "task_id": task_id,
                "tool_id": tool_id,
                "status": status.value,
                "input_type": input_type,
                "progress": 100,
                "total": total,
                "success_count": success_count,
                "failed_count": failed_count,
                "error_summary": error_summary,
                "results": results,
                "summary": self._summary(results),
                "available_exports": list(contract.export_formats),
            },
            "meta": {
                "request_id": request_id,
                "schema_version": "1.0",
                "model_version": settings.MODEL_VERSION,
                "edition": settings.EDITION,
                "taxonomy_version": payload.get("taxonomy_version_id"),
                "ontology_version": payload.get("ontology_version_id"),
                "elapsed_ms": elapsed_ms,
                "created_at": _now(),
                "database_dialect": self.repository.db.dialect,
            },
        }

    def _task_cancelled(self, task_id: str) -> bool:
        """查询任务是否已被取消（供串行/并发路径共用，避免重复 get_task 样板）。"""
        current = self.repository.get_task(task_id)
        return bool(current and current.get("status") == TaskStatus.CANCELLED.value)

    def _execute_group_once(
        self,
        *,
        task_id: str,
        tool_id: str,
        contract: ToolContract,
        index: int,
        group: List[InputItem],
        params: Dict[str, Any],
        payload: Dict[str, Any],
        cancelled: threading.Event,
    ) -> Dict[str, Any]:
        """执行单个 group 的全流程：create_item → execute(GLM) → save_result → update_item。

        永不向上抛异常：失败时返回 ``status='failed'`` 的结果 dict，保证并发 ``as_completed``
        不会因一个 group 崩溃而中断其余 future。``cancelled`` 由调用方在发现取消时 set，
        本方法在启动前与拿到 GLM 信号量后双重自检。
        """
        # 启动前取消自检：已取消则不建 item、不调 GLM
        if cancelled.is_set():
            return {
                "index": index, "item_id": None, "record_id": None, "status": "skipped",
                "input_id": group[0].input_id if len(group) == 1 else None,
                "file_name": None, "source": {}, "error": "任务已取消，未启动", "result": {},
            }

        source = dict(group[0].source) if len(group) == 1 else {"input_count": len(group)}
        # Entity-relation recognition is a real downstream workflow.  Keep
        # the exact NER input on its task item so a selected batch record
        # can always be replayed independently (including uploaded files).
        if len(group) == 1 and tool_id in {"general-ner", "research-ner", "domain-ner"}:
            source.setdefault("text", group[0].text)

        item_id = self.repository.create_item(task_id, index, source)
        self.repository.update_item(item_id, "running")
        input_id = group[0].input_id if len(group) == 1 else None
        try:
            request = self._semantic_request(contract, group, params, payload)
            # 信号量只包最耗时的 GLM 调用；DB 操作不限流（快且独立 session 线程安全）。
            # 全局 _GLM_SEMAPHORE 钳制全进程在途 GLM 请求数，防多任务嵌套线程爆炸。
            with _GLM_SEMAPHORE:
                if cancelled.is_set():  # 拿到信号量后二次自检，避免取消后仍打 GLM
                    self.repository.update_item(item_id, "failed", "任务已取消")
                    return {
                        "index": index, "item_id": item_id, "record_id": None,
                        "status": "skipped", "input_id": input_id,
                        "file_name": source.get("file_name"), "source": source,
                        "error": "任务已取消", "result": {},
                    }
                semantic_result = self.semantic_service.execute(contract.backend_code, request)
            if not semantic_result.success:
                raise RuntimeError(semantic_result.error or "算法执行失败")
            record_id = _id("rec")
            result_payload = self._result_payload(payload, group)
            normalized = normalize_result(tool_id, semantic_result.data, result_payload)
            self._attach_result_identity(tool_id, normalized, task_id, record_id, payload)
            self._complete_vue_result(tool_id, normalized)
            self.repository.save_result(ResultRecord(
                id=record_id,
                task_id=task_id,
                task_item_id=item_id,
                tool_id=tool_id,
                backend_code=contract.backend_code,
                result=normalized,
            ))
            upstream_ids = self._upstream_ids(payload)
            if upstream_ids:
                self.repository.add_dependencies(record_id, upstream_ids, self._dependency_type(tool_id))
            self.repository.update_item(item_id, "succeeded")
            return {
                "index": index, "item_id": item_id, "record_id": record_id,
                "status": "succeeded", "input_id": input_id,
                "file_name": source.get("file_name"), "source": source, "result": normalized,
            }
        except Exception as exc:  # noqa: BLE001  异常隔离：失败不上抛，不影响其他 group
            error = str(exc)
            self.repository.update_item(item_id, "failed", error)
            return {
                "index": index, "item_id": item_id, "record_id": None, "status": "failed",
                "input_id": input_id, "file_name": source.get("file_name"), "source": source,
                "error": error, "result": {},
            }

    def _clone_group_from_result(
        self,
        *,
        task_id: str,
        tool_id: str,
        contract: ToolContract,
        index: int,
        group: List[InputItem],
        payload: Dict[str, Any],
        template: Dict[str, Any],
    ) -> Dict[str, Any]:
        """批内同输入副本复用（2026-11-10 测试问题用例 C 类）：与首个相同输入
        共享一次 GLM 结果（深拷贝独立落库），保证相同输入批内结果完全一致。
        仅做 DB 操作不打 GLM，毫秒级完成。"""
        import copy as _copymod
        source = dict(group[0].source) if len(group) == 1 else {"input_count": len(group)}
        item_id = self.repository.create_item(task_id, index, source)
        self.repository.update_item(item_id, "running")
        input_id = group[0].input_id if len(group) == 1 else None
        try:
            normalized = _copymod.deepcopy(template.get("result") or {})
            record_id = _id("rec")
            self._attach_result_identity(tool_id, normalized, task_id, record_id, payload)
            self.repository.save_result(ResultRecord(
                id=record_id,
                task_id=task_id,
                task_item_id=item_id,
                tool_id=tool_id,
                backend_code=contract.backend_code,
                result=normalized,
            ))
            self.repository.update_item(item_id, "succeeded")
            return {
                "index": index, "item_id": item_id, "record_id": record_id,
                "status": "succeeded", "input_id": input_id,
                "file_name": source.get("file_name"), "source": source, "result": normalized,
            }
        except Exception as exc:  # noqa: BLE001
            self.repository.update_item(item_id, "failed", str(exc))
            return {
                "index": index, "item_id": item_id, "record_id": None, "status": "failed",
                "input_id": input_id, "file_name": source.get("file_name"), "source": source,
                "error": str(exc), "result": {},
            }

    def _run_groups_concurrent(
        self,
        *,
        task_id: str,
        tool_id: str,
        contract: ToolContract,
        execution_groups: List[List[InputItem]],
        params: Dict[str, Any],
        payload: Dict[str, Any],
        results_out: List[Dict[str, Any]],
    ) -> Tuple[int, int]:
        """逐篇 group 线程池并发执行。

        - ``ThreadPoolExecutor`` 限单任务线程数；``_GLM_SEMAPHORE`` 限全进程在途 GLM 调用数。
        - ``as_completed`` 流式收集：每完成一篇上报一次进度（前端轮询看到的 progress 单调递增）。
        - ``progress_lock`` 只护内存计数与快照，``update_task_status`` 在锁外写库（避免持锁做 IO
          串行化 worker）；写到 DB 的是聚合快照三元组，不会回退。
        - ``bucket`` 按 index 收集，``as_completed`` 完成顺序无序，最后 ``sorted`` 还原输入顺序。
        - 取消：发现 CANCELLED 则 set event + cancel 未启动 future；已 running 的跑完（HTTP 无法
          安全中断，强杀泄漏连接）。
        """
        total = len(execution_groups)
        cancelled = threading.Event()
        progress_lock = threading.Lock()
        bucket: Dict[int, Dict[str, Any]] = {}
        success_count = 0
        failed_count = 0
        completed = 0
        workers = min(settings.GLM_MAX_CONCURRENCY, total)

        # 批内同输入去重（2026-11-10 测试问题用例 C 类：批内两条完全相同文本各走
        # 一次 GLM 得到不同结果——主分类号 TU352.1+1/TU311.3、实体类型 TOPIC/
        # DATASET、关键词集合漂移等 TC-073/079/084/098/104/109/184/323）。相同
        # 文本只执行首次，副本复用其结果独立落库——批内一致性有保证；跨请求的
        # 非确定性是模型侧固有，不在此范围
        _dup_of: Dict[int, int] = {}
        _seen_key: Dict[str, int] = {}
        for _gi, _grp in enumerate(execution_groups):
            _key = "\n".join(i.text or "" for i in _grp)
            if not _key.strip():
                continue
            if _key in _seen_key:
                _dup_of[_gi] = _seen_key[_key]
            else:
                _seen_key[_key] = _gi
        _clones_by_primary: Dict[int, List[int]] = {}
        for _dup_i, _primary_i in _dup_of.items():
            _clones_by_primary.setdefault(_primary_i, []).append(_dup_i)

        # 线程池（2026-09-08 回退自进程池）：fork 进程池继承 uvicorn socket fd，
        # 连续 4-5 次批量请求后子进程累积→后端崩溃（稳定性致命缺陷）。
        # GLM IO 是主耗时（释放 GIL），CPU 段已通过轮次合并从 ~3s/篇压到 ~1s/篇，
        # 线程并发的 GIL 开销可接受；sys.setswitchinterval(0.05) 已减轻切换。
        from concurrent.futures import ThreadPoolExecutor, as_completed
        _bucket: Dict[int, Dict[str, Any]] = {}
        _templates: Dict[int, Dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="glm-group") as pool:
            _future_to_index = {
                pool.submit(
                    self._execute_group_once,
                    task_id=task_id, tool_id=tool_id, contract=contract,
                    index=index, group=execution_groups[index], params=params, payload=payload,
                    cancelled=cancelled,
                ): index
                for index in range(total) if index not in _dup_of
            }
            for future in as_completed(_future_to_index):
                index = _future_to_index[future]
                try:
                    result = future.result()
                except Exception as exc:
                    result = {
                        "index": index, "item_id": None, "record_id": None, "status": "failed",
                        "input_id": None, "file_name": None, "source": {},
                        "error": "线程异常: %s" % exc, "result": {},
                    }
                with progress_lock:
                    _bucket[index] = result
                    if result["status"] == "succeeded":
                        success_count += 1
                    elif result["status"] == "failed":
                        failed_count += 1
                    completed += 1
                    snap_success, snap_failed, snap_done = success_count, failed_count, completed
                _templates[index] = result
                if self._task_cancelled(task_id):
                    cancelled.set()
                    for fut in _future_to_index:
                        fut.cancel()
        # 副本复用（DB-only 快速路径，不打 GLM）：主输入失败时副本正常重跑一次
        # （引擎失败常为瞬时超时，给副本独立机会）
        for _primary_i, _clone_list in _clones_by_primary.items():
            _template = _templates.get(_primary_i)
            for _ci in _clone_list:
                if _template and _template.get("status") == "succeeded":
                    result = self._clone_group_from_result(
                        task_id=task_id, tool_id=tool_id, contract=contract,
                        index=_ci, group=execution_groups[_ci], payload=payload,
                        template=_template)
                else:
                    result = self._execute_group_once(
                        task_id=task_id, tool_id=tool_id, contract=contract,
                        index=_ci, group=execution_groups[_ci], params=params, payload=payload,
                        cancelled=cancelled)
                _bucket[_ci] = result
        _results = [_bucket[i] for i in range(total)]
        # 按序收集进度（进程池 map 有序返回）
        success_count = sum(1 for r in _results if r["status"] == "succeeded")
        failed_count = sum(1 for r in _results if r["status"] == "failed")
        completed = len(_results)
        from domain.entity.analysis_task import TaskStatus as _TS
        self.repository.update_task_status(
            task_id,
            _TS.SUCCEEDED if failed_count == 0 else _TS.PARTIAL_FAILED,
            progress=total, success_count=success_count, failed_count=failed_count)
        results_out.extend(_results)
        return success_count, failed_count


        return success_count, failed_count

    @staticmethod
    def _attach_result_identity(
        tool_id: str,
        result: Dict[str, Any],
        task_id: str,
        record_id: str,
        payload: Dict[str, Any],
    ) -> None:
        if tool_id == "deep-cluster":
            result.setdefault("cluster_task_id", task_id)
        elif tool_id == "cluster-label":
            result.setdefault("source_cluster_task_id", payload.get("cluster_task_id"))
        elif tool_id == "structured-review":
            result.setdefault("review_id", record_id)

    @staticmethod
    def _result_payload(payload: Dict[str, Any], group: List[InputItem]) -> Dict[str, Any]:
        """Return the exact per-item context used to normalize a batch result.

        Without this step a title or project name from the batch-level request
        can leak into every row.  File names and structured batch metadata are
        intentionally copied only for the item currently being normalized.
        """
        value = dict(payload)
        # 批量模式 document_title 是逐篇列表:平铺进单篇结果会让 normalizer/projection
        # 把列表当单值标题写入(实测 MySQL 1241)。单篇真实题目以 source.title 为准。
        if isinstance(value.get("document_title"), list):
            value["document_title"] = None
        if not group:
            return value
        source = group[0].source if len(group) == 1 else {}
        if source.get("title") is not None:
            value["title"] = str(source.get("title"))[:900]
            value["document_title"] = value["title"]
        if source.get("project_name") is not None:
            value["project_name"] = str(source.get("project_name"))[:900]
        if source.get("file_name"):
            value["file_name"] = str(source.get("file_name"))[:900]
            value.setdefault("title", value["file_name"])
            value.setdefault("document_title", value["file_name"])
        # 文件/批量文本模式真实题名兜底（2026-11-10 测试问题用例 A 类，约 20 例）：
        # 非摘要工具的文件通道此前不提取题名，title/document_title 回显上传文件名
        # （TC-079/084/098/104/109/129/134/154/159/179/184/204/209/234/279/284/
        # 304/309/354）；批量文本无逐条题目时为空（TC-123）。title 缺失或仍是
        # 文件名兜底时，从解析文本头部提取论文真实题名（markdown 标题 / 摘要
        # 锚点回溯 / 首题名行，与关键词工具同款提取器）覆盖兜底值
        _fallback_title = (value.get("title") or "").strip()
        _title_src = str(group[0].text or "")
        # JSON 包装的批量文本（分类等工具把每篇 dict 转 JSON 字符串）：从其
        # text/abstract 字段取正文做题名提取（2026-11-10 测试用例 TC-123：
        # 批量文本无逐条题名时 document_title 为空——JSON 守卫跳过了提取）
        if _title_src.lstrip()[:1] in ("{", "["):
            try:
                _doc = json.loads(_title_src)
                if isinstance(_doc, dict):
                    _title_src = str(_doc.get("text") or _doc.get("abstract")
                                     or _doc.get("content") or "")
            except (ValueError, TypeError):
                _title_src = ""
        if _title_src.strip() and _title_src.lstrip()[:1] not in ("{", "[") \
                and (not _fallback_title
                     or _fallback_title == str(source.get("file_name") or "").strip()):
            try:
                from application.service.semantic_service import SemanticApplicationService as _Svc
                _real_title = _Svc._extract_paper_title(_title_src[:8000])
            except Exception:  # noqa: BLE001 - 提取失败保持原兜底
                _real_title = ""
            if _real_title and 4 <= len(_real_title) <= 200:
                value["title"] = _real_title
                value["document_title"] = _real_title
        if value.get("input_type") == "upstream_records":
            value["text"] = group[0].text
        elif group[0].text:
            # 文件输入时把本篇解析出的摘要回填到 result_payload.text，供 normalizer
            # 给 document.abstract 补值——前端弹窗按字符范围定位每个语步（move.text
            # 在 abstract 内 indexOf 算起止）。单篇 text 输入时与 payload.text 一致，
            # setdefault 不覆盖；批量文件 payload 无 text，这里补上本篇 abstract。
            # 空串视为缺失（2026-11-07 实测加固）：客户端把主输入字段发成空串时
            # （如 preparsed 表单携带 chinese_scientific_abstract=""），键已存在使
            # setdefault 失效 → normalizer 拿空 text → 定位/对齐全失效
            if not str(value.get("text") or "").strip():
                value["text"] = group[0].text
            else:
                value.setdefault("text", group[0].text)
        return value

    @staticmethod
    def _complete_vue_result(tool_id: str, result: Dict[str, Any]) -> None:
        """固定 Vue 结果字段；未知业务值仅返回空值，绝不使用演示数据补齐。"""
        list_fields = {
            "moves", "classifications", "candidates", "domain_labels", "levels",
            "cross_language_mapping", "keywords", "research_question_sentences",
            "research_question_phrases", "structured_research_questions", "citations",
            "citation_sentiment_results", "citation_intent_results", "definitions",
            "entities", "triples", "clusters", "labels", "tree", "sections",
            "evidence", "trend_analysis", "hotspots", "candidate_classifications",
            "multilevel_classification_results", "keywords_or_topic_phrases",
            "concept_definition_mappings", "standard_term_mappings", "ontology_mappings",
            "dependency_parse", "dependency_paths", "relation_triples", "context_fragments",
            "document_assignments", "semantic_projection", "evidence_index",
        }
        dict_fields = {
            "move_statistics", "project_metadata", "writeback", "primary_classification",
            "selected_domain", "distribution_report", "dictionary_usage", "statistics",
            "source_records", "quality_metrics", "generation_report",
            "cluster_induction_results", "structured_report", "trend_hotspot_distribution",
            "document", "summary", "classification_confidence", "data_distribution_report",
            "literature_distribution_analysis_report", "research_question_statistics",
            "citation_sentiment_statistics", "citation_intent_statistics",
            "statistical_analysis_report", "clustering_quality",
            "input_summary", "theme_trend_analysis", "parameters",
            "label_generation_process_report", "label_distinctiveness_optimization_result",
        }
        for field in get_vue_contract(tool_id).result_fields:
            if field in result:
                continue
            if field in list_fields:
                result[field] = []
            elif field in dict_fields:
                result[field] = {}
            else:
                result[field] = None

    def submit(
        self,
        tool_id: str,
        payload: Optional[Dict[str, Any]] = None,
        *,
        file_inputs: Optional[List[Dict[str, str]]] = None,
        workspace_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """创建后台任务并立即返回任务编号；用于批量、文件和集合计算。"""
        if not _task_pending_inc():
            raise TaskQueueBusyError("异步任务排队已满，请稍后重试")
        task_id = _id("tsk")
        created = Event()
        future = None
        try:
            future = _TASK_EXECUTOR.submit(
                self.execute,
                tool_id,
                payload,
                file_inputs=file_inputs,
                workspace_id=workspace_id,
                _task_id=task_id,
                _created_event=created,
            )
            future.add_done_callback(lambda _f: _task_pending_dec())
            if not created.wait(timeout=3):
                if future.done():
                    return future.result()
                # 创建超时：取消未启动的任务（防"请求已拒绝但任务仍被创建"的
                # 幽灵副作用），并以 429 业务错误返回而非裸 500（2026-11-24）
                future.cancel()
                raise TaskQueueBusyError("系统繁忙（后台任务创建超时），请稍后重试")
        except TaskQueueBusyError:
            raise
        except Exception:
            if future is None:
                # 提交本身就失败，回调未挂上，手动释放名额
                _task_pending_dec()
            raise
        task = self.repository.get_task(task_id) or {}
        contract = get_contract(tool_id)
        return {
            "code": 0,
            "message": "accepted",
            "data": {
                "task_id": task_id,
                "tool_id": tool_id,
                "status": task.get("status", TaskStatus.QUEUED.value),
                "input_type": task.get("input_type"),
                "progress": task.get("progress", 0),
                "total": task.get("total", 0),
                "success_count": task.get("success_count", 0),
                "failed_count": task.get("failed_count", 0),
                "results": [],
                "summary": {},
                "available_exports": list(contract.export_formats),
            },
            "meta": {
                "request_id": _id("req"),
                "schema_version": "1.0",
                "model_version": settings.MODEL_VERSION,
                "edition": settings.EDITION,
                "created_at": _now(),
                "database_dialect": self.repository.db.dialect,
            },
        }

    @staticmethod
    def _adapt_vue_payload(contract: ToolContract, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Add internal aliases without removing any public Vue field.

        ``request_payload`` therefore remains auditable against the UI, while
        the existing algorithm services can continue consuming ``text``,
        ``texts``, ``domain`` and the other established internal names.
        """
        adapted = dict(payload)
        tool_id = contract.tool_id
        public_field = PRIMARY_TEXT_FIELDS.get(tool_id)
        public_value = adapted.get(public_field) if public_field else None

        if not adapted.get("input_type"):
            if tool_id == "relation-extract":
                adapted["input_type"] = "upstream_records"
            elif tool_id == "structured-review" and isinstance(public_value, dict):
                adapted["input_type"] = "collection"
            elif isinstance(public_value, list):
                adapted["input_type"] = "texts"
            else:
                adapted["input_type"] = "text"

        input_type = str(adapted.get("input_type") or "text")
        is_many = input_type in {"texts", "files", "batch", "batch-text"}

        if public_field and public_value is not None and not isinstance(public_value, (bytes, bytearray)):
            if is_many and isinstance(public_value, list):
                adapted.setdefault("texts", public_value)
                adapted.setdefault("documents", public_value)
            elif isinstance(public_value, str):
                adapted.setdefault("text", public_value)
            elif isinstance(public_value, list) and len(public_value) == 1:
                # text 模式收到单元素列表(如 domain_scientific_literature_data:[{...}]):
                # 解包取该元素的文本,否则 input_type=text 时不走 texts 映射,文本丢失
                only = public_value[0] if isinstance(public_value[0], dict) else {"text": public_value[0]}
                single_text = ToolIntegrationService._document_text(only) if isinstance(public_value[0], dict) else str(public_value[0] or "")
                if single_text:
                    adapted.setdefault("text", single_text)

        if isinstance(adapted.get("document_title"), str) and adapted["document_title"].strip():
            adapted.setdefault("title", adapted["document_title"])
        if adapted.get("professional_domain") is not None:
            adapted.setdefault("domain", adapted.get("professional_domain"))
        if adapted.get("domain_label") is not None:
            adapted.setdefault("domain", adapted.get("domain_label"))

        if tool_id == "fund-move" and adapted.get("project_name"):
            adapted.setdefault("title", adapted.get("project_name"))

        if tool_id.startswith("citation-"):
            contexts = adapted.get("citation_sentence_and_context")
            citation_metadata = adapted.get("citation_metadata")
            full_text = adapted.get("scientific_document_full_text")
            if isinstance(contexts, list) and contexts:
                citation_documents = []
                full_texts = full_text if isinstance(full_text, list) else []
                for index, context in enumerate(contexts):
                    row = context if isinstance(context, dict) else {"citation_sentence": str(context or "")}
                    paired_full_text = ""
                    if index < len(full_texts):
                        value = full_texts[index]
                        paired_full_text = ToolIntegrationService._document_text(value) if isinstance(value, dict) else str(value or "")
                    elif isinstance(full_text, str):
                        paired_full_text = full_text
                    context_text = "\n".join(str(row.get(key) or "") for key in (
                        "previous_context", "citation_sentence", "next_context",
                    ) if row.get(key))
                    citation_documents.append({
                        "id": row.get("id") or f"CIT{index + 1:03d}",
                        "text": paired_full_text or context_text,
                        "citation_context": row,
                        "citation_metadata": (
                            citation_metadata[index]
                            if isinstance(citation_metadata, list) and index < len(citation_metadata)
                            else citation_metadata
                        ),
                    })
                if input_type == "texts":
                    adapted["texts"] = citation_documents
                    adapted["documents"] = citation_documents
                elif citation_documents:
                    adapted["text"] = citation_documents[0]["text"]
            adapted.setdefault("citation_contexts", contexts or [])

        if tool_id == "relation-extract" and adapted.get("upstream_ner_record_id"):
            adapted["input_type"] = "upstream_records"
            adapted.setdefault("upstream_entity_record_id", adapted["upstream_ner_record_id"])

        if tool_id == "deep-cluster":
            documents = adapted.get("scientific_document_texts")
            metadata = adapted.get("document_metadata")
            if isinstance(documents, list):
                metadata_by_id = {
                    str(item.get("document_id") or item.get("id")): item
                    for item in metadata or [] if isinstance(item, dict)
                } if isinstance(metadata, list) else {}
                merged = []
                for index, value in enumerate(documents):
                    row = dict(value) if isinstance(value, dict) else {"text": str(value or "")}
                    document_id = str(row.get("document_id") or row.get("id") or f"DOC{index + 1:03d}")
                    merged.append({**metadata_by_id.get(document_id, {}), **row, "document_id": document_id})
                adapted["documents"] = merged
                adapted["texts"] = merged

        if tool_id == "cluster-label":
            phrase_sets = adapted.get("cluster_phrase_sets")
            if isinstance(phrase_sets, list):
                adapted["documents"] = [
                    {
                        "id": str(item.get("cluster_id") or f"CLUSTER_{index + 1:03d}"),
                        "text": json.dumps(item, ensure_ascii=False),
                    }
                    for index, item in enumerate(phrase_sets) if isinstance(item, dict)
                ]
                adapted["texts"] = adapted["documents"]
            adapted.setdefault("label_length_max", adapted.get("label_length_limit"))
            adapted.setdefault("output_language", adapted.get("language_type"))

        if tool_id == "structured-review" and isinstance(adapted.get("document_set"), dict):
            document_set = adapted["document_set"]
            collection_id = document_set.get("collection_id") or document_set.get("resource_id")
            if collection_id:
                adapted["collection_id"] = collection_id
                adapted["input_type"] = "collection"

        dictionary = adapted.get("domain_terminology_dictionary")
        if tool_id == "zh-keyword" and isinstance(dictionary, dict):
            if dictionary.get("resource_id"):
                adapted.setdefault("dictionary_id", dictionary["resource_id"])
            if dictionary.get("terms") or dictionary.get("file"):
                # 词典文件接线（2026-09-05）：手填术语为空时解析上传文件
                # （规则 4 格式 + LLM 兜底），文件不再静默无效
                if not dictionary.get("terms") and (
                        dictionary.get("text_content") or dictionary.get("storage_uri")):
                    parsed = self._dictionary_terms_from_upload(dictionary)
                    if parsed:
                        dictionary = {**dictionary, "terms": parsed}
                adapted.setdefault("custom_dictionary", dictionary)
        return adapted

    def _inputs(self, contract: ToolContract, payload: Dict[str, Any], files: List[Dict[str, str]]) -> List[InputItem]:
        if files:
            items: List[InputItem] = []
            metadata = payload.get("document_metadata")
            # 引用工具批量文件（2026-10-18 用户定稿：与单文件同体验）：前端解析后
            # 逐文件提取的引用句卡片按文件顺序对位（citation_contexts_by_file 为
            # 数组的数组，外层下标=文件序）——挂到 item source，_semantic_request
            # 的 citation 分支按信任卡片路径消费
            _citation_cards_by_file = (
                payload.get("citation_contexts_by_file")
                if contract.tool_id.startswith("citation-") and isinstance(payload.get("citation_contexts_by_file"), list)
                else None
            )
            # 逐文件引用元数据（2026-10-18）：各文件解析框自带的元数据编辑区，
            # citation_metadata_by_file 数组按文件顺序对位（元素=该文件的条目数组）
            _citation_meta_by_file = (
                payload.get("citation_metadata_by_file")
                if contract.tool_id.startswith("citation-") and isinstance(payload.get("citation_metadata_by_file"), list)
                else None
            )
            for index, value in enumerate(files):
                path = value.get("path")
                text = path or value.get("text", "")
                if not text:
                    continue
                item_metadata = metadata[index] if isinstance(metadata, list) and index < len(metadata) and isinstance(metadata[index], dict) else {}
                items.append(InputItem(f"file{index + 1}", text, {
                    "file_name": value.get("file_name"), "media_type": value.get("media_type"),
                    "is_path": bool(path),
                    # 文件解析层回传的真实标题，供 _result_payload 取作题名（无标题时
                    # 为 None，由其后的 file_name 兜底）。放在 item_metadata 前，
                    # 让用户显式提供的 document_metadata.title 优先于文件提取值。
                    "title": value.get("title"),
                    **({"_moves": value["_moves"]} if value.get("_moves") else {}),
                    **item_metadata,
                }))
                if _citation_cards_by_file and index < len(_citation_cards_by_file) \
                        and isinstance(_citation_cards_by_file[index], list) and _citation_cards_by_file[index]:
                    items[-1].source["citation_contexts"] = _citation_cards_by_file[index]
                if _citation_meta_by_file and index < len(_citation_meta_by_file) \
                        and isinstance(_citation_meta_by_file[index], list) and _citation_meta_by_file[index]:
                    items[-1].source["citation_metadata"] = _citation_meta_by_file[index]
                # 逐文件参考文献原始条目（2026-10-19 对齐：与元数据同款按文件对位，
                # 挂 source 供引擎辅助判定与溯源）
                _refs_by_file = payload.get("reference_entries_by_file")
                if isinstance(_refs_by_file, list) and index < len(_refs_by_file) \
                        and isinstance(_refs_by_file[index], str) and _refs_by_file[index].strip():
                    items[-1].source["reference_entries"] = _refs_by_file[index]
            return items

        if payload.get("input_type") == "upstream_records":
            text = self._text_from_upstream(payload)
            return [InputItem("upstream", text, {"source_mode": "structured"})] if text else []

        if payload.get("input_type") == "collection" or payload.get("collection_id"):
            _cid = str(payload.get("collection_id") or "")
            # 复合 id "{task_id}:{cluster_id}" = 聚类标签生成任务的簇文献集；
            # 普通纯 collection_id 仍走数据库文献集表
            documents = self._cluster_set_documents(_cid) if ":" in _cid else self._collection_documents(_cid)
            return [InputItem(str(item.get("id", index)), self._document_text(item), item) for index, item in enumerate(documents)]

        if contract.tool_id == "cluster-label" and payload.get("cluster_task_id"):
            upstream_inputs = self._inputs_from_task(str(payload["cluster_task_id"]))
            if upstream_inputs:
                return upstream_inputs
            upstream_result = self._result_from_task(str(payload["cluster_task_id"]))
            return [InputItem("cluster-result", json.dumps(upstream_result, ensure_ascii=False), {"source_task_id": payload["cluster_task_id"]})] if upstream_result else []

        texts = payload.get("document_set") or payload.get("documents") or payload.get("texts")
        # 文档主字段列表直通（2026-11-10 测试用例 TC-223/248：批量文本接口按
        # API 文档用主字段名（scientific_document_full_text=[...]）传列表时，
        # 此前映射不到 texts → "没有可处理的输入数据"422——文档字段与内部
        # texts 键等价。仅限 input_type=texts 的批量文本场景（citation 的
        # citation_sentence_and_context 等列表主字段走各自的专用分支，不在此
        # 映射）；主字段名来自 Vue 契约
        if not texts and str(payload.get("input_type") or "") == "texts":
            try:
                from config.vue_contracts import get_vue_contract
                _pf = get_vue_contract(contract.tool_id).primary_input_field
            except Exception:  # noqa: BLE001 - 契约缺失跳过
                _pf = ""
            if _pf and isinstance(payload.get(_pf), list):
                texts = payload[_pf]
        if isinstance(texts, list):
            items = []
            # 批量题目逐条映射:document_title 为列表时按下标对应各篇文献
            batch_titles = payload.get("document_title") if isinstance(payload.get("document_title"), list) else None
            # 预解析文档流（前端先 /files/parse 再提交 JSON，无 file_inputs）也按
            # 下标合并 document_metadata——发表时间/题名等元数据丢了会让深度聚类
            # 主题趋势因 publication_year 全空而整块为空（2026-09-11 根因）
            doc_metadata = payload.get("document_metadata")
            for index, value in enumerate(texts):
                item_metadata = (doc_metadata[index]
                                 if isinstance(doc_metadata, list) and index < len(doc_metadata)
                                 and isinstance(doc_metadata[index], dict) else {})
                if isinstance(value, dict):
                    # JSON 输入工具（分类/聚类/综述：引擎解析 paper JSON 取 ch_name 等）
                    # 保留结构化包装；平铺文本工具（语步/关键词/NER/定义等）只取正文
                    # 纯文本——结构化包装会让它们把元数据当正文（2026-10-14 用户反馈：
                    # 批量文本语步识别的 moves.text 出现 {"document_id":...} 符号串）
                    if contract.tool_id in {"zh-classify", "en-classify", "domain-classify",
                                            "deep-cluster", "structured-review", "cluster-label"}:
                        text = self._document_text(value)
                    else:
                        text = str(value.get("text") or value.get("content")
                                   or value.get("abstract") or "").strip()
                    input_id = str(value.get("document_id") or value.get("id") or value.get("input_id")
                                    or item_metadata.get("document_id") or f"text{index + 1}")
                    source = {**item_metadata, **value, "input_id": input_id}
                    if not str(source.get("title") or "").strip():
                        source["title"] = item_metadata.get("title")
                else:
                    text = str(value or "").strip()
                    input_id = str(item_metadata.get("document_id") or f"text{index + 1}")
                    source = {**item_metadata, "input_id": input_id}
                if batch_titles and index < len(batch_titles) and str(batch_titles[index] or "").strip():
                    source["title"] = str(batch_titles[index])
                if text:
                    items.append(InputItem(input_id, text, source))
            return items

        text = self._single_text(contract, payload)
        # 单文本：把用户填写的题目（document_title/title）带进 source，供
        # _result_payload 回填 document.title，弹窗题名列显示论文题目。
        source: Dict[str, Any] = {"input_id": "text1"}
        title = payload.get("document_title") or payload.get("title")
        if title:
            source["title"] = title
        return [InputItem("text1", text, source)] if text else []

    def _semantic_request(
        self,
        contract: ToolContract,
        group: List[InputItem],
        params: Dict[str, Any],
        payload: Dict[str, Any],
    ) -> SemanticRequest:
        if contract.collection_tool:
            if contract.tool_id == "structured-review":
                texts = []
                for item in group:
                    value = item.text
                    if value.lstrip().startswith("{"):
                        try:
                            decoded = json.loads(value)
                        except (TypeError, ValueError):
                            decoded = None
                        if isinstance(decoded, dict):
                            decoded.setdefault("document_id", decoded.get("id") or item.input_id)
                            decoded.setdefault("text", decoded.get("content") or decoded.get("full_text") or "")
                            if not decoded.get("title"):
                                decoded["title"] = item.source.get("title") or item.source.get("file_name") or ""
                            texts.append(json.dumps(decoded, ensure_ascii=False))
                            continue
                    texts.append(json.dumps({
                        "document_id": item.source.get("document_id") or item.source.get("id") or item.input_id,
                        "title": item.source.get("title") or item.source.get("file_name") or "",
                        "authors": item.source.get("authors") or [],
                        "institutions": item.source.get("institutions") or [],
                        "publication_date": item.source.get("publication_date") or item.source.get("published_at"),
                        "source": item.source.get("source") or "",
                        "keywords": item.source.get("keywords") or [],
                        "text": value,
                    }, ensure_ascii=False))
            elif contract.tool_id == "deep-cluster":
                texts = []
                for item in group:
                    if item.source.get("is_path"):
                        texts.append(json.dumps({
                            "document_id": item.source.get("document_id") or item.input_id,
                            "file_path": item.text,
                            "title": item.source.get("title") or item.source.get("file_name") or "",
                            "publication_date": item.source.get("publication_date"),
                            "authors": item.source.get("authors") or [],
                            "source": item.source.get("source") or "",
                            "keywords": item.source.get("keywords") or [],
                        }, ensure_ascii=False))
                    else:
                        # 预解析/批量文本：同样走 JSON 结构保留元数据——此前
                        # _backend_text 拍平成裸文本，发表时间/题名丢失会让
                        # 深度聚类主题趋势 publication_year 全空而整块为空
                        texts.append(json.dumps({
                            "document_id": item.source.get("document_id") or item.input_id,
                            "text": item.text,
                            "title": item.source.get("title") or "",
                            **({"_moves": item.source["_moves"]} if item.source.get("_moves") else {}),
                            "publication_date": item.source.get("publication_date"),
                            "authors": item.source.get("authors") or [],
                            "source": item.source.get("source") or "",
                            "keywords": item.source.get("keywords") or [],
                        }, ensure_ascii=False))
            else:
                texts = [self._backend_text(contract, item.text, payload) for item in group]
            effective_params = dict(params)
            if contract.tool_id == "cluster-label":
                # 有 cluster_task_id 时始终从上游任务重建完整 phrase_sets
                # （含 linked_document_ids/evidence_titles/evidence_terms_context），
                # 前端简化版 cluster_phrase_sets 只作无任务ID时的直传兜底
                if payload.get("cluster_task_id"):
                    upstream = self._result_from_task(str(payload["cluster_task_id"]))
                    phrase_sets = self._cluster_phrase_sets(upstream)
                else:
                    phrase_sets = payload.get("cluster_phrase_sets")
                if phrase_sets:
                    # The production label generator consumes phrase sets from
                    # params; request.texts exists only for the shared task and
                    # persistence pipeline.  Do not drop the public primary
                    # field merely because it is excluded from generic params.
                    effective_params["cluster_phrase_sets"] = phrase_sets
            return SemanticRequest(texts=texts, params=effective_params, meta={"source": payload.get("input_type", "texts")})

        _item = group[0]
        _text = _item.text
        source_pdf_path = None  # 原始PDF路径：light取文0结果时回退mineru重抽用（双栏sort拆句/layout漏段）
        if _item.source.get("is_path"):
            # 路径透传(PATH_PASSTHROUGH_TOOLS)：延迟到此处解析该篇 PDF，让
            # mineru(GPU, PageBudgetPool 控制) 与它篇 LLM 处理(GLM) 并行流水线。
            from pathlib import Path
            from infrastructure.document_parser.upload_reader import extract_bytes
            from infrastructure.document_parser.mineru_api_client import _count_pages
            from infrastructure.document_parser.concurrency_pool import get_page_budget_pool
            _p = Path(_text)
            _content = _p.read_bytes()
            _name = _item.source.get("file_name") or _p.name
            try:
                if settings.should_use_light(contract.tool_id):
                    # PyMuPDF 毫秒级直抽，不耗 GPU，无需页数预算约束
                    source_pdf_path = str(_p) if _name.lower().endswith(".pdf") else None
                    _text = extract_bytes(_content, _name, light=True) or ""
                else:
                    _pages = _count_pages(_content) if _name.lower().endswith(".pdf") else 1
                    _pool = get_page_budget_pool()
                    _pool.acquire(_pages)
                    try:
                        _text = extract_bytes(_content, _name, light=False) or ""
                    finally:
                        _pool.release(_pages)
            except Exception as exc:
                if contract.tool_id.startswith("citation-"):
                    # 引用工具文件解析失败（损坏 PDF/mineru 不可用等）转业务可读提示，
                    # 由 _execute_group_once 兜底为失败项，全败时 _run_execute 升级为
                    # 42201 业务响应（不暴露底层报错，不报参数缺失类 422）。
                    # 2026-11-24 漏洞修复 V7③：异常原文含 /tmp 路径与内部细节，脱敏后再拼
                    raise ValueError(
                        f"文件解析失败，无法执行引用识别：{scrub_internal_details(str(exc))}。"
                        "请上传含文本层的 PDF/DOCX/TXT 文件（扫描版请先转为文字版）。"
                    ) from exc
                raise
            # 解析结果写回 item（2026-10-13 修复）：_result_payload 的
            # setdefault("text", group[0].text) 供 normalizer 做定位/摘要回填。
            # 此前懒解析后 item.text 仍是文件路径，基金语步等按 payload.text
            # 定位时拿到的是路径字符串 → start/end 全 None、章节回退失效。
            _item.text = _text
        text = self._backend_text(contract, _text, payload)
        effective_params = dict(params)
        if source_pdf_path:
            effective_params["_source_pdf_path"] = source_pdf_path
        if contract.tool_id.startswith("citation-"):
            context = group[0].source.get("citation_context")
            contexts_from_source = group[0].source.get("citation_contexts")
            metadata = group[0].source.get("citation_metadata")
            if contexts_from_source:
                # 批量文件：前端逐文件提取的引用句卡片（2026-10-18，信任卡片路径）
                effective_params["citation_sentence_and_context"] = contexts_from_source
            elif context:
                effective_params["citation_sentence_and_context"] = [context]
            elif str(payload.get("input_type") or "") in {"file", "files", "text", "texts"} \
                    and not effective_params.get("citation_sentence_and_context"):
                # 文件模式内置 PDF 完整解析链路：上传 PDF（路径透传延迟解析或直传文本）
                # 已得全文 → 定位引用标记 → 按文献编号拆分引用句（含局部子片段），
                # 自动填充 citation_sentence_and_context 后再执行识别；未发现引用标记时
                # 不填充，由引擎走全文抽取兜底（无引用返回空结果而非参数错误）。
                # 文本/批量文本模式同款自动派生（2026-11-10 测试用例 TC-223/248：
                # 合法全文文本输入此前被 422 要求 citation_sentence_and_context——
                # 该参数是内部派生字段，不该成为文本通道的必填入参）
                document_text = str(_text or "").strip()
                if not document_text and str(payload.get("input_type") or "") in {"file", "files"}:
                    raise ValueError(
                        "文件解析失败，无法执行引用识别：未能从上传文件提取文本。"
                        "请上传含文本层的 PDF/DOCX/TXT 文件（扫描版请先转为文字版）。"
                    )
                contexts = _extract_citation_contexts(document_text)
                if contexts:
                    effective_params["citation_sentence_and_context"] = contexts
            if metadata:
                effective_params["citation_metadata"] = [metadata] if isinstance(metadata, dict) else metadata
        return SemanticRequest(text=text, params=effective_params, meta=self._meta(payload))

    @staticmethod
    def _backend_text(contract: ToolContract, text: str, payload: Dict[str, Any]) -> str:
        if contract.tool_id in {"zh-classify", "en-classify", "domain-classify"}:
            if text.lstrip().startswith("{"):
                return text
            # 批量模式 document_title 为逐篇列表,不能当单字符串拼 JSON(list.strip 崩溃);
            # 逐篇题目由 _inputs 按 document_title[index] 映射到各条的 source.title
            _title = payload.get("title")
            _abstract = payload.get("abstract")
            _keywords = payload.get("keywords")
            _title = _title if isinstance(_title, str) else ""
            _abstract = _abstract if isinstance(_abstract, str) else ""
            _keywords = _keywords if isinstance(_keywords, list) else []
            if not (_title or _abstract or _keywords):
                return text
            return json.dumps({
                "title": _title,
                "abstract": _abstract or text,
                "keywords": _keywords,
            }, ensure_ascii=False)
        if not contract.collection_tool and text.lstrip().startswith("{"):
            try:
                document = json.loads(text)
            except (TypeError, ValueError):
                document = None
            if isinstance(document, dict):
                return str(
                    document.get("text") or document.get("content") or document.get("abstract")
                    or document.get("abstract_text") or text
                ).strip()
        return text

    @staticmethod
    def _single_text(contract: ToolContract, payload: Dict[str, Any]) -> str:
        if contract.tool_id in {"zh-classify", "en-classify", "domain-classify"}:
            raw = payload.get("text")
            # multipart 表单层 _parse_form_value 会把 JSON 样式的 text 字段解析成
            # dict——str(dict) 变单引号 repr，下游 paper JSON 解析（ch_name/keywords）
            # 必失败；还原为合法 JSON 字符串，自带关键词才能进分类/映射管线
            plain_text = (json.dumps(raw, ensure_ascii=False)
                          if isinstance(raw, (dict, list)) else str(raw or "")).strip()
            if plain_text:
                return plain_text
            if not (payload.get("title") or payload.get("abstract")):
                return ""
            return json.dumps({
                "title": payload.get("title", ""),
                "abstract": payload.get("abstract", ""),
                "keywords": payload.get("keywords") or [],
            }, ensure_ascii=False)
        return str(payload.get("text") or payload.get("abstract") or payload.get("content") or "").strip()

    @staticmethod
    def _document_text(document: Dict[str, Any]) -> str:
        raw_metadata = document.get("metadata_json") or {}
        if isinstance(raw_metadata, str):
            try:
                metadata = json.loads(raw_metadata)
            except (TypeError, ValueError):
                metadata = {}
        elif isinstance(raw_metadata, dict):
            metadata = raw_metadata
        else:
            metadata = {}

        content = (
            document.get("content")
            or document.get("text")
            or document.get("content_text")
            or document.get("abstract")
            or document.get("abstract_text")
            or ""
        )
        publication_date = (
            document.get("publication_date")
            or document.get("published_at")
            or metadata.get("publication_date")
            or metadata.get("published_at")
            or metadata.get("publication_year")
            or metadata.get("year")
        )
        if any(document.get(field) is not None for field in (
            "document_id", "id", "input_id", "title", "keywords", "publication_date", "published_at", "metadata_json",
        )):
            return json.dumps({
                "document_id": document.get("document_id") or document.get("id") or document.get("input_id"),
                "title": document.get("title") or metadata.get("title") or "",
                "abstract": document.get("abstract") or document.get("abstract_text") or metadata.get("abstract") or "",
                "text": document.get("text") or document.get("content") or document.get("content_text") or "",
                "keywords": document.get("keywords") or metadata.get("keywords") or [],
                "authors": document.get("authors") or metadata.get("authors") or [],
                "institutions": document.get("institutions") or metadata.get("institutions") or [],
                "source": document.get("source") or metadata.get("source") or metadata.get("venue") or "",
                "doi": document.get("doi") or metadata.get("doi") or "",
                "published_at": document.get("published_at") or metadata.get("published_at"),
                "publication_date": publication_date,
                "full_text": document.get("full_text") or document.get("content_text") or metadata.get("full_text") or "",
            }, ensure_ascii=False)
        return str(content).strip()

    def _fetch_resource_from_url(self, url: str, field: str):
        """下载资源 URL → 落盘 runtime/semantic_resources → 返回 upload 型资源行。

        限制：http/https、≤10MB、.json 后缀（资源体系仅支持 JSON）——下载后立即
        走 inspect 归一化（含必要字段探测与 LLM 重构兜底），失败返回 None。
        """
        import hashlib as _hl
        import urllib.request as _ur
        if not url.lower().startswith(("http://", "https://")):
            return None
        try:
            with _ur.urlopen(url, timeout=30) as resp:  # noqa: S310 - 用户指定 URL
                content = resp.read(int(10 * 1024 * 1024) + 1)
        except Exception as _exc:  # noqa: BLE001
            logger.warning("resource_url 下载失败 %s: %s", url[:120], _exc)
            return None
        if len(content) > 10 * 1024 * 1024 or not content:
            return None
        digest = _hl.sha256(content).hexdigest()
        directory = settings.PROJECT_ROOT / "runtime" / "semantic_resources"
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f"url_{digest[:16]}_{field}.json"
        path.write_bytes(content)
        return {
            "id": f"urlres_{digest[:12]}",
            "resource_key": field,
            "name": url.rsplit("/", 1)[-1][:80] or "resource.json",
            "source_type": "upload",  # URL 拉取的资源在消费端语义=用户上传
            "storage_uri": path.as_posix(),
            "content_hash": digest,
            "status": "current",
        }

    def _inspect_user_resource_file(self, field: str, resource: Dict[str, Any]) -> None:
        """用户指定资源统一预检（公共归一化层，全部工具共用）。

        - 内置(bundled)资源跳过（量大且为已知标准结构，也避免重复读 11.7 万行 gold）；
        - 仅处理 .json 文件：CSV/JSONL/TXT 不在归一化改造范围；
        - JSON 损坏 / 归一化后有效条目为 0 → ResourceParseError(ValueError)，
          由 execute 的既有 ValueError 出口返回 42201 业务信封（前端直接展示）；
        - 成功则按路径注册归一化行，业务消费端经 normalized_rows_for 取同一份结构。
        """
        if str(resource.get("source_type") or "") == "bundled":
            return
        from infrastructure.resources.normalize import (
            ROW_FIELD_CONFIG, ResourceParseError, inspect_user_resource, resource_path,
        )
        path = resource_path(str(resource.get("storage_uri") or ""), settings.PROJECT_ROOT)
        if path is None or path.suffix.lower() != ".json":
            return
        try:
            inspect_user_resource(path, field=field)
        except ResourceParseError:
            # 必要字段准入探测（2026-09-15 用户定调）：语法可解析但缺必要字段
            # （含中文别名）→ 无重构价值，不调大模型，报错指明缺什么
            from infrastructure.resources.normalize import probe_required_fields
            try:
                _raw = path.read_text(encoding="utf-8-sig", errors="replace")[:20000]
            except OSError:
                _raw = ""
            _probe = probe_required_fields(_raw, field=field)
            if _probe["parse_ok"] and _probe["must_missing"]:
                raise ResourceParseError(
                    f"资源缺少必要字段，无法自动整理：{ROW_FIELD_CONFIG.get(field, {}).get('label') or field} "
                    f"需要每行包含 {'；'.join(_probe['must_missing'])}。"
                    f"请补充必要字段后重新上传。"
                ) from None
            # LLM 容错层（2026-09-05 用户定调，全功能点兜底）：规则归一失败
            # （JSON 损坏/0 有效条目/字段不合规）时，用 GLM 把任意结构重构成该
            # 字段的标准 JSON 后复检；重构失败维持原报错（42201 业务信封）。
            if not self._llm_adapt_resource_file(field, path):
                raise
            inspect_user_resource(path, field=field)

    def _llm_adapt_resource_file(self, field: str, path) -> bool:
        """LLM 结构化适配：任意格式 → 字段标准结构。成功重写原文件并返回 True。"""
        from infrastructure.resources.normalize import ROW_FIELD_CONFIG
        try:
            raw = path.read_text(encoding="utf-8", errors="replace")[:20000]
        except OSError:
            return False
        cfg = ROW_FIELD_CONFIG.get(field) or {}
        label = cfg.get("label") or field
        expect = cfg.get("expect") or "JSON 数组，每条为符合该资源字段含义的对象"
        sysp = (
            "你是数据格式转换专家。用户上传的 JSON 不符合目标字段的标准结构，"
            f"请把它完整重构为标准结构。\n目标字段：{label}\n期望结构：{expect}\n"
            "要求：保留全部原始信息不得丢弃条目；字段名用英文标准 key；值保持原文语言；"
            "中文 key（如 标准词/变体/题名/摘要）必须映射到对应英文标准 key。"
            "只输出 JSON 数组本身，不要任何解释或代码块标记。"
        )
        try:
            out = self.semantic_service._glm.chat_json(
                sysp, mark_untrusted("用户上传内容：\n" + raw), timeout=90.0, temperature=0.0)
        except Exception:  # noqa: BLE001 - LLM 不可用/失败 → 维持规则层报错
            logger.warning("资源 LLM 容错重构调用失败: %s", path.name, exc_info=True)
            return False
        rows = out.get("data", out) if isinstance(out, dict) else out
        if not isinstance(rows, list) or not rows:
            return False
        path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        logger.info("资源已由 LLM 容错层重构: %s (字段=%s, %d 条)", path.name, field, len(rows))
        return True

    def _dictionary_terms_from_upload(self, dictionary: Dict[str, Any]) -> list:
        """用户词典文件 → 术语列表（规则解析 4 格式；复杂结构 LLM 兜底抽取）。

        文件内容来自 _store_uploaded_resource 并入的 text_content（文本类）或
        storage_uri 落盘文件（xlsx 等二进制）。规则解析产出 <2 条或结构复杂
        （嵌套对象/中英混合 key）时，用 GLM 从内容中抽取术语列表兜底。
        """
        import csv as _csv
        import io as _io

        def _llm_extract(content: str) -> list:
            try:
                out = self.semantic_service._glm.chat_json(
                    "你是术语抽取器。从用户上传的词典文件内容中抽取全部术语，"
                    "输出 JSON：{\"data\": [\"术语1\", \"术语2\", ...]}。"
                    "要求：保留原文语言不翻译；去重；跳过表头/编号/权重等非术语字段。",
                    mark_untrusted("文件内容：\n" + content[:20000]), timeout=60.0, temperature=0.0)
                rows = out.get("data", out) if isinstance(out, dict) else out
                return [str(t).strip() for t in rows if str(t).strip()] if isinstance(rows, list) else []
            except Exception:  # noqa: BLE001
                return []

        content = str(dictionary.get("text_content") or "")
        fname = str(dictionary.get("file_name") or "").lower()
        terms: list = []
        if fname.endswith(".json") and content:
            try:
                data = json.loads(content)
                rows = data if isinstance(data, list) else (
                    next((v for v in data.values() if isinstance(v, list)), []) if isinstance(data, dict) else [])
                for r in rows:
                    if isinstance(r, str) and r.strip():
                        terms.append(r.strip())
                    elif isinstance(r, dict):
                        t = r.get("term") or r.get("术语") or r.get("word") or r.get("name")
                        if t:
                            terms.append(str(t).strip())
            except (ValueError, TypeError):
                pass
        elif fname.endswith(".txt") and content:
            terms = [line.strip() for line in content.splitlines() if line.strip()]
        elif fname.endswith(".csv") and content:
            try:
                for row in _csv.reader(_io.StringIO(content)):
                    if row and row[0].strip() and not str(row[0]).strip().isdigit():
                        terms.append(row[0].strip())
            except _csv.Error:
                pass
        elif fname.endswith(".xlsx"):
            uri = str(dictionary.get("storage_uri") or "")
            if uri:
                from pathlib import Path as _P
                xp = _P(uri.removeprefix("project://")) if uri.startswith("project://") else _P(uri)
                try:
                    import openpyxl
                    wb = openpyxl.load_workbook(xp, read_only=True, data_only=True)
                    ws = wb.worksheets[0]
                    for row in ws.iter_rows(values_only=True):
                        if row and row[0] is not None and str(row[0]).strip():
                            terms.append(str(row[0]).strip())
                except Exception:  # noqa: BLE001
                    pass
        # 去重；不足 2 条（解析失败/结构复杂）→ LLM 兜底
        terms = list(dict.fromkeys(terms))
        if len(terms) < 2 and content:
            llm_terms = _llm_extract(content)
            if len(llm_terms) >= len(terms):
                terms = list(dict.fromkeys(llm_terms))
        return terms

    def _parameters(self, contract: ToolContract, payload: Dict[str, Any]) -> Dict[str, Any]:
        excluded = {
            "input_type", "text", "texts", "title", "abstract", "keywords", "documents", "file", "files",
            "async", "rerun_from_task_id", "upstream_entity_record_id", "upstream_dependency_record_id",
            "cluster_task_id", "collection_id", "source_mode", "document_set",
        }
        excluded.update(PRIMARY_TEXT_FIELDS.values())
        excluded.update({"document_title", "scientific_document_full_text"})
        params = {key: value for key, value in payload.items() if key not in excluded and value is not None}
        resolved_resources: Dict[str, Any] = {}
        # 深度聚类的训练样本/人工标注类目是可选锚点资源（v3 语步级锚点引导）：
        # 用户上传时内部提取语步做类目档案引导分组；默认（内置/不选）纯 v3 自由分组
        resource_fields = set(SEMANTIC_RESOURCE_FIELDS)
        if contract.tool_id == "deep-cluster":
            resource_fields.update({"training_samples", "manually_labeled_category_data"})
        for field in resource_fields:
            descriptor = payload.get(field)
            if not isinstance(descriptor, dict):
                continue
            # 资源地址直传（2026-09-16 用户定调：API 集成方的资源在自己服务器上，
            # 直接给 URL 一跳到位，无需先上传换 id）。下载落盘后走与上传资源完全
            # 相同的归一化/预检/消费链路；resource_id（库内引用）与 multipart 内联
            # 仍并行支持，URL 优先。
            _rurl = str(descriptor.get("resource_url") or "").strip()
            if _rurl:
                resource = self._fetch_resource_from_url(_rurl, field)
                if resource is None:
                    raise ValueError(f"{field} 的 resource_url 下载或校验失败：{_rurl[:120]}")
                self._inspect_user_resource_file(field, resource)
                resolved_resources[field] = resource
                continue
            if not descriptor.get("resource_id"):
                continue
            resource = self.resource_repository.get_semantic_resource(str(descriptor["resource_id"]))
            if resource:
                # 用户指定资源统一预检：JSON 解码 + 结构归一化 + 零有效条目兜底。
                # 失败抛 ResourceParseError(ValueError) → execute 统一 42201 业务信封，
                # 杜绝"上传成功但解析 0 条、静默回退内置"（内置 bundled 资源跳过）。
                self._inspect_user_resource_file(field, resource)
                resolved_resources[field] = resource
        if resolved_resources:
            params["resolved_resources"] = resolved_resources
        # zh-keyword 前端发送 domain_terminology_dictionary（Vue 公共字段名），后端
        # 历史上只认 dictionary_id / custom_dictionary——字段名不匹配导致用户词典
        # 完全不生效（custom_dictionary_hit 恒为 false）。此处归一成既有两条路径。
        if contract.tool_id in {"zh-keyword", "en-keyword"}:
            dtd = payload.get("domain_terminology_dictionary")
            if isinstance(dtd, dict):
                dtd_mode = str(dtd.get("use_mode") or dtd.get("source") or "").strip()
                if dtd_mode == "saved" and dtd.get("resource_id"):
                    payload.setdefault("dictionary_id", dtd.get("resource_id"))
                elif dtd_mode == "custom":
                    custom_terms = list(dtd.get("terms") or [])
                    # 词典文件接线（2026-09-05）：解析上传文件（规则 4 格式 + LLM 兜底抽取）。
                    # 2026-10-13 修复：手填术语与文件术语是并集而非二选一——此前手填
                    # 非空就永不解析文件，用户同时提供两者时文件词条被静默丢弃
                    if dtd.get("text_content") or dtd.get("storage_uri"):
                        parsed = self._dictionary_terms_from_upload(dtd)
                        if parsed:
                            custom_terms = list(dict.fromkeys(
                                [str(t).strip() for t in custom_terms + parsed if str(t).strip()]))
                    payload.setdefault("custom_dictionary", {
                        "dictionary_name": dtd.get("dictionary_name") or dtd.get("name"),
                        "weight_boost": dtd.get("weight_boost", 0.08),
                        "terms": custom_terms,
                        # 上传的词典文件：_store_uploaded_resource 的 descriptor 顶层带
                        # text_content（解码后的文件内容），交由下方 text_content 解析
                        "text_content": str(dtd.get("text_content") or ""),
                    })
        if contract.tool_id in {"zh-keyword", "en-keyword"} and payload.get("dictionary_id"):
            selected = self.resource_repository.get_dictionary(
                str(payload["dictionary_id"]),
                int(payload["dictionary_version"]) if payload.get("dictionary_version") else None,
            )
            if not selected:
                raise ValueError("用户词典或指定版本不存在")
            expected_language = "en" if contract.tool_id == "en-keyword" else "zh"
            if str(selected.get("language") or "").lower() != expected_language:
                raise ValueError(f"当前关键词工具只能使用 {expected_language} 词典")
            params["custom_dictionary"] = {
                "id": selected["id"],
                "version_id": selected["version_id"],
                "version": selected["version"],
                "name": selected["name"],
                "weight_boost": selected["weight_boost"],
                "terms": selected["terms"],
            }
        elif contract.tool_id == "zh-keyword" and isinstance(payload.get("custom_dictionary"), dict):
            custom = dict(payload["custom_dictionary"])
            # 2026-10-13 修复：手填术语与上传文件术语取并集（此前手填非空就跳过
            # 文件解析，两者同传时文件词条被静默丢弃），去重后建词典
            terms = [str(t).strip() for t in (custom.get("terms") or []) if str(t).strip()]
            if custom.get("text_content"):
                raw_text = str(custom["text_content"])
                file_terms: list = []
                try:
                    decoded = json.loads(raw_text)
                    if isinstance(decoded, list):
                        file_terms = decoded
                    elif isinstance(decoded, dict):
                        # 领域术语资源嵌套格式：{domain_term_resource:{领域:{term_list,base_weight}}, general_sci_term}
                        file_terms = _extract_domain_term_entries(decoded) or decoded.get("terms") or []
                except json.JSONDecodeError:
                    file_terms = [item.strip() for item in re.split(r"[\r\n,，;；]+", raw_text) if item.strip()]
                terms = list(dict.fromkeys(terms + [str(t).strip() for t in file_terms if str(t).strip()]))
            if terms:
                created = self.resource_repository.create_dictionary(
                    settings.DEFAULT_WORKSPACE_ID,
                    {
                        "name": custom.get("dictionary_name") or custom.get("name") or f"用户自定义领域词典_{datetime.now().strftime('%Y%m%d_%H%M')}",
                        "language": "zh",
                        "weight_boost": custom.get("weight_boost", 0.08),
                        "terms": terms,
                    },
                )
                selected = self.resource_repository.get_dictionary(created["id"], created["version"])
                params["custom_dictionary"] = {
                    "id": selected["id"], "version_id": selected["version_id"],
                    "version": selected["version"], "name": selected["name"],
                    "weight_boost": selected["weight_boost"], "terms": selected["terms"],
                }
        if contract.tool_id == "domain-classify":
            domain = str(payload.get("domain") or "")
            params["domain_code"] = DOMAIN_CODE_MAP.get(domain, domain)
        if contract.tool_id in {"en-abstract-move", "en-keyword", "en-classify"}:
            params.setdefault("lang", "en")
        if contract.tool_id == "deep-cluster":
            params["cluster_axis"] = "technical" if payload.get("cluster_dimension", "technology") == "technology" else "application"
        if contract.tool_id == "cluster-label":
            params["cluster_axis"] = "technical" if payload.get("cluster_dimension", "technology") == "technology" else "application"
        return params

    @staticmethod
    def _meta(payload: Dict[str, Any]) -> Dict[str, str]:
        return {"domain": str(payload.get("domain") or payload.get("discipline") or "auto")}

    def _derive_citation_inputs(self, payload: Dict[str, Any]) -> None:
        """引用工具文本模式自动派生：文献文本 + 参考文献条目 → 其余全部参数。

        用户只需提供 scientific_document_full_text（文献文本）与 reference_entries
        （参考文献条目原文，粘贴或上传）。派生：
        ① 引用句及上下文（正则定位 [n] 标记句 + 前后句）
        ② 被引文献元数据（GLM 解析条目 → 作者/题名/年份/来源/DOI）
        ③ 标记号 ↔ 条目序号匹配（citation_id = cite-<n>）
        已手动提供 citation_sentence_and_context 时不覆盖（高级路径保留）。
        """
        if payload.get("citation_sentence_and_context"):
            return
        document_text = str(
            payload.get("scientific_document_full_text") or payload.get("text") or ""
        ).strip()
        if not document_text:
            return  # 无文献文本：回落手动输入校验
        contexts = _extract_citation_contexts(document_text)
        if not contexts:
            raise ValueError(
                "未能从文献文本中定位引用句（未发现 [n] 形式的引用标记）；"
                "请确认文本包含引用标记，或手动提供引用句及上下文"
            )
        # 元数据取用优先级：用户已补充的 citation_metadata > 参考文献条目解析 >
        # 留空降级（2026-09-15 用户定调：参考文献条目选填——不填不报错，功能
        # 照常；填了解析为被引文献元数据，作为意图/情感判定的辅助因素）
        metadata = payload.get("citation_metadata")
        if not (isinstance(metadata, list) and metadata):
            entries_raw = payload.get("reference_entries")
            if isinstance(entries_raw, dict):  # 文件上传场景 {file_name, text_content}
                entries_raw = entries_raw.get("text_content") or entries_raw.get("content") or ""
            entries_raw = str(entries_raw or "").strip()
            if entries_raw:
                metadata = _parse_reference_entries(entries_raw)
                if metadata:
                    payload["citation_metadata"] = metadata
                else:
                    logger.warning("参考文献条目解析失败（降级为无元数据辅助，不阻断）")
        # 引用句按标记号匹配元数据；未匹配到条目的引用句仍保留（元数据留空由引擎降级）
        ref_indexes = {m.get("reference_index") for m in payload.get("citation_metadata") or []
                       if isinstance(m, dict) and m.get("reference_index")}
        for ctx in contexts:
            nums = ctx.pop("_marker_nums", None) or []
            seq = ctx.pop("_card_index", None)
            ctx["citation_id"] = f"cite-{nums[0]}" if nums else f"cite-{seq or 0}"
            ctx["matched_reference"] = any(n in ref_indexes for n in nums) if ref_indexes else None
        payload["citation_sentence_and_context"] = contexts

    def _payload_error(self, contract: ToolContract, payload: Dict[str, Any]) -> Optional[str]:
        # 在线测试中的手工文本统一限制为 8000 个清洗后字符。
        # 文件和数据库集合不走这里，仍可保留全文并由各算法分段处理。
        candidates: List[tuple[str, Any]] = []
        for field in ("text", "abstract", "content"):
            if payload.get(field) is not None:
                candidates.append((field, payload.get(field)))
        for collection_name in ("document_set", "documents", "texts"):
            documents = payload.get(collection_name)
            if not isinstance(documents, list):
                continue
            for index, document in enumerate(documents):
                if isinstance(document, dict):
                    identifier = str(document.get("id") or document.get("input_id") or f"第{index + 1}条文本")
                    for field in ("text", "abstract", "content"):
                        if document.get(field) is not None:
                            candidates.append((f"{identifier} 的 {field}", document.get(field)))
                elif document is not None:
                    candidates.append((f"第{index + 1}条文本", document))
        for label, value in candidates:
            cleaned = re.sub(r"\s+", " ", str(value or "")).strip()
            if len(cleaned) > 8000:
                return f"{label} 清洗后不能超过8000个字符"
        for field in ("minimum_confidence", "difference_threshold", "distinctiveness_threshold"):
            if payload.get(field) is not None:
                try:
                    value = float(payload[field])
                except (TypeError, ValueError):
                    return f"{field} 必须是数值"
                if not 0 <= value <= 1:
                    return f"{field} 必须在 0—1 之间"
        # 展示字段 HTML 标签校验（2026-11-24 漏洞修复 V2 第 1 档）：
        # document_metadata 标题会进聚类结果/共享下拉/导出，词典名同样回显——
        # 报告实测 <img onerror> payload 原样入库，入库前直接拒绝。
        from application.service.input_hygiene import contains_html_tag, html_tag_error
        metadata_rows = payload.get("document_metadata")
        if isinstance(metadata_rows, list):
            for index, meta in enumerate(metadata_rows):
                if isinstance(meta, dict) and contains_html_tag(meta.get("title")):
                    return html_tag_error(f"document_metadata 第 {index + 1} 条的 title")
        dictionary_meta = payload.get("domain_terminology_dictionary")
        if isinstance(dictionary_meta, dict) and contains_html_tag(dictionary_meta.get("name")):
            return html_tag_error("词典名称")
        custom_dictionary = payload.get("custom_dictionary")
        if isinstance(custom_dictionary, dict):
            try:
                weight_boost = float(custom_dictionary.get("weight_boost", 0))
            except (TypeError, ValueError):
                return "用户词典 weight_boost 必须是数值"
            if not 0 <= weight_boost <= 0.5:
                return "用户词典 weight_boost 必须在 0—0.5 之间"
        try:
            minimum_keywords = int(payload.get("min_keywords", 5) or 5)
            maximum_keywords = int(payload.get("max_keywords", 8) or 8)
        except (TypeError, ValueError):
            return "min_keywords 和 max_keywords 必须是整数"
        if minimum_keywords < 1 or maximum_keywords < minimum_keywords or maximum_keywords > 50:
            return "关键词数量必须满足 1 ≤ min_keywords ≤ max_keywords ≤ 50"
        if contract.tool_id == "cluster-label":
            if not payload.get("cluster_phrase_sets") and not payload.get("cluster_task_id"):
                return "聚类标签生成必须提供深度聚类输出的类簇短语集合"
            # 元素结构校验（2026-11-24 漏洞修复）：字符串元素此前穿透到引擎层
            # 以 `'str' object has no attribute 'get'` 裸异常回显；现在入口即拒。
            _phrase_sets = payload.get("cluster_phrase_sets")
            if isinstance(_phrase_sets, list) and not all(isinstance(item, dict) for item in _phrase_sets):
                return "cluster_phrase_sets 每一项必须是对象（簇结构），不能是字符串或数字"
            try:
                minimum_length = int(payload.get("label_length_min", 1) or 1)
                maximum_length = int(payload.get("label_length_max", 12) or 12)
            except (TypeError, ValueError):
                return "label_length_min 和 label_length_max 必须是整数"
            if minimum_length < 1 or maximum_length < minimum_length or maximum_length > 100:
                return "标签长度必须满足 1 ≤ label_length_min ≤ label_length_max ≤ 100"
        # domain-classify 领域不再必填（2026-09-16 用户定调：删除手选下拉，
        # 留空由引擎 LLM 自动判断，判断范围固定在 34 个专业领域内）
        for field in REQUIRED_RESOURCE_FIELDS.get(contract.tool_id, ()):
            descriptor = payload.get(field)
            # 内置模式（2026-09-06 定调）：不提交该资源字段 = 使用系统预置资源，
            # 消费端均有内置回退；仅当显式携带 descriptor 时才校验来源与内容
            if descriptor is None:
                continue
            if not isinstance(descriptor, dict):
                return f"{field} 资源格式不正确"
            if str(descriptor.get("resource_url") or "").strip():
                continue  # 资源地址直传形态：由 _parameters 下载+预检，此处跳过
            source = str(descriptor.get("source") or "database")
            if source == "database":
                resource_id = str(descriptor.get("resource_id") or "")
                if not resource_id:
                    return f"{field} 未选择数据库资源"
                resource = self.resource_repository.get_semantic_resource(resource_id)
                if not resource or resource.get("resource_key") != field or resource.get("status") != "current":
                    return f"{field} 所选资源不存在、类型不匹配或不是当前资源"
            elif source == "upload":
                if not (descriptor.get("file_name") or descriptor.get("file") or descriptor.get("storage_uri")):
                    return f"{field} 已选择上传方式，但没有上传资源文件"
            else:
                return f"{field} 的资源来源必须是 database 或 upload"
        if contract.tool_id.startswith("citation-"):
            contexts = payload.get("citation_sentence_and_context")
            metadata = payload.get("citation_metadata")
            if payload.get("input_type") in {"text", "texts"}:
                # 全文文本输入豁免必填校验（2026-11-10 测试用例 TC-223/248：文档
                # 规定批量文本字段 scientific_document_full_text 直传全文即可，
                # 引用句由 _semantic_request 从全文自动派生——必填校验只针对
                # 手动逐条卡片输入（payload 里无任何全文字段时）
                _has_full_text = any(
                    str(payload.get(_fk) or "").strip()
                    for _fk in ("scientific_document_full_text", "text", "abstract", "content")
                    if isinstance(payload.get(_fk), str)
                ) or isinstance(payload.get("scientific_document_full_text"), list) \
                  or (isinstance(payload.get("texts"), list) and bool(payload.get("texts")))
                if not _has_full_text and (not isinstance(contexts, list) or not contexts):
                    return "citation_sentence_and_context 为必填项；文本输入必须提供引用句及其上下文"
                for index, item in enumerate(contexts or []):
                    if not isinstance(item, dict) or not str(item.get("citation_sentence") or "").strip():
                        return f"第 {index + 1} 条引用数据缺少引用句文本"
                    if not str(item.get("previous_context") or "").strip() or not str(item.get("next_context") or "").strip():
                        return f"第 {index + 1} 条引用数据必须同时提供引用句上文和下文"
                # 被引文献元数据选填（2026-09-15 用户定调）：不填不报错，引擎降级；
                # 填了作为意图/情感判定的辅助因素
        if contract.tool_id == "deep-cluster":
            documents = payload.get("documents") or []
            metadata = payload.get("document_metadata")
            if payload.get("input_type") == "texts":
                if not isinstance(metadata, list) or len(metadata) != len(documents):
                    return "document_metadata 必须与科技文献文本逐篇对应"
                for index, item in enumerate(metadata):
                    # 文献编号认 id 别名（前端历史版本/第三方调用可能发 id）。
                    # 发表时间选填（2026-10-11 用户定稿：趋势分析只统计填了年份的
                    # 文献，不填不报错、不参与趋势）
                    if not isinstance(item, dict) or not str(item.get("document_id") or item.get("id") or "").strip() or not str(item.get("title") or "").strip():
                        return f"第 {index + 1} 篇文献的文献编号和题名为必填项"
                    _pub = str(item.get("publication_date") or "").strip()
                    if _pub and _pub > _today_str():
                        return f"第 {index + 1} 篇文献的发表时间不能晚于今天"
        if contract.tool_id == "structured-review":
            if not str(payload.get("topic_or_keywords") or "").strip():
                return "topic_or_keywords 为必填项"
            if payload.get("input_type") == "texts":
                documents = payload.get("document_set") or []
                metadata = payload.get("document_metadata")
                if not isinstance(metadata, list) or len(metadata) != len(documents):
                    return "document_metadata 必须与文献集逐篇对应"
                for index, item in enumerate(metadata):
                    if not isinstance(item, dict) or not str(item.get("title") or "").strip():
                        return f"第 {index + 1} 篇文献的题名为必填项"
        if payload.get("input_type") == "upstream_records" and not payload.get("upstream_entity_record_id"):
            return "实体关系识别必须选择一条已完成的命名实体识别记录"
        return None

    @staticmethod
    def _cluster_count_error(value: Any, item_count: int) -> Optional[str]:
        """深度聚类 cluster_count 预检：最低 1、最大类簇数量必须小于输入文献数。

        auto 语义（None/""/"auto"/0）与 ``deep_clustering_service._optional_cluster_count``
        保持一致；非法值返回错误消息，合法返回 None。
        """
        if value in (None, "", "auto", 0, "0"):
            return None
        try:
            parsed = float(value)  # noqa: PLW2904 - 先按数值解析再验整数
        except (TypeError, ValueError):
            return "cluster_count 必须为整数或 auto。"
        if not parsed.is_integer():
            return "cluster_count 必须为整数或 auto。"
        parsed = int(parsed)
        if parsed < 1:
            return "cluster_count 必须大于等于 1。"
        if item_count > 1 and parsed > item_count:
            return f"cluster_count 不能超过输入文献数量（当前 {item_count} 篇，最大 {item_count}）。"
        return None

    @staticmethod
    def _usable_upstream_text(text: Any) -> str:
        """上游原文可用性校验：空或纯文件路径（旧路径透传项）返回空串。

        /files/parse 架构下 NER 任务项存的是解析后全文，直接可用；旧架构存的
        是临时文件路径，relation 阶段多半已失效——路径仍存在则现场重抽文本
        （PyMuPDF 毫秒级），不存在则返回空，由调用方回落实体组装。
        """
        t = str(text or "").strip()
        if not t:
            return ""
        if t.lower().endswith((".pdf", ".docx", ".txt", ".md", ".xlsx")):
            import os as _os
            # 路径遍历防护（2026-12-18 扫描高危 ISSUE-0007 修复）：t 来自上游
            # 历史记录 payload，若为攻击者构造的任意路径（/etc/... ）此前会被
            # 直接 open 读取。只允许项目内受控目录（runtime 上传/导出/output），
            # 其余路径拒绝重抽（回落实体组装，不报错不读盘）。
            from config.settings import settings as _st
            from pathlib import Path as _Path
            import re as _re_path
            # 2026-12-29 复扫根治（SR-407）：字符白名单过滤（仅路径合法字符）+
            # resolve 规范化 + is_relative_to 白名单，全部内联于 open 同函数；
            # open 只用校验后的规范化路径 _real（不再回用原始 t）
            _cleaned = _re_path.sub(r"[^A-Za-z0-9_\-./:\u4e00-\u9fff]", "", t)
            _real = _Path(_cleaned).expanduser().resolve()
            _allowed_roots = tuple(
                (_st.PROJECT_ROOT / sub).resolve() for sub in ("output", "runtime"))
            if not any(_real == r or _real.is_relative_to(r) for r in _allowed_roots):
                logger.warning("上游路径重抽被拒绝（越界路径）：%s",
                               _re_path.sub(r"[\x00-\x1f]", " ", str(t))[:120])  # 内联净化（SR-407 ISSUE-0087）
                return ""
            if not _os.path.exists(_real):
                return ""
            try:
                from infrastructure.document_parser.upload_reader import extract_bytes as _eb
                with open(_real, "rb") as _f:
                    return str(_eb(_f.read(), _os.path.basename(t)) or "").strip()
            except Exception:  # noqa: BLE001  重抽失败（损坏/格式异常）→ 回落实体组装
                return ""
        return t

    def _text_from_upstream(self, payload: Dict[str, Any]) -> str:
        for key in ("upstream_entity_record_id", "upstream_dependency_record_id"):
            record_id = str(payload.get(key) or "")
            if not record_id:
                continue
            record = self.repository.get_result(record_id)
            if not record:
                continue
            # ① 优先复用上游 NER 的语境片段（2026-09-11 用户定稿：关系抽取输入=
            # 上游实体的语境片段/关联上下文——通用实体识别的语境片段、科研/专业
            # 领域 NER 的关联上下文，均为 entities[].context；组装修见
            # _compose_entity_context。取代 2026-09-08 的"基于原文"旧契约。
            # 仅当至少一个实体带 context 时才走组装（无语境片段的裸实体列表
            # 对关系抽取无语境支撑，回退②原文）
            _res = record.get("result") or {}
            _ents = _res.get("entities") or _res.get("entity_results") or []
            _has_ctx = isinstance(_ents, list) and any(
                isinstance(_e, dict) and str(_e.get("context") or "").strip() for _e in _ents)
            if _has_ctx:
                _composed = self._compose_entity_context(_ents)
                if _composed:
                    return _composed
            # ② 语境片段不可用（老记录无 context/无实体）→ 回退上游原文。
            item = self.repository.get_task_item(str(record.get("task_item_id") or ""))
            item_text = self._usable_upstream_text(self._text_from_task_item(item))
            if not item_text:
                task = self.repository.get_task(record["task_id"]) if record.get("task_id") else None
                if task:
                    source = task.get("request_payload") or {}
                    item_index = item.get("input_index") if item else None
                    item_text = self._usable_upstream_text(
                        self._text_from_task_payload(source, item_index, str(task.get("tool_id") or "")))
                    if not item_text:
                        text = source.get("text") or source.get("abstract")
                        if not text:
                            public_field = PRIMARY_TEXT_FIELDS.get(str(task.get("tool_id") or ""))
                            text = source.get(public_field) if public_field else None
                        item_text = self._usable_upstream_text(text)
                        if not item_text:
                            texts = source.get("texts")
                            if isinstance(texts, list) and texts:
                                first = texts[0]
                                item_text = self._usable_upstream_text(
                                    self._document_text(first) if isinstance(first, dict) else str(first))
            if item_text:
                return item_text
        raise ValueError("上游历史记录不存在，或未保存可复用的原始文本")

    @staticmethod
    def _compose_entity_context(ents: List[Dict[str, Any]]) -> str:
        """把上游 NER 已识别实体组装成关系抽取输入文本。

        上游 NER 的原始全文多为 PDF 临时路径，relation 阶段常已失效且 NER 未
        持久化全文，故复用已识别实体 + 各实体语境句子送 LLM 抽关系；跨句关系
        可能漏，宁缺毋滥（符合抽取召回阈值原则）。
        """
        ent_lines: List[str] = []
        seen_ctx: List[str] = []
        _seen = set()
        for _i, _e in enumerate(ents, 1):
            if not isinstance(_e, dict):
                continue
            _txt = str(_e.get("text") or "").strip()
            if not _txt:
                continue
            _typ = str(_e.get("type") or "").strip()
            _line = f"[{_i}] {_txt}"
            if _typ:
                _line += f"（{_typ}）"
            ent_lines.append(_line)
            _ctx = str(_e.get("context") or "").strip()
            if _ctx and _ctx not in _seen:
                _seen.add(_ctx)
                seen_ctx.append(_ctx)
        if not ent_lines:
            return ""
        _parts = [f"上游命名实体识别已完成，共识别 {len(ent_lines)} 个实体：",
                  "\n".join(ent_lines)]
        if seen_ctx:
            _parts.append("\n实体出现的语境句子（去重）：")
            _parts.append("\n".join(f"S{_j}: {_c}" for _j, _c in enumerate(seen_ctx, 1)))
        _parts.append(
            "\n\n请基于以上已识别实体及其语境句子，抽取实体之间的语义关系三元组 "
            "(头实体, 关系, 尾实体)。关系如治疗/抑制/使用/属于/任职于/应用于等；"
            "同一语境句中共现且存在语义关系的实体优先抽取；关系须语境可支撑，不得臆造。"
        )
        return "\n".join(_parts)

    @classmethod
    def _text_from_task_item(cls, item: Optional[Dict[str, Any]]) -> str:
        if not item:
            return ""
        source = item.get("source") if isinstance(item.get("source"), dict) else {}
        for key in ("text", "content", "content_text", "abstract", "abstract_text"):
            if str(source.get(key) or "").strip():
                return str(source[key]).strip()
        return ""

    @classmethod
    def _text_from_task_payload(cls, payload: Dict[str, Any], input_index: Any, tool_id: str = "") -> str:
        """Recover the matching batch member instead of silently using member zero."""
        if not isinstance(input_index, int):
            return ""
        for key in ("texts", "documents"):
            values = payload.get(key)
            if isinstance(values, list) and 0 <= input_index < len(values):
                value = values[input_index]
                if isinstance(value, dict):
                    for field in ("text", "content", "content_text", "abstract", "abstract_text"):
                        if str(value.get(field) or "").strip():
                            return str(value[field]).strip()
                    return cls._document_text(value)
                return str(value or "").strip()
        public_field = PRIMARY_TEXT_FIELDS.get(tool_id)
        values = payload.get(public_field) if public_field else None
        if isinstance(values, list) and 0 <= input_index < len(values):
            value = values[input_index]
            return cls._document_text(value) if isinstance(value, dict) else str(value or "").strip()
        return ""

    def cluster_set_options(self, workspace_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """聚类标签生成任务的簇 → 结构化综述"指定文献集"选项（簇名/时间/篇数）。

        每个已完成的标签生成任务展开为多个文献集（每簇一个）：id 为
        "{task_id}:{cluster_id}"，name 用簇推荐标签。综述按此 id 取簇内文献。
        按任务时间倒序全量返回（2026-09-06 用户定调：移除主题语义相似度
        过滤，研究主题不再影响文献集列表）。
        """
        workspace = workspace_id or settings.DEFAULT_WORKSPACE_ID
        options: List[Dict[str, Any]] = []
        tasks = [
            task for task in self.repository.list_tasks(workspace, limit=200)
            if task.get("tool_id") == "cluster-label" and task.get("status") == "succeeded"
        ][:limit]
        # 批量取各任务最新结果（替代逐任务 2 次往返 × 29 任务）
        task_ids = [summary["id"] for summary in tasks]
        latest_results, record_ids = self.repository.latest_results_batch(task_ids)
        for summary in tasks:
            result = (latest_results.get(summary["id"]) or {}).get("result") or {}
            _params = result.get("parameters") or {}
            # 自动模式（2026-10-20 再定稿）：不优化、无阈值闸门——模型结果即
            # 终稿，全部簇可入综述文献集；仅用户设定阈值的记录按阈值过滤
            _auto = str(_params.get("threshold_mode") or "") == "auto"
            threshold = float(_params.get("distinctiveness_threshold") or 0.75)
            # 2026-09-11 提速：旧版为每个标签任务拉取上游深度聚类任务的巨型
            # result_json（含语义投影向量）拼题名相似度文本——相似度过滤已于
            # 2026-09-06 移除，sim_text 返回前即被 pop，属纯死代码，删除后
            # 本接口从 3.5s 降至亚秒
            for item in result.get("labels") or []:
                if not isinstance(item, dict):
                    continue
                cluster_id = str(item.get("cluster_id") or "")
                # 必须达标才能通过（2026-10-20 用户定稿）：差异度 ≥ 阈值是簇进入
                # 综述文献集的唯一通行证——无人工确认放行通道；自动模式记录
                # 以模型结果为准，不设闸门
                passed = _auto or str(item.get("optimization_status") or "") == "passed" or (
                    isinstance(item.get("distinctiveness"), (int, float))
                    and float(item["distinctiveness"]) >= threshold)
                if not passed:
                    continue  # 未达标：不入文献集
                docs = item.get("linked_document_ids") or []
                name = str(item.get("recommended_label") or item.get("label") or cluster_id)
                options.append({
                    "id": f"{summary['id']}:{item.get('cluster_id')}",
                    "name": name,
                    "document_count": len(docs),
                    "created_at": summary.get("created_at"),
                    "source_tool": "聚类标签生成工具",
                })
        return sorted(options, key=lambda o: str(o.get("created_at") or ""), reverse=True)

    def _cluster_set_documents(self, set_id: str) -> List[Dict[str, Any]]:
        """"{task_id}:{cluster_id}" → 簇内文献（题名+文本）。

        簇成员取自标签生成结果 labels[].linked_document_ids；文献全文从标签任务
        的上游深度聚类任务（cluster_task_id）的请求文献恢复（批量文本输入时
        每篇带 title/text）。
        """
        task_id, _, cluster_id = str(set_id or "").partition(":")
        if not task_id or not cluster_id:
            return []
        label_result = self._result_from_task(task_id)
        label = next((row for row in (label_result.get("labels") or [])
                      if isinstance(row, dict) and str(row.get("cluster_id")) == cluster_id), None)
        if not label:
            return []
        # 必须达标才能通过（2026-10-20 用户定稿）：直连调用同样不允许取未达标
        # 簇的文献——与文献集列表口径一致，防止绕过下拉直接拼 set_id 放行；
        # 自动模式记录以模型结果为准，不设闸门
        _lparams = label_result.get("parameters") or {}
        if str(_lparams.get("threshold_mode") or "") != "auto":
            _threshold = float(_lparams.get("distinctiveness_threshold") or 0.75)
            _d = label.get("distinctiveness")
            if str(label.get("optimization_status") or "") != "passed" and not (
                    isinstance(_d, (int, float)) and float(_d) >= _threshold):
                return []
        wanted = {str(doc) for doc in (label.get("linked_document_ids") or [])}
        if not wanted:
            return []
        label_task = self.repository.get_task(task_id) or {}
        payload = label_task.get("request_payload") or {}
        upstream_id = str(payload.get("cluster_task_id") or "")
        source_task = (self.repository.get_task(upstream_id) or {}) if upstream_id else label_task
        source_payload = source_task.get("request_payload") or {}
        documents = (source_payload.get("scientific_document_texts")
                     or source_payload.get("documents") or source_payload.get("texts") or [])
        # 文献定位：文件模式上游 payload 文献 id 是适配层编号（FILE001…），而
        # 聚类引擎输出的簇成员用 document_metadata 的编号（DOC001…）——两套
        # 体系错位会全部匹配失败（综述"没有可处理的输入数据"的根因）。按
        # document_metadata 与文献数组同序建立 DOCxxx→FILExxx 别名，两种编号都认
        meta_rows = [row for row in (source_payload.get("document_metadata") or []) if isinstance(row, dict)]
        alias: Dict[str, str] = {}
        for idx, row in enumerate(meta_rows):
            meta_id = str(row.get("document_id") or row.get("id") or "").strip()
            if meta_id and idx < len(documents) and isinstance(documents[idx], dict):
                file_id = str(documents[idx].get("document_id") or documents[idx].get("id") or "").strip()
                if file_id and file_id != meta_id:
                    alias[meta_id] = file_id
        wanted = {alias.get(doc, doc) for doc in wanted}
        # 编号体系不止两套：簇成员可能是 DOC2（无补零）、元数据 DOC002（补零）、
        # 载荷 FILE002（FILE 前缀）。字符串别名覆盖不全时按序号兜底——三种形式
        # 解析出的数字相同即视为同一篇（2026-09-11 综述"没有可处理的输入数据"根因）
        wanted_seqs = {seq for seq in (self._doc_seq(d) for d in wanted) if seq is not None}
        # 题名/元数据映射：texts 只带 document_id+text；文件模式的发表时间/作者/
        # 关键词都在上游 document_metadata（DOCxxx 编号，过别名映射到 FILExxx）。
        # 综述的趋势分析/热点分布依赖发表年份，缺了整块为空
        meta_by_file_id: Dict[str, Dict[str, Any]] = {}
        meta_by_seq: Dict[int, Dict[str, Any]] = {}
        for row in (source_payload.get("document_metadata") or []):
            if isinstance(row, dict):
                meta_id = str(row.get("document_id") or row.get("id") or "")
                meta_by_file_id[alias.get(meta_id, meta_id)] = dict(row)
                meta_seq = self._doc_seq(meta_id)
                if meta_seq is not None:
                    meta_by_seq.setdefault(meta_seq, dict(row))
        titles = {fid: str(row.get("title") or "") for fid, row in meta_by_file_id.items()}
        # 文献内容恢复（2026-09-06）：文件模式任务载荷的 content 为空（轻量透传），
        # 依次回退 ① 上游聚类结果 documents[].content_summary（新链路存 LLM 单篇
        # 摘要）② document_assignments[].key_evidence（每篇的关键证据句，老任务也有）
        upstream_result = self._result_from_task(upstream_id) if upstream_id else {}
        text_by_id: Dict[str, str] = {}
        text_by_seq: Dict[int, str] = {}
        for row in upstream_result.get("documents") or []:
            if isinstance(row, dict):
                body = str(row.get("content_summary") or row.get("text") or row.get("full_text") or "").strip()
                if body:
                    rid = str(row.get("document_id") or "")
                    text_by_id[rid] = body
                    rseq = self._doc_seq(rid)
                    if rseq is not None:
                        text_by_seq.setdefault(rseq, body)
        for row in upstream_result.get("document_assignments") or []:
            if isinstance(row, dict):
                rid = str(row.get("document_id") or "")
                if rid and not text_by_id.get(rid):
                    evidence = " ".join(str(e) for e in (row.get("key_evidence") or []) if str(e).strip()) \
                        if isinstance(row.get("key_evidence"), list) else str(row.get("key_evidence") or "")
                    if evidence.strip():
                        text_by_id[rid] = evidence.strip()
                        rseq = self._doc_seq(rid)
                        if rseq is not None:
                            text_by_seq.setdefault(rseq, evidence.strip())
        out: List[Dict[str, Any]] = []
        for index, item in enumerate(documents):
            if not isinstance(item, dict):
                continue
            doc_id = str(item.get("document_id") or item.get("id") or f"DOC{index + 1}")
            doc_seq = self._doc_seq(doc_id)
            if doc_id in wanted or (doc_seq is not None and doc_seq in wanted_seqs):
                # 载荷无文本时用恢复的内容（DOC 编号同样过别名映射 + 序号兜底）
                recovered = (text_by_id.get(doc_id)
                             or text_by_id.get(next((m for m, f in alias.items() if f == doc_id), ""), "")
                             or (text_by_seq.get(doc_seq) if doc_seq is not None else ""))
                if not str(item.get("content") or item.get("text") or "").strip() and recovered:
                    item = {**item, "content": recovered}
                meta_row = (meta_by_file_id.get(doc_id)
                            or (meta_by_seq.get(doc_seq) if doc_seq is not None else None)
                            or {})
                item = {**meta_row, **item} if meta_row else item
                out.append({
                    "id": doc_id,
                    "title": str(item.get("title") or titles.get(doc_id) or doc_id),
                    "abstract_text": "",
                    # 存原文（非 _document_text 输出）：_inputs 会统一调 _document_text
                    # 包装 JSON，此处再包一层会变双层 JSON，内层换行转义成字面 \n
                    # 导致综述的 References 行首截断永久失效（2026-09-11 arXiv 泄漏根因）
                    "content_text": str(item.get("content") or item.get("text") or "").strip(),
                    "metadata_json": item,
                })
        return out

    @staticmethod
    def _doc_seq(doc_id: str) -> Optional[int]:
        """文献编号的序号部分：DOC2/DOC002/FILE002/text0002 → 2。

        三套编号体系（聚类簇成员无补零、元数据补零、适配层 FILE 前缀）解析出的
        数字相同时指向同一篇文献；非数字结尾编号返回 None，走精确字符串匹配。
        """
        match = re.search(r"(\d+)\s*$", str(doc_id or "").strip())
        return int(match.group(1)) if match else None

    def _inputs_from_task(self, task_id: str) -> List[InputItem]:
        task = self.repository.get_task(task_id)
        if not task:
            raise ValueError(f"历史任务不存在：{task_id}")
        payload = task.get("request_payload") or {}
        documents = payload.get("documents") or payload.get("texts") or []
        return [InputItem(str(item.get("id", index)), self._document_text(item), item) if isinstance(item, dict)
                else InputItem(f"text{index + 1}", str(item), {"input_id": f"text{index + 1}"})
                for index, item in enumerate(documents)]

    def _result_from_task(self, task_id: str) -> Dict[str, Any]:
        records = self.repository.list_results(task_id)
        return records[0]["result"] if records else {}

    @staticmethod
    def _cluster_evidence_sentences(cluster: Dict[str, Any], result: Dict[str, Any]) -> List[str]:
        """簇内成员文献的关键证据句（document_assignments.key_evidence）。

        文件模式下文献题名=上传文件名（含 .pdf），直接当"中心句"展示不合适；
        key_evidence 是每篇文献内容里的真实句子（如方法句/结论句），取簇内
        最长（信息量最高）的前 2 句作为证据句。
        """
        member_ids = {
            str(m.get("document_id")) for m in (cluster.get("members") or [])
            if isinstance(m, dict) and m.get("document_id")
        }
        if not member_ids:
            return []
        sentences = [
            str(a.get("key_evidence") or "").strip()
            for a in (result.get("document_assignments") or [])
            if isinstance(a, dict) and str(a.get("document_id")) in member_ids
            and str(a.get("key_evidence") or "").strip()
        ]
        # 每篇文献一句（key_evidence 本身每篇一条）：语义中心式标签需要
        # 每个成员的视角，漏掉任何一篇都会让标签偏向其余篇目
        return sentences[:6]

    @staticmethod
    def _cluster_phrase_sets(result: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Recover the label-generator input from a persisted cluster result.

        优先用簇内成员的【人工类目候选分布】作为标签生成输入：主锚定类目计 1 票、
        胶着双候选的第二类目计 1 票，类目名按票数重复进入短语列表——高频类目自然
        成为标签证据，混簇的两个类目共同出现供 GLM 融合命名（如 心血管+脑神经 →
        心脑血管临床诊疗）。锚定信息缺失时回退原代表短语。
        """
        from collections import Counter

        assignments: Dict[str, Dict[str, Any]] = {}
        for item in result.get("document_assignments") or []:
            if isinstance(item, dict) and item.get("document_id"):
                assignments[str(item["document_id"])] = item

        phrase_sets: List[Dict[str, Any]] = []
        for index, cluster in enumerate(result.get("clusters") or []):
            if not isinstance(cluster, dict):
                continue
            # v3 语步对齐聚类：短语集 = 簇代表词（来自语步句关键词，本身就是
            # 综述粒度的内容词）；锚定类目分布分支已随主题库删除（体系级抽象词
            # 会把标签带偏成"智能感知XX"类变体）
            content_terms = [
                t for t in (_clean_cluster_term(value) for value in (
                    cluster.get("representative_terms") or cluster.get("keywords")
                    or cluster.get("top_terms") or cluster.get("phrases") or []))
                if t
            ]
            # v3 簇名（LLM 综述粒度命名，如「语言模型推理增强」）置于短语首位——
            # 标签引擎的胜者多出自首短语，簇名优先保证标签语义；内容词随后佐证
            cluster_name = str(cluster.get("topic_name") or "").strip()
            phrases = list(dict.fromkeys(([cluster_name] if cluster_name else []) + content_terms))
            if not phrases:
                phrases = [cluster_name] if cluster_name else []
            if not phrases:
                continue
            entry = {
                "cluster_id": str(cluster.get("cluster_id") or cluster.get("topic_id") or f"C{index + 1}"),
                "phrases": phrases,
                # 成员文献 ID 透传给标签引擎 → 输出 linked_document_ids（弹窗「关联文献」列）
                "linked_document_ids": [
                    str(m.get("document_id")) for m in (cluster.get("members") or [])
                    if isinstance(m, dict) and m.get("document_id")
                ] or [str(a) for a in (cluster.get("doc_indices") or []) if a],
                # 证据上下文：成员题名 + 代表词（供标签引擎填充 evidence 字段）
                "evidence_titles": [
                    str(d.get("title") or "").strip() for d in (cluster.get("members") or [])
                    if isinstance(d, dict) and str(d.get("title") or "").strip()
                ][:3],
                "evidence_terms_context": [
                    str(t).strip() for t in (cluster.get("representative_terms") or []) if str(t).strip()
                ][:6],
                # 证据句（簇内成员文献的关键证据句，真实句子非文件名）：
                # 标签引擎 evidence.center_sentence 优先取此处的首句
                "evidence_sentences": ToolIntegrationService._cluster_evidence_sentences(cluster, result),
                # v3 标记：簇名即 LLM 综述粒度命名，标签工具直采（不再重生成）
                "topic_name": cluster_name,
                "input_source": "move_aligned" if cluster_name else "legacy",
            }
            phrase_sets.append(entry)
        return phrase_sets
    def _collection_documents(self, collection_id: str) -> List[Dict[str, Any]]:
        if not collection_id:
            return []
        with self.repository.db.session() as session:
            return session.fetchall(
                """SELECT d.id, d.title, d.abstract_text, d.content_text, d.metadata_json
                FROM collection_documents cd JOIN documents d ON d.id=cd.document_id
                WHERE cd.collection_id=? ORDER BY cd.order_no, d.created_at""",
                (collection_id,),
            )

    def _upstream_ids(self, payload: Dict[str, Any]) -> List[str]:
        result_ids = [str(payload[key]) for key in (
            "upstream_entity_record_id", "upstream_dependency_record_id",
        ) if payload.get(key)]
        cluster_task_id = str(payload.get("cluster_task_id") or "")
        if cluster_task_id:
            result_ids.extend(record["id"] for record in self.repository.list_results(cluster_task_id))
        return list(dict.fromkeys(result_ids))

    @staticmethod
    def _dependency_type(tool_id: str) -> str:
        return {"relation-extract": "entity_and_dependency", "cluster-label": "cluster_task", "structured-review": "collection_or_cluster"}.get(tool_id, "upstream")

    @staticmethod
    def _safe_payload(payload: Dict[str, Any], files: List[Dict[str, str]]) -> Dict[str, Any]:
        value = dict(payload)
        if files:
            value["files"] = [{"file_name": item.get("file_name"), "media_type": item.get("media_type")} for item in files]
            value["documents"] = [{
                "id": f"FILE{index + 1:03d}",
                "title": item.get("file_name"),
                "content": item.get("text", ""),
                "media_type": item.get("media_type"),
            } for index, item in enumerate(files)]
        return value

    @staticmethod
    def _summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {
            "succeeded": sum(item["status"] == "succeeded" for item in results),
            "failed": sum(item["status"] == "failed" for item in results),
        }

    def _validation_error(self, contract: ToolContract, request_id: str, input_type: str, started: float, message: str) -> Dict[str, Any]:
        return {
            "code": 42201,
            "message": message,
            "data": {
                "task_id": "", "tool_id": contract.tool_id, "status": "failed", "input_type": input_type,
                "progress": 0, "total": 0, "success_count": 0, "failed_count": 0,
                "results": [], "summary": {}, "available_exports": list(contract.export_formats),
            },
            "meta": {
                "request_id": request_id, "schema_version": "1.0", "model_version": settings.MODEL_VERSION,
                "edition": settings.EDITION,
                "elapsed_ms": int((time.perf_counter() - started) * 1000), "created_at": _now(),
                "database_dialect": self.repository.db.dialect,
            },
        }
