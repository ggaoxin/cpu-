# 性能版压测工具（昇腾 910C / GPU 通用）

> **约束（用户约定）**：本目录所有工具仅服务于**性能版（EDITION=perf）**，
> 不触碰完整版任何代码路径；压测时必须打开性能版开关并指向本地 vLLM 模型。

## 文件

| 文件 | 用途 |
|---|---|
| `check_perf.sh` | **压测前必跑**的防呆自检：校验 edition=perf 且模型为本地 vLLM（防止误打 GLM API 造成限流风暴） |
| `serve_ascend.sh` | 910C 上启动 vLLM（docker 镜像路线，Qwen2.5-7B BF16） |
| `bench19.py` | 主测试：19 个功能点 × 500 并发全链路压测 |
| `bench_direct.py` | 直连 vLLM 阶梯压测（25→500 并发，测模型裸吞吐基线） |

## 标准流程（910C 机房）

```bash
# ① 启动本地模型（模型目录 + docker 镜像由离线部署包提供）
bash scripts/perf/serve_ascend.sh /path/to/Qwen2.5-7B-Instruct-BF16

# ② 性能版模式起后端（5 个环境变量，零代码改动；完整版不受影响）
export SEMANTIC_EDITION=perf
export GLM_BASE_URL=http://127.0.0.1:18000/v1
export GLM_MODEL=qwen25-7b-bf16          # 与 serve_ascend.sh 的 --served-model-name 一致
export GLM_API_KEY=local-910c            # 任意非空占位
export GLM_MAX_CONCURRENCY=600           # 解除默认 6 并发信号量
bash scripts/start_all.sh

# ③ 防呆自检（必须通过才继续）
bash scripts/perf/check_perf.sh

# ④ 压测
python3 scripts/perf/bench19.py                     # 19 功能点 × 500 并发
python3 scripts/perf/bench_direct.py --stages 25,100,500   # 直连基线（可选）
```

## 环境变量

| 变量 | 默认 | 说明 |
|---|---|---|
| `PERF_BASE_URL` | http://127.0.0.1:8000 | 后端地址（含 /api/v1 由脚本拼） |
| `PERF_API_KEY` | 内置测试密钥 | 后端鉴权密钥 |
| `PERF_VLLM_URL` | http://127.0.0.1:18000 | bench_direct 的 vLLM 地址 |

## 4090 基线对照（2026-12-24 实测，单卡 24G）

- 19/19 功能点 500 并发零失败；JSON 合法率 100%
- 轻量层 P95 27~70s；重量层 70~281s（单卡 9 rps 吞吐上限下的排队）
- 详见离线部署包《500并发全链路压测报告_19功能点.md》

## 注意

1. 压测接口间休整 ≥ 上轮 P99（bench19 已内置编排；重型接口连续猛打会因长尾
   叠加把后端→vLLM 连接池打爆——4090 轮实测教训）
2. `cl_label` 需 `params.cluster_phrase_sets`（list[{cluster_id,topic_name,phrases}]）；
   `sr_review` 需 `params.topic_or_keywords` + `document_metadata[].document_id` 三位补零
   （DOC001）——bench19.py 的 FPS 列表已内置正确参数
3. 完整版回归：性能测试完成后 `unset` 上述 5 个环境变量重启服务即回到完整版
