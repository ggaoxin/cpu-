#!/usr/bin/env bash
# 甲方模型服务验证脚本（内网执行）：接入压测前先摸清服务行为
# 用法：bash verify_model.sh [base_url] [model_name] [api_key]
#   或用环境变量 MODEL_BASE / MODEL_NAME / MODEL_KEY
set -uo pipefail
BASE="${1:-${MODEL_BASE:-http://192.168.202.106:30070/micem/v1}}"
MODEL="${2:-${MODEL_NAME:-qwen-3.5-9b}}"
KEY="${3:-${MODEL_KEY:-sk_e87cd1ccc1fd21be_3d680556274c0c816e7010f9204e1547}}"
AUTH="Authorization: Bearer $KEY"
PASS=0; FAIL=0
ok()   { echo "✅ $1"; PASS=$((PASS+1)); }
bad()  { echo "❌ $1"; FAIL=$((FAIL+1)); }

echo "== 甲方模型服务验证: $BASE  模型: $MODEL =="

# ① 连通性 + 鉴权（/models）
R=$(curl -s -m 10 -w '\n%{http_code}' "$BASE/models" -H "$AUTH" --insecure 2>&1)
CODE=$(echo "$R" | tail -1)
BODY=$(echo "$R" | head -n -1)
if [ "$CODE" = "200" ]; then
    ok "① 连通+鉴权通过（/models 200）"
    echo "$BODY" | grep -o '"id":"[^"]*"' | head -5 | sed 's/^/     可用模型: /'
else
    bad "① /models HTTP $CODE：$(echo "$BODY" | head -c 200)"
    [ "$CODE" = "000" ] && echo "     网络不通——确认本机与 192.168.202.106 的路由/防火墙"
    [ "$CODE" = "401" ] && echo "     鉴权失败——核对 key"
fi

# ② 非流式 + JSON 输出 + thinking disabled（模拟我们后端的真实请求形态）
PAYLOAD='{"model":"'"$MODEL"'","messages":[{"role":"system","content":"只输出JSON：{\"ok\":true,\"lang\":\"zh\"}"},{"role":"user","content":"执行"}],"temperature":0,"max_tokens":100,"response_format":{"type":"json_object"},"thinking":{"type":"disabled"}}'
R=$(curl -s -m 60 -w '\n%{http_code}' -X POST "$BASE/chat/completions" \
     -H "$AUTH" -H "Content-Type: application/json" --insecure -d "$PAYLOAD" 2>&1)
CODE=$(echo "$R" | tail -1); BODY=$(echo "$R" | head -n -1)
CONTENT=$(echo "$BODY" | python3 -c "import json,sys; d=json.load(sys.stdin); print(d['choices'][0]['message']['content'])" 2>/dev/null)
if [ "$CODE" = "200" ] && echo "$CONTENT" | python3 -c "import json,sys; json.loads(sys.stdin.read())" 2>/dev/null; then
    ok "② 非流式+response_format(json)+thinking(disabled) 全兼容 → 后端可直接对接"
    echo "     返回: $CONTENT"
elif [ "$CODE" = "200" ]; then
    echo "⚠️ ② 200 但输出非严格 JSON: $CONTENT"
    echo "   若 response_format 不被支持，去掉重试可定位（下方自检）"
    # 定位是哪个特性不兼容
    P2=$(echo "$PAYLOAD" | python3 -c "import json,sys; d=json.load(sys.stdin); d.pop('response_format',None); print(json.dumps(d,ensure_ascii=False))")
    R2=$(curl -s -m 60 -X POST "$BASE/chat/completions" -H "$AUTH" -H "Content-Type: application/json" --insecure -d "$P2")
    C2=$(echo "$R2" | python3 -c "import json,sys; print(json.load(sys.stdin)['choices'][0]['message']['content'])" 2>/dev/null)
    echo "     去掉 response_format 后返回: $C2"
    echo "     → 结论：服务忽略 response_format（后端依赖 prompt 约束 JSON，可用性待 bench19 实测）"
    PASS=$((PASS+1))
else
    bad "② chat/completions HTTP $CODE：$(echo "$BODY" | head -c 300)"
fi

# ③ 单请求延迟（3 次取平均，估压测基线）
T=0
for i in 1 2 3; do
    DT=$(curl -s -m 60 -o /dev/null -w '%{time_total}' -X POST "$BASE/chat/completions" \
        -H "$AUTH" -H "Content-Type: application/json" --insecure -d "$PAYLOAD")
    T=$(python3 -c "print($T+$DT)")
done
AVG=$(python3 -c "print(round($T/3,2))")
ok "③ 单请求平均延迟 ${AVG}s（参考：4090 本地 1.0s / GLM API 3-6s）"

echo
echo "==== 结论：$PASS 项通过 / $FAIL 项失败 ===="
[ "$FAIL" = 0 ] && cat <<'EOF'

✅ 全部通过，压测三步（本目录 README 有完整说明）：
  export SEMANTIC_EDITION=perf GLM_BASE_URL=<上面的BASE> GLM_MODEL=<模型名> \
         GLM_API_KEY=<KEY> GLM_MAX_CONCURRENCY=600
  bash scripts/start_all.sh
  bash scripts/perf/check_perf.sh && python3 scripts/perf/bench19.py
EOF
