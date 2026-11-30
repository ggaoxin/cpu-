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
