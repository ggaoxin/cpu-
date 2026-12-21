import { createApp } from 'vue'
import App from './App.vue'
import './styles/prototype.generated.css'
import './styles/app.css'

document.body.classList.add('figma-ui-v717')

// 页面滚轮交给浏览器原生滚动（步长/平滑/滚动链均由浏览器处理）。
// 原型 CSS 给嵌套滚动容器加了 overscroll-behavior: contain 会导致边界卡住滚轮，
// 该问题改由 app.css 的 overscroll-behavior 覆盖统一解决，不再全局拦截 wheel 事件。

const app = createApp(App)
app.mount('#app')

// ── 门户 iframe 集成（2026-12-21 按《国科信项目统一门户iframe集成技术方案
// V1.2》正式对接，替换 12-18 的临时通用格式）────────────────────────────
// 规范消息格式（文档 11.2/16 章）：{ protocol:'iframe-bridge', version:'1.0',
// id, action:'page.ready', data }。此前发的是裸字符串/自定义字段对象，门户
// 按 protocol 标识过滤无关 message → 收不到 → 超时弹"暂时无法完成操作"。
// 附带：路由变化上报（门户 ?subPath= 刷新恢复）、登录 Cookie 读取预留。
import { ready as portalReady, isInIframe } from './messenger'
let portalReadySent = 0
function notifyPortalPageReady(stage: string) {
  if (!isInIframe) return
  portalReadySent += 1
  try {
    // 多阶段上报（2026-12-21 联调：门户超时窗口内未必等到重量级 load）：
    // DOM 就绪即首报（最快路径），应用挂载补报，整页 load 终报——门户侧
    // 任何时机注册的监听、任何长度的超时窗口都能命中其中一次
    portalReady('semantic-toolkit', document.title)
    console.info(`[iframe-bridge] page.ready 已上报（第${portalReadySent}次·${stage}）`)
  } catch (e) {
    console.warn('[iframe-bridge] page.ready 发送失败', e)
  }
}
if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => notifyPortalPageReady('dom-ready'))
} else {
  notifyPortalPageReady('dom-ready')
}
// 应用挂载完成后补报（Vue 挂载可能早于/晚于 load，两者独立兜底）
notifyPortalPageReady('app-mounted')
if (document.readyState === 'complete') {
  notifyPortalPageReady('window-load')
} else {
  window.addEventListener('load', () => notifyPortalPageReady('window-load'))
}
