import argparse
import sys
import webbrowser
from threading import Thread

from .builder import BuilderService
from .tools import _native, build_registry
from .web.server import ToolboxServer


def _configure_utf8_output() -> None:
    # cp1252 等非 UTF-8 控制台或输出重定向下，打印中文可能抛 UnicodeEncodeError；
    # 统一把标准流放宽为 UTF-8 + replace。StringIO 等无 reconfigure 的流直接跳过。
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass


def main():
    _configure_utf8_output()
    parser = argparse.ArgumentParser(description="计算机行业工具箱 / IT Toolbox")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址 / Bind address (127.0.0.1)")
    parser.add_argument("--port", type=int, default=0, help="端口 / Port (0: 自动 / automatic)")
    parser.add_argument("--no-browser", action="store_true", help="不打开浏览器 / Skip browser")
    parser.add_argument(
        "--no-native",
        action="store_true",
        help="禁用可选 Rust 原生加速 sidecar，全程使用 Python 标准库实现 / Disable optional native sidecar",
    )
    options = parser.parse_args()
    # 原生加速为内部可选层：状态仅打印到服务端 stderr，不进入 /api/tools 或响应信封。
    # --no-native 时 disable() 已打印状态，不再重复 startup_status；
    # 环境变量 TOOLBOX_NO_NATIVE=1 仍由 startup_status 统一报告。
    if options.no_native:
        _native.disable("cli --no-native")
    else:
        _native.startup_status()
    registry = build_registry()
    # 代码工坊服务：工具链探测在构造时完成（仅版本探测，不创建沙箱）；
    # 沙箱 profile/ACL 在首次状态查询或构建时惰性准备。
    builder = BuilderService()
    try:
        server = ToolboxServer(registry, options.host, options.port, builder=builder)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    with server:
        print(server.url, flush=True)
        try:
            if not options.no_browser:
                Thread(target=webbrowser.open, args=(server.browser_url,), daemon=True).start()
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
