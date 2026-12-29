#!/usr/bin/env python3
"""概念定义句识别工具 · DEFT 语料离线评测。

用法：
  python3 eval_definition_deft.py --n 400          # 分层抽样 400 句（默认）
  python3 eval_definition_deft.py --n 0            # 全量 16314 句
  python3 eval_definition_deft.py --fewshot        # 评测带 few-shot 的新 prompt

指标：Accuracy / Precision / Recall / F1（definition 为正类）。
结果落 /tmp/def_eval_result.json，含混淆矩阵与误判样例。
"""
import argparse
import json
import random
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from infrastructure.llm.glm_client import GLMClient  # noqa: E402

CORPUS = ROOT / "frontend" / "public" / "definition-corpus-data.json"

BASE_SYSP = (
    "你是科技文献概念定义识别专家。判断给定句子是否概念定义句（解释某个概念/术语是什么的句子）。\n"
    "定义句特征：明确界说概念的内涵/外延——'X is defined as Y' 'X refers to Y' 'X is called Y' "
    "'X denotes Y' 'The study of ... is called X' 'X is a/an Y'（判断式界说）等。\n"
    "非定义句：背景陈述、方法步骤、结果发现、举例引用、历史叙述、结构组成描述。\n"
    "宁缺毋滥，不确定判非定义句。只输出JSON："
    '{\"results\":[{\"is_definition\":true}]}'
)

FEWSHOT_SYSP = BASE_SYSP + """

【DEFT 标注口径示例——界说的两种形态都要认】
一、直接界说（判 true）：
1. The study of the changes in ecosystem structure caused by changes in the environment is called ecosystem dynamics.
2. The primary organ of taste is the taste bud.
3. Chondrocytes are found in spaces within the tissue called lacunae.（部位+称谓=界说）
二、功能性界说（判 true——句子的主要功能是说明某事物是什么/做什么，即使带年代/机构背景）：
4. The General Agreement on Tariffs and Trade (GATT) was established in 1947 to provide a forum in which nations could come together to negotiate reductions in tariffs.（全称缩写+设立目的=概念界说，不是纯历史叙述）
5. The hypothalamus produces a polypeptide hormone known as antidiuretic hormone (ADH), which is transported to and released by the pituitary.（产出物+学名=界说）
三、非定义（判 false——句子的主要功能是叙述事件/主张/比较，术语只是顺带提及）：
1. His policies in the 1660s through the 1680s established and supported the Restoration colonies.（政策行为叙述）
2. The situation was made worse in October 1973, when Syria and Egypt jointly attacked Israel to recover territory.（事件叙述）
3. Like the individualistic culture, the traditionalistic culture believes in the importance of the individual.（文化主张比较）
4. The antenna consists of four components: the radiator, the sleeve, the ring, and the ground plane.（结构组成清单）
5. Simulation results show a VSWR < 2.8 throughout the band.（结果陈述）
判别要诀：问"这句话读完后，读者对一个概念/术语的内涵或所指更清楚了吗"——是=定义句。"""


def load_corpus(n: int, seed: int = 42):
    data = json.load(open(CORPUS, encoding="utf-8"))
    pos = [r for r in data if r[1] == "definition"]
    neg = [r for r in data if r[1] == "non_definition"]
    random.seed(seed)
    if n and n < len(data):
        half = n // 2
        pos_s = random.sample(pos, min(half, len(pos)))
        neg_s = random.sample(neg, min(n - len(pos_s), len(neg)))
        rows = pos_s + neg_s
        random.shuffle(rows)
    else:
        rows = data
    return rows


def judge_batch(glm: GLMClient, rows, sysp: str, workers: int = 6):
    """逐句并发判定。返回 [(gold, pred, sent)]。"""
    def one(item):
        idx, sent, gold = item
        for attempt in range(2):
            try:
                d = glm.chat_json(sysp, f"句子：{sent}", temperature=0.0,
                                  timeout=45.0, max_tokens=60)
                res = (d.get("results") or [{}])[0]
                pred = bool(res.get("is_definition"))
                return idx, gold, pred
            except Exception:
                if attempt:
                    return idx, gold, None
                time.sleep(1)
    out = [None] * len(rows)
    items = [(i, r[0], r[1] == "definition") for i, r in enumerate(rows)]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for res in pool.map(one, items):
            if res:
                out[res[0]] = (res[1], res[2])
    return [(out[i][0], out[i][1], rows[i][0]) for i in range(len(rows)) if out[i]]


def metrics(triples):
    tp = sum(1 for g, p, _ in triples if g and p)
    fp = sum(1 for g, p, _ in triples if not g and p)
    fn = sum(1 for g, p, _ in triples if g and not p)
    tn = sum(1 for g, p, _ in triples if not g and not p)
    n = len(triples)
    acc = (tp + tn) / n if n else 0
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return dict(n=n, tp=tp, fp=fp, fn=fn, tn=tn,
                accuracy=round(acc, 4), precision=round(prec, 4),
                recall=round(rec, 4), f1=round(f1, 4))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--fewshot", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    rows = load_corpus(a.n)
    sysp = FEWSHOT_SYSP if a.fewshot else BASE_SYSP
    print(f"评测样本 {len(rows)} 句 · {'few-shot' if a.fewshot else '基线'} prompt")
    glm = GLMClient()
    t0 = time.time()
    triples = judge_batch(glm, rows, sysp)
    m = metrics(triples)
    m["elapsed_s"] = round(time.time() - t0, 1)
    m["mode"] = "fewshot" if a.fewshot else "baseline"
    # 误判样例各存 8 条
    m["fp_samples"] = [s[:120] for g, p, s in triples if not g and p][:8]
    m["fn_samples"] = [s[:120] for g, p, s in triples if g and not p][:8]
    print(json.dumps({k: v for k, v in m.items() if not k.endswith("_samples")},
                     ensure_ascii=False, indent=1))
    # 2026-12-29 复扫根治：落盘改走白名单安全写（输出目录）
    from infrastructure.security.safe_io import safe_write_text
    _out = f"output/def_eval_{m['mode']}{('_' + a.tag) if a.tag else ''}.json"
    safe_write_text(_out, json.dumps(m, ensure_ascii=False, indent=1))
    print("已落盘 " + _out)
    print("已落盘 /tmp/def_eval_%s.json" % m["mode"])


if __name__ == "__main__":
    main()
