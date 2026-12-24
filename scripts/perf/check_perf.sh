#!/usr/bin/env bash
# 性能压测防呆自检：确保只在【性能版 + 本地模型】模式下执行压测。
#
# 背景：500 并发压测若误打在完整版（GLM API 模式）上，会触发智谱限流风暴
# （429/并发超限），且测试结果无效。本脚本在压测前强制校验：
#   1. 后端 /health 的 edition == perf（性能版开关已打开）
#   2. llm_model 不是智谱 GLM（必须指向本地 vLLM 模型）
#
# 用法：bash scripts/perf/check_perf.sh  （退出码 0=可以压测，1=不满足条件）

set -uo pipefail
BASE="${PERF_BASE_URL:-http://127.0.0.1:8000}"
API_KEY="${PERF_API_KEY:-}"

HEALTH=$(curl -s --max-time 5 "${BASE}/health" 2>/dev/null) || {
    echo "❌ 后端不可达: $BASE/health（先启动服务）"; exit 1; }

EDITION=$(echo "$HEALTH" | python3 -c "import json,sys; print(json.load(sys.stdin).get('edition',''))" 2>/dev/null)
MODEL=$(echo "$HEALTH" | python3 -c "import json,sys; print(json.load(sys.stdin).get('llm_model',''))" 2>/dev/null)

FAIL=0
if [ "$EDITION" != "perf" ]; then
    echo "❌ 当前 edition=$EDITION（非 perf）。请设置 SEMANTIC_EDITION=perf 后重启服务"; FAIL=1
else
    echo "✅ 性能版开关已打开（edition=perf）"
fi
case "$MODEL" in
    glm*|GLM*)
        echo "❌ llm_model=$MODEL 仍是智谱 GLM——500 并发会打爆 API 限额！"
        echo "   请设置 GLM_BASE_URL=http://127.0.0.1:18000/v1 GLM_MODEL=<本地模型名> 后重启"; FAIL=1 ;;
    "")
        echo "❌ 未读到 llm_model"; FAIL=1 ;;
    *)
        echo "✅ 本地模型: $MODEL" ;;
esac

if [ "$FAIL" = "1" ]; then
    echo; echo "结论：⛔ 禁止压测，先满足上述条件。"; exit 1
fi
echo; echo "结论：✅ 可以开始压测：python3 scripts/perf/bench19.py"
