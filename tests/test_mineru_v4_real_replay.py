"""MinerU 4.x 真实响应样本回归（离线回放，不访问真实服务）。

样本：tests/fixtures/mineru4_real_response.json —— 2026-12-09 超算侧实测
（1 页原创无文本层扫描 PDF，tier=basic + ocr_mode=ocr，HTTP 200，服务端
838ms/端到端 1.5s）。覆盖三项实测格式修正的回归锁定：
1) doc_title/paragraph_title 的 level → 旧调用方 text_level（标题层级保真）；
2) output_files 实际为按格式命名的字典形态（列表形态仍兼容）；
3) Markdown 内嵌 base64 图片替换为 [图片：alt] 占位（真实样本 md 由 43925
   字符降为 553 字符，中文正文与核对短句完整保留）。
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from config.settings import settings
from infrastructure.document_parser.mineru_api_client import MineruApiClient

FIXTURE = Path(__file__).parent / "fixtures" / "mineru4_real_response.json"

CHECK_PHRASE = "星河传感器记录清晨的光照变化"   # 样本内置的 OCR 核对短句
DOC_TITLE = "边缘计算与环境监测"


def _real_payload() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _install_mock(monkeypatch, route):
    real_client = httpx.Client

    def factory(**kwargs):
        kwargs.setdefault("transport", httpx.MockTransport(route))
        return real_client(**kwargs)

    monkeypatch.setattr(httpx, "Client", factory)


def _configure(monkeypatch):
    monkeypatch.setattr(settings, "MINERU_API_VERSION", "4")
    monkeypatch.setattr(settings, "MINERU_API_KEY", "replay-key-placeholder")
    monkeypatch.setattr(settings, "MINERU_TIER", "basic")
    monkeypatch.setattr(settings, "MINERU_OCR_MODE", "ocr")
    monkeypatch.setattr(settings, "MINERU_API_URL", "http://mineru-mock:8899")
    monkeypatch.setattr(settings, "MINERU_API_TIMEOUT", 30.0)


@pytest.fixture
def pdf(tmp_path):
    p = tmp_path / "scan_1p.pdf"
    p.write_bytes(b"%PDF-1.4 scanned-image-page-fallback-count-1")
    return p


def test_real_response_replay(monkeypatch, pdf):
    """真实 200 响应回放：OCR 正文、base64 剥离、标题层级、单次 POST。"""
    _configure(monkeypatch)
    calls = []

    def route(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(200, json=_real_payload())

    _install_mock(monkeypatch, route)
    out = MineruApiClient().parse_pdf(pdf)

    assert out is not None, "真实样本必须解析成功"
    assert len(calls) == 1 and calls[0].method == "POST"
    assert calls[0].url.path == "/v1/file_parse"

    md = out["md_content"]
    # OCR 真实性：标题与核对短句均来自扫描图片识别
    assert DOC_TITLE in md
    assert CHECK_PHRASE in md
    # base64 图片剥离：不残留二进制编码，正文长度回到小体量（实测 553 字符）
    assert "base64" not in md and "data:image" not in md
    assert len(md) < 5000
    assert "[图片" in md                      # 占位符保留
    assert out["pages"] == 1

    # 标题层级保真：doc_title→text_level 1；paragraph_title→text_level 2；正文无层级
    cl = out["content_list"]
    assert len(cl) >= 16
    levels = {(b["type"], b.get("text_level")) for b in cl}
    assert ("text", 1) in levels              # doc_title(level=1) 映射后
    assert ("text", 2) in levels              # paragraph_title(level=2) 映射后
    assert ("text", None) in levels           # 正文块不带层级
    titles = [b["text"] for b in cl if b.get("text_level") == 1]
    assert DOC_TITLE in titles


def test_real_response_output_files_dict_download_branch(monkeypatch, pdf):
    """content 内联缺失时，走真实字典形态 output_files 的下载分支。"""
    _configure(monkeypatch)
    payload = _real_payload()
    f0 = payload["files"][0]
    refs = f0["output_files"]           # 真实形态：{"markdown": {...}, "structured_content": {...}}
    md_file_id = refs["markdown"]["file_id"]
    sc_file_id = refs["structured_content"]["file_id"]
    raw_md = f0["content"]["markdown"]
    raw_sc = f0["content"]["structured_content"]
    f0["content"] = {}                  # 制造内联缺失 → 触发下载分支

    def route(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json=payload)
        if request.url.path == f"/v1/files/{md_file_id}/content":
            return httpx.Response(200, text=raw_md)
        if request.url.path == f"/v1/files/{sc_file_id}/content":
            return httpx.Response(200, json=raw_sc)
        return httpx.Response(404)

    _install_mock(monkeypatch, route)
    out = MineruApiClient().parse_pdf(pdf)

    assert out is not None
    assert DOC_TITLE in out["md_content"] and CHECK_PHRASE in out["md_content"]
    assert "base64" not in out["md_content"]
    assert ("text", 1) in {(b["type"], b.get("text_level")) for b in out["content_list"]}
