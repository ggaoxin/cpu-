"""英文摘要语步 span 确定性校准（F1/F1b/F2/F3）回归测试：不依赖大模型调用。

F3（2026-11-30 用户实测案例）：LLM 被 prompt 的逗号拆分原则鼓励，把
"combines A, B and C" 的并列枚举逗号当语义边界，悬垂名词短语续段被切成
独立语步片段（"This study proposes…learning," 归 Objective +
"multi-scale temporal encoding and consistency regularization." 归 Methods）。
F3 把无谓语的悬垂尾段并回前段所属语步；携带谓语的合法逗号拆分
（"test results show…" / "providing reference for…"）必须保持独立。

运行：
    cd semantic-toolkit && python -m pytest tests/test_move_span_calibration.py -q
"""
from __future__ import annotations

from training.profile import set_profile_by_code
from training.rule_engine import (
    _EN_SPAN_VERB_RE,
    _relocate_fragment_tails_en,
    relocate_fragment_tails,
)


_USER_ABSTRACT = (
    "Multivariate time-series anomaly detection is difficult because sensor noise "
    "can hide weak fault patterns. This study proposes a temporal graph framework "
    "that combines adaptive dependency learning, multi-scale temporal encoding and "
    "consistency regularization. Experiments on public industrial datasets show "
    "lower false-alarm rates."
)

_LEGIT_SPLIT_ABSTRACT = (
    "Perovskite solar cells offer high conversion efficiency. To address thermal "
    "degradation of perovskite films, we adopt an interface passivation strategy "
    "introducing organic ligands to suppress ion migration, and test results show "
    "that device T80 lifetime extends to 1200h at 85°C."
)


def test_f3_merges_dangling_enumeration_tail_into_preceding_move():
    """枚举逗号切出的悬垂名词短语尾段并回前段（Objective），Methods 置空。"""
    spans = {
        "Background": "Multivariate time-series anomaly detection is difficult because sensor noise can hide weak fault patterns.",
        "Objective": "This study proposes a temporal graph framework that combines adaptive dependency learning,",
        "Methods": "multi-scale temporal encoding and consistency regularization.",
        "Results": "Experiments on public industrial datasets show lower false-alarm rates.",
        "Conclusion": "",
    }
    out, notes = _relocate_fragment_tails_en(dict(spans), _USER_ABSTRACT)
    assert out["Methods"] == (
        "This study proposes a temporal graph framework that combines adaptive "
        "dependency learning, multi-scale temporal encoding and consistency "
        "regularization."
    )
    assert out["Objective"] == ""
    assert out["Results"].startswith("Experiments")
    assert any("Enumeration-comma merge" in n for n in notes)
    assert any("Proposal-declaration" in n for n in notes)


def test_f3_merges_when_span_lacks_trailing_comma():
    """LLM span 尾部不带逗号（线上实测变体：逗号被留在原文缝隙里）也须合并。"""
    spans = {
        "Background": "Multivariate time-series anomaly detection is difficult because sensor noise can hide weak fault patterns.",
        "Objective": "This study proposes a temporal graph framework that combines adaptive dependency learning",
        "Methods": "multi-scale temporal encoding and consistency regularization.",
        "Results": "Experiments on public industrial datasets show lower false-alarm rates.",
        "Conclusion": "",
    }
    out, notes = _relocate_fragment_tails_en(dict(spans), _USER_ABSTRACT)
    assert out["Methods"] == (
        "This study proposes a temporal graph framework that combines adaptive "
        "dependency learning, multi-scale temporal encoding and consistency "
        "regularization."
    )
    assert out["Objective"] == ""
    assert any("Enumeration-comma merge" in n for n in notes)


def test_f3b_merges_relative_clause_tail_into_preceding_move():
    """线上实测变体：LLM 在词边界切开（Objective=宣言短语 / Methods=that 定语从句）。
    关系从句依附前段名词，是宣言的组成部分——整句并回 Objective（符合中文 gold
    「基于LSTM，提出一种…方法」整句=研究目的 的口径），Methods 置空。"""
    spans = {
        "Background": "Multivariate time-series anomaly detection is difficult because sensor noise can hide weak fault patterns.",
        "Objective": "This study proposes a temporal graph framework",
        "Methods": "that combines adaptive dependency learning, multi-scale temporal encoding and consistency regularization.",
        "Results": "Experiments on public industrial datasets show lower false-alarm rates.",
        "Conclusion": "",
    }
    out, notes = _relocate_fragment_tails_en(dict(spans), _USER_ABSTRACT)
    assert out["Methods"] == (
        "This study proposes a temporal graph framework that combines adaptive "
        "dependency learning, multi-scale temporal encoding and consistency "
        "regularization."
    )
    assert out["Objective"] == ""
    assert any("Relative-clause merge" in n for n in notes)


def test_f3b_does_not_merge_across_sentence_boundary():
    """前段以句末标点结尾时，that 从句不跨句并回（新句的 that 开头罕见但守边界）。"""
    abstract = "Fault patterns are common. That is why detection fails."
    spans = {
        "Background": "Fault patterns are common.",
        "Objective": "That is why detection fails.",
        "Methods": "",
        "Results": "",
        "Conclusion": "",
    }
    out, notes = _relocate_fragment_tails_en(dict(spans), abstract)
    assert out["Background"] == "Fault patterns are common."
    assert out["Objective"] == "That is why detection fails."
    assert not any("merge" in n for n in notes)


def test_f3_keeps_predicate_bearing_comma_splits_independent():
    """携带谓语的合法逗号拆分（结果/结论尾段）不得被误并。"""
    spans = {
        "Background": "Perovskite solar cells offer high conversion efficiency",
        "Objective": "To address thermal degradation of perovskite films",
        "Methods": "we adopt an interface passivation strategy introducing organic ligands to suppress ion migration,",
        "Results": "test results show that device T80 lifetime extends to 1200h at 85°C",
        "Conclusion": "providing reference for industrialization",
    }
    out, notes = _relocate_fragment_tails_en(dict(spans), _LEGIT_SPLIT_ABSTRACT)
    assert out["Results"].startswith("test results show")
    assert out["Conclusion"].startswith("providing reference")
    assert out["Methods"].endswith("migration,")
    assert not any("Enumeration-comma merge" in n for n in notes)


def test_verb_lexicon_ignores_technical_noun_derivations():
    """技术枚举尾段高频名词（-tion/-ency 派生）不得判为谓语。"""
    nouns = [
        "multi-scale temporal encoding and consistency regularization.",
        "anomaly detection and localization",
        "image segmentation and classification",
        "parameter estimation and prediction",
    ]
    for text in nouns:
        assert _EN_SPAN_VERB_RE.search(text) is None, text

    verbs = [
        "test results show that X extends",
        "providing reference for industrialization",
        "which combines A and B",
        "the model is trained on X",
        "based on graph neural networks",
    ]
    for text in verbs:
        assert _EN_SPAN_VERB_RE.search(text), text


# ── 中文：规则 G（目的段头部数据获取小句并回方法）+ D（形成X方法→目的）─────

_ZH_ABSTRACT_DN = (
    "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，"
    "利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。"
    "随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。"
    "结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
)

_ZH_ABSTRACT_EQ = (
    "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别"
    "进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，"
    "先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录"
    "进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的"
    "一致性，并为工程结构时程分析提供更可靠的输入。"
)


def test_rule_g_keeps_purpose_empty_when_all_steps_are_methods():
    """用户定稿口径（2026-11-30）：「从 GEO 数据库获取数据」是方法步骤不是
    研究目的——无目的句的摘要目的保持空置，整段归研究方法，不得从方法头部
    拆小句充目的（原 F 规则反向，已撤销）。"""
    spans = {
        "研究背景": "糖尿病肾病是糖尿病常见的微血管并发症。",
        "研究目的": "",
        "研究方法": ("研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析"
                     "识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、"
                     "免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。"),
        "研究结果": "结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，",
        "研究结论": "可为糖尿病肾病的精准诊疗提供参考。",
    }
    out, notes = relocate_fragment_tails(dict(spans), _ZH_ABSTRACT_DN)
    assert out["研究目的"] == ""
    assert out["研究方法"].startswith("研究从 GEO 数据库获取")
    assert "随后通过通路富集" in out["研究方法"]
    assert not any("头部宣言" in n for n in notes)


def test_rule_g_moves_data_acquisition_head_back_to_methods():
    """LLM 把「本文从 PEER 数据库选取地震动记录，」拆给目的时：头部小句并回
    方法（G）；目的腾空（2026-12-01 用户定稿：提出/形成X方法宣言=方法内容，
    D' 口径——不再改判研究目的，与英文 F4 对齐），整句归方法。"""
    set_profile_by_code("mr_zh_abstract")
    spans = {
        "研究背景": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。",
        "研究目的": "本文从 PEER 数据库选取地震动记录，",
        "研究方法": ("先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同"
                     "场地类别中的记录进行排序，形成自适应地震动记录推荐方法。"),
        "研究结果": "实验结果表明，该方法能够提高记录选取的一致性，",
        "研究结论": "并为工程结构时程分析提供更可靠的输入。",
    }
    out, notes = relocate_fragment_tails(dict(spans), _ZH_ABSTRACT_EQ)
    assert out["研究目的"] == ""
    assert out["研究方法"] == ("本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录"
                               "的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，"
                               "形成自适应地震动记录推荐方法。")
    assert any("方法动作小句" in n for n in notes)


def test_rule_g_silent_for_declaration_purposes():
    """宣言型目的（gold-1「基于LSTM，提出一种…方法」/ gold-2「本研究探究…」）
    不含数据获取特征，G 不动。"""
    set_profile_by_code("mr_zh_abstract")
    abstract = ("高校体育场馆管理正由经验管理向数据驱动的智慧治理转变。本研究探究大数据"
                "赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。采用文献资料法"
                "和逻辑分析法，围绕数据治理与运营协同开展归纳分析。")
    spans = {
        "研究背景": "高校体育场馆管理正由经验管理向数据驱动的智慧治理转变。",
        "研究目的": "本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。",
        "研究方法": "采用文献资料法和逻辑分析法，围绕数据治理与运营协同开展归纳分析。",
        "研究结果": "",
        "研究结论": "",
    }
    out, notes = relocate_fragment_tails(dict(spans), abstract)
    assert out["研究目的"] == "本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。"
    assert not any("数据获取小句" in n for n in notes)


# ── LLM 摘录标点修复（repair_span_verbatim）───────────────────────────────

def test_repair_span_verbatim_restores_dropped_comma():
    """用户实测（2026-11-30）：GLM 摘录丢"记录，先"之间的逗号 → 非逐字子串
    → 定位失败前端降级显示句序号、背景被小句对齐吞并方法内容。修复器以
    去空白+去标点唯一匹配回写原文切片。"""
    from training.move_classifier import repair_span_verbatim
    abstract = ("本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级"
                "与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，"
                "形成自适应地震动记录推荐方法。")
    bad = ("本文从 PEER 数据库选取地震动记录先利用模糊聚类分析记录的震级与距离"
           "特征，再通过主成分分析对不同场地类别中的记录进行排序，")
    fixed = repair_span_verbatim(bad, abstract)
    assert "记录，先利用" in fixed
    assert fixed in abstract

    en_abs = ("This study proposes a framework that combines adaptive learning, "
              "multi-scale encoding and consistency regularization.")
    en_bad = ("This study proposes a framework that combines adaptive learning "
              "multi-scale encoding and consistency regularization.")
    assert "learning, multi-scale" in repair_span_verbatim(en_bad, en_abs)


def test_repair_span_verbatim_conservative_paths():
    """已逐字不动 / 未命中不动 / 歧义（去标点后多处命中）不动。"""
    from training.move_classifier import repair_span_verbatim
    abstract = "方法A效果良好。方法B效果良好。"
    verbatim = "方法A效果良好。"
    assert repair_span_verbatim(verbatim, abstract) == verbatim
    assert repair_span_verbatim("原文没有的内容", abstract) == "原文没有的内容"
    ambiguous = "方法"  # 去标点后两处命中
    assert repair_span_verbatim(ambiguous, "方法A效果良好。方法B效果良好。") == ambiguous


def test_rule_c_extracts_steps_when_purpose_swallows_everything():
    """LLM 浮动变体（2026-11-30 用户实测第 4 次运行）：整段宣言全归目的、
    方法空置。C（先/再 无逗号步骤标记）拆出步骤 → G 拆出数据获取头 →
    剩「形成X方法」尾句为目的，收敛到标准形态。"""
    set_profile_by_code("mr_zh_abstract")
    spans = {
        "研究背景": "合理选取地震动记录是结构抗震分析的重要基础。",
        "研究目的": ("本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的"
                     "震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，"
                     "形成自适应地震动记录推荐方法。"),
        "研究方法": "",
        "研究结果": "实验结果表明，该方法能够提高记录选取的一致性，",
        "研究结论": "并为工程结构时程分析提供更可靠的输入。",
    }
    out, notes = relocate_fragment_tails(dict(spans), _ZH_ABSTRACT_EQ)
    assert out["研究目的"] == ""
    assert out["研究方法"] == ("本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录"
                               "的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，"
                               "形成自适应地震动记录推荐方法。")


def test_rule_g_junction_comma_restored_by_exit_repair():
    """用户实测变体（2026-11-30）：LLM 目的头小句不带尾逗号
    （"本文从 PEER 数据库选取地震动记录"），G 拼接接缝丢逗号成"记录先利用"
    → 定位失败。出口标点兜底把合并结果还原为原文逐字切片。"""
    set_profile_by_code("mr_zh_abstract")
    spans = {
        "研究背景": "合理选取地震动记录是结构抗震分析的重要基础。",
        "研究目的": "本文从 PEER 数据库选取地震动记录",
        "研究方法": ("先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同"
                     "场地类别中的记录进行排序，形成自适应地震动记录推荐方法。"),
        "研究结果": "实验结果表明，该方法能够提高记录选取的一致性，",
        "研究结论": "并为工程结构时程分析提供更可靠的输入。",
    }
    out, notes = relocate_fragment_tails(dict(spans), _ZH_ABSTRACT_EQ)
    assert "记录，先利用" in out["研究方法"]
    assert out["研究方法"] in _ZH_ABSTRACT_EQ  # 逐字可定位
    assert out["研究目的"] == ""


def test_f4_moves_whole_proposal_declaration_to_methods():
    """用户实测（2026-11-30 英文案例）：LLM 把 "This study proposes a temporal
    graph framework that combines …" 整句给 Objective——应整体归 Methods
    （提出宣言=怎么做），Objective 置空（该摘要无探究型目的句）。"""
    spans = {
        "Background": "Multivariate time-series anomaly detection is difficult because sensor noise can hide weak fault patterns.",
        "Objective": "This study proposes a temporal graph framework that combines adaptive dependency learning, multi-scale temporal encoding and consistency regularization.",
        "Methods": "",
        "Results": "Experiments on public industrial datasets show lower false-alarm rates.",
        "Conclusion": "",
    }
    out, notes = _relocate_fragment_tails_en(dict(spans), _USER_ABSTRACT)
    assert out["Methods"].startswith("This study proposes")
    assert "consistency regularization." in out["Methods"]
    assert out["Objective"] == ""
    assert any("Proposal-declaration" in n for n in notes)


def test_f4_keeps_exploratory_and_purpose_objectives():
    """探究型宣言（compares/investigates…）与 to-address 目的句不搬迁。"""
    spans = {
        "Background": "Reinforcement learning improves reasoning but may reduce diversity.",
        "Objective": "This study compares reinforcement-learning models with their base counterparts",
        "Methods": "The proposed method encourages diverse solutions during training.",
        "Results": "and finds that the former reason more deeply.",
        "Conclusion": "",
    }
    abstract = ("Reinforcement learning improves reasoning but may reduce diversity. "
                "This study compares reinforcement-learning models with their base counterparts "
                "and finds that the former reason more deeply. "
                "The proposed method encourages diverse solutions during training.")
    out, notes = _relocate_fragment_tails_en(dict(spans), abstract)
    assert out["Objective"] == "This study compares reinforcement-learning models with their base counterparts"
    assert out["Methods"].startswith("The proposed method")
    assert not any("Proposal-declaration" in n for n in notes)

    spans2 = {
        "Background": "Perovskite solar cells offer high conversion efficiency.",
        "Objective": "To address thermal degradation of perovskite films",
        "Methods": "we adopt an interface passivation strategy introducing organic ligands to suppress ion migration,",
        "Results": "test results show that device T80 lifetime extends to 1200h at 85°C",
        "Conclusion": "providing reference for industrialization",
    }
    abstract2 = ("Perovskite solar cells offer high conversion efficiency. "
                 "To address thermal degradation of perovskite films, we adopt an interface "
                 "passivation strategy introducing organic ligands to suppress ion migration, "
                 "and test results show that device T80 lifetime extends to 1200h at 85°C, "
                 "providing reference for industrialization.")
    out2, _ = _relocate_fragment_tails_en(dict(spans2), abstract2)
    assert out2["Objective"] == "To address thermal degradation of perovskite films"
    assert out2["Methods"].endswith("migration,")


def test_moves_position_never_null_for_nonempty_text():
    """2026-12-01 用户定稿：有文本的语步必须返回字符区间（句序号不能作为
    唯一定位）。句内挖段（句子3挖中段）与跨句拼段（句子3中段+句子4~8）
    句级定位失败时按小句兜底取首段区间。"""
    from application.service.result_normalizer import normalize_result
    abstract = ("合理选取地震动记录已成为基于性能抗震设计的关键。鉴于此，本文将地震动"
                "记录按照震级、距离进行聚类分析，然后基于主成分分析对不同场地类别和聚类"
                "分组的地震动记录进行排序，提出了一种聚类与主成分分析相结合的自适应地震动"
                "记录选取方法。首先，将PEER强震数据库中的2157组水平双向地震动记录进行"
                "聚类分析，将地震动记录分为四组。最后，根据主成分分析对地震动记录进行排序，"
                "给出基于主成分排序的地震动记录推荐，为工程结构时程分析提供输入地震动。")
    raw = {
        "研究背景": "合理选取地震动记录已成为基于性能抗震设计的关键。",
        "研究目的": "鉴于此，本文将地震动记录按照震级、距离进行聚类分析，提出了一种聚类与主成分分析相结合的自适应地震动记录选取方法。",
        "研究方法": "然后基于主成分分析对不同场地类别和聚类分组的地震动记录进行排序，首先，将PEER强震数据库中的2157组水平双向地震动记录进行聚类分析，将地震动记录分为四组。最后，根据主成分分析对地震动记录进行排序，给出基于主成分排序的地震动记录推荐",
        "研究结果": "",
        "研究结论": "为工程结构时程分析提供输入地震动。",
        "confidence": 0.8,
        "sentence_count": 6,
    }
    out = normalize_result("zh-abstract-move", raw, {"text": abstract})
    nonempty = [mv for mv in out["moves"] if mv["text"]]
    assert nonempty, "应有非空语步"
    for mv in nonempty:
        assert mv["start"] is not None and mv["end"] is not None, f"{mv['label']} 位置为空"


def test_rule_g2_moves_pure_method_purpose_to_methods():
    """2026-12-01 用户实测蒲兴梅 BOPPPS 篇：摘要无背景无目的句、直接从方法
    讲起，LLM 把 "文章对多源数据信息…进行融合,…" 给了目的。整段无真目的
    标记（为了/旨在/探究…）且逐小句命中方法动词 → 整段并回方法，目的置空。"""
    set_profile_by_code("mr_zh_abstract")
    abstract = ("文章对多源数据信息(如操作时长、错误类型及知识测试成绩等)进行融合,"
                "结合聚类分析与关联规则体系,对数据挖掘与预测模型算法实施有效控制与管理。"
                "在此基础上构建的BOPPPS教学模型,可实现教学各环节的动态化关联,"
                "从而精准设计教学目标,并建立前测-后测一体化的智能评估体系。"
                "研究结果显示,两组差异显著。")
    # 变体A：LLM 只把头部小句给目的
    spans = {
        "研究背景": "",
        "研究目的": "文章对多源数据信息(如操作时长、错误类型及知识测试成绩等)进行融合,",
        "研究方法": ("结合聚类分析与关联规则体系,对数据挖掘与预测模型算法实施有效控制"
                     "与管理。在此基础上构建的BOPPPS教学模型,可实现教学各环节的动态化关联,"
                     "从而精准设计教学目标,并建立前测-后测一体化的智能评估体系"),
        "研究结果": "研究结果显示,两组差异显著。",
        "研究结论": "",
    }
    out, _ = relocate_fragment_tails(dict(spans), abstract)
    assert out["研究目的"] == ""
    assert out["研究方法"].startswith("文章对多源数据信息")
    # 变体B：LLM 把整段 S1 给目的
    spans["研究目的"] = ("文章对多源数据信息(如操作时长、错误类型及知识测试成绩等)进行融合,"
                        "结合聚类分析与关联规则体系,对数据挖掘与预测模型算法实施有效控制与管理。")
    spans["研究方法"] = ("在此基础上构建的BOPPPS教学模型,可实现教学各环节的动态化关联,"
                        "从而精准设计教学目标,并建立前测-后测一体化的智能评估体系")
    out2, _ = relocate_fragment_tails(spans, abstract)
    assert out2["研究目的"] == ""
    assert out2["研究方法"].startswith("文章对多源数据信息")
    assert "智能评估体系" in out2["研究方法"]


def test_rule_g2_keeps_real_purpose_sentences():
    """真目的句（探究型 gold-2 / 旨在型 E 案例）含目的标记，G2 不触发。"""
    set_profile_by_code("mr_zh_abstract")
    abstract = ("本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。"
                "采用文献资料法和逻辑分析法,围绕数据治理与运营协同开展归纳分析。")
    spans = {
        "研究背景": "",
        "研究目的": "本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。",
        "研究方法": "采用文献资料法和逻辑分析法,围绕数据治理与运营协同开展归纳分析。",
        "研究结果": "", "研究结论": "",
    }
    out, _ = relocate_fragment_tails(dict(spans), abstract)
    assert out["研究目的"].startswith("本研究探究")
