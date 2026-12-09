"""MinerU 常驻 API 服务的 HTTP 客户端（替代 CLI subprocess 调用）。

双协议支持（2026-12-09 接入 MinerU 4.x V1 API）：
- MINERU_API_VERSION=3（默认，行为与历史版本完全一致）：POST /file_parse（form 参数）
  + 3.x 异步任务信封轮询 GET /tasks/{id}；无认证。
- MINERU_API_VERSION=4：POST /v1/file_parse（query 参数：tier/ocr_mode/page_range/
  wait_timeout/output_formats）+ Bearer 认证；200 同步结果 / 202 任务信封 → 轮询
  status_url → completed 后取 result_url。所有服务端返回的 URL 先做同源校验，
  Bearer 密钥只发给 base_url 同源地址，异源（预签名）URL 走匿名客户端。

两套协议对上层调用方统一返回 {md_content, content_list, pages}；页数始终由本地
pypdfium2 计数（_count_pages），不依赖服务端字段。

参考 infrastructure/llm/glm_client.py 的 httpx + 超时 + 单例模式。
httpx.Client 线程安全，可被多个 asyncio.to_thread 并发共享（连接池复用）。
"""
from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx

from config.settings import settings

logger = logging.getLogger(__name__)


class MineruApiClient:
    """MinerU 常驻 API 服务的 HTTP 客户端。"""

    def __init__(self) -> None:
        # 未配置或服务不可达时也允许构造（服务可启动）；真正依赖在 parse_pdf 中容错。
        self.base_url = settings.MINERU_API_URL.rstrip("/")
        self._version = self._normalize_version(getattr(settings, "MINERU_API_VERSION", "3"))
        self._tier = str(getattr(settings, "MINERU_TIER", "") or "").strip()
        self._ocr_mode = str(getattr(settings, "MINERU_OCR_MODE", "") or "").strip()
        self._api_key = str(getattr(settings, "MINERU_API_KEY", "") or "")
        headers: Dict[str, str] = {}
        if self._version == "4" and self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        self._client = httpx.Client(
            base_url=self.base_url,
            timeout=httpx.Timeout(settings.MINERU_API_TIMEOUT, connect=10.0),
            headers=headers,
        )
        # 异源下载专用（预签名 URL 自带授权）：绝不携带 Bearer，惰性创建
        self._anon_client: Optional[httpx.Client] = None
        self._backend = settings.MINERU_BACKEND  # 仅 3.x 协议使用

    @staticmethod
    def _normalize_version(raw: Any) -> str:
        v = str(raw or "3").strip()
        if v not in ("3", "4"):
            logger.warning("MINERU_API_VERSION=%r 非法（合法值 3|4），按 3（旧协议）处理", raw)
            return "3"
        return v

    def healthy(self) -> bool:
        """mineru-api 是否可达。3.x：GET /health；4.x：GET /v1/health。不抛异常。"""
        path = "/v1/health" if self._version == "4" else "/health"
        try:
            r = self._client.get(path, timeout=3.0)
            return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False

    def parse_pdf(
        self, pdf_path: str | Path, *, end_page_id: int | None = None,
        start_page_id: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """调 mineru-api 解析单个 PDF（按 MINERU_API_VERSION 分派协议）。

        end_page_id：限定解析到的页（0-indexed 闭区间 [start_page_id, end_page_id]，含两端页）。
        摘要语步只需首页 abstract，传 end_page_id 限定前若干页即可降低计算量；None=解析全文。
        返回 {md_content, content_list, pages}；失败/超时返回 None
        （由上层 process_pdf 触发 pdfplumber 兜底）。
        """
        if self._version == "4":
            return self._parse_pdf_v4(pdf_path, end_page_id=end_page_id, start_page_id=start_page_id)
        pdf_path = Path(pdf_path)
        try:
            with open(pdf_path, "rb") as f:
                data = f.read()
        except Exception as e:  # noqa: BLE001
            logger.error("读取 PDF 失败：%s (%s)", pdf_path, e)
            return None

        logger.info("mineru-api 解析：%s pages[%d-%s] (backend=%s, %.1fMB)",
                    pdf_path.name, start_page_id,
                    end_page_id if end_page_id is not None else "EOF",
                    self._backend, len(data) / 1048576)
        form_data = {
            "backend": self._backend,
            "return_md": "true",
            "return_content_list": "true",
        }
        if end_page_id is not None:
            # 0-indexed 闭区间 [start_page_id, end_page_id]，限定页范围降低计算量
            form_data["start_page_id"] = str(start_page_id)
            form_data["end_page_id"] = str(end_page_id)
        try:
            resp = self._client.post(
                "/file_parse",
                data=form_data,
                files={"files": (pdf_path.name, data, "application/pdf")},
            )
        except httpx.TimeoutException:
            logger.error("mineru-api 超时（%ss）：%s", settings.MINERU_API_TIMEOUT, pdf_path.name)
            return None
        except Exception as e:  # noqa: BLE001
            logger.error("mineru-api 请求异常：%s (%s)", pdf_path.name, e)
            return None

        if resp.status_code != 200:
            logger.error("mineru-api 返回 %s：%s", resp.status_code, resp.text[-300:])
            return None

        try:
            payload = resp.json()
        except Exception as e:  # noqa: BLE001
            logger.error("mineru-api 响应解析失败：%s", e)
            return None

        # MinerU 3.x 异步协议：POST /file_parse 返回任务信封 {task_id, status, result_url}，
        # 需轮询任务状态再取结果；旧协议直接返回 results。
        if "results" not in payload and payload.get("task_id"):
            task_id = str(payload["task_id"])
            deadline = time.monotonic() + settings.MINERU_API_TIMEOUT
            status = str(payload.get("status") or "")
            while status not in {"completed", "failed", "error"}:
                if time.monotonic() > deadline:
                    logger.error("mineru-api 任务轮询超时（%ss）：%s %s",
                                 settings.MINERU_API_TIMEOUT, task_id, pdf_path.name)
                    return None
                time.sleep(2.0)
                try:
                    poll = self._client.get(f"/tasks/{task_id}", timeout=30.0)
                    status = str(poll.json().get("status") or "") if poll.status_code == 200 else ""
                except Exception:  # noqa: BLE001
                    status = ""
            if status != "completed":
                logger.error("mineru-api 任务失败（status=%s）：%s %s", status, task_id, pdf_path.name)
                return None
            try:
                result_resp = self._client.get(f"/tasks/{task_id}/result", timeout=120.0)
                payload = result_resp.json()
            except Exception as e:  # noqa: BLE001
                logger.error("mineru-api 取结果失败：%s %s (%s)", task_id, pdf_path.name, e)
                return None

        # results: {<文件名>: {md_content, content_list, ...}}，取第一个文件
        results = payload.get("results") or {}
        if not results:
            logger.error("mineru-api 响应无 results：%s", pdf_path.name)
            return None
        first = next(iter(results.values()))
        if not isinstance(first, dict):
            return None

        md_content = first.get("md_content") or ""
        content_list = first.get("content_list") or []
        # content_list 可能是字符串（需再 json.loads）或已是 list
        if isinstance(content_list, str):
            import json
            try:
                content_list = json.loads(content_list)
            except Exception:  # noqa: BLE001
                content_list = []

        if not md_content and not content_list:
            logger.warning("mineru-api 返回空内容：%s", pdf_path.name)
            return None

        pages = _count_pages(data)
        return {
            "md_content": md_content,
            "content_list": content_list if isinstance(content_list, list) else [],
            "pages": pages,
        }

    # ==================== MinerU 4.x V1 API 适配（2026-12-09） ====================
    # 协议事实来源：目标服务 4.0.12 实测（参数名 page_range/ocr_mode/tier/wait_timeout/
    # output_formats/response_format；ocr_mode 枚举 auto|txt|ocr 默认 auto；旧 /file_parse
    # 已移除 404；无密钥 401、缺 files 400）+ 官方 mineru-4.0.12 文档（http_api.md /
    # migration_4.md / output_files.md）。响应 JSON 的 files[].content 精确 schema
    # 尚未拿到目标服务 openapi.json——以下解析为防御式（多形态兼容），见测试与交接说明。
    #
    # 同步窗口：快任务在该窗口内直接拿 200（省轮询往返）；慢任务返回 202 任务信封。
    # 窗口取 60s：覆盖文本层 PDF 与小扫描件，大扫描件走 202 轮询（预算仍为
    # MINERU_API_TIMEOUT，与 3.x 轮询同口径）。
    V4_SYNC_WAIT_SECONDS = 60
    V4_POLL_INTERVAL = 2.0
    V4_POLL_MAX_CONSECUTIVE_ERRORS = 5
    _V4_TERMINAL = {"completed", "partial", "failed", "canceled"}
    # 轮询/取结果阶段的致命状态码：立即终止，绝不继续等待或重试
    _V4_FATAL_STATUS = {400, 401, 403, 404, 422}

    def _parse_pdf_v4(
        self, pdf_path: str | Path, *, end_page_id: Optional[int], start_page_id: int,
    ) -> Optional[Dict[str, Any]]:
        pdf_path = Path(pdf_path)
        try:
            data = pdf_path.read_bytes()
        except Exception as e:  # noqa: BLE001
            logger.error("读取 PDF 失败：%s (%s)", pdf_path, e)
            return None

        # output_formats 按目标服务 OpenAPI 实际定义为 query 数组（name=output_formats,
        # in=query, schema.type=array, items.type=string）——重复参数序列化：
        # output_formats=markdown&output_formats=structured_content（2026-12-09 用户
        # 提供的实际接口定义；不再使用逗号拼接字符串）。
        params: list = [
            ("response_format", "json"),
            ("wait_timeout", str(self.V4_SYNC_WAIT_SECONDS)),
            ("output_formats", "markdown"),
            ("output_formats", "structured_content"),  # 只拿 Markdown≠取得结构化版面内容
        ]
        if self._tier:
            params.append(("tier", self._tier))
        else:
            logger.warning("mineru-api v4 未配置 MINERU_TIER，将由服务端默认档位处理：%s", pdf_path.name)
        if self._ocr_mode:
            params.append(("ocr_mode", self._ocr_mode))
        if end_page_id is not None:
            # 0 起始闭区间 [start_page_id, end_page_id] → 4.x 1 起始 page_range
            params.append(("page_range", f"{start_page_id + 1}-{end_page_id + 1}"))

        logger.info("mineru-api v4 解析：%s pages[%d-%s] (tier=%s ocr_mode=%s, %.1fMB)",
                    pdf_path.name, start_page_id,
                    end_page_id if end_page_id is not None else "EOF",
                    self._tier or "<svc-default>", self._ocr_mode or "<auto>",
                    len(data) / 1048576)
        try:
            resp = self._client.post(
                "/v1/file_parse",
                params=params,
                files={"files": (pdf_path.name, data, "application/pdf")},
            )
        except httpx.TimeoutException:
            # 同步等待超时：任务可能已在服务端创建，但拿不到 task_id 无法转入轮询。
            # 按失败处理（上层 pdfplumber 兜底）——绝不自动重新提交（可能重复解析计费）。
            logger.error("mineru-api v4 同步等待超时（wait_timeout=%ss）：%s（不重复提交）",
                         self.V4_SYNC_WAIT_SECONDS, pdf_path.name)
            return None
        except Exception as e:  # noqa: BLE001
            logger.error("mineru-api v4 请求异常：%s (%s)", pdf_path.name, e)
            return None

        if resp.status_code in (401, 403):
            logger.error("mineru-api v4 认证失败（HTTP %s）：检查 MINERU_API_KEY 配置", resp.status_code)
            return None
        if resp.status_code == 404:
            logger.error("mineru-api v4 404：/v1/file_parse 不存在（目标服务是否为 4.x V1 API？）")
            return None
        if 400 <= resp.status_code < 500:
            logger.error("mineru-api v4 请求被拒（HTTP %s）：%s", resp.status_code, resp.text[-300:])
            return None
        if resp.status_code == 202:
            return self._v4_handle_202(resp, pdf_path.name, data)
        if resp.status_code != 200:
            logger.error("mineru-api v4 返回 %s：%s", resp.status_code, resp.text[-300:])
            return None
        try:
            payload = resp.json()
        except Exception as e:  # noqa: BLE001
            logger.error("mineru-api v4 响应解析失败：%s", e)
            return None
        return self._v4_result_from_payload(payload, pdf_path.name, data)

    def _v4_handle_202(self, resp: httpx.Response, name: str, data: bytes) -> Optional[Dict[str, Any]]:
        """202 任务信封 → 有限期轮询 → 终态后取结果。等待中的任务绝不重新提交。"""
        try:
            env = resp.json()
        except Exception:  # noqa: BLE001
            logger.error("mineru-api v4 202 信封解析失败：%s", name)
            return None
        status_url = str(env.get("status_url") or "")
        result_url = str(env.get("result_url") or "")
        task_id = str(env.get("task_id") or "")
        if not status_url:
            if not task_id:
                logger.error("mineru-api v4 202 缺 task_id/status_url：%s", name)
                return None
            status_url = f"/v1/tasks/{task_id}"  # 相对路径=同源，约定回退

        deadline = time.monotonic() + settings.MINERU_API_TIMEOUT
        consecutive_errors = 0
        while True:
            state, body = self._v4_poll_status(status_url)
            if state == "fatal":
                return None  # 认证/路径/参数错误：已在 _v4_poll_status 记日志
            if state == "retry":
                consecutive_errors += 1
                if consecutive_errors >= self.V4_POLL_MAX_CONSECUTIVE_ERRORS \
                        or time.monotonic() > deadline:
                    logger.error("mineru-api v4 任务轮询中断（task=%s 连续异常 %d 次）：%s",
                                 task_id, consecutive_errors, name)
                    return None
                time.sleep(self.V4_POLL_INTERVAL)
                continue
            consecutive_errors = 0
            st = str((body or {}).get("status") or "")
            if st not in self._V4_TERMINAL:
                if time.monotonic() > deadline:
                    logger.error("mineru-api v4 任务轮询超时（%ss，task=%s status=%s）：%s",
                                 settings.MINERU_API_TIMEOUT, task_id, st, name)
                    return None
                time.sleep(self.V4_POLL_INTERVAL)
                continue
            if st in ("failed", "canceled"):
                logger.error("mineru-api v4 任务终态 %s（task=%s）：%s %s", st, task_id, name,
                             str((body or {}).get("error") or "")[-200:])
                return None
            # completed / partial：partial 表示部分文件成功——单文件提交时按文件级
            # 状态再校验（_v4_result_from_payload 内检查 files[0].status）
            if result_url:
                payload = self._v4_fetch_result(result_url)
                if payload is None:
                    return None
                return self._v4_result_from_payload(payload, name, data)
            return self._v4_result_from_payload(body or {}, name, data)

    def _v4_poll_status(self, status_url: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        """查任务状态。返回 (state, body)：state ∈ ok|retry|fatal。"""
        try:
            resp = self._v4_get_url(status_url, timeout=30.0)
        except Exception:  # noqa: BLE001
            return "retry", None
        if resp.status_code in self._V4_FATAL_STATUS:
            logger.error("mineru-api v4 任务状态查询 HTTP %s（%s）——立即终止，不等待",
                         resp.status_code, status_url)
            return "fatal", None
        if resp.status_code != 200:
            return "retry", None
        try:
            return "ok", resp.json()
        except Exception:  # noqa: BLE001
            return "retry", None

    # ---- 同源安全请求：Bearer 只发给 base_url 同源地址 ----

    def _same_origin(self, url: str) -> bool:
        """官方 V1 规则：scheme+host+effective port 三元组一致才算同源；
        同 host 不同 port 也是异源。"""
        try:
            p = urlparse(url)
            b = urlparse(self.base_url)

            def _port(u) -> Optional[int]:
                return u.port or (443 if u.scheme == "https" else 80)

            return (p.scheme, p.hostname, _port(p)) == (b.scheme, b.hostname, _port(b))
        except Exception:  # noqa: BLE001
            return False

    def _v4_get_url(self, url: str, *, timeout: float) -> httpx.Response:
        """按来源分发 GET：相对路径/同源 → 认证 client（带 Bearer）；
        异源（预签名 URL 等）→ 匿名 client。密钥绝不离开本服务来源。"""
        if url.startswith("/") or self._same_origin(url):
            return self._client.get(url, timeout=timeout)
        if self._anon_client is None:
            self._anon_client = httpx.Client(
                timeout=httpx.Timeout(timeout, connect=10.0))
        return self._anon_client.get(url, timeout=timeout)

    def _v4_fetch_result(self, result_url: str, _depth: int = 0) -> Optional[Dict[str, Any]]:
        """取任务结果 JSON。302 时手动按同源规则跟随（同源带 key，异源匿名）。"""
        if _depth > 3:
            logger.error("mineru-api v4 结果重定向过深：%s", result_url)
            return None
        try:
            resp = self._v4_get_url(result_url, timeout=120.0)
        except Exception as e:  # noqa: BLE001
            logger.error("mineru-api v4 取结果异常：%s (%s)", result_url, e)
            return None
        if resp.status_code in self._V4_FATAL_STATUS:
            logger.error("mineru-api v4 取结果 HTTP %s：%s", resp.status_code, result_url)
            return None
        if resp.status_code in (301, 302, 307, 308):
            loc = resp.headers.get("location") or ""
            if not loc:
                logger.error("mineru-api v4 结果重定向缺 Location：%s", result_url)
                return None
            return self._v4_fetch_result(loc, _depth + 1)
        if resp.status_code != 200:
            logger.error("mineru-api v4 取结果 HTTP %s：%s", resp.status_code, result_url)
            return None
        try:
            return resp.json()
        except Exception:  # noqa: BLE001
            logger.error("mineru-api v4 结果非 JSON（Content-Type=%s，url=%s）",
                         resp.headers.get("content-type"), result_url)
            return None

    # ---- 结果映射：4.x 响应 → {md_content, content_list, pages} ----

    def _v4_result_from_payload(self, payload: Any, name: str, data: bytes) -> Optional[Dict[str, Any]]:
        if not isinstance(payload, dict):
            logger.error("mineru-api v4 响应非对象：%s", name)
            return None
        files = payload.get("files")
        if isinstance(files, list) and files:
            first = files[0]
            if not isinstance(first, dict):
                logger.error("mineru-api v4 files[0] 非对象：%s", name)
                return None
            fstat = str(first.get("status") or "")
            if fstat in ("failed", "canceled", "error"):
                logger.error("mineru-api v4 文件级终态 %s：%s %s", fstat, name,
                             str(first.get("error") or "")[-200:])
                return None
            return self._v4_map_file_object(first, name, data)
        # 防御：也可能是单对象形态（无 files 包装）
        if "content" in payload or "output_files" in payload:
            return self._v4_map_file_object(payload, name, data)
        logger.error("mineru-api v4 响应无 files[]：%s（keys=%s）", name,
                     sorted(payload.keys())[:10])
        return None

    def _v4_map_file_object(self, obj: Dict[str, Any], name: str, data: bytes) -> Optional[Dict[str, Any]]:
        md_content, sc = "", None
        content = obj.get("content")
        if isinstance(content, dict):
            md_content = self._pick_text(content, ("markdown", "md", "md_content", "full.md"))
            sc = self._pick_structured(content)
        elif isinstance(content, list):
            for item in content:
                if not isinstance(item, dict):
                    continue
                kind = str(item.get("format") or item.get("type") or item.get("name") or "")
                body_txt = item.get("content") if isinstance(item.get("content"), str) else None
                if ("markdown" in kind or kind.endswith(".md")) and not md_content:
                    md_content = str(body_txt or item.get("text") or "")
                elif ("structured" in kind or "content_list" in kind) and sc is None:
                    sc = item.get("content") or item.get("data")
        elif isinstance(content, str):
            md_content = content

        # 内联缺失时走 output_files 下载（file_id → /v1/files/{id}/content，同源带 key）
        if ((not md_content) or sc is None) and obj.get("output_files"):
            output_files = obj.get("output_files") or []
            if isinstance(output_files, dict):
                output_files = [dict(ref, format=fmt) for fmt, ref in output_files.items()
                                if isinstance(ref, dict)]
            for f in output_files:
                if not isinstance(f, dict):
                    continue
                fname = str(f.get("name") or f.get("filename") or f.get("format") or "")
                url = str(f.get("url") or f.get("download_url") or "")
                if not url and f.get("file_id"):
                    url = f"/v1/files/{f['file_id']}/content"
                if not url:
                    continue
                if ("markdown" in fname or fname.endswith(".md")) and not md_content:
                    md_content = self._v4_download_text(url)
                elif ("structured" in fname or "content_list" in fname) and sc is None:
                    sc = self._v4_download_json(url)

        # V1 may inline image bytes in Markdown. Keep the alt text, not the binary
        # encoding, when returning text to downstream language-processing tools.
        md_content = re.sub(
            r'!\[([^\]]*)\]\(data:image/[^;\s]+;base64,[^)]*\)',
            lambda m: '[图片' + ('：' + m.group(1) if m.group(1) else '') + ']',
            md_content,
        )
        content_list = self._v4_sc_to_content_list(sc) if sc else []
        if sc is None:
            logger.warning("mineru-api v4 仅取得 markdown、未取得 structured_content：%s"
                           "——content_list 置空，依赖版面结构的调用方走 md 正则兜底", name)
        if not md_content and not content_list:
            # OCR 失败/扫描件空结果不得静默当作解析成功：显式失败让上层走兜底链
            logger.error("mineru-api v4 返回空内容（md 与 structured 均空）：%s"
                         "——扫描件请检查 ocr_mode 是否误用 txt", name)
            return None
        pages = _count_pages(data)
        return {"md_content": md_content, "content_list": content_list, "pages": pages}

    @staticmethod
    def _pick_text(content: Dict[str, Any], keys: Tuple[str, ...]) -> str:
        for k in keys:
            v = content.get(k)
            if isinstance(v, str) and v.strip():
                return v
        return ""

    @staticmethod
    def _pick_structured(content: Dict[str, Any]) -> Optional[Any]:
        for k in ("structured_content", "structured", "content_list"):
            v = content.get(k)
            if isinstance(v, (dict, list)):
                return v
        return None

    def _v4_download_text(self, url: str) -> str:
        try:
            resp = self._v4_get_url(url, timeout=120.0)
            return resp.text if resp.status_code == 200 else ""
        except Exception:  # noqa: BLE001
            return ""

    def _v4_download_json(self, url: str) -> Optional[Any]:
        try:
            resp = self._v4_get_url(url, timeout=120.0)
            return resp.json() if resp.status_code == 200 else None
        except Exception:  # noqa: BLE001
            return None

    # 4.x structured_content block.type → 3.x content_list type。
    # 已核实：text→text 同名。title→text 为保守映射（4.x 若用 title 表达标题）。
    # 未识别的类型原样透传，由消费方自行忽略；header/footer/page_number 过滤
    # 依赖同名，4.x 枚举未实测（不同名则过滤失效，见 _v4_sc_to_content_list 注释）。
    _V4_TYPE_MAP = {"title": "text", "doc_title": "text", "paragraph_title": "text"}

    @classmethod
    def _v4_sc_to_content_list(cls, sc: Any) -> list:
        """4.x structured_content → 3.x content_list 形状（平铺，page_idx 0 起始）。

        已知信息损失（不宣称无损）：
        1) 已实测 doc_title/paragraph_title 的 level 对应 text_level；其他类型
            不臆造标题层级。
        2) 表格/公式结构（3.x table_body/latex 字段）不迁移——表格以 md_content
           中的 html 表格为准；
        3) 页眉/页脚/页码过滤依赖 type 同名（header/footer/page_number），
           4.x 类型枚举未实测，不同名则过滤失效。
        """
        out: list = []
        if isinstance(sc, dict):
            pages = sc.get("pages") or []
        elif isinstance(sc, list):
            # 防御：可能已是平铺块列表（3.x 形状）——直接透传规范化
            for b in sc:
                if isinstance(b, dict) and ("text" in b or "type" in b):
                    out.append({"type": str(b.get("type") or "text"),
                                "text": str(b.get("text") or b.get("content") or ""),
                                "page_idx": int(b.get("page_idx", 0) or 0)})
            return out
        else:
            return out
        for pg in pages:
            if not isinstance(pg, dict):
                continue
            try:
                pidx = int(pg.get("page_idx", 0) or 0)
            except (TypeError, ValueError):
                pidx = 0
            for blk in pg.get("blocks") or []:
                if not isinstance(blk, dict):
                    continue
                btype = str(blk.get("type") or "text")
                btype = cls._V4_TYPE_MAP.get(btype, btype)
                c = blk.get("content")
                text = c if isinstance(c, str) else cls._flatten_content(c)
                item = {"type": btype, "text": text or "", "page_idx": pidx}
                if blk.get("type") in ("title", "doc_title", "paragraph_title"):
                    level = blk.get("level")
                    if isinstance(level, int) and not isinstance(level, bool) and level > 0:
                        item["text_level"] = level
                out.append(item)
        return out

    @staticmethod
    def _flatten_content(c: Any) -> str:
        if c is None:
            return ""
        if isinstance(c, str):
            return c
        if isinstance(c, list):
            return "\n".join(MineruApiClient._flatten_content(i) for i in c)
        if isinstance(c, dict):
            v = c.get("content") or c.get("text")
            return MineruApiClient._flatten_content(v)
        return str(c)

    # ---- 页切片并行解析：CPU pipeline 单请求顺序处理页面且吃不满所有核，
    # 大文件按页段并发提交（mineru-api 原生支持 start_page_id/end_page_id），
    # 多个页段请求在服务端并行推理，实测可将大 PDF 解析时间压缩到 1/2~1/3。
    PARALLEL_MIN_PAGES = 24   # 低于此页数不值得切片，直接单请求
    SLICE_PAGES = 64          # 每片页数（对齐 mineru-api 内部 64 页处理窗口）

    def parse_pdf_parallel(
        self, pdf_path: str | Path, *, max_concurrency: int | None = None,
        slice_pages: int | None = None,
    ) -> Optional[Dict[str, Any]]:
        """大 PDF 页切片并行解析；小 PDF 自动退化为单请求。

        返回结构与 parse_pdf 相同（md_content 按页序拼接、content_list 的
        page_idx 已重编为全文档页号）；任一片失败返回 None。
        """
        pdf_path = Path(pdf_path)
        try:
            with open(pdf_path, "rb") as f:
                data = f.read()
        except Exception as e:  # noqa: BLE001
            logger.error("读取 PDF 失败：%s (%s)", pdf_path.name, e)
            return None
        total = _count_pages(data)
        slice_n = slice_pages or self.SLICE_PAGES
        if total <= max(self.PARALLEL_MIN_PAGES, slice_n):
            return self.parse_pdf(pdf_path)

        ranges = [(s, min(s + slice_n - 1, total - 1))
                  for s in range(0, total, slice_n)]
        workers = max_concurrency or min(
            getattr(settings, "MINERU_MAX_CONCURRENCY", 3), len(ranges))
        logger.info("mineru-api 并行分片：%s %d页 → %d片(每片%d页) 并发%d",
                    pdf_path.name, total, len(ranges), slice_n, workers)

        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self.parse_pdf, pdf_path,
                            start_page_id=s, end_page_id=e): (s, e)
                for s, e in ranges
            }
            slices: Dict[tuple, Optional[Dict[str, Any]]] = {}
            for future, key in futures.items():
                slices[key] = future.result()

        md_parts, content_all = [], []
        for s, e in ranges:
            piece = slices.get((s, e))
            if not piece:
                logger.error("mineru-api 分片失败：%s pages[%d-%d]", pdf_path.name, s, e)
                return None
            md_parts.append(str(piece.get("md_content") or "").strip())
            for item in piece.get("content_list") or []:
                if isinstance(item, dict):
                    # 分片内 page_idx 相对片首，重编为全文档页号
                    try:
                        item["page_idx"] = int(item.get("page_idx", 0)) + s
                    except (TypeError, ValueError):
                        item["page_idx"] = s
                content_all.append(item)

        md_content = "\n\n".join(p for p in md_parts if p)
        if not md_content and not content_all:
            return None
        return {
            "md_content": md_content,
            "content_list": content_all,
            "pages": total,
        }


def _count_pages(data: bytes) -> int:
    """从 PDF 字节流读页数（pypdfium2，毫秒级不耗 GPU）。供并发调度估算页数预算。"""
    try:
        import pypdfium2
        doc = pypdfium2.PdfDocument(data)
        n = len(doc)
        doc.close()
        return n
    except Exception:  # noqa: BLE001
        return 1


# 单例
mineru_api_client = MineruApiClient()
