"""结果导出服务：统一生成 JSON、CSV、XML、RDF 与可阅读报告。"""
from __future__ import annotations

import csv
import json
import re
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from xml.etree import ElementTree as ET  # noqa: F401 - 旧引用兼容（XML 构建已改 saxutils 手工生成）
from xml.sax.saxutils import escape as saxutils_escape, quoteattr
from zoneinfo import ZoneInfo

from config.settings import settings
from config.tool_contracts import get_contract
from infrastructure.database.resource_repository import DatabaseResourceRepository, resource_repository
from infrastructure.database.task_repository import DatabaseTaskRepository, task_repository


CONTENT_TYPES = {
    "json": "application/json; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "xml": "application/xml; charset=utf-8",
    "rdf": "application/n-triples; charset=utf-8",
    "report": "text/markdown; charset=utf-8",
    "database": "application/json; charset=utf-8",
}

# CSV 公式注入防护（2026-11-24 漏洞修复）：以 = + - @ TAB CR 开头的单元格
# 会被 Excel/WPS 当作公式解释（=cmd|'/C calc'!A0 触发 DDE、=HYPERLINK 钓鱼），
# 统一加 ' 前缀使其成为纯文本。' 本身对正常数据无副作用（Excel 打开时不可见）。
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _csv_safe(value: Any) -> Any:
    """单元格值以公式触发字符开头时加 ' 前缀转义（CSV injection 防护）。

    纯数值（含负数，如情感极性 -0.8）不转义，保持 Excel 数值语义——
    数值单元格不可能构成公式；"-1+1|cmd" 这类混合串 float() 解析失败仍会转义。
    """
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        try:
            float(text)
            return text  # 数字串（如 "-0.8"）：保持数值语义
        except ValueError:
            return "'" + text
    return value


# XML 安全字符过滤（2026-12-18 安全扫描高危 ISSUE-0001~0006 修复）：
# ElementTree 序列化默认转义 < &，但不处理两类注入面——① "]]>" 序列可闭合
# CDATA 上下文（部分解析器场景）；② XML 1.0 非法控制字符（0x00-0x08 等）会让
# 导出文件在任何严格解析器下解析失败（拒绝服务/数据投毒）。数据库字段
# （tool_id/record_id/结果内容）可能携带这类内容，统一在出口过滤。
_XML_INVALID_RE = re.compile(
    r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f"
    r"\ud800-\udfff￾￿ff]")


def _xml_safe(value: Any) -> str:
    """XML 值的深度安全化（2026-12-24 扫描修复 ISSUE-0001~0006）。

    两级防护：
    1. 标准转义——`xml.sax.saxutils.escape`（& < > 实体化，官方 XML 净化 API）；
    2. 结构过滤——非法控制字符/孤立代理对清除 + ``]]>`` 拆断（防 CDATA 逃逸）。

    注：本函数产出的字符串用于**手工构建 XML**（_build_xml/quoteattr 路径），
    不再传入 ElementTree（ET 自身会二次转义，曾导致 &amp;amp; 双重转义）。
    """
    text = _XML_INVALID_RE.sub("", str(value))
    text = saxutils_escape(text)
    # escape 后 ]]> 已成 ]]&gt;，此行是纵深防御（防未来 escape 行为变化）
    return text.replace("]]>", "]]&gt;")


class ExportService:
    def __init__(
        self,
        task_repo: Optional[DatabaseTaskRepository] = None,
        resource_repo: Optional[DatabaseResourceRepository] = None,
    ) -> None:
        self.task_repo = task_repo or task_repository
        self.resource_repo = resource_repo or resource_repository
        self.export_dir = settings.PROJECT_ROOT / "runtime" / "exports"

    def create(self, result_record_id: str, export_format: str,
               expected_workspace: Optional[str] = None) -> Dict[str, Any]:
        record = self.task_repo.get_result(result_record_id)
        if not record:
            raise ValueError("结果记录不存在")
        export_format = export_format.lower().strip()
        contract = get_contract(record["tool_id"])
        if export_format not in contract.export_formats:
            raise ValueError(f"{contract.name} 不支持 {export_format} 导出")
        task = self.task_repo.get_task(record["task_id"])
        # 属主校验（2026-11-24 漏洞修复 V1 第二层）：他人结果不许导出
        if expected_workspace and task and task.get("workspace_id") \
                and str(task.get("workspace_id")) != str(expected_workspace):
            raise ValueError("结果记录不存在或无权导出")
        export_id = f"exp_{uuid.uuid4().hex}"
        extension = "md" if export_format == "report" else "json" if export_format == "database" else export_format
        self.export_dir.mkdir(parents=True, exist_ok=True)
        path = self.export_dir / f"{export_id}.{extension}"
        self._write(path, export_format, record, task or {})
        # 下载链接时效（2026-11-24 漏洞修复）：默认 30 天，之前无过期概念、
        # 链接永久有效；EXPORT_TTL_DAYS=0 可关回旧行为。
        expires_at = None
        if settings.EXPORT_TTL_DAYS > 0:
            expires_at = (datetime.now(ZoneInfo("Asia/Shanghai"))
                          + timedelta(days=settings.EXPORT_TTL_DAYS)).isoformat()
        saved = self.resource_repo.create_export({
            "id": export_id,
            "workspace_id": (task or {}).get("workspace_id", settings.DEFAULT_WORKSPACE_ID),
            "task_id": record["task_id"],
            "result_record_id": result_record_id,
            "format": export_format,
            "status": "succeeded",
            "object_key": str(path),
            "expires_at": expires_at,
        })
        return {
            **saved,
            "file_name": path.name,
            "content_type": CONTENT_TYPES[export_format],
            "download_url": f"/api/v1/exports/{export_id}/download",
        }

    def get(self, export_id: str) -> Optional[Dict[str, Any]]:
        value = self.resource_repo.get_export(export_id)
        if not value:
            return None
        # 过期强制生效（2026-11-24 漏洞修复）：过期导出视同不存在（下载/详情均 404）。
        expires_at = value.get("expires_at")
        if expires_at:
            try:
                if datetime.fromisoformat(str(expires_at)) < datetime.now(ZoneInfo("Asia/Shanghai")):
                    return None
            except ValueError:
                pass
        path = Path(value.get("object_key") or "")
        if not path.is_file() or self.export_dir.resolve() not in path.resolve().parents:
            return None
        return {**value, "path": path, "content_type": CONTENT_TYPES.get(value["format"], "application/octet-stream")}

    def _write(self, path: Path, export_format: str, record: Dict[str, Any], task: Dict[str, Any]) -> None:
        envelope = {
            "schema_version": record.get("schema_version", "1.0"),
            "tool_id": record["tool_id"],
            "task_id": record["task_id"],
            "record_id": record["id"],
            "created_at": record["created_at"],
            "result": record["result"],
        }
        if export_format in {"json", "database"}:
            path.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")
        elif export_format == "csv":
            self._write_csv(path, record["result"])
        elif export_format == "xml":
            # 手工构建 XML + 官方 saxutils 转义（2026-12-24 扫描修复 ISSUE-0001~0006）：
            # 数据流全程经 escape/quoteattr 净化；不再走 ElementTree（ET 自动转义对
            # 已转义串会二次转义，且不覆盖 ]]> 与控制字符）
            path.write_text(self._build_xml(record), encoding="utf-8")
        elif export_format == "rdf":
            path.write_text(self._rdf(record), encoding="utf-8")
        elif export_format == "report":
            path.write_text(self._report(record, task), encoding="utf-8")

    @staticmethod
    def _rows(result: Any) -> List[Dict[str, Any]]:
        if isinstance(result, list):
            return [item if isinstance(item, dict) else {"value": item} for item in result]
        if isinstance(result, dict):
            rows: List[Dict[str, Any]] = []
            for section, value in result.items():
                if isinstance(value, list):
                    for item in value:
                        rows.append({"section": section, **(item if isinstance(item, dict) else {"value": item})})
            return rows or [{key: json.dumps(value, ensure_ascii=False) if isinstance(value, (dict, list)) else value for key, value in result.items()}]
        return [{"value": result}]

    def _write_csv(self, path: Path, result: Any) -> None:
        rows = self._rows(result)
        fields: List[str] = []
        for row in rows:
            fields.extend(key for key in row if key not in fields)

        def _cell(value: Any) -> Any:
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            return _csv_safe(value)

        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields or ["value"], extrasaction="ignore")
            writer.writeheader()
            for row in rows:
                # 公式注入防护：单元格值经 _csv_safe 转义（2026-11-24）
                writer.writerow({key: _cell(value) for key, value in row.items()})

    @staticmethod
    def _xml_tag(name: Any) -> str:
        """元素名白名单化：仅字母数字下划线点横线（防标签注入）。"""
        return re.sub(r"[^A-Za-z0-9_.-]", "_", str(name)) or "item"

    @classmethod
    def _xml_render(cls, name: Any, value: Any, indent: str) -> List[str]:
        """递归渲染 XML 片段：所有文本经 _xml_safe（saxutils escape）净化。"""
        tag = cls._xml_tag(name)
        pad = indent
        if isinstance(value, dict):
            if not value:
                return [f"{pad}<{tag}/>"]
            inner = []
            for key, child in value.items():
                inner.extend(cls._xml_render(key, child, indent + "  "))
            return ([f"{pad}<{tag}>"] + inner + [f"{pad}</{tag}>"])
        if isinstance(value, list):
            if not value:
                return [f"{pad}<{tag}/>"]
            inner = []
            for child in value:
                inner.extend(cls._xml_render("item", child, indent + "  "))
            return ([f"{pad}<{tag}>"] + inner + [f"{pad}</{tag}>"])
        if value is None:
            return [f"{pad}<{tag}/>"]
        return [f'{pad}<{tag}>{_xml_safe(value)}</{tag}>']

    @classmethod
    def _build_xml(cls, record: Dict[str, Any]) -> str:
        """构建导出 XML 文档（2026-12-24 扫描修复：属性用 quoteattr、文本用 escape）。"""
        out = ['<?xml version="1.0" encoding="utf-8"?>']
        out.append(f"<semanticResult toolId={quoteattr(_xml_safe(record['tool_id']))} "
                   f"recordId={quoteattr(_xml_safe(record['id']))}>")
        out.extend(cls._xml_render("result", record["result"], "  "))
        out.append("</semanticResult>")
        return "\n".join(out) + "\n"

    @staticmethod
    def _escape_rdf(value: Any) -> str:
        return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

    def _rdf(self, record: Dict[str, Any]) -> str:
        triples = record["result"].get("triples", []) if isinstance(record["result"], dict) else []
        lines: List[str] = []
        base = "https://semantic-toolkit.local/resource/"
        for index, triple in enumerate(triples):
            subject = self._escape_rdf(triple.get("subject") or triple.get("head") or "")
            predicate = self._escape_rdf(triple.get("predicate") or triple.get("relation") or "relatedTo")
            obj = self._escape_rdf(triple.get("object") or triple.get("tail") or "")
            node = f"<{base}{record['id']}/triple/{index + 1}>"
            lines.extend([
                f'{node} <{base}subject> "{subject}" .',
                f'{node} <{base}predicate> "{predicate}" .',
                f'{node} <{base}object> "{obj}" .',
            ])
        return "\n".join(lines) + ("\n" if lines else "")

    @staticmethod
    def _report(record: Dict[str, Any], task: Dict[str, Any]) -> str:
        result = record["result"]
        return "\n".join([
            f"# {get_contract(record['tool_id']).name}结果报告",
            "",
            f"- 任务编号：{record['task_id']}",
            f"- 结果编号：{record['id']}",
            f"- 完成时间：{record['created_at']}",
            f"- 模型版本：{task.get('model_version') or '-'}",
            "",
            "## 结构化结果",
            "",
            "```json",
            json.dumps(result, ensure_ascii=False, indent=2),
            "```",
            "",
        ])


export_service = ExportService()
