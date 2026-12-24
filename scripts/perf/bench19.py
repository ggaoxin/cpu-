"""19 个性能版功能点 × 500 并发全链路压测（FastAPI 后端 + 本地 vLLM）。

每个功能点单独 500 并发持续 60s，统计：吞吐 / P50 / P95 / HTTP失败 / 业务失败
（success=false 视为不正常）。逐接口串行执行，接口间休整 8s 清空推理队列。
"""
from __future__ import annotations

import asyncio
import json
import statistics
import time

import aiohttp

import os
# 环境变量可覆盖（PERF_BASE_URL / PERF_API_KEY），默认本机后端
BASE = os.getenv("PERF_BASE_URL", "http://127.0.0.1:8000/api/v1")
API_KEY = os.getenv("PERF_API_KEY", "0d337d5d86c3c3cea7aeb6721977b907443f1b3f1872fff2d305073c49535310")
CONC = 500
DURATION = 60

ZH = ("语义计算工具库面向科技文献提供十九项语义分析功能。波束成形技术通过调节阵列各阵元的"
      "相位权重实现空间信号定向传输，其性能以波束增益与旁瓣电平衡量。深度学习方法近年来被引入"
      "波达方向估计任务。自适应波束成形算法是指能够根据环境变化动态调整权重向量的算法。")
EN_ABS = ("Background: Semantic computing has become a fundamental infrastructure for literature analysis. "
          "Objective: This paper proposes a beamforming optimization framework for array signal processing. "
          "Methods: We design a deep neural network to estimate direction of arrival from covariance matrices. "
          "Results: Experiments show the method improves accuracy by 12% over baselines. "
          "Conclusion: The framework provides a new solution for adaptive signal processing.")
FUND = ("本项目申请书围绕阵列信号处理的智能化展开。研究内容主要包括三个方面：首先研究基于深度学习的"
        "波达方向估计方法；其次研究自适应波束成形算法优化。预期目标是建成一套原型系统并发表高水平论文。"
        "本结题报告总结了课题执行情况与主要成果。")
CIT = ("卷积神经网络在文献[1]中被首次用于波达方向估计。文献[2]指出传统波束成形方法在高信噪比下性能更优。"
       "文献[3]的错误主要在于忽略了阵列互耦效应。")
DOCS = ["波束成形技术通过调节阵列各阵元相位权重实现空间信号定向传输，旁瓣电平是关键指标。",
        "阵列信号处理中波达方向估计利用协方差矩阵特征分解确定信源方位，多重信号分类算法应用广泛。",
        "卷积神经网络从时频图中提取特征，用于语音识别与声源定位任务，准确率显著提升。",
        "语义计算工具库面向科技文献提供语步识别与关键词提取功能，支持批量文档处理。"]
PSETS = [{"cluster_id": "C01", "topic_name": "阵列信号处理",
          "phrases": ["波束成形", "协方差矩阵", "多重信号分类"]},
         {"cluster_id": "C02", "topic_name": "深度学习应用",
          "phrases": ["卷积神经网络", "时频图", "声源定位"]}]
SR_META = [{"document_id": f"DOC{i+1:03d}", "title": f"研究{i+1}", "year": "2025", "source": "压测"} for i in range(4)]

FPS = [
    ("move_recognition", "mr_zh_abstract", {"text": ZH, "params": {}}),
    ("move_recognition", "mr_en_abstract", {"text": EN_ABS, "params": {}}),
    ("move_recognition", "mr_zh_fund", {"text": FUND, "params": {}}),
    ("auto_classification", "ac_zh", {"text": ZH, "params": {}}),
    ("auto_classification", "ac_en", {"text": EN_ABS, "params": {}}),
    ("auto_classification", "ac_domain", {"text": ZH, "params": {"domain": "电子信息"}}),
    ("keyword_recognition", "kw_zh", {"text": ZH, "params": {}}),
    ("keyword_recognition", "kw_en", {"text": EN_ABS, "params": {}}),
    ("research_question", "rq_identify", {"text": ZH, "params": {}}),
    ("citation_recognition", "cr_sentiment", {"text": CIT + ZH, "params": {}}),
    ("citation_recognition", "cr_intent", {"text": CIT + ZH, "params": {}}),
    ("concept_definition", "cd_identify", {"text": ZH, "params": {}}),
    ("ner", "ner_general", {"text": ZH, "params": {}}),
    ("ner", "ner_research", {"text": ZH, "params": {}}),
    ("ner", "ner_domain", {"text": ZH, "params": {"domain": "电子信息"}}),
    ("ner", "ner_relation", {"text": ZH, "params": {}}),
    ("deep_clustering", "dc_cluster", {"texts": DOCS, "params": {}}),
    ("cluster_labeling", "cl_label", {"params": {"cluster_phrase_sets": PSETS}}),
    ("structured_review", "sr_review", {"texts": DOCS, "params": {
        "topic_or_keywords": "阵列信号处理", "document_metadata": SR_META}}),
]


async def hammer(item, fp, body):
    url = f"{BASE}/{item}/{fp}"
    results = []
    stop_at = time.perf_counter() + DURATION
    conn = aiohttp.TCPConnector(limit=0)
    async with aiohttp.ClientSession(connector=conn,
                                     timeout=aiohttp.ClientTimeout(total=300)) as s:
        async def worker():
            while time.perf_counter() < stop_at:
                t0 = time.perf_counter()
                try:
                    async with s.post(url, json=body,
                                      headers={"X-API-Key": API_KEY}) as resp:
                        raw = await resp.json()
                        results.append({
                            "http": resp.status,
                            "ok": resp.status == 200 and bool(raw.get("success")),
                            "dt": time.perf_counter() - t0,
                        })
                except Exception:
                    results.append({"http": 0, "ok": False, "dt": time.perf_counter() - t0})
        await asyncio.gather(*[asyncio.create_task(worker()) for _ in range(CONC)])

    http_ok = [r for r in results if r["http"] == 200]
    biz_ok = [r for r in results if r["ok"]]
    dts = sorted(r["dt"] for r in biz_ok) or [0]
    n = len(dts)
    return {
        "fp": fp, "total": len(results),
        "http_fail": len(results) - len(http_ok),
        "biz_fail": len(http_ok) - len(biz_ok),
        "rps": round(len(biz_ok) / DURATION, 2),
        "p50": round(dts[n // 2], 1), "p95": round(dts[min(n - 1, int(n * .95))], 1),
        "p99": round(dts[min(n - 1, int(n * .99))], 1),
    }


async def main():
    out = []
    print(f"19 功能点 × {CONC} 并发 × {DURATION}s（后端 perf + 本地 vLLM）\n")
    for item, fp, body in FPS:
        t0 = time.time()
        r = await hammer(item, fp, body)
        out.append(r)
        verdict = "✅" if r["http_fail"] == 0 and r["biz_fail"] == 0 else "❌"
        print(f"{verdict} {fp:16s} 完成={r['total']:>5} 吞吐={r['rps']:>6}rps "
              f"P50={r['p50']:>5}s P95={r['p95']:>5}s HTTP失败={r['http_fail']} 业务失败={r['biz_fail']}")
        json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    f"bench19_500c_{int(time.time())}.json"), "w"),
                  ensure_ascii=False, indent=1)
        await asyncio.sleep(8)  # 休整：清空 vLLM 推理队列
    bad = [r for r in out if r["http_fail"] or r["biz_fail"]]
    print(f"\n==== 汇总：{19 - len(bad)}/19 全绿 ====")
    for r in bad:
        print("  异常:", r["fp"], "HTTP失败", r["http_fail"], "业务失败", r["biz_fail"])


if __name__ == "__main__":
    asyncio.run(main())
