# 计算机行业工具箱 / IT Toolbox

一个**完全离线、零第三方依赖、中英文双语、仅监听本机回环地址**的桌面/浏览器工具箱。
使用 Python 标准库实现，自带本地 Web 界面（原生 HTML/CSS/JavaScript，无任何 CDN 或前端框架），
也可以通过命令行/注册表方式调用全部工具。

> 兼容 Python **3.10+**；开发自测为 Windows + Python 3.13，已在 Linux x86_64（Ubuntu 22.04，Python 3.10/3.11/3.12）完成回归；macOS 提供 `start.sh` 但尚未做真机/CI 验证。
> 同机还内置**代码工坊 Builder Studio**（`/builder`）：在浏览器里管理多文件 C++/Python 项目，并在本机操作系统沙箱中编译、运行、下载产物；Windows 统一使用 MinGW-w64 gnu 工具链（不使用 MSVC），Linux 已用 g++/make 与 `unshare` 命名空间实测，macOS 仅有代码实现、尚未真机验证（见 [§5.4](#builder-studio)）。
> 全部 59 个工具均通过统一注册表调用，`core` 层不依赖 Web，工具函数不接触 HTTP 请求与当前语言；代码工坊是独立 Web 子系统，**不计入这 59 个工具**。

---

## 1. 特性 / Features

- **离线运行**：仅使用 Python 标准库，不联网、不安装 pip 包、不请求任何外部资源（字体、图标、脚本均随仓库分发）。
- **双语界面**：中文 / English 一键切换；工具名、参数标签、枚举选项、错误码消息全部双语，两份词典键集合与占位符由测试强制一致。
- **隐私安全**：默认只绑定 `127.0.0.1`；服务不落盘输入/结果、不写访问日志；文件哈希/比对仅在本机读取文件；`encoding.jwt` 只解码、**不验签**，`crypto.jwt` 仅支持 HMAC（HS256/384/512）验签并显式拒绝 `alg=none` 与非对称算法；正则工具通过独立子进程执行并带 1 秒超时与输出上限。
- **59 个工具 / 10 个分组**：编码、哈希校验、密码学（6 个：PBKDF2/口令强度/令牌/TOTP/JWT/XOR）、数值位运算、文本分析、数据格式、时间、网络、内置解释器、杂项。
- **代码工坊 Builder Studio（独立子系统，不计入 59 个工具）**：网页内多文件 C++/Python 项目（`.h/.cpp`、`.py` 与子目录），自动生成 Makefile、回传编译报错、运行并捕获输出、下载可执行文件与源码 zip；编译/运行在操作系统沙箱中进行（Windows AppContainer + Job、Linux `unshare`/rlimit、macOS `sandbox-exec` 尽力实现），默认仅回环可访问，弱隔离必须显式确认。详见 [§5 代码工坊](#builder-studio)。
- **5 个专业视角（投影层）**：经典全景、学生、前端开发、运维与 SRE、白帽安全；同一批工具按角色重新编组，支持 `/?profile=<id>` 分享深链、视角内搜索（含被隐藏工具的徽标结果）与快捷入口；视角只是展示层，不改变任何工具参数与 `/api/run` 行为。详见 [docs/PERSPECTIVES.md](docs/PERSPECTIVES.md)。
- **大整数无损显示**：前端使用手写的无损 JSON 解析器，`i64`、mini-Lisp 大整数等超出安全整数范围的数字不会被浏览器 `JSON.parse` 丢精度。
- **响应式单页界面**：宽屏左右分栏，窄屏使用原生 `dialog` 抽屉；支持搜索、主题切换、一键复制与下载结果 JSON。
- **跨平台（核心功能）**：纯 Python 标准库实现，Windows 10/11 与 Linux x86_64 已实测（Python 3.10–3.13）；macOS 提供 POSIX 版 `start.sh`，代码无平台专属依赖，待 CI/真机验证。Windows 双击 `启动工具箱.bat`，Linux/macOS 运行 `start.sh`；路径全部使用 `pathlib`，子进程一律列表参数（无 `shell=True`）。代码工坊的编译器后端是另一项独立能力：Windows（MinGW gnu）与 Linux（g++/unshare）已实测，macOS 仅完成代码与测试适配、未真机验证，不要与核心工具的三平台口径混为一谈（见 [§5.4](#builder-studio)）。

---

## 2. 快速开始 / Quick Start

### Windows

1. 安装 Python 3.10 或更高版本（安装时勾选 **Add python.exe to PATH**）：<https://www.python.org/downloads/>。
2. 双击项目根目录的 **`启动工具箱.bat`**。脚本会依次探测 `py -3` 启动器和 PATH 上的 `python`，**两个解释器探测都校验版本 ≥ 3.10**，命中后以 `%PYCMD% -B -m toolbox %*` 透传全部参数。
3. 浏览器会自动打开 `http://127.0.0.1:<端口>/`；关闭命令行窗口即停止服务。

也可以在 PowerShell / CMD 中手动执行：

```powershell
py -3 -B -m toolbox
# 或
python -B -m toolbox
```

### Linux / macOS

```sh
chmod +x start.sh
./start.sh
```

等价于：

```sh
python3 -B -m toolbox
```

### 固定端口、不自动打开浏览器（推荐用于调试/验收）

```powershell
py -3 -B -m toolbox --host 127.0.0.1 --port 8799 --no-browser
```

然后手动访问 <http://127.0.0.1:8799/>。

### 专业视角 / Perspectives

侧栏顶部的「专业视角」切换器可在 5 个视角间切换（选择会记在浏览器 `localStorage` 的 `toolbox.profile`，切换不刷新页面、保留当前工具表单与结果）：

| `profile` | 视角 | 特点 |
| --- | --- | --- |
| `general` | 经典全景（默认） | 注册表原始 10 组、59 个工具，旧体验不变 |
| `student` | 学生视角 | 按计算机课程组织，8 组全部展开、不隐藏 |
| `frontend` | 前端开发 | 文本/格式/编码/样式/认证主干，冷门实验收入折叠「进阶与实验」组，5 个玩具工具隐藏（仍可搜索） |
| `ops` | 运维与 SRE | 网络/日志/完整性/认证密钥主干，折叠进阶组，6 个工具隐藏 |
| `security` | 白帽安全 | 密码学（含新徽标）、编码混淆、网络侦察、取证时间线，折叠进阶组，取色器隐藏 |

也可以直接用 URL 深链打开（服务端渲染，无 JavaScript 也可用）：

```text
http://127.0.0.1:8799/?profile=student
http://127.0.0.1:8799/?profile=security&lang=en#crypto.jwt
```

视角数据与接口：

```sh
curl http://127.0.0.1:8799/api/profiles
curl "http://127.0.0.1:8799/api/catalog?profile=ops&lang=zh-CN"
```

`profile` 只是查询/视图参数：`POST /api/run` 的请求体仍只有 `tool` 与 `args`（顶层即使带 `profile` 也会被忽略；`args` 内出现 `profile` 会按未知参数拒绝），`GET /api/tools` 结构与内容不变。未知视角 ID 的页面返回 400 双语错误页（不静默回退）。完整 schema、各组工具清单与归并说明见 [`docs/PERSPECTIVES.md`](docs/PERSPECTIVES.md)。

---

## 3. 命令行参数 / CLI Options

| 参数 | 默认值 | 说明 |
| --- | --- | --- |
| `--host` | `127.0.0.1` | 监听地址。默认仅回环；改为 `0.0.0.0` 会对局域网开放，请自行评估风险。 |
| `--port` | `0` | 监听端口；`0` 表示由操作系统分配空闲端口，启动后会打印实际 URL。 |
| `--no-browser` | 关闭 | 不自动打开浏览器。 |
| `--no-native` | 关闭 | 禁用可选 Rust 原生加速 sidecar，全程使用 Python 标准库实现（详见 [§7](#7-可选原生加速rust-试点)）。 |

示例：

```sh
python3 -B -m toolbox --host 127.0.0.1 --port 8799 --no-browser
```

---

## 4. 工具清单（59 个，按 10 组）

### 编码转换 `encoding`（11）

| ID | 中文名 |
| --- | --- |
| `encoding.base64` | Base64 编解码 |
| `encoding.base64url` | Base64URL 编解码（无填充，RFC 4648 §5） |
| `encoding.jwt` | JWT 解码（**不验签**） |
| `encoding.base32` | Base32 编解码 |
| `encoding.hex` | 十六进制编解码 |
| `encoding.url` | URL 编解码 |
| `encoding.html` | HTML 实体 |
| `encoding.charset` | 字符集转换与乱码修复 |
| `encoding.unicode_escape` | Unicode 转义 |
| `encoding.morse` | 摩斯电码 |
| `encoding.rot13` | ROT13 字母转换 |

### 哈希与校验 `hash`（9）

| ID | 中文名 |
| --- | --- |
| `hash.md5` | MD5 摘要 |
| `hash.sha1` | SHA-1 摘要 |
| `hash.sha256` | SHA-256 摘要 |
| `hash.sha512` | SHA-512 摘要 |
| `hash.hmac` | HMAC 消息认证码 |
| `hash.crc32` | CRC32 校验和 |
| `hash.file` | 文件哈希（分块流式读取） |
| `hash.compare` | 两个文件比对（哈希 + 首个差异偏移） |
| `hash.uuid4` | 生成 UUID v4 |

### 密码学 `crypto`（6，Phase 2，仅标准库）

| ID | 中文名 |
| --- | --- |
| `crypto.pbkdf2` | PBKDF2 密码派生密钥（hash/verify，RFC 6070 KAT） |
| `crypto.password_strength` | 密码强度评估（熵、常见弱口令、规则与猜测时间估算，双语） |
| `crypto.token` | 安全令牌生成（hex/urlsafe/base64/PIN/API Key，CSPRNG） |
| `crypto.totp` | TOTP/HOTP 动态口令（RFC 6238/4226，otpauth URI、窗口校验；无状态不能防重放） |
| `crypto.jwt` | JWT 解码/签名/校验（仅 HS256/HS384/HS512，拒绝 alg=none 与 RS*/ES*，含 exp/nbf/iat 与 leeway） |
| `crypto.xor` | 重复密钥 XOR 编解码（**教学用、不安全**，hex/base64，非法 UTF-8 仅返回字节长度与非法位置，不回显恢复字节） |

### 数值与位运算 `numeric`（4）

| ID | 中文名 |
| --- | --- |
| `numeric.base` | 整数进制转换（2/8/10/16/36） |
| `numeric.bitwise` | 按位运算与移位 |
| `numeric.ieee754` | IEEE 754 浮点位模式 |
| `numeric.bytes` | 容量单位换算（bit/Kibit/…/PiB、B/KiB/…/PB，二进制与十进制） |

### 文本分析 `text`（7）

| ID | 中文名 |
| --- | --- |
| `text.stats` | 中英文字符、词和行统计 |
| `text.frequency` | 词频统计（汉字与英文单词） |
| `text.dedup` | 文本去重 |
| `text.sort` | 文本排序 |
| `text.case` | 大小写转换 |
| `text.diff` | 文本逐行对比（LCS） |
| `text.regex` | 正则表达式测试器（子进程隔离 + 超时） |

### 数据格式 `format`（3）

| ID | 中文名 |
| --- | --- |
| `format.json` | JSON 格式化、压缩与校验 |
| `format.xml` | XML 格式化 |
| `format.csv_json` | CSV 与 JSON 互转 |

### 时间工具 `time`（4）

| ID | 中文名 |
| --- | --- |
| `time.timestamp` | 时间戳与日期互转（秒/毫秒） |
| `time.date_diff` | 日期时间差计算（UTC 瞬时差，绝对/带符号分解） |
| `time.timezone` | 时区换算（UTC/local/固定偏移/IANA） |
| `time.cron` | Cron 表达式解析（未来 5 次触发时间） |

### 网络工具 `network`（5）

| ID | 中文名 |
| --- | --- |
| `network.cidr` | IP 与 CIDR 计算 |
| `network.url` | URL 解析（查询参数、端口、用户名脱敏） |
| `network.tcp` | TCP 端口探测（仅单端口） |
| `network.dns` | DNS 查询（本机解析器） |
| `network.http` | HTTP GET 状态与响应头（不读响应体） |

### 内置解释器 `interpreter`（4）

| ID | 中文名 |
| --- | --- |
| `interpreter.expression` | 表达式求值器（白名单递归下降） |
| `interpreter.brainfuck` | Brainfuck 解释器 |
| `interpreter.lisp` | mini-Lisp 解释器（递归/闭包/尾调用） |
| `interpreter.stack_vm` | 栈式虚拟机与汇编器（i64） |

### 杂项工具 `misc`（6）

| ID | 中文名 |
| --- | --- |
| `misc.color` | 颜色格式互转（HEX/RGB/HSL） |
| `misc.endian` | 字节序翻转 |
| `misc.codepage` | 字符集转换与乱码修复（UTF-8/GBK/GB18030/UTF-16/Latin-1） |
| `misc.randstr` | 安全随机字符串（`secrets`） |
| `misc.naming` | 命名风格互转（snake/camel/Pascal/kebab/…） |
| `misc.uuid` | UUID 解析与校验（URN/花括号/大写/ nil/max） |

---

<a id="builder-studio"></a>
## 5. 代码工坊 / Builder Studio

代码工坊是一个**独立的 Web 子系统**（路由前缀 `/builder` 与 `/api/builder/`，入口在首页顶栏），不是第 60 个 `ToolSpec`：它不走工具注册表、不参与 `/api/run` 与 59 工具计数，因此现有工具契约、视角投影与 `len(tools)==59` 测试完全不受影响。它解决的是“在网页里写多文件 C++/Python 并立即编译运行”的完整闭环。

### 5.1 能做什么

- **多文件项目**：C++ 支持 `.h/.hpp/.c/.cc/.cpp`（可建子目录），Python 支持 `.py`；单项目最多 200 个文件、单文件 256 KiB、总计 4 MiB；文件名与路径段做长度、穿越（`..`、绝对路径、盘符、保留设备名、危险后缀）校验。
- **C++ 构建**：自动生成与文件布局匹配的 GNU Makefile（`make` 可用时走 `mingw32-make`/`make`，否则直接调用 `g++` 编译并链接）；可切换 C++ 标准（c++11…c++23）、调试/优化、静态链接运行时、目标名与入口；编译错误（含完整 stderr）回传构建控制台，可一键复制。
- **Python 构建/运行**：先 `py_compile` 语法检查，再以隔离方式运行；可设入口、命令行参数、标准输入与 1–30 秒超时（默认 10 秒）。
- **产物下载**：运行成功后可下载平台可执行文件（Windows `.exe` / Linux ELF / macOS Mach-O）、全部源码 `sources.zip` 与生成的 `Makefile`；下载名经 ASCII 回退与 `filename*=UTF-8''` 编码，避免响应头注入。
- **示例与草稿**：内置 C++/Python 示例项目；编辑器草稿只保存在浏览器 `localStorage`（键 `toolbox.builder.draft.v1`），服务端不保存源码草稿，仅在会话 TTL 内保留构建工作区。
- **工具链自动探测**：按 `TOOLBOX_CXX`/`CXX`、`TOOLBOX_CC`/`CC`、`TOOLBOX_MAKE`/`MAKE` 环境变量 → `PATH` → 常见安装目录（如 `D:\mingw64\bin`、`C:\Program Files\mingw-w64\*\mingw64\bin`）的顺序探测 `g++/gcc`、`clang++`、`mingw32-make/make` 并执行 `--version` 取版本，结果显示在页面顶栏。**仓库不内置任何编译器或 Python 解释器**（体积、许可证与“二进制不入库”纪律）；缺少编译器时返回 `builder_no_compiler`（HTTP 503）并给出安装提示。

> **Windows 工具链口径：统一 MinGW-w64 gnu，不使用 MSVC。** 仅检测到 `cl.exe`（MSVC）时会把它判定为不可用（分类为 `msvc` 后清空路径），不做 MSVC parity、也不要求安装 Visual Studio Build Tools。这与“工具箱核心功能的三平台 claim”无关：该 claim 指 Python 标准库后端与 CI；代码工坊的编译器后端是另一项独立能力（验证状态见 [§5.4](#builder-studio)）。

### 5.2 安全模型（提交代码本质上是 RCE，沙箱是刚需）

在网页里编译并运行提交的源码，等价于在本机执行任意程序，因此工坊默认按“不可信代码”设计，采用纵深防御；**任何一层失败都不会静默放行**：

1. **仅回环暴露**：所有 `/builder` 页面、静态资源与 `/api/builder/*` 路由，在非回环监听（`--host 0.0.0.0` 等）时一律返回 `403 builder_disabled`，避免把本地代码执行能力暴露到局域网；`/api/builder/*` 还校验单一 `Host` 与 `Origin`（回环额外允许 `localhost`），并复用全站 CSP（`default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`）、`X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Cache-Control: no-store`。
2. **Windows：AppContainer + Job Object（强隔离，首选）**：子进程以零 capability 的 AppContainer 令牌启动（无网络能力、低完整性级别），加入 Job Object（`KILL_ON_JOB_CLOSE`、活动进程数上限 64、单进程内存上限 1 GiB，超限杀整个进程树）；工具链目录（MinGW、Python 安装目录）通过**专用、机器级、可清理的派生 SID** 授予只读+执行 ACE（`(OI)(CI)RX`，形如 `icacls <prefix> /grant *<SID>:(OI)(CI)RX`），工作区可写，其余位置按 AppContainer 默认 DAC 拒绝。授权是持久的机器级变更，产品会检测/复用并提供清理命令（`icacls <prefix> /remove:g *<SID> /T /C`），**SID 由机器信息派生、不在代码中硬编码**；首次递归授权可能较慢，`ensure_prefix` 先做根 ACE + 沙箱内 `--version` canary 探测，失败再递归授权（超时 1800 秒），仍失败返回 `builder_toolchain_access`（503，错误参数带 `prefix`）。
3. **Windows 降级：Job-only + 显式风险确认**：当 AppContainer 不可用（系统策略等）时，退化为仅 Job Object 资源限额（进程数/内存/杀树），此时**文件系统与网络不做强制隔离**；页面顶部出现黄色弱隔离横幅，必须勾选“我了解风险并允许在弱隔离下运行”（请求带 `allow_weak=true`）才会构建/运行，未确认返回 `403 builder_sandbox_confirmation_required`。
4. **Linux：`unshare` 命名空间（强网络隔离）+ rlimit/进程组兜底**：优先用 `unshare --user --map-root-user --mount --net --pid --fork` 包裹构建命令：新网络命名空间只有默认 down 的 `lo`，**所有外联被阻断**（已实测 `getent hosts github.com` 失败）；挂载命名空间内尝试把宿主根文件系统 `remount,ro`、仅把工作区绑定挂载为可写。非特权用户命名空间里根分区超级块归初始用户命名空间所有，`remount,ro /` 通常会失败，因此产品如实把状态标记为 `kind="unshare", enforced=False, network_blocked=True, filesystem_isolated=False`（文件系统仍受 DAC 范围约束，映射 uid 下只能写其有权限的路径），并要求 `allow_weak` 显式确认。`unshare` 不可用时退化为 `rlimit`（CPU 秒、地址空间内存、`RLIMIT_NOFILE`）+ 新进程组，超时 `killpg` 杀整组；限额只是纵深防御，preexec 内异常全部吞掉，绝不因限额设置失败而阻断启动。
5. **macOS：`sandbox-exec` 尽力实现**：生成 `sandbox-exec` profile（拒绝网络、可写路径限制到工作区、只读工具链），失败时退化为 `rlimit`；**该后端目前只有代码实现、未在真机验证**，因此 macOS 上的状态与弱隔离确认口径与 Linux 一致。
6. **环境变量白名单（密钥不继承）**：子进程环境由 `sanitized_environ()` 从白名单重建（仅 `PATH/PATHEXT/COMSPEC/SystemRoot/SystemDrive/windir/OS/TEMP/TMP/TMPDIR/USERPROFILE/APPDATA/LOCALAPPDATA/PROGRAMDATA/PROGRAMFILES*/PROCESSOR_*` 等运行所必需项）；`*_KEY/*_TOKEN/*_SECRET/*_PASSWORD`、`HTTP(S)_PROXY/ALL_PROXY`、`PYTHONPATH`、`PYTHONPYCACHEPREFIX`、`PIP_CACHE_DIR`、`CARGO_HOME` 等一律不继承。Python 运行时另加 `PYTHONIOENCODING=utf-8`、`PYTHONUTF8=1`、`PYTHONNOUSERSITE=1`、`PYTHONDONTWRITEBYTECODE=1`。
7. **输入与资源上限**：JSON 请求体上限 8 MiB（独立于 `/api/run` 的 1 MiB，超出先排空再回 413）；文件数/大小/总量校验；会话目录位于系统临时目录下、TTL 24 小时、最多 24 个会话，创建时清理最旧目录；构建超时 180 秒、运行超时 1–30 秒；stdout/stderr 合并输出上限 256 KiB，超长截断；所有子进程使用列表参数（无 `shell=True`），超时/关闭时杀整个进程树，退出时清理。
8. **审计与可清理**：产品不写访问日志、不保存源码草稿；临时工作区随 TTL 清理；Windows 专用 AppContainer profile（`ToolboxBuilderSandbox`）与工具链 ACE 可按上面的 `icacls` 与 `DeleteAppContainerProfile` 方式移除。

> 即便如此，沙箱也不是“绝对安全”的保证：AppContainer/命名空间的隔离强度依赖操作系统补丁与配置，资源限额不能阻止所有拒绝服务，弱隔离模式下更不能运行不可信代码。请勿在非本机或不可信网络环境开放该服务，也不要运行来源不明的项目。

### 5.3 HTTP 接口（摘要）

| 方法与路径 | 说明 |
| --- | --- |
| `GET /builder`、`GET /builder/` | 工坊页面（非回环 403；`builder` 未装配时 404） |
| `GET /api/builder/toolchain` | 工具链探测结果与沙箱状态（`kind/enforced/network_blocked/filesystem_isolated/detail/prefixes_granted`） |
| `GET /api/builder/strings` | 工坊双语词条（`builder.*` 与 `error.builder_*`） |
| `GET /api/builder/sample?kind=cpp\|python` | 内置示例项目 |
| `POST /api/builder/build` | 校验文件 →（弱隔离确认）→ 构建，返回产物名/日志/目标 |
| `POST /api/builder/run` | 运行已构建产物，返回 `returncode/stdout/stderr/timed_out/killed/truncated` |
| `GET /api/builder/artifact/<sid>/<name>` | 下载可执行文件 / `sources.zip` / `Makefile`（路径穿越与 token 校验） |

错误体与全站一致：`{"ok":false,"error":{"code","message","params"}}`；工坊共 10 个错误码（`builder_invalid_request`、`builder_invalid_files`、`builder_invalid_options`、`builder_no_compiler`、`builder_no_sources`、`builder_session_not_found`、`builder_artifact_not_found`、`builder_sandbox_confirmation_required`、`builder_disabled`、`builder_toolchain_access`），中英词典键集合由测试强制一致。

### 5.4 验证状态与平台口径

- **Windows 10/11 + Python 3.13 + MinGW-w64 gnu（GCC 16.1.0 / GNU Make 4.4.1）**：真机构建/运行 C++ 与 Python 项目，AppContainer+Job 与 ACE 授权路径已验证；全量 Python 测试 **597 项通过**（2026-12-29 浏览器 E2E 打磨后，新增 1 个 Python 多文件语法检查用例），`node --test tests/js` **47/47**。
- **Linux x86_64（Ubuntu 22.04，Python 3.10.12 / 3.11.13 / 3.12.11，g++ 11.4、GNU Make 4.3）**：未构建 Rust sidecar 时三版本全量 discover 均 **572 项通过、3 项 skip**（3 个真实 parity 类类级 skip、24 个方法不计入，自动回退 Python，与工坊无关）；用 rustc 1.101.0 构建 Linux host sidecar 后，三版本均 **596 项全部通过、0 skip**，与 Windows 完全对齐（打磨前口径，见句末注）。工坊 57 项测试（32 项目/存储单测 + 14 真实工具链集成〔含 E2E 后新增的多文件全量 `py_compile` 检查〕 + 11 HTTP 端到端；打磨前 vm 三版本为 56 项全过，2026-12-29 下午同步 `062fc8d` 后为 57 项全过）；`unshare` 网络隔离与 `-static-libgcc -static-libstdc++` 静态链接编译手工实测通过。**【2026-12-29 下午 vm 对账】** E2E 打磨后 Windows 全量为 **597**（+1 用例）；`git archive 062fc8d` 同步 vm 并复用 Linux sidecar 后，Python 3.10.12/3.11.13/3.12.11 均 **597 项通过、0 skip**，Node **47/47**，与 Windows 对齐；本句上方 572/596 为打磨前 vm 历史口径。
- **macOS**：`sandbox-exec` 后端与 darwin 链接参数（Apple clang/ld64 不支持 GNU 的 `-static-libgcc/-static-libstdc++`，主程序也不支持 `-static`，故不注入这些标志）仅完成代码与测试适配，**尚无真机验证**；对外不得宣称“代码工坊已三平台实测”。
- 工坊前端（`builder.html/js/css`）的 DOM 纯函数由 Node 测试覆盖、接口由 HTTP 端到端测试覆盖；**真实浏览器端到端走查已于 2026-12-29 完成**（C++/Python 构建运行、真实按钮下载落盘、主题/中英切换、草稿跨整页导航恢复、清空与伪造 Host 403 负向，控制台无 error/warn；详见 HANDOFF 顶部与 EVENING_REPORT §12.6），macOS 真机验证仍待执行。

---

## 6. 测试 / Tests

在项目根目录执行：

```powershell
# Windows（py 启动器，Python 3.13）
py -3 -B -m unittest discover -s tests -t . -q

# PATH 上的 python（Python 3.13）
python -B -m unittest discover -s tests -t . -q
```

JavaScript 无损 JSON 解析器的 `node:test` 用例（可选，需要 Node.js 18+，开发环境为 v22）：

```sh
node --test tests/js
```

`tests/test_js_assets.py` 会在检测到 `node` 时自动调用上述命令；未安装 Node 时跳过该子测试。

代码工坊另有 57 个 Python 用例（`tests/test_builder_project.py` 32 项、`tests/test_builder_integration.py` 14 项、`tests/test_http_builder.py` 11 项）与 9 个前端纯函数用例（`tests/js/builder_state.test.mjs`，已登记进 `tests/js/index.js` 的显式列表）；集成用例在检测到真实 g++/Python 时实际编译运行，否则按 `skipUnless` 跳过。E2E 打磨后（2026-12-29 12:35）Windows 全量 **597** 项、Node 用例 **47/47**；打磨前 Linux 三个 Python 版本在未构建 Rust sidecar 时各 **572** 项（3 个 native parity 类 skip、24 个方法不计入），构建 host sidecar 后各 **596** 项全过、0 skip（2026-12-29 下午已同步 `062fc8d` 复跑：三版本均 **597** 项全过、0 skip，Node 47/47）。测试计数会随用例增加而变化，以实际运行为准。

仓库附带 GitHub Actions 工作流 `.github/workflows/ci.yml`：在 ubuntu-latest、windows-latest、macos-latest 上分别以 Python 3.10 与 3.13 运行完整 unittest，并在 Node 22 下运行 `node --test tests/js`；Linux/macOS 额外用宿主 Rust 工具链构建 sidecar 并执行真实二进制 parity，Windows 作业不构建 MSVC（无二进制时真实 parity 类自动 skip，与 Linux 回退回归同构）。
所有 Python 测试均通过注册表路径调用工具；文件类测试在**系统临时目录**（`tempfile.mkdtemp(prefix="toolbox-compare-")`）下创建含中文与空格的子目录，结束后自动清理，不在项目根留下临时文件。

---

## 7. 可选原生加速（Rust 试点）

工具箱内置一个**可选**的 Rust 单二进制加速 sidecar（`toolbox-native`，零第三方 crate），目前加速四个热点：文本逐行对比 `text.diff`、栈式虚拟机 `interpreter.stack_vm`、字符/词统计 `text.stats` 与词频 `text.frequency`；**Python 标准库实现始终是权威实现与静默回退**，不构建、不启用或 sidecar 异常时功能与结果完全不变，工具总数（59）、`/api/tools` 契约与安全头也不变。

- **未构建时零影响**：仓库不提交二进制（`toolbox/native/target/`、`bin/` 已忽略）。直接运行即可，服务端 stderr 仅打印一行 `sidecar binary not found; Python standard-library fallback active.`。
- **自行构建（Windows gnu 与 Linux x86_64 已验证；macOS 由 CI 覆盖）**：Windows 需用户级 rustup 安装 gnu 工具链与 MinGW-w64 gcc（本机为 `D:\mingw64\bin`），然后：

  ```powershell
  rustup toolchain install stable-x86_64-pc-windows-gnu --profile minimal
  Set-Location toolbox\native
  cargo +stable-x86_64-pc-windows-gnu build --release --target x86_64-pc-windows-gnu
  ```

  构建产物位于 `toolbox/native/target/x86_64-pc-windows-gnu/release/toolbox-native.exe`，桥接会自动发现；也可用 `TOOLBOX_NATIVE_BIN=<路径>` 显式指定，或把二进制放到 `toolbox/native/bin/<target-triple>/`。
- **禁用**：启动参数加 `--no-native`，或设置环境变量 `TOOLBOX_NO_NATIVE=1`（`1/true/yes/on`）。
- **其它环境变量**：`TOOLBOX_NATIVE_TIMEOUT`（单次请求超时秒数，1–60，默认 5）、`TOOLBOX_NATIVE_RESTART=1`（熔断后允许重新拉起）。
- **回退保证**：进程崩溃、超时、非法响应、未知错误码、被禁用等任何情况都自动回退 Python 实现，不向用户暴露内部错误；超时会终止并回收子进程，退出时统一清理，无孤儿进程。
- 本机基准实测（复现脚本与原始 JSON/MD 见 **[`docs/RUST_PLAN.md`](docs/RUST_PLAN.md)** 与 `benchmarks/results/`；不同机器/输入分布结果不同，请勿外推为承诺值）：
  - `text.diff` / `interpreter.stack_vm`：大输入下约 3–48 倍提速；小输入或「同一行重复、仅微小增量」等 Python 廉价快路径保持 Python 直算（diff 双门：总字符 ≥ 16 KiB 且裁剪后中段 LCS 规模 ≥ 20,000 cells；VM：`step_limit ≥ 100000` 或程序 ≥ 16 KiB）。
  - `text.stats` / `text.frequency`：按原始文本 Unicode 码点 ≥ 16,384 门控（非 UTF-8 字节、非分词后长度）；全语料端到端中位加速 stats 约 5.3–13.7 倍、frequency 约 1.9–6.0 倍（中文长文最佳约 13.7 倍）。负向场景如实保留：15 万键宽词表（约 2 MB JSON 响应）frequency 仅约 0.69–0.80 倍，瓶颈在序列化/传输/解析，后续按 distinct-key 数与响应字节补 cardinality 门控。
  - 四个热点均有 Python/Rust 完整 dict 对拍（parity）测试锁定逐字段一致。
- Linux/macOS 不提供预编译二进制，默认走 Python（功能完整，仅无加速）；可直接用宿主工具链 `cargo build --release`（Linux gcc / macOS clang，host target；Linux x86_64 已在 Ubuntu 22.04 用 rustc 1.101.0 复核构建与 parity），详见 `docs/RUST_PLAN.md` §7.4。仓库附带 GitHub Actions 工作流（`.github/workflows/ci.yml`）：ubuntu/macos 上构建 sidecar 并运行真实二进制 parity，windows 作业不构建 MSVC（统一 gnu 路线，本机验证；无二进制时真实 parity 类自动 skip）。

---

## 8. 目录结构 / Structure

```text
计算机行业工具箱/
├── 启动工具箱.bat          # Windows 一键启动（CRLF，纯 ASCII 提示）
├── start.sh                # Linux/macOS 启动脚本（LF）
├── README.md               # 本文件
├── ARCH.md                 # 架构契约（最高优先级，改动前必读）
├── HANDOFF.md              # 内部交接记录（不随公开快照发布）
├── toolbox/
│   ├── __main__.py         # 命令行参数、组装注册表、启动服务
│   ├── i18n.py             # 双语词典查找
│   ├── core/               # 模型、参数绑定/错误构造、注册表（不依赖 Web）
│   ├── locales/            # zh-CN.json 与 en.json（键集合必须一致，含 builder.*）
│   ├── tools/              # 每个工具一个模块，仅在 tools/__init__.py 登记
│   │   ├── encoding/ hash/ crypto/ numeric/ text/ formats/
│   │   ├── time/ network/ interpreter/ misc/
│   ├── perspectives/      # 专业视角投影层（general 代码生成 + 4 个 profiles/*.json）
│   ├── builder/           # 代码工坊：compiler 探测 / project 校验与 Makefile /
│   │                       #   store 会话 / sandbox 隔离 / runner 构建运行 / service 编排
│   └── web/
│       ├── server.py       # 回环 HTTP 服务、路由、静态资源白名单、/builder 守卫
│       ├── views.py        # 双语元数据、表单、视角与工坊页 SSR 渲染
│       ├── templates/index.html、builder.html
│       └── static/         # app.css、app.js、jsonloss.js、builder.css、builder.js、favicon.svg
└── tests/                  # unittest 套件（含 test_builder_*.py）与 tests/js 的 node:test 用例
```

---

## 9. 隐私与安全说明 / Privacy & Security

- **仅本机回环**：默认监听 `127.0.0.1`，不对外暴露；服务无身份认证，如需 `--host 0.0.0.0` 请确保处于可信网络。
- **不记录日志、不保存输入**：服务端不写访问日志，也不把请求体、结果或文件内容落盘；页面切换/刷新即清空当前输入与结果。密码类字段（`secret` 类型，共 7 个：HMAC 密钥、PBKDF2 口令、强度评估密码、TOTP 密钥、TOTP 验证码、JWT 密钥、XOR 密钥）使用密码框与显隐切换，**仅在响应信封 `ok:true`（含 HTTP 200 的 `valid/match=false` 业务结果）后清空；`ok:false` 错误信封或网络错误时保留以便修正**；任何响应、错误详情、URL、`localStorage`/`sessionStorage` 与日志都不回显其明文（`crypto.totp` 生成模式按 RFC 惯例返回新生成的 Base32 密钥，是唯一例外）。
- **文件操作仅限本机读取**：`hash.file` 与 `hash.compare` 以 256 KiB 分块只读打开用户指定的普通文件，不修改、不上传。
- **两个 JWT 工具的信任边界不同**：`encoding.jwt` 不接受密钥参数、不做任何签名校验，结果仅用于查看 payload，**不能用于判断令牌是否可信**；`crypto.jwt` 支持 HS256/HS384/HS512 签名与验签，显式拒绝 `alg=none` 及 RS*/ES*/PS* 等非 HMAC 算法，并校验 `exp/nbf/iat` 与时钟容差（`leeway`），但它仍是本机无状态工具，密钥安全由调用方负责。
- **URL 密码脱敏**：`network.url` 只返回 `password_present` 布尔值，永不回显密码明文。
- **密码学工具仅本地标准库**：`crypto.pbkdf2`/`crypto.password_strength`/`crypto.token`/`crypto.totp`/`crypto.jwt`/`crypto.xor` 全部使用 Python 标准库（`hashlib`/`hmac`/`secrets`/`base64`/`struct` 等），离线运行、不联网；PBKDF2 错密码、TOTP 口令不匹配、JWT 签名/声明失败均为 HTTP 200 的正常结果（`match/valid=false` 或 `reason`）而非错误信封；令牌、口令与密钥不会出现在响应或错误详情中（TOTP 生成密钥除外）。TOTP/HOTP 无状态、**不能防重放**，需调用方自行记录已用时间步；`crypto.xor` 仅为教学/混淆工具，**不是加密**。标准库不提供 AES/RSA，现代密码学算法的路线见 [`docs/CRYPTO.md`](docs/CRYPTO.md)。
- **正则子进程隔离**：`text.regex` 在独立 Python 子进程中执行，1 秒超时后终止回收，结果大小受限；不使用 `shell=True`。
- **代码工坊的代码执行风险（RCE）与沙箱**：`/builder` 允许在本机编译/运行提交的源码，本质上等同于执行任意程序，因此默认仅回环可访问（非回环整体 `403 builder_disabled`），并按平台使用 AppContainer+Job（Windows，首选）、`unshare` 命名空间+rlimit（Linux）、`sandbox-exec`（macOS 尽力实现）做隔离；子进程环境走白名单、密钥与代理变量不继承，弱隔离状态必须在页面显式勾选确认，另有 8 MiB 请求体、文件/路径校验、会话 TTL、超时杀进程树、输出截断与统一安全头。完整模型、降级路径与 ACE 清理命令见 [§5 代码工坊](#builder-studio)。
- **安全响应头**：固定 `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`（完整四条指令；未声明 `object-src`，回退 `default-src 'self'`，当前无插件/对象资源），并发送 `X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`、`Cache-Control: no-store`；`Server` 头固定为 `Toolbox`，不暴露 Python 版本指纹；同时校验 `Host`/`Origin`。
- **无外网依赖**：没有 CDN、遥测、自动更新或第三方包。

---

## 10. 常见问题 / FAQ

**Q：Windows 上 IANA 时区（如 `Asia/Shanghai`、`America/New_York`）报 `invalid_timezone`？**
A：Windows 官方 Python 3.13 通常自带 `tzdata`；精简环境若缺少系统时区数据，可执行 `py -3 -m pip install tzdata`（仅时区数据，不影响离线主流程）。不安装时仍可使用 `UTC`、`local` 和 `+08:00` 这类固定偏移。

**Q：切换语言后页面为什么会刷新？**
A：语言偏好保存在 `localStorage` 的 `toolbox.lang`，切换会整页重载以保证服务端渲染的表单与错误消息一致；当前工具 ID 会保留在 URL 片段中。

**Q：大整数（如 i64 最大值）还会显示成科学计数法或丢精度吗？**
A：不会。前端通过 `jsonloss.js` 手写解析器把超安全整数范围的整数保留为 `BigInt`，展示与复制、下载均为原始十进制文本；HTTP 响应信封与协议未改动。

**Q：下载的结果文件是什么格式？**
A：点击“下载结果”会把当前结果区的 JSON 文本以 `application/json;charset=utf-8` 生成 Blob，保存为 `toolbox-<工具ID>.json`，全程不经过网络。

**Q：端口被占用怎么办？**
A：用 `--port` 指定其他端口，或使用默认 `0` 让系统分配；启动后命令行会打印实际地址。

**Q：如何新增一个工具？**
A：阅读 [`ARCH.md`](ARCH.md)：在对应分组目录新增一个导出 `SPEC` 的模块，在 `toolbox/tools/__init__.py` 的 `BUILTIN_TOOLS` 显式登记，并在两份词典补齐名称、参数标签、错误码与枚举 `choice.*` 键，再补注册表级 unittest。新工具默认放入既有分组；**新增顶级分组需经评审并同步 `group.*` 双语文案、ARCH/README 计数与分组顺序测试**（Phase 2 新增的 `crypto` 密码学组是首个先例）。禁止让 `core` 导入 `web`。

**Q：代码工坊会不会把我的代码或密钥上传？**
A：不会联网、不上传。源码只在本机系统临时目录的会话工作区中编译，会话 TTL 24 小时后清理；浏览器草稿只存 `localStorage`。但“编译并运行你的代码”本身等价于在本机执行该程序，沙箱的作用是限制其破坏面（网络、文件、进程、内存、环境变量），弱隔离模式下尤其需要你显式确认；不要运行来源不明的项目。

**Q：为什么不直接内置 Python / MinGW 编译器？**
A：MinGW 与 Python 体积较大（数百 MB 量级），且涉及许可证与“二进制不入库”的仓库纪律，因此当前只做本机工具链自动探测（可用 `TOOLBOX_CXX`/`TOOLBOX_CC`/`TOOLBOX_MAKE` 等环境变量指定）。未来若要做到“开箱即用”，计划通过 GitHub Release 分发便携工具链资产（strip、SHA256 校验、病毒扫描），而不是放进 git。

**Q：Windows 为什么不支持 MSVC？是否影响跨平台说法？**
A：已拍板 Windows 统一 MinGW-w64 gnu（本机为 GCC 16.1.0 + GNU Make 4.4.1），不安装 Visual Studio Build Tools、不做 MSVC parity；检测到 `cl.exe` 会判为不可用并提示 gnu 工具链。这**不影响**“工具箱核心功能三平台”的 claim——那指 Python 标准库后端与 CI（Windows/Linux/macOS）；代码工坊的编译器后端是独立新能力，目前仅 Windows 真机与 Linux 实测通过，macOS 只有代码实现，不能宣称已三平台实测。

---

## 11. 架构与扩展 / Architecture

架构契约、参数绑定、错误码、双语规则、Web 协议与测试约定详见 **[`ARCH.md`](ARCH.md)**；
交接记录（含已知限制与待办）维护在内部 `HANDOFF.md`（仅本地维护、不随公开快照发布；公开仓库以本 README 与 `ARCH.md` 为准）。

简要分层：

```text
Web 层 (toolbox/web)  ──只经 registry──▶  注册表 (core/registry.py)
   │  ▲                                      │ 绑定/校验/双语错误 (core/protocol.py)
   │  └── perspectives 投影层（只依赖 core+i18n，不参与执行）
   │                                         ▼
   └──────────────────────────────────▶  工具实现 (toolbox/tools/*，一个工具一个 ToolSpec)
```

工具的 `run()` 只返回 `{"ok": true, "data": ...}` 或抛出 `ToolError(code, field)`，
不接触 HTTP、请求对象或当前语言；所有用户可见文本都必须在 `zh-CN.json` 与 `en.json` 中成对维护。

代码工坊（`toolbox/builder/` 加 `/builder` Web 路由）是**独立子系统**：它不实现 `ToolSpec`、不注册进 `BUILTIN_TOOLS`、不经过 `/api/run` 与 `core/registry.py`，因此 59 工具计数、视角投影与既有工具契约保持不变。其分层（`compiler` 工具链探测 → `project` 校验与 Makefile → `store` 会话存储 → `sandbox` 隔离后端 → `runner` 构建运行 → `service` 编排 → `web` 路由）、10 个错误码、沙箱后端选择与降级、Windows ACE 授权/清理、环境白名单与 skip 约定，见 [`ARCH.md`](ARCH.md) 的“代码工坊 Builder Studio”一章。
