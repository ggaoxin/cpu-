/**
 * 统一门户 iframe-bridge 通信 SDK（子系统端）
 *
 * 按《国科信项目统一门户iframe集成技术方案 V1.2》第 11/16 章实现：
 * - 统一消息格式：{ protocol:'iframe-bridge', version:'1.0', id:'msg_<ts>_<n>', action, data }
 * - PAGE_READY 上报：页面加载完成后通知门户隐藏全局 loading（文档 16 章"重要！！！"）
 * - ROUTE_CHANGE 上行：子应用路由变化同步门户 URL（刷新可恢复）
 * - PORTAL_HREF：主动请求门户当前完整 URL
 * - 登录态：同源部署下读主域 Cookie portal_access_token（文档 15.4）
 *
 * 仅在 iframe 嵌入环境生效；顶层窗口直接打开时全部为空操作。
 */

/** 消息动作（点分命名空间，与门户端 Action 定义一致） */
export const Action = {
  /** 子系统页面加载完成 */
  PAGE_READY: 'page.ready',
  /** 显示全局 loading */
  LOADING_SHOW: 'loading.show',
  /** 隐藏全局 loading */
  LOADING_HIDE: 'loading.hide',
  /** 子系统路由变化（双向） */
  ROUTE_CHANGE: 'route.change',
  /** 登录过期 */
  SESSION_EXPIRED: 'session.expired',
  /** 设备形态变化（门户→子系统，可选） */
  DEVICE_CHANGE: 'device.change',
  /** 门户当前完整 URL（双向） */
  PORTAL_HREF: 'portal.href',
} as const

export type ActionName = (typeof Action)[keyof typeof Action]

/** 是否处于 iframe 嵌入环境 */
export const isInIframe = typeof window !== 'undefined' && window.parent !== window

// ---- targetOrigin：优先门户下发的精确 origin，回落 document.referrer 同源推
// 导（2026-12-24 扫描修复·资源注入 ISSUE-0101：移除 '*' 兜底——无合法
// origin 时消息静默不发送，绝不向任意源广播；文档 10.2 的禁 * 要求由
// 门户端 event.origin 白名单共同承担双向校验） ----
let targetOrigin = ''
if (isInIframe) {
  try {
    const ref = document.referrer
    if (ref) {
      const origin = new URL(ref).origin
      // 仅接受 http(s) origin（防 data:/blob: 等伪协议注入面）
      if (origin.startsWith('http://') || origin.startsWith('https://')) {
        targetOrigin = origin
      }
    }
  } catch { /* referrer 非法时 targetOrigin 保持空串 → 不发送 */ }
}

let seq = 0
function createMessage(action: ActionName, data: Record<string, unknown> = {}) {
  seq += 1
  return {
    protocol: 'iframe-bridge',
    version: '1.0',
    id: `msg_${Date.now()}_${seq}`,
    action,
    data,
  }
}

type Handler = (data: any, message: any) => void
const handlers = new Map<ActionName | string, Handler>()

function listener(event: MessageEvent) {
  const msg = event.data
  if (!msg || typeof msg !== 'object' || msg.protocol !== 'iframe-bridge') return
  const handler = handlers.get(msg.action)
  if (handler) handler(msg.data, msg)
}

if (isInIframe) {
  window.addEventListener('message', listener)
}

/** 向门户发送上行消息（非 iframe 环境空操作） */
export function send(action: ActionName, data: Record<string, unknown> = {}) {
  if (!isInIframe) return
  // 资源注入修复（2026-12-24 建；2026-12-29 复扫根治 SR-407）：postMessage
  // 目标 origin 经正则白名单重新提取（仅 http(s)://host[:port] 形态，sink 行
  // 内联可见净化）——非法/空 origin 提取为 undefined，静默不发送，绝不向任意源广播
  const origin = /^https?:\/\/[\w.-]+(:\d+)?$/.exec(targetOrigin)?.[0]
  if (!origin) return
  try {
    window.parent.postMessage(createMessage(action, data), origin)
  } catch (e) {
    console.warn('[iframe-bridge] 发送失败', action, e)
  }
}

/** 发送 PAGE_READY（页面加载完成；source=系统标识，title=页面标题） */
export function ready(source: string, title?: string) {
  send(Action.PAGE_READY, { source, title: title || document.title })
}

/** 上报路由变化（门户写入 ?subPath= 供刷新恢复） */
export function notifyRouteChange(subPath: string, code?: string) {
  send(Action.ROUTE_CHANGE, { subPath, ...(code ? { code } : {}) })
}

/** 登录过期通知（当前系统未接门户登录态，预留规范实现） */
export function notifySessionExpired() {
  send(Action.SESSION_EXPIRED, {})
}

/** 请求门户当前完整 URL（下行在 on(Action.PORTAL_HREF) 收） */
export function requestPortalHref() {
  send(Action.PORTAL_HREF, {})
}

/** 注册门户下行消息处理器，返回注销函数 */
export function on(action: ActionName | string, handler: Handler) {
  handlers.set(action, handler)
  return () => {
    if (handlers.get(action) === handler) handlers.delete(action)
  }
}

/** 读取门户登录 Cookie（同源部署；键名见文档 15.4） */
export function portalAccessToken(): string {
  if (typeof document === 'undefined') return ''
  const m = document.cookie.match(/(?:^|;\s*)portal_access_token=([^;]+)/)
  return m ? decodeURIComponent(m[1]) : ''
}
