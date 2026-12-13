# 语义计算工具库 API 接口文档

> 版本：2026-12-04 · 覆盖 19 个功能点、67 组"功能点 × 输入方式"接口
> 本文档全部调用示例与响应示例均与前端工具页**逐字节同源**：载荷取自页面"API 调用示例"，
> 响应取自用同一载荷对真实服务的实测快照（2026-12-04 采集；示例地址已随网关切换更新）。

## 1. 通用约定

### 1.1 服务地址

| 环境 | Base URL | 鉴权头 |
|---|---|---|
| 网关入口（推荐） | `http://192.168.202.109:31877/dma/sem` | `Authorization: Bearer <API密钥>` |
| 本机/内网直连 | `http://<主机>:8000` | `X-API-Key: <API密钥>` |

> ⚠️ 公网反向代理**不转发自定义 `X-API-Key` 头**，公网调用必须使用标准 `Authorization: Bearer`；
> 直连后端则只认 `X-API-Key`。两通道各自用对应用法头即可，密钥相同。

### 1.2 鉴权

服务端开启 `API_AUTH_ENABLED` 后所有请求需鉴权（两种写法）：

```
X-API-Key: <你的API密钥>              # 直连后端
Authorization: Bearer <你的API密钥>   # 公网入口（Bearer 经代理透传）
```

### 1.3 统一响应信封

| 字段 | 类型 | 说明 |
|---|---|---|
| code | integer | 0=成功；非 0 见错误码表 |
| message | string | 状态说明；失败时为可直接展示的原因 |
| data | object | 业务数据（结构随功能点而异） |
| meta | object | 请求元数据（request_id/task_id/record_id/耗时等） |

### 1.4 批量接口响应信封

批量文本/批量文件接口的 `data` 为批次信封：

| 字段 | 类型 | 说明 |
|---|---|---|
| batch_id | string | 批次号 |
| input_type | string | texts / files |
| total / success_count / failed_count | integer | 篇数统计 |
| error_summary | string\|null | 失败原因汇总（全成功为 null） |
| results | array | 逐篇 `{index, status, code, record_id, result}`，失败项带 `error` |

### 1.5 错误码

| code | 含义 | 常见触发 |
|---|---|---|
| 0 | 成功 | — |
| 42201 | 输入不满足业务校验 | 语言不匹配；deep-cluster 少于 4 篇；citation 卡片字段缺失 |
| 50001 | 处理失败 | 大模型输出解析失败；文件解析失败 |
| HTTP 422 | 参数校验失败 | 缺必填字段、类型错误（FastAPI 校验层） |
| HTTP 401 (40101) | 鉴权失败 | 未带/带错密钥；经网关误用 X-API-Key（可能被代理剥离） |

### 1.6 输入方式与请求构造

| 输入方式 | Content-Type | 主字段形态 |
|---|---|---|
| 单文本 | application/json | 主文本字段（string） |
| 批量文本 | application/json | 主文本字段数组（string[] 或 {id,title,text}[]） |
| 单文件 | multipart/form-data | `file`（PDF/DOCX，自动解析） |
| 批量文件 | multipart/form-data | `files`（多文件，逐篇处理） |

> 文件模式的业务结果结构与对应文本模式一致（`data` 内逐篇 `result` 同构），
> 响应示例可参照同功能点的文本模式快照，信封差异见 1.4。

### 1.7 网关与超时

| 项 | 公网入口现状 | 建议 |
|---|---|---|
| 同步请求读超时 | 视网关配置而定（此前公网网关实测约 300s） | 重型批量错峰；必要时调大网关 `proxy_read_timeout` |
| 上传体积 | 受网关 `client_max_body_size` 限制 | 大 PDF 建议 ≤ 50MB |
| 并发额度 | GLM 侧同密钥限流（约 3 路并发稳定） | 批量错峰；本地部署大模型可解 |

## 2. 功能点索引

| # | 功能点 | toolId | 单文本 | 批量文本 | 单文件 | 批量文件 | 上游记录/集合 |
|---|---|---|---|---|---|---|---|
| 1 | 中文摘要语步识别 | `zh-abstract-move` | ✓ | ✓ | ✓ | ✓ | — |
| 2 | 英文摘要语步识别 | `en-abstract-move` | ✓ | ✓ | ✓ | ✓ | — |
| 3 | 中文基金项目语步识别 | `fund-move` | ✓ | ✓ | ✓ | ✓ | — |
| 4 | 中文科技文献分类 | `zh-classify` | ✓ | ✓ | ✓ | ✓ | — |
| 5 | 英文科技文献分类 | `en-classify` | ✓ | ✓ | ✓ | ✓ | — |
| 6 | 专业领域科技文献分类 | `domain-classify` | ✓ | ✓ | ✓ | ✓ | — |
| 7 | 中文科技文献关键词识别 | `zh-keyword` | ✓ | ✓ | ✓ | ✓ | — |
| 8 | 英文科技文献关键词识别 | `en-keyword` | ✓ | ✓ | ✓ | ✓ | — |
| 9 | 研究问题识别工具 | `rq-detect` | ✓ | ✓ | ✓ | ✓ | — |
| 10 | 引用情感识别 | `citation-sentiment` | ✓ | ✓ | ✓ | ✓ | — |
| 11 | 引用意图识别 | `citation-intent` | ✓ | ✓ | ✓ | ✓ | — |
| 12 | 概念定义句识别工具 | `definition-detect` | ✓ | ✓ | ✓ | ✓ | — |
| 13 | 中英文通用领域命名实体识别 | `general-ner` | ✓ | ✓ | ✓ | ✓ | — |
| 14 | 中英文通用科研实体识别 | `research-ner` | ✓ | ✓ | ✓ | ✓ | — |
| 15 | 专业领域科研实体识别 | `domain-ner` | ✓ | ✓ | ✓ | ✓ | — |
| 16 | 实体关系识别 | `relation-extract` | — | — | — | — | ✓ |
| 17 | 深度聚类工具 | `deep-cluster` | — | ✓ | — | ✓ | — |
| 18 | 聚类标签生成工具 | `cluster-label` | — | ✓ | — | — | — |
| 19 | 结构化自动综述工具 | `structured-review` | — | ✓ | — | ✓ | ✓ |

## 3. SDK 快速上手（Python）

项目自带 `semantic_toolkit_sdk`（仓库根目录 `semantic_toolkit_sdk/`，`pip install -e .` 或直接引入）：

```python
from semantic_toolkit_sdk import SemanticToolkitClient

client = SemanticToolkitClient(
    base_url="http://192.168.202.109:31877/dma/sem",   # 公网入口；直连改 http://<主机>:8000
    api_key="YOUR_API_KEY",
)

result = client.invoke_text(
    endpoint="/api/v1/move/abstract/zh/text",
    payload={"chinese_scientific_document_text": "<摘要全文>"},
)
print(result)
```

> SDK 内部使用 `Authorization: Bearer` 鉴权，公网/直连均可；`invoke_texts`/`invoke_file`/
> `invoke_files` 分别对应批量文本/单文件/批量文件。各工具 endpoint 见下文章节。

## 4. 中文摘要语步识别

> toolId：`zh-abstract-move` · 自动识别中文科技文献摘要中的研究背景、研究目的、研究方法、研究结果和研究结论，支持单文本、批量文本、单文件和批量文件四种调用方式。

### 4.1 单文本

**端点**：`POST /api/v1/move/abstract/zh/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,用于响应结果标识与可视化弹窗展示 |
| `chinese_scientific_abstract` | string | 必填 | 中文科技文献摘要 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/zh/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
  "chinese_scientific_abstract": "高校体育场馆管理正由经验管理向数据驱动的智慧治理转变，但仍面临数据孤岛与决策滞后等现实困境。本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。采用文献资料法和逻辑分析法，围绕数据治理与运营协同开展归纳分析。研究发现，数据要素汇聚能够重塑管理决策并优化资源配置，但数据治理体系与协同机制仍不完善。由此提出应构建数据治理体系并创新运营管理机制，以促进高校体育场馆可持续发展。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sentence_count": 5,
    "document_title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
    "document": {
      "title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
      "language": "zh",
      "abstract": "高校体育场馆管理正由经验管理向数据驱动的智慧治理转变，但仍面临数据孤岛与决策滞后等现实困境。本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。采用文献资料法和逻辑分析法，围绕数据治理与运营协同开展归纳分析。研究发现，数据要素汇聚能够重塑管理决策并优化资源配置，但数据治理体系与协同机制仍不完善。由此提出应构建数据治理体系并创新运营管理机制，以促进高校体育场馆可持续发展。"
    },
    "moves": [
      {
        "label": "研究背景",
        "text": "高校体育场馆管理正由经验管理向数据驱动的智慧治理转变，但仍面临数据孤岛与决策滞后等现实困境。",
        "start": 0,
        "end": 46,
        "confidence": 0.95,
        "sentence_indices": [
          0
        ]
      },
      {
        "label": "研究目的",
        "text": "本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。",
        "start": 46,
        "end": 83,
        "confidence": 0.92,
        "sentence_indices": [
          1
        ]
      },
      {
        "label": "研究方法",
        "text": "采用文献资料法和逻辑分析法，围绕数据治理与运营协同开展归纳分析。",
        "start": 83,
        "end": 115,
        "confidence": 0.92,
        "sentence_indices": [
          2
        ]
      },
      {
        "label": "研究结果",
        "text": "研究发现，数据要素汇聚能够重塑管理决策并优化资源配置，但数据治理体系与协同机制仍不完善。",
        "start": 115,
        "end": 159,
        "confidence": 0.88,
        "sentence_indices": [
          3
        ]
      },
      {
        "label": "研究结论",
        "text": "由此提出应构建数据治理体系并创新运营管理机制，以促进高校体育场馆可持续发展。",
        "start": 159,
        "end": 197,
        "confidence": 0.9,
        "sentence_indices": [
          4
        ]
      }
    ]
  },
  "meta": {
    "request_id": "req_688558218fcd4b35a7fb33853bd590e5",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 3388,
    "created_at": "2026-12-04T09:24:00.143967+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_1bb464fd20ab4111ad6d9f688aab2733",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_f2865d9c3ce94766aaa3758804955be2",
    "file_name": null
  }
}
```

### 4.2 批量文本

**端点**：`POST /api/v1/move/abstract/zh/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,用于响应结果标识与可视化弹窗展示 |
| `chinese_scientific_abstract` | object[] | 必填 | 中文科技文献摘要 |
| `chinese_scientific_abstract[].id` | string | 选填 | 批量文本条目编号 |
| `chinese_scientific_abstract[].title` | string | 选填 | 文献题名 |
| `chinese_scientific_abstract[].text` | string | 必填 | 用户输入的文本内容 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/zh/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "地震动记录选取的新视角：大数据与机器学习",
    "糖尿病肾病关键基因识别与潜在靶点分析",
    "融合多尺度特征的工业表面微小缺陷检测"
  ],
  "chinese_scientific_abstract": [
    {
      "id": "DEMO_1",
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
    },
    {
      "id": "DEMO_2",
      "title": "糖尿病肾病关键基因识别与潜在靶点分析",
      "text": "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
    },
    {
      "id": "DEMO_3",
      "title": "融合多尺度特征的工业表面微小缺陷检测",
      "text": "复杂工业表面中的裂纹、划痕和孔洞通常具有尺度差异大、边缘模糊及背景纹理干扰强等特点。本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。多个公开数据集上的实验结果表明，该方法能够提高检测准确率与召回率，同时保持较低的推理延迟，适用于智能制造在线质量检测。"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_b871f197aa914f398e6ba3465aeb6577",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_cfd51880b82243c8a1e308c4b5f674fa",
        "result": {
          "sentence_count": 4,
          "document_title": "地震动记录选取的新视角：大数据与机器学习",
          "document": {
            "title": "地震动记录选取的新视角：大数据与机器学习",
            "language": "zh",
            "abstract": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
          },
          "moves": [
            {
              "label": "研究背景",
              "text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。",
              "start": 0,
              "end": 63,
              "confidence": 0.93,
              "sentence_indices": [
                0,
                1
              ]
            },
            {
              "label": "研究目的",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.65
            },
            {
              "label": "研究方法",
              "text": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
              "start": 63,
              "end": 142,
              "confidence": 0.88,
              "sentence_indices": [
                2
              ]
            },
            {
              "label": "研究结果",
              "text": "实验结果表明，该方法能够提高记录选取的一致性，",
              "start": 142,
              "end": 165,
              "confidence": 0.872,
              "sentence_indices": [
                3
              ]
            },
            {
              "label": "研究结论",
              "text": "并为工程结构时程分析提供更可靠的输入。",
              "start": 165,
              "end": 184,
              "confidence": 0.85
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_ffb2774e692040a2a0b987fe086f43db",
        "result": {
          "sentence_count": 4,
          "document_title": "糖尿病肾病关键基因识别与潜在靶点分析",
          "document": {
            "title": "糖尿病肾病关键基因识别与潜在靶点分析",
            "language": "zh",
            "abstract": "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
          },
          "moves": [
            {
              "label": "研究背景",
              "text": "糖尿病肾病是糖尿病常见的微血管并发症。",
              "start": 0,
              "end": 19,
              "confidence": 0.9,
              "sentence_indices": [
                0
              ]
            },
            {
              "label": "研究目的",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.7
            },
            {
              "label": "研究方法",
              "text": "研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。",
              "start": 19,
              "end": 116,
              "confidence": 0.9,
              "sentence_indices": [
                1,
                2
              ]
            },
            {
              "label": "研究结果",
              "text": "结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，",
              "start": 116,
              "end": 145,
              "confidence": 0.8,
              "sentence_indices": [
                3
              ]
            },
            {
              "label": "研究结论",
              "text": "可为糖尿病肾病的精准诊疗提供参考。",
              "start": 145,
              "end": 162,
              "confidence": 0.85
            }
          ]
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_d3a517e6ad164927bd3a01f5457f9a83",
        "result": {
          "sentence_count": 3,
          "document_title": "融合多尺度特征的工业表面微小缺陷检测",
          "document": {
            "title": "融合多尺度特征的工业表面微小缺陷检测",
            "language": "zh",
            "abstract": "复杂工业表面中的裂纹、划痕和孔洞通常具有尺度差异大、边缘模糊及背景纹理干扰强等特点。本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。多个公开数据集上的实验结果表明，该方法能够提高检测准确率与召回率，同时保持较低的推理延迟，适用于智能制造在线质量检测。"
          },
          "moves": [
            {
              "label": "研究背景",
              "text": "复杂工业表面中的裂纹、划痕和孔洞通常具有尺度差异大、边缘模糊及背景纹理干扰强等特点。",
              "start": 0,
              "end": 42,
              "confidence": 0.92,
              "sentence_indices": [
                0
              ]
            },
            {
              "label": "研究目的",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.96
            },
            {
              "label": "研究方法",
              "text": "本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。",
              "start": 42,
              "end": 88,
              "confidence": 0.72
            },
            {
              "label": "研究结果",
              "text": "多个公开数据集上的实验结果表明，该方法能够提高检测准确率与召回率，同时保持较低的推理延迟，",
              "start": 88,
              "end": 133,
              "confidence": 0.922,
              "sentence_indices": [
                2
              ]
            },
            {
              "label": "研究结论",
              "text": "适用于智能制造在线质量检测。",
              "start": 133,
              "end": 147,
              "confidence": 0.83
            }
          ]
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_c71e4d37e3084f76a9965707f20a1d2c",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": n
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 4.3 单文件

**端点**：`POST /api/v1/move/abstract/zh/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `chinese_scientific_abstract` | file | 必填 | 中文科技文献文件（上传 PDF/DOCX/TXT） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/zh/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("chinese_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sentence_count": 5,
    "document_title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
    "document": {
      "title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
      "language": "zh",
      "abstract": "高校体育场馆管理正由经验管理向数据驱动的智慧治理转变，但仍面临数据孤岛与决策滞后等现实困境。本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。采用文献资料法和逻辑分析法，围绕数据治理与运营协同开展归纳分析。研究发现，数据要素汇聚能够重塑管理决策并优化资源配置，但数据治理体系与协同机制仍不完善。由此提出应构建数据治理体系并创新运营管理机制，以促进高校体育场馆可持续发展。"
    },
    "moves": [
      {
        "label": "研究背景",
        "text": "高校体育场馆管理正由经验管理向数据驱动的智慧治理转变，但仍面临数据孤岛与决策滞后等现实困境。",
        "start": 0,
        "end": 46,
        "confidence": 0.95,
        "sentence_indices": [
          0
        ]
      },
      {
        "label": "研究目的",
        "text": "本研究探究大数据赋能高校体育场馆智慧化建设的作用机理、现实困境与实现路径。",
        "start": 46,
        "end": 83,
        "confidence": 0.92,
        "sentence_indices": [
          1
        ]
      },
      {
        "label": "研究方法",
        "text": "采用文献资料法和逻辑分析法，围绕数据治理与运营协同开展归纳分析。",
        "start": 83,
        "end": 115,
        "confidence": 0.92,
        "sentence_indices": [
          2
        ]
      },
      {
        "label": "研究结果",
        "text": "研究发现，数据要素汇聚能够重塑管理决策并优化资源配置，但数据治理体系与协同机制仍不完善。",
        "start": 115,
        "end": 159,
        "confidence": 0.88,
        "sentence_indices": [
          3
        ]
      },
      {
        "label": "研究结论",
        "text": "由此提出应构建数据治理体系并创新运营管理机制，以促进高校体育场馆可持续发展。",
        "start": 159,
        "end": 197,
        "confidence": 0.9,
        "sentence_indices": [
          4
        ]
      }
    ]
  },
  "meta": {
    "request_id": "req_688558218fcd4b35a7fb33853bd590e5",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 3388,
    "created_at": "2026-12-04T09:24:00.143967+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_1bb464fd20ab4111ad6d9f688aab2733",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_f2865d9c3ce94766aaa3758804955be2",
    "file_name": null
  }
}
```

### 4.4 批量文件

**端点**：`POST /api/v1/move/abstract/zh/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `chinese_scientific_abstract` | file[] | 必填 | 中文科技文献文件（上传 PDF/DOCX/TXT） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/zh/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("chinese_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_b871f197aa914f398e6ba3465aeb6577",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_cfd51880b82243c8a1e308c4b5f674fa",
        "result": {
          "sentence_count": 4,
          "document_title": "地震动记录选取的新视角：大数据与机器学习",
          "document": {
            "title": "地震动记录选取的新视角：大数据与机器学习",
            "language": "zh",
            "abstract": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
          },
          "moves": [
            {
              "label": "研究背景",
              "text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。",
              "start": 0,
              "end": 63,
              "confidence": 0.93,
              "sentence_indices": [
                0,
                1
              ]
            },
            {
              "label": "研究目的",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.65
            },
            {
              "label": "研究方法",
              "text": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
              "start": 63,
              "end": 142,
              "confidence": 0.88,
              "sentence_indices": [
                2
              ]
            },
            {
              "label": "研究结果",
              "text": "实验结果表明，该方法能够提高记录选取的一致性，",
              "start": 142,
              "end": 165,
              "confidence": 0.872,
              "sentence_indices": [
                3
              ]
            },
            {
              "label": "研究结论",
              "text": "并为工程结构时程分析提供更可靠的输入。",
              "start": 165,
              "end": 184,
              "confidence": 0.85
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_ffb2774e692040a2a0b987fe086f43db",
        "result": {
          "sentence_count": 4,
          "document_title": "糖尿病肾病关键基因识别与潜在靶点分析",
          "document": {
            "title": "糖尿病肾病关键基因识别与潜在靶点分析",
            "language": "zh",
            "abstract": "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
          },
          "moves": [
            {
              "label": "研究背景",
              "text": "糖尿病肾病是糖尿病常见的微血管并发症。",
              "start": 0,
              "end": 19,
              "confidence": 0.9,
              "sentence_indices": [
                0
              ]
     
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 5. 英文摘要语步识别

> toolId：`en-abstract-move` · 自动识别英文科技文献摘要中的背景、目的、方法、结果和结论五类语步，支持单文本、批量文本、单文件和批量文件四种调用方式。

### 5.1 单文本

**端点**：`POST /api/v1/move/abstract/en/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `english_scientific_abstract` | string | 必填 | 英文科技论文摘要(含 SCI/EI 期刊及国际会议论文) |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/en/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "科技文献题目",
  "english_scientific_abstract": "Reinforcement learning can enhance vision-language model reasoning, but the effective mechanisms and limitations of multi-step sampling remain underexplored. This study investigates the behavioral difference between reinforcement-learning models and their base counterparts. Training dynamics and multi-sampling behavior are compared, followed by Multi-Group Policy Optimization. GRPO shows diversity collapse, while MUPO improves reasoning diversity and benchmark performance. Encouraging divergent solution paths improves the balance between accuracy and scalability."
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sentence_count": 5,
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目",
      "language": "en",
      "abstract": "Reinforcement learning can enhance vision-language model reasoning, but the effective mechanisms and limitations of multi-step sampling remain underexplored. This study investigates the behavioral difference between reinforcement-learning models and their base counterparts. Training dynamics and multi-sampling behavior are compared, followed by Multi-Group Policy Optimization. GRPO shows diversity collapse, while MUPO improves reasoning diversity and benchmark performance. Encouraging divergent solution paths improves the balance between accuracy and scalability."
    },
    "moves": [
      {
        "label": "背景",
        "text": "Reinforcement learning can enhance vision-language model reasoning, but the effective mechanisms and limitations of multi-step sampling remain underexplored.",
        "start": 0,
        "end": 157,
        "confidence": 0.9,
        "sentence_indices": [
          0
        ]
      },
      {
        "label": "目的",
        "text": "This study investigates the behavioral difference between reinforcement-learning models and their base counterparts.",
        "start": 158,
        "end": 274,
        "confidence": 0.9,
        "sentence_indices": [
          1
        ]
      },
      {
        "label": "方法",
        "text": "Training dynamics and multi-sampling behavior are compared, followed by Multi-Group Policy Optimization.",
        "start": 275,
        "end": 379,
        "confidence": 0.7,
        "sentence_indices": [
          2
        ]
      },
      {
        "label": "结果",
        "text": "GRPO shows diversity collapse, while MUPO improves reasoning diversity and benchmark performance.",
        "start": 380,
        "end": 477,
        "confidence": 0.85,
        "sentence_indices": [
          3
        ]
      },
      {
        "label": "结论",
        "text": "Encouraging divergent solution paths improves the balance between accuracy and scalability.",
        "start": 478,
        "end": 569,
        "confidence": 0.85,
        "sentence_indices": [
          4
        ]
      }
    ]
  },
  "meta": {
    "request_id": "req_430323d42ba34bdfa5096d5d677b5605",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 2196,
    "created_at": "2026-12-04T09:24:02.456369+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_55823e7e098f450d8a5306c2d52eaffe",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_0ee53860fb2f45bd99b4facda86387a4",
    "file_name": null
  }
}
```

### 5.2 批量文本

**端点**：`POST /api/v1/move/abstract/en/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `english_scientific_abstract` | object[] | 必填 | 英文科技论文摘要(含 SCI/EI 期刊及国际会议论文) |
| `english_scientific_abstract[].id` | string | 选填 | 批量文本条目编号 |
| `english_scientific_abstract[].title` | string | 选填 | 文献题名 |
| `english_scientific_abstract[].text` | string | 必填 | 用户输入的文本内容 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/en/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
    "Timestep-Aware Block Masking for Efficient Diffusion Inference",
    "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection"
  ],
  "english_scientific_abstract": [
    {
      "id": "DEMO_1",
      "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
      "text": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
    },
    {
      "id": "DEMO_2",
      "title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
      "text": "Diffusion models produce high-quality samples but require repeated denoising and therefore incur substantial inference cost. This study proposes timestep-aware block masking, which learns which network blocks should be executed or reused at each denoising step. Independent optimization and knowledge-guided mask refinement reduce memory consumption while preserving generation quality. Experiments across several diffusion architectures demonstrate consistent acceleration with limited quality loss."
    },
    {
      "id": "DEMO_3",
      "title": "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection",
      "text": "Multivariate time-series anomaly detection is difficult because sensor noise, missing observations and operating-condition shifts can hide weak fault patterns. This study proposes a temporal graph framework that combines adaptive dependency learning, multi-scale temporal encoding and consistency regularization. Experiments on public industrial datasets show lower false-alarm rates and improved detection performance under heterogeneous operating conditions."
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_6e50285d94ad471cafe883b7d72df7ca",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_6d5a53050d1c4ebaaf7e1a4eb4418a93",
        "result": {
          "sentence_count": 4,
          "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
          "document": {
            "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
            "language": "en",
            "abstract": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
          },
          "moves": [
            {
              "label": "背景",
              "text": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths.",
              "start": 0,
              "end": 150,
              "confidence": 0.7,
              "sentence_indices": [
                0
              ]
            },
            {
              "label": "目的",
              "text": "This study compares reinforcement-learning models with their base counterparts",
              "start": 151,
              "end": 229,
              "confidence": 0.57
            },
            {
              "label": "方法",
              "text": "The proposed Multi-Group Policy Optimization method encourages diverse solutions during training.",
              "start": 356,
              "end": 453,
              "confidence": 0.7,
              "sentence_indices": [
                2
              ]
            },
            {
              "label": "结果",
              "text": "and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability.",
              "start": 230,
              "end": 355,
              "confidence": 0.74,
              "sentence_indices": [
                1,
                3
              ]
            },
            {
              "label": "结论",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.72
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_d3628094bd8e489e8e9f06a64e1e75f3",
        "result": {
          "sentence_count": 4,
          "document_title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
          "document": {
            "title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
            "language": "en",
            "abstract": "Diffusion models produce high-quality samples but require repeated denoising and therefore incur substantial inference cost. This study proposes timestep-aware block masking, which learns which network blocks should be executed or reused at each denoising step. Independent optimization and knowledge-guided mask refinement reduce memory consumption while preserving generation quality. Experiments across several diffusion architectures demonstrate consistent acceleration with limited quality loss."
          },
          "moves": [
            {
              "label": "背景",
              "text": "Diffusion models produce high-quality samples but require repeated denoising and therefore incur substantial inference cost.",
              "start": 0,
              "end": 124,
              "confidence": 0.9,
              "sentence_indices": [
                0
              ]
            },
            {
              "label": "目的",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.62
            },
            {
              "label": "方法",
              "text": "This study proposes timestep-aware block masking, which learns which network blocks should be executed or reused at each denoising step. Independent optimization and knowledge-guided mask refinement reduce memory consumption while preserving generation quality.",
              "start": 125,
              "end": 386,
              "confidence": 0.85,
              "sentence_indices": [
                2
              ]
            },
            {
              "label": "结果",
              "text": "Experiments across several diffusion architectures demonstrate consistent acceleration with limited quality loss.",
              "start": 387,
              "end": 500,
              "confidence": 0.85,
              "sentence_indices": [
                3
              ]
            },
            {
              "label": "结论",
              "text": "",
              "start": null,
              "end": null,
              "confidence": 0.8
            }
          ]
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_0265964b15824fa092bd53400b969eea",
        "result": {
          "sentence_count": 3,
          "document_title": "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection",
          "document": {
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 5.3 单文件

**端点**：`POST /api/v1/move/abstract/en/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `english_scientific_abstract` | file | 必填 | 英文科技论文(含 SCI/EI 期刊及国际会议论文)文件（上传 PDF/DOCX/TXT） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/en/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("english_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "sentence_count": 5,
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目",
      "language": "en",
      "abstract": "Reinforcement learning can enhance vision-language model reasoning, but the effective mechanisms and limitations of multi-step sampling remain underexplored. This study investigates the behavioral difference between reinforcement-learning models and their base counterparts. Training dynamics and multi-sampling behavior are compared, followed by Multi-Group Policy Optimization. GRPO shows diversity collapse, while MUPO improves reasoning diversity and benchmark performance. Encouraging divergent solution paths improves the balance between accuracy and scalability."
    },
    "moves": [
      {
        "label": "背景",
        "text": "Reinforcement learning can enhance vision-language model reasoning, but the effective mechanisms and limitations of multi-step sampling remain underexplored.",
        "start": 0,
        "end": 157,
        "confidence": 0.9,
        "sentence_indices": [
          0
        ]
      },
      {
        "label": "目的",
        "text": "This study investigates the behavioral difference between reinforcement-learning models and their base counterparts.",
        "start": 158,
        "end": 274,
        "confidence": 0.9,
        "sentence_indices": [
          1
        ]
      },
      {
        "label": "方法",
        "text": "Training dynamics and multi-sampling behavior are compared, followed by Multi-Group Policy Optimization.",
        "start": 275,
        "end": 379,
        "confidence": 0.7,
        "sentence_indices": [
          2
        ]
      },
      {
        "label": "结果",
        "text": "GRPO shows diversity collapse, while MUPO improves reasoning diversity and benchmark performance.",
        "start": 380,
        "end": 477,
        "confidence": 0.85,
        "sentence_indices": [
          3
        ]
      },
      {
        "label": "结论",
        "text": "Encouraging divergent solution paths improves the balance between accuracy and scalability.",
        "start": 478,
        "end": 569,
        "confidence": 0.85,
        "sentence_indices": [
          4
        ]
      }
    ]
  },
  "meta": {
    "request_id": "req_430323d42ba34bdfa5096d5d677b5605",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 2196,
    "created_at": "2026-12-04T09:24:02.456369+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_55823e7e098f450d8a5306c2d52eaffe",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_0ee53860fb2f45bd99b4facda86387a4",
    "file_name": null
  }
}
```

### 5.4 批量文件

**端点**：`POST /api/v1/move/abstract/en/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `english_scientific_abstract` | file[] | 必填 | 英文科技论文(含 SCI/EI 期刊及国际会议论文)文件（上传 PDF/DOCX/TXT） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/abstract/en/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("english_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_6e50285d94ad471cafe883b7d72df7ca",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_6d5a53050d1c4ebaaf7e1a4eb4418a93",
        "result": {
          "sentence_count": 4,
          "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
          "document": {
            "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
            "language": "en",
            "abstract": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
          },
          "moves": [
            {
              "label": "背景",
              "text": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths.",
              "start": 0,
              "end": 150,
              "confidence": 0.7,
              "sentence_indices": [
                0
              ]
            },
            {
              "label": "目的",
              "text": "This study compares reinforcement-learning models with their base counterparts",
              "start": 151,
              "end": 229,
              "confidence": 0.57
            },
            {
              "label": "方法",
              "text": "The proposed Multi-Group Policy Optimization method encourages diverse solutions during training.",
              "start": 356,
              "end": 453,
              "confidence": 0.7,
              "sentence_indices": [
                2
              ]
            },
            {
              "label": "结果",
              "text": "and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability.",
              "start": 230,
              "end": 355,
              "confidence": 0.74,
              "sentence_indices": [
                1,
                3
              ]
            },
            {
              "label": "结论",
              "text": "",
              "start": null,
              "end": null,
              "confidence"
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 6. 中文基金项目语步识别

> toolId：`fund-move` · 识别基金申请书、立项书或科研项目管理文件中的立项依据、研究目标、技术实施方案、预期成果和应用价值，支持单文本、批量文本、单文件和批量文件。

### 6.1 单文本

**端点**：`POST /api/v1/move/fund/zh/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `project_name` | string | 必填 | 项目名称,用于响应结果标识 |
| `project_document_text` | string | 必填 | 中文基金申请书/立项书/科研项目管理文件 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/fund/zh/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "project_name": "面向低资源场景的跨模态知识图谱构建关键技术",
  "project_document_text": "一、立项依据 知识图谱构建在低资源场景面临语料稀缺与模态对齐困难的双重挑战，现有方法依赖大规模标注数据，难以迁移到垂直领域，亟需面向低资源场景的新方法。 二、研究目标与研究内容 本项目研究跨模态语义对齐与远程监督相结合的知识图谱构建方法，研究内容包括实体识别、关系抽取与跨模态对齐三个部分，技术路线为预训练模型微调结合弱监督学习。 三、预期成果与考核指标 预期成果为形成发明专利三项、学术论文五篇及原型系统一套，考核指标为实体对齐准确率不低于百分之八十五。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "moves": [
      {
        "source_sections": [
          "一、立项依据"
        ],
        "confidence": 1,
        "start": 7,
        "end": 76,
        "label": "立项依据",
        "text": "知识图谱构建在低资源场景面临语料稀缺与模态对齐困难的双重挑战，现有方法依赖大规模标注数据，难以迁移到垂直领域，亟需面向低资源场景的新方法。"
      },
      {
        "source_sections": [
          "二、研究目标与研究内容"
        ],
        "confidence": 1,
        "start": 89,
        "end": 118,
        "label": "研究目标",
        "text": "本项目研究跨模态语义对齐与远程监督相结合的知识图谱构建方法。"
      },
      {
        "source_sections": [
          "二、研究目标与研究内容"
        ],
        "confidence": 1,
        "start": 119,
        "end": 165,
        "label": "技术实施方案",
        "text": "研究内容包括实体识别、关系抽取与跨模态对齐三个部分，技术路线为预训练模型微调结合弱监督学习。"
      },
      {
        "source_sections": [
          "三、预期成果与考核指标"
        ],
        "confidence": 1,
        "start": 178,
        "end": 228,
        "label": "预期成果",
        "text": "预期成果为形成发明专利三项、学术论文五篇及原型系统一套，考核指标为实体对齐准确率不低于百分之八十五。"
      },
      {
        "source_sections": [],
        "confidence": 1,
        "start": null,
        "end": null,
        "label": "应用价值",
        "text": ""
      }
    ],
    "document": {
      "title": "面向低资源场景的跨模态知识图谱构建关键技术",
      "language": "zh",
      "abstract": "一、立项依据 知识图谱构建在低资源场景面临语料稀缺与模态对齐困难的双重挑战，现有方法依赖大规模标注数据，难以迁移到垂直领域，亟需面向低资源场景的新方法。 二、研究目标与研究内容 本项目研究跨模态语义对齐与远程监督相结合的知识图谱构建方法，研究内容包括实体识别、关系抽取与跨模态对齐三个部分，技术路线为预训练模型微调结合弱监督学习。 三、预期成果与考核指标 预期成果为形成发明专利三项、学术论文五篇及原型系统一套，考核指标为实体对齐准确率不低于百分之八十五。"
    },
    "document_title": "面向低资源场景的跨模态知识图谱构建关键技术",
    "input_type": "text"
  },
  "meta": {
    "request_id": "req_c90387a9f73e44038e0237e13a91ed0a",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 3751,
    "created_at": "2026-12-04T09:24:06.267230+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_a44cc54b99654e84809827c218a12b8f",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_9252726fc099425f9ea72462022e6a2d",
    "file_name": null
  }
}
```

### 6.2 批量文本

**端点**：`POST /api/v1/move/fund/zh/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `project_document_text` | object[] | 必填 | 中文基金申请书/立项书/科研项目管理文件 |
| `project_document_text[].project_name` | string | 条件必填 | 基金项目名称 |
| `project_document_text[].text` | string | 必填 | 用户输入的文本内容 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/fund/zh/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "project_document_text": [
    {
      "project_name": "TiAl合金中氢原子团簇的第一性原理计算及实验研究",
      "text": "国家自然科学基金项目申请书。项目名称：面向低资源场景的跨模态知识图谱构建关键技术研究。 （一）立项依据： 1．研究背景与动机 多模态数据规模持续增长，跨模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。 2．研究意义 本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。 （二）研究内容： 3．研究目标 构建覆盖典型领域的跨模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。 4．研究方案 采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。 6．预期研究成果 发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
    },
    {
      "project_name": "大规模通用隐式非线性有限元分析软件研发",
      "text": "国家自然科学基金项目申请书。项目名称：面向高噪声场景的多模态知识图谱构建关键技术研究。 （一）立项依据： 1．研究背景与动机 多模态数据规模持续增长，多模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。 2．研究意义 本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。 （二）研究内容： 3．研究目标 构建覆盖典型领域的多模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。 4．研究方案 采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。 6．预期研究成果 发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_5d5336e9f55e456f87cd09a2113c44f3",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_75d5ddaa39864d6b8f89d4ecd11d88b9",
        "result": {
          "moves": [
            {
              "source_sections": [
                "1．研究背景与动机"
              ],
              "confidence": 1,
              "start": 63,
              "end": 118,
              "label": "立项依据",
              "text": "多模态数据规模持续增长，跨模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。"
            },
            {
              "source_sections": [
                "3．研究目标"
              ],
              "confidence": 1,
              "start": 195,
              "end": 240,
              "label": "研究目标",
              "text": "构建覆盖典型领域的跨模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。"
            },
            {
              "source_sections": [
                "4．研究方案"
              ],
              "confidence": 1,
              "start": 248,
              "end": 286,
              "label": "技术实施方案",
              "text": "采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。"
            },
            {
              "source_sections": [
                "6．预期研究成果"
              ],
              "confidence": 1,
              "start": 306,
              "end": 328,
              "label": "预期成果",
              "text": "拟发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
            },
            {
              "source_sections": [
                "2．研究意义"
              ],
              "confidence": 1,
              "start": 126,
              "end": 178,
              "label": "应用价值",
              "text": "本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。"
            }
          ],
          "document": {
            "title": "TiAl合金中氢原子团簇的第一性原理计算及实验研究",
            "language": "zh",
            "abstract": "国家自然科学基金项目申请书。项目名称：面向低资源场景的跨模态知识图谱构建关键技术研究。 （一）立项依据： 1．研究背景与动机 多模态数据规模持续增长，跨模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。 2．研究意义 本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。 （二）研究内容： 3．研究目标 构建覆盖典型领域的跨模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。 4．研究方案 采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。 6．预期研究成果 发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
          },
          "document_title": "TiAl合金中氢原子团簇的第一性原理计算及实验研究",
          "input_type": "texts"
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_f9f6973cd83845e388f6de30e90cf6f3",
        "result": {
          "moves": [
            {
              "source_sections": [
                "1．研究背景与动机"
              ],
              "confidence": 1,
              "start": 63,
              "end": 118,
              "label": "立项依据",
              "text": "多模态数据规模持续增长，多模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。"
            },
            {
              "source_sections": [
                "3．研究目标"
              ],
              "confidence": 1,
              "start": 195,
              "end": 240,
              "label": "研究目标",
              "text": "构建覆盖典型领域的多模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。"
            },
            {
              "source_sections": [
                "4．研究方案"
              ],
              "confidence": 1,
              "start": 248,
              "end": 286,
              "label": "技术实施方案",
              "text": "采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。"
            },
            {
              "source_sections": [
                "6．预期研究成果"
              ],
              "confidence": 1,
              "start": 306,
              "end": 328,
              "label": "预期成果",
              "text": "拟发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
            },
            {
              "source_sections": [
                "2．研究意义"
              ],
              "confidence": 1,
              "start": 126,
              "end": 178,
              "label": "应用价值",
              "text": "本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。"
            }
          ],
          "document": {
            "title": "大规模通用隐式非线性有限元分析软件研发",
            "language": "zh",
            "abstract": "国家自然科学基金项目申请书。项目名称：面向高噪声场景的多模态知识图谱构建关键技术研究。 （一）立项依据： 1．研究背景与动机 多模态数据规模持续增长，多模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。 2．研究意义 本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。 （二）研究内容： 3．研究目标 构建覆盖典型领域的多模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。 4．研究方案 采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。 6．预期研究成果 发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
          },
          "document_title": "大规模通用隐式非线性有限元分析软件研发",
          "input_type": "texts"
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_f86c527ec2494e2ca81c2fe4692867ea",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 4330,
    "created_at": "2026-12-04T09:31:19.082570+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_5d5336e9f55e456f87cd09a2113c44f3",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0
  }
}
```

### 6.3 单文件

**端点**：`POST /api/v1/move/fund/zh/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `project_document_text` | file | 必填 | 中文基金申请书/立项书/科研项目管理文件（上传 PDF/DOCX/TXT） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/fund/zh/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["fund_project.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("project_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "moves": [
      {
        "source_sections": [
          "一、立项依据"
        ],
        "confidence": 1,
        "start": 7,
        "end": 76,
        "label": "立项依据",
        "text": "知识图谱构建在低资源场景面临语料稀缺与模态对齐困难的双重挑战，现有方法依赖大规模标注数据，难以迁移到垂直领域，亟需面向低资源场景的新方法。"
      },
      {
        "source_sections": [
          "二、研究目标与研究内容"
        ],
        "confidence": 1,
        "start": 89,
        "end": 118,
        "label": "研究目标",
        "text": "本项目研究跨模态语义对齐与远程监督相结合的知识图谱构建方法。"
      },
      {
        "source_sections": [
          "二、研究目标与研究内容"
        ],
        "confidence": 1,
        "start": 119,
        "end": 165,
        "label": "技术实施方案",
        "text": "研究内容包括实体识别、关系抽取与跨模态对齐三个部分，技术路线为预训练模型微调结合弱监督学习。"
      },
      {
        "source_sections": [
          "三、预期成果与考核指标"
        ],
        "confidence": 1,
        "start": 178,
        "end": 228,
        "label": "预期成果",
        "text": "预期成果为形成发明专利三项、学术论文五篇及原型系统一套，考核指标为实体对齐准确率不低于百分之八十五。"
      },
      {
        "source_sections": [],
        "confidence": 1,
        "start": null,
        "end": null,
        "label": "应用价值",
        "text": ""
      }
    ],
    "document": {
      "title": "面向低资源场景的跨模态知识图谱构建关键技术",
      "language": "zh",
      "abstract": "一、立项依据 知识图谱构建在低资源场景面临语料稀缺与模态对齐困难的双重挑战，现有方法依赖大规模标注数据，难以迁移到垂直领域，亟需面向低资源场景的新方法。 二、研究目标与研究内容 本项目研究跨模态语义对齐与远程监督相结合的知识图谱构建方法，研究内容包括实体识别、关系抽取与跨模态对齐三个部分，技术路线为预训练模型微调结合弱监督学习。 三、预期成果与考核指标 预期成果为形成发明专利三项、学术论文五篇及原型系统一套，考核指标为实体对齐准确率不低于百分之八十五。"
    },
    "document_title": "面向低资源场景的跨模态知识图谱构建关键技术",
    "input_type": "text"
  },
  "meta": {
    "request_id": "req_c90387a9f73e44038e0237e13a91ed0a",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 3751,
    "created_at": "2026-12-04T09:24:06.267230+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_a44cc54b99654e84809827c218a12b8f",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_9252726fc099425f9ea72462022e6a2d",
    "file_name": null
  }
}
```

### 6.4 批量文件

**端点**：`POST /api/v1/move/fund/zh/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `project_document_text` | file[] | 必填 | 中文基金申请书/立项书/科研项目管理文件（上传 PDF/DOCX/TXT） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/move/fund/zh/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["fund_project_01.pdf","fund_project_02.docx"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("project_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_5d5336e9f55e456f87cd09a2113c44f3",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_75d5ddaa39864d6b8f89d4ecd11d88b9",
        "result": {
          "moves": [
            {
              "source_sections": [
                "1．研究背景与动机"
              ],
              "confidence": 1,
              "start": 63,
              "end": 118,
              "label": "立项依据",
              "text": "多模态数据规模持续增长，跨模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。"
            },
            {
              "source_sections": [
                "3．研究目标"
              ],
              "confidence": 1,
              "start": 195,
              "end": 240,
              "label": "研究目标",
              "text": "构建覆盖典型领域的跨模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。"
            },
            {
              "source_sections": [
                "4．研究方案"
              ],
              "confidence": 1,
              "start": 248,
              "end": 286,
              "label": "技术实施方案",
              "text": "采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。"
            },
            {
              "source_sections": [
                "6．预期研究成果"
              ],
              "confidence": 1,
              "start": 306,
              "end": 328,
              "label": "预期成果",
              "text": "拟发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
            },
            {
              "source_sections": [
                "2．研究意义"
              ],
              "confidence": 1,
              "start": 126,
              "end": 178,
              "label": "应用价值",
              "text": "本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。"
            }
          ],
          "document": {
            "title": "TiAl合金中氢原子团簇的第一性原理计算及实验研究",
            "language": "zh",
            "abstract": "国家自然科学基金项目申请书。项目名称：面向低资源场景的跨模态知识图谱构建关键技术研究。 （一）立项依据： 1．研究背景与动机 多模态数据规模持续增长，跨模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。 2．研究意义 本项目成果可服务于智能制造与科技情报分析，为行业知识服务平台落地提供技术支撑，推动知识工程迈向自动构建。 （二）研究内容： 3．研究目标 构建覆盖典型领域的跨模态知识图谱，实体对齐准确率提升15%以上，形成可复用的构建方法体系。 4．研究方案 采用预训练语言模型与图神经网络混合架构，分阶段引入领域自适应与提示学习策略。 6．预期研究成果 发表高水平论文8篇，申请发明专利3项，形成可部署的开源系统一套。"
          },
          "document_title": "TiAl合金中氢原子团簇的第一性原理计算及实验研究",
          "input_type": "texts"
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_f9f6973cd83845e388f6de30e90cf6f3",
        "result": {
          "moves": [
            {
              "source_sections": [
                "1．研究背景与动机"
              ],
              "confidence": 1,
              "start": 63,
              "end": 118,
              "label": "立项依据",
              "text": "多模态数据规模持续增长，多模态知识图谱构建面临语义歧义与数据稀疏的双重挑战，现有方法难以支撑行业知识服务需求。"

…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 7. 中文科技文献分类

> toolId：`zh-classify` · 依据中图分类法自动分类中文科技文献，支持文本与文件的单篇和批量处理；输出分类号、置信度、领域标签及批量统计。

### 7.1 单文本

**端点**：`POST /api/v1/classify/clc/zh/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `chinese_scientific_document_text` | string | 必填 | 中文科技文献文本 |
| `clc_labeled_data` | file (.json) | 选填 | 可选上传资源：中图分类标注数据（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/zh/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "地震动记录选取的新视角：大数据与机器学习",
  "chinese_scientific_document_text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "地震动记录选取的新视角：大数据与机器学习",
    "is_interdisciplinary": true,
    "classifications": [
      {
        "clc_code": "P315",
        "classification_path": "P 天文学、地球科学 > P3 地球物理学 > P31 大地（岩石界）物理学（固体地球物理学） > P315 地震学",
        "confidence": 0.9,
        "role": "primary",
        "label": "地震学"
      },
      {
        "clc_code": "TP181",
        "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP1 自动化基础理论 > TP18 人工智能理论 > TP181 自动推理、机器学习",
        "confidence": 0.9,
        "role": "secondary",
        "label": "自动推理、机器学习"
      }
    ],
    "domain_labels": [
      {
        "label": "地球物理学",
        "confidence": 0.9
      },
      {
        "label": "自动化技术、计算机技术",
        "confidence": 0.9
      }
    ]
  },
  "meta": {
    "request_id": "req_fa9402cc9eb5434b9bf2b52b56e8ad39",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 6689,
    "created_at": "2026-12-04T09:24:13.010405+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_ba4b3b2ca2b446ba9c50948e797209f6",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_a18a993d668842efa89b60022b340ef3",
    "file_name": null
  }
}
```

### 7.2 批量文本

**端点**：`POST /api/v1/classify/clc/zh/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `chinese_scientific_document_text` | object[] | 必填 | 中文科技文献文本 |
| `chinese_scientific_document_text[].id` | string | 选填 | 批量文本条目编号 |
| `chinese_scientific_document_text[].title` | string | 选填 | 文献题名 |
| `chinese_scientific_document_text[].text` | string | 必填 | 用户输入的文本内容 |
| `clc_labeled_data` | file (.json) | 选填 | 可选上传资源：中图分类标注数据（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/zh/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "地震动记录选取的新视角：大数据与机器学习",
    "糖尿病肾病关键基因识别与潜在靶点分析",
    "融合多尺度特征的工业表面微小缺陷检测"
  ],
  "chinese_scientific_document_text": [
    {
      "id": "DEMO_1",
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
    },
    {
      "id": "DEMO_2",
      "title": "糖尿病肾病关键基因识别与潜在靶点分析",
      "text": "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
    },
    {
      "id": "DEMO_3",
      "title": "融合多尺度特征的工业表面微小缺陷检测",
      "text": "复杂工业表面中的裂纹、划痕和孔洞通常具有尺度差异大、边缘模糊及背景纹理干扰强等特点。本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。多个公开数据集上的实验结果表明，该方法能够提高检测准确率与召回率，同时保持较低的推理延迟，适用于智能制造在线质量检测。"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_e23c37fc67094e61a6e530ced2e5bede",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_17f53d8f9038432abcb8414ba9d1f3fd",
        "result": {
          "document_title": "地震动记录选取的新视角：大数据与机器学习",
          "is_interdisciplinary": true,
          "classifications": [
            {
              "clc_code": "P315",
              "classification_path": "P 天文学、地球科学 > P3 地球物理学 > P31 大地（岩石界）物理学（固体地球物理学） > P315 地震学",
              "confidence": 0.85,
              "role": "primary",
              "label": "地震学"
            },
            {
              "clc_code": "TP391",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工）",
              "confidence": 0.85,
              "role": "secondary",
              "label": "信息处理（信息加工）"
            }
          ],
          "domain_labels": [
            {
              "label": "地球物理学",
              "confidence": 0.85
            },
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.85
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_e9249bad8a1d4fe0b35e18ce04674afe",
        "result": {
          "document_title": "糖尿病肾病关键基因识别与潜在靶点分析",
          "is_interdisciplinary": true,
          "classifications": [
            {
              "clc_code": "R587.2",
              "classification_path": "R 医药、卫生 > R5 内科学 > R58 内分泌腺疾病及代谢病 > R587 胰岛疾病 > R587.2 糖尿病性昏迷及其他并发症",
              "confidence": 0.9,
              "role": "primary",
              "label": "糖尿病性昏迷及其他并发症"
            },
            {
              "clc_code": "TP391",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工）",
              "confidence": 0.9,
              "role": "secondary",
              "label": "信息处理（信息加工）"
            }
          ],
          "domain_labels": [
            {
              "label": "内科学",
              "confidence": 0.9
            },
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.9
            }
          ]
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_3f070f493abe42858bd1305df9031682",
        "result": {
          "document_title": "融合多尺度特征的工业表面微小缺陷检测",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP391.413",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.413 图像识别",
              "confidence": 0.9,
              "role": "primary",
              "label": "图像识别"
            }
          ],
          "domain_labels": [
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.9
            }
          ]
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_4e001aa7fe1e4b0583655f504bbc6b2c",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 211643,
    "created_at": "2026-12-04T09:34:50.827369+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_e23c37fc67094e61a6e530ced2e5bede",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0
  }
}
```

### 7.3 单文件

**端点**：`POST /api/v1/classify/clc/zh/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `chinese_scientific_document_text` | file | 必填 | 中文科技文献文件（上传 PDF/DOCX/TXT） |
| `clc_labeled_data` | file (.json) | 选填 | 可选上传资源：中图分类标注数据（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/zh/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("chinese_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "地震动记录选取的新视角：大数据与机器学习",
    "is_interdisciplinary": true,
    "classifications": [
      {
        "clc_code": "P315",
        "classification_path": "P 天文学、地球科学 > P3 地球物理学 > P31 大地（岩石界）物理学（固体地球物理学） > P315 地震学",
        "confidence": 0.9,
        "role": "primary",
        "label": "地震学"
      },
      {
        "clc_code": "TP181",
        "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP1 自动化基础理论 > TP18 人工智能理论 > TP181 自动推理、机器学习",
        "confidence": 0.9,
        "role": "secondary",
        "label": "自动推理、机器学习"
      }
    ],
    "domain_labels": [
      {
        "label": "地球物理学",
        "confidence": 0.9
      },
      {
        "label": "自动化技术、计算机技术",
        "confidence": 0.9
      }
    ]
  },
  "meta": {
    "request_id": "req_fa9402cc9eb5434b9bf2b52b56e8ad39",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 6689,
    "created_at": "2026-12-04T09:24:13.010405+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_ba4b3b2ca2b446ba9c50948e797209f6",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_a18a993d668842efa89b60022b340ef3",
    "file_name": null
  }
}
```

### 7.4 批量文件

**端点**：`POST /api/v1/classify/clc/zh/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `chinese_scientific_document_text` | file[] | 必填 | 中文科技文献文件（上传 PDF/DOCX/TXT） |
| `clc_labeled_data` | file (.json) | 选填 | 可选上传资源：中图分类标注数据（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/zh/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("chinese_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_e23c37fc67094e61a6e530ced2e5bede",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_17f53d8f9038432abcb8414ba9d1f3fd",
        "result": {
          "document_title": "地震动记录选取的新视角：大数据与机器学习",
          "is_interdisciplinary": true,
          "classifications": [
            {
              "clc_code": "P315",
              "classification_path": "P 天文学、地球科学 > P3 地球物理学 > P31 大地（岩石界）物理学（固体地球物理学） > P315 地震学",
              "confidence": 0.85,
              "role": "primary",
              "label": "地震学"
            },
            {
              "clc_code": "TP391",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工）",
              "confidence": 0.85,
              "role": "secondary",
              "label": "信息处理（信息加工）"
            }
          ],
          "domain_labels": [
            {
              "label": "地球物理学",
              "confidence": 0.85
            },
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.85
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_e9249bad8a1d4fe0b35e18ce04674afe",
        "result": {
          "document_title": "糖尿病肾病关键基因识别与潜在靶点分析",
          "is_interdisciplinary": true,
          "classifications": [
            {
              "clc_code": "R587.2",
              "classification_path": "R 医药、卫生 > R5 内科学 > R58 内分泌腺疾病及代谢病 > R587 胰岛疾病 > R587.2 糖尿病性昏迷及其他并发症",
              "confidence": 0.9,
              "role": "primary",
              "label": "糖尿病性昏迷及其他并发症"
            },
            {
              "clc_code": "TP391",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工）",
              "confidence": 0.9,
              "role": "secondary",
              "label": "信息处理（信息加工）"
            }
          ],
          "domain_labels": [
            {
              "label": "内科学",
              "confidence": 0.9
            },
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.9
            }
          ]
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_3f070f493abe42858bd1305df9031682",
        "result": {
          "document_title": "融合多尺度特征的工业表面微小缺陷检测",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP391.413",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.413 图像识别",
              "confidence
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 8. 英文科技文献分类

> toolId：`en-classify` · 依据中图分类法对英文科技文献进行跨语言自动分类。单篇任务输出中图分类号预测结果和一个主领域标签；批量任务额外输出中图分类号分布及主领域标签分布分析报告。

### 8.1 单文本

**端点**：`POST /api/v1/classify/clc/en/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `english_scientific_document_text` | string | 必填 | 英文科技文献文本 |
| `clc_labeled_data` | file (.json) | 必填 | 必填；用户可手动上传。中图分类标准（.json：中图分类号 + 类目名称） |
| `classification_standard_mapping_table` | file (.json) | 必填 | 必填；用户可手动上传。映射规则（.json：英文术语 + 中文术语） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/en/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
  "english_scientific_document_text": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
    "is_interdisciplinary": false,
    "classifications": [
      {
        "clc_code": "TP391.413",
        "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.413 图像识别",
        "confidence": 0.85,
        "role": "primary",
        "label": "图像识别"
      }
    ],
    "domain_labels": [
      {
        "label": "自动化技术、计算机技术",
        "confidence": 0.85
      }
    ],
    "literature_distribution_analysis_report": {
      "document_count": 1,
      "classified_document_count": 1,
      "clc_category_count": 1,
      "domain_label_count": 1,
      "by_clc_category": [
        {
          "clc_code": "TP391.413",
          "category_name": "图像识别",
          "classification_path": [
            "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.413 图像识别"
          ],
          "document_count": 1,
          "document_ratio": 1,
          "document_percentage": 100,
          "average_confidence": 0.85
        }
      ],
      "by_domain_label": [
        {
          "label": "自动化技术、计算机技术",
          "document_count": 1,
          "document_percentage": 100,
          "average_confidence": 0.85
        }
      ],
      "domain_label_scope": "primary_only"
    },
    "cross_language_mapping": {
      "status": "内置向量映射",
      "source_language": "en",
      "target_language": "zh",
      "source_terms": [],
      "source_term": "vision-language model",
      "zh_term": "视觉语言模型"
    }
  },
  "meta": {
    "request_id": "req_68427e86c5754379bcb1646d14932cea",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 39104,
    "created_at": "2026-12-04T09:24:52.216163+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_cf85a7c743f24d98be8e2b25f543a7e7",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_d29f9eeaf38f47cca9366429fd394442",
    "file_name": null
  }
}
```

### 8.2 批量文本

**端点**：`POST /api/v1/classify/clc/en/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `english_scientific_document_text` | object[] | 必填 | 英文科技文献文本 |
| `english_scientific_document_text[].id` | string | 选填 | 批量文本条目编号 |
| `english_scientific_document_text[].title` | string | 选填 | 文献题名 |
| `english_scientific_document_text[].text` | string | 必填 | 用户输入的文本内容 |
| `clc_labeled_data` | file (.json) | 必填 | 必填；用户可手动上传。中图分类标准（.json：中图分类号 + 类目名称） |
| `classification_standard_mapping_table` | file (.json) | 必填 | 必填；用户可手动上传。映射规则（.json：英文术语 + 中文术语） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/en/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
    "Timestep-Aware Block Masking for Efficient Diffusion Inference",
    "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection"
  ],
  "english_scientific_document_text": [
    {
      "id": "DEMO_1",
      "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
      "text": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
    },
    {
      "id": "DEMO_2",
      "title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
      "text": "Diffusion models produce high-quality samples but require repeated denoising and therefore incur substantial inference cost. This study proposes timestep-aware block masking, which learns which network blocks should be executed or reused at each denoising step. Independent optimization and knowledge-guided mask refinement reduce memory consumption while preserving generation quality. Experiments across several diffusion architectures demonstrate consistent acceleration with limited quality loss."
    },
    {
      "id": "DEMO_3",
      "title": "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection",
      "text": "Multivariate time-series anomaly detection is difficult because sensor noise, missing observations and operating-condition shifts can hide weak fault patterns. This study proposes a temporal graph framework that combines adaptive dependency learning, multi-scale temporal encoding and consistency regularization. Experiments on public industrial datasets show lower false-alarm rates and improved detection performance under heterogeneous operating conditions."
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_edca20a2ba224d83a8d930d3e0b9f6d2",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_cf4dd9341d87416c9c04e6ac0cff062d",
        "result": {
          "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP391.4",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.4 模式识别、射频识别",
              "confidence": 0.85,
              "role": "primary",
              "label": "模式识别、射频识别"
            }
          ],
          "domain_labels": [
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.85
            }
          ],
          "literature_distribution_analysis_report": {
            "document_count": 1,
            "classified_document_count": 1,
            "clc_category_count": 1,
            "domain_label_count": 1,
            "by_clc_category": [
              {
                "clc_code": "TP391.4",
                "category_name": "模式识别、射频识别",
                "classification_path": [
                  "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.4 模式识别、射频识别"
                ],
                "document_count": 1,
                "document_ratio": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "by_domain_label": [
              {
                "label": "自动化技术、计算机技术",
                "document_count": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "domain_label_scope": "primary_only"
          },
          "cross_language_mapping": {
            "status": "内置向量映射",
            "source_language": "en",
            "target_language": "zh",
            "source_terms": [],
            "source_term": "reinforcement learning",
            "zh_term": "强化学习"
          }
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_3334834c1efb4a84a9434ae3827ac4b0",
        "result": {
          "document_title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP391.41",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.41 图形图像识别",
              "confidence": 0.85,
              "role": "primary",
              "label": "图形图像识别"
            }
          ],
          "domain_labels": [
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.85
            }
          ],
          "literature_distribution_analysis_report": {
            "document_count": 1,
            "classified_document_count": 1,
            "clc_category_count": 1,
            "domain_label_count": 1,
            "by_clc_category": [
              {
                "clc_code": "TP391.41",
                "category_name": "图形图像识别",
                "classification_path": [
                  "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.41 图形图像识别"
                ],
                "document_count": 1,
                "document_ratio": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "by_domain_label": [
              {
                "label": "自动化技术、计算机技术",
                "document_count": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "domain_label_scope": "primary_only"
          },
          "cross_language_mapping": {
            "status": "内置向量映射",
            "source_language": "en",
            "target_language": "zh",
            "source_terms": [],
            "source_term": "diffusion model",
            "zh_term": "扩散模型"
          }
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_6af7f91d77b14a7bb034ad9111fc9442",
        "result": {
          "document_title": "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP277",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP2 自动化技术及设备 > TP27 自动化系统 > TP277 监视、报警、故障诊断系统",
              "confidence": 0.85,
              "role": "primary",
              "label": "监视、报警、故障诊断系统"
            }
          ],
          "domain_labels": [
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.85
            }
          ],
          "literature_distribution_analysis_report": {
            "document_count": 1,
            "classified_document_count": 1,
            "clc_category_count": 1,
            "domain_label_count": 1,
            "by_clc_category": [
              {
                "clc_code": "TP277",
                "category_name": "监视、报警、故障诊断系统",
                "classification_path": [
                  "T 工业技术 > TP 自动化技术、计算机技术 > TP2 自动化技术及设备 > TP27 自动化系统 > TP277 监视、报警、故障诊断系统"
                ],
                "document_count": 1,
                "document_ratio": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "by_domain_label": [
              {
                
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 8.3 单文件

**端点**：`POST /api/v1/classify/clc/en/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `english_scientific_document_text` | file | 必填 | 英文科技文献文件（上传 PDF/DOCX/TXT） |
| `clc_labeled_data` | file (.json) | 必填 | 必填；用户可手动上传。中图分类标准（.json：中图分类号 + 类目名称） |
| `classification_standard_mapping_table` | file (.json) | 必填 | 必填；用户可手动上传。映射规则（.json：英文术语 + 中文术语） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/en/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("english_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
    "is_interdisciplinary": false,
    "classifications": [
      {
        "clc_code": "TP391.413",
        "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.413 图像识别",
        "confidence": 0.85,
        "role": "primary",
        "label": "图像识别"
      }
    ],
    "domain_labels": [
      {
        "label": "自动化技术、计算机技术",
        "confidence": 0.85
      }
    ],
    "literature_distribution_analysis_report": {
      "document_count": 1,
      "classified_document_count": 1,
      "clc_category_count": 1,
      "domain_label_count": 1,
      "by_clc_category": [
        {
          "clc_code": "TP391.413",
          "category_name": "图像识别",
          "classification_path": [
            "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.413 图像识别"
          ],
          "document_count": 1,
          "document_ratio": 1,
          "document_percentage": 100,
          "average_confidence": 0.85
        }
      ],
      "by_domain_label": [
        {
          "label": "自动化技术、计算机技术",
          "document_count": 1,
          "document_percentage": 100,
          "average_confidence": 0.85
        }
      ],
      "domain_label_scope": "primary_only"
    },
    "cross_language_mapping": {
      "status": "内置向量映射",
      "source_language": "en",
      "target_language": "zh",
      "source_terms": [],
      "source_term": "vision-language model",
      "zh_term": "视觉语言模型"
    }
  },
  "meta": {
    "request_id": "req_68427e86c5754379bcb1646d14932cea",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 39104,
    "created_at": "2026-12-04T09:24:52.216163+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_cf85a7c743f24d98be8e2b25f543a7e7",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_d29f9eeaf38f47cca9366429fd394442",
    "file_name": null
  }
}
```

### 8.4 批量文件

**端点**：`POST /api/v1/classify/clc/en/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `english_scientific_document_text` | file[] | 必填 | 英文科技文献文件（上传 PDF/DOCX/TXT） |
| `clc_labeled_data` | file (.json) | 必填 | 必填；用户可手动上传。中图分类标准（.json：中图分类号 + 类目名称） |
| `classification_standard_mapping_table` | file (.json) | 必填 | 必填；用户可手动上传。映射规则（.json：英文术语 + 中文术语） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/clc/en/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("english_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_edca20a2ba224d83a8d930d3e0b9f6d2",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_cf4dd9341d87416c9c04e6ac0cff062d",
        "result": {
          "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP391.4",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.4 模式识别、射频识别",
              "confidence": 0.85,
              "role": "primary",
              "label": "模式识别、射频识别"
            }
          ],
          "domain_labels": [
            {
              "label": "自动化技术、计算机技术",
              "confidence": 0.85
            }
          ],
          "literature_distribution_analysis_report": {
            "document_count": 1,
            "classified_document_count": 1,
            "clc_category_count": 1,
            "domain_label_count": 1,
            "by_clc_category": [
              {
                "clc_code": "TP391.4",
                "category_name": "模式识别、射频识别",
                "classification_path": [
                  "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.4 模式识别、射频识别"
                ],
                "document_count": 1,
                "document_ratio": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "by_domain_label": [
              {
                "label": "自动化技术、计算机技术",
                "document_count": 1,
                "document_percentage": 100,
                "average_confidence": 0.85
              }
            ],
            "domain_label_scope": "primary_only"
          },
          "cross_language_mapping": {
            "status": "内置向量映射",
            "source_language": "en",
            "target_language": "zh",
            "source_terms": [],
            "source_term": "reinforcement learning",
            "zh_term": "强化学习"
          }
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_3334834c1efb4a84a9434ae3827ac4b0",
        "result": {
          "document_title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
          "is_interdisciplinary": false,
          "classifications": [
            {
              "clc_code": "TP391.41",
              "classification_path": "T 工业技术 > TP 自动化技术、计算机技术 > TP3 计算技术、计算机技术 > TP39 计算机的应用 > TP391 信息处理（信息加工） > TP391.41 图形图像识别",
              "confidence": 0.85,
              "role": "primary",
              "label": "图形图像识别"
  
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 9. 专业领域科技文献分类

> toolId：`domain-classify` · 用户先选择专业领域，再在该领域分类体系内进行多层级细分。输出严格包括多层级领域分类结果、分类置信度、领域标签和数据分布报告。

### 9.1 单文本

**端点**：`POST /api/v1/classify/domain/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `domain_scientific_literature_data` | string | 必填 | 专业领域科技文献文本 |
| `professional_domain` | string | 选填 | 选填;目标专业领域编码,取值 "01"–"32"。不传由系统按文本自动判定领域(默认行为,前端不提供选择) |
| `domain_classification_rules` | file (.json) | 选填 | 可选上传资源：领域分类规则（.json） |
| `manually_labeled_training_data` | file (.json) | 选填 | 可选上传资源：人工标注训练数据（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/domain/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因",
  "domain_scientific_literature_data": "研究从GEO数据库获取糖尿病肾病转录组数据，利用WGCNA构建共表达网络，整合113种机器学习算法筛选特征基因，鉴定出VWF等关键基因。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因",
    "document": {
      "document_id": null,
      "title": "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因",
      "abstract": "研究从GEO数据库获取糖尿病肾病转录组数据，利用WGCNA构建共表达网络，整合113种机器学习算法筛选特征基因，鉴定出VWF等关键基因。",
      "keywords": [],
      "language": "zh",
      "source_file": null
    },
    "selected_domain": {
      "code": "10",
      "name": "医学与卫生健康",
      "auto_judged": true
    },
    "professional_domain": "医学与卫生健康",
    "domain_match_result": {
      "selected_domain": {
        "code": "10",
        "name": "医学与卫生健康",
        "auto_judged": true
      },
      "status": "matched",
      "match_score": 0.91,
      "message": "文献分类号已成功解析，与所选领域「医学与卫生健康」匹配",
      "evidence": []
    },
    "multilevel_classification_results": [
      {
        "role": "main",
        "level_1": "R 医药、卫生",
        "level_2": "R5 内科学",
        "level_3": "R58 内分泌腺疾病及代谢病",
        "classification_path": [
          "R 医药、卫生",
          "R5 内科学",
          "R58 内分泌腺疾病及代谢病"
        ],
        "clc_code": "R58",
        "category_name": "内分泌腺疾病及代谢病",
        "confidence": 0.91
      }
    ],
    "classification_confidence": {
      "overall": 0.91,
      "level_1": 0.91,
      "level_2": 0.91,
      "level_3": 0.91
    },
    "domain_labels": [
      {
        "label": "医学与卫生健康",
        "confidence": 0.91
      },
      {
        "label": "内分泌腺疾病及代谢病",
        "confidence": 0.91
      }
    ],
    "classifications": [
      {
        "role": "main",
        "level_1": "R 医药、卫生",
        "level_2": "R5 内科学",
        "level_3": "R58 内分泌腺疾病及代谢病",
        "classification_path": [
          "R 医药、卫生",
          "R5 内科学",
          "R58 内分泌腺疾病及代谢病"
        ],
        "clc_code": "R58",
        "category_name": "内分泌腺疾病及代谢病",
        "confidence": 0.91
      }
    ]
  },
  "meta": {
    "request_id": "req_2aaf7f8eb1af412c944b40c4e34a24c5",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 6465,
    "created_at": "2026-12-04T09:24:58.784763+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_dc0a6c2d024a49adab9ff05740facc2f",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_e0c709c41e4d4212bb784ba176b1243e",
    "file_name": null
  }
}
```

### 9.2 批量文本

**端点**：`POST /api/v1/classify/domain/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `domain_scientific_literature_data` | object[] | 必填 | 专业领域科技文献文本 |
| `domain_scientific_literature_data[].id` | string | 选填 | 批量文本条目编号 |
| `domain_scientific_literature_data[].text` | string | 必填 | 用户输入的文本内容 |
| `domain_scientific_literature_data[].title` | string | 选填 | 文献题名 |
| `domain_classification_rules` | object | 选填 | 领域分类规则引用。定义 32 领域清单、领域与中图类号段映射、三级分类粒度要求;用户上传自定义版本可覆盖判定口径 |
| `domain_classification_rules.source` | string | 选填 | 资源来源或文献来源 |
| `domain_classification_rules.resource_id` | string | 条件必填 | 数据库资源编号 |
| `manually_labeled_training_data` | object | 选填 | 人工标注训练数据引用。64 条标注样本(文献+领域+正确中图类号),注入提示词作 few-shot 参考校准标注风格 |
| `manually_labeled_training_data.source` | string | 选填 | 资源来源或文献来源 |
| `manually_labeled_training_data.resource_id` | string | 条件必填 | 数据库资源编号 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/domain/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "糖尿病肾病基因研究",
    "工业表面缺陷检测"
  ],
  "domain_scientific_literature_data": [
    {
      "id": "DOC1",
      "text": "研究从GEO数据库获取糖尿病肾病转录组数据，利用WGCNA构建共表达网络，整合113种机器学习算法筛选特征基因，鉴定出VWF等关键基因。",
      "title": "糖尿病肾病基因研究"
    },
    {
      "id": "DOC2",
      "text": "提出融合轻量级卷积网络和动态注意力机制的缺陷检测模型，通过多尺度特征聚合增强缺陷表征，在工业缺陷数据集上提高检测精度。",
      "title": "工业表面缺陷检测"
    }
  ],
  "domain_classification_rules": {
    "source": "database",
    "resource_id": "RES-BUNDLED-DOMAIN-RULE"
  },
  "manually_labeled_training_data": {
    "source": "database",
    "resource_id": "RES-BUNDLED-DOMAIN-GOLD"
  }
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_a7f81d80bb6d4775ac3f3ae7c2776308",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_8b89e2213fee4b9cb4dc58014938d2f7",
        "result": {
          "document_title": "糖尿病肾病基因研究",
          "document": {
            "document_id": null,
            "title": "糖尿病肾病基因研究",
            "abstract": "{\"document_id\": \"DOC1\", \"title\": \"糖尿病肾病基因研究\", \"abstract\": \"\", \"text\": \"研究从GEO数据库获取糖尿病肾病转录组数据，利用WGCNA构建共表达网络，整合113种机器学习算法筛选特征基因，鉴定出VWF等关键基因。\", \"keywords\": [], \"authors\": [], \"institutions\": [], \"source\": \"\", \"doi\": \"\", \"published_at\": null, \"publication_date\": null, \"full_text\": \"\"}",
            "keywords": [],
            "language": "en",
            "source_file": null
          },
          "selected_domain": {
            "code": "10",
            "name": "医学与卫生健康",
            "auto_judged": true
          },
          "professional_domain": "医学与卫生健康",
          "domain_match_result": {
            "selected_domain": {
              "code": "10",
              "name": "医学与卫生健康",
              "auto_judged": true
            },
            "status": "matched",
            "match_score": 0.95,
            "message": "文献分类号已成功解析，与所选领域「医学与卫生健康」匹配",
            "evidence": []
          },
          "multilevel_classification_results": [
            {
              "role": "main",
              "level_1": "R 医药、卫生",
              "level_2": "R5 内科学",
              "level_3": "R58 内分泌腺疾病及代谢病",
              "classification_path": [
                "R 医药、卫生",
                "R5 内科学",
                "R58 内分泌腺疾病及代谢病"
              ],
              "clc_code": "R58",
              "category_name": "内分泌腺疾病及代谢病",
              "confidence": 0.95
            }
          ],
          "classification_confidence": {
            "overall": 0.95,
            "level_1": 0.95,
            "level_2": 0.95,
            "level_3": 0.95
          },
          "domain_labels": [
            {
              "label": "医学与卫生健康",
              "confidence": 0.95
            },
            {
              "label": "内分泌腺疾病及代谢病",
              "confidence": 0.95
            }
          ],
          "classifications": [
            {
              "role": "main",
              "level_1": "R 医药、卫生",
              "level_2": "R5 内科学",
              "level_3": "R58 内分泌腺疾病及代谢病",
              "classification_path": [
                "R 医药、卫生",
                "R5 内科学",
                "R58 内分泌腺疾病及代谢病"
              ],
              "clc_code": "R58",
              "category_name": "内分泌腺疾病及代谢病",
              "confidence": 0.95
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_555c62e191e342d58fe8936132ea710c",
        "result": {
          "document_title": "工业表面缺陷检测",
          "document": {
            "document_id": null,
            "title": "工业表面缺陷检测",
            "abstract": "{\"document_id\": \"DOC2\", \"title\": \"工业表面缺陷检测\", \"abstract\": \"\", \"text\": \"提出融合轻量级卷积网络和动态注意力机制的缺陷检测模型，通过多尺度特征聚合增强缺陷表征，在工业缺陷数据集上提高检测精度。\", \"keywords\": [], \"authors\": [], \"institutions\": [], \"source\": \"\", \"doi\": \"\", \"published_at\": null, \"publication_date\": null, \"full_text\": \"\"}",
            "keywords": [],
            "language": "en",
            "source_file": null
          },
          "selected_domain": {
            "code": "18",
            "name": "机械工程与智能制造",
            "auto_judged": true
          },
          "professional_domain": "机械工程与智能制造",
          "domain_match_result": {
            "selected_domain": {
              "code": "18",
              "name": "机械工程与智能制造",
              "auto_judged": true
            },
            "status": "matched",
            "match_score": 0.85,
            "message": "文献分类号已成功解析，与所选领域「机械工程与智能制造」匹配",
            "evidence": []
          },
          "multilevel_classification_results": [
            {
              "role": "main",
              "level_1": "T 工业技术",
              "level_2": "TP 自动化技术、计算机技术",
              "level_3": "TP3 计算技术、计算机技术",
              "classification_path": [
                "T 工业技术",
                "TP 自动化技术、计算机技术",
                "TP3 计算技术、计算机技术"
              ],
              "clc_code": "TP3",
              "category_name": "计算技术、计算机技术",
              "confidence": 0.85
            }
          ],
          "classification_confidence": {
            "overall": 0.85,
            "level_1": 0.85,
            "level_2": 0.85,
            "level_3": 0.85
          },
          "domain_labels": [
            {
              "label": "机械工程与智能制造",
              "confidence": 0.85
            },
            {
              "label": "计算技术、计算机技术",
              "confidence": 0.85
            }
          ],
          "classifications": [
            {
              "role": "main",
              "level_1": "T 工业技术",
              "level_2": "TP 自动化技术、计算机技术",
              "level_3": "TP3 计算技术、计算机技术",
              "classification_path": [
                "T 工业技术",
                "TP 自动化技术、计算机技术",
                "TP3 计算技术、计算机技术"
              ],
              "clc_code": "TP3",
              "category_name": "计算技术、计算机技术",
              "confidence": 0.85
            }
          ]
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_120e57437cb64e8daa548cfab70762e3",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 5275,
    "created_at": "2026-12-04T09:36:48.645414+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_a7f81d80bb6d4775ac3f3ae7c2776308",
    "input_type": "text
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 9.3 单文件

**端点**：`POST /api/v1/classify/domain/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `domain_scientific_literature_data` | file | 必填 | 专业领域科技文献文件（上传 PDF/DOCX/TXT） |
| `professional_domain` | string | 选填 | 选填;目标专业领域编码,取值 "01"–"32"。不传由系统按文本自动判定领域(默认行为,前端不提供选择) |
| `domain_classification_rules` | file (.json) | 选填 | 可选上传资源：领域分类规则（.json） |
| `manually_labeled_training_data` | file (.json) | 选填 | 可选上传资源：人工标注训练数据（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/domain/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("domain_scientific_literature_data", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因",
    "document": {
      "document_id": null,
      "title": "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因",
      "abstract": "研究从GEO数据库获取糖尿病肾病转录组数据，利用WGCNA构建共表达网络，整合113种机器学习算法筛选特征基因，鉴定出VWF等关键基因。",
      "keywords": [],
      "language": "zh",
      "source_file": null
    },
    "selected_domain": {
      "code": "10",
      "name": "医学与卫生健康",
      "auto_judged": true
    },
    "professional_domain": "医学与卫生健康",
    "domain_match_result": {
      "selected_domain": {
        "code": "10",
        "name": "医学与卫生健康",
        "auto_judged": true
      },
      "status": "matched",
      "match_score": 0.91,
      "message": "文献分类号已成功解析，与所选领域「医学与卫生健康」匹配",
      "evidence": []
    },
    "multilevel_classification_results": [
      {
        "role": "main",
        "level_1": "R 医药、卫生",
        "level_2": "R5 内科学",
        "level_3": "R58 内分泌腺疾病及代谢病",
        "classification_path": [
          "R 医药、卫生",
          "R5 内科学",
          "R58 内分泌腺疾病及代谢病"
        ],
        "clc_code": "R58",
        "category_name": "内分泌腺疾病及代谢病",
        "confidence": 0.91
      }
    ],
    "classification_confidence": {
      "overall": 0.91,
      "level_1": 0.91,
      "level_2": 0.91,
      "level_3": 0.91
    },
    "domain_labels": [
      {
        "label": "医学与卫生健康",
        "confidence": 0.91
      },
      {
        "label": "内分泌腺疾病及代谢病",
        "confidence": 0.91
      }
    ],
    "classifications": [
      {
        "role": "main",
        "level_1": "R 医药、卫生",
        "level_2": "R5 内科学",
        "level_3": "R58 内分泌腺疾病及代谢病",
        "classification_path": [
          "R 医药、卫生",
          "R5 内科学",
          "R58 内分泌腺疾病及代谢病"
        ],
        "clc_code": "R58",
        "category_name": "内分泌腺疾病及代谢病",
        "confidence": 0.91
      }
    ]
  },
  "meta": {
    "request_id": "req_2aaf7f8eb1af412c944b40c4e34a24c5",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 6465,
    "created_at": "2026-12-04T09:24:58.784763+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_dc0a6c2d024a49adab9ff05740facc2f",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_e0c709c41e4d4212bb784ba176b1243e",
    "file_name": null
  }
}
```

### 9.4 批量文件

**端点**：`POST /api/v1/classify/domain/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `domain_scientific_literature_data` | file[] | 必填 | 专业领域科技文献文件（上传 PDF/DOCX/TXT） |
| `professional_domain` | string | 选填 | 选填;目标专业领域编码,取值 "01"–"32"。不传由系统按文本自动判定领域(默认行为,前端不提供选择) |
| `domain_classification_rules` | file (.json) | 选填 | 可选上传资源：领域分类规则（.json） |
| `manually_labeled_training_data` | file (.json) | 选填 | 可选上传资源：人工标注训练数据（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/classify/domain/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("domain_scientific_literature_data", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_a7f81d80bb6d4775ac3f3ae7c2776308",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_8b89e2213fee4b9cb4dc58014938d2f7",
        "result": {
          "document_title": "糖尿病肾病基因研究",
          "document": {
            "document_id": null,
            "title": "糖尿病肾病基因研究",
            "abstract": "{\"document_id\": \"DOC1\", \"title\": \"糖尿病肾病基因研究\", \"abstract\": \"\", \"text\": \"研究从GEO数据库获取糖尿病肾病转录组数据，利用WGCNA构建共表达网络，整合113种机器学习算法筛选特征基因，鉴定出VWF等关键基因。\", \"keywords\": [], \"authors\": [], \"institutions\": [], \"source\": \"\", \"doi\": \"\", \"published_at\": null, \"publication_date\": null, \"full_text\": \"\"}",
            "keywords": [],
            "language": "en",
            "source_file": null
          },
          "selected_domain": {
            "code": "10",
            "name": "医学与卫生健康",
            "auto_judged": true
          },
          "professional_domain": "医学与卫生健康",
          "domain_match_result": {
            "selected_domain": {
              "code": "10",
              "name": "医学与卫生健康",
              "auto_judged": true
            },
            "status": "matched",
            "match_score": 0.95,
            "message": "文献分类号已成功解析，与所选领域「医学与卫生健康」匹配",
            "evidence": []
          },
          "multilevel_classification_results": [
            {
              "role": "main",
              "level_1": "R 医药、卫生",
              "level_2": "R5 内科学",
              "level_3": "R58 内分泌腺疾病及代谢病",
              "classification_path": [
                "R 医药、卫生",
                "R5 内科学",
                "R58 内分泌腺疾病及代谢病"
              ],
              "clc_code": "R58",
              "category_name": "内分泌腺疾病及代谢病",
              "confidence": 0.95
            }
          ],
          "classification_confidence": {
            "overall": 0.95,
            "level_1": 0.95,
            "level_2": 0.95,
            "level_3": 0.95
          },
          "domain_labels": [
            {
              "label": "医学与卫生健康",
              "confidence": 0.95
            },
            {
              "label": "内分泌腺疾病及代谢病",
              "confidence": 0.95
            }
          ],
          "classifications": [
            {
              "role": "main",
              "level_1": "R 医药、卫生",
              "level_2": "R5 内科学",
              "level_3": "R58 内分泌腺疾病及代谢病",
              "classification_path": [
                "R 医药、卫生",
                "R5 内科学",
                "R58 内分泌腺疾病及代谢病"
              ],
              "clc_code": "R58",
              "category_name": "内分泌腺疾病及代谢病",
              "confidence": 0.95
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "c
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 10. 中文科技文献关键词识别

> toolId：`zh-keyword` · 面向医学、工程、材料科学等多领域中文科技语料，从科技文献摘要中提取核心关键词或关键短语。支持单文本、批量文本、单文件和批量文件；文件模式仅解析并使用摘要。系统自动识别文献领域，并在算法内部自适应调用领域术语资源与动态词权模型，无需用户上传或维护词典。

### 10.1 单文本

**端点**：`POST /api/v1/keywords/zh/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `chinese_scientific_abstract` | string | 必填 | 中文科技文献摘要 |
| `dictionary_id` | string | 选填 | 用户词典编号(可选)。已保存词典的编号;词典术语在原文逐字出现时加权提升并归一到规范表达 |
| `custom_dictionary` | object | 选填 | 直接提交的自定义词典(与 dictionary_id 二选一) |
| `custom_dictionary.terms` | string[] | 条件必填 | 词典术语列表(直接提交词典时必填) |
| `custom_dictionary.weight_boost` | number | 选填 | 命中加权增量,范围 0–0.5,默认 0.08 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/zh/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "地震动记录选取的新视角：大数据与机器学习",
  "chinese_scientific_abstract": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。",
  "dictionary_id": "",
  "custom_dictionary": {},
  "custom_dictionary.terms": "",
  "custom_dictionary.weight_boost": 0.75
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "keywords": [
      {
        "keyword": "地震动记录",
        "term": "地震动记录",
        "normalized_term": "地震动记录",
        "confidence": 0.95,
        "rank": 1,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "结构抗震分析",
        "term": "结构抗震分析",
        "normalized_term": "结构抗震分析",
        "confidence": 0.9,
        "rank": 2,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "模糊聚类",
        "term": "模糊聚类",
        "normalized_term": "模糊聚类",
        "confidence": 0.85,
        "rank": 3,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "主成分分析",
        "term": "主成分分析",
        "normalized_term": "主成分分析",
        "confidence": 0.85,
        "rank": 4,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "工程结构时程分析",
        "term": "工程结构时程分析",
        "normalized_term": "工程结构时程分析",
        "confidence": 0.8,
        "rank": 5,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      }
    ],
    "document": {
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "language": "zh"
    },
    "document_title": "地震动记录选取的新视角：大数据与机器学习"
  },
  "meta": {
    "request_id": "req_04904d72d2164c6495ef81b5c212391b",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 6539,
    "created_at": "2026-12-04T09:25:05.427494+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_cf51e2acb9b447e9aa4342799848989c",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_058c96afaf474280ba0c54e2add872c0",
    "file_name": null
  }
}
```

### 10.2 批量文本

**端点**：`POST /api/v1/keywords/zh/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `chinese_scientific_abstract` | object[] | 必填 | 中文科技文献摘要 |
| `chinese_scientific_abstract[].id` | string | 选填 | 批量文本条目编号 |
| `chinese_scientific_abstract[].title` | string | 选填 | 文献题名 |
| `chinese_scientific_abstract[].text` | string | 必填 | 用户输入的文本内容 |
| `dictionary_id` | string | 选填 | 用户词典编号(可选)。已保存词典的编号;词典术语在原文逐字出现时加权提升并归一到规范表达 |
| `custom_dictionary` | object | 选填 | 直接提交的自定义词典(与 dictionary_id 二选一) |
| `custom_dictionary.terms` | string[] | 条件必填 | 词典术语列表(直接提交词典时必填) |
| `custom_dictionary.weight_boost` | number | 选填 | 命中加权增量,范围 0–0.5,默认 0.08 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/zh/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "地震动记录选取的新视角：大数据与机器学习",
    "糖尿病肾病关键基因识别与潜在靶点分析",
    "融合多尺度特征的工业表面微小缺陷检测"
  ],
  "chinese_scientific_abstract": [
    {
      "id": "DEMO_1",
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
    },
    {
      "id": "DEMO_2",
      "title": "糖尿病肾病关键基因识别与潜在靶点分析",
      "text": "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
    },
    {
      "id": "DEMO_3",
      "title": "融合多尺度特征的工业表面微小缺陷检测",
      "text": "复杂工业表面中的裂纹、划痕和孔洞通常具有尺度差异大、边缘模糊及背景纹理干扰强等特点。本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。多个公开数据集上的实验结果表明，该方法能够提高检测准确率与召回率，同时保持较低的推理延迟，适用于智能制造在线质量检测。"
    }
  ],
  "dictionary_id": "",
  "custom_dictionary": {},
  "custom_dictionary.terms": "",
  "custom_dictionary.weight_boost": 0.75
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_efe9a737c62c435f8e343c73dceddcf7",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_b9d36c425a5c4fb5ad3413ddb0c5d735",
        "result": {
          "keywords": [
            {
              "keyword": "地震动记录",
              "term": "地震动记录",
              "normalized_term": "地震动记录",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "结构抗震分析",
              "term": "结构抗震分析",
              "normalized_term": "结构抗震分析",
              "confidence": 0.8,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            }
          ],
          "document": {
            "title": "地震动记录选取的新视角：大数据与机器学习",
            "language": "zh"
          },
          "document_title": "地震动记录选取的新视角：大数据与机器学习"
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_16a007a947a14dacabf232ae1f9b59d9",
        "result": {
          "keywords": [
            {
              "keyword": "糖尿病肾病",
              "term": "糖尿病肾病",
              "normalized_term": "糖尿病肾病",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "加权基因共表达网络分析",
              "term": "加权基因共表达网络分析",
              "normalized_term": "加权基因共表达网络分析",
              "confidence": 0.9,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "VWF",
              "term": "VWF",
              "normalized_term": "VWF",
              "confidence": 0.85,
              "rank": 3,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "特征基因",
              "term": "特征基因",
              "normalized_term": "特征基因",
              "confidence": 0.8,
              "rank": 4,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            }
          ],
          "document": {
            "title": "糖尿病肾病关键基因识别与潜在靶点分析",
            "language": "zh"
          },
          "document_title": "糖尿病肾病关键基因识别与潜在靶点分析"
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_da18b61bcfd944e7b8917b9d9e850d77",
        "result": {
          "keywords": [
            {
              "keyword": "微小缺陷检测",
              "term": "微小缺陷检测",
              "normalized_term": "微小缺陷检测",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "多尺度特征增强",
              "term": "多尺度特征增强",
              "normalized_term": "多尺度特征增强",
              "confidence": 0.85,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "工业表面",
              "term": "工业表面",
              "normalized_term": "工业表面",
              "confidence": 0.8,
              "rank": 3,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "局部注意力",
              "term": "局部注意力",
              "normalized_term": "局部注意力",
              "confidence": 0.8,
              "rank": 4,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            }
          ],
          "document": {
            "title": "融合多尺度特征的工业表面微小缺陷检测",
            "language": "zh"
          },
          "document_title": "融合多尺度特征的工业表面微小缺陷检测"
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_432ee8f07f6b4195abca581e94825b52",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 19955,
    "created_at": "2026-12-04T09:37:08.699457+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_efe9a737c62c435f8e343c73dceddcf7",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0
  }
}
```

### 10.3 单文件

**端点**：`POST /api/v1/keywords/zh/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `chinese_scientific_abstract` | file | 必填 | 中文科技文献文件（上传 PDF/DOCX/TXT） |
| `dictionary_id` | string | 选填 | 用户词典编号(可选)。已保存词典的编号;词典术语在原文逐字出现时加权提升并归一到规范表达 |
| `custom_dictionary` | object | 选填 | 直接提交的自定义词典(与 dictionary_id 二选一) |
| `custom_dictionary.terms` | string[] | 条件必填 | 词典术语列表(直接提交词典时必填) |
| `custom_dictionary.weight_boost` | number | 选填 | 命中加权增量,范围 0–0.5,默认 0.08 |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/zh/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("chinese_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "dictionary_id": "",
  "custom_dictionary": {},
  "custom_dictionary.terms": "",
  "custom_dictionary.weight_boost": 0.75
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "keywords": [
      {
        "keyword": "地震动记录",
        "term": "地震动记录",
        "normalized_term": "地震动记录",
        "confidence": 0.95,
        "rank": 1,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "结构抗震分析",
        "term": "结构抗震分析",
        "normalized_term": "结构抗震分析",
        "confidence": 0.9,
        "rank": 2,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "模糊聚类",
        "term": "模糊聚类",
        "normalized_term": "模糊聚类",
        "confidence": 0.85,
        "rank": 3,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "主成分分析",
        "term": "主成分分析",
        "normalized_term": "主成分分析",
        "confidence": 0.85,
        "rank": 4,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      },
      {
        "keyword": "工程结构时程分析",
        "term": "工程结构时程分析",
        "normalized_term": "工程结构时程分析",
        "confidence": 0.8,
        "rank": 5,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": null
      }
    ],
    "document": {
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "language": "zh"
    },
    "document_title": "地震动记录选取的新视角：大数据与机器学习"
  },
  "meta": {
    "request_id": "req_04904d72d2164c6495ef81b5c212391b",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 6539,
    "created_at": "2026-12-04T09:25:05.427494+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_cf51e2acb9b447e9aa4342799848989c",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_058c96afaf474280ba0c54e2add872c0",
    "file_name": null
  }
}
```

### 10.4 批量文件

**端点**：`POST /api/v1/keywords/zh/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `chinese_scientific_abstract` | file[] | 必填 | 中文科技文献文件（上传 PDF/DOCX/TXT） |
| `dictionary_id` | string | 选填 | 用户词典编号(可选)。已保存词典的编号;词典术语在原文逐字出现时加权提升并归一到规范表达 |
| `custom_dictionary` | object | 选填 | 直接提交的自定义词典(与 dictionary_id 二选一) |
| `custom_dictionary.terms` | string[] | 条件必填 | 词典术语列表(直接提交词典时必填) |
| `custom_dictionary.weight_boost` | number | 选填 | 命中加权增量,范围 0–0.5,默认 0.08 |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/zh/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("chinese_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "dictionary_id": "",
  "custom_dictionary": {},
  "custom_dictionary.terms": "",
  "custom_dictionary.weight_boost": 0.75
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_efe9a737c62c435f8e343c73dceddcf7",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_b9d36c425a5c4fb5ad3413ddb0c5d735",
        "result": {
          "keywords": [
            {
              "keyword": "地震动记录",
              "term": "地震动记录",
              "normalized_term": "地震动记录",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "结构抗震分析",
              "term": "结构抗震分析",
              "normalized_term": "结构抗震分析",
              "confidence": 0.8,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            }
          ],
          "document": {
            "title": "地震动记录选取的新视角：大数据与机器学习",
            "language": "zh"
          },
          "document_title": "地震动记录选取的新视角：大数据与机器学习"
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_16a007a947a14dacabf232ae1f9b59d9",
        "result": {
          "keywords": [
            {
              "keyword": "糖尿病肾病",
              "term": "糖尿病肾病",
              "normalized_term": "糖尿病肾病",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "加权基因共表达网络分析",
              "term": "加权基因共表达网络分析",
              "normalized_term": "加权基因共表达网络分析",
              "confidence": 0.9,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "VWF",
              "term": "VWF",
              "normalized_term": "VWF",
              "confidence": 0.85,
              "rank": 3,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": null
            },
            {
              "keyword": "特征基因",
              "term": "特征基因",
              "normalized_term": "特征基因",
              "confidence
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 11. 英文科技文献关键词识别

> toolId：`en-keyword` · 从英文科研文献摘要中抽取专业关键词、缩写和主题短语。系统自动识别研究领域，并在算法内部自适应调用英文领域术语资源和标准术语映射规则，完成缩写识别、术语规范化与主题一致性校验；用户无需输入领域术语库或分类标准映射表。支持单文本、批量文本、单文件和批量文件。

### 11.1 单文本

**端点**：`POST /api/v1/keywords/en/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `english_scientific_abstract` | string | 必填 | 英文科研文献摘要 |
| `domain_terminology_library` | file (.json) | 选填 | 可选上传资源：领域术语库（.json） |
| `classification_standard_mapping_table` | file (.json) | 选填 | 可选上传资源：分类标准映射表（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/en/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
  "english_scientific_abstract": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "keywords": [
      {
        "keyword": "Multi-Group Policy Optimization",
        "term": "Multi-Group Policy Optimization",
        "normalized_term": "Multi-Group Policy Optimization",
        "confidence": 0.95,
        "rank": 1,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.85,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6131,
          "scene": "本文提出的强化学习优化方法，用于训练时鼓励多样化推理解"
        }
      },
      {
        "keyword": "reinforcement learning",
        "term": "reinforcement learning",
        "normalized_term": "reinforcement learning",
        "confidence": 0.9,
        "rank": 2,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.9,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6213,
          "scene": "用于提升视觉-语言模型推理性能的强化学习训练方法"
        }
      },
      {
        "keyword": "vision-language models",
        "term": "vision-language models",
        "normalized_term": "vision-language models",
        "confidence": 0.9,
        "rank": 3,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.6,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.5638,
          "scene": "视觉-语言多模态模型的推理能力研究对象"
        }
      },
      {
        "keyword": "reasoning diversity",
        "term": "reasoning diversity",
        "normalized_term": "reasoning diversity",
        "confidence": 0.85,
        "rank": 4,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.8,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6101,
          "scene": "模型推理路径多样性的评估指标"
        }
      }
    ],
    "document": {
      "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
      "language": "en"
    },
    "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
    "keywords_or_topic_phrases": [
      {
        "keyword": "Multi-Group Policy Optimization",
        "term": "Multi-Group Policy Optimization",
        "normalized_term": "Multi-Group Policy Optimization",
        "confidence": 0.95,
        "rank": 1,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.85,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6131,
          "scene": "本文提出的强化学习优化方法，用于训练时鼓励多样化推理解"
        }
      },
      {
        "keyword": "reinforcement learning",
        "term": "reinforcement learning",
        "normalized_term": "reinforcement learning",
        "confidence": 0.9,
        "rank": 2,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.9,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6213,
          "scene": "用于提升视觉-语言模型推理性能的强化学习训练方法"
        }
      },
      {
        "keyword": "vision-language models",
        "term": "vision-language models",
        "normalized_term": "vision-language models",
        "confidence": 0.9,
        "rank": 3,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.6,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.5638,
          "scene": "视觉-语言多模态模型的推理能力研究对象"
        }
      },
      {
        "keyword": "reasoning diversity",
        "term": "reasoning diversity",
        "normalized_term": "reasoning diversity",
        "confidence": 0.85,
        "rank": 4,
        "terminology_source": "mode
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 11.2 批量文本

**端点**：`POST /api/v1/keywords/en/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `english_scientific_abstract` | object[] | 必填 | 英文科研文献摘要 |
| `english_scientific_abstract[].id` | string | 选填 | 批量文本条目编号 |
| `english_scientific_abstract[].title` | string | 选填 | 文献题名 |
| `english_scientific_abstract[].text` | string | 必填 | 用户输入的文本内容 |
| `domain_terminology_library` | file (.json) | 选填 | 可选上传资源：领域术语库（.json） |
| `classification_standard_mapping_table` | file (.json) | 选填 | 可选上传资源：分类标准映射表（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/en/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
    "Timestep-Aware Block Masking for Efficient Diffusion Inference",
    "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection"
  ],
  "english_scientific_abstract": [
    {
      "id": "DEMO_1",
      "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
      "text": "Reinforcement learning can improve the reasoning performance of vision-language models, but it may also reduce the diversity of their reasoning paths. This study compares reinforcement-learning models with their base counterparts and finds that the former reason more deeply along a narrow set of strategies, while the latter explore broader alternatives. The proposed Multi-Group Policy Optimization method encourages diverse solutions during training. Experiments on established benchmarks show improved reasoning diversity and a better balance between accuracy and scalability."
    },
    {
      "id": "DEMO_2",
      "title": "Timestep-Aware Block Masking for Efficient Diffusion Inference",
      "text": "Diffusion models produce high-quality samples but require repeated denoising and therefore incur substantial inference cost. This study proposes timestep-aware block masking, which learns which network blocks should be executed or reused at each denoising step. Independent optimization and knowledge-guided mask refinement reduce memory consumption while preserving generation quality. Experiments across several diffusion architectures demonstrate consistent acceleration with limited quality loss."
    },
    {
      "id": "DEMO_3",
      "title": "Adaptive Temporal Graph Learning for Multivariate Anomaly Detection",
      "text": "Multivariate time-series anomaly detection is difficult because sensor noise, missing observations and operating-condition shifts can hide weak fault patterns. This study proposes a temporal graph framework that combines adaptive dependency learning, multi-scale temporal encoding and consistency regularization. Experiments on public industrial datasets show lower false-alarm rates and improved detection performance under heterogeneous operating conditions."
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_56f5554fea8241d88d351769e347956a",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_b40c3b30bba146afb03e0545c4226a87",
        "result": {
          "keywords": [
            {
              "keyword": "vision-language models",
              "term": "vision-language models",
              "normalized_term": "vision-language models",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP391.413",
                "label": "图像识别",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "计算技术、计算机技术",
                  "计算机的应用",
                  "信息处理（信息加工）",
                  "图像识别"
                ],
                "confidence": 0.7,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.5643,
                "scene": "本文研究的视觉-语言模型推理性能与推理路径多样性优化对象"
              }
            },
            {
              "keyword": "reinforcement learning",
              "term": "reinforcement learning",
              "normalized_term": "reinforcement learning",
              "confidence": 0.9,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP18",
                "label": "人工智能理论",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "自动化基础理论",
                  "人工智能理论"
                ],
                "confidence": 0.85,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.6213,
                "scene": "用于提升视觉-语言模型推理性能并影响推理路径多样性的训练方法"
              }
            },
            {
              "keyword": "Multi-Group Policy Optimization",
              "term": "Multi-Group Policy Optimization",
              "normalized_term": "Multi-Group Policy Optimization",
              "confidence": 0.85,
              "rank": 3,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP18",
                "label": "人工智能理论",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "自动化基础理论",
                  "人工智能理论"
                ],
                "confidence": 0.85,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.6131,
                "scene": "论文提出的鼓励多样化解的强化学习策略优化方法"
              }
            },
            {
              "keyword": "reasoning diversity",
              "term": "reasoning diversity",
              "normalized_term": "reasoning diversity",
              "confidence": 0.8,
              "rank": 4,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP18",
                "label": "人工智能理论",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "自动化基础理论",
                  "人工智能理论"
                ],
                "confidence": 0.8,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.6101,
                "scene": "强化学习训练中模型推理路径多样性的评价指标与优化目标"
              }
            }
          ],
          "document": {
            "title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
            "language": "en"
          },
          "document_title": "Divergent Thinking Through Reinforcement Learning in Vision-Language Models",
          "keywords_or_topic_phrases": [
            {
              "keyword": "vision-language models",
              "term": "vision-language models",
              "normalized_term": "vision-language models",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP391.413",
                "label": "图像识别",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "计算技术、计算机技术",
                  "计算机的应用",
                  "信息处理（信息加工）",
                  "图像识别"
                ],
                "confidence": 0.7,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.5643,
                "scene": "本文研究的视觉-语言模型推理性能与推理路径多样性优化对象"
              }
            },
            {
              "keyword": "reinforcement learning",
              "term": "reinforcement learning",
              "normalized_term": "reinforcement learning",
              "confidence": 0.9,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": 
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 11.3 单文件

**端点**：`POST /api/v1/keywords/en/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `english_scientific_abstract` | file | 必填 | 英文科研文献文件（上传 PDF/DOCX/TXT） |
| `domain_terminology_library` | file (.json) | 选填 | 可选上传资源：领域术语库（.json） |
| `classification_standard_mapping_table` | file (.json) | 选填 | 可选上传资源：分类标准映射表（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/en/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("english_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "keywords": [
      {
        "keyword": "Multi-Group Policy Optimization",
        "term": "Multi-Group Policy Optimization",
        "normalized_term": "Multi-Group Policy Optimization",
        "confidence": 0.95,
        "rank": 1,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.85,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6131,
          "scene": "本文提出的强化学习优化方法，用于训练时鼓励多样化推理解"
        }
      },
      {
        "keyword": "reinforcement learning",
        "term": "reinforcement learning",
        "normalized_term": "reinforcement learning",
        "confidence": 0.9,
        "rank": 2,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.9,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.6213,
          "scene": "用于提升视觉-语言模型推理性能的强化学习训练方法"
        }
      },
      {
        "keyword": "vision-language models",
        "term": "vision-language models",
        "normalized_term": "vision-language models",
        "confidence": 0.9,
        "rank": 3,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confidence": 0.6,
          "mapping_engine": "clc_retriever+batch_rerank",
          "dense_score": 0.5638,
          "scene": "视觉-语言多模态模型的推理能力研究对象"
        }
      },
      {
        "keyword": "reasoning diversity",
        "term": "reasoning diversity",
        "normalized_term": "reasoning diversity",
        "confidence": 0.85,
        "rank": 4,
        "terminology_source": "model",
        "source": "model",
        "custom_dictionary_hit": false,
        "weight_change": 0,
        "classification_mapping": {
          "system": "CLC",
          "code": "TP18",
          "label": "人工智能理论",
          "classification_path": [
            "工业技术",
            "自动化技术、计算机技术",
            "自动化基础理论",
            "人工智能理论"
          ],
          "confid
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 11.4 批量文件

**端点**：`POST /api/v1/keywords/en/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `english_scientific_abstract` | file[] | 必填 | 英文科研文献文件（上传 PDF/DOCX/TXT） |
| `domain_terminology_library` | file (.json) | 选填 | 可选上传资源：领域术语库（.json） |
| `classification_standard_mapping_table` | file (.json) | 选填 | 可选上传资源：分类标准映射表（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/keywords/en/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("english_scientific_abstract", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_56f5554fea8241d88d351769e347956a",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_b40c3b30bba146afb03e0545c4226a87",
        "result": {
          "keywords": [
            {
              "keyword": "vision-language models",
              "term": "vision-language models",
              "normalized_term": "vision-language models",
              "confidence": 0.95,
              "rank": 1,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP391.413",
                "label": "图像识别",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "计算技术、计算机技术",
                  "计算机的应用",
                  "信息处理（信息加工）",
                  "图像识别"
                ],
                "confidence": 0.7,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.5643,
                "scene": "本文研究的视觉-语言模型推理性能与推理路径多样性优化对象"
              }
            },
            {
              "keyword": "reinforcement learning",
              "term": "reinforcement learning",
              "normalized_term": "reinforcement learning",
              "confidence": 0.9,
              "rank": 2,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP18",
                "label": "人工智能理论",
                "classification_path": [
                  "工业技术",
                  "自动化技术、计算机技术",
                  "自动化基础理论",
                  "人工智能理论"
                ],
                "confidence": 0.85,
                "mapping_engine": "clc_retriever+batch_rerank",
                "dense_score": 0.6213,
                "scene": "用于提升视觉-语言模型推理性能并影响推理路径多样性的训练方法"
              }
            },
            {
              "keyword": "Multi-Group Policy Optimization",
              "term": "Multi-Group Policy Optimization",
              "normalized_term": "Multi-Group Policy Optimization",
              "confidence": 0.85,
              "rank": 3,
              "terminology_source": "model",
              "source": "model",
              "custom_dictionary_hit": false,
              "weight_change": 0,
              "classification_mapping": {
                "system": "CLC",
                "code": "TP18",
                "label": "人工智能理论",
                "classification_path": [
                  "工业技
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 12. 研究问题识别工具

> toolId：`rq-detect` · 从科技文献文件中识别研究空白、技术难点、核心任务和待解决问题，提取研究问题句与问题短语，并完成问题归并、主次关系组织、类型判定和统计分析。支持单文件和批量文件。

### 12.1 单文本

**端点**：`POST /api/v1/research-question/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `scientific_document_fragment` | string | 必填 | 科技文献文本片段或全文 |
| `text_format_requirement` | string | 选填 | 文本格式声明,影响溯源方式。枚举:"自动识别"(默认)、"纯文本"(跳过章节解析)、"章节结构文本"(启用标题路径溯源)、"JSON 结构文本"(按章节结构精确归属) |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/research-question/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "地震动记录选取的新视角：大数据与机器学习",
  "scientific_document_fragment": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。",
  "text_format_requirement": "章节结构文本"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document": {
      "title": "地震动记录选取的新视角：大数据与机器学习"
    },
    "document_title": "地震动记录选取的新视角：大数据与机器学习",
    "research_question_sentences": [
      {
        "sentence": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
        "text": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
        "id": "RQS1",
        "expression_type": "implicit",
        "confidence": 0.7,
        "source_sections": [
          "摘要"
        ]
      }
    ],
    "research_question_phrases": [
      {
        "id": "RQP1",
        "text": "形成自适应地震动记录推荐方法",
        "sentence_id": "RQS1",
        "normalized_question": "如何构建基于模糊聚类与主成分分析的自适应地震动记录推荐方法，以客观描述记录间的频谱差异并提升选取一致性？",
        "confidence": 0.7
      }
    ],
    "structured_research_questions": [
      {
        "research_question_id": "RQ1",
        "question": "如何构建基于模糊聚类与主成分分析的自适应地震动记录推荐方法，以客观描述记录间的频谱差异并提升选取一致性？",
        "normalized_question": "如何构建基于模糊聚类与主成分分析的自适应地震动记录推荐方法，以客观描述记录间的频谱差异并提升选取一致性？",
        "question_type": "method",
        "research_object": "地震动记录",
        "constraints": [
          "PEER 数据库",
          "不同场地类别"
        ],
        "role": "main",
        "parent_id": "",
        "confidence": 0.7
      }
    ],
    "statistics": {
      "sentence_count": 1,
      "phrase_count": 1,
      "expression_types": [
        {
          "type": "显式（explicit）",
          "count": 0,
          "ratio": 0
        },
        {
          "type": "隐式（implicit）",
          "count": 1,
          "ratio": 1
        }
      ]
    },
    "research_question_statistics": {
      "sentence_count": 1,
      "phrase_count": 1,
      "expression_types": [
        {
          "type": "显式（explicit）",
          "count": 0,
          "ratio": 0
        },
        {
          "type": "隐式（implicit）",
          "count": 1,
          "ratio": 1
        }
      ]
    }
  },
  "meta": {
    "request_id": "req_a23e303deaf249fe85a8d95f9dd7c795",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 5834,
    "created_at": "2026-12-04T09:46:12.232326+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_9d44080e0ade468087534e9c5780ae81",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_039c028774d4444396a188f6bd1e164e",
    "file_name": null
  }
}
```

### 12.2 批量文本

**端点**：`POST /api/v1/research-question/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `scientific_document_fragment` | object[] | 必填 | 科技文献文本片段或全文 |
| `scientific_document_fragment[].id` | string | 选填 | 批量文本条目编号 |
| `scientific_document_fragment[].title` | string | 选填 | 文献题名 |
| `scientific_document_fragment[].text` | string | 必填 | 用户输入的文本内容 |
| `text_format_requirement` | string | 选填 | 文本格式声明,影响溯源方式。枚举:"自动识别"(默认)、"纯文本"(跳过章节解析)、"章节结构文本"(启用标题路径溯源)、"JSON 结构文本"(按章节结构精确归属) |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/research-question/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "地震动记录选取的新视角：大数据与机器学习",
    "糖尿病肾病关键基因识别与潜在靶点分析",
    "融合多尺度特征的工业表面微小缺陷检测"
  ],
  "scientific_document_fragment": [
    {
      "id": "DEMO_1",
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "text": "合理选取地震动记录是结构抗震分析的重要基础。传统方法通常依赖震级、距离和场地类别进行人工分组，难以客观描述记录之间的频谱差异。本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。实验结果表明，该方法能够提高记录选取的一致性，并为工程结构时程分析提供更可靠的输入。"
    },
    {
      "id": "DEMO_2",
      "title": "糖尿病肾病关键基因识别与潜在靶点分析",
      "text": "糖尿病肾病是糖尿病常见的微血管并发症。研究从 GEO 数据库获取相关转录组数据，利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。随后通过通路富集、免疫微环境关联和分子对接分析验证候选基因的诊断及治疗价值。结果表明，VWF 等基因具有较高的识别能力和潜在靶向价值，可为糖尿病肾病的精准诊疗提供参考。"
    },
    {
      "id": "DEMO_3",
      "title": "融合多尺度特征的工业表面微小缺陷检测",
      "text": "复杂工业表面中的裂纹、划痕和孔洞通常具有尺度差异大、边缘模糊及背景纹理干扰强等特点。本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。多个公开数据集上的实验结果表明，该方法能够提高检测准确率与召回率，同时保持较低的推理延迟，适用于智能制造在线质量检测。"
    }
  ],
  "text_format_requirement": "章节结构文本"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_bd72c78056824134957927c1b062cc70",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_8f4668523a9b4c3c9c2c3ab055c8f8b0",
        "result": {
          "document": {
            "title": "地震动记录选取的新视角：大数据与机器学习"
          },
          "document_title": "地震动记录选取的新视角：大数据与机器学习",
          "research_question_sentences": [
            {
              "sentence": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
              "text": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
              "id": "RQS1",
              "expression_type": "implicit",
              "confidence": 0.6,
              "source_sections": [
                "摘要"
              ]
            }
          ],
          "research_question_phrases": [
            {
              "id": "RQP1",
              "text": "形成自适应地震动记录推荐方法",
              "sentence_id": "RQS1",
              "normalized_question": "如何构建自适应的地震动记录推荐方法，以客观刻画记录之间的频谱差异并提高选取一致性",
              "confidence": 0.6
            }
          ],
          "structured_research_questions": [
            {
              "research_question_id": "RQ1",
              "question": "如何构建自适应的地震动记录推荐方法，以客观刻画记录之间的频谱差异并提高选取一致性",
              "normalized_question": "如何构建自适应的地震动记录推荐方法，以客观刻画记录之间的频谱差异并提高选取一致性",
              "question_type": "method",
              "research_object": "地震动记录",
              "constraints": [
                "PEER 数据库",
                "震级与距离特征",
                "不同场地类别"
              ],
              "role": "main",
              "parent_id": "",
              "confidence": 0.6
            }
          ],
          "statistics": {
            "sentence_count": 1,
            "phrase_count": 1,
            "expression_types": [
              {
                "type": "显式（explicit）",
                "count": 0,
                "ratio": 0
              },
              {
                "type": "隐式（implicit）",
                "count": 1,
                "ratio": 1
              }
            ]
          },
          "research_question_statistics": {
            "sentence_count": 1,
            "phrase_count": 1,
            "expression_types": [
              {
                "type": "显式（explicit）",
                "count": 0,
                "ratio": 0
              },
              {
                "type": "隐式（implicit）",
                "count": 1,
                "ratio": 1
              }
            ]
          }
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_ebab76f62efb4117aba6e63f4685d1f1",
        "result": {
          "document": {
            "title": "糖尿病肾病关键基因识别与潜在靶点分析"
          },
          "document_title": "糖尿病肾病关键基因识别与潜在靶点分析",
          "research_question_sentences": [
            {
              "sentence": "利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。",
              "text": "利用加权基因共表达网络分析识别关键模块，并整合多种机器学习方法筛选特征基因。",
              "id": "RQS1",
              "expression_type": "implicit",
              "confidence": 0.6,
              "source_sections": [
                "摘要"
              ]
            }
          ],
          "research_question_phrases": [
            {
              "id": "RQP1",
              "text": "识别关键模块，并整合多种机器学习方法筛选特征基因",
              "sentence_id": "RQS1",
              "normalized_question": "如何通过加权基因共表达网络分析与机器学习方法，从糖尿病肾病转录组数据中筛选出具有诊断和治疗价值的关键特征基因？",
              "confidence": 0.6
            }
          ],
          "structured_research_questions": [
            {
              "research_question_id": "RQ1",
              "question": "如何通过加权基因共表达网络分析与机器学习方法，从糖尿病肾病转录组数据中筛选出具有诊断和治疗价值的关键特征基因？",
              "normalized_question": "如何通过加权基因共表达网络分析与机器学习方法，从糖尿病肾病转录组数据中筛选出具有诊断和治疗价值的关键特征基因？",
              "question_type": "objective",
              "research_object": "糖尿病肾病",
              "constraints": [
                "转录组数据（GEO数据库）",
                "加权基因共表达网络分析",
                "机器学习方法"
              ],
              "role": "main",
              "parent_id": "",
              "confidence": 0.6
            }
          ],
          "statistics": {
            "sentence_count": 1,
            "phrase_count": 1,
            "expression_types": [
              {
                "type": "显式（explicit）",
                "count": 0,
                "ratio": 0
              },
              {
                "type": "隐式（implicit）",
                "count": 1,
                "ratio": 1
              }
            ]
          },
          "research_question_statistics": {
            "sentence_count": 1,
            "phrase_count": 1,
            "expression_types": [
              {
                "type": "显式（explicit）",
                "count": 0,
                "ratio": 0
              },
              {
                "type": "隐式（implicit）",
                "count": 1,
                "ratio": 1
              }
            ]
          }
        }
      },
      {
        "index": 2,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_c65dbb2a8e9c4999bda69248a374c073",
        "result": {
          "document": {
            "title": "融合多尺度特征的工业表面微小缺陷检测"
          },
          "document_title": "融合多尺度特征的工业表面微小缺陷检测",
          "research_question_sentences": [
            {
              "sentence": "本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。",
              "text": "本文提出融合多尺度特征增强和局部注意力的微小缺陷检测方法，通过跨层特征融合改善缺陷区域表征。",
              "id": "RQS1",
              "expression_type": "implicit",
              "confidence": 0.75,
              "source_sections": [
                "摘要"
              ]
            }
       
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 12.3 单文件

**端点**：`POST /api/v1/research-question/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `scientific_document_fragment` | file | 必填 | 科技文献片段或全文文件（上传 PDF/DOCX/TXT） |
| `text_format_requirement` | string | 选填 | 文本格式声明,影响溯源方式。枚举:"自动识别"(默认)、"纯文本"(跳过章节解析)、"章节结构文本"(启用标题路径溯源)、"JSON 结构文本"(按章节结构精确归属) |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/research-question/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("scientific_document_fragment", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "text_format_requirement": "章节结构文本"
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document": {
      "title": "地震动记录选取的新视角：大数据与机器学习"
    },
    "document_title": "地震动记录选取的新视角：大数据与机器学习",
    "research_question_sentences": [
      {
        "sentence": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
        "text": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
        "id": "RQS1",
        "expression_type": "implicit",
        "confidence": 0.7,
        "source_sections": [
          "摘要"
        ]
      }
    ],
    "research_question_phrases": [
      {
        "id": "RQP1",
        "text": "形成自适应地震动记录推荐方法",
        "sentence_id": "RQS1",
        "normalized_question": "如何构建基于模糊聚类与主成分分析的自适应地震动记录推荐方法，以客观描述记录间的频谱差异并提升选取一致性？",
        "confidence": 0.7
      }
    ],
    "structured_research_questions": [
      {
        "research_question_id": "RQ1",
        "question": "如何构建基于模糊聚类与主成分分析的自适应地震动记录推荐方法，以客观描述记录间的频谱差异并提升选取一致性？",
        "normalized_question": "如何构建基于模糊聚类与主成分分析的自适应地震动记录推荐方法，以客观描述记录间的频谱差异并提升选取一致性？",
        "question_type": "method",
        "research_object": "地震动记录",
        "constraints": [
          "PEER 数据库",
          "不同场地类别"
        ],
        "role": "main",
        "parent_id": "",
        "confidence": 0.7
      }
    ],
    "statistics": {
      "sentence_count": 1,
      "phrase_count": 1,
      "expression_types": [
        {
          "type": "显式（explicit）",
          "count": 0,
          "ratio": 0
        },
        {
          "type": "隐式（implicit）",
          "count": 1,
          "ratio": 1
        }
      ]
    },
    "research_question_statistics": {
      "sentence_count": 1,
      "phrase_count": 1,
      "expression_types": [
        {
          "type": "显式（explicit）",
          "count": 0,
          "ratio": 0
        },
        {
          "type": "隐式（implicit）",
          "count": 1,
          "ratio": 1
        }
      ]
    }
  },
  "meta": {
    "request_id": "req_a23e303deaf249fe85a8d95f9dd7c795",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 5834,
    "created_at": "2026-12-04T09:46:12.232326+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_9d44080e0ade468087534e9c5780ae81",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_039c028774d4444396a188f6bd1e164e",
    "file_name": null
  }
}
```

### 12.4 批量文件

**端点**：`POST /api/v1/research-question/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `scientific_document_fragment` | file[] | 必填 | 科技文献片段或全文文件（上传 PDF/DOCX/TXT） |
| `text_format_requirement` | string | 选填 | 文本格式声明,影响溯源方式。枚举:"自动识别"(默认)、"纯文本"(跳过章节解析)、"章节结构文本"(启用标题路径溯源)、"JSON 结构文本"(按章节结构精确归属) |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/research-question/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("scientific_document_fragment", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "text_format_requirement": "章节结构文本"
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_bd72c78056824134957927c1b062cc70",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_8f4668523a9b4c3c9c2c3ab055c8f8b0",
        "result": {
          "document": {
            "title": "地震动记录选取的新视角：大数据与机器学习"
          },
          "document_title": "地震动记录选取的新视角：大数据与机器学习",
          "research_question_sentences": [
            {
              "sentence": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
              "text": "本文从 PEER 数据库选取地震动记录，先利用模糊聚类分析记录的震级与距离特征，再通过主成分分析对不同场地类别中的记录进行排序，形成自适应地震动记录推荐方法。",
              "id": "RQS1",
              "expression_type": "implicit",
              "confidence": 0.6,
              "source_sections": [
                "摘要"
              ]
            }
          ],
          "research_question_phrases": [
            {
              "id": "RQP1",
              "text": "形成自适应地震动记录推荐方法",
              "sentence_id": "RQS1",
              "normalized_question": "如何构建自适应的地震动记录推荐方法，以客观刻画记录之间的频谱差异并提高选取一致性",
              "confidence": 0.6
            }
          ],
          "structured_research_questions": [
            {
              "research_question_id": "RQ1",
              "question": "如何构建自适应的地震动记录推荐方法，以客观刻画记录之间的频谱差异并提高选取一致性",
              "normalized_question": "如何构建自适应的地震动记录推荐方法，以客观刻画记录之间的频谱差异并提高选取一致性",
              "question_type": "method",
              "research_object": "地震动记录",
              "constraints": [
                "PEER 数据库",
                "震级与距离特征",
                "不同场地类别"
              ],
              "role": "main",
              "parent_id": "",
              "confidence": 0.6
            }
          ],
          "statistics": {
            "sentence_count": 1,
            "phrase_count": 1,
            "expression_types": [
              {
                "type": "显式（explicit）",
                "count": 0,
                "ratio": 0
              },
              {
                "type": "隐式（implicit）",
                "count": 1,
                "ratio": 1
              }
            ]
          },
          "research_question_statistics": {
            "sentence_count": 1,
            "phrase_count": 1,
            "expression_types": [
              {
                "type": "显式（explicit）",
                "count": 0,
                "ratio": 0
              },
              {
                "type": "隐式（implicit）",
                "count": 1,
                "ratio": 1
              }
            ]
          }
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_ebab76f62efb4117aba6e63f4685d1f1",
        "result": {
          "document": {
            "title":
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 13. 引用情感识别

> toolId：`citation-sentiment` · 从科技文献全文中自动识别带有引文标记的句子，结合引用句上下文和引文元数据，判断原文作者对被引研究价值的态度属于支持、中立或有局限性。

### 13.1 单文本

**端点**：`POST /api/v1/citation-sentiment/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `scientific_document_full_text` | string | 必填 | 文献全文文本 |
| `reference_entries` | string | 选填 | 参考文献原始条目(每行一条,选填)。提供时作为判定辅助因素,不填不影响功能 |
| `citation_sentence_and_context` | object[] | 条件必填 | 引用句及上下文(自动派生,无需手填)。系统从文献文本定位含引用标记的句子并取前后句;手动提供时以所填为准 |
| `citation_sentence_and_context[].citation_sentence` | string | 必填 | 引用句文本 |
| `citation_sentence_and_context[].previous_context` | string | 必填 | 引用句上文 |
| `citation_sentence_and_context[].next_context` | string | 必填 | 引用句下文 |
| `citation_sentence_and_context[].citation_marker` | string | 必填 | 引文标记 |
| `citation_sentence_and_context[].citation_sub_span` | string | 条件必填 | 句内多引用拆分后该条引用对应的局部子片段 |
| `citation_metadata` | object[] | 条件必填 | 被引文献元数据(自动派生,无需手填)。由参考文献条目解析得到 |
| `citation_metadata[].raw_reference` | string | 条件必填 | 用户粘贴或上传的参考文献原始条目 |
| `citation_metadata[].citation_marker` | string | 必填 | 引文标记 |
| `citation_metadata[].publication_year` | string | 选填 | 被引文献发表年份 |
| `citation_metadata[].authors` | string[] | 选填 | 作者列表 |
| `citation_metadata[].work_name` | string | 选填 | 被引文献题名 |
| `citation_metadata[].venue` | string | 选填 | 期刊或会议名称 |
| `citation_metadata[].doi` | string | 选填 | 被引文献 DOI |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-sentiment/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "多尺度注意力图像分类研究",
  "scientific_document_full_text": "本文围绕图像分类中的注意力机制展开研究。已有研究表明该方法在小样本场景下泛化能力不足[1]。因此本文提出新的数据增强策略。Smith等人[2]的工作证实了注意力机制能提升检测精度。受此启发，我们设计了多尺度注意力模块。早期研究已将图模型引入结构化数据建模[5]。近年来图神经网络进一步拓展了该路线。然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。这一不足构成了本文的动机之一。",
  "reference_entries": "",
  "citation_sentence_and_context": [
    {
      "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
      "previous_context": "本文围绕图像分类中的注意力机制展开研究。",
      "next_context": "因此本文提出新的数据增强策略。",
      "citation_marker": "[1]",
      "citation_sub_span": "已有研究表明该方法在小样本场景下泛化能力不足。"
    },
    {
      "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
      "previous_context": "因此本文提出新的数据增强策略。",
      "next_context": "受此启发，我们设计了多尺度注意力模块。",
      "citation_marker": "[2]",
      "citation_sub_span": "Smith等人的工作证实了注意力机制能提升检测精度。"
    },
    {
      "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
      "previous_context": "受此启发，我们设计了多尺度注意力模块。",
      "next_context": "近年来图神经网络进一步拓展了该路线。",
      "citation_marker": "[5]",
      "citation_sub_span": "早期研究已将图模型引入结构化数据建模。"
    },
    {
      "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
      "previous_context": "近年来图神经网络进一步拓展了该路线。",
      "next_context": "这一不足构成了本文的动机之一。",
      "citation_marker": "[8]",
      "citation_sub_span": "然而该策略在长序列场景下的稳定性仍缺乏充分验证。"
    }
  ],
  "citation_metadata": [
    {
      "raw_reference": "[12] 作者甲. 被引文献题名[J]. 情报学报, 2024, 43(2): 120-130.",
      "citation_marker": "[12]",
      "publication_year": "2024",
      "authors": [
        "作者甲"
      ],
      "work_name": "被引文献题名",
      "venue": "情报学报",
      "doi": "10.1234/example.2024.001"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "多尺度注意力图像分类研究",
    "document": {
      "title": "多尺度注意力图像分类研究"
    },
    "citations": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "sentiment": "有局限性",
        "confidence": 0.9,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "sentiment": "支持",
        "confidence": 1,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
          "after": "受此启发，我们设计了多尺度注意力模块。"
        }
      },
      {
        "citation_id": "CIT3",
        "sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "citation_marker": "[5]",
        "citation_markers": [
          "[5]"
        ],
        "sentiment": "中立",
        "confidence": 0.9,
        "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "context": {
          "before": "受此启发，我们设计了多尺度注意力模块。",
          "current_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
          "after": "近年来图神经网络进一步拓展了该路线。"
        }
      },
      {
        "citation_id": "CIT4",
        "sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "citation_marker": "[8]",
        "citation_markers": [
          "[8]"
        ],
        "sentiment": "有局限性",
        "confidence": 1,
        "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "context": {
          "before": "近年来图神经网络进一步拓展了该路线。",
          "current_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
          "after": "这一不足构成了本文的动机之一。"
        }
      }
    ],
    "citation_sentiment_results": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "sentiment": "有局限性",
        "confidence": 0.9,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "sentiment": "支持",
        "confidence": 1,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
          "after": "受此启发，我们设计了多尺度注意力模块。"
        }
      },
      {
        "citation_id": "CIT3",
        "sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "citation_marker": "[5]",
        "citation_markers": [
          "[5]"
        ],
        "sentiment": "中立",
        "confidence": 0.9,
        "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "context": {
          "before": "受此启发，我们设计了多尺度注意力模块。",
          "current_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
          "after": "近年来图神经网络进一步拓展了该路线。"
        }
      },
      {
        "citation_id": "CIT4",
        "sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "citation_marker": "[8]",
        "citation_markers": [
          "[8]"
        ],
        "sentiment": "有局限性",
        "confidence": 1,
        "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "context": {
          "before": "近年来图神经网络进一步拓展了该路线。",
          "current_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
          "after": "这一不足构成了本文的动机之一。"
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_0519a8b1fb2f4fddbabe01843ff9c863",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 1586,
    "created_at": "2026-12-04T09:25:21.850807+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_11f1f1c5081045d8b5425fd4a3a82e9c",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_08402d4163884f5eba83846398098530",
    "file_name": null
  }
}
```

### 13.2 批量文本

**端点**：`POST /api/v1/citation-sentiment/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `citation_sentence_and_context` | object[] | 条件必填 | 引用句及上下文(自动派生,无需手填)。系统从文献文本定位含引用标记的句子并取前后句;手动提供时以所填为准 |
| `citation_sentence_and_context[].citation_sentence` | string | 必填 | 引用句文本 |
| `citation_sentence_and_context[].previous_context` | string | 必填 | 引用句上文 |
| `citation_sentence_and_context[].next_context` | string | 必填 | 引用句下文 |
| `citation_sentence_and_context[].citation_marker` | string | 必填 | 引文标记 |
| `citation_metadata` | object[] | 条件必填 | 被引文献元数据(自动派生,无需手填)。由参考文献条目解析得到 |
| `reference_entries` | object[] | 选填 | 可选：参考文献原始条目（字符串数组，逐条与引用数据对位） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-sentiment/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "文献A",
    "文献B"
  ],
  "citation_sentence_and_context": [
    {
      "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
      "previous_context": "针对图像分类任务，",
      "next_context": "因此本文提出新的数据增强策略。",
      "citation_marker": "[1]"
    },
    {
      "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
      "previous_context": "在目标检测领域，",
      "next_context": "受此启发，我们设计了多尺度注意力模块。",
      "citation_marker": "[2]"
    }
  ],
  "citation_metadata": [
    [
      {
        "citation_marker": "[1]",
        "authors": "张三",
        "work_name": "图像分类方法研究",
        "publication_year": "2024"
      }
    ],
    [
      {
        "citation_marker": "[2]",
        "authors": "Smith J",
        "work_name": "Attention for detection",
        "publication_year": "2023"
      }
    ]
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "partial_success",
  "data": {
    "batch_id": "tsk_db5a57a0aa8b43edba3da78ed99b81fd",
    "input_type": "texts",
    "total": 2,
    "success_count": 1,
    "failed_count": 1,
    "error_summary": "冲突审核 GLM-5.2 调用失败",
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_f5556cc44e64423693dd3a12ded04cdc",
        "result": {
          "document_title": "文献A",
          "document": {
            "title": "文献A"
          },
          "citations": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "sentiment": "中立",
              "confidence": 0.5,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ],
          "citation_sentiment_results": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "sentiment": "中立",
              "confidence": 0.5,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "failed",
        "code": 50001,
        "record_id": null,
        "result": {},
        "error": "冲突审核 GLM-5.2 调用失败"
      }
    ]
  },
  "meta": {
    "request_id": "req_ca689bb4eca644d79e77d423c7d35dbf",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 10437,
    "created_at": "2026-12-04T09:37:45.052621+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_db5a57a0aa8b43edba3da78ed99b81fd",
    "input_type": "texts",
    "total": 2,
    "success_count": 1,
    "failed_count": 1
  }
}
```

### 13.3 单文件

**端点**：`POST /api/v1/citation-sentiment/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `file` | file | 必填 | file |
| `citation_sentence_and_context` | object[] | 选填 | 可选：引用句卡片数组（完整一整句为一条）。提供时走信任卡片路径：输出引用句数=卡片数；不提供由后端自动抽取 |
| `citation_metadata` | object[] | 选填 | 可选：被引文献元数据数组（标记/作者/题名/年份/来源），作为意图/情感判定的辅助因素 |
| `reference_entries` | object[] | 选填 | 可选：参考文献原始条目（每行一条）。与解析出的元数据一并提供，作判定辅助因素 |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-sentiment/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("file", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "多尺度注意力图像分类研究",
    "document": {
      "title": "多尺度注意力图像分类研究"
    },
    "citations": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "sentiment": "有局限性",
        "confidence": 0.9,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "sentiment": "支持",
        "confidence": 1,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
          "after": "受此启发，我们设计了多尺度注意力模块。"
        }
      },
      {
        "citation_id": "CIT3",
        "sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "citation_marker": "[5]",
        "citation_markers": [
          "[5]"
        ],
        "sentiment": "中立",
        "confidence": 0.9,
        "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "context": {
          "before": "受此启发，我们设计了多尺度注意力模块。",
          "current_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
          "after": "近年来图神经网络进一步拓展了该路线。"
        }
      },
      {
        "citation_id": "CIT4",
        "sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "citation_marker": "[8]",
        "citation_markers": [
          "[8]"
        ],
        "sentiment": "有局限性",
        "confidence": 1,
        "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "context": {
          "before": "近年来图神经网络进一步拓展了该路线。",
          "current_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
          "after": "这一不足构成了本文的动机之一。"
        }
      }
    ],
    "citation_sentiment_results": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "sentiment": "有局限性",
        "confidence": 0.9,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "sentiment": "支持",
        "confidence": 1,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
    
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 13.4 批量文件

**端点**：`POST /api/v1/citation-sentiment/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `files` | file[] | 必填 | files |
| `citation_contexts_by_file` | object[] | 选填 | 可选：逐文件引用句卡片（数组的数组，外层下标=文件序）。提供时各文件输出引用句数=该文件卡片数 |
| `citation_metadata_by_file` | object[] | 选填 | 可选：逐文件被引文献元数据（数组的数组，与文件对位） |
| `reference_entries_by_file` | string[] | 选填 | 可选：逐文件参考文献原始条目（字符串数组，与文件对位） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-sentiment/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("files", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "partial_success",
  "data": {
    "batch_id": "tsk_db5a57a0aa8b43edba3da78ed99b81fd",
    "input_type": "texts",
    "total": 2,
    "success_count": 1,
    "failed_count": 1,
    "error_summary": "冲突审核 GLM-5.2 调用失败",
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_f5556cc44e64423693dd3a12ded04cdc",
        "result": {
          "document_title": "文献A",
          "document": {
            "title": "文献A"
          },
          "citations": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "sentiment": "中立",
              "confidence": 0.5,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ],
          "citation_sentiment_results": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "sentiment": "中立",
              "confidence": 0.5,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "failed",
        "code": 50001,
        "record_id": null,
        "result": {},
        "error": "冲突审核 GLM-5.2 调用失败"
      }
    ]
  },
  "meta": {
    "request_id": "req_ca689bb4eca644d79e77d423c7d35dbf",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 10437,
    "created_at": "2026-12-04T09:37:45.052621+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_db5a57a0aa8b43edba3da78ed99b81fd",
    "input_type": "texts",
    "total": 2,
    "success_count": 1,
    "failed_count": 1
  }
}
```

## 14. 引用意图识别

> toolId：`citation-intent` · 从科技文献全文文件中自动抽取引用句及其前后文，匹配引文元数据，并结合预处理后的训练集判断作者引用他人研究的动机。引用意图分为用于背景介绍、用于引入研究方法和用于结果比较三类。

### 14.1 单文本

**端点**：`POST /api/v1/citation-intent/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `scientific_document_full_text` | string | 必填 | 文献全文文本或文件 |
| `reference_entries` | string | 选填 | 参考文献原始条目(每行一条,选填)。提供时作为判定辅助因素,不填不影响功能 |
| `citation_sentence_and_context` | object[] | 条件必填 | 引用句及上下文(自动派生)。结构同引用情感识别 |
| `citation_sentence_and_context[].citation_sentence` | string | 必填 | 引用句文本 |
| `citation_sentence_and_context[].previous_context` | string | 必填 | 引用句上文 |
| `citation_sentence_and_context[].next_context` | string | 必填 | 引用句下文 |
| `citation_sentence_and_context[].citation_marker` | string | 必填 | 引文标记 |
| `citation_sentence_and_context[].citation_sub_span` | string | 条件必填 | 句内多引用拆分后该条引用对应的局部子片段 |
| `citation_metadata` | object[] | 条件必填 | 被引文献元数据(自动派生)。结构同引用情感识别 |
| `citation_metadata[].raw_reference` | string | 条件必填 | 用户粘贴或上传的参考文献原始条目 |
| `citation_metadata[].citation_marker` | string | 必填 | 引文标记 |
| `citation_metadata[].publication_year` | string | 选填 | 被引文献发表年份 |
| `citation_metadata[].authors` | string[] | 选填 | 作者列表 |
| `citation_metadata[].work_name` | string | 选填 | 被引文献题名 |
| `citation_metadata[].venue` | string | 选填 | 期刊或会议名称 |
| `citation_metadata[].doi` | string | 选填 | 被引文献 DOI |
| `preprocessed_training_set` | file (.json) | 选填 | 可选上传资源：引用预处理训练集（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-intent/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models",
  "scientific_document_full_text": "本文围绕图像分类中的注意力机制展开研究。已有研究表明该方法在小样本场景下泛化能力不足[1]。因此本文提出新的数据增强策略。Smith等人[2]的工作证实了注意力机制能提升检测精度。受此启发，我们设计了多尺度注意力模块。早期研究已将图模型引入结构化数据建模[5]。近年来图神经网络进一步拓展了该路线。然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。这一不足构成了本文的动机之一。",
  "reference_entries": "",
  "citation_sentence_and_context": [
    {
      "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
      "previous_context": "本文围绕图像分类中的注意力机制展开研究。",
      "next_context": "因此本文提出新的数据增强策略。",
      "citation_marker": "[1]",
      "citation_sub_span": "已有研究表明该方法在小样本场景下泛化能力不足。"
    },
    {
      "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
      "previous_context": "因此本文提出新的数据增强策略。",
      "next_context": "受此启发，我们设计了多尺度注意力模块。",
      "citation_marker": "[2]",
      "citation_sub_span": "Smith等人的工作证实了注意力机制能提升检测精度。"
    },
    {
      "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
      "previous_context": "受此启发，我们设计了多尺度注意力模块。",
      "next_context": "近年来图神经网络进一步拓展了该路线。",
      "citation_marker": "[5]",
      "citation_sub_span": "早期研究已将图模型引入结构化数据建模。"
    },
    {
      "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
      "previous_context": "近年来图神经网络进一步拓展了该路线。",
      "next_context": "这一不足构成了本文的动机之一。",
      "citation_marker": "[8]",
      "citation_sub_span": "然而该策略在长序列场景下的稳定性仍缺乏充分验证。"
    }
  ],
  "citation_metadata": [
    {
      "raw_reference": "[12] 作者甲. 被引文献题名[J]. 情报学报, 2024, 43(2): 120-130.",
      "citation_marker": "[12]",
      "publication_year": "2024",
      "authors": [
        "作者甲"
      ],
      "work_name": "被引文献题名",
      "venue": "情报学报",
      "doi": "10.1234/example.2024.001"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models",
    "document": {
      "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models"
    },
    "citations": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.95,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
          "after": "受此启发，我们设计了多尺度注意力模块。"
        }
      },
      {
        "citation_id": "CIT3",
        "sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "citation_marker": "[5]",
        "citation_markers": [
          "[5]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "context": {
          "before": "受此启发，我们设计了多尺度注意力模块。",
          "current_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
          "after": "近年来图神经网络进一步拓展了该路线。"
        }
      },
      {
        "citation_id": "CIT4",
        "sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "citation_marker": "[8]",
        "citation_markers": [
          "[8]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.7,
        "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "context": {
          "before": "近年来图神经网络进一步拓展了该路线。",
          "current_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
          "after": "这一不足构成了本文的动机之一。"
        }
      }
    ],
    "citation_intent_results": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.95,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
          "after": "受此启发，我们设计了多尺度注意力模块。"
        }
      },
      {
        "citation_id": "CIT3",
        "sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "citation_marker": "[5]",
        "citation_markers": [
          "[5]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "context": {
          "before": "受此启发，我们设计了多尺度注意力模块。",
          "current_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
          "after": "近年来图神经网络进一步拓展了该路线。"
        }
      },
      {
        "citation_id": "CIT4",
        "sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "citation_marker": "[8]",
        "citation_markers": [
          "[8]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.7,
        "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "context": {
          "before": "近年来图神经网络进一步拓展了该路线。",
          "current_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
          "after": "这一不足构成了本文的动机之一。"
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_575cac24a3804c27a96213ff7658553b",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 74793,
    "created_at": "2026-12-04T09:47:27.062167+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_85ce334c322b41b49958bbca187b2d13",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_62f52487bc1b4e31ba5be434b7653670",
    "file_name": null
  }
}
```

### 14.2 批量文本

**端点**：`POST /api/v1/citation-intent/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `citation_sentence_and_context` | object[] | 条件必填 | 引用句及上下文(自动派生)。结构同引用情感识别 |
| `citation_sentence_and_context[].citation_sentence` | string | 必填 | 引用句文本 |
| `citation_sentence_and_context[].previous_context` | string | 必填 | 引用句上文 |
| `citation_sentence_and_context[].next_context` | string | 必填 | 引用句下文 |
| `citation_sentence_and_context[].citation_marker` | string | 必填 | 引文标记 |
| `citation_metadata` | object[] | 条件必填 | 被引文献元数据(自动派生)。结构同引用情感识别 |
| `preprocessed_training_set` | object | 选填 | 预处理后的训练集引用。引用意图判定规则包:引用句抽取正则、三类意图定义(背景介绍/引入研究方法/结果比较)、关键词打分规则;注入提示词约束判定口径并在 LLM 判定后做后置校验调分(不训练模型) |
| `preprocessed_training_set.source` | string | 选填 | 资源来源或文献来源 |
| `preprocessed_training_set.resource_id` | string | 条件必填 | 数据库资源编号 |
| `reference_entries` | object[] | 选填 | 可选：参考文献原始条目（字符串数组，逐条与引用数据对位） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-intent/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "文献A",
    "文献B"
  ],
  "citation_sentence_and_context": [
    {
      "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
      "previous_context": "针对图像分类任务，",
      "next_context": "因此本文提出新的数据增强策略。",
      "citation_marker": "[1]"
    },
    {
      "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
      "previous_context": "在目标检测领域，",
      "next_context": "受此启发，我们设计了多尺度注意力模块。",
      "citation_marker": "[2]"
    }
  ],
  "citation_metadata": [
    [
      {
        "citation_marker": "[1]",
        "authors": "张三",
        "work_name": "图像分类方法研究",
        "publication_year": "2024"
      }
    ],
    [
      {
        "citation_marker": "[2]",
        "authors": "Smith J",
        "work_name": "Attention for detection",
        "publication_year": "2023"
      }
    ]
  ],
  "preprocessed_training_set": {
    "source": "database",
    "resource_id": "RES-BUNDLED-CITATION-INTENT"
  }
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_ced34694b12e47af9411466d5be4ba22",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_259c5aa160814d7d94c00280a6e6aa0c",
        "result": {
          "document_title": "文献A",
          "document": {
            "title": "文献A"
          },
          "citations": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.95,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ],
          "citation_intent_results": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.95,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_8849a24486394e40a9c319cbdb8c004a",
        "result": {
          "document_title": "文献B",
          "document": {
            "title": "文献B"
          },
          "citations": [
            {
              "citation_id": "CIT1",
              "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "citation_marker": "[2]",
              "citation_markers": [
                "[2]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.7,
              "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "context": {
                "before": "在目标检测领域，",
                "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
                "after": "受此启发，我们设计了多尺度注意力模块。"
              }
            }
          ],
          "citation_intent_results": [
            {
              "citation_id": "CIT1",
              "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "citation_marker": "[2]",
              "citation_markers": [
                "[2]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.7,
              "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "context": {
                "before": "在目标检测领域，",
                "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
                "after": "受此启发，我们设计了多尺度注意力模块。"
              }
            }
          ]
        }
      }
    ]
  },
  "meta": {
    "request_id": "req_0e1daf6e25fd409db684c6ef1cefbcd9",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 5377,
    "created_at": "2026-12-04T09:47:42.194352+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_ced34694b12e47af9411466d5be4ba22",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0
  }
}
```

### 14.3 单文件

**端点**：`POST /api/v1/citation-intent/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `file` | file | 必填 | file |
| `preprocessed_training_set` | file (.json) | 选填 | 可选上传资源：引用预处理训练集（.json） |
| `citation_sentence_and_context` | object[] | 选填 | 可选：引用句卡片数组（完整一整句为一条）。提供时走信任卡片路径：输出引用句数=卡片数；不提供由后端自动抽取 |
| `citation_metadata` | object[] | 选填 | 可选：被引文献元数据数组（标记/作者/题名/年份/来源），作为意图/情感判定的辅助因素 |
| `reference_entries` | object[] | 选填 | 可选：参考文献原始条目（每行一条）。与解析出的元数据一并提供，作判定辅助因素 |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-intent/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("file", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models",
    "document": {
      "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models"
    },
    "citations": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.95,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "context": {
          "before": "因此本文提出新的数据增强策略。",
          "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
          "after": "受此启发，我们设计了多尺度注意力模块。"
        }
      },
      {
        "citation_id": "CIT3",
        "sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "citation_marker": "[5]",
        "citation_markers": [
          "[5]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
        "context": {
          "before": "受此启发，我们设计了多尺度注意力模块。",
          "current_sentence": "早期研究已将图模型引入结构化数据建模[5]。",
          "after": "近年来图神经网络进一步拓展了该路线。"
        }
      },
      {
        "citation_id": "CIT4",
        "sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "citation_marker": "[8]",
        "citation_markers": [
          "[8]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.7,
        "citation_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
        "context": {
          "before": "近年来图神经网络进一步拓展了该路线。",
          "current_sentence": "然而该策略在长序列场景下的稳定性仍缺乏充分验证[8]。",
          "after": "这一不足构成了本文的动机之一。"
        }
      }
    ],
    "citation_intent_results": [
      {
        "citation_id": "CIT1",
        "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "citation_marker": "[1]",
        "citation_markers": [
          "[1]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.95,
        "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
        "context": {
          "before": "本文围绕图像分类中的注意力机制展开研究。",
          "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
          "after": "因此本文提出新的数据增强策略。"
        }
      },
      {
        "citation_id": "CIT2",
        "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
        "citation_marker": "[2]",
        "citation_markers": [
          "[2]"
        ],
        "intent": "用于背景介绍",
        "confidence": 0.85,
        "citation_sentence": "Smith等人[2]的
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 14.4 批量文件

**端点**：`POST /api/v1/citation-intent/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `files` | file[] | 必填 | files |
| `preprocessed_training_set` | file (.json) | 选填 | 可选上传资源：引用预处理训练集（.json） |
| `citation_contexts_by_file` | object[] | 选填 | 可选：逐文件引用句卡片（数组的数组，外层下标=文件序）。提供时各文件输出引用句数=该文件卡片数 |
| `citation_metadata_by_file` | object[] | 选填 | 可选：逐文件被引文献元数据（数组的数组，与文件对位） |
| `reference_entries_by_file` | string[] | 选填 | 可选：逐文件参考文献原始条目（字符串数组，与文件对位） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/citation-intent/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("files", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_ced34694b12e47af9411466d5be4ba22",
    "input_type": "texts",
    "total": 2,
    "success_count": 2,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_259c5aa160814d7d94c00280a6e6aa0c",
        "result": {
          "document_title": "文献A",
          "document": {
            "title": "文献A"
          },
          "citations": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.95,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ],
          "citation_intent_results": [
            {
              "citation_id": "CIT1",
              "sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "citation_marker": "[1]",
              "citation_markers": [
                "[1]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.95,
              "citation_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
              "context": {
                "before": "针对图像分类任务，",
                "current_sentence": "已有研究表明该方法在小样本场景下泛化能力不足[1]。",
                "after": "因此本文提出新的数据增强策略。"
              }
            }
          ]
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_8849a24486394e40a9c319cbdb8c004a",
        "result": {
          "document_title": "文献B",
          "document": {
            "title": "文献B"
          },
          "citations": [
            {
              "citation_id": "CIT1",
              "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "citation_marker": "[2]",
              "citation_markers": [
                "[2]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.7,
              "citation_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "context": {
                "before": "在目标检测领域，",
                "current_sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
                "after": "受此启发，我们设计了多尺度注意力模块。"
              }
            }
          ],
          "citation_intent_results": [
            {
              "citation_id": "CIT1",
              "sentence": "Smith等人[2]的工作证实了注意力机制能提升检测精度。",
              "citation_marker": "[2]",
              "citation_markers": [
                "[2]"
              ],
              "intent": "用于背景介绍",
              "confidence": 0.7,
              "citati
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 15. 概念定义句识别工具

> toolId：`definition-detect` · 识别包含概念定义表述的句子，并抽取被定义的核心概念词，形成“概念—定义”结构化映射。

### 15.1 单文本

**端点**：`POST /api/v1/concept-definition/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `scientific_document_fragment_or_batch_text` | string | 必填 | 科技文献全文片段或文本 |
| `domain_label` | string | 选填 | 领域标签。枚举:"自动识别"(默认)或 "01"–"32"。注入识别提示词作为领域语境,概念判定优先考虑该领域术语;随结果返回 |
| `output_format_requirement` | string | 选填 | 输出格式要求。枚举:"JSON"(默认)、"CSV"(结果附 csv_content 字段)、"数据库写入结构"(结果附 database_records 字段,含 concept_id 等 DB 就绪字段) |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/concept-definition/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "科技文献题目",
  "scientific_document_fragment_or_batch_text": "高校体育场馆的智慧化建设需要明确核心治理概念。智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。上述概念共同构成场馆数字化运营的理论基础。",
  "domain_label": "",
  "output_format_requirement": "JSON"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "definitions": [
      {
        "concept": "智慧治理",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "confidence": 0.95,
            "start": 23,
            "end": 77
          }
        ]
      },
      {
        "concept": "数据驱动决策",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "confidence": 0.95,
            "start": 77,
            "end": 119
          }
        ]
      }
    ],
    "definition_results": [
      {
        "concept": "智慧治理",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "confidence": 0.95,
            "start": 23,
            "end": 77
          }
        ]
      },
      {
        "concept": "数据驱动决策",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "confidence": 0.95,
            "start": 77,
            "end": 119
          }
        ]
      }
    ],
    "mappings": [
      {
        "concept": "智慧治理",
        "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。"
      },
      {
        "concept": "数据驱动决策",
        "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。"
      }
    ],
    "concept_definition_mappings": [
      {
        "concept": "智慧治理",
        "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。"
      },
      {
        "concept": "数据驱动决策",
        "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。"
      }
    ],
    "statistical_analysis_report": {
      "definition_sentence_count": 2,
      "concept_count": 2,
      "mapping_count": 2,
      "section_distribution": []
    },
    "document": {
      "title": "科技文献题目"
    },
    "document_title": "科技文献题目"
  },
  "meta": {
    "request_id": "req_07b7ba62554e4cb8b6f029dfb73a3f1c",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 3843,
    "created_at": "2026-12-04T09:30:26.535004+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_267cddb9f85e4ac794990d6ebbdb577f",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_7c492410ad50421ebf22d4b9ada581c5",
    "file_name": null
  }
}
```

### 15.2 批量文本

**端点**：`POST /api/v1/concept-definition/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `scientific_document_fragment_or_batch_text` | object[] | 必填 | 科技文献全文片段或文本 |
| `scientific_document_fragment_or_batch_text[].id` | string | 选填 | 批量文本条目编号 |
| `scientific_document_fragment_or_batch_text[].text` | string | 必填 | 用户输入的文本内容 |
| `scientific_document_fragment_or_batch_text[].title` | string | 选填 | 文献题名 |
| `domain_label` | string | 选填 | 领域标签。枚举:"自动识别"(默认)或 "01"–"32"。注入识别提示词作为领域语境,概念判定优先考虑该领域术语;随结果返回 |
| `output_format_requirement` | string | 选填 | 输出格式要求。枚举:"JSON"(默认)、"CSV"(结果附 csv_content 字段)、"数据库写入结构"(结果附 database_records 字段,含 concept_id 等 DB 就绪字段) |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/concept-definition/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "第 1 篇文献题目",
    "第 2 篇文献题目",
    "第 3 篇文献题目"
  ],
  "scientific_document_fragment_or_batch_text": [
    {
      "id": "DEMO_1",
      "text": "地震动记录选取需要兼顾记录间的相似性和频谱信息。模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。两种方法结合后可提高地震动记录选取的一致性。",
      "title": "第 1 篇文献题目"
    },
    {
      "id": "DEMO_2",
      "text": "糖尿病肾病研究需要从高维转录组数据中识别具有诊疗价值的分子特征。加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。研究据此筛选并验证VWF等候选基因。",
      "title": "第 2 篇文献题目"
    },
    {
      "id": "DEMO_3",
      "text": "复杂工业表面的微小缺陷容易受到尺度变化和背景纹理干扰。多尺度特征增强是融合不同分辨率层级的视觉特征，以提高模型对尺度差异明显和微小缺陷表征能力的方法。跨层特征融合是联合建模浅层细节特征与深层语义特征，以改善复杂背景下缺陷区域表达的方法。两种机制共同提升了微小缺陷检测的准确率与召回率。",
      "title": "第 3 篇文献题目"
    }
  ],
  "domain_label": "",
  "output_format_requirement": "JSON"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_e8797993e0ba4286add2c96fa9210cb1",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_7ad8d69070e44e409b60b3420d074ca0",
        "result": {
          "definitions": [
            {
              "concept": "模糊C-均值聚类",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "confidence": 0.9,
                  "start": 24,
                  "end": 68
                }
              ]
            },
            {
              "concept": "主成分分析",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "confidence": 0.9,
                  "start": 68,
                  "end": 110
                }
              ]
            }
          ],
          "definition_results": [
            {
              "concept": "模糊C-均值聚类",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "confidence": 0.9,
                  "start": 24,
                  "end": 68
                }
              ]
            },
            {
              "concept": "主成分分析",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "confidence": 0.9,
                  "start": 68,
                  "end": 110
                }
              ]
            }
          ],
          "mappings": [
            {
              "concept": "模糊C-均值聚类",
              "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。"
            },
            {
              "concept": "主成分分析",
              "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。"
            }
          ],
          "concept_definition_mappings": [
            {
              "concept": "模糊C-均值聚类",
              "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。"
            },
            {
              "concept": "主成分分析",
              "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。"
            }
          ],
          "statistical_analysis_report": {
            "definition_sentence_count": 2,
            "concept_count": 2,
            "mapping_count": 2,
            "section_distribution": []
          },
          "document": {
            "title": "第 1 篇文献题目"
          },
          "document_title": "第 1 篇文献题目"
        }
      },
      {
        "index": 1,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_b8489113c78f4cb89a0807b32f3117a2",
        "result": {
          "definitions": [
            {
              "concept": "加权基因共表达网络分析",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。",
                  "definition": "加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。",
                  "confidence": 0.95,
                  "start": 32,
                  "end": 73
                }
              ]
            },
            {
              "concept": "特征基因",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。",
                  "definition": "特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。",
                  "confidence": 0.9,
                  "start": 73,
                  "end": 118
                }
              ]
            }
          ],
          "definition_results": [
            {
              "concept": "加权基因共表达网络分析",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。",
                  "definition": "加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。",
                  "confidence": 0.95,
                  "start": 32,
                  "end": 73
                }
              ]
            },
            {
              "concept": "特征基因",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。",
                  "definition": "特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。",
                  "confidence": 0.9,
                  "start": 73,
                  "end": 118
                }
              ]
            }
          ],
          "mappings": [
            {
              "concept": "加权基因共表达网络分析",
              "definition": "加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。"
            },
            {
              "concept": "特征基因",
              "definition": "特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。"
            }
          ],
          "concept_definition_mappings": [
            {
              "concept": "加权基因共表达网络分析",
              "definition": "加权基因共表达网络分析是基于基因表达相关性构建共表达网络并识别关键模块的分析方法。"
            },
            {
              "concept": "特征基因",
              "definition": "特征基因是通过机器学习筛选得到、能够表征糖尿病肾病分子差异并具有诊断或治疗潜力的关键基因。"
            }
          ],
          "statistical_analysis_report": {
            "definition_sentence_count": 2,
  
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 15.3 单文件

**端点**：`POST /api/v1/concept-definition/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `scientific_document_fragment_or_batch_text` | file | 必填 | 科技文献全文片段或文件（上传 PDF/DOCX/TXT） |
| `domain_label` | string | 选填 | 领域标签。枚举:"自动识别"(默认)或 "01"–"32"。注入识别提示词作为领域语境,概念判定优先考虑该领域术语;随结果返回 |
| `output_format_requirement` | string | 选填 | 输出格式要求。枚举:"JSON"(默认)、"CSV"(结果附 csv_content 字段)、"数据库写入结构"(结果附 database_records 字段,含 concept_id 等 DB 就绪字段) |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/concept-definition/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("scientific_document_fragment_or_batch_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "domain_label": "",
  "output_format_requirement": "JSON"
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "definitions": [
      {
        "concept": "智慧治理",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "confidence": 0.95,
            "start": 23,
            "end": 77
          }
        ]
      },
      {
        "concept": "数据驱动决策",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "confidence": 0.95,
            "start": 77,
            "end": 119
          }
        ]
      }
    ],
    "definition_results": [
      {
        "concept": "智慧治理",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。",
            "confidence": 0.95,
            "start": 23,
            "end": 77
          }
        ]
      },
      {
        "concept": "数据驱动决策",
        "definition_count": 1,
        "definitions": [
          {
            "sentence": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。",
            "confidence": 0.95,
            "start": 77,
            "end": 119
          }
        ]
      }
    ],
    "mappings": [
      {
        "concept": "智慧治理",
        "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。"
      },
      {
        "concept": "数据驱动决策",
        "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。"
      }
    ],
    "concept_definition_mappings": [
      {
        "concept": "智慧治理",
        "definition": "智慧治理是以数据要素汇聚、智能分析和协同决策为基础，对高校体育场馆资源、服务与运营实施精细化管理的治理方式。"
      },
      {
        "concept": "数据驱动决策",
        "definition": "数据驱动决策是利用场馆运行、用户行为和资源配置数据支持管理判断与方案优化的决策过程。"
      }
    ],
    "statistical_analysis_report": {
      "definition_sentence_count": 2,
      "concept_count": 2,
      "mapping_count": 2,
      "section_distribution": []
    },
    "document": {
      "title": "科技文献题目"
    },
    "document_title": "科技文献题目"
  },
  "meta": {
    "request_id": "req_07b7ba62554e4cb8b6f029dfb73a3f1c",
    "schema_version": "1.0",
    "model_version": "semantic-toolkit-2026.08",
    "taxonomy_version": null,
    "ontology_version": null,
    "elapsed_ms": 3843,
    "created_at": "2026-12-04T09:30:26.535004+08:00",
    "database_dialect": "mysql",
    "task_id": "tsk_267cddb9f85e4ac794990d6ebbdb577f",
    "input_type": "text",
    "total": 1,
    "success_count": 1,
    "failed_count": 0,
    "record_id": "rec_7c492410ad50421ebf22d4b9ada581c5",
    "file_name": null
  }
}
```

### 15.4 批量文件

**端点**：`POST /api/v1/concept-definition/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `scientific_document_fragment_or_batch_text` | file[] | 必填 | 科技文献全文片段或文件（上传 PDF/DOCX/TXT） |
| `domain_label` | string | 选填 | 领域标签。枚举:"自动识别"(默认)或 "01"–"32"。注入识别提示词作为领域语境,概念判定优先考虑该领域术语;随结果返回 |
| `output_format_requirement` | string | 选填 | 输出格式要求。枚举:"JSON"(默认)、"CSV"(结果附 csv_content 字段)、"数据库写入结构"(结果附 database_records 字段,含 concept_id 等 DB 就绪字段) |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/concept-definition/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("scientific_document_fragment_or_batch_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "domain_label": "",
  "output_format_requirement": "JSON"
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_e8797993e0ba4286add2c96fa9210cb1",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_7ad8d69070e44e409b60b3420d074ca0",
        "result": {
          "definitions": [
            {
              "concept": "模糊C-均值聚类",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "confidence": 0.9,
                  "start": 24,
                  "end": 68
                }
              ]
            },
            {
              "concept": "主成分分析",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "confidence": 0.9,
                  "start": 68,
                  "end": 110
                }
              ]
            }
          ],
          "definition_results": [
            {
              "concept": "模糊C-均值聚类",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。",
                  "confidence": 0.9,
                  "start": 24,
                  "end": 68
                }
              ]
            },
            {
              "concept": "主成分分析",
              "definition_count": 1,
              "definitions": [
                {
                  "sentence": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。",
                  "confidence": 0.9,
                  "start": 68,
                  "end": 110
                }
              ]
            }
          ],
          "mappings": [
            {
              "concept": "模糊C-均值聚类",
              "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。"
            },
            {
              "concept": "主成分分析",
              "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。"
            }
          ],
          "concept_definition_mappings": [
            {
              "concept": "模糊C-均值聚类",
              "definition": "模糊C-均值聚类是通过数据点对不同聚类中心的隶属度迭代更新，实现地震动记录软划分的方法。"
            },
            {
              "concept": "主成分分析",
              "definition": "主成分分析是将多个相关频谱指标转换为少数综合指标，并据此对地震动记录进行排序的方法。"
            }
          ],
          "statistical_analysis_report": {
            "definition_sentence_count": 2,
        
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 16. 中英文通用领域命名实体识别

> toolId：`general-ner` · 识别中英文科技文本中的人名、地名、机构名和事件等通用实体，并返回实体位置与上下文。

### 16.1 单文本

**端点**：`POST /api/v1/ner/general/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `bilingual_scientific_document_text` | string | 必填 | 中英文科技文献文本 |
| `general_domain_annotated_corpus` | file (.json) | 选填 | 可选上传资源：通用领域标注语料（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/general/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "科技文献题目",
  "bilingual_scientific_document_text": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目"
    },
    "entities": [
      {
        "text": "美国太平洋地震工程研究中心",
        "type": "ORGANIZATION",
        "confidence": 0.92,
        "start": 13,
        "end": 26,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
        "entity_id": null,
        "entity_type_name": "机构名称"
      },
      {
        "text": "刘亭亭",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 0,
        "end": 3,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "吕大刚",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 4,
        "end": 7,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "李鸿晶",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 8,
        "end": 11,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "南京",
        "type": "LOCATION",
        "confidence": 0.95,
        "start": 48,
        "end": 50,
        "normalized_name": "南京",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "mapping_source": "variant_lexicon",
        "canonical_en": "Nanjing",
        "standard_names": {
          "en": "Nanjing",
          "zh": "南京"
        },
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "地名"
      }
    ],
    "entity_results": [
      {
        "text": "美国太平洋地震工程研究中心",
        "type": "ORGANIZATION",
        "confidence": 0.92,
        "start": 13,
        "end": 26,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
        "entity_id": null,
        "entity_type_name": "机构名称"
      },
      {
        "text": "刘亭亭",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 0,
        "end": 3,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "吕大刚",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 4,
        "end": 7,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "李鸿晶",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 8,
        "end": 11,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "南京",
        "type": "LOCATION",
        "confidence": 0.95,
        "start": 48,
        "end": 50,
        "normalized_name": "南京",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "mapping_source": "variant_lexicon",
        "canonical_en": "Nanjing",
        "standard_names": {
          "en": "Nanjing",
          "zh": "南京"
        },
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "地名"
      }
    ],
    "mappings": [
      {
        "text": "美国太平洋地震工程研究中心",
        "type": "ORGANIZATION",
        "confidence": 0.92,
        "start": 13,
        "end": 26,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
        "entity_id": null,
        "entity_type_name": "机构名称"
      },
      {
        "text": "刘亭亭",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 0,
        "end": 3,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "吕大刚",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 4,
        "end": 7,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "李鸿晶",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 8,
        "end": 11,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "南京",
        "type": "LOCATION",
        "confidence": 0.95,
        "start": 48,
        "end": 50,
        "normalized_name": "南京",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "mapping_source": "variant_lexicon",
        "canonical_en": "Nanjing",
        "standard_names": {
          "en": "Nanjing",
          "zh": "南京"
        },
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "地名"
      }
    ],
    "entity_mappings": [
      {
        "text": "美国太平洋地震工程研究中心",
        "type": "ORGANIZATION",
        "confidence": 0.92,
        "start": 13,
        "end": 26,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
        "entity_id": null,
        "entity_type_name": "机构名称"
      },
      {
        "text": "刘亭亭",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 0,
        "end": 3,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "吕大刚",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 4,
        "end": 7,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 16.2 批量文本

**端点**：`POST /api/v1/ner/general/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `bilingual_scientific_document_text` | object[] | 必填 | 中英文科技文献文本 |
| `bilingual_scientific_document_text[].id` | string | 选填 | 批量文本条目编号 |
| `bilingual_scientific_document_text[].text` | string | 必填 | 用户输入的文本内容 |
| `bilingual_scientific_document_text[].title` | string | 选填 | 文献题名 |
| `general_domain_annotated_corpus` | file (.json) | 选填 | 可选上传资源：通用领域标注语料（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/general/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "第 1 篇文献题目",
    "第 2 篇文献题目",
    "第 3 篇文献题目"
  ],
  "bilingual_scientific_document_text": [
    {
      "id": "DEMO_1",
      "text": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究。",
      "title": "第 1 篇文献题目"
    },
    {
      "id": "DEMO_2",
      "text": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
      "title": "第 2 篇文献题目"
    },
    {
      "id": "DEMO_3",
      "text": "桂林医学院研究团队从GEO数据库获取糖尿病肾病转录组数据，并开展糖尿病肾病关键基因研究。",
      "title": "第 3 篇文献题目"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_3aeb3e3b16e7463b8fe167dcd71e5a21",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_efa8d319972c466bb7919994a8683b52",
        "result": {
          "document_title": "第 1 篇文献题目",
          "document": {
            "title": "第 1 篇文献题目"
          },
          "entities": [
            {
              "text": "石河子大学体育学院",
              "type": "ORGANIZATION",
              "start": 13,
              "end": 22,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "机构名称",
              "confidence": 0.9
            },
            {
              "text": "余洪涛",
              "type": "PERSON",
              "start": 0,
              "end": 3,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "佟志刚",
              "type": "PERSON",
              "start": 4,
              "end": 7,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "崔芸熙",
              "type": "PERSON",
              "start": 8,
              "end": 11,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院。",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "新疆",
              "type": "LOCATION",
              "start": 28,
              "end": 30,
              "context": "研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "地名",
              "confidence": 0.9
            }
          ],
          "entity_results": [
            {
              "text": "石河子大学体育学院",
              "type": "ORGANIZATION",
              "start": 13,
              "end": 22,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "机构名称",
              "confidence": 0.9
            },
            {
              "text": "余洪涛",
              "type": "PERSON",
              "start": 0,
              "end": 3,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "佟志刚",
              "type": "PERSON",
              "start": 4,
              "end": 7,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "崔芸熙",
              "type": "PERSON",
              "start": 8,
              "end": 11,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院。",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "新疆",
              "type": "LOCATION",
              "start": 28,
              "end": 30,
              "context": "研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "地名",
              "confidence": 0.9
            }
          ],
          "mappings": [
            {
              "text": "石河子大学体育学院",
              "type": "ORGANIZATION",
              "start": 13,
              "end": 22,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "机构名称",
              "confidence": 0.9
            },
            {
              "text": "余洪涛",
              "type": "PERSON",
              "start": 0,
              "end": 3,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "佟志刚",
              "type": "PERSON",
              "start": 4,
              "end": 7,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "崔芸熙",
              "type": "PERSON",
              "start": 8,
              "end": 11,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院。",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "新疆",
              "type": "LOCATION",
              "start": 28,
              "end": 30,
              "context": "研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "地名",
              "confidence": 0.9
            }
          ],
          "entity_mappings": [
            {
              "text": "石河子大学体育学院",
              "type": "ORGANIZATION",
              "start": 13,
              "end": 22,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "机构名称",
              "confidence": 0.9
            },
            {
              "text": "余洪涛",
              "type": "PERSON",
              "start": 0,
              "end": 3,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },

…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 16.3 单文件

**端点**：`POST /api/v1/ner/general/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `bilingual_scientific_document_text` | file | 必填 | 中英文科技文献文件（上传 PDF/DOCX/TXT） |
| `general_domain_annotated_corpus` | file (.json) | 选填 | 可选上传资源：通用领域标注语料（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/general/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("bilingual_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目"
    },
    "entities": [
      {
        "text": "美国太平洋地震工程研究中心",
        "type": "ORGANIZATION",
        "confidence": 0.92,
        "start": 13,
        "end": 26,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
        "entity_id": null,
        "entity_type_name": "机构名称"
      },
      {
        "text": "刘亭亭",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 0,
        "end": 3,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "吕大刚",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 4,
        "end": 7,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "李鸿晶",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 8,
        "end": 11,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "南京",
        "type": "LOCATION",
        "confidence": 0.95,
        "start": 48,
        "end": 50,
        "normalized_name": "南京",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "mapping_source": "variant_lexicon",
        "canonical_en": "Nanjing",
        "standard_names": {
          "en": "Nanjing",
          "zh": "南京"
        },
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "地名"
      }
    ],
    "entity_results": [
      {
        "text": "美国太平洋地震工程研究中心",
        "type": "ORGANIZATION",
        "confidence": 0.92,
        "start": 13,
        "end": 26,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析。",
        "entity_id": null,
        "entity_type_name": "机构名称"
      },
      {
        "text": "刘亭亭",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 0,
        "end": 3,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "吕大刚",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 4,
        "end": 7,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "李鸿晶",
        "type": "PERSON",
        "confidence": 0.95,
        "start": 8,
        "end": 11,
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究，并在南京完成了实验分析",
        "entity_id": null,
        "entity_type_name": "人名"
      },
      {
        "text": "南京",
        "type": "LOCATION"
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 16.4 批量文件

**端点**：`POST /api/v1/ner/general/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `bilingual_scientific_document_text` | file[] | 必填 | 中英文科技文献文件（上传 PDF/DOCX/TXT） |
| `general_domain_annotated_corpus` | file (.json) | 选填 | 可选上传资源：通用领域标注语料（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/general/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("bilingual_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_3aeb3e3b16e7463b8fe167dcd71e5a21",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_efa8d319972c466bb7919994a8683b52",
        "result": {
          "document_title": "第 1 篇文献题目",
          "document": {
            "title": "第 1 篇文献题目"
          },
          "entities": [
            {
              "text": "石河子大学体育学院",
              "type": "ORGANIZATION",
              "start": 13,
              "end": 22,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "机构名称",
              "confidence": 0.9
            },
            {
              "text": "余洪涛",
              "type": "PERSON",
              "start": 0,
              "end": 3,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "佟志刚",
              "type": "PERSON",
              "start": 4,
              "end": 7,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "崔芸熙",
              "type": "PERSON",
              "start": 8,
              "end": 11,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院。",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "新疆",
              "type": "LOCATION",
              "start": 28,
              "end": 30,
              "context": "研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "地名",
              "confidence": 0.9
            }
          ],
          "entity_results": [
            {
              "text": "石河子大学体育学院",
              "type": "ORGANIZATION",
              "start": 13,
              "end": 22,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "机构名称",
              "confidence": 0.9
            },
            {
              "text": "余洪涛",
              "type": "PERSON",
              "start": 0,
              "end": 3,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院，研究团队在新疆石河子开展高校体育场馆智慧治理研究",
              "entity_id": null,
              "entity_type_name": "人名",
              "confidence": 0.9
            },
            {
              "text": "佟志刚",
              "type": "PERSON",
              "start": 4,
              "end": 7,
              "context": "余洪涛、佟志刚和崔芸熙来自石河子大学体育学院",
         
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 17. 中英文通用科研实体识别

> toolId：`research-ner` · 识别科研方法、数据资料、仪器设备、理论原理和研究问题等通用科研实体。

### 17.1 单文本

**端点**：`POST /api/v1/ner/research/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `academic_abstract_or_technical_report_text` | string | 必填 | 中英文学术论文摘要或技术报告文本 |
| `multi_domain_scientific_corpus` | file (.json) | 选填 | 可选上传资源：多领域科研语料（.json） |
| `manually_labeled_data` | file (.json) | 选填 | 可选上传资源：科研实体标准词表（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/research/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "科技文献题目",
  "academic_abstract_or_technical_report_text": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目"
    },
    "entities": [
      {
        "text": "地震动记录自适应选取",
        "type": "TOPIC",
        "confidence": 0.85,
        "standard_names": {
          "zh": "地震动记录自适应选取",
          "en": "adaptive selection of ground motion records"
        },
        "start": 44,
        "end": 54,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.85,
        "entity_id": null,
        "entity_type_name": "研究问题"
      },
      {
        "text": "PEER数据库",
        "type": "DATASET",
        "confidence": 0.95,
        "standard_names": {
          "zh": "PEER强震地面运动数据库",
          "en": "PEER Ground Motion Database (Pacific Earthquake Engineering Research Center)"
        },
        "start": 4,
        "end": 11,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.9,
        "entity_id": null,
        "entity_type_name": "数据资料"
      },
      {
        "text": "主成分分析",
        "type": "METHOD",
        "confidence": 0.95,
        "standard_names": {
          "zh": "主成分分析",
          "en": "Principal Component Analysis"
        },
        "start": 30,
        "end": 35,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.98,
        "entity_id": null,
        "entity_type_name": "科研方法"
      },
      {
        "text": "模糊聚类",
        "type": "METHOD",
        "confidence": 0.95,
        "standard_names": {
          "zh": "模糊聚类",
          "en": "Fuzzy Clustering"
        },
        "start": 25,
        "end": 29,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "entity_id": null,
        "entity_type_name": "科研方法"
      },
      {
        "text": "场地类别",
        "type": "TOPIC",
        "confidence": 0.8,
        "standard_names": {
          "zh": "场地类别",
          "en": "site class"
        },
        "start": 60,
        "end": 64,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "entity_id": null,
        "entity_type_name": "研究问题"
      },
      {
        "text": "频谱差异",
        "type": "TOPIC",
        "confidence": 0.8,
        "standard_names": {
          "zh": "频谱差异",
          "en": "spectral difference"
        },
        "start": 65,
        "end": 69,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.85,
        "entity_id": null,
        "entity_type_name": "研究问题"
      }
    ],
    "entity_results": [
      {
        "text": "地震动记录自适应选取",
        "type": "TOPIC",
        "confidence": 0.85,
        "standard_names": {
          "zh": "地震动记录自适应选取",
          "en": "adaptive selection of ground motion records"
        },
        "start": 44,
        "end": 54,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.85,
        "entity_id": null,
        "entity_type_name": "研究问题"
      },
      {
        "text": "PEER数据库",
        "type": "DATASET",
        "confidence": 0.95,
        "standard_names": {
          "zh": "PEER强震地面运动数据库",
          "en": "PEER Ground Motion Database (Pacific Earthquake Engineering Research Center)"
        },
        "start": 4,
        "end": 11,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.9,
        "entity_id": null,
        "entity_type_name": "数据资料"
      },
      {
        "text": "主成分分析",
        "type": "METHOD",
        "confidence": 0.95,
        "standard_names": {
          "zh": "主成分分析",
          "en": "Principal Component Analysis"
        },
        "start": 30,
        "end": 35,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.98,
        "entity_id": null,
        "entity_type_name": "科研方法"
      },
      {
        "text": "模糊聚类",
        "type": "METHOD",
        "confidence": 0.95,
        "standard_names": {
          "zh": "模糊聚类",
          "en": "Fuzzy Clustering"
        },
        "start": 25,
        "end": 29,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "entity_id": null,
        "entity_type_name": "科研方法"
      },
      {
        "text": "场地类别",
        "type": "TOPIC",
        "confidence": 0.8,
        "standard_names": {
          "zh": "场地类别",
          "en": "site class"
        },
        "start": 60,
        "end": 64,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "entity_id": null,
        "entity_type_name": "研究问题"
      },
      {
        "text": "频谱差异",
        "type": "TOPIC",
        "confidence": 0.8,
        "standard_names": {
          "zh": "频谱差异",
          "en": "spectral difference"
        },
        "start": 65,
        "end": 69,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.85,
        "entity_id": null,
        "entity_type_name": "研究问题"
      }
    ],
    "mappings": [
      {
        "text": "地震动记录自适应选取",
        "type": "TOPIC",
        "confidence": 0.85,
 
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 17.2 批量文本

**端点**：`POST /api/v1/ner/research/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `academic_abstract_or_technical_report_text` | object[] | 必填 | 中英文学术论文摘要或技术报告文本 |
| `academic_abstract_or_technical_report_text[].id` | string | 选填 | 批量文本条目编号 |
| `academic_abstract_or_technical_report_text[].title` | string | 选填 | 文献题名 |
| `academic_abstract_or_technical_report_text[].text` | string | 必填 | 用户输入的文本内容 |
| `multi_domain_scientific_corpus` | file (.json) | 选填 | 可选上传资源：多领域科研语料（.json） |
| `manually_labeled_data` | file (.json) | 选填 | 可选上传资源：科研实体标准词表（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/research/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
    "地震动记录选取的新视角：大数据与机器学习",
    "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因"
  ],
  "academic_abstract_or_technical_report_text": [
    {
      "id": "DEMO_1",
      "title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
      "text": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题。"
    },
    {
      "id": "DEMO_2",
      "title": "地震动记录选取的新视角：大数据与机器学习",
      "text": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异。"
    },
    {
      "id": "DEMO_3",
      "title": "基于WGCNA和113种机器学习算法鉴定糖尿病肾病关键基因",
      "text": "研究从GEO数据库获取转录组数据，采用WGCNA和113种机器学习算法开展糖尿病肾病关键基因识别，并分析VWF的潜在诊疗价值。"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_cd7da2d812c84da7be410b4532b5378e",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_9ceaf95b0d1748a9a00bea0ce6043682",
        "result": {
          "document_title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
          "document": {
            "title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究"
          },
          "entities": [
            {
              "text": "高校体育场馆可持续发展",
              "type": "TOPIC",
              "confidence": 0.85,
              "standard_names": {
                "zh": "高校体育场馆可持续发展",
                "en": "Sustainable Development of University Sports Venues"
              },
              "start": 52,
              "end": 63,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.85,
              "entity_id": null,
              "entity_type_name": "研究问题"
            },
            {
              "text": "高校体育场馆智慧治理",
              "type": "TOPIC",
              "confidence": 0.9,
              "standard_names": {
                "zh": "高校体育场馆智慧治理",
                "en": "Smart Governance of University Sports Venues"
              },
              "start": 33,
              "end": 43,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.85,
              "entity_id": null,
              "entity_type_name": "研究问题"
            },
            {
              "text": "文献资料法",
              "type": "METHOD",
              "confidence": 0.85,
              "standard_names": {
                "zh": "文献资料法",
                "en": "Literature Review Method"
              },
              "start": 4,
              "end": 9,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.9,
              "entity_id": null,
              "entity_type_name": "科研方法"
            },
            {
              "text": "逻辑分析法",
              "type": "METHOD",
              "confidence": 0.85,
              "standard_names": {
                "zh": "逻辑分析法",
                "en": "逻辑分析法（逻辑分析，Logical Analysis）"
              },
              "start": 10,
              "end": 15,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.7,
              "entity_id": null,
              "entity_type_name": "科研方法"
            },
            {
              "text": "大数据技术",
              "type": "METHOD",
              "confidence": 0.9,
              "standard_names": {
                "zh": "大数据技术",
                "en": "Big Data Technology"
              },
              "start": 26,
              "end": 31,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.9,
              "entity_id": null,
              "entity_type_name": "科研方法"
            }
          ],
          "entity_results": [
            {
              "text": "高校体育场馆可持续发展",
              "type": "TOPIC",
              "confidence": 0.85,
              "standard_names": {
                "zh": "高校体育场馆可持续发展",
                "en": "Sustainable Development of University Sports Venues"
              },
              "start": 52,
              "end": 63,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.85,
              "entity_id": null,
              "entity_type_name": "研究问题"
            },
            {
              "text": "高校体育场馆智慧治理",
              "type": "TOPIC",
              "confidence": 0.9,
              "standard_names": {
                "zh": "高校体育场馆智慧治理",
                "en": "Smart Governance of University Sports Venues"
              },
              "start": 33,
              "end": 43,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.85,
              "entity_id": null,
              "entity_type_name": "研究问题"
            },
            {
              "text": "文献资料法",
              "type": "METHOD",
              "confidence": 0.85,
              "standard_names": {
                "zh": "文献资料法",
                "en": "Literature Review Method"
              },
              "start": 4,
              "end": 9,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.9,
              "entity_id": null,
              "entity_type_name": "科研方法"
            },
            {
              "text": "逻辑分析法",
              "type": "METHOD",
              "confidence": 0.85,
              "standard_names": {
                "zh": "逻辑分析法",
                "en": "逻辑分析法（逻辑分析，Logical Analysis）"
              },
              "start": 10,
              "end": 15,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.7,
              "entity_id": null,
              "entity_type_name": "科研方法"
            },
            {
              "text": "大数据技术",
              "type": "METHOD",
              "confidence": 0.9,
              "standard_names": {
                "zh": "大数据技术",
                "en": "Big Data Technolo
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 17.3 单文件

**端点**：`POST /api/v1/ner/research/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `academic_abstract_or_technical_report_text` | file | 必填 | 中英文学术论文或技术报告文本文件（上传 PDF/DOCX/TXT） |
| `multi_domain_scientific_corpus` | file (.json) | 选填 | 可选上传资源：多领域科研语料（.json） |
| `manually_labeled_data` | file (.json) | 选填 | 可选上传资源：科研实体标准词表（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/research/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("academic_abstract_or_technical_report_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目"
    },
    "entities": [
      {
        "text": "地震动记录自适应选取",
        "type": "TOPIC",
        "confidence": 0.85,
        "standard_names": {
          "zh": "地震动记录自适应选取",
          "en": "adaptive selection of ground motion records"
        },
        "start": 44,
        "end": 54,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.85,
        "entity_id": null,
        "entity_type_name": "研究问题"
      },
      {
        "text": "PEER数据库",
        "type": "DATASET",
        "confidence": 0.95,
        "standard_names": {
          "zh": "PEER强震地面运动数据库",
          "en": "PEER Ground Motion Database (Pacific Earthquake Engineering Research Center)"
        },
        "start": 4,
        "end": 11,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.9,
        "entity_id": null,
        "entity_type_name": "数据资料"
      },
      {
        "text": "主成分分析",
        "type": "METHOD",
        "confidence": 0.95,
        "standard_names": {
          "zh": "主成分分析",
          "en": "Principal Component Analysis"
        },
        "start": 30,
        "end": 35,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.98,
        "entity_id": null,
        "entity_type_name": "科研方法"
      },
      {
        "text": "模糊聚类",
        "type": "METHOD",
        "confidence": 0.95,
        "standard_names": {
          "zh": "模糊聚类",
          "en": "Fuzzy Clustering"
        },
        "start": 25,
        "end": 29,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "entity_id": null,
        "entity_type_name": "科研方法"
      },
      {
        "text": "场地类别",
        "type": "TOPIC",
        "confidence": 0.8,
        "standard_names": {
          "zh": "场地类别",
          "en": "site class"
        },
        "start": 60,
        "end": 64,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.95,
        "entity_id": null,
        "entity_type_name": "研究问题"
      },
      {
        "text": "频谱差异",
        "type": "TOPIC",
        "confidence": 0.8,
        "standard_names": {
          "zh": "频谱差异",
          "en": "spectral difference"
        },
        "start": 65,
        "end": 69,
        "context": "研究使用PEER数据库中的水平双向地震动记录，采用模糊聚类和主成分分析开展特征处理，实现地震动记录自适应选取，并评估不同场地类别的频谱差异",
        "mapping_status": "已映射",
        "mapping_confidence": 0.85,
        "entity_id": null,
        "entity_type_name": "研究问题"
      }
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 17.4 批量文件

**端点**：`POST /api/v1/ner/research/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `academic_abstract_or_technical_report_text` | file[] | 必填 | 中英文学术论文或技术报告文本文件（上传 PDF/DOCX/TXT） |
| `multi_domain_scientific_corpus` | file (.json) | 选填 | 可选上传资源：多领域科研语料（.json） |
| `manually_labeled_data` | file (.json) | 选填 | 可选上传资源：科研实体标准词表（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/research/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("academic_abstract_or_technical_report_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_cd7da2d812c84da7be410b4532b5378e",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_9ceaf95b0d1748a9a00bea0ce6043682",
        "result": {
          "document_title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究",
          "document": {
            "title": "大数据赋能高校体育场馆智慧化建设的现实困境与路径研究"
          },
          "entities": [
            {
              "text": "高校体育场馆可持续发展",
              "type": "TOPIC",
              "confidence": 0.85,
              "standard_names": {
                "zh": "高校体育场馆可持续发展",
                "en": "Sustainable Development of University Sports Venues"
              },
              "start": 52,
              "end": 63,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.85,
              "entity_id": null,
              "entity_type_name": "研究问题"
            },
            {
              "text": "高校体育场馆智慧治理",
              "type": "TOPIC",
              "confidence": 0.9,
              "standard_names": {
                "zh": "高校体育场馆智慧治理",
                "en": "Smart Governance of University Sports Venues"
              },
              "start": 33,
              "end": 43,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.85,
              "entity_id": null,
              "entity_type_name": "研究问题"
            },
            {
              "text": "文献资料法",
              "type": "METHOD",
              "confidence": 0.85,
              "standard_names": {
                "zh": "文献资料法",
                "en": "Literature Review Method"
              },
              "start": 4,
              "end": 9,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.9,
              "entity_id": null,
              "entity_type_name": "科研方法"
            },
            {
              "text": "逻辑分析法",
              "type": "METHOD",
              "confidence": 0.85,
              "standard_names": {
                "zh": "逻辑分析法",
                "en": "逻辑分析法（逻辑分析，Logical Analysis）"
              },
              "start": 10,
              "end": 15,
              "context": "研究采用文献资料法和逻辑分析法，基于场馆运行数据分析大数据技术支持高校体育场馆智慧治理的作用机制，并讨论高校体育场馆可持续发展问题",
              "mapping_status": "已映射",
              "mapping_confidence": 0.7,
              "entity_id": null,
              "entity_type_name": "科研方法"
            },
            {
              "text": "大数据技术",
              "type": "METHOD",
              "confidence": 0
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 18. 专业领域科研实体识别

> toolId：`domain-ner` · 面向医学、化工、物理等领域，识别疾病、药物、化合物、理论、现象与规律等专业实体。

### 18.1 单文本

**端点**：`POST /api/v1/ner/domain/text`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `domain_scientific_document_text` | string | 必填 | 专业科研文献文本 |
| `ontology_classification_system` | file (.json) | 选填 | 可选上传资源：专业领域本体（.json） |
| `domain_labeled_training_data` | file (.json) | 选填 | 可选上传资源：领域标注训练数据（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/domain/text"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": "科技文献题目",
  "domain_scientific_document_text": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗。"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目"
    },
    "entities": [
      {
        "text": "经皮冠状动脉介入治疗",
        "type": "TREATMENT",
        "domain": "医学",
        "confidence": 0.96,
        "standard_names": null,
        "start": 70,
        "end": 80,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "治疗方法"
      },
      {
        "text": "糖化血红蛋白",
        "type": "TEST",
        "domain": "医学",
        "confidence": 0.95,
        "standard_names": null,
        "start": 33,
        "end": 39,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率。",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "TEST"
      },
      {
        "text": "2型糖尿病",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.98,
        "standard_names": null,
        "start": 8,
        "end": 13,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "代谢综合征",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.96,
        "standard_names": null,
        "start": 45,
        "end": 50,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "糖尿病肾病",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.97,
        "standard_names": null,
        "start": 51,
        "end": 56,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "二甲双胍",
        "type": "DRUG",
        "domain": "医学",
        "confidence": 0.98,
        "standard_names": null,
        "start": 20,
        "end": 24,
        "normalized_name": "二甲双胍",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "canonical_en": "Metformin",
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "药物"
      },
      {
        "text": "胰岛素",
        "type": "DRUG",
        "domain": "医学",
        "confidence": 0.97,
        "standard_names": null,
        "start": 26,
        "end": 29,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "药物"
      }
    ],
    "entity_results": [
      {
        "text": "经皮冠状动脉介入治疗",
        "type": "TREATMENT",
        "domain": "医学",
        "confidence": 0.96,
        "standard_names": null,
        "start": 70,
        "end": 80,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "治疗方法"
      },
      {
        "text": "糖化血红蛋白",
        "type": "TEST",
        "domain": "医学",
        "confidence": 0.95,
        "standard_names": null,
        "start": 33,
        "end": 39,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率。",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "TEST"
      },
      {
        "text": "2型糖尿病",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.98,
        "standard_names": null,
        "start": 8,
        "end": 13,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "代谢综合征",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.96,
        "standard_names": null,
        "start": 45,
        "end": 50,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "糖尿病肾病",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.97,
        "standard_names": null,
        "start": 51,
        "end": 56,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "二甲双胍",
        "type": "DRUG",
        "domain": "医学",
        "confi
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 18.2 批量文本

**端点**：`POST /api/v1/ner/domain/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_title` | string[] | 必填 | 文献题目,必填(文本输入时);用于响应结果标识与可视化弹窗的文献显示,文件输入时由文件名兜底 |
| `domain_scientific_document_text` | object[] | 必填 | 专业科研文献文本 |
| `domain_scientific_document_text[].id` | string | 选填 | 批量文本条目编号 |
| `domain_scientific_document_text[].title` | string | 选填 | 文献题名 |
| `domain_scientific_document_text[].text` | string | 必填 | 用户输入的文本内容 |
| `ontology_classification_system` | file (.json) | 选填 | 可选上传资源：专业领域本体（.json） |
| `domain_labeled_training_data` | file (.json) | 选填 | 可选上传资源：领域标注训练数据（.json） |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/domain/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_title": [
    "二甲双胍联合胰岛素治疗2型糖尿病的疗效观察",
    "介孔二氧化硅负载石墨烯复合材料的制备与性能",
    "石墨烯中的量子霍尔效应与超导现象研究"
  ],
  "domain_scientific_document_text": [
    {
      "id": "DEMO_1",
      "title": "二甲双胍联合胰岛素治疗2型糖尿病的疗效观察",
      "text": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗。"
    },
    {
      "id": "DEMO_2",
      "title": "介孔二氧化硅负载石墨烯复合材料的制备与性能",
      "text": "以TiO2为光催化剂，通过开环聚合反应合成聚乳酸(PLA)与聚乙二醇-400的嵌段共聚物，制备介孔二氧化硅负载的石墨烯复合材料，并在N-甲基吡咯烷酮溶剂中考察自由基聚合反应速率与CO2吸附性能。"
    },
    {
      "id": "DEMO_3",
      "title": "石墨烯中的量子霍尔效应与超导现象研究",
      "text": "本文基于量子力学与密度泛函理论研究石墨烯中的量子霍尔效应与量子隧穿现象，实验观测到超导现象，验证了能量守恒定律与热力学第二定律，并讨论量子纠缠在波粒二象性实验中的表现。"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_612472bdebc84889b4ca35508e57f3f3",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_30e008622ff449ad9ea4de3ab1cbe6c6",
        "result": {
          "document_title": "二甲双胍联合胰岛素治疗2型糖尿病的疗效观察",
          "document": {
            "title": "二甲双胍联合胰岛素治疗2型糖尿病的疗效观察"
          },
          "entities": [
            {
              "text": "经皮冠状动脉介入治疗",
              "type": "TREATMENT",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 70,
              "end": 80,
              "context": "部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "治疗方法"
            },
            {
              "text": "2型糖尿病",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 8,
              "end": 13,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "代谢综合征",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.9,
              "standard_names": null,
              "start": 45,
              "end": 50,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "糖尿病肾病",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.9,
              "standard_names": null,
              "start": 51,
              "end": 56,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "二甲双胍",
              "type": "DRUG",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 20,
              "end": 24,
              "normalized_name": "二甲双胍",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "canonical_en": "Metformin",
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "药物"
            },
            {
              "text": "胰岛素",
              "type": "DRUG",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 26,
              "end": 29,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "药物"
            }
          ],
          "entity_results": [
            {
              "text": "经皮冠状动脉介入治疗",
              "type": "TREATMENT",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 70,
              "end": 80,
              "context": "部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "治疗方法"
            },
            {
              "text": "2型糖尿病",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 8,
              "end": 13,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "代谢综合征",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.9,
              "standard_names": null,
              "start": 45,
              "end": 50,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "糖尿病肾病",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.9,
              "standard_names": null,
              "start": 51,
              "end": 56,
              "conte
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 18.3 单文件

**端点**：`POST /api/v1/ner/domain/file`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `domain_scientific_document_text` | file | 必填 | 专业科研文献文件（上传 PDF/DOCX/TXT） |
| `ontology_classification_system` | file (.json) | 选填 | 可选上传资源：专业领域本体（.json） |
| `domain_labeled_training_data` | file (.json) | 选填 | 可选上传资源：领域标注训练数据（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/domain/file"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("domain_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "document_title": "科技文献题目",
    "document": {
      "title": "科技文献题目"
    },
    "entities": [
      {
        "text": "经皮冠状动脉介入治疗",
        "type": "TREATMENT",
        "domain": "医学",
        "confidence": 0.96,
        "standard_names": null,
        "start": 70,
        "end": 80,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "治疗方法"
      },
      {
        "text": "糖化血红蛋白",
        "type": "TEST",
        "domain": "医学",
        "confidence": 0.95,
        "standard_names": null,
        "start": 33,
        "end": 39,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率。",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "TEST"
      },
      {
        "text": "2型糖尿病",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.98,
        "standard_names": null,
        "start": 8,
        "end": 13,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "代谢综合征",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.96,
        "standard_names": null,
        "start": 45,
        "end": 50,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "糖尿病肾病",
        "type": "DISEASE",
        "domain": "医学",
        "confidence": 0.97,
        "standard_names": null,
        "start": 51,
        "end": 56,
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "standard_kb_id": "未命中",
        "entity_id": null,
        "entity_type_name": "疾病"
      },
      {
        "text": "二甲双胍",
        "type": "DRUG",
        "domain": "医学",
        "confidence": 0.98,
        "standard_names": null,
        "start": 20,
        "end": 24,
        "normalized_name": "二甲双胍",
        "mapping_status": "未命中",
        "mapping_confidence": 0,
        "mapping_source": "",
        "canonical_en": "Metformin",
        "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
        "standard_kb_id": "未命中",

…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 18.4 批量文件

**端点**：`POST /api/v1/ner/domain/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `domain_scientific_document_text` | file[] | 必填 | 专业科研文献文件（上传 PDF/DOCX/TXT） |
| `ontology_classification_system` | file (.json) | 选填 | 可选上传资源：专业领域本体（.json） |
| `domain_labeled_training_data` | file (.json) | 选填 | 可选上传资源：领域标注训练数据（.json） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/ner/domain/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("domain_scientific_document_text", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "batch_id": "tsk_612472bdebc84889b4ca35508e57f3f3",
    "input_type": "texts",
    "total": 3,
    "success_count": 3,
    "failed_count": 0,
    "error_summary": null,
    "results": [
      {
        "index": 0,
        "file_name": null,
        "status": "succeeded",
        "code": 0,
        "record_id": "rec_30e008622ff449ad9ea4de3ab1cbe6c6",
        "result": {
          "document_title": "二甲双胍联合胰岛素治疗2型糖尿病的疗效观察",
          "document": {
            "title": "二甲双胍联合胰岛素治疗2型糖尿病的疗效观察"
          },
          "entities": [
            {
              "text": "经皮冠状动脉介入治疗",
              "type": "TREATMENT",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 70,
              "end": 80,
              "context": "部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "治疗方法"
            },
            {
              "text": "2型糖尿病",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
              "start": 8,
              "end": 13,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "代谢综合征",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.9,
              "standard_names": null,
              "start": 45,
              "end": 50,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率，部分患者联合经皮冠状动脉介入治疗",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "糖尿病肾病",
              "type": "DISEASE",
              "domain": "医学",
              "confidence": 0.9,
              "standard_names": null,
              "start": 51,
              "end": 56,
              "context": "研究纳入120例2型糖尿病患者，随机分为二甲双胍组和胰岛素组，观察糖化血红蛋白变化，并评估代谢综合征、糖尿病肾病等并发症发生率",
              "mapping_status": "未命中",
              "mapping_confidence": 0,
              "mapping_source": "",
              "standard_kb_id": "未命中",
              "entity_id": null,
              "entity_type_name": "疾病"
            },
            {
              "text": "二甲双胍",
              "type": "DRUG",
              "domain": "医学",
              "confidence": 0.95,
              "standard_names": null,
      
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 19. 实体关系识别

> toolId：`relation-extract` · 在实体识别结果基础上，抽取实体对之间的语义关系，并输出可用于知识图谱的关系三元组。

### 19.1 上游 NER 记录

**端点**：`POST /api/v1/relation/from-ner-record`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `upstream_ner_record_id` | string | 必填 | 上游实体记录编号。数据库中已完成的命名实体识别结果记录(rec_ 前缀),后端据此读取原始句子和实体列表,在其上抽取实体间关系三元组 |
| `dependency_parse` | object[] | 选填 | 依存句法分析结果。选择上游实体记录后系统自动生成并展示;包含句子编号、中心词、依存关系和依存词,用于支撑关系抽取的句法分析 |
| `dependency_paths` | object[] | 选填 | 实体关系三元组对应的依存句法路径,由系统自动生成 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/relation/from-ner-record"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "upstream_ner_record_id": "rec_76104495e9054043ae9d098b86de38fc",
  "dependency_parse": [],
  "dependency_paths": []
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "relations": [
      {
        "head": "刘亭亭",
        "relation": "使用",
        "tail": "美国太平洋地震工程研究中心",
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究",
        "confidence": 0.9,
        "triple_id": "TRIPLE_001",
        "trigger": "使用",
        "dependency_path": "刘亭亭 ←[主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心",
        "subject": "刘亭亭",
        "object": "美国太平洋地震工程研究中心"
      },
      {
        "head": "吕大刚",
        "relation": "使用",
        "tail": "美国太平洋地震工程研究中心",
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究",
        "confidence": 0.9,
        "triple_id": "TRIPLE_002",
        "trigger": "使用",
        "dependency_path": "吕大刚 ←[并列主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心",
        "subject": "吕大刚",
        "object": "美国太平洋地震工程研究中心"
      },
      {
        "head": "李鸿晶",
        "relation": "使用",
        "tail": "美国太平洋地震工程研究中心",
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究",
        "confidence": 0.9,
        "triple_id": "TRIPLE_003",
        "trigger": "使用",
        "dependency_path": "李鸿晶 ←[并列主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心",
        "subject": "李鸿晶",
        "object": "美国太平洋地震工程研究中心"
      },
      {
        "head": "刘亭亭",
        "relation": "开展研究于",
        "tail": "南京",
        "context": "并在南京完成了实验分析",
        "confidence": 0.85,
        "triple_id": "TRIPLE_004",
        "trigger": "完成实验分析于",
        "dependency_path": "刘亭亭 ←[主语]— 完成实验分析 —[状语(地点)]→ 南京",
        "subject": "刘亭亭",
        "object": "南京"
      },
      {
        "head": "吕大刚",
        "relation": "开展研究于",
        "tail": "南京",
        "context": "并在南京完成了实验分析",
        "confidence": 0.85,
        "triple_id": "TRIPLE_005",
        "trigger": "完成实验分析于",
        "dependency_path": "吕大刚 ←[并列主语]— 完成实验分析 —[状语(地点)]→ 南京",
        "subject": "吕大刚",
        "object": "南京"
      },
      {
        "head": "李鸿晶",
        "relation": "开展研究于",
        "tail": "南京",
        "confidence": 0.85,
        "triple_id": "TRIPLE_006",
        "trigger": "完成实验分析于",
        "context": "并在南京完成了实验分析",
        "dependency_path": "李鸿晶 ←[并列主语]— 完成实验分析 —[状语(地点)]→ 南京",
        "subject": "李鸿晶",
        "object": "南京"
      }
    ],
    "dependency_parse": [
      {
        "sentence_id": "SENT-001",
        "head": "使用",
        "relation": "主语",
        "dependent": "刘亭亭"
      },
      {
        "sentence_id": "SENT-001",
        "head": "刘亭亭",
        "relation": "并列",
        "dependent": "吕大刚"
      },
      {
        "sentence_id": "SENT-001",
        "head": "刘亭亭",
        "relation": "并列",
        "dependent": "李鸿晶"
      },
      {
        "sentence_id": "SENT-001",
        "head": "使用",
        "relation": "宾语",
        "dependent": "美国太平洋地震工程研究中心"
      },
      {
        "sentence_id": "SENT-001",
        "head": "开展",
        "relation": "谓语",
        "dependent": "研究"
      },
      {
        "sentence_id": "SENT-002",
        "head": "完成",
        "relation": "状语(地点)",
        "dependent": "南京"
      },
      {
        "sentence_id": "SENT-002",
        "head": "完成",
        "relation": "谓语",
        "dependent": "实验分析"
      },
      {
        "sentence_id": "SENT-002",
        "head": "完成",
        "relation": "主语",
        "dependent": "刘亭亭"
      }
    ],
    "dependency_paths": [
      {
        "triple_id": "TRIPLE_001",
        "path": "刘亭亭 ←[主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心"
      },
      {
        "triple_id": "TRIPLE_002",
        "path": "吕大刚 ←[并列主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心"
      },
      {
        "triple_id": "TRIPLE_003",
        "path": "李鸿晶 ←[并列主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心"
      },
      {
        "triple_id": "TRIPLE_004",
        "path": "刘亭亭 ←[主语]— 完成实验分析 —[状语(地点)]→ 南京"
      },
      {
        "triple_id": "TRIPLE_005",
        "path": "吕大刚 ←[并列主语]— 完成实验分析 —[状语(地点)]→ 南京"
      },
      {
        "triple_id": "TRIPLE_006",
        "path": "李鸿晶 ←[并列主语]— 完成实验分析 —[状语(地点)]→ 南京"
      }
    ],
    "triples": [
      {
        "head": "刘亭亭",
        "relation": "使用",
        "tail": "美国太平洋地震工程研究中心",
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究",
        "confidence": 0.9,
        "triple_id": "TRIPLE_001",
        "trigger": "使用",
        "dependency_path": "刘亭亭 ←[主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心",
        "subject": "刘亭亭",
        "object": "美国太平洋地震工程研究中心"
      },
      {
        "head": "吕大刚",
        "relation": "使用",
        "tail": "美国太平洋地震工程研究中心",
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究",
        "confidence": 0.9,
        "triple_id": "TRIPLE_002",
        "trigger": "使用",
        "dependency_path": "吕大刚 ←[并列主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心",
        "subject": "吕大刚",
        "object": "美国太平洋地震工程研究中心"
      },
      {
        "head": "李鸿晶",
        "relation": "使用",
        "tail": "美国太平洋地震工程研究中心",
        "context": "刘亭亭、吕大刚和李鸿晶使用美国太平洋地震工程研究中心的 PEER 数据库开展地震动记录研究",
        "confidence": 0.9,
        "triple_id": "TRIPLE_003",
        "trigger": "使用",
        "dependency_path": "李鸿晶 ←[并列主语]— 使用 —[宾语]→ 美国太平洋地震工程研究中心",
        "subject": "李鸿晶",
        "object": "美国太平洋地震工程研究中心"
      },
      {
        "head": "刘亭亭",
        "relation": "开展研究于",
        "tail": "南京",
        "context": "并在南京完成了实验分析",
        "confidence": 0.85,
        "triple_id": "TRIPLE_004",
        "trigger": "完成实验分析于",
        "dependency_path": "刘亭亭 ←[主语]— 完成实验分析 —[状语(地点)]→ 南京",
        "subject": "刘亭亭",
        "object": "南京"
      },
      {
        "head": "吕大刚",
        "relation": "开展研究于",
        "tail": "南京",
        "context": "并在南京完成了实验分析",
        "confidence": 0.85,
        "triple_id": "TRIPLE_005",
        "trigger": "完成实验分析于",
        "dependency_path": "吕大刚 ←[并列主语]— 完成实验分析 —[状语(地点)]→ 南京",
        "subject": "吕大刚",
        "object": "南京"
      },
      {
        "head": "李鸿晶",
        "relation": "开展研究于",
        "tail": "南京",
        "confidence": 0.85,
        "triple_id": "TRIPLE_006",
        "trigger": "完成实验分析于",
        "context": "并在南京完成了实验分析",
        "dependency_path": "李鸿晶 ←[并列主语]— 
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 20. 深度聚类工具

> toolId：`deep-cluster` · 对用户上传的多篇科技文献文本进行标准化处理、句子级语义编码和相似度聚类，输出聚类结果类簇、类簇特征统计和主题趋势分析结果。

### 20.1 批量文本

**端点**：`POST /api/v1/cluster/deep/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `scientific_document_texts` | object[] | 必填 | 多篇科技文献文本,至少 4 篇(批量文本模式专用参数) |
| `scientific_document_texts[].document_id` | string | 必填 | 文献编号，用于关联文本与元数据 |
| `scientific_document_texts[].text` | string | 必填 | 用户输入的文本内容 |
| `document_metadata` | object[] | 必填 | 文献元数据(文献编号+发表时间),用于趋势分析与文献集沉淀。批量文本模式必填;批量文件模式由文件解析自动补充 |
| `document_metadata[].document_id` | string | 必填 | 文献编号，用于关联文本与元数据 |
| `document_metadata[].title` | string | 必填 | 文献题名 |
| `document_metadata[].authors` | string[] | 选填 | 作者列表 |
| `document_metadata[].source` | string | 选填 | 资源来源或文献来源 |
| `document_metadata[].keywords` | string[] | 选填 | 文献关键词 |
| `document_metadata[].publication_date` | string | 选填 | 发表时间 |
| `cluster_dimension` | string | 必填 | 聚类维度。枚举:"technology"(技术路线,默认)、"application"(应用场景);决定句子特征抽取视角与聚类语义 |
| `clustering_algorithm_type` | string | 选填 | 聚类算法类型。枚举:"auto"(默认,语步对齐语义分组)、"kmeans"、"spectral"(谱聚类)、"agglomerative"(凝聚聚类)、"hierarchical"(层次聚类,与 agglomerative 同算法)、"hdbscan";非 auto 时按轴语步句向量执行所选向量聚类,聚类质量低于默认语义分组 |
| `cluster_count` | integer | 选填 | 类簇数量(>=1,且需小于输入文献数量)。不指定时算法自动确定;auto(语义分组)下为软约束(允许±1浮动),指定向量算法下为精确簇数(hdbscan 为就近搜索) |
| `output_format` | string | 选填 | 输出格式(默认 JSON) |
| `training_samples` | file (.json) | 选填 | 可选上传资源：训练样本锚点（.json：编号+文本+题名） |
| `manually_labeled_category_data` | file (.json) | 选填 | 可选上传资源：人工标注类目标签锚点（.json：编号+人工标注类目标签） |

**调用示例**：

```python
import json
import requests

# 语言检测、章节定位、阈值、模型策略和返回控制由服务内部自适应完成
url = "http://192.168.202.109:31877/dma/sem/api/v1/cluster/deep/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "scientific_document_texts": [
    {
      "document_id": "DOC-EN-018",
      "text": "The study compares reinforcement-learning vision-language models with their base models, identifies diversity collapse in GRPO, and proposes Multi-Group Policy Optimization to encourage divergent reasoning across multiple solutions."
    },
    {
      "document_id": "DOC-EN-024",
      "text": "The work learns timestep-specific block masks for diffusion models, reuses cached features, and applies timestep-aware loss scaling and mask rectification to reduce inference cost while retaining generation quality."
    },
    {
      "document_id": "DOC-EN-028",
      "text": "TRIAGE treats video reasoning as hierarchical resource allocation. It first selects keyframes and then allocates core and context tokens with relevance and diversity constraints to reduce memory and computation."
    },
    {
      "document_id": "DOC-EN-026",
      "text": "TimeReasoner reformulates time-series forecasting as an inference-time conditional reasoning process with hybrid instructions and rollout-based multi-step reasoning."
    },
    {
      "document_id": "DOC-EN-030",
      "text": "Foreground views guide adaptive visual pre-training so representations focus on semantically relevant object regions."
    }
  ],
  "document_metadata": [
    {
      "document_id": "DOC-EN-018",
      "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models",
      "authors": [],
      "source": "",
      "keywords": [],
      "publication_date": "2026-04-01"
    },
    {
      "document_id": "DOC-EN-024",
      "title": "Timestep-Aware Block Masking for Efficient Diffusion Model Inference",
      "authors": [],
      "source": "",
      "keywords": [],
      "publication_date": "2026-03-20"
    },
    {
      "document_id": "DOC-EN-028",
      "title": "TRIAGE: Hierarchical Visual Budgeting for Efficient Video Reasoning",
      "authors": [],
      "source": "",
      "keywords": [],
      "publication_date": "2026-01-30"
    },
    {
      "document_id": "DOC-EN-026",
      "title": "Can Slow-Thinking LLMs Reason Over Time?",
      "authors": [],
      "source": "",
      "keywords": []
    },
    {
      "document_id": "DOC-EN-030",
      "title": "FVG-PT: Adaptive Foreground View-Guided Pre-Training",
      "authors": [],
      "source": "",
      "keywords": []
    }
  ],
  "cluster_dimension": "technology",
  "clustering_algorithm_type": "auto",
  "cluster_count": null,
  "output_format": "JSON"
}''')

response = requests.post(url, headers=headers, json=payload, timeout=180)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "input_summary": {
      "document_count": 5,
      "parsed_sentence_count": 12
    },
    "cluster_dimension_name": "技术路线聚类",
    "clustering_quality": {
      "cluster_count": 5,
      "intra_cluster_similarity": null,
      "algorithm_requested": "auto",
      "algorithm_used": "task_anchored_grouping_v1"
    },
    "clusters": [
      {
        "cluster_id": "C01",
        "topic_id": "C01",
        "topic_name": "多组策略优化RL",
        "size": 1,
        "doc_indices": [
          0
        ],
        "representative_terms": [
          "多解发散推理优化",
          "多组策略优化RL"
        ],
        "members": [
          {
            "document_id": "DOC-EN-018",
            "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.526,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-018",
            "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models"
          }
        ]
      },
      {
        "cluster_id": "C02",
        "topic_id": "C02",
        "topic_name": "缓存复用的块掩码压缩",
        "size": 1,
        "doc_indices": [
          1
        ],
        "representative_terms": [
          "扩散模型推理加速",
          "缓存复用的块掩码压缩"
        ],
        "members": [
          {
            "document_id": "DOC-EN-024",
            "title": "Timestep-Aware Block Masking for Efficient Diffusion Model Inference"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.526,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-024",
            "title": "Timestep-Aware Block Masking for Efficient Diffusion Model Inference"
          }
        ]
      },
      {
        "cluster_id": "C03",
        "topic_id": "C03",
        "topic_name": "分层视觉令牌预算分配",
        "size": 1,
        "doc_indices": [
          2
        ],
        "representative_terms": [
          "长视频高效推理",
          "分层视觉令牌预算分配"
        ],
        "members": [
          {
            "document_id": "DOC-EN-028",
            "title": "TRIAGE: Hierarchical Visual Budgeting for Efficient Video Reasoning"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.482,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-028",
            "title": "TRIAGE: Hierarchical Visual Budgeting for Efficient Video Reasoning"
          }
        ]
      },
      {
        "cluster_id": "C04",
        "topic_id": "C04",
        "topic_name": "时间序列预测",
        "size": 1,
        "doc_indices": [
          3
        ],
        "representative_terms": [
          "时间序列预测",
          "LLM推理时多步推理"
        ],
        "members": [
          {
            "document_id": "DOC-EN-026",
            "title": "Can Slow-Thinking LLMs Reason Over Time?"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.472,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-026",
            "title": "Can Slow-Thinking LLMs Reason Over Time?"
          }
        ]
      },
      {
        "cluster_id": "C05",
        "topic_id": "C05",
        "topic_name": "前景引导的自监督预训练",
        "size": 1,
        "doc_indices": [
          4
        ],
        "representative_terms": [
          "视觉预训练",
          "前景引导的自监督预训练"
        ],
        "members": [
          {
            "document_id": "DOC-EN-030",
            "title": "FVG-PT: Adaptive Foreground View-Guided Pre-Training"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.501,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-030",
            "title": "FVG-PT: Adaptive Foreground View-Guided Pre-Training"
          }
        ]
      }
    ],
    "document_assignments": [
      {
        "document_id": "DOC-EN-018",
        "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models",
        "publication_date": "2026-04-01",
        "publication_year": 2026,
        "cluster_id": "C01",
        "similarity_to_centroid": 1,
        "key_evidence": "The study compares reinforcement-learning vision-language models with their base models"
      },
      {
        "document_id": "DOC-EN-024",
        "title": "Timestep-Aware Block Masking for Efficient Diffusion Model Inference",
        "publication_date": "2026-03-20",
        "publication_year": 2026,
        "cluster_id": "C02",
        "similarity_to_centroid": 1,
        "key_evidence": "The work learns timestep-specific block masks for diffusion models, reuses cached features, and applies timestep-aware loss scaling and mask rectification to reduce inference cost while retaining generation quality."
      },
      {
        "document_id": "DOC-EN-028",
        "title": "TRIAGE: Hierarchical Visual Budgeting for Efficient Video Reasoning",
        "publication_date": "2026-01-30",
        "publication_year": 2026,
        "cluster_id": "C03",
        "similarity_to_centroid": 1,
        "key_evidence": "TRIAGE treats video reasoning as hierarchical resource allocation. It first selects keyframes and then allocates core and context tokens with relevance and diversity co
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 20.2 批量文件

**端点**：`POST /api/v1/cluster/deep/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `scientific_document_texts` | file[] | 必填 | 多篇科技文献,至少 4 篇(批量文本模式专用参数)文件（上传 PDF/DOCX/TXT） |
| `document_metadata` | object[] | 必填 | 文献元数据(文献编号+发表时间),用于趋势分析与文献集沉淀。批量文本模式必填;批量文件模式由文件解析自动补充 |
| `document_metadata[].document_id` | string | 必填 | 文献编号，用于关联文本与元数据 |
| `document_metadata[].publication_date` | string | 选填 | 发表时间 |
| `document_metadata[].title` | string | 必填 | 文献题名 |
| `cluster_dimension` | string | 必填 | 聚类维度。枚举:"technology"(技术路线,默认)、"application"(应用场景);决定句子特征抽取视角与聚类语义 |
| `clustering_algorithm_type` | string | 选填 | 聚类算法类型。枚举:"auto"(默认,语步对齐语义分组)、"kmeans"、"spectral"(谱聚类)、"agglomerative"(凝聚聚类)、"hierarchical"(层次聚类,与 agglomerative 同算法)、"hdbscan";非 auto 时按轴语步句向量执行所选向量聚类,聚类质量低于默认语义分组 |
| `cluster_count` | integer | 选填 | 类簇数量(>=1,且需小于输入文献数量)。不指定时算法自动确定;auto(语义分组)下为软约束(允许±1浮动),指定向量算法下为精确簇数(hdbscan 为就近搜索) |
| `output_format` | string | 选填 | 输出格式(默认 JSON) |
| `training_samples` | file (.json) | 选填 | 可选上传资源：训练样本锚点（.json：编号+文本+题名） |
| `manually_labeled_category_data` | file (.json) | 选填 | 可选上传资源：人工标注类目标签锚点（.json：编号+人工标注类目标签） |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/cluster/deep/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf","paper_02.docx","paper_03.pdf","paper_04.pdf"]
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("scientific_document_texts", (os.path.basename(path), stream, mime)))
    form_values = json.loads(r'''{
  "document_metadata": [
    {
      "document_id": "DOC001",
      "publication_date": "2025-03-18",
      "title": "工业表面缺陷检测研究"
    },
    {
      "document_id": "DOC002",
      "title": "复杂场景视觉识别方法"
    },
    {
      "document_id": "DOC003",
      "publication_date": "2024-11-02",
      "title": "多尺度特征融合的表面缺陷检测"
    },
    {
      "document_id": "DOC004",
      "title": "基于注意力机制的工业质检方法"
    }
  ],
  "cluster_dimension": "technology",
  "clustering_algorithm_type": "auto",
  "cluster_count": null,
  "output_format": "JSON"
}''')
    data = {
        key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value
        for key, value in form_values.items()
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "input_summary": {
      "document_count": 5,
      "parsed_sentence_count": 12
    },
    "cluster_dimension_name": "技术路线聚类",
    "clustering_quality": {
      "cluster_count": 5,
      "intra_cluster_similarity": null,
      "algorithm_requested": "auto",
      "algorithm_used": "task_anchored_grouping_v1"
    },
    "clusters": [
      {
        "cluster_id": "C01",
        "topic_id": "C01",
        "topic_name": "多组策略优化RL",
        "size": 1,
        "doc_indices": [
          0
        ],
        "representative_terms": [
          "多解发散推理优化",
          "多组策略优化RL"
        ],
        "members": [
          {
            "document_id": "DOC-EN-018",
            "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.526,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-018",
            "title": "All Roads Lead to Rome: Incentivizing Divergent Thinking in Vision-Language Models"
          }
        ]
      },
      {
        "cluster_id": "C02",
        "topic_id": "C02",
        "topic_name": "缓存复用的块掩码压缩",
        "size": 1,
        "doc_indices": [
          1
        ],
        "representative_terms": [
          "扩散模型推理加速",
          "缓存复用的块掩码压缩"
        ],
        "members": [
          {
            "document_id": "DOC-EN-024",
            "title": "Timestep-Aware Block Masking for Efficient Diffusion Model Inference"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.526,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-024",
            "title": "Timestep-Aware Block Masking for Efficient Diffusion Model Inference"
          }
        ]
      },
      {
        "cluster_id": "C03",
        "topic_id": "C03",
        "topic_name": "分层视觉令牌预算分配",
        "size": 1,
        "doc_indices": [
          2
        ],
        "representative_terms": [
          "长视频高效推理",
          "分层视觉令牌预算分配"
        ],
        "members": [
          {
            "document_id": "DOC-EN-028",
            "title": "TRIAGE: Hierarchical Visual Budgeting for Efficient Video Reasoning"
          }
        ],
        "feature_statistics": {
          "intra_cluster_similarity": null,
          "inter_cluster_separation": 0.482,
          "semantic_coherence": 1
        },
        "ratio": 0.2,
        "representative_documents": [
          {
            "document_id": "DOC-EN-028",
            "title": "TRIAGE: Hierarchical Visual Budgeting for Efficient Video Reasoning"
          }
        ]
      },
      {
        "cluster_id": "C04",
        
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 21. 聚类标签生成工具

> toolId：`cluster-label` · 接收深度聚类模型输出的类簇短语集合，为每个类簇生成具有概括性、代表性和区分度的简短标签。

### 21.1 批量文本

**端点**：`POST /api/v1/cluster-labels/generate`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `cluster_task_id` | string | 条件必填 | 已完成的深度聚类任务编号(tsk_ 前缀)。后端读取该任务的类簇短语集合生成标签;与 cluster_phrase_sets 二选一 |
| `cluster_phrase_sets` | object[] | 条件必填 | 直接提供深度聚类输出的类簇短语集合(API 调用路径;与 cluster_task_id 二选一) |
| `cluster_phrase_sets[].cluster_id` | string | 条件必填 | cluster_id 子字段 |
| `cluster_phrase_sets[].phrases` | string[] | 条件必填 | phrases 子字段 |
| `label_length_limit` | integer | 选填 | 标签长度限制(默认 12) |
| `language_type` | string | 选填 | 标签语言。枚举:"auto"(默认)、"zh"、"en" |
| `distinctiveness_threshold` | number | 选填 | 差异度阈值,范围 0-1,用户可选。不传该参数默认"自动";传数值时生效 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/cluster-labels/generate"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "cluster_task_id": null,
  "cluster_phrase_sets": [
    {
      "cluster_id": "TECH-01",
      "phrases": [
        "推理多样性",
        "多组策略优化",
        "慢思考",
        "多步推理"
      ]
    },
    {
      "cluster_id": "TECH-02",
      "phrases": [
        "时间步块掩码",
        "特征复用",
        "关键帧选择",
        "令牌预算"
      ]
    },
    {
      "cluster_id": "TECH-03",
      "phrases": [
        "前景引导",
        "自适应预训练",
        "视觉表征"
      ]
    }
  ],
  "label_length_limit": 12,
  "language_type": "zh",
  "distinctiveness_threshold": 0.75
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "labels": [
      {
        "cluster_id": "TECH-01",
        "label": "推理多样性与多组策略优化",
        "candidate_labels": [
          "推理多样性与多组策略优化",
          "推理多样性",
          "推理多样性优化",
          "推理多样性与慢思考",
          "推理多样性与多步推理"
        ],
        "evidence_terms": [
          "推理多样性",
          "多组策略优化"
        ],
        "language": "zh",
        "confidence": 0.892648,
        "distinctiveness": 0.889146,
        "coverage": 0.943369,
        "evidence_support": 0.86559,
        "generation_method": "semantic_phrase_pair",
        "phrase_count": 4,
        "optimization": {
          "cluster_id": "TECH-01",
          "before_label": "推理多样性",
          "after_label": "推理多样性与多组策略优化",
          "changed": true,
          "reason": "低置信度门控触发；在近似同分候选中选择由两条输入证据共同支持的标签。",
          "before_distinctiveness": 0.893273,
          "after_distinctiveness": 0.889146,
          "threshold_passed": true
        },
        "soft_rule_fallback": {
          "triggered": true,
          "trigger_reasons": [
            "top1_single_evidence",
            "top1_near_tie"
          ],
          "rule_ids": [
            "SR_MULTI_EVIDENCE_NEAR_TIE"
          ],
          "before_label": "推理多样性",
          "after_label": "推理多样性与多组策略优化",
          "changed": true,
          "contribution": 0.075,
          "max_contribution": 0.08,
          "eligible_candidate_count": 6,
          "hard_mapping_used": false,
          "decision_reason": "低置信度门控触发；在近似同分候选中选择由两条输入证据共同支持的标签。"
        },
        "linked_document_ids": [],
        "alternatives": [
          "推理多样性",
          "推理多样性优化",
          "推理多样性与慢思考",
          "推理多样性与多步推理"
        ],
        "recommended_label": "推理多样性与多组策略优化",
        "status": "generated",
        "representativeness": 0.943369,
        "evidence": {
          "keywords": [
            "推理多样性",
            "多组策略优化"
          ],
          "named_entities": [],
          "center_sentence": ""
        },
        "difference_explanation": "推荐标签达到当前类簇间差异阈值。"
      },
      {
        "cluster_id": "TECH-02",
        "label": "时间步块掩码与特征复用",
        "candidate_labels": [
          "时间步块掩码与特征复用",
          "时间步块掩码",
          "时间步块掩码与关键帧选择",
          "时间步块掩码与令牌预算",
          "时间步块掩码关键帧提取"
        ],
        "evidence_terms": [
          "时间步块掩码",
          "特征复用"
        ],
        "language": "zh",
        "confidence": 0.891499,
        "distinctiveness": 0.875337,
        "coverage": 0.940684,
        "evidence_support": 0.841138,
        "generation_method": "semantic_phrase_pair",
        "phrase_count": 4,
        "optimization": {
          "cluster_id": "TECH-02",
          "before_label": "时间步块掩码与特征复用",
          "after_label": "时间步块掩码与特征复用",
          "changed": false,
          "reason": "语义最高分已由多条输入证据支持，软规则不覆盖主模型判断。",
          "before_distinctiveness": 0.875337,
          "after_distinctiveness": 0.875337,
          "threshold_passed": true
        },
        "soft_rule_fallback": {
          "triggered": false,
          "trigger_reasons": [],
          "rule_ids": [],
          "before_label": "时间步块掩码与特征复用",
          "after_label": "时间步块掩码与特征复用",
          "changed": false,
          "contribution": 0,
          "max_contribution": 0.08,
          "eligible_candidate_count": 0,
          "hard_mapping_used": false,
          "decision_reason": "语义最高分已由多条输入证据支持，软规则不覆盖主模型判断。"
        },
        "linked_document_ids": [],
        "alternatives": [
          "时间步块掩码",
          "时间步块掩码与关键帧选择",
          "时间步块掩码与令牌预算",
          "时间步块掩码关键帧提取"
        ],
        "recommended_label": "时间步块掩码与特征复用",
        "status": "generated",
        "representativeness": 0.940684,
        "evidence": {
          "keywords": [
            "时间步块掩码",
            "特征复用"
          ],
          "named_entities": [],
          "center_sentence": ""
        },
        "difference_explanation": "推荐标签达到当前类簇间差异阈值。"
      },
      {
        "cluster_id": "TECH-03",
        "label": "前景引导与自适应预训练",
        "candidate_labels": [
          "前景引导与自适应预训练",
          "前景引导的自适应预训练",
          "前景引导",
          "前景引导视觉表征预训练",
          "前景引导与视觉表征"
        ],
        "evidence_terms": [
          "前景引导",
          "自适应预训练"
        ],
        "language": "zh",
        "confidence": 0.898837,
        "distinctiveness": 0.892415,
        "coverage": 0.946428,
        "evidence_support": 0.860113,
        "generation_method": "semantic_phrase_pair",
        "phrase_count": 3,
        "optimization": {
          "cluster_id": "TECH-03",
          "before_label": "前景引导与自适应预训练",
          "after_label": "前景引导与自适应预训练",
          "changed": false,
          "reason": "语义最高分已由多条输入证据支持，软规则不覆盖主模型判断。",
          "before_distinctiveness": 0.892415,
          "after_distinctiveness": 0.892415,
          "threshold_passed": true
        },
        "soft_rule_fallback": {
          "triggered": false,
          "trigger_reasons": [],
          "rule_ids": [],
          "before_label": "前景引导与自适应预训练",
          "after_label": "前景引导与自适应预训练",
          "changed": false,
          "contribution": 0,
          "max_contribution": 0.08,
          "eligible_candidate_count": 0,
          "hard_mapping_used": false,
          "decision_reason": "语义最高分已由多条输入证据支持，软规则不覆盖主模型判断。"
        },
        "linked_document_ids": [],
        "alternatives": [
          "前景引导的自适应预训练",
          "前景引导",
          "前景引导视觉表征预训练",
          "前景引导与视觉表征"
        ],
        "recommended_label": "前景引导与自适应预训练",
        "status": "generated",
        "representativeness": 0.946428,
        "evidence": {
          "keywords": [
            "前景引导",
            "自适应预训练"
          ],
          "named_entities": [],
          "center_sentence": ""
        },
        "difference_explanation": "推荐标签达到当前类簇间差异阈值。"
      }
    ],
    "cluster_count": 3,
    "generated_label_count": 3,
    "parameters": {
      "label_length_limit": 12,
      "language_type": "zh",
      "distinctiveness_threshold": 0.75,
      "candidat
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 22. 结构化自动综述工具

> toolId：`structured-review` · 对科技文献检索结果集或指定文献集进行自动化综合分析，以“研究问题—研究方法—研究进展”三层树形结构揭示研究脉络与知识骨架，并支持溯源询证。

### 22.1 批量文本

**端点**：`POST /api/v1/review/structured/texts`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_set` | object[] | 必填 | 文献集,至少 3 篇。批量文本模式传文本数组;批量文件模式传文件;指定文献集模式传集合引用对象 |
| `document_set[].document_id` | string | 必填 | 文献编号，用于关联文本与元数据 |
| `document_set[].text` | string | 必填 | 用户输入的文本内容 |
| `topic_or_keywords` | string | 必填 | 研究主题或关键词。限定综述的研究范围 |
| `document_metadata` | object[] | 必填 | 文献元数据。批量文本模式需逐篇提供;文件/文献集模式自动解析 |
| `document_metadata[].document_id` | string | 必填 | 文献编号，用于关联文本与元数据 |
| `document_metadata[].title` | string | 必填 | 文献题名 |
| `document_metadata[].publication_date` | string | 选填 | 发表时间 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/review/structured/texts"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_set": [
    {
      "document_id": "DOC001",
      "text": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向。本文针对钙钛矿薄膜热降解问题，采用界面钝化策略，引入有机配体抑制离子迁移。实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%。"
    },
    {
      "document_id": "DOC002",
      "text": "钙钛矿电池的长期稳定性制约产业化发展。本文发展缺陷钝化技术，利用有机盐分子处理薄膜表面。实验表明开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑。"
    },
    {
      "document_id": "DOC003",
      "text": "钙钛矿组件的户外稳定性是产业化的关键挑战。本文研究封装材料对水氧阻隔的影响，提出复合封装方案。湿热老化1000小时后效率保持90%，展示了良好的商业应用前景。"
    }
  ],
  "topic_or_keywords": "钙钛矿太阳能电池稳定性研究",
  "document_metadata": [
    {
      "document_id": "DOC001",
      "title": "钙钛矿界面钝化策略",
      "publication_date": "2025-06-18"
    },
    {
      "document_id": "DOC002",
      "title": "钙钛矿缺陷钝化技术",
      "publication_date": "2025-03-20"
    },
    {
      "document_id": "DOC003",
      "title": "钙钛矿组件封装稳定性",
      "publication_date": "2024-11-02"
    }
  ]
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（2026-12-04 用上方同一载荷实测）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "topic": "钙钛矿太阳能电池稳定性研究",
    "document_count": 3,
    "tree": [
      {
        "question_id": "RQ-01",
        "research_question": "钙钛矿电池稳定性缺陷/界面钝化改善",
        "question_summary": "该方向聚焦钙钛矿太阳能电池的热降解与长期稳定性问题，采用界面钝化与有机配体或有机盐缺陷钝化策略抑制离子迁移、处理薄膜表面，以支撑产业化发展。",
        "document_count": 2,
        "document_ids": [
          "DOC001",
          "DOC002"
        ],
        "evidence_ids": [
          "EV-001-Q01",
          "EV-002-Q01"
        ],
        "methods": [
          {
            "method_id": "M-01",
            "method": "引入有机配体的界面钝化策略",
            "source_ids": [
              "DOC001"
            ],
            "evidence_ids": [
              "EV-001-M01"
            ],
            "progress": [
              {
                "progress_id": "M-01-P1",
                "summary": "在85℃老化条件下，采用该界面钝化策略的器件T80寿命提升至1200小时，效率保持率超过90%。",
                "conclusion": "有机配体界面钝化有效提升了钙钛矿太阳能电池的长期运行稳定性。",
                "source_ids": [
                  "DOC001"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-01-EV01",
                    "document_id": "DOC001",
                    "title": "钙钛矿界面钝化策略",
                    "source_section": "text",
                    "evidence_excerpt": "实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%",
                    "start": 61,
                    "end": 104
                  },
                  {
                    "evidence_id": "M-01-EV02",
                    "document_id": "DOC001",
                    "title": "钙钛矿界面钝化策略",
                    "source_section": "text",
                    "evidence_excerpt": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向",
                    "start": 0,
                    "end": 24
                  }
                ],
                "evidence_sentences": [
                  {
                    "document_id": "DOC001",
                    "result": "实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%"
                  },
                  {
                    "document_id": "DOC001",
                    "result": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向"
                  }
                ]
              }
            ]
          },
          {
            "method_id": "M-02",
            "method": "有机盐分子钝化钙钛矿薄膜表面缺陷",
            "source_ids": [
              "DOC002"
            ],
            "evidence_ids": [
              "EV-002-M01"
            ],
            "progress": [
              {
                "progress_id": "M-02-P1",
                "summary": "实验显示经有机盐分子钝化处理后，器件开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑。",
                "conclusion": "有机盐分子钝化钙钛矿薄膜表面缺陷可显著提升器件性能，具备产业化应用潜力。",
                "source_ids": [
                  "DOC002"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-02-EV01",
                    "document_id": "DOC002",
                    "title": "钙钛矿缺陷钝化技术",
                    "source_section": "text",
                    "evidence_excerpt": "实验表明开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑",
                    "start": 44,
                    "end": 86
                  }
                ],
                "evidence_sentences": [
                  {
                    "document_id": "DOC002",
                    "result": "实验表明开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑"
                  }
                ]
              }
            ]
          }
        ]
      },
      {
        "question_id": "RQ-02",
        "research_question": "钙钛矿组件封装材料与户外稳定性",
        "question_summary": "该方向研究封装材料对钙钛矿组件水氧阻隔性能及户外稳定性的影响，通过复合封装方案提升户外稳定性以应对产业化挑战。",
        "document_count": 1,
        "document_ids": [
          "DOC003"
        ],
        "evidence_ids": [
          "EV-003-Q01"
        ],
        "methods": [
          {
            "method_id": "M-03",
            "method": "复合封装方案结合湿热老化测试（1000小时）评估效率保持率",
            "source_ids": [
              "DOC003"
            ],
            "evidence_ids": [
              "EV-003-M01"
            ],
            "progress": [
              {
                "progress_id": "M-03-P1",
                "summary": "在湿热老化测试1000小时后，器件效率保持率达90%，显示出良好的商业应用前景。",
                "conclusion": "复合封装方案有效阻隔水氧，使器件在长期湿热老化下仍保持90%的效率，具备商业化潜力。",
                "source_ids": [
                  "DOC003"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-03-EV01",
                    "document_id": "DOC003",
                    "title": "钙钛矿组件封装稳定性",
                    "source_section": "text",
                    "evidence_excerpt": "湿热老化1000小时后效率保持90%，展示了良好的商业应用前景",
                    "start": 47,
                    "end": 79
                  },
                  {
                    "evidence_id": "M-03-EV02",
                    "document_id": "DOC003",
                    "title": "钙钛矿组件封装稳定性",
                    "source_section": "text",
                    "evidence_excerpt": "本文研究封装材料对水氧阻隔的影响，提出复合封装方案",
                    "start": 21,
                    "end": 47
                  }
                ],
                "evidence_sentences": [
                  {
                    "document_id": "DOC003",
                    "result": "湿热老化1000小时后效率保持90%，展示了良好的商业应用前景"
                  },
                  {
                    "document_id": "DOC003",
                    "result": "本文研究封装材料对水氧阻隔的影响，提出复合封装方案"
                  }
                ]
              }
            ]
          }
        ]
      }
    ],
    "cluster_induction_results": {
      "cluster_count": 2,
      "clusters": [
        {
          "cluster_id": "PC-001",
          "label": "钙钛矿电池稳定性缺陷/界面钝化改善",
          "summary": "该方向聚焦钙钛矿太阳能电池的热降解与长期稳定性问题，采用界面钝化与有机配体或有机盐缺陷钝化策略抑制离子迁移、处理薄膜表面，以支撑产业化发展。",
          "question_count": 2,
          "document_count": 2,
          "document_ids": [
            "DOC001",
            "DOC002"
          ],
          "research_questions": [
      
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 22.2 批量文件

**端点**：`POST /api/v1/review/structured/files`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_set` | file[] | 必填 | 文献集,至少 3 篇。批量模式传文本数组;批量文件模式传文件;指定文献集模式传集合引用对象文件（上传 PDF/DOCX/TXT） |
| `topic_or_keywords` | string | 必填 | 研究主题或关键词。限定综述的研究范围 |
| `document_metadata` | object[] | 条件必填 | 文献元数据。批量文本模式需逐篇提供;文件/文献集模式自动解析 |
| `document_metadata[].document_id` | string | 必填 | 文献编号，用于关联文本与元数据 |
| `document_metadata[].title` | string | 必填 | 文献题名 |
| `document_metadata[].publication_date` | string | 选填 | 发表时间 |

**调用示例**：

```python
import json
import mimetypes
import os
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/review/structured/files"
headers = {"Authorization": "Bearer YOUR_API_KEY"}
file_paths = ["paper_01.pdf", "paper_02.docx"]
metadata = json.loads(r'''[
  {
    "document_id": "DOC001",
    "title": "钙钛矿界面钝化策略",
    "publication_date": "2025-06-18"
  },
  {
    "document_id": "DOC002",
    "title": "钙钛矿缺陷钝化技术",
    "publication_date": "2025-03-20"
  },
  {
    "document_id": "DOC003",
    "title": "钙钛矿组件封装稳定性",
    "publication_date": "2024-11-02"
  }
]''')
streams = []
files = []
try:
    for path in file_paths:
        stream = open(path, "rb")
        streams.append(stream)
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        files.append(("document_set", (os.path.basename(path), stream, mime)))
    data = {
        "topic_or_keywords": "钙钛矿太阳能电池稳定性研究",
        "document_metadata": json.dumps(metadata, ensure_ascii=False)
    }
    response = requests.post(url, headers=headers, files=files, data=data, timeout=300)
    print(response.json())
finally:
    for stream in streams:
        stream.close()
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "topic": "钙钛矿太阳能电池稳定性研究",
    "document_count": 3,
    "tree": [
      {
        "question_id": "RQ-01",
        "research_question": "钙钛矿电池稳定性缺陷/界面钝化改善",
        "question_summary": "该方向聚焦钙钛矿太阳能电池的热降解与长期稳定性问题，采用界面钝化与有机配体或有机盐缺陷钝化策略抑制离子迁移、处理薄膜表面，以支撑产业化发展。",
        "document_count": 2,
        "document_ids": [
          "DOC001",
          "DOC002"
        ],
        "evidence_ids": [
          "EV-001-Q01",
          "EV-002-Q01"
        ],
        "methods": [
          {
            "method_id": "M-01",
            "method": "引入有机配体的界面钝化策略",
            "source_ids": [
              "DOC001"
            ],
            "evidence_ids": [
              "EV-001-M01"
            ],
            "progress": [
              {
                "progress_id": "M-01-P1",
                "summary": "在85℃老化条件下，采用该界面钝化策略的器件T80寿命提升至1200小时，效率保持率超过90%。",
                "conclusion": "有机配体界面钝化有效提升了钙钛矿太阳能电池的长期运行稳定性。",
                "source_ids": [
                  "DOC001"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-01-EV01",
                    "document_id": "DOC001",
                    "title": "钙钛矿界面钝化策略",
                    "source_section": "text",
                    "evidence_excerpt": "实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%",
                    "start": 61,
                    "end": 104
                  },
                  {
                    "evidence_id": "M-01-EV02",
                    "document_id": "DOC001",
                    "title": "钙钛矿界面钝化策略",
                    "source_section": "text",
                    "evidence_excerpt": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向",
                    "start": 0,
                    "end": 24
                  }
                ],
                "evidence_sentences": [
                  {
                    "document_id": "DOC001",
                    "result": "实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%"
                  },
                  {
                    "document_id": "DOC001",
                    "result": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向"
                  }
                ]
              }
            ]
          },
          {
            "method_id": "M-02",
            "method": "有机盐分子钝化钙钛矿薄膜表面缺陷",
            "source_ids": [
              "DOC002"
            ],
            "evidence_ids": [
              "EV-002-M01"
            ],
            "progress": [
              {
                "progress_id": "M-02-P1",
                "summary": "实验显示经有机盐分子钝化处理后，器件开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑。",
                "conclusion": "有机盐分子钝化钙钛矿薄膜表面缺陷可显著提升器件性能，具备产业化应用潜力。",
                "source_ids": [
                  "DOC002"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-02-EV01",
                    "document_id": "DOC002",
                    "title": "钙钛矿缺陷钝化技术",
                    "source_sectio
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

### 22.3 已有文献集合

**端点**：`POST /api/v1/review/structured/collections`

**请求参数**：

| 参数名 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `document_set` | object | 必填 | 文献集,至少 3 篇。批量文本模式传文本数组;批量文件模式传文件;指定文献集模式传集合引用对象 |
| `document_set.source` | string | 选填 | 资源来源或文献来源 |
| `document_set.collection_id` | string | 必填 | 数据库中的指定文献集编号 |
| `topic_or_keywords` | string | 必填 | 研究主题或关键词。限定综述的研究范围 |
| `document_metadata` | object[] | 条件必填 | 文献元数据。批量文本模式需逐篇提供;文件/文献集模式自动解析 |
| `document_metadata.source` | string | 选填 | 资源来源或文献来源 |
| `document_metadata.collection_id` | string | 条件必填 | 数据库中的指定文献集编号 |

**调用示例**：

```python
import json
import requests

url = "http://192.168.202.109:31877/dma/sem/api/v1/review/structured/collections"
headers = {
    "Content-Type": "application/json",
    "Authorization": "Bearer YOUR_API_KEY"
}
payload = json.loads(r'''{
  "document_set": {
    "source": "database",
    "collection_id": "COLL-202608-VLM-01"
  },
  "topic_or_keywords": "钙钛矿太阳能电池稳定性研究",
  "document_metadata": {
    "source": "collection",
    "collection_id": "COLL-202608-VLM-01"
  }
}''')

response = requests.post(url, headers=headers, json=payload, timeout=300)
print(response.json())
```

**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "topic": "钙钛矿太阳能电池稳定性研究",
    "document_count": 3,
    "tree": [
      {
        "question_id": "RQ-01",
        "research_question": "钙钛矿电池稳定性缺陷/界面钝化改善",
        "question_summary": "该方向聚焦钙钛矿太阳能电池的热降解与长期稳定性问题，采用界面钝化与有机配体或有机盐缺陷钝化策略抑制离子迁移、处理薄膜表面，以支撑产业化发展。",
        "document_count": 2,
        "document_ids": [
          "DOC001",
          "DOC002"
        ],
        "evidence_ids": [
          "EV-001-Q01",
          "EV-002-Q01"
        ],
        "methods": [
          {
            "method_id": "M-01",
            "method": "引入有机配体的界面钝化策略",
            "source_ids": [
              "DOC001"
            ],
            "evidence_ids": [
              "EV-001-M01"
            ],
            "progress": [
              {
                "progress_id": "M-01-P1",
                "summary": "在85℃老化条件下，采用该界面钝化策略的器件T80寿命提升至1200小时，效率保持率超过90%。",
                "conclusion": "有机配体界面钝化有效提升了钙钛矿太阳能电池的长期运行稳定性。",
                "source_ids": [
                  "DOC001"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-01-EV01",
                    "document_id": "DOC001",
                    "title": "钙钛矿界面钝化策略",
                    "source_section": "text",
                    "evidence_excerpt": "实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%",
                    "start": 61,
                    "end": 104
                  },
                  {
                    "evidence_id": "M-01-EV02",
                    "document_id": "DOC001",
                    "title": "钙钛矿界面钝化策略",
                    "source_section": "text",
                    "evidence_excerpt": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向",
                    "start": 0,
                    "end": 24
                  }
                ],
                "evidence_sentences": [
                  {
                    "document_id": "DOC001",
                    "result": "实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%"
                  },
                  {
                    "document_id": "DOC001",
                    "result": "钙钛矿太阳能电池的效率提升是光伏领域的重要方向"
                  }
                ]
              }
            ]
          },
          {
            "method_id": "M-02",
            "method": "有机盐分子钝化钙钛矿薄膜表面缺陷",
            "source_ids": [
              "DOC002"
            ],
            "evidence_ids": [
              "EV-002-M01"
            ],
            "progress": [
              {
                "progress_id": "M-02-P1",
                "summary": "实验显示经有机盐分子钝化处理后，器件开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑。",
                "conclusion": "有机盐分子钝化钙钛矿薄膜表面缺陷可显著提升器件性能，具备产业化应用潜力。",
                "source_ids": [
                  "DOC002"
                ],
                "source_evidence": [
                  {
                    "evidence_id": "M-02-EV01",
                    "document_id": "DOC002",
                    "title": "钙钛矿缺陷钝化技术",
                    "source_sectio
…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）
```

## 23. 变更记录

| 日期 | 变更 |
|---|---|
| 2026-12-04 | 全部调用示例指向网关入口（Bearer 鉴权），地址由公网 `183.62.232.63` 切换为内网 `192.168.202.109:31877`；响应示例全量重采（19 工具 34 请求实测）；relation-extract 上游记录改为真实铸造 ID |
| 2026-10-27 | 首版全量实测文档（81 次实测） |
