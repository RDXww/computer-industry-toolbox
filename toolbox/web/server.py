import json
import re
import socket
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote

from ..builder.errors import BuilderError
from ..builder.project import sample_project
from ..core import ToolRegistry
from ..i18n import DEFAULT_LANG, LANGUAGES, prefixed_catalog, translate
from ..perspectives import (
    GENERAL_ID,
    UnknownProfileError,
    build_catalog,
    general_profile,
    get_profile,
    list_profiles,
    load_profiles,
)
from .views import render_builder_page, render_index, render_profile_error, tool_metadata


MAX_BODY = 1024 * 1024
# 代码工坊允许上传多文件源码（总量 4MiB），JSON 信封上限放宽到 8MiB。
BUILDER_MAX_BODY = 8 * 1024 * 1024
BUILDER_DRAIN_LIMIT = BUILDER_MAX_BODY + 256 * 1024
# 413 前的有界排空上限：覆盖“仅略超 MAX_BODY”的整包请求（+256KiB 余量，
# 与复审 R1 观测到的真实越界幅度匹配）。分块读取并丢弃，内存占用恒定；
# 达到上限仍未排空则放弃，按 413 响应并关闭连接（best-effort：超大 body
# 或持续慢发的客户端仍可能收到连接重置 RST）。
DRAIN_LIMIT = MAX_BODY + 256 * 1024
DRAIN_CHUNK = 64 * 1024
STATIC_DIR = Path(__file__).resolve().with_name("static")
STATIC_FILES = {
    "/static/app.css": ("app.css", "text/css"),
    "/static/app.js": ("app.js", "text/javascript"),
    "/static/draft-store.js": ("draft-store.js", "text/javascript"),
    "/static/jsonloss.js": ("jsonloss.js", "text/javascript"),
    "/static/favicon.svg": ("favicon.svg", "image/svg+xml"),
    "/static/builder.css": ("builder.css", "text/css"),
    "/static/builder.js": ("builder.js", "text/javascript"),
}
BUILDER_STATIC_PATHS = {"/static/builder.css", "/static/builder.js"}
BUILDER_API_PREFIX = "/api/builder/"
BUILDER_PAGE_PATHS = {"/builder", "/builder/"}


def _authority(host: str, port: int) -> str:
    name = f"[{host}]" if ":" in host else host.lower()
    return f"{name}:{port}"


def _is_loopback_address(address: str | None) -> bool:
    if not address:
        return False
    if address in ("127.0.0.1", "::1", "localhost"):
        return True
    # 127.0.0.0/8 整个回环段都视为本机。
    return address.startswith("127.")


def _browser_language(header: str) -> str:
    preferred = DEFAULT_LANG
    best_weight = 0.0
    for item in header.lower().split(","):
        match = re.fullmatch(
            r"(zh|en)(?:-[a-z0-9]+)*(?:\s*;\s*q=([01](?:\.[0-9]{0,3})?))?", item.strip()
        )
        if match:
            weight = float(match[2] or 1)
            if best_weight < weight <= 1:
                preferred = "en" if match[1] == "en" else "zh-CN"
                best_weight = weight
    return preferred


class ToolboxServer(ThreadingHTTPServer):
    def __init__(self, registry: ToolRegistry, host: str = "127.0.0.1", port: int = 0,
                 builder=None):
        if not host or not 0 <= port <= 65535:
            raise ValueError("Invalid host or port / 主机或端口无效")
        if ":" in host:
            self.address_family = socket.AF_INET6
        self.registry = registry
        # 代码工坊子系统；None 时所有 /builder 路由按 404 处理（测试/裁剪部署）。
        self.builder = builder
        self.host = host
        # 视角投影层为展示层：JSON 损坏/覆盖校验失败时 fail-loud 到 stderr，
        # 但服务必须继续可用——回退仅 general，不影响 /api/tools 与 /api/run。
        try:
            self.profiles = load_profiles(registry)
        except Exception as exc:  # noqa: BLE001 - 启动期展示配置回退，需兜底所有加载/校验异常
            print(f"[perspectives] 视角配置加载失败，回退仅 general：{exc}", file=sys.stderr)
            self.profiles = [general_profile(registry)]
        super().__init__((host, port), _Handler)
        address, port = self.server_address[:2]
        self.url = f"http://{_authority(address, port)}/"
        local = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(address, address)
        self.browser_url = f"http://{_authority(local, port)}/"


def _unique_fields(pairs: list[tuple]) -> dict:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def _reject_constant(value: str):
    raise ValueError


def _json(status: int, value: object) -> tuple[int, str, bytes]:
    body = json.dumps(value, ensure_ascii=False, allow_nan=False)
    return status, "application/json", body.encode("utf-8", "backslashreplace")


class _Handler(BaseHTTPRequestHandler):
    server: ToolboxServer
    timeout = 10
    lang = DEFAULT_LANG

    def log_message(self, format, *args):
        return

    def version_string(self):
        # 不暴露 BaseHTTPRequestHandler 默认的 “BaseHTTP/x.x Python/x.y.z” 指纹。
        # 直接返回固定字符串，避免拼接 server_version/sys_version 留下尾空格。
        return "Toolbox"

    def _error(self, status: int, code: str):
        message = translate(f"error.{code}", self.lang)
        return _json(status, {"ok": False, "error": {"code": code, "message": message}})

    def _valid_origin(self) -> bool:
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1:
            return False
        host = hosts[0].lower()
        address, port = self.connection.getsockname()[:2]
        allowed = {address, self.server.host}
        if address in ("127.0.0.1", "::1"):
            allowed.add("localhost")
        authority = f"{host}:80" if port == 80 and not host.endswith(":80") else host
        if authority not in {_authority(name, port) for name in allowed}:
            return False
        origins = self.headers.get_all("Origin", [])
        return not origins or origins == [f"http://{host}"]

    def _drain_oversized_body(self, declared_size: int, cap: int = DRAIN_LIMIT) -> None:
        """发送 413 前有界读取并丢弃超限请求体（复审 R1/N6）。

        - 最多读取 ``min(declared_size, cap)`` 字节，按 DRAIN_CHUNK
          分块丢弃，不写日志、不缓存 body，内存占用恒定；
        - 复用 handler 的 socket 超时（``self.timeout``，StreamRequestHandler
          已在 setup 中 settimeout），慢客户端超时即放弃，避免工作线程挂死；
        - 对端提前关闭（EOF）或连接被中止时立即返回。best-effort：达到排空
          上限仍未读完时由调用方照常发 413 并关闭连接，超大 body 客户端仍可能
          收到连接重置（RST），客户端应把该情形视为网络错误并重试/提示。
        """
        remaining = min(declared_size, cap)
        try:
            self.connection.settimeout(self.timeout)
            while remaining > 0:
                chunk = self.rfile.read(min(DRAIN_CHUNK, remaining))
                if not chunk:
                    break  # 对端提前关闭写侧或连接中断
                remaining -= len(chunk)
        except OSError:
            # socket.timeout（3.10 起为 TimeoutError 别名）、ConnectionResetError、
            # ConnectionAbortedError 等均在此收敛；不改变后续 413 响应契约。
            return

    def _run(self):
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get_content_type() != "application/json"
            or "Transfer-Encoding" in self.headers
            or len(lengths) != 1
            or not lengths[0].isascii()
            or not lengths[0].isdigit()
        ):
            return self._error(400, "invalid_request")
        # 11 位以上十进制数必然超过 MAX_BODY；先于 int() 拦截，避免对超长数字串
        # 做整数转换（Python 3.11+ 的 int 最大位数限制）。排空按上限尽力而为。
        if len(lengths[0]) > 10:
            self._drain_oversized_body(DRAIN_LIMIT)
            self.close_connection = True
            return self._error(413, "request_too_large")
        size = int(lengths[0])
        if size > MAX_BODY:
            # R1/N6：先有界排空再发 413，降低客户端整包发送时服务端未读即关
            # 连接引发的 RST（WinError 10053）概率；排空失败不改变 413 信封。
            self._drain_oversized_body(size)
            # 413 后连接状态不可靠（尤其排空未完成时），统一关闭，不做 keep-alive 复用。
            self.close_connection = True
            return self._error(413, "request_too_large")
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                return self._error(400, "invalid_request")
            request = json.loads(
                body.decode("utf-8"), object_pairs_hook=_unique_fields, parse_constant=_reject_constant
            )
        except (ValueError, RecursionError, TimeoutError):
            return self._error(400, "invalid_request")
        # profile 仅为查询/视图概念：允许顶层可选 profile 键但完全忽略其值
        # （含非字符串/空值，不参与任何工具绑定）；其余未知顶层键仍按
        # invalid_request 拒绝。args 内出现 profile 仍由 core 绑定层拒绝。
        if (
            not isinstance(request, dict)
            or not {"tool", "args"} <= request.keys()
            or not request.keys() <= {"tool", "args", "profile"}
            or not isinstance(request["tool"], str)
            or not request["tool"]
            or not isinstance(request["args"], dict)
        ):
            return self._error(400, "invalid_request")

        outcome = self.server.registry.run(request["tool"], request["args"], self.lang)
        if outcome["ok"]:
            return _json(200, {"ok": True, "result": outcome["data"]})
        statuses = {"unknown_tool": 404, "internal_error": 500, "invalid_result": 500}
        return _json(statuses.get(outcome["error"]["code"], 400), outcome)

    # ------------------------------------------------------------------
    # 代码工坊 Builder Studio
    # ------------------------------------------------------------------

    def _error_builder(self, exc: BuilderError):
        message = translate(f"error.{exc.code}", self.lang)
        if exc.params:
            # 文案中的 {name} 占位符由服务端安全插值；缺失/非法占位符时保留模板。
            try:
                safe_params = {
                    key: ("" if value is None else value)
                    for key, value in exc.params.items()
                }
                message = message.format_map(safe_params)
            except (KeyError, IndexError, ValueError, TypeError):
                pass
        return _json(exc.status, {
            "ok": False,
            "error": {"code": exc.code, "message": message, "params": exc.params},
        })

    def _builder_guard(self):
        """返回错误响应元组；None 表示放行。

        代码工坊能在本机编译/执行代码，仅允许回环监听；非回环（--host 0.0.0.0
        等）时整体禁用，避免把本地执行能力暴露到局域网。
        """
        if self.server.builder is None:
            return self._error(404, "not_found")
        bound_host = self.server.server_address[0]
        if not _is_loopback_address(bound_host):
            return self._error(403, "builder_disabled")
        return None

    def _read_builder_json(self):
        """读取并校验代码工坊 JSON 请求体（上限 8MiB）。返回 (payload, error)。"""
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get_content_type() != "application/json"
            or "Transfer-Encoding" in self.headers
            or len(lengths) != 1
            or not lengths[0].isascii()
            or not lengths[0].isdigit()
        ):
            return None, self._error(400, "invalid_request")
        if len(lengths[0]) > 10:
            self._drain_oversized_body(BUILDER_DRAIN_LIMIT, BUILDER_DRAIN_LIMIT)
            self.close_connection = True
            return None, self._error(413, "request_too_large")
        size = int(lengths[0])
        if size > BUILDER_MAX_BODY:
            self._drain_oversized_body(size, BUILDER_DRAIN_LIMIT)
            self.close_connection = True
            return None, self._error(413, "request_too_large")
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                return None, self._error(400, "invalid_request")
            payload = json.loads(
                body.decode("utf-8"),
                object_pairs_hook=_unique_fields,
                parse_constant=_reject_constant,
            )
        except (ValueError, RecursionError, TimeoutError):
            return None, self._error(400, "invalid_request")
        if not isinstance(payload, dict):
            return None, self._error(400, "invalid_request")
        return payload, None

    def _builder_post(self, path: str):
        guard = self._builder_guard()
        if guard is not None:
            return guard
        payload, error = self._read_builder_json()
        if error is not None:
            return error
        service = self.server.builder
        try:
            if path == f"{BUILDER_API_PREFIX}build":
                result = service.build(payload)
            elif path == f"{BUILDER_API_PREFIX}run":
                result = service.run(payload)
            else:
                return self._error(404, "not_found")
        except BuilderError as exc:
            return self._error_builder(exc)
        return _json(200, {"ok": True, "result": result})

    def _builder_page(self):
        guard = self._builder_guard()
        if guard is not None:
            return guard
        html = render_builder_page(self.lang)
        return 200, "text/html", html.encode("utf-8")

    def _builder_get_api(self, path: str, query_pairs: dict):
        guard = self._builder_guard()
        if guard is not None:
            return guard
        service = self.server.builder
        if path == f"{BUILDER_API_PREFIX}toolchain":
            return _json(200, {"ok": True, "result": service.status()})
        if path == f"{BUILDER_API_PREFIX}strings":
            strings = prefixed_catalog(
                self.lang, ("builder.", "error.builder_"))
            return _json(200, {"ok": True, "result": strings})
        if path == f"{BUILDER_API_PREFIX}sample":
            kind_values = query_pairs.get("kind")
            kind = kind_values[0] if kind_values and len(kind_values) == 1 else "cpp"
            if kind not in ("cpp", "python"):
                return self._error(400, "invalid_request")
            return _json(200, {"ok": True, "result": {
                "kind": kind, "files": sample_project(kind)}})
        if path.startswith(f"{BUILDER_API_PREFIX}artifact/"):
            return self._builder_artifact(path)
        return self._error(404, "not_found")

    def _builder_artifact(self, path: str):
        guard = self._builder_guard()
        if guard is not None:
            return guard
        prefix = f"{BUILDER_API_PREFIX}artifact/"
        rest = unquote(path[len(prefix):])
        sid, separator, name = rest.partition("/")
        if not separator or not sid or not name:
            return self._error(404, "not_found")
        try:
            file_path, media_type, download_name = self.server.builder.artifact(sid, name)
        except BuilderError as exc:
            return self._error_builder(exc)
        data = file_path.read_bytes()
        ascii_name = download_name.encode("ascii", "replace").decode("ascii").replace('"', "_")
        disposition = (
            f"attachment; filename=\"{ascii_name}\"; "
            f"filename*=UTF-8''{quote(download_name, safe='')}"
        )
        binary = media_type in ("application/octet-stream", "application/zip")
        return 200, media_type, data, {
            "binary": binary,
            "headers": {"Content-Disposition": disposition},
        }

    def _single_query_value(self, query_pairs: dict, key: str):
        """返回 (value, well_formed)。缺失 → (None, True)；重复/空值 → (None, False)。"""
        values = query_pairs.get(key)
        if values is None:
            return None, True
        if len(values) != 1 or values[0] == "":
            return None, False
        return values[0], True

    def _profile_error_page(self, status: int, profile_id: object):
        html = render_profile_error(self.lang, profile_id)
        return status, "text/html", html.encode("utf-8")

    def _dispatch(self):
        path, _, query = self.path.partition("?")
        self.lang = _browser_language(self.headers.get("Accept-Language", ""))
        query_pairs = parse_qs(query, keep_blank_values=True)
        languages = query_pairs.get("lang")
        if path == "/api/catalog":
            # catalog 的 lang 非法/重复/缺失均不 400：回退 Accept-Language（已在上面设置）。
            if languages and len(languages) == 1 and languages[0] in LANGUAGES:
                self.lang = languages[0]
        elif languages:
            if len(languages) != 1 or languages[0] not in LANGUAGES:
                return self._error(400, "invalid_request")
            self.lang = languages[0]
        if not self._valid_origin():
            return self._error(403, "forbidden")
        if self.command == "POST":
            if path == "/api/run":
                return self._run()
            if path.startswith(BUILDER_API_PREFIX):
                return self._builder_post(path)
        elif path in BUILDER_PAGE_PATHS:
            return self._builder_page()
        elif path.startswith(BUILDER_API_PREFIX):
            return self._builder_get_api(path, query_pairs)
        elif path == "/":
            profile_id, well_formed = self._single_query_value(query_pairs, "profile")
            if not well_formed:
                return self._profile_error_page(400, profile_id or "")
            profile_id = profile_id or GENERAL_ID
            try:
                get_profile(self.server.profiles, profile_id)
            except UnknownProfileError:
                # SSR 深链未知 profile：400 双语 HTML 错误页，不静默回退 general。
                return self._profile_error_page(400, profile_id)
            html = render_index(
                self.server.registry, self.lang, profile_id, self.server.profiles
            )
            return 200, "text/html", html.encode("utf-8")
        elif path == "/api/profiles":
            return _json(200, list_profiles(self.server.profiles))
        elif path == "/api/catalog":
            profile_id, well_formed = self._single_query_value(query_pairs, "profile")
            if not well_formed:
                return self._error(400, "invalid_profile")
            profile_id = profile_id or GENERAL_ID
            try:
                catalog = build_catalog(
                    self.server.registry,
                    profile_id,
                    self.lang,
                    self.server.profiles,
                )
            except UnknownProfileError:
                return self._error(400, "invalid_profile")
            return _json(200, catalog)
        elif path == "/api/tools":
            return _json(200, tool_metadata(self.server.registry, self.lang))
        elif path in STATIC_FILES:
            if path in BUILDER_STATIC_PATHS:
                guard = self._builder_guard()
                if guard is not None:
                    return guard
            filename, media_type = STATIC_FILES[path]
            asset = (STATIC_DIR / filename).resolve()
            if asset.parent == STATIC_DIR and asset.is_file():
                return 200, media_type, asset.read_bytes()
        return self._error(404, "not_found")

    def _handle(self):
        extra = {}
        try:
            dispatched = self._dispatch()
            status, media_type, body = dispatched[0], dispatched[1], dispatched[2]
            if len(dispatched) > 3:
                extra = dispatched[3] or {}
        except (Exception, SystemExit):
            status, media_type, body = self._error(500, "internal_error")
        try:
            self.send_response(status)
            # 二进制下载（exe/zip 等）不得追加 charset，否则部分浏览器会误判编码。
            charset_suffix = "" if extra.get("binary") else "; charset=utf-8"
            self.send_header("Content-Type", f"{media_type}{charset_suffix}")
            if media_type in ("text/html", "application/json"):
                self.send_header("Content-Language", self.lang)
            for header_name, header_value in (extra.get("headers") or {}).items():
                self.send_header(header_name, header_value)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            # CSP 四条指令为 ARCH 契约，逐字保持不变；
            # 未声明 object-src，回退到 default-src 'self'（当前无插件/对象资源）。
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionError, TimeoutError):
            return

    do_GET = do_POST = _handle
