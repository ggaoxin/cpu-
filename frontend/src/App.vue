<script setup lang="ts">
import { computed, ref } from 'vue'
import { groups as generatedGroups } from './data/prototype.generated.js'
import { tools } from './data/tool-overrides'
import type { InputMode, ToolGroup } from './types'
import ToolSidebar from './components/ToolSidebar.vue'
import DocumentationPanel from './components/DocumentationPanel.vue'
import OnlineTester from './components/OnlineTester.vue'
import VisualizationModal from './components/VisualizationModal.vue'
import { modesFor, responseFor, supportsVisualization } from './utils/tooling'
import { appPath } from './services/api'
import { notifyRouteChange, isInIframe, on as onPortalMessage, Action as PortalAction } from './messenger'

// The last tool-definition patch in V7.74 is the source of truth for both the
// page heading and its sidebar label. Keeping one label source prevents tiny
// late-prototype naming corrections from drifting between the two locations.
const groups = (generatedGroups as ToolGroup[]).map((group) => ({
  ...group,
  items: group.items.map(([id, label]) => [id, tools[id]?.title || label] as [string, string])
}))

// 每个工具一个独立路由 /tool/<toolId>：页面加载时按 URL 解析当前工具，
// 直链打开、刷新、浏览器回退/前进都按路由渲染对应工具页。
// 前缀可选：兼容子路径部署（/dma/sem/tool/x）与不带前缀的旧链接（/tool/x）。
const TOOL_ROUTE_RE = new RegExp(`^(?:${appPath('')})?/tool/([a-z0-9-]+)/?$`)
function toolIdFromLocation(): string {
  if (typeof window === 'undefined') return ''
  const match = window.location.pathname.match(TOOL_ROUTE_RE)
  return match && tools[match[1]] ? match[1] : ''
}
const activeId = ref(toolIdFromLocation() || 'zh-abstract-move')
// 门户嵌入模式（文档 5.3/12.2）：门户 iframe 地址附加 embed=true ——嵌入时
// 隐藏子系统自身侧栏/面包屑/页脚（统一导航由门户提供），独立打开保持原样；
// 无 embed 参数但确在 iframe 内时也按嵌入处理（门户未带参的兜底）
const embedded = new URLSearchParams(window.location.search).get('embed') === 'true' || isInIframe
// 侧栏开关:桌面端=收起/展开左栏;移动端(≤900px)=抽屉滑出/收起
const sidebarOpen = ref(true)
if (typeof window !== 'undefined' && window.innerWidth <= 900) sidebarOpen.value = false
const content = ref<HTMLElement | null>(null)
const modalOpen = ref(false)
const modalPreview = ref(false)
const currentResponse = ref<unknown>(null)
const tool = computed(() => tools[activeId.value])

// 独立页面路由：浏览器标签标题随当前工具页同步（如「深度聚类工具 · 语义计算工具库」）
document.title = `${tool.value.title} · 语义计算工具库`

function selectTool(id: string) {
  // 「语义计算工具库」子菜单：SPA 局部切换（2026-09-21 甲方反馈：此前
  // window.location.assign 整页跳转——重新加载整个 JS 包、白屏一闪，切换
  // 不流畅；别人的系统无刷新感。改 history.pushState 只换组件不刷新：
  // 地址栏更新、产生历史记录、组件因 :key 变化重挂载，全部局部完成）。
  if (!tools[id] || id === activeId.value) return
  activeId.value = id
  modalOpen.value = false
  currentResponse.value = null
  history.pushState({}, '', appPath(`/tool/${id}`))
  document.title = `${tools[id].title} · 语义计算工具库`
  if (embedded) notifyRouteChange(`/tool/${id}`)   // 门户同步 ?subPath（刷新恢复）
  content.value?.scrollTo({ top: 0 })
}

// 门户下行（文档 15.4）：PAGE_READY 后门户下发 { code, subPath?, isMobile } ——
// 深链恢复：刷新门户页时它把 subPath 透传回来，我们据此恢复对应工具页
if (embedded) {
  onPortalMessage(PortalAction.ROUTE_CHANGE, (data) => {
    const sub = String(data?.subPath || '')
    const m = sub.match(/\/tool\/([a-z0-9-]+)/)
    if (m && tools[m[1]] && m[1] !== activeId.value) {
      activeId.value = m[1]
      modalOpen.value = false
      history.replaceState({}, '', appPath(`/tool/${m[1]}`))
      document.title = `${tools[m[1]].title} · 语义计算工具库`
    }
  })
}

// 浏览器返回/前进：按当前 URL 恢复工具（pushState 路由的配套监听）
window.addEventListener('popstate', () => {
  const id = toolIdFromLocation() || 'zh-abstract-move'
  if (tools[id] && id !== activeId.value) {
    activeId.value = id
    modalOpen.value = false
    document.title = `${tools[id].title} · 语义计算工具库`
    if (embedded) notifyRouteChange(`/tool/${id}`)
  }
})
function visualize(response: unknown) { currentResponse.value = response; modalPreview.value = false; modalOpen.value = true }
function previewVisualization(mode: InputMode) {
  if (!supportsVisualization(activeId.value)) return
  currentResponse.value = responseFor(tool.value, mode)
  modalPreview.value = true
  modalOpen.value = true
}
</script>

<template>
  <div class="platform-frame-v640" :class="[{ 'sidebar-open': sidebarOpen, 'sidebar-collapsed': !sidebarOpen, 'portal-embedded': embedded }]">
    <template v-if="!embedded">
      <div v-if="sidebarOpen" class="mobile-sidebar-backdrop" @click="sidebarOpen = false"></div>
      <button v-else class="mobile-nav-fab" type="button" aria-label="打开导航" @click="sidebarOpen = true">☰ 导航</button>
    </template>
    <div class="app">
      <ToolSidebar v-if="!embedded" :groups="groups" :active-id="activeId" @select="selectTool" />
      <main ref="content" class="content-wrap">
        <div class="page-shell">
          <div v-if="!embedded" class="document-page-header">
            <div class="breadcrumb"><span>算法中心</span><span class="slash">/</span><span>语义计算工具库</span><span class="slash">/</span><strong>{{ tool.title }}</strong></div>
            <!-- 算法目录入口已移除（2026-10-13 集成定稿）：集成方系统统一设计导航，页面不再自带
                 （2026-10-20 上游 998eb62 曾恢复入口，按用户决定再次移除；
                  上游 58524b0 已同样移除并删除组件，双方一致） -->
          </div>
          <section class="main-card">
            <div class="hero">
              <h1>{{ tool.title }}</h1>
              <p>{{ tool.description }}</p>
              <div class="tag-row"><div class="tag-box"><b>功能特点</b><i aria-hidden="true"></i><span>{{ tool.features }}</span></div><div class="tag-box"><b>适用场景</b><i aria-hidden="true"></i><span>{{ tool.scenarios }}</span></div></div>
            </div>
            <div v-if="activeId === 'domain-classify'" class="clc-tree-link-v756"><a :href="appPath('/clc-tree.html')" target="_blank" rel="noopener">查看专业领域中图分类法（CLC）标准分类体系 ↗</a><small>覆盖 22 个一级 / 182 个二级 / 35,000+ 个三级类目</small></div>
            <div v-if="activeId === 'citation-intent'" class="clc-tree-link-v756"><a :href="appPath('/citation-corpus.html')" target="_blank" rel="noopener">查看引用句意图标注语料 ↗</a><small>SciCite 8,190 条标注引用句 · 背景介绍 / 引入研究方法 / 结果比较 三类</small></div>
            <div v-if="activeId === 'definition-detect'" class="clc-tree-link-v756"><a :href="appPath('/definition-corpus.html')" target="_blank" rel="noopener">查看概念定义句标注语料 ↗</a><small>DEFT 16,314 句标注 · 定义句 4,997 / 非定义句 11,317 · 七个学科主题</small></div>
            <div v-if="activeId === 'domain-ner'" class="clc-tree-link-v756"><a :href="appPath('/domain-ner-corpus.html')" target="_blank" rel="noopener">查看专业领域命名实体标注语料 ↗</a><small>医学 · 化学 · 物理 三领域 340,042 条 BIO 标注（15,935 句）· 句内实体高亮</small></div>
            <DocumentationPanel :key="`${activeId}-docs`" :tool="tool" />
            <OnlineTester :key="`${activeId}-test`" :tool-id="activeId" :tool="tool" @visualize="visualize" @preview="previewVisualization" />
          </section>
          <div v-if="!embedded" class="footer-note">语义计算工具库</div>
        </div>
      </main>
    </div>
  </div>
  <VisualizationModal :open="modalOpen" :preview="modalPreview" :tool-id="activeId" :tool="tool" :response="currentResponse" @close="modalOpen = false" />
</template>
