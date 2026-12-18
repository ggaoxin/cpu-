#!/usr/bin/env node
/**
 * 性能版本响应时间测试（2026-12-16 用户定稿：<5s 达标口径）。
 *
 * 输入与前端"调用示例"同源（payloadFor），单文本模式为主；深度聚类用 4 篇、
 * 结构化综述用 3 篇自生成摘要（甲方测试口径）；relation-extract 先铸上游 NER
 * 记录再调用。输出各工具耗时表与达标判定。
 *
 * 运行（frontend/ 目录）：API_KEY=xxx node scripts/perf-test.mjs
 */
import { tools } from '../src/data/tool-overrides.ts'
import { payloadFor } from '../src/utils/tooling.ts'

const BASE = process.env.API_BASE || 'http://127.0.0.1:8000'
const API_KEY = process.env.API_KEY || ''
const HEADERS = {
  'Content-Type': 'application/json', Accept: 'application/json',
  'X-API-Key': API_KEY, Authorization: `Bearer ${API_KEY}`,
}

// 12 项未达标（性能版主体）+ 5 项达标抽查
const CASES = [
  ['structured-review', 'batch-text', '3 篇自生成'],
  ['deep-cluster', 'batch-text', '4 篇自生成'],
  ['en-keyword', 'text'],
  ['en-classify', 'text'],
  ['citation-intent', 'text'],
  ['zh-classify', 'text'],
  ['domain-ner', 'text'],
  ['research-ner', 'text'],
  ['fund-move', 'text'],
  ['zh-keyword', 'text'],
  ['domain-classify', 'text'],
  // 达标项抽查
  ['zh-abstract-move', 'text'],
  ['en-abstract-move', 'text'],
  ['rq-detect', 'text'],
  ['general-ner', 'text'],
]

const SELF_TEXTS = {
  'deep-cluster': [
    { document_id: 'P1', title: '基于模糊聚类的地震动记录筛选方法研究', text: '合理选取地震动记录是结构抗震分析的基础。本文利用模糊聚类分析地震动记录的震级与距离特征，结合主成分分析进行排序，形成自适应地震动记录推荐方法。实验表明该方法能提高记录选取的一致性。' },
    { document_id: 'P2', title: '基于K-means聚类的地震动样本自动分类', text: '地震动样本分类对工程地震研究意义重大。本文提取多维频谱特征，采用K-means聚类实现样本自动分类，并结合层次聚类对比验证。结果显示分类准确率明显提升。' },
    { document_id: 'P3', title: '基于卷积神经网络的建筑结构地震响应预测', text: '结构地震响应快速预测是抗震设计的关键。本文构建一维卷积神经网络回归模型，输入地震动时程特征直接预测层间位移角，实验表明预测精度优于传统回归方法。' },
    { document_id: 'P4', title: '基于LSTM的非线性结构地震响应预测', text: '针对非线性结构响应预测难题，本文采用长短期记忆网络学习结构响应的时序依赖，融合注意力机制提升预测稳定性。实验表明该模型在多次地震动输入下预测误差显著降低。' },
  ],
  'structured-review': [
    { document_id: 'D1', title: '城市轨道交通突发客流预警方法研究', text: '随着城市轨道网络扩张，突发客流预警压力增大。传统方式依赖既有线网数据与人工经验，响应滞后。本文提出多源数据驱动的预警模型，利用手机信令与公交IC卡数据实时感知客流变化。实验结果表明模型能提升预警精度与响应速度。' },
    { document_id: 'D2', title: '基于深度学习的地铁客流短时预测', text: '地铁客流短时预测对运营调度至关重要。本文构建时空图卷积网络，融合进出站客流与列车运行图数据，实现未来15分钟客流预测。实验表明预测误差较基线下降约两成。' },
    { document_id: 'D3', title: '公交与地铁协同下的客流分配优化', text: '多模式公交协同是缓解客流拥挤的重要手段。本文建立客流分配双层规划模型，利用遗传算法求解，提出高峰时段运力协同调度方案。案例研究表明方案能降低换乘拥挤度。' },
  ],
}

function endpointOf(tool, mode) {
  const key = { text: 'textEndpoint', 'batch-text': 'batchTextEndpoint' }[mode]
  return tool[key] || tool.endpoint
}

async function call(toolId, mode, payload, label) {
  const tool = tools[toolId]
  const ep = endpointOf(tool, mode)
  const t0 = Date.now()
  try {
    const res = await fetch(BASE + ep, {
      method: 'POST', headers: HEADERS,
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(120000),
    })
    const body = await res.json().catch(() => ({}))
    const ms = Date.now() - t0
    const ok = res.ok && (body.code === 0 || body.success === true)
    const edition = body?.meta?.edition || (body?.data?.meta?.edition) || ''
    return { toolId, mode, label, status: res.status, ok, ms, edition, err: ok ? '' : String(body.message || body.error || '').slice(0, 60) }
  } catch (e) {
    return { toolId, mode, label, status: 0, ok: false, ms: Date.now() - t0, edition: '', err: e.message }
  }
}

async function main() {
  // 0. 确认性能模式
  const health = await fetch(BASE + '/health').then(r => r.json()).catch(() => ({}))
  console.log(`当前版本: ${health.edition || '?'}  （须为 perf）\n`)
  if (health.edition !== 'perf') {
    console.error('⚠️ 后端不是 perf 模式，先设 SEMANTIC_EDITION=perf 重启再测')
    process.exit(1)
  }

  const results = []
  // relation-extract 前置：铸造上游 NER 记录
  const nerTool = tools['general-ner']
  const nerPayload = payloadFor(nerTool, 'text')
  const nerRes = await call('general-ner', 'text', nerPayload, '上游记录')
  console.log(`上游 NER 记录铸造: ${nerRes.ms}ms ok=${nerRes.ok}`)
  let recordId = ''
  try {
    const r2 = await fetch(BASE + nerTool.textEndpoint, {
      method: 'POST', headers: HEADERS, body: JSON.stringify(nerPayload),
      signal: AbortSignal.timeout(60000),
    }).then(r => r.json())
    recordId = r2?.meta?.record_id || ''
  } catch { /* 上面已打过一次 */ }
  if (recordId) {
    results.push(await call('relation-extract', 'text', {
      document_title: '科技文献题目', upstream_ner_record_id: recordId,
      dependency_parse: [], dependency_paths: [],
    }, '上游NER记录'))
  } else {
    results.push({ toolId: 'relation-extract', mode: 'text', label: '上游NER记录', status: 0, ok: false, ms: 0, edition: '', err: '上游记录铸造失败' })
  }

  for (const [toolId, mode, label] of CASES) {
    const tool = tools[toolId]
    if (!tool) { results.push({ toolId, mode, label, status: 0, ok: false, ms: 0, edition: '', err: '工具未定义' }); continue }
    let payload
    if (SELF_TEXTS[toolId]) {
      // 自生成多篇：以调用示例载荷为骨架，替换主文本为自生成集
      const base = payloadFor(tool, mode)
      payload = { ...base }
      const mainField = Object.keys(payload).find(k => Array.isArray(payload[k]) && payload[k].length
        && (payload[k][0]?.text !== undefined || typeof payload[k][0] === 'string'))
      if (mainField) payload[mainField] = SELF_TEXTS[toolId]
      const metaField = Object.keys(payload).find(k => Array.isArray(payload[k]) && payload[k][0]?.title !== undefined && k !== mainField)
      if (metaField) payload[metaField] = SELF_TEXTS[toolId].map((t, i) => ({ document_id: t.document_id, title: t.title }))
    } else {
      payload = payloadFor(tool, mode)
    }
    const r = await call(toolId, mode, payload, label || mode)
    results.push(r)
    console.log(`${r.ok ? '✓' : '✗'} ${r.toolId.padEnd(24)} ${String(r.ms).padStart(6)}ms  ${r.ok ? '' : 'ERR: ' + r.err}`)
  }

  // 汇总
  const pass = results.filter(r => r.ok && r.ms < 5000)
  const fail = results.filter(r => !r.ok)
  const slow = results.filter(r => r.ok && r.ms >= 5000)
  console.log(`\n===== 汇总（<5000ms 达标）=====`)
  console.log(`达标 ${pass.length} / 共 ${results.length}；失败 ${fail.length}；超时 ${slow.length}`)
  for (const r of [...fail, ...slow]) {
    console.log(`  ${r.toolId}: ${r.ms}ms ok=${r.ok} ${r.err}`)
  }
  console.log('\n明细：')
  for (const r of results.sort((a, b) => b.ms - a.ms)) {
    console.log(`  ${r.toolId.padEnd(26)} ${String(r.ms).padStart(6)}ms ${r.ok ? (r.ms < 5000 ? '✅' : '⏱ 超时') : '❌'}`)
  }
}

main().catch(e => { console.error(e); process.exit(1) })
