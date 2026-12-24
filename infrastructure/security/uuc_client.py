"""统一用户中心（UUC）开放接口客户端。

依据《统一用户中心开放授权接口文档 v2.5.2》第二章（开放接口模块）：

- 认证：Basic Auth——``Authorization: Basic base64(client_id:client_secret)``
- 签名：HMAC-SHA256，密钥 = client_secret；payload 仅由公共签名参数
  （clientId / nonce / timestamp）按 ASCII 字典序拼成 ``k1=v1&k2=v2&...``，
  业务参数（token 等）不参与签名；输出十六进制小写。
- 防重放：timestamp 为毫秒时间戳（与服务端时差 ≤5 分钟）；nonce 为
  16-32 位随机串（同一 clientId 5 分钟窗口内不可重复）。
- get-by-token（§2.5）：门户 OAuth2.0 登录后 access_token 写入同域
  Cookie，子系统后端携签名调用本接口换当前登录用户信息。

调用失败语义（供鉴权中间件决策）：
- UUCTokenInvalid —— 用户中心明确判定 token 无效/过期（code=401）。
- UUCUnavailable  —— 网络故障/超时/网关错误/其他业务错误码（如签名
  配置错误）。中间件对二者均降级回 X-API-Key 通道，绝不因用户中心
  抖动锁死业务。

配置四项齐全（UUC_ENABLED/BASE_URL/CLIENT_ID/CLIENT_SECRET）时
``ready`` 为 True；任一缺失即整体关闭，模块零副作用。
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import time
import uuid

import httpx

from config.settings import settings


class UUCTokenInvalid(Exception):
    """用户中心明确判定 access_token 无效或过期（code=401）。"""


class UUCUnavailable(Exception):
    """用户中心不可达 / 超时 / 网关错误 / 其他业务错误码。"""


class UUCClient:
    """get-by-token 客户端（进程内单例 ``uuc_client``）。

    缓存策略：token→用户信息正缓存（TTL=settings.UUC_TOKEN_CACHE_TTL）
    + 无效 token 负缓存（TTL=settings.UUC_NEG_CACHE_TTL），避免每请求
    都打用户中心、以及无效 token 反复穿透。dict 赋值在 CPython 中原子，
    并发下最坏多打一次用户中心，可接受，故不加锁。
    """

    def __init__(self) -> None:
        self._pos_cache: dict[str, tuple[float, dict]] = {}
        self._neg_cache: dict[str, float] = {}

    # ---- 就绪判定 ----
    @property
    def ready(self) -> bool:
        return bool(
            settings.UUC_ENABLED
            and settings.UUC_BASE_URL
            and settings.UUC_CLIENT_ID
            and settings.UUC_CLIENT_SECRET
        )

    # ---- 签名（与文档 Java Demo generateSignature 逐行对应）----
    @staticmethod
    def _build_signature(client_id: str, timestamp: int, nonce: str,
                         client_secret: str) -> str:
        # TreeMap{clientId, nonce, timestamp} 的 ASCII 字典序恰为
        # clientId < nonce < timestamp，业务参数不参与（文档明确）
        payload = f"clientId={client_id}&nonce={nonce}&timestamp={timestamp}"
        return hmac.new(
            client_secret.encode("utf-8"), payload.encode("utf-8"),
            hashlib.sha256).hexdigest()

    @staticmethod
    def _basic_auth_header(client_id: str, client_secret: str) -> str:
        raw = f"{client_id}:{client_secret}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    # ---- 核心调用 ----
    async def get_user_by_token(self, token: str) -> dict:
        """用门户 access_token 换用户信息（dict 含 username/nickname/org 等）。

        Raises:
            UUCTokenInvalid: 用户中心判定 token 无效/过期。
            UUCUnavailable: 用户中心不可达或返回其他错误码。
        """
        if not self.ready:
            raise UUCUnavailable("UUC 未启用或配置不齐全")
        token = (token or "").strip()
        if not token:
            raise UUCTokenInvalid("空的 access_token")

        now = time.time()
        # 负缓存命中：近期已被判无效的 token 不再打用户中心
        neg_until = self._neg_cache.get(token)
        if neg_until and neg_until > now:
            raise UUCTokenInvalid("access_token 无效（负缓存）")
        pos = self._pos_cache.get(token)
        if pos and pos[0] > now:
            return pos[1]

        cid = settings.UUC_CLIENT_ID
        secret = settings.UUC_CLIENT_SECRET
        ts = int(time.time() * 1000)
        nonce = uuid.uuid4().hex  # 32 位，满足 16-32 位要求，5 分钟窗口内不重复
        body = {
            "clientId": cid,
            "timestamp": ts,
            "nonce": nonce,
            "signature": self._build_signature(cid, ts, nonce, secret),
            "token": token,
        }
        url = settings.UUC_BASE_URL + "/open-api/system/user/get-by-token"
        headers = {
            "Authorization": self._basic_auth_header(cid, secret),
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=settings.UUC_TIMEOUT_SECONDS) as hc:
                resp = await hc.post(url, json=body, headers=headers)
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            raise UUCUnavailable(f"用户中心不可达：{exc.__class__.__name__}") from exc

        if resp.status_code != 200:
            raise UUCUnavailable(f"用户中心网关错误：HTTP {resp.status_code}")
        try:
            payload = resp.json()
        except ValueError as exc:
            raise UUCUnavailable("用户中心响应非 JSON") from exc

        code = payload.get("code")
        if code == 0 and isinstance(payload.get("data"), dict):
            user = payload["data"]
            self._pos_cache[token] = (now + settings.UUC_TOKEN_CACHE_TTL, user)
            self._neg_cache.pop(token, None)
            # 顺带清理过期项，防长跑进程缓存膨胀
            if len(self._pos_cache) > 4096:
                self._pos_cache = {
                    k: v for k, v in self._pos_cache.items() if v[0] > now}
            return user
        if code == 401:
            self._neg_cache[token] = now + settings.UUC_NEG_CACHE_TTL
            self._pos_cache.pop(token, None)
            raise UUCTokenInvalid(str(payload.get("msg") or "访问令牌不存在"))
        raise UUCUnavailable(f"用户中心业务错误：code={code} msg={payload.get('msg')}")


# 进程内单例（presentation/main.py 鉴权中间件直接引用）
uuc_client = UUCClient()


# ---- 自测：python -m infrastructure.security.uuc_client ----
if __name__ == "__main__":  # pragma: no cover
    async def _demo() -> None:
        sig = UUCClient._build_signature(
            "sso-dom", 1718900000000,
            "5f4dcc3b5aa765d61d8327deb882cf99", "123456")
        print("payload = clientId=sso-dom&nonce=5f4dcc3b5aa765d61d8327deb882cf99"
              "&timestamp=1718900000000")
        print("signature(HMAC-SHA256, secret=123456) =", sig)
        print("basic =", UUCClient._basic_auth_header("default", "admin123"))
    asyncio.run(_demo())
