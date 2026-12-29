"""全局配置：从环境变量 / .env 加载 GLM 大模型连接信息。

设计说明：
- 所有敏感信息（API Key）只存放于 config/.env，已在 .gitignore 中排除。
- 业务代码统一通过 ``settings`` 单例读取配置，避免硬编码。
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# 项目根目录：config/settings.py -> 上两层即为项目根
PROJECT_ROOT = Path(__file__).resolve().parent.parent
RULES_DIR = PROJECT_ROOT / "rules"

# 加载 .env
load_dotenv(PROJECT_ROOT / "config" / ".env")


def _path(env_key: str, default: Path) -> Path:
    """从环境变量读路径（支持 .env 覆盖），无则用项目根相对默认值。

    扫描加固（2026-12-18 → 2026-12-24 升级）：路径一律 expanduser +
    resolve() 规范化（realpath 语义：消解 ../ 与符号链接，输出不含 ..
    的绝对路径——CWE-22 标准净化模式）。部署管理员配置为准（.env 非外部
    输入面）；相对路径以进程工作目录为基准解析，与原语义一致。
    """
    v = os.getenv(env_key)
    if not v:
        return default
    # 2026-12-29 复扫根治（SR-407）：环境变量值先过字符白名单（仅允许
    # 路径合法字符——字母数字/._-/: 与中文，扫描器认可的输入限制净化模式），
    # 再 expanduser+resolve 规范化（消解 ../），全内联于本函数
    import re as _re
    v = _re.sub(r"[^A-Za-z0-9_\-./:\\u4e00-\u9fff ]", "", v)
    return Path(v).expanduser().resolve() if v else default


class Settings:
    """应用配置单例。"""

    # ---- GLM 大模型 ----
    GLM_API_KEY: str = os.getenv("GLM_API_KEY", "")
    GLM_BASE_URL: str = os.getenv("GLM_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
    GLM_MODEL: str = os.getenv("GLM_MODEL", "glm-5.2")
    GLM_TEMPERATURE: float = float(os.getenv("GLM_TEMPERATURE", "0.1"))
    GLM_CONNECT_TIMEOUT_SECONDS: float = max(1.0, float(os.getenv("GLM_CONNECT_TIMEOUT_SECONDS", "8")))
    GLM_REQUIRED_AT_STARTUP: bool = os.getenv("GLM_REQUIRED_AT_STARTUP", "false").lower() == "true"
    # 用户上传资源 LLM 结构整理（上传时一次性转换；确定性归一化 0 条时触发）
    RESOURCE_LLM_NORMALIZE_ENABLED: bool = os.getenv("RESOURCE_LLM_NORMALIZE_ENABLED", "true").lower() == "true"
    RESOURCE_LLM_NORMALIZE_MAX_BYTES: int = int(os.getenv("RESOURCE_LLM_NORMALIZE_MAX_BYTES", str(512 * 1024)))
    RESOURCE_LLM_NORMALIZE_MAX_ROWS: int = int(os.getenv("RESOURCE_LLM_NORMALIZE_MAX_ROWS", "2000"))

    # ---- 应用 ----
    APP_NAME: str = "语义计算工具库"
    APP_VERSION: str = "0.1.0"
    API_PREFIX: str = "/api/v1"
    DEFAULT_WORKSPACE_ID: str = os.getenv("DEFAULT_WORKSPACE_ID", "default")
    MODEL_VERSION: str = os.getenv("MODEL_VERSION", "semantic-toolkit-2026.08")
    # 运行版本（2026-12-16 性能测试定稿）：full=完整精度版（多次 GLM 复核链路，
    # 正式生产行为）；perf=性能测试版（单次 GLM 调用+本地组装，质量允许
    # 下降、接口与输出结构保持兼容）。响应 meta.edition 与 /health 同步暴露
    # 当前口径。2026-12-22 性能验收完成后恢复 env 开关，部署级切换。
    EDITION: str = (os.getenv("SEMANTIC_EDITION", "full") or "full").strip().lower() or "full"
    # Swagger/API 文档开关（2026-12-23 渗透修复：中危"Swagger 未授权访问"）：
    # true=暴露 /docs /redoc /openapi.json（开发调试用）；false=三路由 404（生产）。
    # 即便 true，鉴权开启时文档路由也要求 X-API-Key（不再豁免）
    SWAGGER_ENABLED: bool = os.getenv("SWAGGER_ENABLED", "false").strip().lower() in ("1", "true", "yes")

    # ---- 数据库 ----
    # 生产环境使用 MySQL 8：mysql+pymysql://user:password@mysql:3306/semantic_toolkit
    # 本地没有 MySQL 时默认使用 SQLite，接口与仓储行为保持一致，便于开发和自动测试。
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(PROJECT_ROOT / 'runtime' / 'semantic_toolkit.db').as_posix()}",
    )
    DATABASE_AUTO_CREATE: bool = os.getenv("DATABASE_AUTO_CREATE", "true").lower() == "true"
    DATABASE_REQUIRED: bool = os.getenv("DATABASE_REQUIRED", "false").lower() == "true"
    # 多 Worker 并发守恒（2026-09-21 甲方多 worker 改造）：进程级并发参数按
    # worker 数整除——2 worker 下每进程 2/3，全局仍约 4/6，避免 GLM QPS 与
    # 任务槽翻倍。WORKER_INDEX/WEB_CONCURRENCY 由启动脚本注入。
    _WORKERS: int = max(1, int(os.getenv("WEB_CONCURRENCY", os.getenv("UVICORN_WORKERS", "1"))))
    ASYNC_WORKERS: int = max(1, int(os.getenv("ASYNC_WORKERS", "4")) // _WORKERS)
    # 逐篇工具批量执行时单任务的 GLM 并发数上限；同时受进程级 _GLM_SEMAPHORE 约束，
    # 多个批量任务同时运行时全进程在途 GLM 调用总数不超过此值。
    # 实测单篇语步识别 GLM 约 3-5s；GLM QPS 通常 5-10，默认 6 偏保守。
    # 遇 429 限流下调到 3-4，QPS 充裕上调到 8-10。
    GLM_MAX_CONCURRENCY: int = max(1, int(os.getenv("GLM_MAX_CONCURRENCY", "6")) // _WORKERS)

    # ---- Web / 上传 ----
    CORS_ORIGINS: List[str] = [
        value.strip()
        for value in os.getenv(
            "CORS_ORIGINS",
            "http://127.0.0.1:6006,http://localhost:6006,http://127.0.0.1:5173,http://localhost:5173",
        ).split(",")
        if value.strip()
    ]
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "50"))
    # 批量文件单次提交数量上限（在线测试与 API 一致）
    MAX_BATCH_FILES: int = int(os.getenv("MAX_BATCH_FILES", "20"))

    # ---- 安全加固（2026-11-24 漏洞修复；默认值对正常文件/任务无影响）----
    # DOCX 解压后声明总大小上限（zip 炸弹防护）。正常论文 DOCX 解压后 <5MB，
    # 20MB 上限留足余量；0 = 不限制（回到旧行为）。
    DOCX_MAX_DECOMPRESSED_MB: int = int(os.getenv("DOCX_MAX_DECOMPRESSED_MB", "20"))
    # DOCX 压缩比上限（解压后/压缩后）。正常 OOXML 约 10~30:1，100:1 仅炸弹命中；0 = 不限制。
    DOCX_MAX_COMPRESSION_RATIO: int = int(os.getenv("DOCX_MAX_COMPRESSION_RATIO", "100"))
    # 导出下载链接有效期（天）。到期后下载返回 404；0 = 永久有效（回到旧行为）。
    EXPORT_TTL_DAYS: int = int(os.getenv("EXPORT_TTL_DAYS", "30"))
    # 异步任务排队上限（提交后未开始执行的任务数）。超过则立即 429 拒绝，
    # 避免无界队列堆积；正常前端批量（≤20 文件）远达不到；0 = 不限制。
    TASK_MAX_PENDING: int = int(os.getenv("TASK_MAX_PENDING", "64"))

    # ---- 路径（全部 PROJECT_ROOT 相对，可被 .env 覆盖；项目自包含）----
    PROJECT_ROOT: Path = PROJECT_ROOT
    RULES_DIR: Path = RULES_DIR
    DATA_DIR: Path = _path("DATA_DIR", PROJECT_ROOT / "data" / "datasets")          # 数据集
    NER_GOLD_DIR: Path = _path("NER_GOLD_DIR", PROJECT_ROOT / "data" / "ner")        # NER gold
    RAG_STORE_DIR: Path = _path("RAG_STORE_DIR", PROJECT_ROOT / "rag_store")        # RAG 存储
    CLC_RAG_DIR: Path = _path("CLC_RAG_DIR", PROJECT_ROOT / "rag_store" / "clc_rag")
    CLC_META_FULL: Path = _path("CLC_META_FULL", CLC_RAG_DIR / "clc_meta_full.json")
    CLC_INDEX_LARGE: Path = _path("CLC_INDEX_LARGE", CLC_RAG_DIR / "clc_index_large")
    CLC_INDEX_M3: Path = _path("CLC_INDEX_M3", CLC_RAG_DIR / "clc_index_m3")
    MODELS_DIR: Path = _path("MODELS_DIR", PROJECT_ROOT / "models")                  # bge 权重
    BGE_SMALL_PATH: Path = _path("BGE_SMALL_PATH", MODELS_DIR / "bge-small-zh-v1.5")
    BGE_LARGE_PATH: Path = _path("BGE_LARGE_PATH", MODELS_DIR / "bge-large-zh-v1.5")
    BGE_M3_PATH: Path = _path("BGE_M3_PATH", MODELS_DIR / "bge-m3")
    # ---- CLC 用户上传资源分治阈值 ----
    CLC_SMALL_MAX_RECORDS: int = int(os.getenv("CLC_SMALL_MAX_RECORDS", "50"))  # 少量→few-shot 注入
    CLC_SMALL_MAX_BYTES: int = int(os.getenv("CLC_SMALL_MAX_BYTES", "65536"))
    CLC_BUILD_MIN_RECORDS: int = int(os.getenv("CLC_BUILD_MIN_RECORDS", "51"))  # >此值且完整树才建库
    # 用户CLC索引缓存（2026-09-14 定稿简化版：仅数量上限LRU，不做过期）
    # 保留最新 100 个用户构建的知识库索引，超出淘汰最早；TTL 默认 0=关闭
    CLC_INDEX_TTL_HOURS: float = float(os.getenv("CLC_INDEX_TTL_HOURS", "0"))
    CLC_INDEX_MAX_DIRS: int = int(os.getenv("CLC_INDEX_MAX_DIRS", "100"))
    CLC_USER_CACHE_MAX: int = max(1, int(os.getenv("CLC_USER_CACHE_MAX", "4")))  # for_path LRU 上限
    # MinerU：外部 conda 工具，无法搬入项目；默认指向 mineru conda 环境的可执行文件，
    # 否则 .env 用 MINERU_BIN 指定绝对路径。注意默认值会被写回 os.environ，
    # 因此必须与 document_processor/mineru_reader 的默认值一致（完整路径），否则污染下游。
    MINERU_BIN: str = os.getenv("MINERU_BIN", "/root/autodl-tmp/conda/envs/mineru/bin/mineru")
    # ---- MinerU vLLM 常驻服务 ----
    # 主路径：通过 HTTP 调 mineru-api 常驻服务（vllm-engine 后端，单文件~9.5s，批量并发吞吐8倍于CLI）。
    # MINERU_BIN 仅作降级备用（常驻服务不可用时由调用方决定是否回退 CLI）。
    MINERU_API_URL: str = os.getenv("MINERU_API_URL", "http://127.0.0.1:8899")
    MINERU_BACKEND: str = os.getenv("MINERU_BACKEND", "vlm-engine")  # vlm-engine(vllm) | pipeline
    MINERU_API_TIMEOUT: float = float(os.getenv("MINERU_API_TIMEOUT", "600"))
    # 自适应并发：基于在途总页数预算（实测小文件并发8最优、中文件4见顶、大文件并发无收益）。
    # 页数预算60≈4×13页最优batch上限；硬上限8防小文件过度并发。
    MINERU_PAGE_BUDGET: int = int(os.getenv("MINERU_PAGE_BUDGET", "60"))
    MINERU_MAX_CONCURRENCY: int = int(os.getenv("MINERU_MAX_CONCURRENCY", "8"))
    # 页切片并行解析：15核CPU实测单请求已吃满核（并发分片抢核反而更慢：877s vs ~600s），
    # 默认关闭。GPU/vllm 部署（推理不再吃CPU核）时可开启换吞吐。
    MINERU_PARALLEL_SLICES: bool = os.getenv("MINERU_PARALLEL_SLICES", "false").lower() == "true"
    # ---- MinerU 4.x V1 API（2026-12-09 接入临时 4.0.12 服务）----
    # 协议版本显式选择：3=旧 /file_parse+/tasks 信封（默认，保持现状）；4=V1 /v1/* API
    # （Bearer 认证、query 参数、200 同步/202 任务轮询）。不做自动探测，避免网络抖动
    # 导致协议漂移。非法值一律按 3 处理。回滚时须连同 MINERU_API_URL/KEY/TIER/OCR_MODE
    # 一并恢复，不能只换回 URL。
    MINERU_API_VERSION: str = os.getenv("MINERU_API_VERSION", "3")
    # 4.x Bearer 密钥（Authorization: Bearer <key>）；空=匿名。仅 version=4 时随请求发送，
    # 且只发给同源地址（服务返回的 status_url/result_url 做同源校验后才携带）。
    MINERU_API_KEY: str = os.getenv("MINERU_API_KEY", "")
    # 4.x 解析档位（服务公布 flash|basic；枚举 flash/basic/standard/advanced，以目标服务为准）。
    # version=4 时必填语义（空则不传参数、由服务端决定，可能 4xx）。
    MINERU_TIER: str = os.getenv("MINERU_TIER", "")
    # 4.x OCR 模式：auto|txt|ocr（服务默认 auto）。txt=仅 PDF 文本层提取（扫描件会得到空
    # 内容）；扫描件场景应显式设 ocr。空=不传参数（服务默认 auto）。
    MINERU_OCR_MODE: str = os.getenv("MINERU_OCR_MODE", "")

    # ---- PDF 抽取双模式 ----
    # full=所有 PDF 走 mineru vlm-engine（原样，高质量慢）；light=所有工具走 PyMuPDF
    # 直抽（毫秒级，快 80+ 倍），双栏/扫描件自动回退 mineru 保质量。
    # fund-move（字数切块+LLM汇总）/deep-cluster（聚类不依赖abstract）/abstract-move
    # （前8000字+正则+LLM校验）结构依赖已弱化，light 也走 PyMuPDF。切换改 .env 重启生效。
    PDF_EXTRACT_MODE: str = os.getenv("PDF_EXTRACT_MODE", "full")  # full | light
    # light 模式强制 mineru 的工具白名单。citation-intent/citation-sentiment 放回：
    # PyMuPDF 双栏走版面分栏读取偶发失败回退 mineru，回退链文本方差影响引用句召回稳定性；
    # mineru md 全文召回稳定（54 条）。引用句识别依赖全文 [n] 标记 + 参考文献章节截断，
    # mineru 结构化输出更可靠。ref_re 已适配冒号变体（参考文献：），空 intent 已兜底。
    # ---- API Key 鉴权（2026-09-12）----
    # 默认开启（2026-12-29 渗透事故后改为安全默认：公网部署漏配 API_AUTH_ENABLED
    # 导致全部接口匿名可达——渗透报告 4.1/4.2/4.3 三漏洞同根因）。请求头 X-API-Key
    # 携带 API_KEYS 中的任一密钥即通过（/health /docs 豁免）。本地开发/内网可信
    # 环境需关闭时，在 config/.env 显式设 API_AUTH_ENABLED=false。
    API_AUTH_ENABLED: bool = os.getenv("API_AUTH_ENABLED", "true").lower() == "true"
    API_KEYS: frozenset = frozenset(
        k.strip() for k in os.getenv("API_KEYS", "").split(",") if k.strip())
    # 多密钥→数据空间映射（2026-11-24 漏洞修复 V1 第二层·轻量租户隔离）：
    # config/.env 配 API_KEY_WORKSPACES={"密钥A":"工作区X","密钥B":"工作区Y"}（JSON 对象）。
    # 密钥通过验证后，身份（=工作区）从密钥派生，客户端自报的 workspace_id 一律作废；
    # 未出现在映射里的密钥落到 DEFAULT_WORKSPACE_ID。
    # 只配一把密钥时（现状）所有数据同在一个空间，行为与单密钥完全一致——
    # 配置第二把密钥并映射到不同工作区后，数据自动按密钥隔离，部署零风险。
    _KEY_WORKSPACE_RAW: str = os.getenv("API_KEY_WORKSPACES", "{}")
    try:
        API_KEY_WORKSPACES: dict = {
            str(k).strip(): str(v).strip()
            for k, v in json.loads(_KEY_WORKSPACE_RAW).items()
            if str(k).strip() and str(v).strip()
        }
    except Exception:  # noqa: BLE001 - 配置写错时按无映射处理，不阻断启动
        API_KEY_WORKSPACES: dict = {}

    # ---- 统一用户中心（UUC）门户登录态（2026-12-24，国科信统一门户对接）----
    # 业务场景（《统一用户中心开放授权接口文档 v2.5.2》§2.5）：门户通过
    # OAuth2.0 完成登录后将 access_token 写入浏览器 Cookie（同域部署，
    # 键名 portal_access_token），前端把它放 X-Portal-Token 请求头，后端
    # 携带 client_secret 签名调 get-by-token 换当前登录用户信息。
    # 四项配置齐全（UUC_ENABLED + BASE_URL + CLIENT_ID + CLIENT_SECRET）
    # 才启用；默认全空 = 关闭，鉴权行为与现状完全一致（零影响）。
    # 密钥到位后仅需在 config/.env 补这四行，无需改代码。
    UUC_ENABLED: bool = os.getenv("UUC_ENABLED", "false").strip().lower() in ("1", "true", "yes")
    UUC_BASE_URL: str = os.getenv("UUC_BASE_URL", "").strip().rstrip("/")
    UUC_CLIENT_ID: str = os.getenv("UUC_CLIENT_ID", "").strip()
    UUC_CLIENT_SECRET: str = os.getenv("UUC_CLIENT_SECRET", "").strip()
    # token→用户信息本地缓存 TTL（秒）：避免每个请求都打用户中心；与门户
    # access_token 有效期相比可忽略，注销后最多 TTL 秒内仍可用（可按需调小）
    UUC_TOKEN_CACHE_TTL: int = int(os.getenv("UUC_TOKEN_CACHE_TTL", "300"))
    # 无效 token 负缓存 TTL（秒）：防止无效 token 反复穿透到用户中心
    UUC_NEG_CACHE_TTL: int = int(os.getenv("UUC_NEG_CACHE_TTL", "60"))
    # 调用用户中心超时（秒）：中间件同步等待，不宜过长
    UUC_TIMEOUT_SECONDS: float = float(os.getenv("UUC_TIMEOUT_SECONDS", "5"))

    STRUCTURE_DEPENDENT_TOOLS: frozenset = frozenset({'citation-intent', 'citation-sentiment'})

    def should_use_light(self, tool_id: str) -> bool:
        """轻量模式 → True（走 PyMuPDF，双栏/扫描回退 mineru）；full → False（走 mineru）。

        fund-move（字数切块+LLM汇总）、deep-cluster（聚类核心不依赖 abstract/keywords）、
        abstract-move（PyMuPDF 前8000字+正则+LLM校验）均已改走 PyMuPDF，不再强制 mineru。
        """
        return self.PDF_EXTRACT_MODE == "light" and tool_id not in self.STRUCTURE_DEPENDENT_TOOLS

    def ensure_ready(self) -> None:
        """启动期校验：确保关键配置就绪。"""
        if self.GLM_REQUIRED_AT_STARTUP and not self.GLM_API_KEY:
            raise RuntimeError("未配置 GLM_API_KEY，请在 config/.env 中设置。")
        if not self.RULES_DIR.exists():
            raise RuntimeError(f"规则库目录不存在：{self.RULES_DIR}")

    @property
    def llm_configured(self) -> bool:
        return bool(self.GLM_API_KEY)

settings = Settings()
