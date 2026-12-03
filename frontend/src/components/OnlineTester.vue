<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import type { InputMode, ToolDefinition } from '../types'
import { endpointFor, filterNonCitationLines, looksLikeNonCitationLine, modesFor, normalizeCitationLinebreaks, pretty, requestPayloadFor, stripReferenceSection, supportsVisualization } from '../utils/tooling'
import { ApiRequestError, apiUrl, executeToolRequest, listCompatibleHistory, listDictionaries, listClusterCollections, listDocumentCollections, listSemanticResources, parseCitationMetadata, saveDictionary } from '../services/api'
import { requirementInputsFor } from '../data/requirement-contracts'
import { copyText } from '../utils/clipboard'
import ResultActionIcon from './ResultActionIcon.vue'
import runIconUrl from '../assets/kb.svg'
import ModeSwitch from './ModeSwitch.vue'
import RequirementSupplement from './RequirementSupplement.vue'
import AppSelect from './AppSelect.vue'
import YearPicker from './YearPicker.vue'

// 统一下拉（问题清单 #2.2）：原 <option> 的文本/值/顺序/禁用态原样迁移成选项数组。
// 动态历史类下拉的“暂无…”占位在原生里是 value="" 的 disabled option，
// 这里等价转为 placeholder + 空选项数组（只在列表为空时显示，语义与原生一致）。
const DOMAIN_NER_DOMAINS = ['医学', '药学', '化学', '化工', '物理', '生物', '计算机', '材料', '农业', '环境', '地学']
const domainNerDomainOptions = [{ value: '自动识别', label: '自动识别（默认）' }, ...DOMAIN_NER_DOMAINS.map(d => ({ value: d, label: d }))]
const DEFINITION_DOMAINS: Array<[string, string]> = [
  ['01', '数学与计算科学'], ['02', '力学与工程力学'], ['03', '物理学与应用物理'], ['04', '化学与化学科学'],
  ['05', '天文学与空间科学'], ['06', '地球科学与地质资源'], ['07', '测绘遥感与地理信息'], ['08', '气象海洋科学'],
  ['09', '生物科学与生物技术'], ['10', '医学与卫生健康'], ['11', '药学与毒理学'], ['12', '农业科学与农业工程'],
  ['13', '林业畜牧兽医与水产'], ['14', '材料科学与材料工程'], ['15', '矿业与矿物加工'], ['16', '石油与天然气工程'],
  ['17', '冶金与金属加工'], ['18', '机械工程与智能制造'], ['19', '仪器仪表与计量检测'], ['20', '能源与动力工程'],
  ['21', '核科学与核工程'], ['22', '电气工程与电力系统'], ['23', '电子通信与半导体'], ['24', '自动化与控制工程'],
  ['25', '人工智能与计算机技术'], ['26', '化学工程与过程工业'], ['27', '轻工食品与纺织'], ['28', '建筑与土木工程'],
  ['29', '水利与水电工程'], ['30', '交通运输工程'], ['31', '航空航天工程'], ['32', '环境与安全工程'],
]
const definitionDomainOptions = [{ value: '自动识别', label: '自动识别' }, ...DEFINITION_DOMAINS.map(([value, label]) => ({ value, label }))]
const outputFormatOptions = [{ value: 'JSON', label: 'JSON' }, { value: 'CSV', label: 'CSV' }, { value: '数据库写入结构', label: '数据库写入结构' }]
const algorithmOptions = [{ value: 'auto', label: '自动选择' }, { value: 'kmeans', label: 'K-Means' }, { value: 'hierarchical', label: '层次聚类' }, { value: 'hdbscan', label: 'HDBSCAN' }]
const anchorTrainModeOptions = [{ value: 'builtin', label: '内置' }, { value: 'upload', label: '用户上传资源' }]
const labelLanguageTypeOptions = [{ value: 'auto', label: '自动' }, { value: 'zh', label: '中文' }, { value: 'en', label: '英文' }]
const dictionaryModeOptions = [{ value: 'system', label: '使用系统预置术语词典（默认）' }, { value: 'custom', label: '用户自定义词典' }]

const props = defineProps<{ toolId: string; tool: ToolDefinition }>()
const emit = defineEmits<{ visualize: [response: unknown]; preview: [mode: InputMode] }>()
const mode = ref<InputMode>('text')
const running = ref(false)
const result = ref<unknown | null>(null)
const requestError = ref('')
const citationHelpText = '引用元数据（参考文献）由用户上传；条目选填，可选择粘贴或上传，提供时作为判定辅助因素'
const citationHelpOpen = ref(false)
const citationHelpAnchor = ref<HTMLButtonElement | null>(null)
const citationHelpBubble = ref<HTMLElement | null>(null)
const citationHelpStyle = ref({ left: '8px', top: '8px', width: '260px' })

async function showCitationHelp() {
  citationHelpOpen.value = true
  citationHelpStyle.value.width = `${Math.min(260, window.innerWidth - 16)}px`
  await nextTick()
  if (!citationHelpOpen.value || !citationHelpAnchor.value || !citationHelpBubble.value) return
  const anchor = citationHelpAnchor.value.getBoundingClientRect()
  const bubble = citationHelpBubble.value.getBoundingClientRect()
  const left = Math.max(8, Math.min(anchor.left - bubble.width / 2, window.innerWidth - bubble.width - 8))
  const top = anchor.top >= bubble.height + 16 ? anchor.top - bubble.height - 8 : anchor.bottom + 8
  citationHelpStyle.value = { left: `${left}px`, top: `${Math.max(8, Math.min(top, window.innerHeight - bubble.height - 8))}px`, width: citationHelpStyle.value.width }
}
function hideCitationHelp() { citationHelpOpen.value = false }
function leaveCitationHelp() { if (document.activeElement !== citationHelpAnchor.value) hideCitationHelp() }
function dismissCitationHelp(event: MouseEvent) { if (!citationHelpAnchor.value?.contains(event.target as Node)) hideCitationHelp() }
onMounted(() => {
  document.addEventListener('click', dismissCitationHelp)
  window.addEventListener('scroll', hideCitationHelp, true)
  window.addEventListener('resize', hideCitationHelp)
})
onBeforeUnmount(() => {
  document.removeEventListener('click', dismissCitationHelp)
  window.removeEventListener('scroll', hideCitationHelp, true)
  window.removeEventListener('resize', hideCitationHelp)
})
watch(mode, hideCitationHelp)
// 输入侧校验提示（2 秒淡出小弹窗）：不占用响应结果区——响应区只显示
// 真实接口返回/失败；文件超限、批次超量、必填缺失等边界报错走这里
const toastMessage = ref('')
let toastTimer: ReturnType<typeof setTimeout> | undefined
function showToast(message: string) {
  toastMessage.value = message
  if (toastTimer) clearTimeout(toastTimer)
  // 时长按文案长度伸缩：短提示 2 秒，长校验文案多留阅读时间（上限 6 秒）
  const duration = Math.min(6000, 2000 + Math.max(0, message.length - 20) * 50)
  toastTimer = setTimeout(() => { toastMessage.value = '' }, duration)
}
const dictionaryMode = ref('custom')
const weightBoost = ref('0.08')
const selectedDictionaryId = ref('')
const selectedClusterTaskId = ref('')
const selectedCollectionId = ref('')
const selectedNerRecordId = ref('')
const savedDictionaryOptions = ref<any[]>([])
const savingDict = ref(false)
const clusterTaskOptions = ref<any[]>([])
const documentCollectionOptions = ref<any[]>([])
const nerHistoryOptions = ref<any[]>([])
// 下拉选项（动态历史/数据库列表）：label 拼接方式与原 <option> 插值完全一致；
// 空列表时返回与原生等价的 value='' 禁用“暂无…”占位 option（不用 placeholder+空数组）
const nerRecordSelectOptions = computed(() => nerHistoryOptions.value.length
  ? nerHistoryOptions.value.map(item => ({ value: item.id as string, label: (item.taskName || '未命名记录') as string }))
  : [{ value: '', label: '暂无已完成的命名实体识别记录', disabled: true }])
const clusterLabelTaskSelectOptions = computed(() => clusterTaskOptions.value.length
  ? clusterTaskOptions.value.map(task => ({ value: task.id as string, label: (task.name || '未命名任务') as string }))
  : [{ value: '', label: '暂无已完成的深度聚类任务', disabled: true }])
const clusterTaskIdSelectOptions = computed(() => clusterTaskOptions.value.length
  ? clusterTaskOptions.value.map(task => ({ value: task.id as string, label: `${task.name} · ${task.id}` }))
  : [{ value: '', label: '暂无已完成的深度聚类任务', disabled: true }])
const collectionSelectOptions = computed(() => documentCollectionOptions.value.length
  ? documentCollectionOptions.value.map(c => ({ value: c.id as string, label: `${c.name} · ${c.documentCount} 篇 · ${c.updatedAt ? formatDateTime(c.updatedAt) : '—'}` }))
  : [{ value: '', label: '暂无文献数据集', disabled: true }])
type ReviewDocument = {
  id: string
  title: string
  authors: string
  institutions: string
  publication_date: string
  source: string
  keywords: string
  text: string
}

type BatchTextItem = {
  id: number
  projectName: string
  title: string
  text: string
}

type CitationMetaEntry = { reference_index: number | null; title: string; year: string; authorsText: string; venue: string; doi: string }
type CitationBatchItem = {
  id: number
  title: string
  documentText: string
  citationSentence: string
  previousContext: string
  nextContext: string
  citationMarker: string      // 本条绑定的文献编号（如 [1]，句内多标记拆分后各卡不同）
  subSpan: string             // 本条引用对应的局部语义子片段（意图判定用，留空回退整句）
  sourceId?: number | null   // 自动展开来源:由哪张卡片提取生成(手工卡片为 null)
  refsText: string           // 本条引用的参考文献条目原文(粘贴)
  metaList: CitationMetaEntry[]  // 解析出的被引文献元数据(可多条)
  refsParsing: boolean
  refsError: string
}

type UploadedFileItem = {
  id: string
  file: File
  name: string
  size: number
  type: string
  documentId: string
  title: string
  authors: string
  publicationDate: string
  source: string
  keywords: string
  // 上传即解析（2026-09-07）：文件→文本在上传动作完成，提交只带 parse_id
  parseState: 'waiting' | 'uploading' | 'parsing' | 'done' | 'error'
  parseProgress: number
  parseId?: string
  parsedChars?: number
  parseError?: string
  // 引用工具：解析文本（/files/parse 对 citation 工具回传），供前端自动提取引用句卡片
  parsedText?: string
  // 网络中断自动重试计数（2026-09-22 用户定稿：断网 10 秒窗口 × 3 次重试）
  netRetries?: number
}

// 失败按钮标签按真实原因显示（2026-09-22 用户反馈：无论哪段失败都显示
// 「解析失败」分不清是上传还是解析；title 悬停仍有完整原因）
function parseFailLabel(item: UploadedFileItem) {
  const e = item.parseError || ''
  if (e.startsWith('上传失败')) return '上传失败'
  if (e.startsWith('服务暂不可用')) return '服务暂不可用'
  if (e.startsWith('解析超时')) return '解析超时'
  return '解析失败'
}

const docs = reactive<ReviewDocument[]>([])
const batchTexts = reactive<BatchTextItem[]>([])
const citationBatchItems = reactive<CitationBatchItem[]>([])
const uploadedFiles = reactive<UploadedFileItem[]>([])
let batchItemSequence = 0
const form = reactive({ projectName: '', documentTitle: '', text: '', batchText: '', language: '自动识别', domain: '自动识别', threshold: 'auto', outputFormat: 'JSON', clusterDimension: 'technology', algorithm: 'auto', clusterCount: '', historyId: '', topic: '' })
const citationSingle = reactive({ documentText: '' })
type CitationCard = { id: number; marker: string; sentence: string; subSpan: string; previousContext: string; nextContext: string }
const citationCards = reactive<CitationCard[]>([])
let citationCardSeq = 0
// 批量文件：逐文件的引用句卡片（2026-10-18 用户定稿：与单文件同体验——解析完成
// 自动提取，可核对修改；键=uploadedFiles 的 item.id，提交按文件顺序对位）
const fileCitationCards = reactive<Record<string, CitationCard[]>>({})
// 批量文件：逐文件的引用元数据（2026-10-18 用户定稿：每个文件的解析框各带
// 引用元数据区——粘贴该文件参考文献条目自动解析，可编辑；按文件对位提交）
type FileMetaEntry = { reference_index: number | null; title: string; year: string; authorsText: string; venue: string; doi: string }
const fileCitationMeta = reactive<Record<string, { raw: string; entries: FileMetaEntry[]; parsing: boolean; error: string; uploadName?: string; sourceMode: 'paste' | 'upload' }>>({})
const fileMetaTimers: Record<string, ReturnType<typeof setTimeout>> = {}
function ensureFileMeta(fileId: string) {
  if (!fileCitationMeta[fileId]) fileCitationMeta[fileId] = { raw: '', entries: [], parsing: false, error: '', sourceMode: 'paste' }
  return fileCitationMeta[fileId]
}
// 上传参考文献条目文件（2026-10-18 用户定稿：与其他输入模式的"粘贴或上传"一致）
async function handleFileMetaUpload(fileId: string, event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  if (!/\.(txt|json|jsonl|csv)$/i.test(file.name)) {
    showToast('仅支持 TXT、JSON、JSONL、CSV 格式的条目文件')
    input.value = ''
    return
  }
  const state = ensureFileMeta(fileId)
  try {
    state.raw = (await file.text()).trim()
    state.uploadName = file.name
    await parseFileMeta(fileId)
  } catch {
    showToast('条目文件读取失败，请重试')
  } finally {
    input.value = ''
  }
}
function onFileMetaInput(fileId: string) {
  if (fileMetaTimers[fileId]) clearTimeout(fileMetaTimers[fileId])
  fileMetaTimers[fileId] = setTimeout(() => { void parseFileMeta(fileId) }, 700)
}
async function parseFileMeta(fileId: string) {
  const state = ensureFileMeta(fileId)
  const raw = state.raw.trim()
  if (!raw) {
    fileCitationMeta[fileId] = { ...state, entries: [], error: '' }
    return
  }
  fileCitationMeta[fileId] = { ...state, parsing: true, error: '' }
  try {
    const response = await parseCitationMetadata(raw)
    const entries = (response.data || []) as Array<Record<string, unknown>>
    const mapped = entries.map(entry => ({
      reference_index: (entry.reference_index as number) ?? null,
      title: String(entry.title || ''),
      year: entry.year == null ? '' : String(entry.year),
      authorsText: Array.isArray(entry.authors) ? entry.authors.join('; ') : String(entry.authors || ''),
      venue: String(entry.venue || ''),
      doi: String(entry.doi || ''),
    }))
    // 整体替换键值触发重渲染（2026-10-18 实测：对返回对象做属性级赋值时，
    // v-for 源表达式 ensureFileMeta(id).entries 的依赖未被调度——数据在但
    // DOM 不更新；键级替换稳定触发）
    fileCitationMeta[fileId] = { ...state, parsing: false, error: mapped.length ? '' : '未能解析出条目，请检查格式（每行一条）', entries: mapped }
  } catch (error) {
    fileCitationMeta[fileId] = { ...state, parsing: false, error: error instanceof Error ? error.message : '解析失败' }
  }
}
function removeFileMetaEntry(fileId: string, index: number) {
  const state = ensureFileMeta(fileId)
  state.entries.splice(index, 1)
}

// 从任意文本提取整句引用卡（单文本/文件共用核心；返回新数组不落全局）
function extractCitationCardsFrom(rawText: string): CitationCard[] {
  const text = String(rawText || '').trim()
  if (!text) return []
  const sentences = normalizeCitationLinebreaks(filterNonCitationLines(stripReferenceSection(text))).split(/(?<=[。！？!?])\s*|(?<=\.)\s+|\n+/).map(s => s.trim()).filter(Boolean)
  const cards: CitationCard[] = []
  const seen = new Set<string>()
  sentences.forEach((s, i) => {
    if (looksLikeNonCitationLine(s)) return
    const key = s.replace(/\s+/g, '')
    if (seen.has(key)) return
    const parts = splitSentenceByMarkers(s)
    if (!parts.length) return
    seen.add(key)
    const markers = [...new Set(parts.map(part => part.marker))]
    cards.push({
      id: ++citationCardSeq,
      marker: markers.join(' '),
      sentence: s,
      subSpan: s.replace(/[\[［]\d+(?:\s*[,，\-–~]\s*\d+)*[\]］]/g, '').replace(/\s+/g, ' ').trim(),
      previousContext: i > 0 ? sentences[i - 1] : '（文档开头，无上文）',
      nextContext: i + 1 < sentences.length ? sentences[i + 1] : '（文档结尾，无下文）',
    })
  })
  return cards
}

function removeFileCitationCard(fileId: string, cardId: number) {
  const list = fileCitationCards[fileId]
  if (!list) return
  const index = list.findIndex(c => c.id === cardId)
  if (index >= 0) list.splice(index, 1)
}

// 句内引用标记探测：返回句中全部文献编号及其所在子句片段。2026-10-18 用户定稿：
// 引用句以**完整一整句**为一条（与后端同句合并口径一致——此前按编号逐个拆卡，
// 输入侧解析 20 条 vs 输出侧合并后 7 条对不上）；marker 用于展示与提交，
// subSpan 为整句去标记后的语义片段。
function splitSentenceByMarkers(sentence: string): Array<{ marker: string; subSpan: string }> {
  // [1-9]\d* 排除 0（2026-11-30 用户实测 19.pdf：数学区间 [0, 1] 被前端误判
  // 为引文标记 [0][1] 直接发卡片给后端，绕过后端正则修复——前后端口径必须一致）
  const markerRe = /[\[［][1-9]\d*(?:\s*[,，\-–~]\s*[1-9]\d*)*[\]］]/g
  const matches = Array.from(sentence.matchAll(markerRe))
  if (!matches.length) return []
  // 子句分段（记录起止位置）：引用标记归属其起点所在的子句段；
  // [n,m] 复合标记内的逗号不是子句边界（扫描时跳过方括号内的分隔符）
  const clauseRanges: Array<[number, number]> = []
  let clauseStart = 0
  let inBracket = false
  for (let i = 0; i < sentence.length; i += 1) {
    const ch = sentence[i]
    if (ch === '[') inBracket = true
    else if (ch === ']') inBracket = false
    else if (!inBracket && '，,；;'.includes(ch)) {
      clauseRanges.push([clauseStart, i])
      clauseStart = i + 1
    }
  }
  clauseRanges.push([clauseStart, sentence.length])
  // 去全部引用标记+合并空白+去尾部句读标点，得到干净的局部语义片段
  const stripMarkers = (text: string) => text.replace(markerRe, '').replace(/\s+/g, ' ').trim().replace(/[。．.!！?？；;，,、]+$/, '').trim()
  const out: Array<{ marker: string; subSpan: string }> = []
  for (const match of matches) {
    // 复合标记展开为单编号：[1,2]/[1-3] → [1][2]…；各条复用同一子片段
    const nums: number[] = []
    for (const part of match[0].slice(1, -1).split(/[,，]/)) {
      const range = part.trim().match(/^(\d+)\s*[-–~]\s*(\d+)$/)
      if (range) {
        for (let n = Number(range[1]); n <= Number(range[2]); n += 1) nums.push(n)
      } else if (/^\d+$/.test(part.trim())) {
        nums.push(Number(part.trim()))
      }
    }
    const markerNums = nums.length ? nums : [Number(match[0].replace(/\D/g, '')) || 0]
    const markerPos = match.index ?? 0
    const clause = clauseRanges.find(([start, end]) => markerPos >= start && markerPos < end)
    const clauseText = clause ? stripMarkers(sentence.slice(clause[0], clause[1])) : ''
    const subSpan = clauseText || stripMarkers(sentence)
    for (const num of markerNums) out.push({ marker: `[${num}]`, subSpan })
  }
  return out
}

// 引用句自动解析：文献文本是用户唯一需要输入的内容；系统从文献文本解析出
// 全部引用句（含引用标记的句子+前句/后句上下文），以卡片列表展示（可编辑/删除）；
// 句内多个文献编号按编号拆分为多张卡片（sentence 保留完整原句，subSpan 为
// 各自的引用元数据）；被引文献元数据由用户在下方补充。
let citationAutoTimer: ReturnType<typeof setTimeout> | null = null
let citationCardsEdited = false   // 用户增删改过卡片后不再自动覆盖
let citationCardsAuto = false     // 当前卡片来自自动提取（源文本变更时随之失效清理）
const citationExtractedCount = ref(0)
function autoExtractCitation() {
  autoExtractCitationFromText(citationSingle.documentText)
}
// 引用句卡片提取核心（2026-10-18 抽出）：单文本输入与文件解析文本共用——
// 文件模式解析完成即调用（自动出卡，不展示全文、无需点按钮）
function autoExtractCitationFromText(rawText: string) {
  const text = String(rawText || '').trim()
  // 文本清空 → 已解析的引用句卡片同步清空（2026-09-15 用户定调）
  if (!text) {
    citationExtractedCount.value = 0
    citationCards.splice(0, citationCards.length)
    citationCardsAuto = false
    return
  }
  const extracted = extractCitationCardsFrom(text)
  citationExtractedCount.value = extracted.length
  // 新文本提取为 0 卡（作者-年份式引用等无 [n] 数字标记）也必须清空旧卡——
  // 2026-12-01 用户实测：18.pdf 的数字标记卡片残留到 19.pdf 的提交，结果变成
  // 「题目=19、引用句=18」的混合体（旧卡配新文的错位提交）
  if (!extracted.length) {
    citationCards.splice(0, citationCards.length)
    citationCardsAuto = false
    return
  }
  citationCards.splice(0, citationCards.length, ...extracted)
  citationCardsAuto = true
}
watch(() => citationSingle.documentText, () => {
  // 引用句解析改为纯手动（2026-10-18 用户定稿）：输入文献文本不再自动提取，
  // 点「从文献文本自动提取」按钮才解析。文本变更时只做失效清理——
  // 自动提取的卡片随源文本过期一并清掉（防止旧卡配新文的错位提交），
  // 手动增删改的卡片保留（用户有意构造，不被输入打断）
  if (!citationSingle.documentText.trim()) {
    if (citationAutoTimer) clearTimeout(citationAutoTimer)
    autoExtractCitation()
    return
  }
  if (citationCardsEdited) return
  if (citationCardsAuto) {
    citationCards.splice(0, citationCards.length)
    citationExtractedCount.value = 0
    citationCardsAuto = false
  }
})

function markCitationCardsEdited() { citationCardsEdited = true; citationCardsAuto = false }
function forceAutoExtractCitation() {
  citationCardsEdited = false
  autoExtractCitation()
}
// 批量文本：从该条的文献文本提取全部引用句——句内多文献编号同样按编号拆分，
// 第一条填入本卡，其余自动展开为同题目/同文献文本的新卡片（sourceId 标记来源，
// 重复提取时先清理旧的）
function autoExtractBatchCitation(item: CitationBatchItem) {
  const text = (item.documentText || '').trim()
  if (!text) { showToast('请先填写本条的文献文本，再自动提取引用句。'); return }
  // 与单文本/单文件/批量文件同一条提取管线（2026-10-18 用户定稿：四模式一致，
  // 不再各写一份——此前这里是重复实现，行为会随时间漂移）
  const cards = extractCitationCardsFrom(text)
  if (!cards.length) { showToast('本条文献文本中未发现引用标记（如 [1]），请手动填写引用句。'); return }
  requestError.value = ''
  const fill = (target: CitationBatchItem, card: CitationCard) => {
    target.citationSentence = card.sentence
    target.previousContext = card.previousContext
    target.nextContext = card.nextContext
    target.citationMarker = card.marker
    target.subSpan = card.subSpan
  }
  fill(item, cards[0])
  // 清掉本卡之前展开的旧卡片（重复点击幂等），再按剩余引用句展开
  for (let i = citationBatchItems.length - 1; i >= 0; i -= 1) {
    if (citationBatchItems[i].sourceId === item.id) citationBatchItems.splice(i, 1)
  }
  for (const extracted of cards.slice(1)) {
    const card: CitationBatchItem = {
      id: ++batchItemSequence,
      title: item.title,
      documentText: item.documentText,
      citationSentence: '',
      previousContext: '',
      nextContext: '',
      citationMarker: '',
      subSpan: '',
      sourceId: item.id,
      refsText: item.refsText,
      metaList: JSON.parse(JSON.stringify(item.metaList)),
      refsParsing: false,
      refsError: '',
    }
    fill(card, extracted)
    citationBatchItems.push(card)
  }
}
function removeCitationCard(id: number) {
  markCitationCardsEdited()
  const index = citationCards.findIndex(c => c.id === id)
  if (index >= 0) citationCards.splice(index, 1)
}
// 批量文本：解析本条引用数据的参考文献条目 → 多条可编辑元数据
// （2026-09-15 用户定调：粘贴/上传即自动解析，无需手动按钮）
async function parseBatchCitationRefs(item: CitationBatchItem) {
  const raw = (item.refsText || '').trim()
  if (!raw) { item.refsError = ''; item.metaList = []; return }
  item.refsParsing = true
  item.refsError = ''
  try {
    const response = await parseCitationMetadata(raw)
    const entries = (response.data || []) as Array<Record<string, unknown>>
    item.metaList = entries.map(entry => ({
      reference_index: entry.reference_index ?? null,
      title: String(entry.title || ''),
      year: entry.year == null ? '' : String(entry.year),
      authorsText: Array.isArray(entry.authors) ? entry.authors.join('; ') : String(entry.authors || ''),
      venue: String(entry.venue || ''),
      doi: String(entry.doi || ''),
    }))
    if (!item.metaList.length) item.refsError = '未能解析出任何条目，请检查格式'
  } catch (error) {
    item.refsError = error instanceof Error ? error.message : '解析失败，请检查条目格式'
  } finally {
    item.refsParsing = false
  }
}
// 自动解析防抖：refsText 变化 800ms 后触发（手动按钮已删）
const _batchRefsTimers = new WeakMap<CitationBatchItem, ReturnType<typeof setTimeout>>()
function scheduleBatchRefsParse(item: CitationBatchItem) {
  const prev = _batchRefsTimers.get(item)
  if (prev) clearTimeout(prev)
  _batchRefsTimers.set(item, setTimeout(() => parseBatchCitationRefs(item), 800))
}
function removeBatchMetaEntry(item: CitationBatchItem, index: number) {
  item.metaList.splice(index, 1)
}

// 深度聚类锚点资源（可选）：内置=纯 v3 分组；上传=语步级锚点引导
// 锚点资源（2026-09-16 用户定调合并）：训练样本与人工标注类目本是同一份数据
// （共同键=编号），合并为单一上传资源"训练样本与人工标注类目标签数据"——
// 单文件每条自带 category；后端 _join_anchor_rows 兼容行内类目
const anchorTrainMode = ref('builtin')
const anchorTrainFile = ref<File | null>(null)
function handleAnchorUpload(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] || null
  if (file && !/\.json$/i.test(file.name)) {
    showToast(`不支持的文件格式：${file.name}。已标注文献集仅支持 JSON`)
    input.value = ''
    return
  }
  anchorTrainFile.value = file
}
const supplementalPayload = ref<Record<string, unknown>>({})
const labelLengthLimit = ref(12)
const labelLanguageType = ref('auto')
// 差异度阈值双模式（2026-10-20 定稿）：默认"自动"不传该参数，由后端按语义
// 可区分度自行优化易混标签；用户切"自定义"才提交 0-1 阈值，后端强制达标
// 差异度阈值步进档位（2026-10-20 定稿，对齐深度聚类类簇数量交互）：自动在最底，
// 上一位 0，步进 0.1，顶到 1；自动=不提交阈值参数（后端不优化、模型结果直出）
const THRESHOLD_LADDER = ['auto', ...Array.from({ length: 11 }, (_, i) => (i / 10).toFixed(1))]
const customDictionaryName = ref('')
const customDictionaryTerms = ref('')
const customDictionaryFile = ref<File | null>(null)
const modes = computed(() => modesFor(props.tool))
const hasResult = computed(() => result.value !== null)
const languageMismatch = computed(() => {
  const value = (result.value as Record<string, unknown> | null)?.language_mismatch
  return typeof value === 'string' ? value : ''
})
const canVisualize = computed(() => supportsVisualization(props.toolId))
const selectedClusterTask = computed(() => clusterTaskOptions.value.find(item => item.id === selectedClusterTaskId.value))
const selectedCollection = computed(() => documentCollectionOptions.value.find(item => item.id === selectedCollectionId.value))
const selectedNerRecord = computed(() => nerHistoryOptions.value.find(item => item.id === selectedNerRecordId.value))
const previewLines = computed<string[]>(() => {
  // 2026-09-11 用户定稿：关系抽取输入=上游 NER 的语境片段/关联上下文
  // （通用实体识别的语境片段、科研/专业领域 NER 的关联上下文，即 entities[].context）。
  // 每条片段独立一行（span 块级化），v-html 外文本插值 \n 不换行的老坑。
  // 2026-11-04 用户定稿：全量逐行展示（容器本身 220px 限高滚动，不再截 5 条）
  const ctxs = selectedNerRecord.value?.contexts || []
  if (ctxs.length) {
    return ctxs.map((c: string, i: number) => `S${i + 1}: ${c}`)
  }
  // 无语境片段的老记录回退 sentence；临时路径不展示
  const s = selectedNerRecord.value?.sentence || ''
  if (s.startsWith('/tmp/') || s.startsWith('/root/') || s.endsWith('.pdf')) {
    const n = selectedNerRecord.value?.entities?.length || 0
    return [`(文件上传的NER记录,含 ${n} 个实体,提交后系统自动读取原文执行依存句法分析与关系抽取)`]
  }
  return s.length > 1000 ? [s.slice(0, 1000) + '…'] : [s]
})

// 依存句法预览:选择上游记录后调后端 GLM 生成真实依存弧
const dependencyPreviewArcs = ref<any[]>([])
const dependencyPreviewLoading = ref(false)
const dependencyPreviewError = ref('')
watch(selectedNerRecordId, async recordId => {
  dependencyPreviewArcs.value = []
  dependencyPreviewError.value = ''
  if (!recordId || props.toolId !== 'relation-extract') return
  dependencyPreviewLoading.value = true
  try {
    const response = await fetch(apiUrl('/api/v1/relation/dependency-preview'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ upstream_entity_record_id: recordId }),
    })
    const data = await response.json()
    if (data.code === 0) {
      dependencyPreviewArcs.value = data.data || []
    } else {
      dependencyPreviewError.value = data.detail || data.message || '依存句法分析失败'
    }
  } catch (error) {
    dependencyPreviewError.value = error instanceof Error ? error.message : '依存句法分析请求失败'
  } finally {
    dependencyPreviewLoading.value = false
  }
}, { immediate: true })
const selectedDictionary = computed(() => savedDictionaryOptions.value.find(item => item.id === selectedDictionaryId.value))
const documentTitleToolIds = new Set(['zh-classify', 'en-classify', 'domain-classify', 'zh-keyword', 'en-keyword', 'rq-detect', 'zh-abstract-move', 'en-abstract-move', 'citation-sentiment', 'citation-intent', 'general-ner', 'research-ner', 'domain-ner', 'relation-extract', 'definition-detect'])
const needsDocumentTitle = computed(() => documentTitleToolIds.has(props.toolId))

// 深度聚类锚点资源已随主题库删除（v3 语步对齐聚类不再使用锚点资源）

const onlineRequestValues = computed<Record<string, unknown>>(() => {
  const values: Record<string, unknown> = { ...supplementalPayload.value }
  // 主文本字段 = 合同 inputs 中第一个非元数据字段(题目/项目名称不是主文本)
  const metadataFields = new Set(['document_title', 'project_name', 'cluster_task_id', 'upstream_ner_record_id'])
  const primaryField = (props.tool.params || []).find(
    ([name]) => !metadataFields.has(name) && !name.includes('.')
  )?.[0] || props.tool.params?.[0]?.[0]

  if (props.toolId === 'relation-extract') {
    values.upstream_ner_record_id = selectedNerRecordId.value
    return values
  }
  if (props.toolId === 'cluster-label') {
    values.cluster_task_id = selectedClusterTaskId.value || null
  }
  if (props.toolId === 'cluster-label') {
    values.cluster_phrase_sets = selectedClusterTask.value?.phraseSets || []
    values.label_length_limit = Number(labelLengthLimit.value)
    values.language_type = labelLanguageType.value
    // 自动档不传 distinctiveness_threshold（不传=后端不优化、模型结果直出），
    // 数值档（0-1，步进 0.1）提交为强制达标阈值
    if (form.threshold !== 'auto') values.distinctiveness_threshold = Number(form.threshold)
    return values
  }
  if (props.toolId === 'deep-cluster') {
    values.scientific_document_texts = mode.value === 'batch'
      ? uploadedFiles.map(item => item.file)
      : docs.map(item => ({ document_id: item.id, text: item.text }))
    values.document_metadata = mode.value === 'batch'
      ? uploadedFiles.map(item => ({ document_id: item.documentId, title: item.title, authors: item.authors, publication_date: item.publicationDate, source: item.source, keywords: item.keywords }))
      : docs.map(({ id: document_id, text: _text, ...metadata }) => ({ document_id, ...metadata }))
    values.cluster_dimension = form.clusterDimension
    values.clustering_algorithm_type = form.algorithm
    values.cluster_count = form.clusterCount === '' ? null : Number(form.clusterCount)
    values.output_format = form.outputFormat
    // 锚点资源必须在此赋值（本分支末尾提前 return，下方通用锚点块执行不到——
    // 2026-09-16 修复：同 citation 题目漏发模式）：上传模式的文件随 multipart 提交
    if (anchorTrainMode.value === 'upload' && anchorTrainFile.value) {
      values.training_samples = anchorTrainFile.value
    }
    return values
  }
  if (props.toolId === 'structured-review') {
    values.topic_or_keywords = form.topic
    if (mode.value === 'collection') {
      values.document_set = { source: 'database', collection_id: selectedCollectionId.value }
      values.document_metadata = { source: 'collection', collection_id: selectedCollectionId.value }
    } else if (mode.value === 'batch') {
      values.document_set = uploadedFiles.map(item => item.file)
      values.document_metadata = supplementalPayload.value.document_metadata instanceof File
        ? supplementalPayload.value.document_metadata
        : uploadedFiles.map(item => ({ document_id: item.documentId, title: item.title, authors: item.authors, publication_date: item.publicationDate, source: item.source, keywords: item.keywords }))
    } else {
      values.document_set = docs.map(item => ({ document_id: item.id, text: item.text }))
      values.document_metadata = docs.map(({ id: document_id, text: _text, ...metadata }) => ({ document_id, ...metadata }))
    }
    return values
  }
  if (props.toolId.startsWith('citation-')) {
    if (mode.value === 'text') {
      // 题目必须在此赋值：本分支末尾提前 return，通用的 document_title 赋值
      // （needsDocumentTitle 分支）执行不到——此前漏发导致弹窗文献列落"当前结果"
      values.document_title = form.documentTitle
      values.scientific_document_full_text = citationSingle.documentText
      // 提交解析出的全部引用句卡片（每条含上下文）；用户增删改过以卡片为准。
      // 句内多引用拆分后同一句多条记录：citation_marker 绑定各自文献编号，
      // citation_sub_span 为该条对应的局部语义子片段（后端意图判定优先采用）
      if (citationCards.length) {
        values.citation_sentence_and_context = citationCards.map(card => ({
          citation_sentence: card.sentence,
          previous_context: card.previousContext,
          next_context: card.nextContext,
          citation_marker: card.marker || undefined,
          citation_sub_span: card.subSpan || undefined,
        }))
      }
    } else if (mode.value === 'batch-text') {
      values.document_title = citationBatchItems.map(item => item.title.trim())
      if (props.toolId === 'citation-sentiment') values.scientific_document_full_text = citationBatchItems.map(item => ({ text: item.documentText }))
      // 参考文献原始条目逐条对位透传（2026-10-19 对齐：每条引用数据的条目原文
      // 与解析出的 citation_metadata 一并提供，同单文本口径）
      if (citationBatchItems.some(item => (item.refsText || '').trim())) {
        values.reference_entries = citationBatchItems.map(item => (item.refsText || '').trim())
      }
      values.citation_metadata = citationBatchItems.map(item => item.metaList.map(entry => ({
        citation_marker: entry.reference_index ? `[${entry.reference_index}]` : '',
        reference_index: entry.reference_index,
        authors: entry.authorsText.split(/[;；,，]/).map(s => s.trim()).filter(Boolean),
        title: entry.title,
        work_name: entry.title,
        publication_year: entry.year,
        year: entry.year,
        venue: entry.venue,
        doi: entry.doi,
      })))
      values.citation_sentence_and_context = citationBatchItems.map(item => ({
        citation_sentence: item.citationSentence,
        previous_context: item.previousContext,
        next_context: item.nextContext,
        citation_marker: item.citationMarker || undefined,
        citation_sub_span: item.subSpan || undefined,
      }))
    } else if (mode.value === 'file') {
      // citation-* 的主字段 citation_sentence_and_context 是结构化数据，不能作
      // 文件上传字段名（后端 /file 按 primary 字段名找不到文件会报「缺少上传
      // 字段」）；文件统一走通用上传字段，PDF 解析与引用句拆分由后端内置链路完成。
      // 2026-10-18：解析完成后前端已自动提取引用句卡片——有卡片时随请求提交
      // （信任卡片路径，输出引用句数=卡片数）；无卡片走后端自动抽取
      values.file = uploadedFiles[0]?.file || null
      if (citationCards.length) {
        values.citation_sentence_and_context = citationCards.map(card => ({
          citation_sentence: card.sentence,
          previous_context: card.previousContext,
          next_context: card.nextContext,
          citation_marker: card.marker || undefined,
          citation_sub_span: card.subSpan || undefined,
        }))
      }
    } else if (mode.value === 'batch') {
      values.files = uploadedFiles.map(item => item.file)
      // 批量文件（2026-10-18 用户定稿：与单文件同体验）：逐文件提取的引用句卡片
      // 按文件顺序对位提交（数组的数组，外层下标=文件序）；无卡片的文件给空数组
      // （后端对该文件走自动抽取兜底）
      const cardToFile = (card: CitationCard) => ({
        citation_sentence: card.sentence,
        previous_context: card.previousContext,
        next_context: card.nextContext,
        citation_marker: card.marker || undefined,
        citation_sub_span: card.subSpan || undefined,
      })
      values.citation_contexts_by_file = uploadedFiles.map(item => (fileCitationCards[item.id] || []).map(cardToFile))
      // 逐文件引用元数据（与文本模式字段同构，按文件顺序对位）
      const metaEntryToPayload = (entry: FileMetaEntry) => ({
        citation_marker: entry.reference_index ? `[${entry.reference_index}]` : '',
        reference_index: entry.reference_index,
        authors: entry.authorsText.split(/[;；,，]/).map(s => s.trim()).filter(Boolean),
        title: entry.title,
        work_name: entry.title,
        publication_year: entry.year,
        year: entry.year,
        venue: entry.venue,
        doi: entry.doi,
      })
      values.citation_metadata_by_file = uploadedFiles.map(item => (fileCitationMeta[item.id]?.entries || []).map(metaEntryToPayload))
      // 逐文件参考文献原始条目（2026-10-19 对齐：各文件解析框粘贴/上传的条目
      // 原文按文件顺序对位，与 citation_metadata_by_file 同口径）
      if (uploadedFiles.some(item => (fileCitationMeta[item.id]?.raw || '').trim())) {
        values.reference_entries_by_file = uploadedFiles.map(item => (fileCitationMeta[item.id]?.raw || '').trim())
      }
    }
    return values
  }

  if (props.toolId === 'fund-move') {
    if (mode.value === 'text') {
      values.project_document_text = form.text
      values.project_name = form.projectName
    } else if (mode.value === 'batch-text') {
      values.project_document_text = batchTexts.map(item => ({ project_name: item.projectName, text: item.text }))
    } else {
      values.project_document_text = mode.value === 'file' ? uploadedFiles[0]?.file || null : uploadedFiles.map(item => item.file)
    }
    return values
  }

  if (primaryField) {
    if (mode.value === 'text') values[primaryField] = form.text
    if (mode.value === 'batch-text') values[primaryField] = batchTexts.map(item => ({
      id: `TEXT${String(item.id).padStart(3, '0')}`,
      ...(needsDocumentTitle.value && item.title.trim() ? { title: item.title.trim() } : {}),
      text: item.text,
    }))
    if (mode.value === 'file') values[primaryField] = uploadedFiles[0]?.file || null
    if (mode.value === 'batch') values[primaryField] = uploadedFiles.map(item => item.file)
  }
  if (props.toolId === 'definition-detect') {
    values.domain_label = form.domain || '自动识别'
    values.output_format_requirement = form.outputFormat
  }
  if (needsDocumentTitle.value && mode.value === 'text') values.document_title = form.documentTitle
  if (needsDocumentTitle.value && mode.value === 'batch-text' && !props.toolId.startsWith('citation-')) values.document_title = batchTexts.map(item => item.title.trim())
  if (props.toolId === 'domain-ner' && form.domain && form.domain !== '自动识别') values.domain = form.domain
  if (props.toolId === 'zh-keyword') {
    // 系统预置模式不携带词典字段（后端 dictionary_usage=null、全部未命中属预期）
    if (!customDictionaryTerms.value.trim() && !customDictionaryFile.value) {
      // 未填词条/未上传词典 → 不提交词典参数（与原"系统预置"等效）
    } else {
      values.custom_dictionary = {
        dictionary_name: customDictionaryName.value,
        weight_boost: Number(weightBoost.value),
        terms: customDictionaryTerms.value.split(/[,，;；\n]/).map(item => item.trim()).filter(Boolean),
        file: customDictionaryFile.value,
      }
    }
  }
  return values
})

// 真实接口接入时直接提交该对象；字段集合由 tooling 中的统一契约锁定。
// __pending_uploads 是"切了上传未选文件"的内部校验标记（提交校验用），不外发；
// __building_uploads 是"分类知识库索引构建中"的内部校验标记（构建未完成拦截
// 提交并提示等待），同样不外发。
const currentRequestPayload = computed(() => {
  const payload = { ...requestPayloadFor(props.tool, mode.value, onlineRequestValues.value) }
  delete payload.__pending_uploads
  delete payload.__building_uploads
  return payload
})

// 批量文本题目重复检测（2026-09-20 问题4b）：重复题目标红框（模仿注册用户名
// 已存在的样式），提交时拦截弹窗报错——弹窗可视化按题目标识文献，重复会导致
// 结果无法对应
const duplicateBatchTitles = computed<Set<string>>(() => {
  const counts = new Map<string, number>()
  batchTexts.forEach(item => {
    const t = item.title.trim()
    if (t) counts.set(t, (counts.get(t) || 0) + 1)
  })
  return new Set([...counts.entries()].filter(([, n]) => n > 1).map(([t]) => t))
})

// 深度聚类「类簇数量」越界判定：最低 1、最大等于输入文献总数（2026-10-12 定稿：
// 4 篇文献最多 4 簇）。上限在步进器上物理拦截（▲ 到顶即灰掉，见 clusterCountMaxHit），
// 此处提示只兜底手动输入等旁路场景。
const clusterCountError = computed(() => {
  if (props.toolId !== 'deep-cluster' || form.clusterCount === '' || form.clusterCount === null) return ''
  const count = Number(form.clusterCount)
  const total = mode.value === 'batch' ? uploadedFiles.length : docs.length
  if (!Number.isInteger(count) || count < 1) return '类簇数量必须是不小于 1 的整数（留空时自动确定）。'
  if (total >= 1 && count > total) return `类簇数量不能超过输入文献数量（当前 ${total} 篇，最大 ${total}）。`
  return ''
})

// 类簇数量已达文献数上限：▲ 按钮直接 disabled（2026-10-12 用户定稿：到了上限
// 不要弹提示，而是根本加不上去）。没有输入（total=0）时不拦，上限未知。
const clusterCountMaxHit = computed(() => {
  if (props.toolId !== 'deep-cluster') return false
  const raw = form.clusterCount
  if (raw === '' || raw === null) return false
  const count = Number(raw)
  const total = mode.value === 'batch' ? uploadedFiles.length : docs.length
  return total >= 1 && Number.isFinite(count) && count >= total
})

// 类簇数量步进（2026-10-09 用户定稿）：「自动确定」（留空）是数值序列的下界档位——
// 从自动确定点 ＋ 进入 1、2、3…；从 1 点 − 退回自动确定；自动确定时 − 禁用。
// 此前是裸 number 输入框，min=1 导致一旦离开自动确定就再也回不去。
const stepClusterCount = (dir: 1 | -1) => {
  if (props.toolId !== 'deep-cluster') return
  const raw = form.clusterCount
  const current = raw === '' || raw === null ? null : Number(raw)
  if (dir > 0) {
    if (clusterCountMaxHit.value) return // 已达文献数上限，键盘 ↑ 同样拦住
    form.clusterCount = String(Math.max(1, (Number.isFinite(current as number) ? (current as number) : 0) + 1))
    return
  }
  if (current === null) return // 自动确定已是下界
  form.clusterCount = current <= 1 ? '' : String(current - 1)
}

// 分类知识库构建中（用户上传中图分类标准后 bge 向量编码未完成）：点「在线测试」
// 弹错误提示拦截（2026-09-19 用户定调：按钮保持可点，点击报错提示等待，
// 构建过程不受影响；进度环到 100% 后即可正常提交）。提示带实时进度，与资源
// 面板的构建进度环同步（2s 轮询刷新）。
const clcBuildingMessage = computed(() => {
  const building = (supplementalPayload.value.__building_uploads as Array<{ key: string, label: string, progress: number }> | undefined) || []
  if (!building.length) return ''
  return `「${building.map(item => item.label).join('、')}」分类知识库正在构建（${building[0].progress}%），请等待构建完成后再测试。`
})

function updateSupplementalPayload(payload: Record<string, unknown>) {
  supplementalPayload.value = payload
}

function handleDictionaryFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0] || null
  if (file && !/\.(json|csv|xlsx|txt)$/i.test(file.name)) {
    showToast(`不支持的文件格式：${file.name}。词典仅支持 JSON、CSV、XLSX、TXT`)
    input.value = ''
    return
  }
  customDictionaryFile.value = file
}

const dictionaryFileInput = ref<HTMLInputElement | null>(null)
function clearCustomDictionary() {
  clearDictionaryFile()
  customDictionaryName.value = ''
  customDictionaryTerms.value = ''
}
function handleDictionaryModeChange() {
  // 切换词典使用方式时清空上一模式遗留,避免旧词典内容残留在请求里
  clearCustomDictionary()
  weightBoost.value = '0.08'
}
function clearDictionaryFile() {
  customDictionaryFile.value = null
  // 同时清空原生 input,否则重选同一文件不触发 change
  if (dictionaryFileInput.value) dictionaryFileInput.value.value = ''
}


function adjustThreshold(direction: 1 | -1) {
  const idx = THRESHOLD_LADDER.indexOf(form.threshold)
  const cur = idx >= 0 ? idx : 0
  const next = Math.min(THRESHOLD_LADDER.length - 1, Math.max(0, cur + direction))
  form.threshold = THRESHOLD_LADDER[next]
}

function adjustWeightBoost(direction: 1 | -1) {
  const current = Number(weightBoost.value)
  const next = Math.min(0.5, Math.max(0, Math.round((current + direction * 0.01) * 100) / 100))
  weightBoost.value = next.toFixed(2)
}
const textInputLabel = computed(() => ({
  'zh-abstract-move': '输入文本',
  'en-abstract-move': '英文科技论文摘要',
} as Record<string, string>)[props.toolId] || '文本')
// 占位提示与标签分开：标签短、占位可以给更具体的引导
// （2026-09-11 用户定稿：各工具输入框背景提示改为对应的输入内容说明）
const textInputPlaceholder = computed(() => ({
  'zh-abstract-move': '中文科技文献摘要文本。',
  'en-abstract-move': '英文科技论文摘要（SCI/EI期刊论文及国际会议论文文本）。',
  'fund-move': '中文基金申请书、立项书、科研项目管理文件文本。',
  'zh-classify': '中文科技文献文本（期刊论文、会议文稿、报告、政策文件）',
  'en-classify': '英文科技文献文本（期刊论文、会议文稿、科研项目摘要）',
  'domain-classify': '领域专业科技文献文本',
  'zh-keyword': '中文科技文献摘要',
  'en-keyword': '英文科研文献摘要',
  'rq-detect': '科技文献文本片段',
  'citation-sentiment': '科技文献全文数据',
  'citation-intent': '引用句文本',
  'definition-detect': '待处理科技文献全文片段',
  'general-ner': '中英文科技文献文本',
  'research-ner': '中英文学术论文摘要、技术报告文本',
  'domain-ner': '专业科研文献文本',
  'deep-cluster': '科技文献文本',
} as Record<string, string>)[props.toolId] || `请输入${textInputLabel.value}`)
const inputModeHint = computed(() => {
  if (props.toolId === 'rq-detect') return '支持单文本、批量文本、单文件、批量文件调用'
  if (props.toolId.startsWith('citation-')) return '支持引用句与上下文、批量结构化引用、单篇全文和批量全文'
  return `支持${modes.value.map(item => props.tool.modeLabels?.[item] || ({ text: '单文本', 'batch-text': '批量文本', file: '单文件', batch: '批量文件', collection: '已有文献集合', 'existing-result': '历史聚类任务' } as Record<string,string>)[item]).join('、')}调用`
})

function mapCollectionItem(item: any) {
  return {
    id: item.id, name: item.name, source: item.description || '数据库文献集',
    documentCount: item.document_count, timeRange: item.time_range || '由文献元数据确定',
    updatedAt: item.updated_at, topicSimilarity: item.topic_similarity,
  }
}

// 展示层时间格式化：ISO 串(2026-09-01T09:15:46.138858+00:00)只保留日期+时分
// （2026-09-01 09:15）。按原字符串字面截断而非 new Date() 本地时区转换，
// 避免时区偏移；传给后端的原始字段不做任何改动。
function formatDateTime(value: unknown): string {
  const text = String(value ?? '').trim()
  if (!text) return '—'
  const match = text.match(/^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/)
  return match ? `${match[1]} ${match[2]}` : text
}

// 结构化综述至少需要 2 篇文献：下拉只保留满足数量的文献集，
// 避免选中后提交才报"至少需要 2 项输入数据"（2026-09-06 门槛由 3 降为 2）。
// 数据源为聚类标签生成任务的簇：每簇一个文献集（簇名/时间/篇数）。
function mapUsableCollections(data: any[]) {
  return (data || [])
    .map((item: any) => ({
      id: item.id,
      name: item.name,
      source: item.source_tool || '聚类标签生成工具',
      documentCount: item.document_count,
      timeRange: String(item.created_at || '').slice(0, 10),
      updatedAt: item.created_at,
      topicSimilarity: item.topic_similarity ?? null,
    }))
    .filter(item => Number(item.documentCount) >= 2)
}

async function loadRuntimeDatabaseOptions() {
  const [dictionaryResponse, collectionResponse, clusterResponse, nerResponse] = await Promise.allSettled([
    listDictionaries(),
    // 指定文献集数据源 = 聚类标签生成任务的簇（簇名/时间/篇数，时间倒序全量）
    listClusterCollections(),
    listCompatibleHistory('cluster-label', 'cluster'),
    listCompatibleHistory('relation-extract', 'entity'),
  ])
  savedDictionaryOptions.value = dictionaryResponse.status === 'fulfilled'
    ? (dictionaryResponse.value.data || [])
        .map((item: any) => ({
          id: item.id, name: item.name, termCount: item.term_count, updatedAt: item.updated_at,
        }))
    : []
  documentCollectionOptions.value = collectionResponse.status === 'fulfilled'
    ? mapUsableCollections(collectionResponse.value.data)
    : []
  clusterTaskOptions.value = clusterResponse.status === 'fulfilled'
    ? (clusterResponse.value.data || []).map((item: any) => ({
        id: item.task_id, name: item.label, dimension: item.dimension || '未记录',
        completedAt: item.created_at, documentCount: item.document_count || 0,
        clusterCount: item.cluster_count || 0,
        phraseSets: (item.phrase_sets || []).map((row: any) => ({ clusterId: row.cluster_id, phrases: row.phrases || [], linked_document_ids: row.linked_document_ids || [] })),
      }))
    : []
  nerHistoryOptions.value = nerResponse.status === 'fulfilled'
    ? (nerResponse.value.data || []).map((item: any) => ({
        id: item.record_id, taskName: item.document_title || item.label,
        nerType: item.tool_id, documentId: item.document_id || '由原记录确定',
        sentenceId: item.sentence_id || '由原记录确定', sentence: item.sentence || '',
        entities: item.entities || [], contexts: (item.contexts?.length ? item.contexts : [...new Set((item.entities || []).map((e: any) => (e.context || '').trim()).filter(Boolean))]), completedAt: item.created_at,
      }))
    : []
  selectedDictionaryId.value = savedDictionaryOptions.value[0]?.id || ''
  selectedCollectionId.value = documentCollectionOptions.value[0]?.id || ''
  selectedClusterTaskId.value = clusterTaskOptions.value[0]?.id || ''
  selectedNerRecordId.value = nerHistoryOptions.value[0]?.id || ''
}

watch(() => props.toolId, () => {
  mode.value = modes.value[0]
  result.value = null
  requestError.value = ''
  dictionaryMode.value = 'custom'
  selectedClusterTaskId.value = ''
  selectedCollectionId.value = ''
  selectedNerRecordId.value = ''
  docs.splice(0)
  batchTexts.splice(0)
  citationBatchItems.splice(0)
  uploadedFiles.splice(0)
  addBatchText()
  addBatchText()
  addCitationBatchItem()
  addCitationBatchItem()
  // 批量文本空白底线（2026-09-11 用户定稿）：与其他批量输入一致，进入即
  // 预置空白卡——深度聚类下限 4 条、结构化综述下限 2 篇
  if (props.toolId === 'deep-cluster') {
    addDoc(); addDoc(); addDoc(); addDoc()
  }
  if (props.toolId === 'structured-review') {
    addDoc()
    addDoc()
  }
  form.projectName = ''
  form.documentTitle = ''
  form.text = ''
  form.batchText = ''
  form.domain = props.toolId === 'domain-classify' ? '' : '自动识别'
  form.topic = ''
  customDictionaryName.value = ''
  customDictionaryTerms.value = ''
  customDictionaryFile.value = null
  void loadRuntimeDatabaseOptions()
}, { immediate: true })

watch(mode, (next, previous) => {
  if (next !== previous && (next === 'file' || next === 'batch')) uploadedFiles.splice(0)
  // 输入方式切换后领域重新选择（2026-11-04 用户定稿）：domain-ner 的专业
  // 领域回到"自动识别"默认——切换后旧领域残留会随请求静默带入，
  // 用户以为按新输入自动判定，实际仍按旧领域执行
  if (next !== previous && props.toolId === 'domain-ner') form.domain = '自动识别'
  // 切换输入模式即清空可选领域术语词典（2026-11-30 用户定稿）：zh-keyword
  // 的用户词典是文本/文件模式独立配置的，切换后残留会随新请求静默生效。
  // clearCustomDictionary 清的是真正生效的三项（名称/术语/文件，进 custom_dictionary
  // 载荷）；selectedDictionaryId/dictionaryMode 已无 UI 消费，重置仅为兜底
  if (next !== previous && props.toolId === 'zh-keyword') {
    clearCustomDictionary()
    selectedDictionaryId.value = ''
    dictionaryMode.value = 'custom'
  }
  // 切换输入模式即清空响应结果（2026-11-30 用户定稿）：旧结果残留让用户
  // 误以为新输入已执行完毕
  if (next !== previous) {
    result.value = null
    requestError.value = ''
  }
  // 切走即清空原输入方式的输入（2026-10-18 用户定稿，适用于全部功能点）：
  // 输入方式互切后旧输入残留，切回时内容还在，容易误以为已带入或误提交。
  // 文本类清正文/题目；文件类清已传文件（含预解析结果）；数据库选择类清选中项
  if (previous === 'text') {
    form.text = ''
    form.documentTitle = ''
    form.projectName = ''
    citationSingle.documentText = ''
  } else if (previous === 'batch-text') {
    batchTexts.splice(0)
    citationBatchItems.splice(0)
    docs.splice(0)
  } else if (previous === 'file' || previous === 'batch') {
    uploadedFiles.splice(0)
    // 文件模式自动提取的引用句卡片随文件一并失效（2026-10-18）
    if (citationCardsAuto) {
      citationCards.splice(0, citationCards.length)
      citationExtractedCount.value = 0
      citationCardsAuto = false
    }
    Object.keys(fileCitationCards).forEach(key => delete fileCitationCards[key])
  } else if (previous === 'collection') {
    selectedCollectionId.value = ''
    selectedClusterTaskId.value = ''
  } else if (previous === 'existing-result') {
    selectedNerRecordId.value = ''
  }
  if (next === 'batch-text' && batchTexts.length === 0) {
    addBatchText()
    addBatchText()
  }
  if (next === 'batch-text' && props.toolId.startsWith('citation-') && citationBatchItems.length === 0) {
    addCitationBatchItem()
    addCitationBatchItem()
  }
  if (next === 'batch-text' && props.toolId === 'structured-review' && docs.length === 0) {
    // 预填同一研究方向（类簇）的示例文献（2026-11-29 用户定稿：批量文本与
    // 指定文献集都是"同一个类簇的多篇文献"写综述，示例须体现这一点）
    const demoDocs = [
      { title: '钙钛矿界面钝化策略', text: '钙钛矿太阳能电池的效率提升是光伏领域的重要方向。本文针对钙钛矿薄膜热降解问题，采用界面钝化策略，引入有机配体抑制离子迁移。实验结果表明器件在85℃老化条件下T80寿命提升至1200小时，效率保持率超过90%。' },
      { title: '钙钛矿缺陷钝化技术', text: '钙钛矿电池的长期稳定性制约产业化发展。本文发展缺陷钝化技术，利用有机盐分子处理薄膜表面。实验表明开路电压提升至1.2V，光电转换效率达到25.8%，为产业化提供了技术支撑。' },
      { title: '钙钛矿组件封装稳定性', text: '钙钛矿组件的户外稳定性是产业化的关键挑战。本文研究封装材料对水氧阻隔的影响，提出复合封装方案。湿热老化1000小时后效率保持90%，展示了良好的商业应用前景。' },
    ]
    demoDocs.forEach(d => { docs.push({ id: `DOC${String(docs.length + 1).padStart(3, '0')}`, title: d.title, authors: '', institutions: '', publication_date: '', source: '', keywords: '', text: d.text }) })
  }
  if (next === 'batch-text' && props.toolId === 'deep-cluster' && docs.length === 0) {
    addDoc(); addDoc(); addDoc(); addDoc()
  }
})

const MAX_BATCH_TEXTS = 20

function addBatchText() {
  if (batchTexts.length >= MAX_BATCH_TEXTS) {
    showToast(`批量文本数量不能超过 ${MAX_BATCH_TEXTS} 条：当前已有 ${batchTexts.length} 条`)
    return
  }
  requestError.value = ''
  batchTexts.push({ id: ++batchItemSequence, projectName: '', title: '', text: '' })
  // 新文本框就地在按钮附近出现，滚动使其可见并聚焦
  nextTick(() => {
    const cards = document.querySelectorAll('.batch-text-item-card')
    const last = cards[cards.length - 1] as HTMLElement | undefined
    last?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    last?.querySelector<HTMLTextAreaElement>('.batch-textarea')?.focus()
  })
}

function removeBatchText(id: number) {
  if (batchTexts.length <= 2) return
  const index = batchTexts.findIndex(item => item.id === id)
  if (index >= 0) batchTexts.splice(index, 1)
}

function addCitationBatchItem() {
  if (citationBatchItems.length >= MAX_BATCH_TEXTS) {
    showToast(`批量引用数据不能超过 ${MAX_BATCH_TEXTS} 条：当前已有 ${citationBatchItems.length} 条`)
    return
  }
  citationBatchItems.push({
    id: ++batchItemSequence,
    title: '',
    documentText: '',
    citationSentence: '',
    previousContext: '',
    nextContext: '',
    citationMarker: '',
    subSpan: '',
    refsText: '',
    metaList: [],
    refsParsing: false,
    refsError: '',
  })
}

function removeCitationBatchItem(id: number) {
  if (citationBatchItems.length <= 2) return
  const index = citationBatchItems.findIndex(item => item.id === id)
  if (index >= 0) citationBatchItems.splice(index, 1)
}

const MAX_BATCH_FILES = 20
function perFileLimitMB() { return 50 }  // 单文件上限统一 50MB（所有功能点）
function handleFileSelection(event: Event, multiple: boolean) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  // 问题3修复（2026-09-20）：无论处理结果如何都清空原生 input 的 value——
  // 此前只在回调时清空，正常路径保留 value 导致"删除后重选同一文件"
  // 不触发 change 事件，只能刷新页面恢复
  input.value = ''
  // 扩展名白名单（2026-09-20 用户定调：选择器切"所有文件"可绕过 accept，
  // 选择路径与拖拽路径同口径校验，不合规弹窗拒绝）
  const allowed = /\.(pdf|docx|txt)$/i
  const rejected = files.filter(file => !allowed.test(file.name))
  if (rejected.length) {
    showToast(`不支持的文件格式：${rejected.map(f => f.name).join('、')}。仅支持 PDF、DOCX、TXT`)
    input.value = ''
    return
  }
  processSelectedFiles(files, multiple)
}

// 拖拽上传：整块上传框都是感应区（原生 file input 只认自己那一小块，
// 表现为"拖放感应范围太小"）；drop 到框内任意位置即等效点击选择。
// accept 只过滤选择器，拖拽会绕过——这里补扩展名过滤
function handleFileDrop(event: DragEvent, multiple: boolean) {
  const dropped = Array.from(event.dataTransfer?.files || [])
  const allowed = /\.(pdf|docx|txt)$/i
  const rejected = dropped.filter(file => !allowed.test(file.name))
  if (rejected.length) {
    showToast(`不支持的文件格式：${rejected.map(f => f.name).join('、')}。仅支持 PDF、DOCX、TXT`)
    return
  }
  processSelectedFiles(dropped.filter(file => allowed.test(file.name)), multiple)
}

// 上传内容体检（2026-09-22 用户定稿：前端选中即弹窗拦病态文件，后端 422 仍是
// 最终权威——SDK/API 直连无前端）：空文件 / 魔数与扩展名不符（改名伪装）/
// 纯空白 txt。选中瞬间本地校验，零网络往返，不合规文件不进上传列表。
const BINARY_MAGICS_FRONT: Array<[string, string]> = [
  ['PK\x03\x04', 'DOCX/压缩包'], ['%PDF', 'PDF'], ['\x89PNG', 'PNG 图片'],
  ['\xFF\xD8\xFF', 'JPEG 图片'], ['GIF8', 'GIF 图片'], ['Rar!', 'RAR 压缩包'],
]
async function validateUploadContent(file: File): Promise<string | null> {
  if (file.size === 0) return `「${file.name}」为空文件（0 字节），请检查文件是否有效`
  const head = new Uint8Array(await file.slice(0, 1024).arrayBuffer())
  const headText = new TextDecoder('latin1').decode(head)
  const ext = file.name.split('.').pop()?.toLowerCase() || ''
  if (ext === 'pdf') {
    if (!headText.includes('%PDF-')) {
      const disguised = BINARY_MAGICS_FRONT.find(([magic]) => headText.startsWith(magic))
      const hint = disguised ? `（实为${disguised[1]}内容，疑似改名伪装）` : ''
      return `「${file.name}」内容与扩展名不符：不是有效的 PDF 文件${hint}，请上传真实格式`
    }
  } else if (ext === 'docx') {
    if (!headText.startsWith('PK\x03\x04')) {
      return `「${file.name}」内容与扩展名不符：不是有效的 DOCX 文件，请上传真实格式`
    }
  } else if (ext === 'txt') {
    const binary = BINARY_MAGICS_FRONT.find(([magic]) => headText.startsWith(magic))
    if (binary) {
      return `「${file.name}」是${binary[1]}文件（与 TXT 扩展名不符），请上传真实格式`
    }
    const sample = await file.slice(0, 65536).text()
    if (!sample.trim()) return `「${file.name}」内容为空或仅空白字符，请检查文件`
  }
  return null
}

async function processSelectedFiles(files: File[], multiple: boolean, reset?: () => void) {
  // 单文件模式：一次只能上传一个文件——拖入多个直接报错，整个拒绝（不静默取第一个）
  if (!multiple && files.length > 1) {
    showToast(`只能同时上传一个文件：本次选择了 ${files.length} 个（${files.slice(0, 3).map(f => f.name).join('、')}${files.length > 3 ? ' 等' : ''}），请只选择一个`)
    return
  }
  if (!multiple) uploadedFiles.splice(0)
  // 客户端即时校验:超限文件/超量批次在选择阶段直接拒绝,不必等后端报错
  const limitMB = perFileLimitMB()
  const oversized = files.filter(file => file.size > limitMB * 1024 * 1024)
  if (oversized.length) {
    showToast(`文件超过大小上限：${oversized.map(f => f.name).join('、')} 单个文件不能超过 ${limitMB}MB`)
    reset?.()
    return
  }
  if (multiple && uploadedFiles.length + files.length > MAX_BATCH_FILES) {
    showToast(`批量文件数量不能超过 ${MAX_BATCH_FILES} 个：当前已选 ${uploadedFiles.length} 个，本次又选择 ${files.length} 个`)
    reset?.()
    return
  }
  // 内容体检：空文件/改名伪装/纯空白在选择阶段本地拒绝（与后端 verify_content_magic 同口径）
  const contentErrors = await Promise.all(files.map(file => validateUploadContent(file)))
  const invalidMsgs = contentErrors.filter((msg): msg is string => !!msg)
  if (invalidMsgs.length) {
    showToast(invalidMsgs.length === 1 ? invalidMsgs[0] : `${invalidMsgs.length} 个文件不合规已拒绝：${invalidMsgs[0]}${invalidMsgs.length > 1 ? ' 等' : ''}`)
    const validFiles = files.filter((_, i) => !contentErrors[i])
    if (!validFiles.length) { reset?.(); return }
    files = validFiles
  }
  requestError.value = ''
  // 问题4a（2026-09-20）：同名文件判重保留首个并弹窗（不允许上传多个同名文件），
  // 不再静默忽略；同批 [f1,f2,f1] → 首个 f1 与 f2 入列，第二个 f1 忽略
  const seenNames = new Set(uploadedFiles.map(item => item.name))
  const dupNames: string[] = []
  const uniqueFiles: File[] = []
  files.forEach(file => {
    if (seenNames.has(file.name)) { dupNames.push(file.name); return }
    seenNames.add(file.name)
    uniqueFiles.push(file)
  })
  if (dupNames.length) {
    showToast(`不允许上传多个同名文件：已保留首个「${[...new Set(dupNames)].join('、')}」，重复项已忽略`)
  }
  files = uniqueFiles
  if (!files.length) return
  files.forEach(file => {
    const duplicate = uploadedFiles.some(item => item.name === file.name && item.size === file.size && item.file.lastModified === file.lastModified)
    if (duplicate) return
    // 引用工具：重传同文件（id 相同）先清旧解析状态（2026-10-19 修复：
    // 移除未走 removeUploadedFile 的路径——如单文件整体替换——旧元数据残留）
    const _fileId = `${file.name}-${file.size}-${file.lastModified}`
    delete fileCitationCards[_fileId]
    delete fileCitationMeta[_fileId]
    const entry: UploadedFileItem = {
      id: _fileId,
      file,
      name: file.name,
      size: file.size,
      type: file.name.split('.').pop()?.toUpperCase() || '文件',
      documentId: `DOC${String(uploadedFiles.length + 1).padStart(3, '0')}`,
      // 题名：深度聚类初始为空（2026-11-09 用户定稿：解析到真实题名才填充，
      // 文件名不算题名）；其余工具维持文件名兜底不变
      title: props.toolId === 'deep-cluster' ? '' : file.name,
      authors: '',
      publicationDate: '',
      source: '',
      keywords: '',
      parseState: 'waiting',
      parseProgress: 0,
    }
    uploadedFiles.push(entry)
    // 上传即解析（并发池调度）：入列即排队，文件→文本前置完成。
    // 必须取 reactive 代理引用（uploadedFiles 内的元素），持原始对象改属性不触发视图更新
    queueParse(uploadedFiles[uploadedFiles.length - 1])
  })
  // 清空原生 file input，否则重选同一文件不触发 change（作用域无 input——
  // 历史遗留游离语句在此抛 ReferenceError，由调用方的 reset 回调负责清空）
}

// 上传即解析：XHR 以获取真实上传进度（fetch 无法跟踪上传字节），上传完进入
// 服务端解析态，完成后保存 parse_id——点「在线测试」只剩功能执行时间。
// 批量文件并发解析（4 路池）：串行 20×45s 不可接受；FastAPI 端点异步天然
// 支持多请求并发，mineru 回退路径由后端 PageBudgetPool 限流保护
const PARSE_CONCURRENCY = 4
let activeParses = 0
const parseQueue: UploadedFileItem[] = []

function queueParse(item: UploadedFileItem) {
  parseQueue.push(item)
  pumpParses()
}

function pumpParses() {
  while (activeParses < PARSE_CONCURRENCY && parseQueue.length) {
    const item = parseQueue.shift()!
    activeParses += 1
    uploadAndParse(item, () => {
      activeParses -= 1
      if (activeParses === 0 && parseQueue.length === 0) resetScanHint()
      pumpParses()
    })
  }
}

// 扫描件慢解析提示（2026-09-08 需求）：PyMuPDF 快路径毫秒级出结果；扫描件/
// 图片型 PDF 会回退 mineru OCR，一篇需数十秒。解析超 5s 仍无结果时提示一次
// （正常文件 95% 在 1.5s 内完成，超时即 mineru 路径高概率），避免用户以为卡死。
let scanHintTimer: ReturnType<typeof setTimeout> | undefined
let scanHintShown = false
function armScanHint() {
  if (scanHintShown || scanHintTimer) return
  scanHintTimer = setTimeout(() => {
    scanHintTimer = undefined
    if (uploadedFiles.some(item => item.parseState === 'uploading' || item.parseState === 'parsing')) {
      scanHintShown = true
      showToast('文档正在结构化解析（多页文档约 10~30 秒/篇，扫描件更久），请耐心等待！')
    }
  }, 5000)
}
function resetScanHint() {
  if (scanHintTimer) { clearTimeout(scanHintTimer); scanHintTimer = undefined }
  scanHintShown = false
}

function uploadAndParse(item: UploadedFileItem, onDone: () => void) {
  item.parseError = ''
  item.netRetries = 0   // 每次进入（新上传/手动重试）重置自动重试预算
  armScanHint()
  // 网络中断反馈与自动重试（2026-09-22 用户定稿）：断网每次给 10 秒等待恢复
  // 窗口，窗口内恢复→当前请求继续；未恢复→自动重试整个上传（重新发起请求），
  // 最多 3 次，耗尽→失败终态；解析阶段同口径。
  // 与「大文件解析慢」的区分：只有浏览器报离线（navigator.onLine=false）、连接
  // 死亡（onerror/status=0）或上传 10 秒零字节进展才判网络中断；连接活着的
  // 解析等待属正常（mineru 大 PDF 数十秒），不受停滞判定，仅保留 15 分钟绝对
  // 上限防挂死。
  const NET_WAIT_MS = 10000
  const NET_MAX_RETRIES = 3
  const startedAt = Date.now()
  let lastActivity = Date.now()
  let watchdog: ReturnType<typeof setInterval> | undefined
  const failNetwork = (reason: string) => {
    if (item.parseState === 'uploading' || item.parseState === 'parsing') {
      item.parseState = 'error'
      item.parseError = reason
      showToast(reason)
      onDone()
    }
  }
  // 断网 10 秒未恢复 → 消耗一次自动重试重新发起整个请求；3 次耗尽 → 失败终态
  const retryOnNetInterrupt = () => {
    if (watchdog) { clearInterval(watchdog); watchdog = undefined }
    if ((item.netRetries || 0) < NET_MAX_RETRIES) {
      item.netRetries = (item.netRetries || 0) + 1
      netToastAt = Date.now()
      showToast(`网络仍未恢复，自动重试上传（第 ${item.netRetries}/${NET_MAX_RETRIES} 次）…`)
      startAttempt()
    } else {
      failNetwork(item.parseState === 'uploading'
        ? `上传失败：网络中断（已自动重试 ${NET_MAX_RETRIES} 次），请检查网络后重新上传`
        : `解析失败：网络中断（已自动重试 ${NET_MAX_RETRIES} 次），请检查网络后重新测试`)
    }
  }
  let interruptSince = 0
  let attemptDead = false   // 当前请求已死（离线期连接被杀），恢复窗口内等复活
  let netToastAt = 0         // 网络类弹窗节流：重试发起瞬间请求秒死会立刻再触发
  // 中断提示，把「第 N/3 次」弹窗毫秒级顶掉——2.5s 内不重复弹网络类提示
  const markInterrupt = () => {
    if (!interruptSince) {
      interruptSince = Date.now()
      if (Date.now() - netToastAt > 2500) {
        netToastAt = Date.now()
        showToast('网络中断，请耐心等待…')
      }
    }
  }
  function startAttempt() {
    item.parseState = 'uploading'
    item.parseProgress = 0
    attemptDead = false
    const xhr = new XMLHttpRequest()
    const form = new FormData()
    form.append('tool_id', props.toolId)
    form.append('files', item.file, item.name)
    xhr.open('POST', apiUrl('/api/v1/files/parse'))
    // 连接死亡：浏览器离线 → 不立即消耗重试（否则离线发请求秒死、3 次毫秒烧
    // 完），交给看门狗 10 秒恢复窗口统一裁决；在线（服务侧死亡）→ 重试无意义
    // 直接按阶段失败
    const dieConnection = () => {
      if (!navigator.onLine) { attemptDead = true; markInterrupt(); return }
      if (watchdog) clearInterval(watchdog)
      failNetwork(item.parseState === 'uploading'
        ? '上传失败：连接错误，请重新上传'
        : '解析失败：连接错误，请重新测试')
    }
    xhr.onerror = dieConnection
    lastActivity = Date.now()
    interruptSince = 0
    watchdog = setInterval(() => {
      if (item.parseState !== 'uploading' && item.parseState !== 'parsing') return
      const offline = !navigator.onLine
      const stalled = item.parseState === 'uploading' && Date.now() - lastActivity > NET_WAIT_MS
      const interrupted = offline || stalled
      if (interrupted && !interruptSince) {
        markInterrupt()
      } else if (!interrupted && interruptSince) {
        interruptSince = 0
        if (attemptDead) {
          // 请求已死但网络在 10 秒窗口内恢复：重发请求，不消耗重试预算
          attemptDead = false
          showToast('网络已恢复，继续上传…')
          if (watchdog) { clearInterval(watchdog); watchdog = undefined }
          startAttempt()
        } else {
          // 恢复反馈（2026-09-22）：不能静默继续，用户需要知道活着
          showToast(item.parseState === 'uploading' ? '网络已恢复，继续上传…' : '网络已恢复，继续等待解析结果…')
        }
      } else if (interrupted && interruptSince && Date.now() - interruptSince >= NET_WAIT_MS) {
        try { xhr.abort() } catch { /* 已结束 */ }
        retryOnNetInterrupt()
      } else if (item.parseState === 'parsing' && Date.now() - startedAt > 15 * 60 * 1000) {
        if (watchdog) clearInterval(watchdog)
        try { xhr.abort() } catch { /* 已结束 */ }
        failNetwork('解析超时（15 分钟），请重新测试')
      }
    }, 1000)
    xhr.upload.onprogress = event => {
      lastActivity = Date.now()
      if (event.lengthComputable) item.parseProgress = Math.max(1, Math.round(event.loaded / event.total * 100))
    }
    xhr.upload.onload = () => { item.parseState = 'parsing' }
    xhr.onload = () => {
      // status=0 = 网络层失败（连接被重置时浏览器以 onload 而非 onerror 收尾、
      // 响应为空）：离线→请求已死但交给看门狗 10 秒恢复窗口（恢复即重发，不
      // 消耗预算；超时消耗一次重试）；在线→服务侧死亡直接失败
      if (xhr.status === 0) {
        if (!navigator.onLine) { attemptDead = true; markInterrupt(); return }
        if (watchdog) clearInterval(watchdog)
        failNetwork(item.parseState === 'uploading'
          ? '上传失败：连接中断，请重新上传'
          : '解析失败：连接中断，请重新测试')
        return
      }
      try {
        const body = JSON.parse(xhr.responseText)
        const row = body?.data?.results?.[0]
        if (body.code === 0 && row) {
          item.parseId = row.parse_id
          item.parsedChars = row.char_count
          item.parsedTitle = row.parsed_title || ''
          item.parsedText = typeof row.text === 'string' ? row.text : ''
          // 自动题名：解析出的论文题名覆盖文件名兜底值（用户可再改）
          if (item.parsedTitle && (!item.title || item.title === item.name)) {
            item.title = item.parsedTitle
          }
          item.parseState = 'done'
          // 深度聚类：文献编号按序自动生成；发表时间不再自动抽取（2026-11-03
          // 用户定稿：全文/解析文本抽到的年份可能是引用文献或基金年度等噪声，
          // 发表时间只认用户自己填写），题名自动覆盖保留
          if (props.toolId === 'deep-cluster') {
            if (!item.documentId) item.documentId = `DOC${String(uploadedFiles.indexOf(item) + 1).padStart(3, '0')}`
          }
          // 引用工具单文件（2026-10-18 用户定稿）：解析完成即自动提取引用句
          // 卡片（无需用户点按钮、不展示文献全文），卡片可核对修改后提交
          if (props.toolId.startsWith('citation-') && mode.value === 'file' && item.parsedText) {
            autoExtractCitationFromText(item.parsedText)
          }
          // 引用工具批量文件（2026-10-18）：每篇解析完成即提取该篇卡片（对位存储）
          if (props.toolId.startsWith('citation-') && mode.value === 'batch' && item.parsedText) {
            fileCitationCards[item.id] = extractCitationCardsFrom(item.parsedText)
            ensureFileMeta(item.id)   // 该文件的引用元数据编辑区状态就位
          }
        } else {
          item.parseState = 'error'
          item.parseError = body?.message || '解析失败'
        }
      } catch {
        item.parseState = 'error'
        // 5xx/代理错误（后端不可用等）：可读文案+弹窗
        item.parseError = xhr.status >= 500 ? '服务暂不可用，请稍后重试' : '解析响应异常'
        showToast(item.parseError)
      }
      if (watchdog) clearInterval(watchdog)
      onDone()
    }
    xhr.send(form)
  }
  startAttempt()
}

function retryParse(item: UploadedFileItem) {
  if (item.parseState === 'uploading' || item.parseState === 'parsing') return
  queueParse(item)
}

function removeUploadedFile(id: string) {
  const index = uploadedFiles.findIndex(item => item.id === id)
  if (index >= 0) uploadedFiles.splice(index, 1)
  delete fileCitationCards[id]   // 引用工具批量文件：卡片随文件移除
  delete fileCitationMeta[id]    // 元数据随文件移除（2026-10-19 修复：此前残留，
}                                // 同文件重传（同名同大小同修改时间→同 id）旧数据复活

function formatFileSize(size: number) {
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`
  return `${(size / 1024 / 1024).toFixed(1)} MB`
}

function addDoc() {
  if (docs.length >= MAX_BATCH_TEXTS) {
    showToast(`文献数量不能超过 ${MAX_BATCH_TEXTS} 篇：当前已有 ${docs.length} 篇`)
    return
  }
  docs.push({
    id: `DOC${String(docs.length + 1).padStart(3, '0')}`,
    title: '', authors: '', institutions: '', publication_date: '', source: '', keywords: '',
    text: '',
  })
}

function hasRequiredValue(value: unknown): boolean {
  if (value instanceof File) return value.size > 0
  if (typeof value === 'string') return value.trim().length > 0
  if (Array.isArray(value)) return value.length > 0 && value.some(hasRequiredValue)
  if (!value || typeof value !== 'object') return false
  const record = value as Record<string, unknown>
  if ('resource_id' in record || 'file' in record) return hasRequiredValue(record.resource_id) || hasRequiredValue(record.file)
  return Object.values(record).some(hasRequiredValue)
}

function requiredResourceError(): string {
  const primaryField = props.tool.params?.[0]?.[0]
  const excluded = new Set([
    primaryField,
    'document_set',
    'document_metadata',
    'domain_scientific_literature_data',
    'cluster_phrase_sets',
  ])
  const row = requirementInputsFor(props.toolId).find(([key, type, status]) =>
    status === 'required'
      && type.includes('resource')
      && !excluded.has(key)
      && !hasRequiredValue(supplementalPayload.value[key]),
  )
  if (row) return `请配置必填资源“${row[3]}”。`
  // 切了"用户上传资源"但尚未选文件：必填资源不能静默回退内置（2026-09-15
  // 用户定调），提交前拦截并指明哪个槽缺文件
  const pending = (supplementalPayload.value.__pending_uploads as Array<{ key: string, label: string }> | undefined) || []
  if (pending.length) {
    return `「${pending.map(item => item.label).join('、')}」已选择用户上传资源，请先上传资源文件（或切回内置）。`
  }
  // 分类知识库索引构建中：点在线测试弹错误提示（2026-09-19 用户定调：按钮
  // 保持可点、点击报错等待且不影响构建过程，而不是带内置/词面检索直接跑）
  if (clcBuildingMessage.value) return clcBuildingMessage.value
  return ''
}

// 智能字符计数（2026-10-12 用户定稿）：中文一字=1，英文/数字一个单词=1。
// 超20字符的连续串按实际长度计（100个"1"算100，不算1）
function smartCount(s: string | undefined | null): number {
  if (!s) return 0
  const cjk = (s.match(/[\u4e00-\u9fff\u3400-\u4dbf\u3000-\u303f\uff00-\uffef]/g) || []).length
  const stripped = s.replace(/[\u4e00-\u9fff\u3400-\u4dbf\u3000-\u303f\uff00-\uffef]/g, ' ')
  const tokens = stripped.match(/[a-zA-Z0-9]+(?:[''\u2019-][a-zA-Z0-9]+)*/g) || []
  let words = 0
  for (const tk of tokens) { words += tk.length > 20 ? tk.length : 1 }
  return cjk + words
}

function validateRequiredInputs(): string {
  // 题目字数校验（2026-10-11 用户定稿：不硬截断，超 50 字点击在线测试时弹窗报错）
  const TITLE_LIMIT = 50
  const titleTooLong = (t: string) => smartCount(t) > TITLE_LIMIT
  if (titleTooLong(form.documentTitle)) {
    return `题目「${form.documentTitle.trim().slice(0, 20)}…」超出 ${TITLE_LIMIT} 字限制（当前 ${form.documentTitle.trim().length} 字），请精简后重试。`
  }
  for (const [idx, item] of batchTexts.entries()) {
    if (titleTooLong(item.title)) {
      return `第 ${idx + 1} 条文本的题目「${item.title.trim().slice(0, 20)}…」超出 ${TITLE_LIMIT} 字限制（当前 ${item.title.trim().length} 字），请精简后重试。`
    }
  }
  for (const [idx, doc] of docs.entries()) {
    if (titleTooLong(doc.title)) {
      return `文献 ${idx + 1} 的题名「${doc.title.trim().slice(0, 20)}…」超出 ${TITLE_LIMIT} 字限制（当前 ${doc.title.trim().length} 字），请精简后重试。`
    }
  }
  if (titleTooLong(form.projectName)) {
    return `项目名称「${form.projectName.trim().slice(0, 20)}…」超出 ${TITLE_LIMIT} 字限制（当前 ${form.projectName.trim().length} 字），请精简后重试。`
  }
  for (const [idx, item] of batchTexts.entries()) {
    if (titleTooLong(item.projectName)) {
      return `第 ${idx + 1} 条的项目名称「${item.projectName.trim().slice(0, 20)}…」超出 ${TITLE_LIMIT} 字限制（当前 ${item.projectName.trim().length} 字），请精简后重试。`
    }
  }
  // 文本字数校验（不截断，超 8000 弹报错）
  const TEXT_LIMIT = 8000
  const textTooLong = (t: string) => smartCount(t) > TEXT_LIMIT
  if (textTooLong(form.text)) {
    return `文本超出 ${TEXT_LIMIT} 字限制（当前 ${smartCount(form.text)} 字），请精简后重试。`
  }
  for (const [idx, item] of batchTexts.entries()) {
    if (textTooLong(item.text)) {
      return `第 ${idx + 1} 条文本超出 ${TEXT_LIMIT} 字限制（当前 ${smartCount(item.text)} 字），请精简后重试。`
    }
  }
  for (const [idx, doc] of docs.entries()) {
    if (textTooLong(doc.text)) {
      return `文献 ${idx + 1} 的文本超出 ${TEXT_LIMIT} 字限制（当前 ${smartCount(doc.text)} 字），请精简后重试。`
    }
  }
  if (textTooLong(citationSingle.documentText)) {
    return `文献文本超出 ${TEXT_LIMIT} 字限制（当前 ${smartCount(citationSingle.documentText)} 字），请精简后重试。`
  }
  if (props.toolId === 'relation-extract') {
    if (!selectedNerRecordId.value) return '请选择一条已完成的命名实体识别记录。'
    // 依存句法预览还在加载中 → 阻止提交（2026-09-11 用户需求：加载完才能点在线测试）
    if (dependencyPreviewLoading.value) return '依存句法分析尚在加载中，请等待完成后提交。'
    // 预览加载失败（网络/后端异常）→ 也要提示，不能静默提交
    if (dependencyPreviewError.value) return `依存句法分析预览不可用：${dependencyPreviewError.value}。请重新选择记录或稍后重试。`
  }

  // 批量文件：提交时最少 2 个（深度聚类按后端契约最少 4 个），不足给小弹窗提示
  if (mode.value === 'batch' && props.toolId !== 'relation-extract') {
    const minimum = props.toolId === 'deep-cluster' ? 4 : 2
    if (uploadedFiles.length < minimum) {
      return `批量文件至少需要 ${minimum} 个（当前 ${uploadedFiles.length} 个）。`
    }
  }
  // 上传即解析：文件必须全部解析完成才能提交（点测试后只剩功能执行时间）
  if ((mode.value === 'file' || mode.value === 'batch') && uploadedFiles.length) {
    const pending = uploadedFiles.filter(item => item.parseState === 'uploading' || item.parseState === 'parsing' || item.parseState === 'waiting')
    const failed = uploadedFiles.filter(item => item.parseState === 'error')
    if (pending.length) return `仍有 ${pending.length} 个文件在解析中，请等待解析完成后再测试。`
    if (failed.length) return `${failed.length} 个文件解析失败（${failed[0].name}${failed.length > 1 ? ' 等' : ''}），请点击重试或移除后再测试。`
  }

  if (props.toolId === 'cluster-label') {
    if (!selectedClusterTaskId.value || !selectedClusterTask.value) return '请选择一项已完成的深度聚类任务。'
    if (!selectedClusterTask.value.phraseSets?.length) return '所选深度聚类任务没有可用的候选类目集合。'
    return ''
  }

  if (props.toolId === 'fund-move') {
    if (mode.value === 'text' && !form.projectName.trim()) return '请输入项目名称。'
    if (mode.value === 'batch-text') {
      const noNameIndex = batchTexts.findIndex(item => !item.projectName.trim())
      if (noNameIndex >= 0) return `请输入第 ${noNameIndex + 1} 条文本的项目名称。`
    }
  }

  if (props.toolId === 'deep-cluster') {
    if (!form.clusterDimension) return '请选择聚类维度。'
    if (mode.value === 'batch-text') {
      if (docs.length < 4) return '深度聚类至少需要4篇科技文献文本。'
      const invalidIndex = docs.findIndex(item => !item.id.trim() || !item.title.trim() || !item.text.trim())
      if (invalidIndex >= 0) {
        const doc = docs[invalidIndex]
        const missing = [
          ...(!doc.id.trim() ? ['文献编号'] : []),
          ...(!doc.title.trim() ? ['题名'] : []),
          ...(!doc.text.trim() ? ['文本'] : []),
        ]
        return `文本${invalidIndex + 1}还缺少：${missing.join('、')}（均在每条文本卡片内），请补全后再测试。`
      }
    } else {
      if (uploadedFiles.length < 4) return '深度聚类至少需要上传4个文献文件。'
      const invalidIndex = uploadedFiles.findIndex(item => !item.documentId.trim() || !item.title.trim())
      if (invalidIndex >= 0) return `请完整填写文件${invalidIndex + 1}的文献编号和题名。`
    }
    // 类簇数量约束：最低 1、最大必须小于输入文献数（留空=自动确定）。
    // 越界时同时禁用提交按钮（见 clusterCountError），提交前此处再兜底拦截。
    if (clusterCountError.value) return clusterCountError.value
    return ''
  }

  if (props.toolId === 'structured-review') {
    if (!form.topic.trim()) return '请输入研究主题或关键词。'
    if (mode.value === 'collection') return selectedCollectionId.value ? '' : '请选择指定文献集。'
    if (mode.value === 'batch-text') {
      if (docs.length < 2) return '结构化自动综述至少需要2篇文献文本。'
      const invalidIndex = docs.findIndex(item => !item.id.trim() || !item.title.trim() || !item.text.trim())
      if (invalidIndex >= 0) {
        const doc = docs[invalidIndex]
        const missing = [
          ...(!doc.id.trim() ? ['文献编号'] : []),
          ...(!doc.title.trim() ? ['题名'] : []),
          ...(!doc.text.trim() ? ['文本'] : []),
        ]
        return `文献${invalidIndex + 1}还缺少：${missing.join('、')}，请补全后再测试。`
      }
      return ''
    }
    return uploadedFiles.length >= 2 ? '' : '结构化自动综述至少需要上传2个文献文件。'
  }

  if (props.toolId.startsWith('citation-')) {
    if (mode.value === 'text') {
      if (!form.documentTitle.trim()) return '请输入题目（必填，用于标识响应结果及可视化弹窗中的当前文献）。'
      if (!citationSingle.documentText.trim()) return '请输入文献文本。'
      if (!citationCards.length) return '未解析出引用句：文献文本中未发现引用标记（如 [1]、[2,3]），可点击「从文献文本自动提取」或手动添加引用句。'
      const invalidCard = citationCards.find(card => !card.sentence.trim() || !card.previousContext.trim() || !card.nextContext.trim())
      if (invalidCard) return '存在引用句卡片未填写完整（引用句、上文、下文均需填写）。'
    } else if (mode.value === 'batch-text') {
      if (citationBatchItems.length < 2) return '批量引用数据至少需要 2 条。'
      const noTitleIndex = citationBatchItems.findIndex(item => !item.title.trim())
      if (noTitleIndex >= 0) return `请输入引用数据${noTitleIndex + 1}的题目（必填，用于标识每条响应结果及可视化弹窗中的文献）。`
      const invalidIndex = citationBatchItems.findIndex(item =>
        !item.documentText.trim()
          || !item.citationSentence.trim()
          || !item.previousContext.trim()
          || !item.nextContext.trim(),
      )
      if (invalidIndex >= 0) return `请完整填写引用数据${invalidIndex + 1}的必填内容。`
      const metadata = supplementalPayload.value.citation_metadata
      if (typeof metadata === 'string' && metadata.trim()) return '批量参考文献元数据必须是合法的 JSON 数组，或改为上传元数据文件。'
      // 被引文献元数据选填（2026-09-15 用户定调）：不填不拦截提交，引擎降级；
      // 填了作为意图/情感判定的辅助因素
    } else if (mode.value === 'file' && !uploadedFiles.length) return '请选择一个文献文件。'
    else if (mode.value === 'batch' && !uploadedFiles.length) return '请至少上传一个文献文件。'
    return requiredResourceError()
  }

  if (mode.value === 'text' && !form.text.trim()) return `请输入${textInputLabel.value}。`
  if (mode.value === 'batch-text') {
    if (batchTexts.length < 2) return '批量文本至少需要 2 条。'
    // 题目校验只对有题目输入框的工具（needsDocumentTitle）生效（见下方条件块）——
    // 此前无条件校验把 fund-move 卡死：其卡片只有项目名称+文本（无题目框），
    // 题目恒空，永远提示"请输入文本N的题目"无法测试（2026-09-20 用户反馈）
    const invalidIndex = batchTexts.findIndex(item => !item.text.trim())
    if (invalidIndex >= 0) return `请输入文本${invalidIndex + 1}的内容。`
    // 题目重复拦截（2026-09-20 问题4b）：同名题目使弹窗文献无法区分
    if (duplicateBatchTitles.value.size) {
      return `题目重复：${[...duplicateBatchTitles.value].slice(0, 3).join('、')}——每条文本的题目必须唯一（红框标出）。`
    }
  }
  // 题目必填:弹窗可视化按题目/文件名标识当前文献,文本输入必须提供题目(文件模式由文件名兜底)
  if (needsDocumentTitle.value && mode.value === 'text' && !form.documentTitle.trim()) {
    return '请输入题目（必填，用于标识响应结果及可视化弹窗中的当前文献）。'
  }
  if (needsDocumentTitle.value && mode.value === 'batch-text' && !props.toolId.startsWith('citation-')) {
    const noTitleIndex = batchTexts.findIndex(item => !item.title.trim())
    if (noTitleIndex >= 0) return `请输入文本${noTitleIndex + 1}的题目（必填，用于标识每条响应结果及可视化弹窗中的文献）。`
  }
  if (mode.value === 'file' && !uploadedFiles.length) return '请选择一个文件。'
  if (mode.value === 'batch' && !uploadedFiles.length) return '请至少上传一个文件。'

  // zh-keyword 词典为可选资源（2026-10-15 与资源直传改造同口径）：未填词条且未选
  // 文件 → 提交时不带词典参数（见 currentRequestPayload 的跳过逻辑），不再拦截
  return requiredResourceError()
}

// 批量等待期实时进度（2026-09-09 需求）：respond-async 提交 + 轮询逐篇完成状态/耗时
interface RunProgressItem { index: number; file_name: string; status: string; elapsed_ms: number }
const runProgress = ref<null | {
  total: number; success_count: number; failed_count: number; elapsed: string; items: RunProgressItem[]
}>(null)
const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms))

async function runBatchWithProgress(endpoint: string, payload: Record<string, unknown>) {
  const inputType = mode.value === 'batch' ? 'files' : 'texts'
  // Prefer: respond-async → 后端 202 立即返回 task_id，逐篇执行状态落库可轮询
  const accepted = await executeToolRequest(endpoint, mode.value, payload, {
    headers: { Prefer: 'respond-async' },
  })
  const taskId = (accepted as Record<string, unknown> | null)?.data
    ? ((accepted as { data: { task_id?: string } }).data.task_id)
    : undefined
  if (!taskId) return accepted // 某些路径同步完成（如立即失败），直接用返回体
  const startedAt = Date.now()
  let terminal = false
  let pollingFailures = 0
  while (!terminal) {
    await sleep(1500)
    try {
      const res = await fetch(apiUrl(`/api/v1/tasks/${taskId}/progress`), { headers: { Accept: 'application/json' } })
      const body = await res.json()
      const data = body?.data
      if (data) {
        runProgress.value = {
          total: data.total ?? 0,
          success_count: data.success_count ?? 0,
          failed_count: data.failed_count ?? 0,
          elapsed: ((Date.now() - startedAt) / 1000).toFixed(0),
          items: Array.isArray(data.items) ? data.items : [],
        }
        if (['succeeded', 'partial_failed', 'failed', 'cancelled'].includes(String(data.status))) terminal = true
      }
      pollingFailures = 0
    } catch {
      pollingFailures += 1 // 轮询瞬时网络错误容忍，连续 10 次才放弃
      if (pollingFailures >= 10) throw new Error('进度查询连续失败，请检查后端服务')
    }
    if (Date.now() - startedAt > 15 * 60 * 1000) throw new Error('任务超时（15 分钟）未完成')
  }
  const finalRes = await fetch(
    apiUrl(`/api/v1/tasks/${taskId}/vue-result?tool_id=${encodeURIComponent(props.toolId)}&input_type=${inputType}`),
    { headers: { Accept: 'application/json' } },
  )
  const finalBody = await finalRes.json()
  if (!finalRes.ok || Number(finalBody?.code || 0) !== 0) {
    const detail = finalBody?.detail || finalBody?.message || `HTTP ${finalRes.status}`
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail))
  }
  return finalBody
}

// 在线测试提交的网络中断重试（2026-09-22 用户定稿，与上传同口径）：
// 断网每次给 10 秒恢复窗口——窗口内恢复→免罚自动重新提交；未恢复→自动重试
// （第 N/3 次）；3 次耗尽→「测试失败」终态显示在响应区。连接活着的正常慢
// 响应（深度聚类/批量可跑数分钟）不算中断，只有负面信号（浏览器离线/网络
// 层错误 TypeError/status=0）才触发；服务侧死亡（在线时连接错误/5xx）不重试。
const SUBMIT_NET_WAIT_MS = 10000
const SUBMIT_NET_MAX_RETRIES = 3
let submitNetRetries = 0
let submitNetToastAt = 0
function submitNetToast() {
  if (Date.now() - submitNetToastAt > 2500) {
    submitNetToastAt = Date.now()
    showToast('网络中断，请耐心等待…')
  }
}
async function submitWithNetRetry<T>(doRequest: (signal: AbortSignal) => Promise<T>): Promise<T> {
  submitNetRetries = 0
  for (;;) {
    // 飞行中看门狗（2026-09-22 用户实测缺口：请求等响应期间断网无任何提示——
    // 重试逻辑此前只在请求失败后触发，fetch 挂起时无人监测离线）：离线即弹
    // 耐心提示；持续 10 秒 → 外部中止挂起的请求 → 走失败重试链；窗口内恢复
    // → 恢复提示，请求继续等（连接未死则正常返回）
    const ctrl = new AbortController()
    let interruptSince = 0
    const watchdog = setInterval(() => {
      if (!navigator.onLine) {
        if (!interruptSince) {
          interruptSince = Date.now()
          submitNetToast()
        } else if (Date.now() - interruptSince >= SUBMIT_NET_WAIT_MS) {
          ctrl.abort()   // 挂死连接不等到 15 分钟超时，按网络中断处理
        }
      } else if (interruptSince) {
        interruptSince = 0
        showToast('网络已恢复，继续等待测试结果…')
      }
    }, 1000)
    try {
      return await doRequest(ctrl.signal)
    } catch (error) {
      const isNetError = !navigator.onLine || error instanceof TypeError
        || (error instanceof ApiRequestError && error.status === 0)
      if (!isNetError) throw error   // 业务错误/超时/服务侧死亡：原样抛出
      submitNetToast()
      // 10 秒恢复窗口：期间恢复→免罚重发；未恢复→消耗一次重试再发
      const deadline = Date.now() + SUBMIT_NET_WAIT_MS
      let recovered = false
      while (Date.now() < deadline) {
        await new Promise(resolve => setTimeout(resolve, 1000))
        if (navigator.onLine) { recovered = true; break }
      }
      if (recovered) {
        showToast('网络已恢复，自动重新提交测试…')
        continue
      }
      if (submitNetRetries >= SUBMIT_NET_MAX_RETRIES) {
        throw new ApiRequestError(
          `网络中断（已自动重试 ${SUBMIT_NET_MAX_RETRIES} 次），请检查网络后重新测试`, 0, null)
      }
      submitNetRetries += 1
      submitNetToastAt = Date.now()
      showToast(`网络仍未恢复，自动重试测试（第 ${submitNetRetries}/${SUBMIT_NET_MAX_RETRIES} 次）…`)
    } finally {
      clearInterval(watchdog)
    }
  }
}

async function run() {
  const validationError = validateRequiredInputs()
  if (validationError) {
    result.value = null
    showToast(validationError)
    running.value = false
    return
  }
  running.value = true
  result.value = null
  requestError.value = ''
  runProgress.value = null
  try {
    // 预解析提交：文件模式全部解析完成时，剥离文件本体、只带 parse_id——
    // 点测试后的耗时只剩功能执行（解析已在上传动作完成）
    let payload: Record<string, unknown> = currentRequestPayload.value
    if ((mode.value === 'file' || mode.value === 'batch') && uploadedFiles.length
        && uploadedFiles.every(item => item.parseState === 'done')) {
      payload = { ...payload, preparsed: JSON.stringify(uploadedFiles.map(item => item.parseId)) }
      // 只剥主文献文件（预解析已用 parse_id 替代）：主文本字段或文献集 document_set。
      // 2026-09-14 修复：此前无差别删除所有 File 值——用户上传的资源文件
      // （clc_labeled_data 等）也是 File，被误删后请求不带资源、按内置执行
      const _metadataFields = new Set(['document_title', 'project_name', 'cluster_task_id', 'upstream_ner_record_id'])
      const _primaryKey = (props.tool.params || []).find(
        ([name]: [string]) => !_metadataFields.has(name) && !name.includes('.'))?.[0]
        || props.tool.params?.[0]?.[0]
      for (const [key, value] of Object.entries(payload)) {
        if (key !== _primaryKey && key !== 'document_set') continue
        if (value instanceof File || (Array.isArray(value) && value.length && value.every(x => x instanceof File))) {
          delete payload[key]
        }
      }
    }
    // 批量（文件≥2 / 批量文本≥2）走异步任务+实时进度；单篇保持同步直返
    const batchCount = mode.value === 'batch' ? uploadedFiles.length : mode.value === 'batch-text' ? docs.length : 1
    const useAsyncProgress = batchCount >= 2 && !['deep-cluster', 'cluster-label', 'structured-review'].includes(props.toolId)
    result.value = useAsyncProgress
      ? await submitWithNetRetry((_signal) => runBatchWithProgress(endpointFor(props.tool, mode.value), payload))
      : await submitWithNetRetry((signal) => executeToolRequest(endpointFor(props.tool, mode.value), mode.value, payload, { signal }))
    // 引用工具文件模式：PDF 解析成功但未检测到引用标记时引擎返回空结果，
    // 给出业务提示（后端不报参数错误），避免用户只看到空列表
    if (props.toolId.startsWith('citation-') && (mode.value === 'file' || mode.value === 'batch')) {
      const data = (result.value as Record<string, unknown> | null)?.data as Record<string, unknown> | undefined
      const rows = (data?.citation_intent_results ?? data?.citation_sentiment_results ?? data?.results) as unknown
      if (Array.isArray(rows) && !rows.length) {
        requestError.value = `PDF解析完成，未检测到文中引用标记，无法执行${props.toolId === 'citation-intent' ? '引用意图' : '引用情感'}识别。请确认文献正文含 [n] 形式引用标记后重试。`
      }
    }
  } catch (error) {
    const message = error instanceof ApiRequestError
      ? error.message
      : error instanceof Error ? error.message : '接口请求失败，请检查 FastAPI 服务和网络连接。'
    // 顶部小弹窗呈现（2026-11-07 用户定稿）：与"网络中断"同款 toast 样式
    // ——但 toast 数秒自动消失（2026-12-01 用户实测语言不匹配 42201：切去
    // 看后端日志再回来弹窗已闪过，以为没有任何提醒）。业务错误（4xx/5xx
    // 且非本地 408 超时）补一道持久显示：响应结果面板内常驻错误文案，
    // 随时回看；网络类瞬时错误维持原口径——面板保持占位可直接重试
    showToast(`在线测试失败：${message}`)
    requestError.value = (error instanceof ApiRequestError
      && error.status >= 400 && error.status !== 408)
      ? `测试失败：${message}`
      : ''
  } finally {
    running.value = false
    runProgress.value = null
  }
}
function clearResult() { result.value = null; requestError.value = '' }
// 结果框复制反馈：与调用示例/响应示例代码块一致的按钮本地状态切换
const resultCopied = ref(false)
let resultCopyTimer: ReturnType<typeof setTimeout> | undefined
async function copyResult() {
  if (!result.value) return
  try {
    await copyText(pretty(result.value))
    resultCopied.value = true
    clearTimeout(resultCopyTimer)
    resultCopyTimer = setTimeout(() => { resultCopied.value = false }, 1200)
  } catch { resultCopied.value = false }
}
// 研究问题识别下载文本报告（2026-09-20 用户定调：文本格式要求即下载结构——
// 纯文本=顺序清单，章节结构文本=按溯源章节分组，JSON=默认 JSON 下载）
function rqResultAsText(data: Record<string, unknown> | undefined, bySection: boolean): string {
  const sentences = (data?.research_question_sentences as Array<Record<string, unknown>>) || []
  const structured = (data?.structured_research_questions as Array<Record<string, unknown>>) || []
  const title = String((data?.document as Record<string, unknown>)?.title || '研究问题识别结果')
  const lines: string[] = [title, '='.repeat(title.length), '']
  if (!sentences.length) { lines.push('（未识别出研究问题）'); return lines.join('\n') }
  // 分组有效性预检（2026-09-20 用户反馈：无章节标题的输入选"章节结构文本"下载
  // 出现单个"■ 摘要"伪分组）——只有一个分组时退化为顺序清单，不装模作样分组
  let sectionGroups: Map<string, Array<{ s: Record<string, unknown>; st: Record<string, unknown> }>> | null = null
  if (bySection) {
    sectionGroups = new Map()
    sentences.forEach((s, i) => {
      const sec = ((s.source_sections as string[]) || ['未定位章节']).join(' / ')
      if (!sectionGroups!.has(sec)) sectionGroups!.set(sec, [])
      sectionGroups!.get(sec)!.push({ s, st: (structured[i] || {}) as Record<string, unknown> })
    })
    if (sectionGroups.size <= 1) sectionGroups = null
  }
  if (!sectionGroups) {
    sentences.forEach((s, i) => {
      const st = structured[i] || {}
      lines.push(`【问题${i + 1}】${s.sentence || s.text}`)
      lines.push(`  规范化问题：${st.normalized_question || '—'}`)
      lines.push(`  类型：${st.question_type || '—'} | 研究对象：${st.research_object || '—'} | 置信度：${s.confidence ?? '—'}`)
      const cons = (st.constraints as string[]) || []
      if (cons.length) lines.push(`  约束条件：${cons.join('、')}`)
      lines.push('')
    })
    return lines.join('\n')
  }
  for (const [sec, items] of sectionGroups) {
    lines.push(`■ ${sec}`, '')
    items.forEach(({ s, st }, j) => {
      lines.push(`  ${j + 1}. ${s.sentence || s.text}`)
      lines.push(`     规范化问题：${st.normalized_question || '—'}（置信度 ${s.confidence ?? '—'}）`)
    })
    lines.push('')
  }
  return lines.join('\n')
}

// 摘要语步识别（中/英）：下载结果格式菜单（2026-10-11 用户需求）。中文含 SQL 选项，英文 JSON/CSV。
// 数据源 = 响应 moves 数组（与响应结果、可视化弹窗同一份数据，字段三者一致）；
// CSV=弹窗五要素每语步一行；数据库=SQL 插入语句（.sql，DBA 可直接执行导入，
// 含幂等建表模板+单引号转义+start_pos/end_pos 避保留字）；JSON=完整响应。
const downloadMenuOpen = ref(false)
function toggleDownloadMenu() {
  // 概念定义句识别（2026-10-14 定稿）：下载结果不弹格式菜单，直接按请求参数
  // 「输出格式要求」的当前选择输出——JSON→完整响应 / CSV→csv / 数据库写入结构→SQL
  // （须在通用白名单判断之前，否则会先被下方的 downloadResult 直落 JSON）
  if (props.toolId === 'definition-detect') {
    if (form.outputFormat === 'CSV') { downloadDefinitionCsv(); return }
    if (form.outputFormat === '数据库写入结构') { downloadDefinitionSql(); return }
    downloadResult(); return
  }
  if (props.toolId === 'relation-extract') {
    // 实体关系识别（2026-10-19 需求）：JSON / RDF 两种格式
    downloadMenuOpen.value = !downloadMenuOpen.value
    return
  }
  if (!['zh-abstract-move', 'en-abstract-move', 'zh-classify', 'en-classify', 'zh-keyword', 'en-keyword', 'citation-sentiment', 'general-ner'].includes(props.toolId)) { downloadResult(); return }   // 其他工具行为不变
  downloadMenuOpen.value = !downloadMenuOpen.value
}
function csvCell(value: unknown) {
  const s = String(value ?? '')
  return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s
}
// 下载取数：批量（批量文本/批量文件）响应是 batch_id 信封（results[] 包每篇
// result），专用 CSV/SQL 此前只读 data.moves 等顶层键 → 批量下载只剩表头
// （2026-10-18 用户反馈"CSV 没有内容"根因）。统一解包成逐篇记录，单篇即 [data]
function downloadResultRecords(): Array<Record<string, unknown>> {
  const data = (result.value as Record<string, unknown>)?.data as Record<string, unknown> | undefined
  if (!data) return []
  if (Array.isArray(data.results)) {
    return (data.results as Array<Record<string, unknown>>)
      .map(item => {
        const rec = (item?.result && typeof item.result === 'object' ? item.result : item) as Record<string, unknown>
        // 信封条目带 source.title（在线测试每篇题目），结果缺 document_title 时补上
        if (rec && rec.document_title == null) {
          const t = (item?.source as Record<string, unknown> | undefined)?.title
          if (typeof t === 'string' && t.trim()) rec.document_title = t
        }
        return rec
      })
      .filter(rec => rec && typeof rec === 'object')
  }
  return [data]
}
function recordTitle(rec: Record<string, unknown>): string {
  return String(rec.document_title
    ?? (rec.document as Record<string, unknown> | undefined)?.title
    ?? form.documentTitle
    ?? '')
}
function downloadAbstractMoveCsv() {
  const moves = downloadResultRecords().flatMap(rec =>
    ((rec.moves as Array<Record<string, unknown>>) || [])
      .filter(m => m && m.text)
      .map(m => [recordTitle(rec), m.label, `${m.start ?? ''}-${m.end ?? ''}`, m.text, m.confidence ?? '']))
  const lines = [
    ['文献题名', '语步类别', '句子位置', '原文片段', '置信度评分'].map(csvCell).join(','),
    ...moves.map(row => row.map(csvCell).join(',')),
  ]
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}
function downloadClassificationCsv() {
  // 分类结果：classifications 数组（每条含 clc_code/category_name/label/confidence/role；
  // zh 用 category_name，en 用 label，两者兼容）。列与可视化弹窗对齐（2026-10-15
  // 用户定稿：下载要完整记录弹窗输出字段）——补分类路径、领域标签，en 补跨语言映射对。
  // 2026-10-18：改走 downloadResultRecords，批量信封逐篇解包（此前批量只剩表头）
  const isEn = props.toolId === 'en-classify'
  const pathOf = (c: Record<string, unknown>) => Array.isArray(c.classification_path)
    ? (c.classification_path as unknown[]).join(' > ') : String(c.classification_path || '')
  const header = ['文献题名', '角色', '中图分类号', '分类名称', '分类路径', '置信度',
    ...(isEn ? ['跨语言类目映射'] : []), '领域标签']
  const lines = [
    header.map(csvCell).join(','),
    ...downloadResultRecords().flatMap(rec => {
      const cls = ((rec.classifications as Array<Record<string, unknown>>) || []).filter(c => c && c.clc_code)
      const domainLabels = (rec.domain_labels as Array<Record<string, unknown>>) || []
      const clm = (rec.cross_language_mapping || {}) as Record<string, unknown>
      const pairOf = (rowIndex: number) => {
        const pair = ((rowIndex > 0 ? clm.secondary : clm) || {}) as Record<string, unknown>
        const s = String(pair.source_term || '').trim(); const z = String(pair.zh_term || '').trim()
        return s && z ? `${s}—${z}` : ''
      }
      return cls.map((c, rowIndex) => [
        recordTitle(rec),
        String(c.role || 'main') === 'secondary' || rowIndex > 0 ? '次分类' : '主分类',
        String(c.clc_code || ''),
        String(c.category_name || c.label || ''),
        pathOf(c),
        String(c.confidence ?? ''),
        ...(isEn ? [pairOf(rowIndex)] : []),
        (() => { const l = domainLabels[rowIndex] as unknown; return l == null ? '' : String((l as Record<string, unknown>).label || (l as Record<string, unknown>).name || l) })(),
      ].map(csvCell).join(','))
    }),
  ]
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

// 英文科技文献分类：XML（结构化分类结果）——文档信息 + 主/次分类（含路径）+ 领域标签
// 2026-10-18：批量信封逐篇解包（每篇一个 document 节点）
function downloadClassificationXml() {
  const escXml = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
  const pathOf = (c: Record<string, unknown>) => {
    const p = c.classification_path
    return Array.isArray(p) ? p.join(' > ') : String(p || '')
  }
  const docs = downloadResultRecords().map(rec => {
    const cls = ((rec.classifications as Array<Record<string, unknown>>) || []).filter(c => c && c.clc_code)
    const domainList = (rec.domain_labels as Array<Record<string, unknown>>) || []
    const items = cls.map((c, i) => `    <classification id="${i + 1}" role="${c.role === 'secondary' ? 'secondary' : 'primary'}">
      <clc_code>${escXml(String(c.clc_code || ''))}</clc_code>
      <name>${escXml(String(c.category_name || c.label || ''))}</name>
      <confidence>${c.confidence ?? ''}</confidence>
      <path>${escXml(pathOf(c))}</path>
    </classification>`).join('\n')
    const domains = domainList
      .map(d => `    <domain confidence="${d.confidence ?? ''}">${escXml(String(d.label || d.name || ''))}</domain>`).join('\n')
    return `  <document>
    <title>${escXml(recordTitle(rec))}</title>
    <is_interdisciplinary>${rec.is_interdisciplinary === true ? 'true' : 'false'}</is_interdisciplinary>
    <classifications count="${cls.length}">
${items}
    </classifications>
    <domain_labels count="${domainList.length}">
${domains}
    </domain_labels>
  </document>`
  })
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<classificationResult>
${docs.join('\n')}
</classificationResult>`
  const blob = new Blob(['﻿' + xml], { type: 'application/xml;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.xml`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadKeywordCsv() {
  // 列与可视化弹窗对齐（2026-10-15）：中文=排序/关键词/置信度/词典命中/权重变化；
  // 英文=排序/关键词/规范化形式/置信度/科研分类标签。2026-10-18：批量信封逐篇解包
  const isEn = props.toolId === 'en-keyword'
  const header = isEn
    ? ['文献题名', '排序', '关键词/主题短语', '规范化形式', '置信度', '科研分类标签']
    : ['文献题名', '排序', '关键词/短语', '置信度', '词典命中', '权重变化']
  const lines = [
    header.map(csvCell).join(','),
    ...downloadResultRecords().flatMap(rec =>
      ((rec.keywords as Array<Record<string, unknown>>) || [])
        .filter(k => k && (k.keyword || k.term))
        .map((k, index) => {
          if (isEn) {
            const mapping = (k.classification_mapping || {}) as Record<string, unknown>
            return [recordTitle(rec),
              String(k.rank ?? index + 1),
              String(k.term || k.keyword || ''),
              String(k.normalized_term || ''),
              String(k.prob ?? k.confidence ?? ''),
              Object.keys(mapping).length ? `${mapping.code || ''} ${mapping.label || ''}`.trim() : '未映射'].map(csvCell).join(',')
          }
          return [recordTitle(rec),
            String(k.rank ?? index + 1),
            String(k.keyword || k.term || ''),
            String(k.prob ?? k.confidence ?? ''),
            k.custom_dictionary_hit || k.adaptive_resource_match ? '用户词典命中' : '未命中',
            Number(k.weight_change) > 0 ? `+${Number(k.weight_change).toFixed(2)}` : '0.00'].map(csvCell).join(',')
        })),
  ]
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadKeywordXml() {
  // 字段与可视化弹窗对齐（2026-10-15）：规范化形式 + 科研分类标签。
  // 2026-10-18：批量信封逐篇解包（每篇一个 document 节点）
  const escXml = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
  const docs = downloadResultRecords().map(rec => {
    const kws = ((rec.keywords as Array<Record<string, unknown>>) || []).filter(k => k && (k.keyword || k.term))
    const items = kws.map((k, i) => {
      const mapping = (k.classification_mapping || {}) as Record<string, unknown>
      return `    <keyword id="${i + 1}">
      <term>${escXml(String(k.keyword || k.term || ''))}</term>
      <normalized_term>${escXml(String(k.normalized_term || ''))}</normalized_term>
      <confidence>${k.prob ?? k.confidence ?? ''}</confidence>
      <classification_mapping>${Object.keys(mapping).length ? `${escXml(String(mapping.code || ''))} ${escXml(String(mapping.label || ''))}`.trim() : '未映射'}</classification_mapping>
    </keyword>`
    }).join('\n')
    return `  <document>
    <title>${escXml(recordTitle(rec))}</title>
    <keywords count="${kws.length}">
${items}
    </keywords>
  </document>`
  })
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<keywordRecognitionResult>
${docs.join('\n')}
</keywordRecognitionResult>`
  const blob = new Blob(['\ufeff' + xml], { type: 'application/xml;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.xml`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadCitationCsv() {
  // 引用结果：citation_sentiment_results 数组。列与可视化弹窗对齐（2026-10-15）：
  // 主表四要素 + 上下文页签的前文/后文。2026-10-18：批量信封逐篇解包
  const lines = [
    ['文献题名', '引用句', '情感标签', '置信度', '前文', '后文', '被引文献'].map(csvCell).join(','),
    ...downloadResultRecords().flatMap(rec =>
      ((rec.citation_sentiment_results as Array<Record<string, unknown>>) || [])
        .filter(r => r && (r.citation_sentence || r.sentence))
        .map(r => {
          const ctx = (r.context || {}) as Record<string, unknown>
          return [
            recordTitle(rec),
            String(r.citation_sentence || r.sentence || ''),
            String(r.sentiment || r.sentiment_label || r.label || ''),
            String(r.confidence ?? ''),
            String(ctx.before || ctx.previous_sentence || ''),
            String(ctx.after || ctx.next_sentence || ''),
            String(r.cited_title || r.work_name || ''),
          ].map(csvCell).join(',')
        })),
  ]
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadNerCsv() {
  // 列与可视化弹窗对齐（2026-10-15）：补编号（实体编号）与语境片段。
  // 2026-10-18：批量信封逐篇解包（此前批量只剩表头）
  const lines = [
    ['文献题名', '编号', '实体名称', '实体类别', '实体位置', '语境片段', '置信度'].map(csvCell).join(','),
    ...downloadResultRecords().flatMap(rec =>
      ((rec.entities || rec.entity_results) as Array<Record<string, unknown>> || [])
        .filter(e => e && (e.text || e.entity || e.name))
        .map((e, index) => [
          recordTitle(rec),
          String(e.entity_id || e.id || `E${index + 1}`),
          String(e.text || e.entity || e.name || ''),
          String(e.entity_type || e.type || ''),
          e.start != null ? `字符 ${e.start}-${e.end}` : String(e.position || ''),
          String(e.context || ''),
          String(e.confidence ?? ''),
        ].map(csvCell).join(','))),
  ]
  const blob = new Blob(['\ufeff' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

// 概念定义句识别：CSV 下载（与输出格式要求联动）。列与可视化弹窗对齐（2026-10-15
// 用户定稿：下载要完整记录弹窗输出字段）——编号/文献题名/概念词/定义句/来源/句式/
// 置信度；后端 csv_content 只有四列，改由客户端从聚合 definitions 展平生成
function definitionSourceLabel(sub: Record<string, unknown>): string {
  const pos = (sub.position || sub.source_position) as Record<string, unknown> | undefined
  if (pos) {
    const chapters = pos.chapter_path as unknown[] | undefined
    if (Array.isArray(chapters) && chapters.length) return chapters.join(' > ')
    if (pos.start != null) return `字符 ${pos.start}-${pos.end ?? ''}`
  }
  if (sub.start != null) return `字符 ${sub.start}-${sub.end ?? ''}`
  return ''
}
function downloadDefinitionCsv() {
  // 2026-10-18：批量信封逐篇解包（此前批量只剩表头）
  const rows = [['编号', '文献题名', '概念词', '概念定义句', '来源', '句式', '置信度'].map(csvCell).join(',')]
  let seq = 0
  for (const rec of downloadResultRecords()) {
    const defs = ((rec.definitions || rec.definition_results) as Array<Record<string, unknown>>) || []
    for (const item of defs) {
      const subs = Array.isArray(item?.definitions) && item.definitions.length ? item.definitions : [item]
      for (const sub of subs as Array<Record<string, unknown>>) {
        seq += 1
        rows.push([
          String(sub.definition_id || item.definition_id || `D${seq}`),
          recordTitle(rec),
          String(item.concept || sub.concept || ''),
          String(sub.sentence || sub.definition || ''),
          definitionSourceLabel(sub),
          String(sub.pattern || ''),
          String(sub.confidence ?? ''),
        ].map(csvCell).join(','))
      }
    }
  }
  const content = rows.join('\r\n')
  const blob = new Blob(['\ufeff' + content], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

// 概念定义句识别：数据库写入结构下载（SQL 插入语句）。database_records 由后端在
// 输出格式=数据库写入结构时产出；未选该格式时为空——2026-10-15 修复：从聚合
// definitions 展平兜底生成（此前 recs 为空 → 下载的 SQL 只有建表语句没有数据），
// 并补齐弹窗字段（编号/来源字符位置）
function downloadDefinitionSql() {
  const esc = (v: unknown) => v === null || v === undefined ? 'NULL' : `'${String(v).replace(/'/g, "''")}'`
  // definitions 聚合平铺（含来源字符位置，与弹窗"来源"列同源）；后端 database_records
  // 与之同序生成（semantic_service 同一循环），按下标配对补齐位置/编号。
  // 2026-10-18：批量信封逐篇解包（此前批量只剩建表语句）
  const flat: Array<Record<string, unknown>> = []
  for (const rec of downloadResultRecords()) {
    const defs = ((rec.definitions || rec.definition_results) as Array<Record<string, unknown>>) || []
    const dbRecs = ((rec.database_records) as Array<Record<string, unknown>>) || []
    const recFlat: Array<Record<string, unknown>> = []
    for (const item of defs) {
      const subs = Array.isArray(item?.definitions) && item.definitions.length ? item.definitions : [item]
      for (const sub of subs as Array<Record<string, unknown>>) {
        const pos = (sub.position || sub.source_position) as Record<string, unknown> | undefined
        recFlat.push({
          concept: item.concept || sub.concept,
          definition_sentence: sub.sentence || sub.definition,
          definition_pattern: sub.pattern,
          confidence: sub.confidence,
          source_start: pos?.start ?? sub.start ?? null,
          source_end: pos?.end ?? sub.end ?? null,
        })
      }
    }
    const merged = recFlat.length
      ? recFlat.map((f, i) => {
          const rec2 = dbRecs[i] || {}
          return {
            concept_id: rec2.concept_id || `cdef_${String(flat.length + i + 1).padStart(4, '0')}`,
            ...f,
            ...(rec2.concept ? { concept: rec2.concept, definition_sentence: rec2.definition_sentence,
                                  definition_pattern: rec2.definition_pattern, confidence: rec2.confidence } : {}),
            domain_label: rec2.domain_label ?? rec.domain_label ?? null,
            title: recordTitle(rec),
          }
        })
      : dbRecs.map((r, i) => ({ source_start: null, source_end: null, ...r, title: recordTitle(rec),
          concept_id: r.concept_id || `cdef_${String(flat.length + i + 1).padStart(4, '0')}` }))
    flat.push(...merged)
  }
  const values = flat.filter(r => r && (r.concept || r.definition_sentence)).map(r =>
    `(${esc(r.title ?? '')}, ${esc(r.concept_id || '')}, ${esc(r.concept)}, ${esc(r.definition_sentence)}, ${esc(r.definition_pattern)}, ${r.source_start ?? 'NULL'}, ${r.source_end ?? 'NULL'}, ${r.confidence ?? 'NULL'}, ${esc(r.domain_label || null)})`)
  const sql = [
    '-- 概念定义句识别结果（definition-detect）',
    'CREATE TABLE IF NOT EXISTS definition_detect_result (',
    '  id BIGINT AUTO_INCREMENT PRIMARY KEY,',
    '  document_title    VARCHAR(300),',
    '  concept_id        VARCHAR(20),',
    '  concept           VARCHAR(200),',
    '  definition_sentence TEXT,',
    '  definition_pattern  VARCHAR(50),',
    '  source_start      INT,',
    '  source_end        INT,',
    '  confidence        DECIMAL(4,3),',
    '  domain_label      VARCHAR(10),',
    '  created_at        DATETIME DEFAULT CURRENT_TIMESTAMP',
    ');',
    ...(values.length ? ['INSERT INTO definition_detect_result (document_title, concept_id, concept, definition_sentence, definition_pattern, source_start, source_end, confidence, domain_label) VALUES', values.join(',\n') + ';'] : []),
  ].join('\n')
  const blob = new Blob(['\ufeff' + sql], { type: 'text/sql;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.sql`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadNerSql() {
  const esc = (v: unknown) => v === null || v === undefined ? 'NULL' : `'${String(v).replace(/'/g, "''")}'`
  // 字段与可视化弹窗对齐（2026-10-15）：补实体编号 + 语境片段。
  // 2026-10-18：批量信封逐篇解包（此前批量只剩建表语句）
  const rows = downloadResultRecords().flatMap(rec =>
    ((rec.entities || rec.entity_results) as Array<Record<string, unknown>> || [])
      .filter(e => e && (e.text || e.entity || e.name))
      .map((e, index) =>
        `(${esc(recordTitle(rec))}, ${esc(e.entity_id || e.id || `E${index + 1}`)}, ${esc(e.text || e.entity || e.name)}, ${esc(e.entity_type || e.type || '')}, ${e.start ?? 'NULL'}, ${e.end ?? 'NULL'}, ${esc(e.context || null)}, ${e.confidence ?? 'NULL'})`))
  const sql = [
    '-- 通用领域实体识别结果（general-ner）',
    '-- 建表模板（首次导入执行一次，已存在则跳过）：',
    'CREATE TABLE IF NOT EXISTS ner_general_result (',
    '  id BIGINT AUTO_INCREMENT PRIMARY KEY,',
    '  document_title VARCHAR(300),',
    '  entity_id      VARCHAR(30),',
    '  entity_text    VARCHAR(200),',
    '  entity_type    VARCHAR(50),',
    '  start_pos      INT,',
    '  end_pos        INT,',
    '  context        TEXT,',
    '  confidence     DECIMAL(4,3),',
    '  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP',
    ') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;',
    '',
    'INSERT INTO ner_general_result',
    '  (document_title, entity_id, entity_text, entity_type, start_pos, end_pos, context, confidence) VALUES',
    rows.join(',\n') + ';',
    '',
  ].join('\n')
  const blob = new Blob(['\ufeff' + sql], { type: 'application/sql;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.sql`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadRelationRdf() {
  const data = (result.value as Record<string, unknown>)?.data as Record<string, unknown> | undefined
  const triples = ((data?.relation_triples || data?.triples) as Array<Record<string, unknown>>) || []
  const esc = (v: unknown) => String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
  // 实体 URI：以实体名为本地名（非法字符转下划线），关系为属性
  const uri = (name: unknown) => 'sem:' + String(name || '').replace(/[^\w\u4e00-\u9fff]+/g, '_')
  const items = triples.map(t =>
    `  <sem:Statement rdf:about="sem:stmt_${esc(t.triple_id || '')}">
    <sem:subject rdf:resource="${uri(t.subject)}"/>
    <sem:predicate rdf:resource="sem:rel_${String(t.relation || '').replace(/[^\w\u4e00-\u9fff]+/g, '_')}"/>
    <sem:object rdf:resource="${uri(t.object)}"/>
    <rdfs:label>${esc(t.subject)} —${esc(t.relation)}→ ${esc(t.object)}</rdfs:label>
  </sem:Statement>`).join('\n')
  const rdf = `<?xml version="1.0" encoding="UTF-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:sem="http://example.org/semantic-toolkit/relation#">
${items}
</rdf:RDF>`
  const blob = new Blob(['\ufeff' + rdf], { type: 'application/rdf+xml;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.rdf`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}

function downloadAbstractMoveDatabase() {
  // 2026-10-18：批量信封逐篇解包（此前批量只剩建表语句）
  const esc = (v: unknown) => v === null || v === undefined ? 'NULL' : `'${String(v).replace(/'/g, "''")}'`
  const rows = downloadResultRecords().flatMap(rec =>
    ((rec.moves as Array<Record<string, unknown>>) || [])
      .filter(m => m && m.text)
      .map(m =>
        `(${esc(recordTitle(rec))}, ${esc(m.label)}, ${esc(m.text)}, ${m.start ?? 'NULL'}, ${m.end ?? 'NULL'}, ${m.confidence ?? 'NULL'})`))
  const sql = [
    '-- 中文摘要语步识别结果（zh-abstract-move）',
    '-- 建表模板（首次导入执行一次，已存在则跳过）：',
    'CREATE TABLE IF NOT EXISTS abstract_move_result (',
    '  id BIGINT AUTO_INCREMENT PRIMARY KEY,',
    '  document_title VARCHAR(300),',
    '  move_label     VARCHAR(50),',
    '  text           LONGTEXT,',
    '  start_pos      INT,',
    '  end_pos        INT,',
    '  confidence     DECIMAL(4,3),',
    '  created_at     DATETIME DEFAULT CURRENT_TIMESTAMP',
    ') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;',
    '',
    'INSERT INTO abstract_move_result',
    '  (document_title, move_label, text, start_pos, end_pos, confidence) VALUES',
    rows.join(',\n') + ';',
    '',
  ].join('\n')
  const blob = new Blob(['\ufeff' + sql], { type: 'application/sql;charset=utf-8' })
  const url = URL.createObjectURL(blob); const a = document.createElement('a')
  a.href = url; a.download = `${props.toolId}_result.sql`; a.click(); URL.revokeObjectURL(url)
  downloadMenuOpen.value = false
}
onMounted(() => {
  document.addEventListener('click', (e) => {
    if (downloadMenuOpen.value && !(e.target as HTMLElement)?.closest?.('.download-menu-wrap-v751')) {
      downloadMenuOpen.value = false
    }
  })
})

function downloadResult() {
  if (!result.value) return
  downloadMenuOpen.value = false
  const data = (result.value as Record<string, unknown>)?.data as Record<string, unknown> | undefined
  const fmt = String((onlineRequestValues.value as Record<string, unknown>).output_format
    ?? (onlineRequestValues.value as Record<string, unknown>).output_format_requirement
    ?? 'JSON')
  // 深度聚类：按用户选择的输出格式下载（CSV→csv_content 文本 / 数据库→database_records JSON）
  if (props.toolId === 'deep-cluster') {
    if (fmt.toUpperCase().startsWith('CSV') && typeof data?.csv_content === 'string') {
      const blob = new Blob(['\ufeff' + data.csv_content], { type: 'text/csv;charset=utf-8' })
      const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `${props.toolId}_result.csv`; a.click(); URL.revokeObjectURL(url); return
    }
    if ((fmt.includes('数据库') || fmt.toUpperCase().includes('DATABASE')) && Array.isArray(data?.database_records)) {
      const blob = new Blob([JSON.stringify(data.database_records, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `${props.toolId}_database_records.json`; a.click(); URL.revokeObjectURL(url); return
    }
  }
  // 研究问题识别：文本格式要求即下载结构（纯文本=顺序清单txt，章节结构文本=
  // 按溯源章节分组txt，JSON结构文本/自动识别=默认JSON）
  if (props.toolId === 'rq-detect') {
    const fmtReq = String((supplementalPayload.value as Record<string, unknown>)?.text_format_requirement ?? '自动识别')
    if (fmtReq === '纯文本' || fmtReq === '章节结构文本') {
      const txt = rqResultAsText(data, fmtReq === '章节结构文本')
      const blob = new Blob(['\ufeff' + txt], { type: 'text/plain;charset=utf-8' })
      const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `${props.toolId}_result.txt`; a.click(); URL.revokeObjectURL(url); return
    }
  }
  const blob = new Blob([pretty(result.value)], { type: 'application/json' }); const url = URL.createObjectURL(blob); const a = document.createElement('a'); a.href = url; a.download = `${props.toolId}_result.json`; a.click(); URL.revokeObjectURL(url)
}
</script>

<template>
  <section class="section online-test-section">
    <!-- 输入侧校验提示：屏幕上方居中的小弹窗，出现后 2 秒淡出。
         必须 Teleport 到 body——.page-shell 的 backdrop-filter 会创建
         containing block，fixed 元素会被定位到视口外（实测 y=-1146） -->
    <Teleport to="body">
      <transition name="toast-fade">
        <div v-if="toastMessage" class="input-toast">{{ toastMessage }}</div>
      </transition>
    </Teleport>
    <div class="section-header">
      <div class="test-header-left"><h2 class="section-title">在线测试</h2><span class="pill ready"><i aria-hidden="true"></i>{{ running ? '执行中' : '就绪' }}</span></div>
      <button class="primary-btn online-test-run-btn" type="button" :disabled="running || !!clusterCountError" :title="clusterCountError || undefined" @click="run"><img v-if="!running" :src="runIconUrl" class="online-test-run-icon" alt="" aria-hidden="true" /><span>{{ running ? '正在测试…' : '在线测试' }}</span></button>
    </div>
    <div class="test-panel">
      <div class="test-card request-card" :class="{ 'citation-request-card': toolId === 'citation-intent' || toolId === 'citation-sentiment' }">
        <div class="test-card-header"><div class="test-card-title">请求参数</div></div>
        <div class="form-grid">
          <div v-if="toolId === 'relation-extract'" class="relation-source-card relation-source-first">
            <div class="field-heading"><b><span class="required-mark">*</span> 上游实体记录</b><span>必填；读取句子与实体，自动分析依存句法</span></div>
            <div class="database-selector-panel relation-ner-selector">
              <div class="database-selector-heading"><b>选择已完成的命名实体识别记录</b></div>
              <AppSelect v-model="selectedNerRecordId" :options="nerRecordSelectOptions" />
              <div v-if="!nerHistoryOptions.length" class="info-banner" style="margin-top:8px"><b>暂无数据</b><span>请先在"中英文通用领域命名实体识别"等工具中完成至少一次识别,再回来选择上游记录</span></div>
              <div v-if="selectedNerRecord" class="database-task-summary relation-record-summary">
                <span><small>识别类型</small><b>{{ selectedNerRecord.nerType }}</b></span><span><small>文献编号</small><b>{{ selectedNerRecord.documentId }}</b></span><span><small>句子编号</small><b>{{ selectedNerRecord.sentenceId }}</b></span><span><small>完成时间</small><b>{{ formatDateTime(selectedNerRecord.completedAt) }}</b></span>
              </div>
              <div v-if="selectedNerRecord" class="relation-readonly-preview">
                <div class="settings-title"><b>上游数据只读预览</b><span>数据库自动读取，仅供查看</span></div>
                <div class="relation-sentence-preview"><b>原始句子文本（语境片段）</b><p class="relation-context-lines"><template v-for="(line, i) in previewLines" :key="i"><span>{{ line }}</span></template></p></div>
                <div class="relation-entity-preview"><div><b>已识别实体列表</b><span>{{ selectedNerRecord.entities.length }} 个实体</span></div><ul><li v-for="entity in selectedNerRecord.entities" :key="`${entity.type}-${entity.text}`"><strong>{{ entity.text }}</strong><span>{{ entity.type }}</span></li></ul></div>
              </div>
              <div v-if="dependencyPreviewLoading" class="info-banner"><b>依存句法分析中...</b><span>正在对上游实体文本执行依存句法分析,约需数秒</span></div>
              <div v-else-if="dependencyPreviewError" class="info-banner relation-dependency-note"><b>依存句法预览不可用</b><span>{{ dependencyPreviewError }}</span></div>
              <div v-else-if="dependencyPreviewArcs.length" class="relation-dependency-preview">
                <div class="settings-title"><b>依存句法分析结果</b><span>共 {{ dependencyPreviewArcs.length }} 条依存弧,提交后系统基于此执行关系抽取</span></div>
                <div class="relation-dependency-scroll">
                  <table class="relation-dependency-table">
                    <thead><tr><th style="width:14%">句子编号</th><th style="width:24%">中心词</th><th style="width:22%">依存关系</th><th style="width:24%">依存词</th></tr></thead>
                    <tbody>
                      <tr v-for="(arc, index) in dependencyPreviewArcs" :key="index">
                        <td>{{ arc.sentence_id || '—' }}</td>
                        <td><b>{{ arc.head || '—' }}</b></td>
                        <td><span class="relation-dependency-label">{{ arc.relation || '—' }}</span></td>
                        <td><b>{{ arc.dependent || '—' }}</b></td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
              <div v-else class="info-banner relation-dependency-note"><b>内部自动处理</b><span>提交后，实体关系识别工具将对原始句子自动执行依存句法分析、实体对构造和关系判定，无需用户提供依存句法结果。</span></div>
            </div>
          </div>
          <div v-if="!['deep-cluster','cluster-label','structured-review','relation-extract'].includes(toolId)" class="field input-mode-field"><label><span class="label-main">输入方式</span><small>{{ inputModeHint }}</small></label><ModeSwitch v-model="mode" :modes="modes" :tool="tool" kind="在线测试输入方式" /></div>

          <div v-if="toolId === 'domain-ner'" class="field"><label><span class="label-main">专业领域</span><small>选填；选择后实体领域标签与统计卡跟随该领域，不选则自动识别</small></label><AppSelect v-model="form.domain" :options="domainNerDomainOptions" /></div>

          <template v-if="toolId === 'deep-cluster'">
            <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 聚类维度</span><small>选择本次聚类的语义分析视角</small></label><div class="dimension-options"><label :class="{ active: form.clusterDimension === 'technology' }"><input v-model="form.clusterDimension" type="radio" value="technology" /><span><b>技术路线聚类</b><small>重点分析文献采用的方法、模型结构、算法机制、数据处理流程和实验技术，将技术方案相近的文献聚合到<span class="dimension-term">同一类簇</span>。</small></span></label><label :class="{ active: form.clusterDimension === 'application_scenario' }"><input v-model="form.clusterDimension" type="radio" value="application_scenario" /><span><b>应用场景聚类</b><small>重点分析文献解决的任务、服务对象、行业领域、实际环境和应用目标，将面向相似使用场景的文献聚合到<span class="dimension-term">同一类簇</span>。</small></span></label></div></div>
            <div class="settings-card"><div class="settings-title"><b>算法与输出参数</b><span>可选算法、类簇数量与输出格式</span></div><div class="three-column"><div class="field"><label><span class="label-main">聚类算法类型</span></label><AppSelect v-model="form.algorithm" :options="algorithmOptions" /></div><div class="field"><label><span class="label-main">类簇数量</span></label><div class="numeric-stepper"><input :value="form.clusterCount === '' || form.clusterCount === null ? '自动确定' : String(form.clusterCount)" class="input numeric-stepper-input" type="text" inputmode="none" readonly aria-label="类簇数量" @keydown.up.prevent="stepClusterCount(1)" @keydown.down.prevent="stepClusterCount(-1)" /><span class="numeric-stepper-controls"><button type="button" aria-label="增加类簇数量" title="增加（从自动确定进入 1；已达文献数上限时不可再增）" :disabled="clusterCountMaxHit" @click="stepClusterCount(1)">▲</button><button type="button" aria-label="减少类簇数量" title="减少（1 时退回自动确定）" :disabled="form.clusterCount === '' || form.clusterCount === null" @click="stepClusterCount(-1)">▼</button></span></div><small v-if="clusterCountError" class="field-error-hint" style="color:#d54949;display:block;margin-top:4px">{{ clusterCountError }}</small></div><div class="field"><label><span class="label-main">输出格式</span></label><AppSelect v-model="form.outputFormat" :options="outputFormatOptions" /></div></div></div>
            <ModeSwitch v-model="mode" :modes="modes" :tool="tool" kind="深度聚类数据来源" />
          </template>

          <template v-if="toolId === 'definition-detect'">
            <div class="settings-card definition-basic-options two-column"><div class="field"><label><span class="label-main">领域标签</span><small>注入领域语境辅助概念判定</small></label><AppSelect v-model="form.domain" :options="definitionDomainOptions" /></div><div class="field"><label><span class="label-main">输出格式要求</span><small>附输出结构</small></label><AppSelect v-model="form.outputFormat" :options="outputFormatOptions" /></div></div>
          </template>

          <template v-if="toolId === 'cluster-label'">
            <div class="settings-card cluster-source-selector-card">
              <div class="settings-title"><b><span class="required-mark">*</span> 类簇短语集合</b><span>必填；从已完成的深度聚类结果获取</span></div>
              <div class="database-selector-panel cluster-task-selector">
                <div class="database-selector-heading"><b>选择已完成的深度聚类任务</b></div>
                <AppSelect v-model="selectedClusterTaskId" :options="clusterLabelTaskSelectOptions" />
                <div v-if="selectedClusterTask" class="database-task-summary">
                  <span><small>聚类维度</small><b>{{ selectedClusterTask.dimension }}</b></span><span><small>文献数量</small><b>{{ selectedClusterTask.documentCount }} 篇</b></span><span><small>类簇数量</small><b>{{ selectedClusterTask.clusterCount }} 个</b></span><span><small>完成时间</small><b>{{ formatDateTime(selectedClusterTask.completedAt) }}</b></span>
                </div>
                <div v-if="selectedClusterTask" class="cluster-phrase-preview">
                  <div class="cluster-phrase-preview-title"><b>类簇短语预览</b><span>数据库将返回完整的类簇短语集合</span></div>
                  <div v-for="item in selectedClusterTask.phraseSets" :key="item.clusterId" class="cluster-phrase-preview-row"><strong>{{ item.clusterId }}</strong><div class="cluster-phrase-list"><span v-for="phrase in item.phrases" :key="phrase">{{ phrase }}</span></div></div>
                  <p v-if="selectedClusterTask.clusterCount > selectedClusterTask.phraseSets.length">另有 {{ selectedClusterTask.clusterCount - selectedClusterTask.phraseSets.length }} 个类簇，运行时从数据库完整读取。</p>
                </div>
                <div class="info-banner">用户选择的是深度聚类任务；后端根据任务编号读取类簇短语集合，再将该集合提交给标签生成算法。</div>
              </div>
            </div>
          </template>

          <template v-if="toolId === 'structured-review'">
            <div class="settings-card structured-review-scope-card"><div class="settings-title"><b>研究主题或关键词</b><span>限定结构化综述范围</span></div><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 研究主题或关键词</span></label><input v-model="form.topic" class="input" placeholder="例如：多变量时间序列异常检测；联邦学习、时频融合" /></div></div>
            <ModeSwitch v-model="mode" :modes="modes" :tool="tool" kind="结构化综述数据来源" />
          </template>

          <template v-if="toolId === 'deep-cluster' && mode === 'batch-text'">
            <div class="special-panel">
              <div class="special-panel-head"><div><strong>文本与文献元数据</strong><span>逐条填写文本及对应元数据</span></div></div>
              <div v-if="!docs.length" class="empty-input"><b>尚未添加文本</b><span>至少添加 4 条，并为每条文本填写对应的文献元数据。</span><button class="outline-btn" @click="addDoc">＋ 添加第一条文本</button></div>
              <div v-for="(doc,index) in docs" :key="doc.id" class="document-card deep-cluster-document-card">
                <div class="document-card-head"><b>文本 {{ index + 1 }}</b><button class="ghost-btn danger" :disabled="docs.length <= 4" @click="docs.splice(index,1)">删除</button></div>
                <div class="settings-title deep-cluster-metadata-title"><b>文献元数据</b><span>与文本一并提交</span></div>
                <div class="two-column deep-cluster-metadata-grid">
                  <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 文献编号</span></label><input v-model="doc.id" class="input" placeholder="例如：DOC001" /></div>
                  <div class="field"><label><span class="label-main">发表时间</span><small>可选</small></label><YearPicker v-model="doc.publication_date" /></div>
                  <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 题名</span></label><input v-model="doc.title" class="input" maxlength="300" placeholder="请输入题名" /><small class="char-count-v755">{{ smartCount(doc.title) }}/50</small></div>
                  <div class="field"><label><span class="label-main">作者</span><small>可选</small></label><input v-model="doc.authors" class="input" placeholder="多人使用逗号分隔" /></div>
                  <div class="field"><label><span class="label-main">文献来源</span><small>可选</small></label><input v-model="doc.source" class="input" placeholder="期刊、会议、报告或其他来源" /></div>
                  <div class="field"><label><span class="label-main">关键词</span><small>可选</small></label><input v-model="doc.keywords" class="input" placeholder="多个关键词使用逗号分隔" /></div>
                </div>
                <div class="field deep-cluster-text-field"><label><span class="label-main"><span class="required-mark">*</span> 文本</span><small>支持各类科技文本，最多 8000 字</small></label><textarea v-model="doc.text" class="textarea compact" maxlength="8000" placeholder="请输入完整文本"></textarea><small class="char-count-v755">{{ smartCount(doc.text) }}/8000</small></div>
              </div>
              <button v-if="docs.length" class="outline-btn deep-cluster-add-doc-btn" type="button" @click="addDoc">＋ 添加文本</button>
              <div class="two-column deep-cluster-metadata-grid deep-cluster-anchor-grid">
                <div class="field full"><label><span class="label-main">训练样本与人工标注类目标签数据</span><small>可选</small></label>
                  <div class="requirement-resource-controls">
                    <div class="resource-upload-wrap"><label class="resource-upload-zone" title='[
  {"title":"文献题名","text":"文献正文……","category":"人工标注类目"}
]'><input type="file" accept=".json" @change="handleAnchorUpload($event)" /><span>⇧</span><b>{{ anchorTrainFile?.name || '点击上传已标注文献集' }}</b></label></div>
                  </div>
                </div>
              </div>

            </div>
          </template>

          <template v-else-if="toolId === 'cluster-label' && mode === 'batch-text'">
            <div class="settings-card"><div class="settings-title"><b>可选标签生成参数</b><span>用户可选</span></div><div class="three-column"><div class="field"><label><span class="label-main">标签长度限制</span></label><input v-model="labelLengthLimit" class="input" type="number" min="1" /></div><div class="field"><label><span class="label-main">语言类型</span></label><AppSelect v-model="labelLanguageType" :options="labelLanguageTypeOptions" /></div><div class="field"><label><span class="label-main">差异度阈值</span></label><div class="numeric-stepper"><input :value="form.threshold === 'auto' ? '自动确定' : String(form.threshold)" class="input numeric-stepper-input" type="text" inputmode="none" readonly aria-label="差异度阈值" /><span class="numeric-stepper-controls"><button type="button" aria-label="增加差异度阈值" title="增加（从自动确定进入 0；1 时到顶）" :disabled="form.threshold === THRESHOLD_LADDER[THRESHOLD_LADDER.length - 1]" @click="adjustThreshold(1)">▲</button><button type="button" aria-label="减小差异度阈值" title="减小（0 时退回自动确定）" :disabled="form.threshold === 'auto'" @click="adjustThreshold(-1)">▼</button></span></div></div></div></div>
          </template>

          <template v-else-if="toolId === 'structured-review' && mode === 'batch-text'">
            <div class="special-panel structured-review-document-set">
              <div class="special-panel-head"><div><strong>文献集</strong><span>{{ docs.length }} 篇，至少需要 2 篇</span></div></div>
              <div v-if="!docs.length" class="empty-input"><b>尚未添加文献</b><span>逐篇录入文本及对应元数据。</span><button class="outline-btn" @click="addDoc">＋ 添加第一篇文献</button></div>
              <div v-for="(doc,index) in docs" :key="doc.id" class="document-card review-document-card-v634">
                <div class="document-card-head"><b>文献 {{ index + 1 }} · {{ doc.id }}</b><button class="ghost-btn danger" :disabled="docs.length <= 2" @click="docs.splice(index,1)">删除</button></div>
                <div class="settings-title review-metadata-title"><b>文献元数据</b><span>支撑团队分析、趋势计算与溯源</span></div>
                <div class="two-column review-document-meta-grid-v637">
                  <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 文献编号</span></label><input v-model="doc.id" class="input" placeholder="例如：DOC001" /></div>
                  <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 题名</span></label><input v-model="doc.title" class="input" maxlength="300" placeholder="可填写科技文献题名" /><small class="char-count-v755">{{ smartCount(doc.title) }}/50</small></div>
                  <div class="field"><label><span class="label-main">作者</span></label><input v-model="doc.authors" class="input" placeholder="多人使用逗号分隔" /></div>
                  <div class="field"><label><span class="label-main">研究团队或机构</span></label><input v-model="doc.institutions" class="input" placeholder="请输入研究团队或机构" /></div>
                  <div class="field"><label><span class="label-main">发表时间</span></label><YearPicker v-model="doc.publication_date" /></div>
                  <div class="field"><label><span class="label-main">文献来源</span></label><input v-model="doc.source" class="input" placeholder="期刊、会议、报告或知识库" /></div>
                  <div class="field full"><label><span class="label-main">文献关键词</span><small>多个关键词可使用逗号、顿号或分号分隔</small></label><input v-model="doc.keywords" class="input" placeholder="多个关键词使用逗号、顿号或分号分隔" /></div>
                </div>
                <div class="field review-fulltext-v634"><label><span class="label-main"><span class="required-mark">*</span> 文本</span><small>支持各类科技文本，最多 8000 字</small></label><textarea v-model="doc.text" class="textarea compact" maxlength="8000" placeholder="请输入文本内容"></textarea><small class="char-count-v755">{{ smartCount(doc.text) }}/8000</small></div>
              </div>
              <button v-if="docs.length" class="outline-btn deep-cluster-add-doc-btn" type="button" @click="addDoc">＋ 添加文献</button>
            </div>
          </template>

          <template v-else-if="toolId.startsWith('citation-') && mode === 'text'">
            <div class="citation-structured-input">
              <div class="field document-title-field"><label><span class="label-main"><span class="required-mark">*</span> 题目</span><small>必填；用于标识响应结果及可视化弹窗中的当前文献</small></label><input v-model="form.documentTitle" class="input" maxlength="300" placeholder="请输入题目" /><small class="char-count-v755">{{ smartCount(form.documentTitle) }}/50</small></div>
              <div v-if="toolId === 'citation-sentiment' || toolId === 'citation-intent'" class="field"><label><span class="label-main"><span class="required-mark">*</span> 文献文本</span><small>最多 8000 字</small></label><textarea v-model="citationSingle.documentText" class="textarea main-textarea" maxlength="8000" placeholder="请输入文献文本"></textarea><small class="char-count-v755">{{ smartCount(citationSingle.documentText) }}/8000</small></div>
              <div class="field"><label><span class="label-main citation-label"><span class="required-mark">*</span> 引用句解析<button ref="citationHelpAnchor" type="button" class="citation-help-trigger" aria-label="引用句解析说明" :aria-describedby="citationHelpOpen ? 'citation-help-tooltip' : undefined" @mouseenter="showCitationHelp" @mouseleave="leaveCitationHelp" @focus="showCitationHelp" @blur="hideCitationHelp" @click="showCitationHelp" @keydown.esc.prevent="hideCitationHelp">?</button></span><button type="button" class="citation-extract-btn" @click="forceAutoExtractCitation"><svg class="citation-extract-icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M10.5 5.5 12.6 11.4 18.5 13.5 12.6 15.6 10.5 21.5 8.4 15.6 2.5 13.5 8.4 11.4Z"/><path d="m19 1 1.1 3.9L24 6l-3.9 1.1L19 11l-1.1-3.9L14 6l3.9-1.1Z"/><path d="m3 17 .7 2.3L6 20l-2.3.7L3 23l-.7-2.3L0 20l2.3-.7Z"/></svg>从文献文本自动提取</button></label></div>
              <div v-for="(card, index) in citationCards" :key="card.id" class="document-card citation-card">
                <div class="document-card-head"><b>引用句 {{ index + 1 }}</b><button class="ghost-btn danger" type="button" @click="removeCitationCard(card.id)">删除</button></div>
                <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句文本</span><small>保留完整原句供上下文核对；句内多文献引用已按编号拆分为多张卡片</small></label><textarea v-model="card.sentence" class="textarea compact" placeholder="包含引文标记的引用句" @input="markCitationCardsEdited"></textarea></div>
                <div class="two-column"><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句上文</span></label><textarea v-model="card.previousContext" class="textarea compact citation-context-area" placeholder="引用句前文" @input="markCitationCardsEdited"></textarea></div><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句下文</span></label><textarea v-model="card.nextContext" class="textarea compact citation-context-area" placeholder="引用句后文" @input="markCitationCardsEdited"></textarea></div></div>
              </div>
            </div>
          </template>
          <template v-else-if="toolId.startsWith('citation-') && mode === 'batch-text'">
            <div class="special-panel batch-text-panel citation-batch-panel">
              <div class="special-panel-head"><div><strong>批量引用数据</strong><span>已添加 {{ citationBatchItems.length }} 条，每条作为一个独立任务</span></div><button class="outline-btn" type="button" @click="addCitationBatchItem">＋ 添加引用数据</button></div>
              <div v-for="(item,index) in citationBatchItems" :key="item.id" class="document-card batch-text-item-card citation-batch-item-card">
                <div class="document-card-head"><b>引用数据 {{ index + 1 }}</b><button class="ghost-btn danger" type="button" :disabled="citationBatchItems.length <= 2" @click="removeCitationBatchItem(item.id)">删除</button></div>
                <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 题目</span><small>必填；用于标识本条响应结果及可视化弹窗中的文献</small></label><input v-model="item.title" class="input" maxlength="300" placeholder="请输入本条文献题目" /><small class="char-count-v755">{{ smartCount(item.title) }}/50</small></div>
                <div v-if="toolId === 'citation-sentiment' || toolId === 'citation-intent'" class="field"><label><span class="label-main"><span class="required-mark">*</span> 文献文本</span><small>最多 8000 字</small></label><textarea v-model="item.documentText" class="textarea compact" maxlength="8000" placeholder="请输入本条引用所属的文献文本"></textarea><small class="char-count-v755">{{ smartCount(item.documentText) }}/8000</small></div>
                <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句文本</span><button v-if="toolId === 'citation-sentiment' || toolId === 'citation-intent'" type="button" class="citation-extract-btn" @click="autoExtractBatchCitation(item)"><svg class="citation-extract-icon" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M10.5 5.5 12.6 11.4 18.5 13.5 12.6 15.6 10.5 21.5 8.4 15.6 2.5 13.5 8.4 11.4Z"/><path d="m19 1 1.1 3.9L24 6l-3.9 1.1L19 11l-1.1-3.9L14 6l3.9-1.1Z"/><path d="m3 17 .7 2.3L6 20l-2.3.7L3 23l-.7-2.3L0 20l2.3-.7Z"/></svg>从文献文本自动提取</button></label><textarea v-model="item.citationSentence" class="textarea compact citation-sentence-area" placeholder="可点击右上按钮从本条文献文本自动提取，也可手动填写"></textarea></div>
                <div class="two-column"><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句上文</span></label><textarea v-model="item.previousContext" class="textarea compact citation-context-area" placeholder="请输入引用句前文"></textarea></div><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句下文</span></label><textarea v-model="item.nextContext" class="textarea compact citation-context-area" placeholder="请输入引用句后文"></textarea></div></div>
                <div class="citation-card-metadata">
                  <div class="citation-metadata-section-head"><b><span class="required-mark">*</span> 引用元数据</b><span>参考文献</span></div>
                  <textarea v-model="item.refsText" class="textarea compact citation-refs-area" placeholder="每行一条参考文献条目，例如：&#10;[3] Wang F, Li H. Neural Message Passing. ICML, 2020." @input="scheduleBatchRefsParse(item)"></textarea>
                  <div class="citation-parser-action-row">
                    <span v-if="item.refsParsing" class="citation-parse-status">解析中…</span>
                    <span v-else-if="item.refsError" class="citation-parse-status warning">! {{ item.refsError }}</span>
                  </div>
                  <div v-for="(entry, eIndex) in item.metaList" :key="eIndex" class="citation-metadata-entry">
                    <div class="citation-metadata-entry-head"><b>参考文献{{ entry.reference_index ? `[${entry.reference_index}]` : ` ${eIndex + 1}` }}</b><button class="ghost-btn danger" type="button" @click="removeBatchMetaEntry(item, eIndex)">删除</button></div>
                    <div class="citation-metadata-form-grid">
                      <div class="field"><label><span class="label-main">发表年份</span></label><input v-model="entry.year" class="input" placeholder="例如：2024" /></div>
                      <div class="field"><label><span class="label-main">作者</span></label><input v-model="entry.authorsText" class="input" placeholder="多个作者用分号分隔" /></div>
                      <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 文献题名</span></label><input v-model="entry.title" class="input" placeholder="请输入被引文献题名" /><small class="char-count-v755">{{ smartCount(entry.title) }}/50</small></div>
                      <div class="field"><label><span class="label-main">期刊或会议</span></label><input v-model="entry.venue" class="input" placeholder="请输入期刊或会议名称" /></div>
                      <div class="field"><label><span class="label-main">DOI</span><small>选填</small></label><input v-model="entry.doi" class="input" placeholder="例如：10.xxxx/xxxxx" /></div>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </template>
          <template v-else-if="mode === 'text' && toolId !== 'relation-extract'">
            <div v-if="toolId === 'fund-move'" class="field fund-project-name-field"><label><span class="label-main"><span class="required-mark">*</span> 项目名称</span><small>必填；用于标识本次基金项目语步识别结果</small></label><input v-model="form.projectName" class="input" placeholder="请输入项目名称" /><small class="char-count-v755">{{ smartCount(form.projectName) }}/50</small></div>
            <div v-if="needsDocumentTitle" class="field document-title-field"><label><span class="label-main"><span class="required-mark">*</span> 题目</span><small>必填；用于标识响应结果及可视化弹窗中的当前文献</small></label><input v-model="form.documentTitle" class="input" maxlength="300" placeholder="请输入题目" /><small class="char-count-v755">{{ smartCount(form.documentTitle) }}/50</small></div>
            <div class="field primary-text-field"><label><span class="label-main"><span class="required-mark">*</span> {{ textInputLabel }}</span><small>最多 8000 字</small></label><textarea v-model="form.text" class="textarea main-textarea primary-textarea" maxlength="8000" :placeholder="textInputPlaceholder"></textarea><small class="char-count-v755">{{ smartCount(form.text) }}/8000</small></div>
          </template>
          <template v-else-if="mode === 'batch-text' && toolId !== 'relation-extract'">
            <div class="special-panel batch-text-panel">
              <div class="special-panel-head"><div><strong>{{ textInputLabel }}集合</strong><span>已添加 {{ batchTexts.length }} 条，每条独立提交和返回结果</span></div></div>
              <div v-for="(item,index) in batchTexts" :key="item.id" class="document-card batch-text-item-card">
                <div class="document-card-head"><b><span class="required-mark">*</span> 文本 {{ index + 1 }}</b><button class="ghost-btn danger" type="button" :disabled="batchTexts.length <= 2" @click="removeBatchText(item.id)">删除</button></div>
                <div v-if="toolId === 'fund-move'" class="field fund-project-name-field"><label><span class="label-main"><span class="required-mark">*</span> 项目名称</span><small>必填；对应第 {{ index + 1 }} 条文本</small></label><input v-model="item.projectName" class="input" :placeholder="`请输入第 ${index + 1} 个项目名称`" /><small class="char-count-v755">{{ smartCount(item.projectName) }}/50</small></div>
                <div v-if="needsDocumentTitle" class="field document-title-field" :class="{ 'duplicate-title-field': duplicateBatchTitles.has(item.title.trim()) }"><label><span class="label-main"><span class="required-mark">*</span> 题目</span><small>必填；对应第 {{ index + 1 }} 条文本{{ duplicateBatchTitles.has(item.title.trim()) ? '；与其他条目重复，请修改为唯一题目' : '' }}</small></label><input v-model="item.title" class="input" maxlength="300" :placeholder="`请输入第 ${index + 1} 篇文献题目`" /><small class="char-count-v755">{{ smartCount(item.title) }}/50</small></div>
                <div class="field batch-text-content-field"><label><span class="label-main"><span class="required-mark">*</span> {{ textInputLabel }}</span><small>必填；最多 8000 字</small></label><textarea v-model="item.text" class="textarea compact batch-textarea" maxlength="8000" :placeholder="`请输入第 ${index + 1} 条${textInputLabel}`"></textarea><small class="char-count-v755">{{ smartCount(item.text) }}/8000</small></div>
              </div>
              <!-- 添加按钮放在列表末尾右下：点击后新文本框就在按钮处出现，无需回滚顶部 -->
              <div class="batch-text-add-row"><button class="outline-btn" type="button" @click="addBatchText">＋ 添加文本</button></div>
            </div>
          </template>
          <template v-else-if="mode === 'file' && toolId !== 'relation-extract'">
            <div class="field single-file-field"><label><span class="label-main"><span class="required-mark">*</span> {{ textInputLabel }}文件</span><small>本次只处理一个文件</small></label><label class="upload-zone single-file-upload-zone" @dragover.prevent @drop.prevent="handleFileDrop($event, false)"><input type="file" accept=".pdf,.docx,.txt" @change="handleFileSelection($event, false)" /><span class="upload-icon">⇧</span><b>选择一个文件或拖拽到此处</b><small>支持 PDF、DOCX、TXT，单文件最大 50 MB</small></label><div v-if="uploadedFiles.length" class="selected-file-list single-file-list"><article v-for="item in uploadedFiles.slice(0,1)" :key="item.id" class="selected-file-row"><i>1</i><div class="file-name-cell"><b>{{ item.name }}</b><small>{{ formatFileSize(item.size) }}</small></div><span class="parse-ring" :data-state="item.parseState" :style="item.parseState === 'uploading' ? `--p:${item.parseProgress}%` : ''"><i v-if="item.parseState === 'uploading'">{{ item.parseProgress }}%</i><i v-else-if="item.parseState === 'parsing'">…</i><i v-else-if="item.parseState === 'done'">✓</i><i v-else-if="item.parseState === 'error'">✗</i><i v-else>·</i></span><span v-if="item.parseState === 'done'" class="parse-text ok">上传完成</span><button v-else-if="item.parseState === 'error'" class="parse-text err" type="button" :title="item.parseError" @click="retryParse(item)">{{ parseFailLabel(item) }}，点击重试</button><span v-else class="parse-text">{{ item.parseState === 'parsing' ? '解析中' : item.parseState === 'uploading' ? '上传中' : '排队中' }}</span><button class="ghost-btn danger" type="button" @click="removeUploadedFile(item.id)">移除</button></article></div></div>
            <!-- 引用工具单文件（2026-10-18 用户定稿）：解析完成即自动提取引用句卡片，
                 不展示文献全文；卡片可核对修改，提交走信任卡片路径 -->
            <div v-if="toolId.startsWith('citation-') && citationCards.length" class="citation-structured-input citation-file-cards-v759">
              <div class="field"><label><span class="label-main citation-label"><span class="required-mark">*</span> 引用句解析</span><small>已从解析文本自动提取 {{ citationExtractedCount }} 条引用句（完整一整句为一条），可核对修改后提交</small></label></div>
              <div v-for="(card, index) in citationCards" :key="card.id" class="document-card citation-card">
                <div class="document-card-head"><b>引用句 {{ index + 1 }}</b><button class="ghost-btn danger" type="button" @click="removeCitationCard(card.id)">删除</button></div>
                <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句文本</span></label><textarea v-model="card.sentence" class="textarea compact" placeholder="包含引文标记的引用句" @input="markCitationCardsEdited"></textarea></div>
                <div class="two-column"><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句上文</span></label><textarea v-model="card.previousContext" class="textarea compact citation-context-area" placeholder="引用句前文" @input="markCitationCardsEdited"></textarea></div><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句下文</span></label><textarea v-model="card.nextContext" class="textarea compact citation-context-area" placeholder="引用句后文" @input="markCitationCardsEdited"></textarea></div></div>
              </div>
            </div>
          </template>
          <template v-else-if="mode === 'batch' && toolId !== 'relation-extract'">
            <div class="special-panel batch-file-panel">
              <div class="special-panel-head"><div><strong><span class="required-mark">*</span> {{ toolId === 'structured-review' ? '文献集文件' : '批量文件上传' }}</strong><span>必填<span class="nowrap-chunk"> · 已选择 {{ uploadedFiles.length }} 个文件</span></span></div></div>
              <label class="upload-zone batch-file-upload-zone" @dragover.prevent @drop.prevent="handleFileDrop($event, true)"><input type="file" multiple accept=".pdf,.docx,.txt" @change="handleFileSelection($event, true)" /><span class="upload-icon">⇧</span><b>一次选择或拖拽多个文件</b><small>支持 PDF、DOCX、TXT；单文件最大 50 MB，最少 {{ props.toolId === 'deep-cluster' ? 4 : 2 }} 个、最多 20 个</small></label>
              <div class="batch-file-queue">
                <div class="batch-file-queue-head"><b>待处理文件队列</b><span>{{ uploadedFiles.length }} 个文件</span></div>
                <div v-if="!uploadedFiles.length" class="batch-file-empty">选择文件后，将在这里逐项显示文件名称、大小和处理状态。</div>
                <template v-if="toolId === 'structured-review'">
                  <article v-for="(item,index) in uploadedFiles" :key="item.id" class="document-card review-document-card-v634">
                    <div class="document-card-head"><b>文件 {{ index + 1 }} · {{ item.name }}</b><button class="ghost-btn danger" type="button" @click="removeUploadedFile(item.id)">移除</button></div>
                    <div class="selected-file-summary"><span class="parse-ring" :data-state="item.parseState" :style="item.parseState === 'uploading' ? `--p:${item.parseProgress}%` : ''"><i v-if="item.parseState === 'uploading'">{{ item.parseProgress }}%</i><i v-else-if="item.parseState === 'parsing'">…</i><i v-else-if="item.parseState === 'done'">✓</i><i v-else-if="item.parseState === 'error'">✗</i><i v-else>·</i></span><span v-if="item.parseState === 'done'" class="parse-text ok">上传完成（{{ item.parsedChars }} 字）</span><button v-else-if="item.parseState === 'error'" class="parse-text err" type="button" :title="item.parseError" @click="retryParse(item)">{{ parseFailLabel(item) }}，点击重试</button><span v-else class="parse-text">{{ item.parseState === 'parsing' ? '解析中' : item.parseState === 'uploading' ? '上传中' : '排队中' }}</span></div>
                    <div class="settings-title review-metadata-title"><b>文献元数据</b><span>题名自动解析，其余可编辑</span></div>
                    <div class="two-column review-document-meta-grid-v637">
                      <div class="field"><label><span class="label-main">文献编号</span><small>自动</small></label><input v-model="item.documentId" class="input" placeholder="解析后自动生成（DOC001）" /></div>
                      <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 题名</span></label><input v-model="item.title" class="input" maxlength="300" placeholder="解析后自动填充" /><small v-if="item.parsedTitle" class="char-count-v755">已自动解析</small></div>
                      <div class="field"><label><span class="label-main">作者</span></label><input v-model="item.authors" class="input" placeholder="可选" /></div>
                      <div class="field"><label><span class="label-main">发表时间</span></label><YearPicker v-model="item.publicationDate" /></div>
                      <div class="field"><label><span class="label-main">文献来源</span></label><input v-model="item.source" class="input" placeholder="期刊、会议等" /></div>
                      <div class="field"><label><span class="label-main">关键词</span></label><input v-model="item.keywords" class="input" placeholder="可选" /></div>
                    </div>
                  </article>
                </template>
                <template v-else-if="toolId === 'deep-cluster'">
                  <article v-for="(item,index) in uploadedFiles" :key="item.id" class="document-card deep-cluster-file-card">
                    <div class="document-card-head"><b>文件 {{ index + 1 }} · {{ item.name }}</b><button class="ghost-btn danger" type="button" @click="removeUploadedFile(item.id)">移除</button></div>
                    <div class="selected-file-summary"><span class="parse-ring" :data-state="item.parseState" :style="item.parseState === 'uploading' ? `--p:${item.parseProgress}%` : ''"><i v-if="item.parseState === 'uploading'">{{ item.parseProgress }}%</i><i v-else-if="item.parseState === 'parsing'">…</i><i v-else-if="item.parseState === 'done'">✓</i><i v-else-if="item.parseState === 'error'">✗</i><i v-else>·</i></span><span v-if="item.parseState === 'done'" class="parse-text ok">上传完成</span><button v-else-if="item.parseState === 'error'" class="parse-text err" type="button" :title="item.parseError" @click="retryParse(item)">{{ parseFailLabel(item) }}，点击重试</button><span v-else class="parse-text">{{ item.parseState === 'parsing' ? '解析中' : item.parseState === 'uploading' ? '上传中' : '排队中' }}</span></div>
                    <div class="settings-title deep-cluster-metadata-title"><b>文献元数据</b><span>解析后自动填充，与当前文件一一关联；如有出入可修改</span></div>
                    <div class="two-column deep-cluster-metadata-grid">
                      <div class="field"><label><span class="label-main">文献编号</span><small>自动</small></label><input v-model="item.documentId" class="input" placeholder="解析后自动生成（DOC001）" /></div>
                      <div class="field"><label><span class="label-main">发表时间</span><small>可选</small></label><YearPicker v-model="item.publicationDate" /></div>
                      <div class="field"><label><span class="label-main">题名</span><small>自动解析</small></label><input v-model="item.title" class="input" maxlength="300" placeholder="解析后自动填充" /></div>
                      <div class="field"><label><span class="label-main">作者</span><small>可选</small></label><input v-model="item.authors" class="input" placeholder="多人使用逗号分隔" /></div>
                      <div class="field"><label><span class="label-main">文献来源</span><small>可选</small></label><input v-model="item.source" class="input" placeholder="期刊、会议、报告或其他来源" /></div>
                      <div class="field"><label><span class="label-main">关键词</span><small>可选</small></label><input v-model="item.keywords" class="input" placeholder="多个关键词使用逗号分隔" /></div>
                    </div>
                  </article>
                </template>
                <template v-else>
                  <article v-for="(item,index) in uploadedFiles" :key="item.id" class="selected-file-row"><i>{{ index + 1 }}</i><div class="file-name-cell"><b>{{ item.name }}</b><small>{{ formatFileSize(item.size) }}</small></div><span class="parse-ring" :data-state="item.parseState" :style="item.parseState === 'uploading' ? `--p:${item.parseProgress}%` : ''"><i v-if="item.parseState === 'uploading'">{{ item.parseProgress }}%</i><i v-else-if="item.parseState === 'parsing'">…</i><i v-else-if="item.parseState === 'done'">✓</i><i v-else-if="item.parseState === 'error'">✗</i><i v-else>·</i></span><span v-if="item.parseState === 'done'" class="parse-text ok">上传完成</span><button v-else-if="item.parseState === 'error'" class="parse-text err" type="button" :title="item.parseError" @click="retryParse(item)">{{ parseFailLabel(item) }}，点击重试</button><span v-else class="parse-text">{{ item.parseState === 'parsing' ? '解析中' : item.parseState === 'uploading' ? '上传中' : '排队中' }}</span><button class="ghost-btn danger" type="button" @click="removeUploadedFile(item.id)">移除</button></article>
                </template>
              </div>
              <!-- 引用工具批量文件（2026-10-18 用户定稿）：引用句解析独立于待处理
                   文件队列——每篇解析完成自动提取整句卡片，可核对修改后提交；
                   提交按文件顺序对位走信任卡片路径 -->
              <!-- 每个文件一个独立的引用句解析框（2026-10-18 用户定稿：批量 N 个
                   文件 = N 个框，分别展示各文件的解析结果，不混在一个框里） -->
              <div v-for="item in uploadedFiles.filter(f => fileCitationCards[f.id] && fileCitationCards[f.id].length)" :key="item.id" class="special-panel citation-batch-parse-panel-v759">
                <div class="special-panel-head citation-file-panel-title-v759"><strong>引用句解析</strong><span class="citation-file-name-v759" :title="item.name">{{ item.name }}（{{ fileCitationCards[item.id].length }} 条）</span></div>
                <div class="citation-structured-input citation-file-cards-v759">
                  <div v-for="(card, cIndex) in fileCitationCards[item.id]" :key="card.id" class="document-card citation-card">
                    <div class="document-card-head"><b>引用句 {{ cIndex + 1 }}</b><button class="ghost-btn danger" type="button" @click="removeFileCitationCard(item.id, card.id)">删除</button></div>
                    <div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句文本</span></label><textarea v-model="card.sentence" class="textarea compact" placeholder="包含引文标记的引用句"></textarea></div>
                    <div class="two-column"><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句上文</span></label><textarea v-model="card.previousContext" class="textarea compact citation-context-area" placeholder="引用句前文"></textarea></div><div class="field"><label><span class="label-main"><span class="required-mark">*</span> 引用句下文</span></label><textarea v-model="card.nextContext" class="textarea compact citation-context-area" placeholder="引用句后文"></textarea></div></div>
                  </div>
                  <!-- 该文件的引用元数据（2026-10-18 用户定稿：各文件自带元数据区，
                       粘贴或上传条目，与其他输入模式一致） -->
                  <div class="settings-title citation-file-meta-title-v759"><b>引用元数据</b><span>选填；粘贴或上传该文件的参考文献条目（每行一条）自动解析</span></div>
                  <div class="citation-file-meta-input-row-v759">
                    <!-- 与单文本"被引文献元数据"同款：粘贴条目 / 上传条目 切换 -->
                    <div class="citation-reference-source-switch" role="radiogroup" :aria-label="item.name + ' 参考文献条目提供方式'">
                      <button type="button" :class="{ active: ensureFileMeta(item.id).sourceMode === 'paste' }" @click="ensureFileMeta(item.id).sourceMode = 'paste'">粘贴条目</button>
                      <button type="button" :class="{ active: ensureFileMeta(item.id).sourceMode === 'upload' }" @click="ensureFileMeta(item.id).sourceMode = 'upload'">上传条目</button>
                    </div>
                    <div v-if="ensureFileMeta(item.id).sourceMode === 'paste'" class="field full">
                      <textarea :value="ensureFileMeta(item.id).raw" class="textarea compact" rows="3" placeholder="每行一条参考文献条目，自动解析为引用元数据" @input="(e: Event) => { ensureFileMeta(item.id).raw = (e.target as HTMLTextAreaElement).value; onFileMetaInput(item.id) }"></textarea>
                    </div>
                    <div v-else class="resource-upload-wrap">
                      <label class="resource-upload-zone citation-reference-upload-zone">
                        <input type="file" accept=".txt,.json,.jsonl,.csv" @change="(e: Event) => handleFileMetaUpload(item.id, e)" />
                        <span>⇧</span><b>{{ ensureFileMeta(item.id).uploadName || '点击上传引用元数据条目' }}</b><small>支持 TXT/JSON/JSONL/CSV</small>
                      </label>
                      <button v-if="ensureFileMeta(item.id).uploadName" class="hover-copy-btn resource-cancel-btn" type="button" @click="() => { ensureFileMeta(item.id).uploadName = undefined; ensureFileMeta(item.id).raw = ''; ensureFileMeta(item.id).entries = [] }">✕ 取消</button>
                    </div>
                  </div>
                  <small v-if="ensureFileMeta(item.id).parsing" class="parse-text">元数据解析中…</small>
                  <small v-else-if="ensureFileMeta(item.id).error" class="parse-text err">{{ ensureFileMeta(item.id).error }}</small>
                  <div v-for="(entry, mIndex) in ensureFileMeta(item.id).entries" :key="mIndex" class="citation-metadata-entry citation-file-meta-entry-v759">
                    <div class="citation-metadata-entry-head"><b>参考文献{{ entry.reference_index ? `[${entry.reference_index}]` : ` ${mIndex + 1}` }}</b><button class="ghost-btn danger" type="button" @click="removeFileMetaEntry(item.id, mIndex)">删除</button></div>
                    <div class="two-column"><div class="field"><label><span class="label-main">作者</span></label><input v-model="entry.authorsText" class="input" placeholder="多人分号分隔" /></div><div class="field"><label><span class="label-main">题名</span></label><input v-model="entry.title" class="input" /></div></div>
                    <div class="two-column"><div class="field"><label><span class="label-main">年份</span></label><input v-model="entry.year" class="input" /></div><div class="field"><label><span class="label-main">来源</span></label><input v-model="entry.venue" class="input" /></div></div>
                    <div class="field"><label><span class="label-main">DOI</span><small>选填</small></label><input v-model="entry.doi" class="input" placeholder="例如：10.xxxx/xxxxx" /></div>
                  </div>
                </div>
              </div>
              <div v-if="toolId === 'deep-cluster'" class="two-column deep-cluster-metadata-grid deep-cluster-anchor-grid">
                <div class="field full"><label><span class="label-main">训练样本与人工标注类目标签数据</span><small>可选</small></label>
                  <div class="requirement-resource-controls">
                    <div class="resource-upload-wrap"><label class="resource-upload-zone" title='[
  {"title":"文献题名","text":"文献正文……","category":"人工标注类目"}
]'><input type="file" accept=".json" @change="handleAnchorUpload($event)" /><span>⇧</span><b>{{ anchorTrainFile?.name || '点击上传已标注文献集' }}</b></label></div>
                  </div>
                </div>
              </div>

            </div>
          </template>
          <template v-else-if="(mode === 'existing-result' || mode === 'collection') && toolId !== 'relation-extract'">
            <div class="settings-card database-collection-card">
              <div class="settings-title"><b>{{ mode === 'existing-result' ? '数据库历史聚类任务' : '指定文献集' }}</b><span>{{ mode === 'collection' ? '数据来源是聚类标签生成工具的簇与簇内文件' : '从系统数据库读取已完成并持久化保存的聚类结果' }}</span></div>
              <div v-if="mode === 'collection'" class="database-selector-panel">
                <div class="database-selector-heading"><b><span class="required-mark">*</span> 选择已有文献集</b><span>必填</span></div>
                <AppSelect v-model="selectedCollectionId" :options="collectionSelectOptions" />
                <div v-if="!documentCollectionOptions.length" class="info-banner" style="margin-top:8px"><b>暂无数据</b><span>暂无满足数量要求的簇文献集（综述至少需要 2 篇文献，不足 2 篇的簇已过滤）；请先在"聚类标签生成工具"中完成标签生成，或选择包含 2 篇以上文献的簇</span></div>
                <div v-if="selectedCollection" class="database-task-summary collection-summary"><span><small>数据来源</small><b>{{ selectedCollection.source }}</b></span><span><small>文献数量</small><b>{{ selectedCollection.documentCount }} 篇</b></span><span><small>时间范围</small><b>{{ selectedCollection.timeRange }}</b></span><span><small>更新时间</small><b>{{ formatDateTime(selectedCollection.updatedAt) }}</b></span></div>
                <div class="info-banner">系统根据文献集编号读取每篇文献的文本和对应元数据；用户不需要手工填写数据库编号或文本。</div>
              </div>
              <div v-else class="database-selector-panel">
                <div class="database-selector-heading"><b><span class="required-mark">*</span> 选择已完成的深度聚类任务</b><span>必填</span></div>
                <AppSelect v-model="selectedClusterTaskId" :options="clusterTaskIdSelectOptions" />
                <div v-if="selectedClusterTask" class="database-task-summary"><span><small>聚类维度</small><b>{{ selectedClusterTask.dimension }}</b></span><span><small>文献数量</small><b>{{ selectedClusterTask.documentCount }} 篇</b></span><span><small>类簇数量</small><b>{{ selectedClusterTask.clusterCount }} 个</b></span><span><small>完成时间</small><b>{{ formatDateTime(selectedClusterTask.completedAt) }}</b></span></div>
                <div class="info-banner">系统使用任务编号读取关联类簇和短语集合，任务编号仅用于数据库关联。</div>
              </div>
            </div>
          </template>

          <RequirementSupplement v-if="toolId !== 'deep-cluster' && toolId !== 'structured-review'" :tool-id="toolId" :mode="mode" @update:payload="updateSupplementalPayload" />


          <div v-if="toolId === 'zh-keyword'" class="settings-card generic-settings">
            <div class="dictionary-card"><div class="field-heading"><b>可选领域术语词典</b><span>用户词典为可选输入</span></div><div class="two-column dictionary-custom"><div class="field"><label><span class="label-main">用户词典名称</span><small>用于识别和管理词典</small></label><input v-model="customDictionaryName" class="input" /></div><div class="field"><label><span class="label-main">命中权重增量</span></label><div class="numeric-stepper"><input v-model="weightBoost" class="input numeric-stepper-input" type="text" inputmode="none" readonly aria-label="命中权重增量" /><span class="numeric-stepper-controls"><button type="button" aria-label="增加命中权重增量" :disabled="Number(weightBoost) >= 0.5" @click="adjustWeightBoost(1)">▲</button><button type="button" aria-label="减小命中权重增量" :disabled="Number(weightBoost) <= 0" @click="adjustWeightBoost(-1)">▼</button></span></div></div><div class="field full"><label><span class="label-main">词典术语</span><small>每行一个术语</small></label><textarea v-model="customDictionaryTerms" class="textarea compact"></textarea></div><div class="field full dictionary-upload-field"><label class="resource-upload-zone"><input ref="dictionaryFileInput" type="file" accept=".json,.csv,.xlsx,.txt" @change="handleDictionaryFile" /><span>⇧</span><b>{{ customDictionaryFile?.name || '上传用户词典文件' }}</b><small>支持 JSON/CSV/XLSX/TXT：术语词条</small></label><button v-if="customDictionaryFile" class="hover-copy-btn dictionary-cancel-btn" type="button" @click="clearDictionaryFile">✕ 取消</button></div></div></div>
          </div>

        </div>
      </div>

      <div class="test-card response-card">
        <div v-if="languageMismatch" class="info-banner warning" style="margin:0 0 10px"><b>语言不匹配提示</b><span>{{ languageMismatch }}</span></div>
        <div class="test-card-header"><div class="test-card-title">响应结果</div><div class="response-card-actions-v645"><div class="download-menu-wrap-v751"><button id="downloadResultBtnV732" class="ghost-btn" :disabled="!hasResult" @click="toggleDownloadMenu"><ResultActionIcon kind="download" />下载结果</button><div v-if="downloadMenuOpen" class="download-menu-v751"><button type="button" class="download-menu-item-v751" @click="downloadResult">JSON</button><button v-if="toolId === 'zh-classify' || toolId === 'en-classify'" type="button" class="download-menu-item-v751" @click="downloadClassificationCsv">CSV</button><button v-else-if="toolId === 'zh-keyword' || toolId === 'en-keyword'" type="button" class="download-menu-item-v751" @click="downloadKeywordCsv">CSV</button><button v-else-if="toolId === 'citation-sentiment'" type="button" class="download-menu-item-v751" @click="downloadCitationCsv">CSV</button><button v-else-if="toolId === 'general-ner'" type="button" class="download-menu-item-v751" @click="downloadNerCsv">CSV</button><!-- 2026-10-21 用户定稿：实体关系识别下载仅 JSON+RDF（不进 CSV 兜底，也不重复 JSON） --><button v-else-if="toolId !== 'definition-detect' && toolId !== 'relation-extract'" type="button" class="download-menu-item-v751" @click="downloadAbstractMoveCsv">CSV</button><button v-if="toolId === 'relation-extract'" type="button" class="download-menu-item-v751" @click="downloadRelationRdf">RDF</button><button v-if="toolId === 'en-classify'" type="button" class="download-menu-item-v751" @click="downloadClassificationXml">XML</button><button v-if="toolId === 'en-keyword'" type="button" class="download-menu-item-v751" @click="downloadKeywordXml">XML</button><button v-if="toolId === 'general-ner'" type="button" class="download-menu-item-v751" @click="downloadNerSql">数据库</button><button v-if="toolId === 'zh-abstract-move'" type="button" class="download-menu-item-v751" @click="downloadAbstractMoveDatabase">数据库</button></div></div><button v-if="canVisualize" id="viewVisualizationBtnV645" class="outline-btn visual-btn" :disabled="!hasResult" @click="emit('visualize', result)"><ResultActionIcon kind="visualize" />查看可视化效果</button><button id="clearBtn" class="clear-result-link" @click="clearResult"><ResultActionIcon kind="clear" />清除结果</button></div></div>
        <div class="response-result-body hover-copy-box"><pre v-if="hasResult" class="console">{{ pretty(result) }}</pre><div v-else-if="running && runProgress" class="console live-progress"><div class="lp-summary"><b>正在处理 {{ runProgress.total }} 篇</b><span>已完成 {{ runProgress.success_count + runProgress.failed_count }}/{{ runProgress.total }}（成功 {{ runProgress.success_count }}<template v-if="runProgress.failed_count">，失败 {{ runProgress.failed_count }}</template>）· 累计 {{ runProgress.elapsed }}s</span></div><div class="lp-rows"><div v-for="it in runProgress.items" :key="it.index" class="lp-row" :data-st="it.status"><i>{{ it.index + 1 }}</i><span class="lp-name" :title="it.file_name">{{ it.file_name }}</span><template v-if="it.status === 'succeeded'"><b class="lp-ok">✓</b><span class="lp-time">{{ (it.elapsed_ms / 1000).toFixed(1) }}s</span></template><template v-else-if="it.status === 'failed'"><b class="lp-err">✗</b><span class="lp-time">失败</span></template><template v-else><b class="lp-run">…</b><span class="lp-time">{{ (it.elapsed_ms / 1000).toFixed(1) }}s</span></template></div></div></div><div v-else-if="requestError" class="console placeholder request-error">{{ requestError }}</div><div v-else class="console placeholder">等待测试执行...</div></div>
      </div>
    </div>
    <RequirementSupplement v-if="toolId === 'deep-cluster'" :tool-id="toolId" :mode="mode" />
  </section>
  <Teleport to="body">
    <div v-if="citationHelpOpen" id="citation-help-tooltip" ref="citationHelpBubble" class="citation-help-tooltip" role="tooltip" :style="citationHelpStyle">{{ citationHelpText }}</div>
  </Teleport>
</template>
