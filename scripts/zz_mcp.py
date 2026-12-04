"""Read-only Streamable HTTP client for the official Zhuanzhuan market tool."""

import json
import re
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener


ENDPOINT = "https://mcp.zhuanzhuan.com/zai/zai-transfer"
PROTOCOL = "2025-11-25"
RESPONSE_LIMIT = 128_000


class MCPError(ValueError):
    def __init__(self, kind, message, *, http_status=None, rpc_code=None):
        super().__init__(message)
        self.kind = kind
        self.http_status = http_status
        self.rpc_code = rpc_code


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read_message(response, request_id):
    content_type = response.headers.get_content_type()
    if content_type == "application/json":
        data = response.read(RESPONSE_LIMIT + 1)
        if len(data) <= RESPONSE_LIMIT:
            return json.loads(data)
    elif content_type == "text/event-stream":
        remaining = RESPONSE_LIMIT
        data = []
        while remaining:
            line = response.readline(remaining + 1)
            remaining -= len(line)
            if remaining < 0:
                break
            if not line or not line.strip():
                if data:
                    message = json.loads(b"\n".join(data))
                    if isinstance(message, dict) and message.get("id") == request_id:
                        return message
                    data.clear()
                if not line:
                    break
            elif line.startswith(b"data:"):
                data.append(line[5:].lstrip(b" ").rstrip(b"\r\n"))
    raise MCPError("protocol", "转转网关未返回有效的 MCP 响应。")


class ZhuanzhuanMCP:
    def __init__(self, token, *, timeout=12, opener=None):
        if not re.fullmatch(r"[A-Za-z0-9._~+/\-]+=*", token):
            raise MCPError("config", "转转凭据格式无效，请检查 Secret 中是否只有 Token。")
        self.opener = opener if opener is not None else build_opener(DirectOnly())
        self.timeout = timeout
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        self.request_id = 0
        self.initialized = False

    def _request(self, method, params=None, *, notification=False):
        body = {"jsonrpc": "2.0", "method": method}
        if not notification:
            self.request_id += 1
            body["id"] = self.request_id
        if params is not None:
            body["params"] = params

        request = Request(ENDPOINT, data=json.dumps(body).encode(), headers=self.headers)
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                session = response.headers.get("MCP-Session-Id")
                if session:
                    self.headers["MCP-Session-Id"] = session
                if notification:
                    return None
                message = read_message(response, self.request_id)
        except HTTPError as error:
            error.close()
            detail = "，请检查 Token 和只读行情权限" if error.code in {401, 403} else ""
            raise MCPError("http", f"转转网关返回 HTTP {error.code}{detail}。", http_status=error.code) from None
        except (OSError, HTTPException):
            raise MCPError("network", "暂时无法连接转转网关。") from None
        except MCPError:
            raise
        except (ValueError, RecursionError):
            raise MCPError("protocol", "转转网关返回的数据格式无效。") from None

        if not isinstance(message, dict) or message.get("id") != self.request_id:
            raise MCPError("protocol", "转转网关响应与请求不匹配。")
        error = message.get("error")
        if isinstance(error, dict):
            code = error.get("code")
            raise MCPError("rpc", "转转 MCP 未接受本次请求。", rpc_code=code if type(code) is int else None)
        result = message.get("result")
        if not isinstance(result, dict):
            raise MCPError("protocol", "转转网关没有返回数据对象。")
        return result

    def initialize(self):
        if self.initialized:
            return
        result = self._request("initialize", {
            "protocolVersion": PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": "ItisTime", "version": "1.0"},
        })
        version = result.get("protocolVersion")
        if not isinstance(version, str) or version not in {PROTOCOL, "2025-06-18", "2025-03-26"}:
            raise MCPError("protocol", "转转网关协商了无法识别的 MCP 版本。")
        self.headers["MCP-Protocol-Version"] = version
        self._request("notifications/initialized", notification=True)
        self.initialized = True

    def _call_tool(self, name, params, failure_note):
        self.initialize()
        result = self._request("tools/call", {"name": name, "arguments": params})
        if result.get("isError"):
            raise MCPError("tool", failure_note)
        return result

    def market_price(self, params):
        return self._call_tool("market_price", params, "转转成交行情接口未返回区间。")

    def search(self, params):
        return self._call_tool("search", params, "转转在售搜索未返回结果。")
