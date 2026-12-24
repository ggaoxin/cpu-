#!/bin/bash
# 910C 昇腾版 vLLM 服务（docker 镜像路线）
# 镜像: quay.io/ascend/vllm-ascend:v0.35.0rc1（Atlas A2 系列，含 CANN/TorchNPU 全套）
# 模型: Qwen2.5-7B-Instruct BF16（128G 显存不量化，KV cache ~110G）
# 用法: bash serve_ascend.sh [模型目录，默认 ./model/Qwen2.5-7B-Instruct-BF16]

set -euo pipefail
MODEL_DIR="${1:-$(dirname "$0")/../model/Qwen2.5-7B-Instruct-BF16}"
PORT=18000
NAME=vllm-910c

# 前置自检
npu-smi info >/dev/null 2>&1 || { echo "❌ npu-smi 不可用：请确认 NPU 驱动已安装"; exit 1; }
docker image inspect vllm-ascend:v0.35.0rc1 >/dev/null 2>&1 \
  || { echo "❌ 镜像未加载：docker load < image/vllm-ascend_v0.35.0rc1_A2.tar"; exit 1; }
[ -f "$MODEL_DIR/config.json" ] || { echo "❌ 模型目录无效: $MODEL_DIR"; exit 1; }

docker rm -f $NAME 2>/dev/null || true
docker run -d --name $NAME \
  --device /dev/davinci0 --device /dev/davinci_manager --device /dev/devmm_svm \
  --device /dev/hisi_hdc -v /usr/local/dcmi:/usr/local/dcmi -v /usr/local/bin/npu-smi:/usr/local/bin/npu-smi \
  -v /usr/local/Ascend/driver:/usr/local/Ascend/driver \
  -v "$(cd "$MODEL_DIR" && pwd)":/model:ro \
  -p $PORT:8000 \
  vllm-ascend:v0.35.0rc1 \
  vllm serve /model \
    --served-model-name qwen25-7b-bf16 \
    --max-model-len 8192 \
    --gpu-memory-utilization 0.92 \
    --max-num-seqs 512 \
    --disable-log-requests

echo "等待就绪（首次加载约 1-3 分钟）..."
for i in $(seq 1 60); do
  sleep 5
  if curl -s http://127.0.0.1:$PORT/v1/models 2>/dev/null | grep -q qwen; then
    echo "✅ vLLM 就绪: http://127.0.0.1:$PORT/v1  模型名 qwen25-7b-bf16"
    docker logs $NAME 2>&1 | grep -E "KV cache size|Maximum concurrency" | tail -2
    exit 0
  fi
done
echo "❌ 120 秒未就绪，查日志: docker logs $NAME"; exit 1
