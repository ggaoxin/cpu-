"""MineruApiClient 双协议兼容测试（模拟接口，不访问真实服务）。

覆盖（2026-12-09 接入 4.0.12 V1 API）：
- 3.x 回归：默认配置行为不变（/file_parse form 参数、无认证头、results 信封、
  异步 task_id 轮询）
- 4.x 同步 200：/v1/file_parse query 参数（tier/ocr_mode/page_range/wait_timeout/
  output_formats/response_format）+ Bearer 头 + files[].content 内联产物映射
- 4.x 异步 202：任务信封 → status_url 轮询（中间态→终态）→ result_url 取结果；
  等待中的任务不重复提交
- 认证/路径/参数错误（401/404/400）立即终止，不进入轮询
- 终态 failed/canceled、文件级 failed、空结果（OCR 失败不静默成功）
- 页范围 0 起始 → 1 起始 page_range 转换
- structured_content → content_list 展平映射（含 title→text 映射；text_level
  丢失为已知损失，断言其确不出现）
- 同源安全：异源 result_url 不携带 Bearer
- output_files 下载分支（file_id → /v1/files/{id}/content）
"""
from __future__ import annotations

import httpx
import pytest

from config import settings as settings_module
from config.settings import settings
from infrastructure.document_parser.mineru_api_client import MineruApiClient

# --------------------------------------------------------------------------- #
# 工具：MockTransport 注入（产品代码 httpx.Client(...) 全部经过此工厂）
# --------------------------------------------------------------------------- #


def install_mock(monkeypatch, handler):
    real_client = httpx.Client

    def factory(**kwargs):
        kwargs.setdefault("transport", httpx.MockTransport(handler))
        return real_client(**kwargs)

    monkeypatch.setattr(httpx, "Client", factory)


class Recorder:
    """记录全部出站请求，便于断言路径/参数/请求头/次数。"""

    def __init__(self, route):
        self.route = route
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return self.route(request)

    def by_path(self, fragment: str):
        return [r for r in self.requests if fragment in str(r.url.path)]


@pytest.fixture(autouse=True)
def fast_poll(monkeypatch):
    """轮询间隔调小，异步用例不真实 sleep。"""
    monkeypatch.setattr(MineruApiClient, "V4_POLL_INTERVAL", 0.01)
    monkeypatch.setattr(MineruApiClient, "V4_POLL_MAX_CONSECUTIVE_ERRORS", 3)


def configure(monkeypatch, *, version="3", key="", tier="", ocr_mode="", backend="pipeline"):
    monkeypatch.setattr(settings, "MINERU_API_VERSION", version)
    monkeypatch.setattr(settings, "MINERU_API_KEY", key)
    monkeypatch.setattr(settings, "MINERU_TIER", tier)
    monkeypatch.setattr(settings, "MINERU_OCR_MODE", ocr_mode)
    monkeypatch.setattr(settings, "MINERU_BACKEND", backend)
    monkeypatch.setattr(settings, "MINERU_API_URL", "http://mineru-mock:8899")
    monkeypatch.setattr(settings, "MINERU_API_TIMEOUT", 30.0)


FAKE_PDF = b"%PDF-1.4 not-a-real-pdf-but-count-pages-falls-back-to-1"

V3_RESULT = {
    "backend": "pipeline", "version": "3.4.5",
    "results": {"doc.pdf": {"md_content": "# T\n\n正文", "content_list": [
        {"type": "text", "text": "T", "page_idx": 0}]}}
}

V4_SC = {
    "pages": [
        {"page_idx": 0, "blocks": [
            {"type": "title", "content": "标题A"},
            {"type": "text", "content": "第一页正文"},
        ]},
        {"page_idx": 1, "blocks": [
            {"type": "text", "content": [{"type": "text", "content": "嵌套内容"}]},
        ]},
    ],
    "metadata": {"producer": {"name": "mineru", "version": "4.0.12"}},
}

V4_INLINE_200 = {
    "status": "completed",
    "files": [{
        "filename": "doc.pdf", "status": "completed",
        "content": {"markdown": "# 标题A\n\n正文", "structured_content": V4_SC},
    }],
}


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "doc.pdf"
    p.write_bytes(FAKE_PDF)
    return p


# --------------------------------------------------------------------------- #
# 一、3.x 回归（默认行为不变）
# --------------------------------------------------------------------------- #

def test_v3_default_uses_legacy_route_without_auth(monkeypatch, pdf):
    configure(monkeypatch)  # 默认 version=3
    rec = Recorder(lambda r: httpx.Response(200, json=V3_RESULT))
    install_mock(monkeypatch, rec)

    out = MineruApiClient().parse_pdf(pdf)

    assert out is not None and out["md_content"].startswith("# T")
    assert out["content_list"][0]["text"] == "T" and out["pages"] == 1
    posts = [r for r in rec.requests if r.method == "POST"]
    assert len(posts) == 1
    assert posts[0].url.path == "/file_parse"          # 旧根路由
    assert "authorization" not in posts[0].headers      # 不带认证
    body = posts[0].content.decode("utf-8", "ignore")
    # multipart 边界分隔，检查字段名与值分别存在（form 参数与历史版本一致）
    assert 'name="backend"' in body and 'name="return_md"' in body
    assert "\r\npipeline\r\n" in body          # backend 的值


def test_v3_task_envelope_polling_regression(monkeypatch, pdf):
    configure(monkeypatch)
    states = iter(["pending", "running", "completed"])
    calls = {"n": 0}

    def route(r: httpx.Request):
        if r.method == "POST":
            return httpx.Response(200, json={
                "task_id": "t3", "status": "pending",
                "results": None}) if False else httpx.Response(200, json={
                # 3.x 信封：POST 立即返回 task_id（不含 results）
                "task_id": "t3", "status": next(states, "completed")})
        if r.url.path.startswith("/tasks/t3") and r.url.path.endswith("/result"):
            return httpx.Response(200, json=V3_RESULT)
        if r.url.path == "/tasks/t3":
            calls["n"] += 1
            return httpx.Response(200, json={"status": next(states, "completed")})
        return httpx.Response(404)

    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)
    assert out is not None and out["md_content"].startswith("# T")
    assert calls["n"] >= 2  # 确实经历轮询


def test_invalid_version_falls_back_to_v3(monkeypatch, pdf):
    configure(monkeypatch, version="5")
    rec = Recorder(lambda r: httpx.Response(200, json=V3_RESULT))
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)
    assert out is not None
    assert [r for r in rec.requests if r.method == "POST"][0].url.path == "/file_parse"


# --------------------------------------------------------------------------- #
# 二、4.x 同步 200
# --------------------------------------------------------------------------- #

def test_v4_sync_200_query_params_and_bearer(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="sk-test-placeholder", tier="basic", ocr_mode="ocr")
    rec = Recorder(lambda r: httpx.Response(200, json=V4_INLINE_200))
    install_mock(monkeypatch, rec)

    out = MineruApiClient().parse_pdf(pdf, end_page_id=7)

    assert out is not None and out["md_content"].startswith("# 标题A")
    posts = [r for r in rec.requests if r.method == "POST"]
    assert len(posts) == 1
    assert posts[0].url.path == "/v1/file_parse"
    assert posts[0].headers["authorization"] == "Bearer sk-test-placeholder"
    q = posts[0].url.params
    assert q["tier"] == "basic" and q["ocr_mode"] == "ocr"
    assert q["page_range"] == "1-8"                      # 0 起始 [0,7] → 1 起始
    assert q["wait_timeout"] == "60"
    assert q["response_format"] == "json"
    # output_formats 为 query 数组（OpenAPI schema.type=array）——重复参数序列化。
    # 断言原始查询参数：两个独立值，而非逗号拼接字符串。
    assert q.get_list("output_formats") == ["markdown", "structured_content"]
    assert "output_formats=markdown&output_formats=structured_content" in str(posts[0].url)
    assert "markdown,structured_content" not in str(posts[0].url)
    assert "files" in posts[0].content.decode("utf-8", "ignore")  # multipart 字段名
    assert out["pages"] == 1                              # 本地 pypdfium2 计数


def test_v4_full_document_omits_page_range(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="flash")
    rec = Recorder(lambda r: httpx.Response(200, json=V4_INLINE_200))
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is not None   # end_page_id=None
    q = [r for r in rec.requests if r.method == "POST"][0].url.params
    assert "page_range" not in q and "ocr_mode" not in q  # 未配置不传（服务默认 auto）


def test_v4_page_range_start_offset(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="flash")
    rec = Recorder(lambda r: httpx.Response(200, json=V4_INLINE_200))
    install_mock(monkeypatch, rec)
    MineruApiClient().parse_pdf(pdf, end_page_id=9, start_page_id=2)
    q = [r for r in rec.requests if r.method == "POST"][0].url.params
    assert q["page_range"] == "3-10"


# --------------------------------------------------------------------------- #
# 三、4.x 异步 202 → 轮询 → 结果
# --------------------------------------------------------------------------- #

def test_v4_async_202_polling_no_resubmit(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    poll_count = {"n": 0}
    states = iter(["queued", "running", "completed"])

    def route(r: httpx.Request):
        if r.method == "POST":
            return httpx.Response(202, json={
                "task_id": "t9", "status": "queued",
                "status_url": "/v1/tasks/t9", "result_url": "/v1/tasks/t9/result"})
        if r.url.path == "/v1/tasks/t9" and r.method == "GET":
            poll_count["n"] += 1
            return httpx.Response(200, json={"status": next(states, "completed")})
        if r.url.path == "/v1/tasks/t9/result":
            return httpx.Response(200, json=V4_INLINE_200)
        return httpx.Response(404)

    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)

    assert out is not None and out["md_content"].startswith("# 标题A")
    assert len([r for r in rec.requests if r.method == "POST"]) == 1   # 不重复提交
    assert poll_count["n"] == 3                                        # queued→running→completed
    polls = [r for r in rec.requests if r.url.path == "/v1/tasks/t9"]
    assert all(r.headers.get("authorization") == "Bearer k" for r in polls)  # 同源带 key


def test_v4_terminal_failed(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    def route(r):
        if r.method == "POST":
            return httpx.Response(202, json={"task_id": "tf", "status_url": "/v1/tasks/tf"})
        return httpx.Response(200, json={"status": "failed", "error": "boom"})
    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None


def test_v4_terminal_canceled(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    def route(r):
        if r.method == "POST":
            return httpx.Response(202, json={"task_id": "tc", "status_url": "/v1/tasks/tc"})
        return httpx.Response(200, json={"status": "canceled"})
    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None


# --------------------------------------------------------------------------- #
# 四、错误即时终止（不等待、不重试提交）
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("status,body", [
    (401, {"detail": "unauthorized"}),
    (403, {"detail": "forbidden"}),
    (404, {"detail": "not found"}),
    (400, {"detail": "files required"}),
])
def test_v4_client_errors_abort_immediately(monkeypatch, pdf, status, body):
    configure(monkeypatch, version="4", key="k", tier="basic")
    rec = Recorder(lambda r: httpx.Response(status, json=body))
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None
    assert len(rec.requests) == 1        # 只有一次 POST，无任何轮询/重试


def test_v4_poll_404_is_fatal(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    def route(r):
        if r.method == "POST":
            return httpx.Response(202, json={"task_id": "tx", "status_url": "/v1/tasks/tx"})
        return httpx.Response(404)       # 轮询端点 404
    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None
    assert len(rec.by_path("/v1/tasks/tx")) == 1   # 立即终止，不死等


def test_v4_poll_transient_errors_bounded(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    calls = {"n": 0}
    def route(r):
        if r.method == "POST":
            return httpx.Response(202, json={"task_id": "ty", "status_url": "/v1/tasks/ty"})
        calls["n"] += 1
        return httpx.Response(503)       # 暂时性错误
    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None
    assert calls["n"] == 3               # 连续错误上限后放弃（不会无限轮询）


# --------------------------------------------------------------------------- #
# 五、结果映射与语义
# --------------------------------------------------------------------------- #

def test_v4_structured_content_flattening(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    rec = Recorder(lambda r: httpx.Response(200, json=V4_INLINE_200))
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)
    cl = out["content_list"]
    assert [b["page_idx"] for b in cl] == [0, 0, 1]         # 平铺+页号继承
    assert cl[0]["type"] == "text"                           # title→text 保守映射
    assert cl[0]["text"] == "标题A"
    assert cl[2]["text"] == "嵌套内容"                        # 嵌套 content 展平
    assert all("text_level" not in b for b in cl)            # 已知损失：无标题层级


def test_v4_file_level_failed_not_success(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    payload = {"status": "partial", "files": [
        {"filename": "doc.pdf", "status": "failed", "error": "ocr failed"}]}
    rec = Recorder(lambda r: httpx.Response(200, json=payload))
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None          # 文件级失败≠成功


def test_v4_empty_result_fails_not_silent_success(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    payload = {"status": "completed", "files": [
        {"filename": "doc.pdf", "status": "completed", "content": {}}]}
    rec = Recorder(lambda r: httpx.Response(200, json=payload))
    install_mock(monkeypatch, rec)
    assert MineruApiClient().parse_pdf(pdf) is None          # 空内容显式失败


def test_v4_markdown_only_returns_with_empty_content_list(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    payload = {"status": "completed", "files": [
        {"filename": "doc.pdf", "status": "completed",
         "content": {"markdown": "# 只有MD\n\n正文"}}]}
    rec = Recorder(lambda r: httpx.Response(200, json=payload))
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)
    assert out is not None and out["md_content"].startswith("# 只有MD")
    assert out["content_list"] == []                         # 明示缺结构化，不伪装


def test_v4_output_files_download_branch(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="k", tier="basic")
    payload = {"status": "completed", "files": [{
        "filename": "doc.pdf", "status": "completed",
        "output_files": [
            {"name": "full.md", "file_id": "f1"},
            {"name": "structured_content.json", "file_id": "f2"},
        ]}]}

    def route(r: httpx.Request):
        if r.url.path == "/v1/files/f1/content":
            return httpx.Response(200, text="# 下载的MD\n\n正文")
        if r.url.path == "/v1/files/f2/content":
            return httpx.Response(200, json=V4_SC)
        return httpx.Response(200, json=payload)

    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)
    assert out is not None and out["md_content"].startswith("# 下载的MD")
    assert out["content_list"][0]["text"] == "标题A"
    dl = rec.by_path("/v1/files/")
    assert all(r.headers.get("authorization") == "Bearer k" for r in dl)  # 同源带 key


# --------------------------------------------------------------------------- #
# 六、同源安全与端口
# --------------------------------------------------------------------------- #

def test_v4_cross_origin_result_url_never_carries_bearer(monkeypatch, pdf):
    configure(monkeypatch, version="4", key="secret-placeholder", tier="basic")
    def route(r: httpx.Request):
        if r.method == "POST":
            return httpx.Response(202, json={
                "task_id": "tz",
                "status_url": "/v1/tasks/tz",
                "result_url": "http://storage.example:9000/signed/result.json"})
        if r.url.path == "/v1/tasks/tz":
            return httpx.Response(200, json={"status": "completed"})
        if r.url.host == "storage.example":
            assert "authorization" not in r.headers, "异源请求不得携带 Bearer"
            return httpx.Response(200, json=V4_INLINE_200)
        return httpx.Response(404)

    rec = Recorder(route)
    install_mock(monkeypatch, rec)
    out = MineruApiClient().parse_pdf(pdf)
    assert out is not None and out["md_content"].startswith("# 标题A")
    cross = [r for r in rec.requests if r.url.host == "storage.example"]
    assert len(cross) == 1


def test_v4_same_origin_check_semantics(monkeypatch):
    configure(monkeypatch, version="4", key="k")
    client = MineruApiClient()  # base_url = http://mineru-mock:8899
    assert client._same_origin("http://mineru-mock:8899/v1/x")
    assert not client._same_origin("http://mineru-mock:9000/v1/x")   # 同host不同port=异源
    assert not client._same_origin("http://evil.example/v1/x")
    assert not client._same_origin("https://mineru-mock:8899/v1/x")  # scheme 不同=异源


# --------------------------------------------------------------------------- #
# 七、健康检查路径
# --------------------------------------------------------------------------- #

def test_health_paths_per_version(monkeypatch):
    configure(monkeypatch, version="3")
    rec3 = Recorder(lambda r: httpx.Response(200, json={"status": "healthy"}))
    install_mock(monkeypatch, rec3)
    assert MineruApiClient().healthy() is True
    assert rec3.requests[0].url.path == "/health"

    configure(monkeypatch, version="4")
    rec4 = Recorder(lambda r: httpx.Response(200, json={"status": "healthy", "version": "4.0.12"}))
    install_mock(monkeypatch, rec4)
    assert MineruApiClient().healthy() is True
    assert rec4.requests[0].url.path == "/v1/health"
