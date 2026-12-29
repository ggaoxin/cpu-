"""GLM 大模型客户端。

采用 OpenAI 兼容协议调用智谱 GLM-5.2。所有功能点统一通过本客户端
访问大模型，模型名、密钥、温度等由 config/settings 统一管理。
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Optional

import openai
from openai import OpenAI

from config.settings import settings
from infrastructure.llm.prompt_isolation import ANTI_INJECTION_DIRECTIVE
from infrastructure.security.log_safe import log_safe, log_path  # 扫描加固(2026-12-18)

logger = logging.getLogger(__name__)


class GLMClient:
    """GLM 大模型客户端封装。"""

    def __init__(self) -> None:
        # 未配置密钥时也允许构造（服务可启动、前端/数据库可联调）；
        # 真正依赖模型的功能在 chat() 中由 llm_configured 守卫返回明确错误。
        api_key = settings.GLM_API_KEY or "not-configured"
        self._client = OpenAI(
            api_key=api_key,
            base_url=settings.GLM_BASE_URL,
            # timeout 用元组（connect, read, write, pool）而非 httpx.Timeout 对象：
            # 新版 openai SDK 的 HTTP 层已切换为后继包 httpx2，其客户端只接受
            # number/None/tuple/httpx2.Timeout——传 httpx.Timeout 在严格校验的
            # httpx2 版本上直接 TypeError（2026-11-30 CI run#82 六个测试文件
            # 收集失败 exit 2 的根因）。元组对 httpx 与 httpx2 双兼容
            timeout=(settings.GLM_CONNECT_TIMEOUT_SECONDS, 60.0, 60.0, 60.0),
            max_retries=0,  # 不重试：个别摘要会让 GLM 长时挂起，重试只加倍等待
        )
        self.model = settings.GLM_MODEL
        self.temperature = settings.GLM_TEMPERATURE

    def chat(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: Optional[float] = None,
        response_json: bool = True,
        timeout: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> str:
        """调用对话接口，返回模型文本内容。

        Args:
            system_prompt: 系统提示词（含规则库内容）。
            user_prompt:   用户输入（含待处理文本）。
            temperature:   采样温度，默认使用全局配置。
            response_json: 是否强制 JSON 输出。
            timeout:       单次请求超时（秒），默认用客户端配置。
            max_tokens:    输出最大 token 数（防 runaway 生成导致挂起）。
        Returns:
            模型返回的文本内容。
        """
        if not settings.llm_configured:
            raise RuntimeError(
                "当前功能需要大模型，但尚未配置 GLM_API_KEY；请在 config/.env 中配置后重试。"
            )
        # 提示词注入防护（2026-11-24 漏洞修复 V2 建议3）：所有 AI 调用的唯一出口，
        # 统一在系统提示词末尾追加防注入指令，配合各起草点的 <user_content> 定界标记。
        messages = [
            {"role": "system", "content": f"{system_prompt}{ANTI_INJECTION_DIRECTIVE}"},
            {"role": "user", "content": user_prompt},
        ]
        kwargs: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature if temperature is None else temperature,
        }
        if response_json:
            kwargs["response_format"] = {"type": "json_object"}
        if timeout is not None:
            # Keep the task-specific read timeout while failing fast when the
            # configured GLM endpoint itself cannot be reached.
            # 同上：元组而非 httpx.Timeout（httpx2 客户端类型校验）
            kwargs["timeout"] = (
                min(settings.GLM_CONNECT_TIMEOUT_SECONDS, timeout),
                timeout, timeout, timeout,
            )
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        # GLM-5.2 是推理模型，reasoning_tokens 会让响应极慢甚至 max_tokens 截断致空内容。
        # 分类/抽取等结构化任务无需推理，关闭后直接出 JSON，快且稳。
        kwargs["extra_body"] = {"thinking": {"type": "disabled"}}

        logger.info("GLM 调用 model=%s, json=%s", self.model, response_json)
        # 429 限流时温和退避重试（并发场景偶发限流，重试可消化避免单篇失败拖累整体）
        import time as _time
        last_exc: Optional[Exception] = None
        for attempt in range(3):
            try:
                resp = self._client.chat.completions.create(**kwargs)
                content = resp.choices[0].message.content or ""
                return content
            except openai.RateLimitError as exc:
                last_exc = exc
                if attempt < 2:
                    wait = 1.0 * (attempt + 1)  # 1s, 2s
                    logger.warning("GLM 限流(429)，%ds 后重试 %d/2", wait, attempt + 1)
                    _time.sleep(wait)
                    continue
                # 429 不一定是限流:智谱 1113(余额不足)等也返回 429,透出真实原因避免误导
                detail = ""
                body = getattr(exc, "body", None) or getattr(exc, "response", None)
                try:
                    import json as _json
                    raw = getattr(exc, "message", "") or str(body)
                    if isinstance(body, dict):
                        raw = _json.dumps(body, ensure_ascii=False)
                    for _code, _msg in (("1113", "余额不足或无可用资源包"), ("1301", "内容不合规"), ("1214", "并发超限")):
                        if _code in raw or _msg in raw:
                            detail = f"（真实原因：{_msg}，请到开放平台检查账户）"
                            break
                except Exception:  # noqa: BLE001
                    pass
                raise RuntimeError(
                    f"[限流429] GLM接口限流，请降低 GLM_MAX_CONCURRENCY(当前{settings.GLM_MAX_CONCURRENCY})或稍后重试{detail}"
                ) from exc
            except openai.APITimeoutError as exc:
                raise RuntimeError("[超时] GLM接口请求超时，可能模型繁忙或 timeout 过小") from exc
            except openai.APIConnectionError as exc:
                raise RuntimeError(
                    f"[网络] GLM接口连接失败，请检查网络或 GLM_BASE_URL({settings.GLM_BASE_URL})"
                ) from exc
            except openai.BadRequestError as exc:
                raise RuntimeError(f"[请求错误400] GLM拒绝请求：{exc}") from exc
            except openai.InternalServerError as exc:
                raise RuntimeError(f"[服务端5xx] GLM服务内部错误：{exc}") from exc
            except openai.APIStatusError as exc:
                raise RuntimeError(f"[接口错误{exc.status_code}] GLM返回异常：{exc}") from exc
            except openai.APIError as exc:
                raise RuntimeError(f"[GLM错误] {exc}") from exc
        raise RuntimeError(f"[GLM错误] 调用失败：{last_exc}") from last_exc

    def chat_json(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: Optional[float] = None,
        timeout: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> Dict[str, Any]:
        """调用对话接口并解析为 JSON 字典；解析失败抛 ValueError。

        - GLM 偶发返回空 content（200 响应但内容为空），检测到空内容自动重试最多 2 次。
        - GLM 偶发因 max_tokens 截断返回非合法 JSON：先尝试 _repair_json 修复（补全
          未闭合的字符串/括号），仍失败则增大 max_tokens 重试一次。
        """
        import time as _time
        raw = ""
        for attempt in range(3):
            raw = self.chat(system_prompt, user_prompt, temperature=temperature,
                            response_json=True, timeout=timeout, max_tokens=max_tokens)
            if raw and raw.strip():
                break
            logger.warning("GLM 返回空内容，重试 %d/2", attempt + 1)
            _time.sleep(1.0 * (attempt + 1))
        # 0. 剥 markdown 代码围栏（2026-10-18 修复：GLM 偶发用 ```json 包裹
        #    JSON 返回，json.loads 直接失败、_repair_json 误补围栏、重试同款
        #    围栏——参考文献条目解析实测全挂的根因）
        raw = self._strip_code_fence(raw)
        # 1. 直接解析
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
        # 1.5 非法 JSON 的两类已知字形缺陷修复（2026-12-18 深夜验收测试定位：
        #     GLM 输出中文内容时偶发破坏 JSON 字符串的字面引号结构——
        #     a) 字符串内部未转义英文引号（引用原文短语），字符串提前截断；
        #        单接口 09 与聚合并发 zh-abstract-move 全部失败样本的根因；
        #     b) 值缺失左引号（"key":：中文…… 形，模型把全角冒号紧跟
        #        半角冒号输出）。两类都非截断，增大 max_tokens 重试拿到
        #        同款句式仍失败，故在解析侧修复。）
        for desc, fixed in self._json_glyph_repairs(raw):
            if fixed == raw:
                continue
            try:
                parsed = json.loads(fixed)
                logger.warning("GLM JSON %s，修复后解析成功", desc)
                return parsed
            except json.JSONDecodeError:
                continue
        # 2. 修复截断的 JSON
        try:
            repaired = self._repair_json(raw)
            logger.warning("GLM JSON 疑似截断，已补全修复后解析成功")
            if isinstance(repaired, dict):
                # 截断自愈有损标记（2026-11-30 用户定稿）：语法补全只闭合括号/引号，
                # 不恢复被截内容——尾部条目已丢失。打 _json_truncated 供调用方
                # （如概念定义批量抽取）上报"结果可能不完整"；关注该键的调用方
                # pop 后使用，不关注的自然忽略（读各自字段不受影响）
                repaired["_json_truncated"] = True
            return repaired
        except json.JSONDecodeError:
            pass
        # 2.5 组合缺陷：字形缺陷 + 截断并存时，先修字形再补全
        for desc, fixed in self._json_glyph_repairs(raw):
            try:
                combined = self._repair_json(fixed)
                if isinstance(combined, dict):
                    combined["_json_truncated"] = True
                return combined
            except json.JSONDecodeError:
                continue
        # 3. 修复失败 → 增大 max_tokens 重试一次
        retry_tokens = (max_tokens * 2) if max_tokens else 2000
        logger.warning("GLM JSON 解析失败，增大 max_tokens=%d 重试一次", retry_tokens)
        raw2 = self.chat(system_prompt, user_prompt, temperature=temperature,
                         response_json=True, timeout=timeout, max_tokens=retry_tokens)
        if raw2 and raw2.strip():
            r2 = self._strip_code_fence(raw2)
            try:
                return json.loads(r2)
            except json.JSONDecodeError:
                for desc, fixed in self._json_glyph_repairs(r2):
                    if fixed == r2:
                        continue
                    try:
                        parsed2 = json.loads(fixed)
                        logger.warning("GLM JSON 重试返回%s，修复后解析成功", desc)
                        return parsed2
                    except json.JSONDecodeError:
                        continue
                try:
                    return self._repair_json(r2)
                except json.JSONDecodeError:
                    pass
                # 2.5b 组合缺陷（2026-12-19 E 类修复）：重试返回同样可能"字形+截断"
                # 并存——第一次 raw 有此组合链（上方 2.5 步骤），r2 此前缺失，
                # 24h 稳定性实测一次重试返回组合缺陷导致任务失败
                for desc, fixed in self._json_glyph_repairs(r2):
                    try:
                        combined = self._repair_json(fixed)
                        if isinstance(combined, dict):
                            combined["_json_truncated"] = True
                        logger.warning("GLM JSON 重试返回%s+截断，组合修复后解析成功", desc)
                        return combined
                    except json.JSONDecodeError:
                        continue
        # 日志 dump 修正（E 类配套）：重试过则 dump 重试返回（真正的失败载荷），
        # 否则 dump 原始——此前固定 dump 第一次 raw，重试失败时误导排查。
        # log_safe 脱敏保留（2026-12-18 扫描加固），与 E 类 dump 修正合并
        # 2026-12-29 复扫根治：净化内联于 sink 行（弃用 log_safe 包装）
        import re as _re_log
        logger.error("GLM 返回非合法 JSON：%s",
                     _re_log.sub(r"[\x00-\x1f]", " ",
                                 str(raw2 if raw2 and raw2.strip() else raw))[:500])
        raise ValueError("大模型返回无法解析为 JSON（已尝试修复与重试）")

    @staticmethod
    def _strip_code_fence(raw: str) -> str:
        """剥 markdown 代码围栏：完整 ```json ... ``` 取内容；截断未闭合时
        只剥开头的 ```json 行（配合 _repair_json 修复截断体）"""
        s = raw.strip()
        m = re.match(r"^```[a-zA-Z]*[ \t]*\n?(.*?)\n?[ \t]*```[ \t]*$", s, re.S)
        if m:
            return m.group(1).strip()
        m2 = re.match(r"^```[a-zA-Z]*[ \t]*\n", s)
        if m2:
            return s[m2.end():]
        return s

    @staticmethod
    def _repair_json(raw: str) -> Dict[str, Any]:
        """修复被 max_tokens 截断的 JSON：闭合未配对的字符串与括号。

        扫描时跳过字符串内部的括号，末尾按需补 " / ] / }。仅对结构层截断有效。
        """
        s = raw.strip()
        opens: list[str] = []
        in_str = False
        escape = False
        for ch in s:
            if escape:
                escape = False
                continue
            if ch == "\\":
                escape = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if ch in "{[":
                opens.append(ch)
            elif ch == "}" and opens and opens[-1] == "{":
                opens.pop()
            elif ch == "]" and opens and opens[-1] == "[":
                opens.pop()
        suffix = ""
        if in_str:
            suffix += '"'
        for ch in reversed(opens):
            suffix += "]" if ch == "[" else "}"
        if not suffix:
            raise json.JSONDecodeError("无需补全但仍非法", s, 0)
        return json.loads(s + suffix)

    @staticmethod
    def _fix_inner_quotes(raw: str) -> str:
        """修复字符串值内部未转义的双引号（GLM 引用原文短语时偶发）。

        状态机扫描：处于字符串内遇到的引号，看其后第一个非空白字符——
        是 , } ] : 之一或已到结尾，判定为该字符串的收尾引号；否则判定为
        内部引号，补 \\ 转义。已转义序列原样保留。仅在直接解析失败后
        调用，对合法 JSON 恒等无害。
        """
        out: list[str] = []
        i, n = 0, len(raw)
        in_str = False
        while i < n:
            ch = raw[i]
            if in_str and ch == "\\":
                out.append(ch)
                if i + 1 < n:
                    out.append(raw[i + 1])
                    i += 2
                    continue
            if ch == '"':
                if not in_str:
                    in_str = True
                    out.append(ch)
                else:
                    j = i + 1
                    while j < n and raw[j] in " \t\r\n":
                        j += 1
                    if j >= n or raw[j] in ",}]:":
                        in_str = False
                        out.append(ch)
                    else:
                        out.append('\\"')
            else:
                out.append(ch)
            i += 1
        return "".join(out)

    @staticmethod
    def _fix_missing_open_quote(raw: str) -> str:
        """修复值缺失左引号的字形缺陷："key":：中文…… 形。

        模型偶发把全角冒号紧跟半角冒号输出（值的开头 ASCII 引号丢失）。
        仅当冒号后紧跟 CJK/全角字符（合法 JSON 值不可能以此开头）时补开引号，
        避免 URL（http:）、时间等 ASCII 场景误插。仅在解析失败后调用，
        误插也会因 loads 失败被自然拒绝。
        """
        return re.sub(r'(?<=:)(?=[一-鿿　-〿＀-￯])', ' "', raw)

    @staticmethod
    def _fix_orphan_values(raw: str) -> str:
        """修复对象内键名丢失、只剩孤值的字形缺陷（2026-12-19 验收定位，
        GLM 偶发把 "content": 整个键名吞掉）：

            {"move_type":"应用价值","","source_sections":[]}

        值字符串直接占了键位。括号栈状态机判定：对象内处于"期待键"状态时，
        字符串结束后第一个非空白字符不是 ':' → 判为孤值，在其开头引号前插
        "_orphan": 补成合法键值对。语义层对该键无感知（归一化读不到
        content 走"语步无内容（可空）"优雅降级）。合法 JSON 中期待键状态
        的字符串后必跟 ':'（语法强制），故对合法输入恒等无害。
        """
        out: list[str] = []
        stack: list[str] = []  # "K"=对象期待键 "V"=对象期待值 "A"=数组
        i, n = 0, len(raw)
        in_str = False
        escape = False
        str_out_pos = 0  # 当前字符串开头引号在 out 中的下标
        while i < n:
            ch = raw[i]
            if in_str:
                out.append(ch)
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_str = False
                    j = i + 1
                    while j < n and raw[j] in " \t\r\n":
                        j += 1
                    nxt = raw[j] if j < n else ""
                    if stack and stack[-1] == "K" and nxt != ":":
                        # 键位孤值：前插 _orphan 键名，本字符串降为它的值
                        out.insert(str_out_pos, '"_orphan": ')
                        stack[-1] = "V"  # 后续 , 或 } 按值结束处理
                i += 1
                continue
            if ch == '"':
                in_str = True
                str_out_pos = len(out)
                out.append(ch)
            elif ch == "{":
                stack.append("K")
                out.append(ch)
            elif ch == "[":
                stack.append("A")
                out.append(ch)
            elif ch in "}]":
                if stack:
                    stack.pop()
                out.append(ch)
            elif ch == ":":
                if stack and stack[-1] == "K":
                    stack[-1] = "V"
                out.append(ch)
            elif ch == ",":
                if stack and stack[-1] == "V":
                    stack[-1] = "K"
                out.append(ch)
            else:
                out.append(ch)
            i += 1
        return "".join(out)

    @staticmethod
    def _json_glyph_repairs(raw: str):
        """已知 JSON 字形缺陷修复变体生成器：输出 (说明, 修复文本) 序列。"""
        moq = GLMClient._fix_missing_open_quote(raw)
        ov = GLMClient._fix_orphan_values(raw)
        yield "含字符串内部未转义引号", GLMClient._fix_inner_quotes(raw)
        yield "值缺失左引号", moq
        yield "既缺左引号又含内部未转义引号", GLMClient._fix_inner_quotes(moq)
        yield "对象内键名丢失孤值", ov
        yield "孤值叠加内部未转义引号", GLMClient._fix_inner_quotes(ov)


# 单例
glm_client = GLMClient()
