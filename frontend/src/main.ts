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
function notifyPortalPageReady() {
  if (!isInIframe) return
  try {
    portalReady('semantic-toolkit', document.title)
    console.info('[iframe-bridge] 已发送 page.ready（protocol=iframe-bridge）')
  } catch (e) {
    console.warn('[iframe-bridge] page.ready 发送失败', e)
  }
}
if (document.readyState === 'complete') {
  notifyPortalPageReady()
} else {
  window.addEventListener('load', notifyPortalPageReady)
}
