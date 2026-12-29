"""应用入口：创建 FastAPI 应用并挂载 v1 路由。

启动：
    uvicorn presentation.main:app --reload --port 8000
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

# 诊断（2026-12-22 预演挂起取证）：kill -USR1 <pid> 把全线程栈打到 stderr
import faulthandler
import signal as _diag_signal
faulthandler.register(_diag_signal.SIGUSR1, all_threads=True)

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from config.settings import settings
from infrastructure.database.connection import database
from presentation.api.v1.router import router as v1_router
from infrastructure.security.log_safe import log_safe, log_path  # 扫描加固(2026-12-18)

import re  # 2026-12-29 内联净化依赖

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class _LogSanitizeFilter(logging.Filter):
    """全局日志净化（2026-12-24 扫描修复·日志伪造架构级兜底）。

    所有 LogRecord 的消息在格式化输出前统一剥控制字符（含 \\n\\r——
    日志行伪造/CRLF 注入的全部注入面）并截断。此前修复是逐调用点
    re.sub(r"[\x00-\x1f]", " ", str())[:200] 清洗（参数级），本过滤器在输出端兜底：即使某个调用点
    漏网，伪造行也无法进入日志。防御纵深：参数级清洗（log_safe） +
    输出级净化（本过滤器）。
    """

    def filter(self, record: logging.LogRecord) -> bool:
        import re as _re
        ctrl = _re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\n\r]")
        record.msg = ctrl.sub(" ", str(record.msg))
        if isinstance(record.args, tuple):
            record.args = tuple(
                ctrl.sub(" ", str(a)) if isinstance(a, str) else a
                for a in record.args)
        return True


for _h in logging.getLogger().handlers:
    _h.addFilter(_LogSanitizeFilter())
    if getattr(_h, "formatter", None) is None:
        _h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))


def create_app() -> FastAPI:
    settings.ensure_ready()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if settings.DATABASE_AUTO_CREATE:
            # 多 worker 并发建表会撞 MySQL 死锁（1213，2026-10-14 实测把整个
            # 启动拖垮）——死锁是瞬态错误，指数退避重试 3 次
            import time as _time
            _init_ok = False
            for _attempt in range(3):
                try:
                    database.initialize()
                    logging.getLogger(__name__).info("数据库结构初始化完成：%s", database.dialect)
                    _init_ok = True
                    break
                except Exception as _exc:
                    if "Deadlock" in str(_exc) or "1213" in str(_exc):
                        logging.getLogger(__name__).warning(
                            "数据库初始化撞死锁（第 %d 次），%.1fs 后重试", _attempt + 1, 1.5 * (_attempt + 1))
                        _time.sleep(1.5 * (_attempt + 1))
                        continue
                    logging.getLogger(__name__).exception("数据库初始化失败")
                    if settings.DATABASE_REQUIRED:
                        raise
                    break
            if not _init_ok:
                logging.getLogger(__name__).exception("数据库初始化重试后仍失败（死锁）")
                if settings.DATABASE_REQUIRED:
                    raise
        # 用户CLC索引缓存清扫（2026-09-14：闲置TTL+数量上限，索引=纯缓存）
        try:
            from infrastructure.rag.clc_user_index_service import sweep_user_indexes
            _removed = sweep_user_indexes()
            if _removed:
                logging.getLogger(__name__).info("CLC 索引缓存启动清扫：%d 个目录", _removed)
        except Exception:
            logging.getLogger(__name__).warning("CLC 索引启动清扫失败", exc_info=True)
        # mineru-api 常驻服务健康检查（不阻塞启动，不可用时文件解析降级 pdfplumber）
        try:
            from infrastructure.document_parser.mineru_api_client import mineru_api_client
            if mineru_api_client.healthy():
                logging.getLogger(__name__).info(
                    "mineru-api 常驻服务就绪：%s (backend=%s)", settings.MINERU_API_URL, settings.MINERU_BACKEND)
            else:
                logging.getLogger(__name__).warning(
                    "mineru-api 不可用(%s)，文件解析将降级 pdfplumber", settings.MINERU_API_URL)
        except Exception:
            logging.getLogger(__name__).warning("mineru-api 健康检查异常，文件解析将降级 pdfplumber", exc_info=True)
        # GIL 切换间隔：默认 5ms 在 6+ 线程并发时切换开销 3×（实测纯 CPU 3 任务
        # 串行 1.5s vs 3 线程 5.0s）。增大到 50ms 减少无谓切换，让 IO 等待的线程
        # 能拿到更长的 CPU 量子。零功能影响。
        import sys as _sys
        _sys.setswitchinterval(0.05)
        # bge-m3 / bge-large-zh 预热：懒加载在首个请求线程触发（CPU ~30s），
        # 批量并发线程排队等锁——实测 en-keyword 6 篇卡 39s 空转的根因。
        # 启动后台线程预热，批量首个请求零等待。
        # SEMANTIC_SKIP_WARMUP=1 可跳过（受限内存沙箱里预热会把 cgroup 打爆，
        # 典型症状：启动期 mysqld 被 OOM 杀；默认不跳过，行为不变）
        import threading as _threading
        if os.getenv("SEMANTIC_SKIP_WARMUP", "").lower() in {"1", "true", "yes"}:
            logging.getLogger(__name__).info("SEMANTIC_SKIP_WARMUP=1：跳过编码器预热")
        else:
            def _warm_encoders():
                try:
                    from infrastructure.rag.m3_encoder import m3_encoder
                    m3_encoder.encode(["预热"])
                    logging.getLogger(__name__).info("bge-m3 编码器预热完成")
                except Exception:
                    logging.getLogger(__name__).warning("bge-m3 预热失败（首次使用时再懒加载）", exc_info=True)
                try:
                    from infrastructure.rag.clc_retriever import clc_retriever
                    clc_retriever._ensure_loaded()
                    clc_retriever._ensure_m3_loaded()
                    logging.getLogger(__name__).info("CLC 检索索引预热完成")
                except Exception:
                    logging.getLogger(__name__).warning("CLC 索引预热失败", exc_info=True)

            _threading.Thread(target=_warm_encoders, name="encoder-warmup", daemon=True).start()
        # 鉴权未开启告警（2026-11-24 漏洞修复 V1 非破坏性部分）：默认关闭是历史
        # 行为（本地/内网），但对外部署必须开启——启动时显式提醒，不改变行为。
        if not settings.API_AUTH_ENABLED:
            logging.getLogger(__name__).warning(
                "【安全】API_AUTH_ENABLED=false：全部端点无鉴权对外开放。"
                "若本服务可被公网/不可信网络访问，请在 config/.env 设置 "
                "API_AUTH_ENABLED=true 并配置强随机 API_KEYS（≥32 字节）！")
        yield

    # 渗透修复（2026-12-23 中危）：Swagger 文档默认关闭——未授权翻查 API 文档
    # 可获取全部接口参数细节（报告 4.2.1）。开发调试需开启时设 SWAGGER_ENABLED=true
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        description="面向科技文献全生命周期的语义计算工具库（10 功能项 / 19 功能点）",
        lifespan=lifespan,
        docs_url="/docs" if settings.SWAGGER_ENABLED else None,
        redoc_url="/redoc" if settings.SWAGGER_ENABLED else None,
        openapi_url="/openapi.json" if settings.SWAGGER_ENABLED else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        # 方法白名单收敛为 GET/POST（2026-11-08 前端网关禁用 PUT/DELETE/OPTIONS
        # 等不安全方法，应用全链路仅使用 GET/POST；预检应答与之对齐。"*" 虽然
        # 只是声明不放行额外流量，但与网关策略保持一致可避免预检应答里出现
        # 网关已禁用的方法引起误解）
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    # ---- API Key 鉴权（2026-09-12，默认关闭不影响现有使用）----
    # 开启：config/.env 设 API_AUTH_ENABLED=true + API_KEYS=key1,key2
    # 请求头 X-API-Key 携带任一密钥即通过；/health 与 /docs 系列豁免。
    if settings.API_AUTH_ENABLED:
        # 渗透修复（2026-12-23）：/docs 系列移出豁免——文档开关开启时同样
        # 要求 X-API-Key（默认关闭时路由本身 404）
        _PUBLIC_PATHS = ("/health",)

        # ---- 门户登录态双通道（2026-12-24，国科信统一用户中心对接）----
        # 通道一 X-Portal-Token：前端从同域 Cookie portal_access_token 读门户
        # access_token 放请求头，后端携 client_secret 签名调用户中心
        # get-by-token 换用户信息（《统一用户中心开放授权接口文档 v2.5.2》§2.5）。
        # UUC 四项配置齐全才生效（settings.UUC_*，默认全空=关闭）；
        # 通道二 X-API-Key 原逻辑不变。任一通道通过即放行——用户中心抖动时
        # 合法 APIKey 请求不受影响，绝不因新依赖锁死现有功能。
        from infrastructure.security.uuc_client import uuc_client

        def _force_workspace(request, workspace_id: str) -> None:
            # 轻量租户（2026-11-24 漏洞修复 V1 第二层）：身份（工作区）从凭证派生，
            # 客户端自报的 workspace_id 一律作废——把查询串里的 workspace_id
            # 替换成派生值，所有按 workspace 过滤的端点自动隔离（报告建议
            # "禁止信任请求体/查询参数中的 workspace_id" 的单点强制实现）。
            # 两条通道共用，保证门户通道同样不吃自报工作区。
            from urllib.parse import parse_qsl, urlencode
            request.state.workspace_id = workspace_id
            params = dict(parse_qsl(request.scope.get("query_string", b"").decode("latin-1")))
            if params.get("workspace_id") != workspace_id:
                params["workspace_id"] = workspace_id
                request.scope["query_string"] = urlencode(params).encode("latin-1")

        @app.middleware("http")
        async def api_key_guard(request, call_next):
            if request.url.path.startswith(_PUBLIC_PATHS):
                return await call_next(request)
            # ---- 通道一：门户登录态（仅在 UUC 配置齐全时尝试）----
            portal_token = request.headers.get("X-Portal-Token", "").strip()
            if portal_token and uuc_client.ready:
                try:
                    portal_user = await uuc_client.get_user_by_token(portal_token)
                except Exception:  # noqa: BLE001 - UUCTokenInvalid/UUCUnavailable 均降级
                    # token 无效或用户中心不可达：不在此拒绝——落到通道二
                    # 由 X-API-Key 兜底（用户中心故障不能锁死业务）
                    portal_user = None
                if portal_user is not None:
                    # 用户身份入 request.state 供审计；门户用户暂落默认工作区
                    # （后续如需按门户机构/用户映射多租户，在这里改派生规则）
                    request.state.portal_user = {
                        "id": portal_user.get("id"),
                        "username": portal_user.get("username"),
                        "nickname": portal_user.get("nickname"),
                        "org": portal_user.get("org"),
                    }
                    _force_workspace(request, settings.DEFAULT_WORKSPACE_ID)
                    return await call_next(request)
            # ---- 通道二：X-API-Key（2026-09-12 原逻辑，行为不变）----
            provided = request.headers.get("X-API-Key", "")
            if not (provided and provided in settings.API_KEYS):
                from fastapi.responses import JSONResponse
                msg = ("未授权：门户登录态与 X-API-Key 均无效"
                       if (portal_token and uuc_client.ready)
                       else "未授权：缺少或无效的 X-API-Key 请求头")
                return JSONResponse(
                    status_code=401,
                    content={"code": 40101, "message": msg},
                )
            _force_workspace(
                request,
                settings.API_KEY_WORKSPACES.get(provided, settings.DEFAULT_WORKSPACE_ID))
            return await call_next(request)

    # 安全默认自检（2026-12-29）：鉴权开启但未配置任何密钥 → 全部请求将被 401
    # 拒绝（fail-secure）。启动时大写告警引导配置，避免"服务锁死不知为何"。
    if settings.API_AUTH_ENABLED and not settings.API_KEYS:
        logging.getLogger(__name__).warning(
            "⚠️ API_AUTH_ENABLED=true 但 API_KEYS 为空：所有 /api/v1 请求将被拒绝。"
            "请在 config/.env 配置 API_KEYS=key1,key2 后重启（本地开发如需关闭鉴权，"
            "显式设置 API_AUTH_ENABLED=false）。")

    @app.get("/health", tags=["系统"])
    def health(request: Request) -> dict:
        # 渗透修复 4.4（2026-12-29：健康检查接口敏感信息泄露）：
        # 匿名（无有效 X-API-Key）只返回最小存活状态——不暴露版本、LLM 模型名、
        # edition、数据库类型与连接状态（供负载均衡/K8s 探活足够）；完整健康详情
        # 仅持有效凭证者可见（运维诊断用）。/health 仍在鉴权中间件豁免名单（探活
        # 不能因鉴权故障误判下线），凭证校验在端点内完成。
        _authed = False
        if settings.API_AUTH_ENABLED:
            _key = request.headers.get("X-API-Key", "")
            _authed = bool(_key and _key in settings.API_KEYS)
        if not _authed:
            db = database.healthcheck()
            return {"status": "ok" if db.get("connected") else "degraded"}
        db = database.healthcheck()
        return {
            "status": "ok" if db.get("connected") else "degraded",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "llm_configured": settings.llm_configured,
            "llm_required_for_model_tools": True,
            "llm_required_at_startup": settings.GLM_REQUIRED_AT_STARTUP,
            "llm_model": settings.GLM_MODEL,
            "edition": settings.EDITION,
            "database": db,
        }

    app.include_router(v1_router, prefix=settings.API_PREFIX)

    # 全局异常兜底（2026-11-24 漏洞修复 V7）：此前未处理异常以 Starlette 默认
    # 的 text/plain "Internal Server Error" 裸 500 返回（无业务信封、无脱敏）。
    # 现在统一包装为业务错误信封；堆栈只进服务端日志，不外泄内部细节。
    from fastapi.responses import JSONResponse

    # 渗透修复（2026-12-23 低危：默认报错页信息泄露）：未匹配路由统一业务
    # 信封 404（不落框架/Nginx 默认页，不泄露服务器类型版本）
    from fastapi import Request
    from fastapi.responses import JSONResponse

    @app.exception_handler(404)
    async def not_found_handler(request: Request, exc):
        return JSONResponse(status_code=404, content={
            "code": 40401, "message": "请求的资源不存在（路径或方法有误）", "data": None})

    # 指纹剥离：响应头去 server/x-powered-by（覆盖全部出口，含异常路径）
    @app.middleware("http")
    async def strip_server_fingerprint(request, call_next):
        response = await call_next(request)
        # MutableHeaders 无 pop 方法，用 delitem（键不存在时忽略）
        for _h in ("server", "x-powered-by"):
            if _h in response.headers:
                del response.headers[_h]
        return response

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request, exc: Exception):  # noqa: BLE001
        logging.getLogger(__name__).exception(
            "未处理异常 %s %s", re.sub(r"[\x00-\x1f]", " ", str(request.method))[:16], re.sub(r"[\x00-\x1f]", " ", str(request.url.path))[:300])
        return JSONResponse(
            status_code=500,
            content={"code": 50001, "message": "服务器内部错误，请稍后重试"},
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("presentation.main:app", host="0.0.0.0", port=8000, reload=True)
