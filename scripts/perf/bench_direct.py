"""vLLM 本地大模型 4090 PoC 压测脚本。

目标：测单卡 4090 跑 Qwen2.5-7B-Instruct-AWQ 在语义工具库真实 prompt 形态下的
并发能力（吞吐 / P95 / JSON 合法率），阶梯加压，结果落盘 JSON + Markdown 表。

用法：/root/autodl-tmp/vllm_env/bin/python bench.py [--base http://127.0.0.1:18000]
"""
from __future__ import annotations

import argparse
import os
import asyncio
import json
import re
import statistics
import time

import aiohttp

# ---- 三档真实 prompt（形态取自 semantic_service.py 性能版链路）----
KW_SYSP = ("你是文献信息提取专家。从给定文献全文前3000字中提取摘要和关键词。\n"
           "摘要：文献的核心内容概述（100-300字）\n"
           "关键词：3-8个专业术语\n"
           '只输出JSON：{"data":{"abstract":"...","keywords":["词1","词2"]}}')

DEF_SYSP = (
    "你是科技文献概念定义识别专家。从给定文本中抽取概念定义句。\n"
    "定义句：解释某个概念/术语是什么的句子——X是指Y / X指Y / X是一种Y / X定义为Y / "
    "X即Y / X称为Y / X指的是Y / X属于Y的类别 / 编号定义标签 / 数学条件式定义。\n"
    "【英文定义句两形态都要认】直接界说：...is called... / 功能性界说：全称缩写+设立目的=界说。\n"
    "判别要诀：读完后读者对某概念的内涵或所指更清楚了=定义句。\n"
    "非定义句（不抽）：描述重要性/作用/意义；方法步骤；结果；公式符号说明；括号缩写对照；章节标题。\n"
    "只抽真正的概念定义句，宁缺毋滥，没有就返回空列表。\n"
    '每条输出：sentence、concept、pattern、confidence（0-1）。只输出JSON：'
    '{"results":[{"sentence":"","concept":"","pattern":"","confidence":0.9}]}')

# 真实科技文献文本（天线/语义计算领域，压测用，循环拼到目标长度）
BASE_TEXT = (
    "语义计算工具库面向科技文献提供十九项语义分析功能，包括语步识别、关键词提取、"
    "自动分类、研究问题抽取、引用句识别、概念定义句识别、命名实体识别与关系抽取等。"
    "系统采用大语言模型驱动的分析链路，对输入文献进行分段处理与结构化输出。"
 "波束成形技术通过调节阵列各阵元的相位权重实现空间信号定向传输，其性能以波束增益、"
    "旁瓣电平与主瓣宽度衡量。自适应波束成形算法能够根据环境变化动态调整权重向量。"
    "深度学习方法近年来被引入波达方向估计任务，卷积神经网络从协方差矩阵中提取空域特征。"
    "术语的定义句识别是构建领域知识图谱的重要前置步骤，定义句通常呈现属加种差的构式。")

SCENARIOS = {
    # 名字: (sysp, 输入字符数, max_tokens, 描述)
    "kw_short": (KW_SYSP, 800, 400, "短输入·关键词提取（对照档）"),
    "kw_std": (KW_SYSP, 3000, 400, "标准档·关键词提取（≈性能版主力形态）"),
    "def_fewshot": (DEF_SYSP, 3000, 500, "长prompt·定义句识别（few-shot）"),
}


def build_user_text(n_chars: int) -> str:
    text, n = "", len(BASE_TEXT)
    while len(text) < n_chars:
        text += BASE_TEXT
    return text[:n_chars]


async def one_request(session, url, model, sysp, user_text, max_tokens, results):
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": sysp},
                     {"role": "user", "content": "文献全文：\n" + user_text}],
        "temperature": 0.0, "max_tokens": max_tokens,
    }
    t0 = time.perf_counter()
    try:
        async with session.post(url + "/v1/chat/completions", json=payload) as resp:
            body = await resp.json()
            dt = time.perf_counter() - t0
            content = (body.get("choices") or [{}])[0].get("message", {}).get("content", "")
            json_ok = _json_ok(content)
            results.append({"ok": resp.status == 200, "dt": dt, "json_ok": json_ok})
    except Exception:
        results.append({"ok": False, "dt": time.perf_counter() - t0, "json_ok": False})


def _json_ok(content: str) -> bool:
    """考察输出可用性：能解析出 JSON 对象（允许 ```json 围栏）。"""
    m = re.search(r"\{.*\}", content, re.S)
    if not m:
        return False
    try:
        obj = json.loads(m.group(0))
        return isinstance(obj, dict)
    except Exception:
        return False


async def run_stage(base, model, scenario, concurrency, duration):
    sysp, n_chars, max_tokens, _desc = SCENARIOS[scenario]
    user_text = build_user_text(n_chars)
    url = base.rstrip("/")
    results: list[dict] = []
    stop_at = time.perf_counter() + duration
    connector = aiohttp.TCPConnector(limit=0)
    async with aiohttp.ClientSession(connector=connector,
                                     timeout=aiohttp.ClientTimeout(total=600)) as session:
        async def worker():
            while time.perf_counter() < stop_at:
                await one_request(session, url, model, sysp, user_text, max_tokens, results)

        workers = [asyncio.create_task(worker()) for _ in range(concurrency)]
        await asyncio.gather(*workers)

    oks = [r for r in results if r["ok"]]
    dts = sorted(r["dt"] for r in oks)
    n = len(dts)
    stage = {
        "scenario": scenario, "concurrency": concurrency, "duration": duration,
        "completed": len(results), "ok": len(oks),
        "throughput_rps": round(len(oks) / duration, 2),
        "p50": round(dts[n // 2], 2) if n else None,
        "p95": round(dts[min(n - 1, int(n * 0.95))], 2) if n else None,
        "p99": round(dts[min(n - 1, int(n * 0.99))], 2) if n else None,
        "json_ok_rate": round(sum(1 for r in oks if r["json_ok"]) / len(oks), 4) if oks else 0,
    }
    print(f"[{scenario}] c={concurrency:<4} 吞吐={stage['throughput_rps']:>7} rps  "
          f"P50={stage['p50']}s  P95={stage['p95']}s  P99={stage['p99']}s  "
          f"JSON合法率={stage['json_ok_rate']:.1%}  失败={len(results)-len(oks)}")
    return stage


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.getenv("PERF_VLLM_URL", "http://127.0.0.1:18000"))
    ap.add_argument("--model", default="qwen25-7b-awq")
    ap.add_argument("--stages", default="25,50,100,200,400")
    ap.add_argument("--duration", type=int, default=60)
    ap.add_argument("--scenario", default="kw_std")
    args = ap.parse_args()

    print(f"目标: {args.base}  模型: {args.model}  场景: {args.scenario}  "
          f"每档 {args.duration}s")
    stages = []
    for c in [int(x) for x in args.stages.split(",")]:
        stage = await run_stage(args.base, args.model, args.scenario, c, args.duration)
        stages.append(stage)
        if stage["ok"] == 0:  # 服务被打崩就停
            print("!! 全部失败，终止加压")
            break

    out = {"base": args.base, "model": args.model, "scenario": args.scenario,
           "gpu": "RTX 4090 24G", "ts": time.strftime("%F %T"), "stages": stages}
    fn = fos.path.join(os.path.dirname(os.path.abspath(__file__)), "bench_{args.scenario}_{int(time.time())}.json"
    with open(fn, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("结果已落盘:", fn)


if __name__ == "__main__":
    asyncio.run(main())
