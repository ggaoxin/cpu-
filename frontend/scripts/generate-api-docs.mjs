#!/usr/bin/env node
/**
 * 生成 docs/API接口文档.md（2026-12-04 起）。
 *
 * 数据源与前端工具页严格同源，文档与页面展示永远一致：
 * - 调用示例载荷/代码：payloadFor / buildCallCode（与页面"API 调用示例"逐字节一致）
 * - 请求参数表：requestParameterRowsFor（与页面"请求参数"一致）
 * - 响应示例：src/data/real-responses.generated.json（collect-real-responses.mjs
 *   用同一载荷打真实服务采集的快照，与页面"响应示例"一致）
 *
 * 运行：node scripts/generate-api-docs.mjs   （在 frontend/ 目录下）
 */
import { writeFile } from 'node:fs/promises'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'
import { tools } from '../src/data/tool-overrides.ts'
import realResponses from '../src/data/real-responses.generated.json' with { type: 'json' }
import {
  payloadFor, buildCallCode, endpointFor, requestParameterRowsFor, modesFor, labelFor,
  PUBLIC_API_BASE,
} from '../src/utils/tooling.ts'

const scriptDir = dirname(fileURLToPath(import.meta.url))
const outFile = resolve(scriptDir, '..', '..', 'docs', 'API接口文档.md')

// 工具顺序 = 甲方 19 工具页顺序（2026-12-04 公网入口清单）
const TOOL_ORDER = [
  'zh-abstract-move', 'en-abstract-move', 'fund-move',
  'zh-classify', 'en-classify', 'domain-classify',
  'zh-keyword', 'en-keyword', 'rq-detect',
  'citation-sentiment', 'citation-intent', 'definition-detect',
  'general-ner', 'research-ner', 'domain-ner',
  'relation-extract', 'deep-cluster', 'cluster-label', 'structured-review',
]
const MODE_ORDER = ['text', 'batch-text', 'file', 'batch', 'existing-result', 'collection']
const MODE_TITLE = { text: '单文本', 'batch-text': '批量文本', file: '单文件', batch: '批量文件', 'existing-result': '上游 NER 记录', collection: '已有文献集合' }
// 响应示例截断上限（超长批量结果截断展示，结构完整性以在线页面/SDK 为准）
const RESP_LIMIT = 6000

const toolIds = Object.keys(tools).filter(id => TOOL_ORDER.includes(id))
toolIds.sort((a, b) => TOOL_ORDER.indexOf(a) - TOOL_ORDER.indexOf(b))

function fmtJson(value, limit = RESP_LIMIT) {
  const s = JSON.stringify(value, null, 2)
  return s.length > limit ? s.slice(0, limit) + '\n…（超长截断，完整结构见在线测试页响应示例或 SDK 实调）' : s
}

function paramTable(tool, mode) {
  const rows = requestParameterRowsFor(tool, mode)
  if (!rows.length) return '_无请求参数（仅主输入字段）_\n'
  return '| 参数名 | 类型 | 必填 | 说明 |\n|---|---|---|---|\n'
    + rows.map(r => `| \`${r[0]}\` | ${r[1]} | ${r[2] === 'required' ? '必填' : r[2] === 'conditional' ? '条件必填' : '选填'} | ${r[3] || ''} |`).join('\n') + '\n'
}

function snapshotOf(toolId, mode) {
  const entry = realResponses[toolId]
  if (!entry) return null
  if (entry[mode]) return entry[mode]
  // 文件/上游记录等模式复用文本模式快照作业务示例（信封差异见 1.4/1.6 节说明）
  if (mode === 'file' || mode === 'existing-result') return entry.text || null
  if (mode === 'batch' || mode === 'collection') return entry['batch-text'] || null
  return null
}

const lines = []
const push = s => lines.push(s)

// ============ 文档头 ============
push('# 语义计算工具库 API 接口文档')
push('')
push('> 版本：2026-12-04 · 覆盖 19 个功能点、67 组"功能点 × 输入方式"接口')
push('> 本文档全部调用示例与响应示例均与前端工具页**逐字节同源**：载荷取自页面"API 调用示例"，')
push('> 响应取自用同一载荷对真实服务的实测快照（2026-12-04 采集；示例地址已随网关切换更新）。')
push('')
push('## 1. 通用约定')
push('')
push('### 1.1 服务地址')
push('')
push('| 环境 | Base URL | 鉴权头 |')
push('|---|---|---|')
push(`| 网关入口（推荐） | \`${PUBLIC_API_BASE}\` | \`Authorization: Bearer <API密钥>\` |`)
push('| 本机/内网直连 | `http://<主机>:8000` | `X-API-Key: <API密钥>` |')
push('')
push('> ⚠️ 公网反向代理**不转发自定义 `X-API-Key` 头**，公网调用必须使用标准 `Authorization: Bearer`；')
push('> 直连后端则只认 `X-API-Key`。两通道各自用对应用法头即可，密钥相同。')
push('')
push('### 1.2 鉴权')
push('')
push('服务端开启 `API_AUTH_ENABLED` 后所有请求需鉴权（两种写法）：')
push('')
push('```')
push('X-API-Key: <你的API密钥>              # 直连后端')
push('Authorization: Bearer <你的API密钥>   # 公网入口（Bearer 经代理透传）')
push('```')
push('')
push('### 1.3 统一响应信封')
push('')
push('| 字段 | 类型 | 说明 |')
push('|---|---|---|')
push('| code | integer | 0=成功；非 0 见错误码表 |')
push('| message | string | 状态说明；失败时为可直接展示的原因 |')
push('| data | object | 业务数据（结构随功能点而异） |')
push('| meta | object | 请求元数据（request_id/task_id/record_id/耗时等） |')
push('')
push('### 1.4 批量接口响应信封')
push('')
push('批量文本/批量文件接口的 `data` 为批次信封：')
push('')
push('| 字段 | 类型 | 说明 |')
push('|---|---|---|')
push('| batch_id | string | 批次号 |')
push('| input_type | string | texts / files |')
push('| total / success_count / failed_count | integer | 篇数统计 |')
push('| error_summary | string\\|null | 失败原因汇总（全成功为 null） |')
push('| results | array | 逐篇 `{index, status, code, record_id, result}`，失败项带 `error` |')
push('')
push('### 1.5 错误码')
push('')
push('| code | 含义 | 常见触发 |')
push('|---|---|---|')
push('| 0 | 成功 | — |')
push('| 42201 | 输入不满足业务校验 | 语言不匹配；deep-cluster 少于 4 篇；citation 卡片字段缺失 |')
push('| 50001 | 处理失败 | 大模型输出解析失败；文件解析失败 |')
push('| HTTP 422 | 参数校验失败 | 缺必填字段、类型错误（FastAPI 校验层） |')
push('| HTTP 401 (40101) | 鉴权失败 | 未带/带错密钥；经网关误用 X-API-Key（可能被代理剥离） |')
push('')
push('### 1.6 输入方式与请求构造')
push('')
push('| 输入方式 | Content-Type | 主字段形态 |')
push('|---|---|---|')
push('| 单文本 | application/json | 主文本字段（string） |')
push('| 批量文本 | application/json | 主文本字段数组（string[] 或 {id,title,text}[]） |')
push('| 单文件 | multipart/form-data | `file`（PDF/DOCX，自动解析） |')
push('| 批量文件 | multipart/form-data | `files`（多文件，逐篇处理） |')
push('')
push('> 文件模式的业务结果结构与对应文本模式一致（`data` 内逐篇 `result` 同构），')
push('> 响应示例可参照同功能点的文本模式快照，信封差异见 1.4。')
push('')
push('### 1.7 网关与超时')
push('')
push('| 项 | 公网入口现状 | 建议 |')
push('|---|---|---|')
push('| 同步请求读超时 | 视网关配置而定（此前公网网关实测约 300s） | 重型批量错峰；必要时调大网关 `proxy_read_timeout` |')
push('| 上传体积 | 受网关 `client_max_body_size` 限制 | 大 PDF 建议 ≤ 50MB |')
push('| 并发额度 | GLM 侧同密钥限流（约 3 路并发稳定） | 批量错峰；本地部署大模型可解 |')
push('')

// ============ 功能点索引 ============
push('## 2. 功能点索引')
push('')
push('| # | 功能点 | toolId | 单文本 | 批量文本 | 单文件 | 批量文件 | 上游记录/集合 |')
push('|---|---|---|---|---|---|---|---|')
toolIds.forEach((id, i) => {
  const t = tools[id]
  const modes = modesFor(t)
  const mark = m => modes.includes(m) ? '✓' : '—'
  const extra = modes.some(m => m === 'existing-result' || m === 'collection') ? '✓' : '—'
  push(`| ${i + 1} | ${t.title} | \`${id}\` | ${mark('text')} | ${mark('batch-text')} | ${mark('file')} | ${mark('batch')} | ${extra} |`)
})
push('')

// ============ SDK 快速上手 ============
push('## 3. SDK 快速上手（Python）')
push('')
push('项目自带 `semantic_toolkit_sdk`（仓库根目录 `semantic_toolkit_sdk/`，`pip install -e .` 或直接引入）：')
push('')
push('```python')
push('from semantic_toolkit_sdk import SemanticToolkitClient')
push('')
push(`client = SemanticToolkitClient(`)
push(`    base_url="${PUBLIC_API_BASE}",   # 公网入口；直连改 http://<主机>:8000`)
push('    api_key="YOUR_API_KEY",')
push(')')
push('')
push('result = client.invoke_text(')
push(`    endpoint="/api/v1/move/abstract/zh/text",`)
push('    payload={"chinese_scientific_document_text": "<摘要全文>"},')
push(')')
push('print(result)')
push('```')
push('')
push('> SDK 内部使用 `Authorization: Bearer` 鉴权，公网/直连均可；`invoke_texts`/`invoke_file`/')
push('> `invoke_files` 分别对应批量文本/单文件/批量文件。各工具 endpoint 见下文章节。')
push('')

// ============ 各功能点章节 ============
let chapter = 3
for (const id of toolIds) {
  const tool = tools[id]
  chapter += 1
  push(`## ${chapter}. ${tool.title}`)
  push('')
  push(`> toolId：\`${id}\`${tool.description ? ' · ' + tool.description : ''}`)
  push('')
  const modes = MODE_ORDER.filter(m => modesFor(tool).includes(m))
  let section = 0
  for (const mode of modes) {
    section += 1
    const endpoint = endpointFor(tool, mode)
    push(`### ${chapter}.${section} ${MODE_TITLE[mode]}`)
    push('')
    push(`**端点**：\`POST ${endpoint}\``)
    push('')
    push('**请求参数**：')
    push('')
    push(paramTable(tool, mode))
    push('**调用示例**：')
    push('')
    push('```python')
    push(buildCallCode(tool, mode, 'api'))
    push('```')
    push('')
    const snap = snapshotOf(id, mode)
    if (snap && (mode === 'text' || mode === 'batch-text' || mode === 'existing-result')) {
      push(`**响应示例**（2026-12-04 用上方同一载荷实测）：`)
      push('')
      push('```json')
      push(fmtJson(snap))
      push('```')
    } else if (snap) {
      push(`**响应示例**（文件模式信封见 1.4/1.6，业务字段与文本模式同构；以下为同载荷文本模式实测快照）：`)
      push('')
      push('```json')
      push(fmtJson(snap, 3000))
      push('```')
    } else {
      push('**响应示例**：暂无该模式实测快照，结构参照 1.3/1.4 信封与同功能点文本模式。')
    }
    push('')
  }
}

// ============ 变更记录 ============
push('## 23. 变更记录')
push('')
push('| 日期 | 变更 |')
push('|---|---|')
push('| 2026-12-04 | 全部调用示例指向网关入口（Bearer 鉴权），地址由公网 `183.62.232.63` 切换为内网 `192.168.202.109:31877`；响应示例全量重采（19 工具 34 请求实测）；relation-extract 上游记录改为真实铸造 ID |')
push('| 2026-10-27 | 首版全量实测文档（81 次实测） |')
push('')

await writeFile(outFile, lines.join('\n'), 'utf8')
console.log(`已生成: ${outFile}`)
console.log(`功能点: ${toolIds.length} 个，共 ${lines.length} 行`)
