"""引用句上下文抽取（_extract_citation_contexts）回归测试：不依赖大模型。

2026-12-01 用户实测 19.pdf（作者-年份式引用文献）三类误报：
① 行内枚举 "advantages: (1) the ability …, and (2) an iterative…" 被当引用；
② 数学区间 "t∈(0,1)" 被当引用（引用编号无 0）；
③ 公式/算法块黏连残渣 "…}1duetoitshigherUCTscore);(2)Expansion:applydiffusion…"。
真引用（作者-年份、真圆括号数字编号）必须保留。

运行：
    cd semantic-toolkit && python -m pytest tests/test_citation_context_extraction.py -q
"""
from __future__ import annotations

from application.service.tool_integration_service import (
    _extract_citation_contexts,
    _is_table_or_formula_line,
)

_FP_ENUM = ("Compared to ARMs, diffusion LLMs offer two key advantages: (1) the ability "
            "to leverage bidirectional context, and (2) an iterative sampling process "
            "that naturally scales at test time.")
_FP_INTERVAL = ("For any intermediate timestep t∈(0,1), the sequence is partially masked, "
                "with each token masked independently with probability t and left "
                "unmasked with probability 1 − t.")
_FP_FORMULA = ("7 5 , 1 }1duetoitshigherUCTscore);(2)Expansion:applydiffusionLLMdenoising"
               "totheselectednode( \\mathbf { e .")
_TP_AUTHOR_YEAR = ("Designing new objects or entities to optimize specific properties is "
                   "a fundamental challenge across domains such as DNA sequence design "
                   "and robotics Trabucco et al. (2022).")
_TP_PAREN_NUM = ("Prior work has shown promising results in this setting as reported "
                 "in (12, 15), and later extended in (23).")


def test_inline_enumeration_parens_are_not_citations():
    assert _extract_citation_contexts(_FP_ENUM) == []


def test_math_interval_paren_is_not_citation():
    assert _extract_citation_contexts(_FP_INTERVAL) == []


def test_formula_glue_line_is_filtered():
    assert _is_table_or_formula_line(_FP_FORMULA)
    assert _extract_citation_contexts(_FP_FORMULA) == []


def test_author_year_and_paren_num_citations_survive():
    ctx = _extract_citation_contexts(_TP_AUTHOR_YEAR)
    assert ctx and ctx[0]["citation_marker"] == "Trabucco et al. (2022)"
    ctx2 = _extract_citation_contexts(_TP_PAREN_NUM)
    assert ctx2 and ctx2[0]["citation_marker"] == "(12, 15)"


def test_equation_reference_paren_is_not_citation():
    """2026-12-01 用户实测 19.pdf 续报："…uses the expected improvement EI(x) in
    Eq. (5) as a proxy predictor…"——Eq./Equation/Figure/Table 等前置的圆括号
    数字是公式/图表编号，不是文献引用。"""
    fp = ("(2) Grad (EI): uses the expected improvement EI(x) in Eq. (5) as a "
          "proxy predictor, and updates offline designs using its gradient.")
    assert _extract_citation_contexts(fp) == []
    assert _extract_citation_contexts("As derived in Equation (7), the loss converges.") == []
    # 真圆括号数字引用不受影响（前置是正文词）
    ctx = _extract_citation_contexts(_TP_PAREN_NUM)
    assert ctx and ctx[0]["citation_marker"] == "(12, 15)"


def test_reference_list_not_extracted_as_citations():
    """2026-12-01 用户实测余洪涛篇：参考文献条目行 "[2]魏宁.高校数字化校园建设
    与大学流程再造[J].教育现代化,2017,4(38)." 以 [n] 开头命中标记正则被当
    引用句抽出。两道防线：① 分句前截断参考文献标题之后的整段；② 条目形态
    行（[n] 开头 + [J]/[D]/[M]/[C] 或 "期刊,年份"）过滤。正文引用句保留。"""
    doc = ("大数据赋能高校体育场馆智慧化建设已成为重要趋势。魏宁[2]指出高校数字化"
           "校园建设需要流程再造支撑。有研究认为5G技术能够纾解体育赛事供需矛盾[3]。\n"
           "参考文献\n"
           "[1]张三.试论智慧体育发展[J].体育科学,2020,40(2):1-10.\n"
           "[2]魏宁.高校数字化校园建设与大学流程再造[J].教育现代化,2017,4(38).\n"
           "[3]朱凯迪,陈涛.5G纾解体育赛事供需矛盾的价值及策略[J]. 体育文化导刊,2023(8).")
    ctx = _extract_citation_contexts(doc)
    sents = [c["citation_sentence"] for c in ctx]
    assert len(ctx) == 2
    assert any("魏宁[2]指出" in s for s in sents)
    assert any("供需矛盾[3]" in s for s in sents)
    assert all("教育现代化" not in s and "体育文化导刊" not in s and "体育科学" not in s for s in sents)
    # 英文 References 标题同款截断
    doc_en = ("Prior work shows promise[5]. We build on this idea.\nReferences\n"
              "[1] Smith et al. A study[J]. Journal, 2019.")
    ctx_en = _extract_citation_contexts(doc_en)
    assert len(ctx_en) == 1 and "Prior work" in ctx_en[0]["citation_sentence"]
    # 标题没截干净的散落条目行（条目形态防线）
    doc3 = "正文引用[1]一句。 [9]李四.某学位论文[D].某大学,2021. 又一句正文[2]引用。"
    ctx3 = _extract_citation_contexts(doc3)
    assert all("学位论文" not in c["citation_sentence"] for c in ctx3)


def test_llm_fallback_filters_reference_entries():
    """2026-12-01 用户实测余洪涛篇（深层链路）：正则零命中落到 LLM 兜底
    _llm_extract_citations_fallback 后，分块全文扫描把参考文献条目当引用句
    摘出（兜底此前无 ②b 过滤）。桩 LLM 模拟幻觉返回条目——截断+条目过滤
    双防线后应只剩正文引用句。"""
    from application.service.semantic_service import SemanticApplicationService
    from infrastructure.rule_engine.rule_loader import rule_loader

    class StubGLM:
        def chat_json(self, sysp, userp, **kw):
            return {"data": {"results": [
                {"sentence": "[2]魏宁.高校数字化校园建设与大学流程再造[J].教育现代化,2017,4(38)."},
                {"sentence": "[3]朱凯迪,陈涛.5G纾解体育赛事供需矛盾的价值及策略[J]. 体育文化导刊,2023(8)."},
                {"sentence": "魏宁[2]指出高校数字化校园建设需要流程再造支撑。"},
            ]}}

    svc = SemanticApplicationService(glm=StubGLM(), rule_loader=rule_loader)
    text = ("大数据赋能高校体育场馆智慧化建设已成为趋势。高校需要秉持以人为本的原则"
            "进行系统规划，释放数据价值。\n\n## 参考文献：\n\n"
            "[1]刘展志,曾子芮.数字化赋能高校体育场馆管理:理论框架与实践路径[J].运动精品,2025,44(3).\n\n"
            "[2]魏宁.高校数字化校园建设与大学流程再造[J].教育现代化,2017,4(38).\n\n"
            "[3]朱凯迪,陈涛.5G纾解体育赛事供需矛盾的价值及策略[J]. 体育文化导刊,2023(8).")
    out = svc._llm_extract_citations_fallback(text)
    assert len(out) == 1 and "魏宁[2]指出" in out[0]["sentence"]
