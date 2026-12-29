"""代码工坊（Builder Studio）子系统。

与注册表驱动的无状态工具不同，本包提供“多文件项目 → 构建 → 运行 → 产物下载”
的有状态本地工作区能力：

- ``compiler``：g++/clang++/make 工具链探测（仅标准库，缺失不报错）；
- ``project``：文件路径校验、规模上限、Makefile 生成、源码 ZIP 打包；
- ``sandbox``：Windows AppContainer+Job Object、Linux unshare、macOS
  sandbox-exec 与资源限额降级后端；
- ``runner``：shell-free 子进程构建/运行（argv 传参、超时、进程树回收）；
- ``store``：临时会话目录、不可猜测的产物 token、TTL 清理与安全读取；
- ``service``：面向 Web 层的门面与错误码。

本包不导入 ``toolbox.web``，也不依赖 ``toolbox.core``，可被 Web 层与测试直接使用。
安全定位：工具箱默认仅绑定回环地址；构建/运行默认进入沙箱（Windows 为
AppContainer 强隔离，强隔离不可用时降级为 Job 资源限额并要求页面显式确认）。
非回环监听时 Web 层会禁用全部 builder 路由。
"""

from .compiler import Toolchain, detect_toolchain, reset_cache
from .sandbox import Sandbox, SandboxStatus
from .service import BuilderError, BuilderService

__all__ = [
    "BuilderError",
    "BuilderService",
    "Sandbox",
    "SandboxStatus",
    "Toolchain",
    "detect_toolchain",
    "reset_cache",
]
