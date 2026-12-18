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

// ── 门户 iframe 内嵌就绪通知（2026-12-18 门户对接改造）──────────────────────
// 门户通过 iframe 嵌入本系统，等待子页面加载完成后向父窗口 postMessage
// PAGE_READY 才关闭自己的加载动画——此前前端从未发送该消息，门户侧表现为
// 一直加载中。规范由门户方口头约定（统一用户中心接口文档 v2.5.2 不含此协议），
// 因此按通用口径实现，兼容多种消息形态：
//   ① 字符串 'PAGE_READY'
//   ② { type: 'PAGE_READY' } / { event: 'PAGE_READY' } 对象
// 顶层窗口（未被嵌入）时不发送；targetOrigin 用 '*'（就绪通知不含敏感数据，
// 且门户精确 origin 未知，避免不匹配导致收不到）。
function notifyPortalPageReady() {
  try {
    if (window.parent === window) return  // 非 iframe 环境，无需通知
    window.parent.postMessage('PAGE_READY', '*')
    window.parent.postMessage({ type: 'PAGE_READY', event: 'PAGE_READY' }, '*')
    console.info('[门户对接] 已向父窗口发送 PAGE_READY')
  } catch (e) {
    console.warn('[门户对接] PAGE_READY 发送失败', e)
  }
}
if (document.readyState === 'complete') {
  notifyPortalPageReady()
} else {
  window.addEventListener('load', notifyPortalPageReady)
}
