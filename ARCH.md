# 计算机行业工具箱：架构方案

**状态：已接入 59 个工具。** 编码转换组 11 个，哈希与校验组 9 个，密码学组 6 个（Phase 2：PBKDF2/口令强度/令牌 + TOTP/JWT/XOR，仅标准库），数值与位运算组 4 个，文本分析组 7 个，数据格式组 3 个，时间工具组 4 个，网络工具组 5 个，内置解释器 4 个，杂项工具组 6 个，均通过统一注册表调用，支持中英文。已实现本地 HTTP 服务和双语单页界面。**Phase 2 事项 2 起新增专业视角投影层 `toolbox/perspectives/`：在同一注册表上提供 general/student/frontend/ops/security 五个视角（见 §5「专业视角投影层」与 [`docs/PERSPECTIVES.md`](docs/PERSPECTIVES.md)），`profile` 仅是查询/视图概念，不进入 `/api/run` 的 `args`。**

**2026-12-29 新增代码工坊 Builder Studio（`toolbox/builder/` + `/builder`，详见 §6）：** 它是有状态的多文件 C++/Python“项目→构建→运行→下载”子系统，**不实现 `ToolSpec`、不注册进 `BUILTIN_TOOLS`、不经过 `/api/run` 与 `core/registry.py`**，因此工具总数仍为 **59**、分组仍为 **10**，`/api/tools`、`/api/catalog` 与视角投影契约不变（`test_web.py` 的 `/api/tools` 59 项断言不受影响）；`toolbox/builder/` 不导入 `toolbox.web`、也不依赖 `toolbox.core`。它与可选 Rust native sidecar 无关：工坊调用的是外部 g++/python 进程，不走 `_native.py` 桥。

三条约束从第一个工具开始生效：**一个工具一个 `ToolSpec`，所有调用只走注册表；所有展示文本同时提供中文和英文；`core` 不导入任何 Web/UI 模块，UI 只通过注册表访问工具。**

## 1. 工作区勘察

| 项目 | 初始状态（2026-12-25） |
| --- | --- |
| 工作区 | `/tmp/work`，非 Git 仓库；仅有 `.drive-logs/001.log` 和空目录 `screenshots/`，均不作为项目输入或发布内容 |
| 系统 | Linux x86_64；尚未在 Windows 上验证 |
| Python | `python3`、`python` 均为 3.10.12；禁用第三方包加载后，`http.server`、`http.client`、`unittest`、`json`、`dataclasses`、`pathlib` 均可导入 |
| 相关命令 | 可用：`bash`、`git`、`rg`、`make`、`curl`、`pip`、`pip3`；运行和测试工具箱不依赖它们 |
| 未在 PATH 找到 | `py`、`pwsh`、`powershell`、`firefox`、`chromium`、`google-chrome`、`xdg-open` |

## 2. 运行边界（目标）

建议以 **Python 3.10** 为最低兼容目标，Windows 和 Linux 共用一份源码。用户只需预装 Python 3 和本地浏览器。解压后从项目根目录启动，无需安装包、构建前端或首次联网初始化。

- 用 `http.server.ThreadingHTTPServer` 和 `BaseHTTPRequestHandler` 提供本地网页。只绑定 `--host` 指定的地址（默认 `127.0.0.1`），`--port` 默认 `0` 由系统分配。启动后打印实际监听地址并用 `webbrowser` 打开，`--no-browser` 禁用自动打开，`Ctrl+C` 关闭并释放端口。服务没有身份认证，建议保持回环监听。
- Python 在服务端渲染 HTML，浏览器使用原生 JavaScript 切换工具和提交 JSON。模板、CSS、JS 和中英文词典随源码分发，使用系统字体，不访问 CDN、遥测或更新服务。
- 通过 `pathlib` 相对包文件定位资源，不拼接平台路径分隔符。文本资源和 HTTP 页面显式使用 UTF-8；不依赖系统默认编码、地区设置或外部命令。入口 `toolbox/__main__.py` 启动时对 `sys.stdout`/`sys.stderr` 调用 `reconfigure(encoding="utf-8", errors="replace")`（`hasattr` 守卫 + `try/except`，`StringIO` 等无此方法或重配置失败时忽略），保证 `PYTHONIOENCODING=cp1252` 等非 UTF-8 控制台/重定向下输出中文不抛 `UnicodeEncodeError`；`tests/test_web.py` 以子进程锁定。

## 3. 当前目录与职责

```text
ARCH.md
HANDOFF.md                 内部交接记录（不随公开快照发布）
README.md
启动工具箱.bat            Windows 一键启动（CRLF、纯 ASCII 提示，探测 py/python）
start.sh                  Linux/macOS 启动脚本（LF，探测 python3/python）
toolbox/
  __init__.py
  __main__.py             命令行参数、组装注册表、启动服务和浏览器
  i18n.py                 与界面无关的语言选择和消息查找
  locales/
    zh-CN.json            中文公共消息
    en.json               英文公共消息
  core/
    __init__.py
    model.py              ToolSpec、ParamSpec、ToolResult 和 ToolError
    protocol.py           参数校验与转换、双语错误构造、返回结构校验
    registry.py           注册校验、元数据查询和唯一执行入口
  tools/
    __init__.py           唯一内置清单 BUILTIN_TOOLS 和 build_registry()
    _native.py            可选 Rust sidecar 桥接（仅标准库：发现/单例长连接/超时熔断/回收；core 不得导入）
    encoding/             十一个编码工具模块、共享 base64url 编解码 _base64url.py
    hashing/              文本摘要、HMAC、CRC32、流式文件哈希、双文件比对和 UUID v4
    crypto/               Phase 2 密码学组（6 个，仅标准库）：PBKDF2 派生/校验、口令强度评估、安全令牌、TOTP/HOTP、HMAC JWT、教学 XOR
    numeric/              大整数进制转换、位运算、IEEE 754 位模式和容量单位换算
    text/                 中英文统计、词频、去重、排序、大小写转换、逐行对比和正则测试
    formats/              JSON 格式化、压缩和校验，XML 格式化，CSV 与 JSON 互转
    time/                 Unix 时间戳、日期时间差、时区换算和 Cron 触发时间预览
    network/              IP/CIDR 计算、URL 解析、TCP 端口探测、DNS 查询和 HTTP 状态/响应头
    interpreter/          表达式求值器、Brainfuck、mini-Lisp、栈式虚拟机与汇编器
    misc/                 颜色、字节序、字符集、随机串、命名风格和 UUID 解析校验
  web/
    __init__.py
    server.py             HTTP 路由、请求校验与响应（含 /api/profiles、/api/catalog、?profile= SSR 与 /builder* 守卫/路由）
    views.py              双语元数据与通用表单渲染（含视角切换器、SSR 导航、400 错误页与 render_builder_page）
    templates/index.html  单页模板（$profile_switcher/$navigation 等占位符，无内联脚本/样式；顶栏 #builder-entry 入口）
    templates/builder.html 代码工坊页外壳（仅 $ 占位符，无内联脚本/样式，外链 builder.css/builder.js）
    static/               app.css、app.js、jsonloss.js（前端无损 JSON 解析/序列化）、builder.css、builder.js（工坊前端，UMD）、favicon.svg（站点图标）
  builder/                代码工坊独立子系统（不依赖 web/core；详见 §6）
    __init__.py           公共导出 BuilderService/BuilderError/Sandbox/Toolchain/detect_toolchain
    errors.py             BuilderError(code,status,params) 与 10 个 builder_* 错误码
    compiler.py           g++/clang++/make/python 工具链探测（env→PATH→常见目录；msvc 判不可用）
    project.py            文件路径/规模校验、Makefile 生成、sources.zip、target 名清洗
    store.py              临时会话目录 <temp>/toolbox-builder/<sid>、TTL/上限、产物安全读取
    sandbox.py            AppContainer+Job / job-only / unshare / sandbox-exec / rlimit 后端与环境白名单、ACE 授权
    runner.py             shell-free 构建（make/direct）、py_compile 检查、运行与进程树回收
    service.py            面向 Web 的门面：校验顺序、弱隔离确认、串行锁、构建/运行/产物编排
  perspectives/           专业视角展示投影层（只依赖 core 注册表 + i18n，不被 core 反向依赖）
    __init__.py           公共 API 再导出（load_profiles/build_catalog/validate_profile 等）
    loader.py             schema 校验、自动发现、general 代码生成、catalog 构建与 unlisted 安全网
    profiles/
      student.json        学生视角（order=10，8 组 59 工具，无 hidden/折叠组）
      frontend.json       前端开发（order=20，9 组：54 分配 + 5 hidden，唯一 fe-advanced 折叠组）
      ops.json            运维与 SRE（order=30，10 组：53 分配 + 6 hidden，唯一 ops-advanced 折叠组）
      security.json       白帽安全（order=40，8 组：58 分配 + 1 hidden，唯一 sec-advanced 折叠组）
      （general 无 JSON：由注册表 10 个 canonical group 代码生成，order=0、default=true）
  native/                 可选 Rust sidecar 工程（std-only 零 crate；构建产物 target/ 与 bin/ 不入库；与 builder 无关）
    Cargo.toml / build.rs / .cargo/config.toml
    src/main.rs           JSON Lines 服务、有界行读（16 MiB）、catch_unwind、--version/--help
    src/json.rs           协议专用零依赖 JSON 解析/序列化（不面向用户 JSON 工具）
    src/diff.rs           text.diff 的 Rust 同构实现（滚动 DP + Hirschberg）
    src/vm.rs             interpreter.stack_vm 的 Rust 同构汇编器/虚拟机
    src/text.rs           text.stats / text.frequency 的 Rust 同构实现（码点统计、词频与 lower 风险门控）
benchmarks/
  run_benchmarks.py      R0 三档基准（双后端 + 基准内 parity，产物在 results/）
  probe_thresholds.py     阈值拐点加密探针（diff 4–32 KiB 与结构门形态矩阵、VM 10k–200k 步）
  results/                实测 JSON/Markdown 原始数据（随仓交付）
tests/
  __init__.py             让 unittest 从根目录递归发现测试
  __main__.py             标准库测试入口
  test_protocol.py        通过注册表验证三条执行路径（含 SystemExit 收敛为 internal_error 的锁定用例）
  test_i18n.py            双语词典键、占位符、分组和枚举选项覆盖
  test_web.py             本地 HTTP 集成、浏览器开关、端口释放、下载按钮、静态资源、安全头、子进程编码与 413 有界排空压力（25 次×2 尺寸 + 64MiB 慢客户端）
  test_http_new_tools.py  7 个新工具的 /api/run 端到端集成（信封/状态码/Content-Type/Content-Language）
  test_http_crypto.py     crypto 6 工具（两波）的 HTTP 端到端：元数据/secret 控件/双语错误/密码零回显/成功与错误状态码
  test_perspectives.py    专业视角投影层 41 个用例：schema/全量覆盖/折叠与 hidden 口径/catalog 同构/API/SSR/i18n/依赖方向
  test_native_parity.py   Rust sidecar：59 个方法＝假 sidecar/路由 42 例（生命周期 12、阈值/结构门/架构守卫 13、stats/frequency 路由 11、fake bridge 6）+ 真实二进制 parity 13 例 + 流式分块回归 4 例（无二进制时真实类类级 skip）
  test_http_native.py     /api/run 四个加速工具（diff/vm/stats/frequency）禁用/启用 native 的 HTTP 一致性、/api/tools 59 项契约与安全头（无二进制时启用类 skip）
  test_builder_project.py 代码工坊 32 项：文件/路径校验、规模上限、Makefile 生成、target 清洗、zip、会话 store 与产物穿越
  test_builder_integration.py 代码工坊 13 项：真实 g++/python 构建运行、超时杀树、弱隔离确认、沙箱状态、产物魔数/体积的平台分支（无工具链 skip）
  test_http_builder.py    代码工坊 11 项 HTTP 端到端：非回环 403、builder=None 404、8MiB 上限、sample/strings/toolchain、build/run/download、Host/Origin、校验先于确认的顺序
  test_js_assets.py       jsonloss.js 资源/引用顺序断言，并在有 node 时运行 node:test
  test_encoding.py        编解码样例、非法输入、UTF-8 往返和双语元数据
  test_encoding_extended.py  字符集转换、乱码修复、Unicode 转义、摩斯电码和 ROT13
  test_base64url_jwt.py   Base64URL 严格解码与 JWT 解码（不验签，含指数溢出/签名段原文）
  test_url_parse.py       URL 组件解析、查询参数、密码脱敏、百分号校验和非法协议/主机/端口
  test_bytes_units.py     容量单位二进制/十进制精确换算、ASCII 输入口径与错误码
  test_date_diff.py       UTC 瞬时差、精确 total_*、带符号/绝对值分解、毫秒与固定偏移时区
  test_uuid_parse.py      UUID 多格式接受、版本/变体与 nil/max
  test_file_compare.py    双文件哈希比对、首差异偏移、256KiB 分块矩阵与中文+空格路径
  test_hashing.py         固定向量、文件分块、错误处理和 UUID 格式验证
  test_crypto.py          PBKDF2 RFC 6070/SHA256 KAT、强度固定向量与不变量、令牌字符集/边界/唯一性、超长迭代加固
  test_crypto_totp.py     RFC 6238/4226 KAT、窗口、otpauth URI、base32 严格解码与边界
  test_crypto_jwt.py      jwt.io 样例、HS256/384/512 往返、alg=none/RS* 拒绝、签名与声明判定矩阵
  test_crypto_xor.py      XOR 已知向量、hex/base64 往返、非法 UTF-8 候选 hex 与不安全警告
  test_numeric.py         超长整数、位运算、浮点位模式及反向转换
  test_text.py            中英文混排、文本转换、LCS 差异和双语元数据
  test_regex.py           正则匹配、分组、替换、真实回溯超时和后续恢复
  test_formats.py         深嵌套 JSON、XML 混合内容、CSV 引号内逗号和换行往返
  test_time.py            秒与毫秒往返、时区偏移、夏令时、Cron 语法与触发时间
  test_network.py         本地 CIDR、回环 TCP、DNS 错误、HTTP 响应头和双语元数据
  test_interpreter.py     表达式运算、Brainfuck 输入输出、mini-Lisp 递归、汇编跳转和执行限制
  test_misc.py            颜色、字节序、字符集、随机串、命名风格与 UUID 解析等杂项工具用例
  js/jsonloss.test.mjs    jsonloss.js 的 node:test 用例（13 项）
  js/app_filter.test.mjs  app.js 搜索/折叠行为的 vm + DOM 桩 node:test 用例（2 项）
  js/app_profiles.test.mjs 专业视角纯函数（初始优先级/hidden 过滤/语言与 URL 保参/源码守卫）vm 用例（5 项）
  js/secret_clear.test.mjs  secret 成功后清空（含 200 业务 false）/失败保留/显隐委托的 vm + DOM 桩 node:test 用例（6 项）
  js/draft_store.test.mjs  sessionStorage 草稿恢复、secret 字段双层过滤与历史桶清洗（10 项）
  js/builder_state.test.mjs 代码工坊前端纯函数（草稿/选项/状态/文件名等，9 项；UMD 经 module.exports 导入）
  js/index.js             `node --test tests/js` 目录入口兼容垫片（显式 Promise.all 登记全部 *.test.mjs；新增测试文件必须在此登记）
  fixtures/               递归程序 factorial.lisp、fib.lisp 和循环程序 print_1_to_5.asm
```

> 上述目录树仅列 `toolbox/` 源码与 `tests/` 测试文件；`audit/`（三份审核报告与 evidence-* 证据）、`screenshots/`、`.gitignore`、`.gitattributes` 等支撑/证据文件未列入。

`toolbox/__main__.py` 在启动时调用一次 `build_registry()`，把同一实例注入 `web/server.py` 和 `web/views.py`。只有装配入口知道具体工具清单。`core` 只依赖标准库和独立的 `i18n` 模块，禁止直接或间接导入 `web`、`ui`、模板、HTTP 服务或具体工具。工具处理函数也不接触请求、页面或当前语言。

## 4. 工具注册与执行

每个工具模块只导出一个 `SPEC`，在 `toolbox/tools/__init__.py` 的 `BUILTIN_TOOLS` 中显式登记。`ToolRegistry(specs)` 按清单顺序一次性注册，运行时不开放增删接口。不扫描目录、不根据 URL 导入模块、不为工具单独写路由或命令行入口。

| 契约 | 内容 |
| --- | --- |
| `ToolSpec` | 不可变定义，必须声明 `id`、分组标识 `group`、中文名 `name_zh`、英文名 `name_en`、有序参数列表 `params`、执行函数 `run` |
| `ParamSpec` | `key`、`type`、`required`（默认 `True`）、`default`（默认 `None`）。枚举额外声明 `choices`，自定义标签须同时声明 `label_zh` 和 `label_en` |
| `run(**kwargs) → ToolResult` | 注册表按 `key` 传入转换后的关键字参数；处理函数返回成功或失败字典，不返回 HTML 或裸数据 |
| `ToolError` | 查找、参数校验或工具执行阶段的可预期错误，注册表将其转换为带本地化消息的失败字典 |

注册时拒绝非法或重复 ID、空分组、单语名称或标签、重复参数键、未知类型、无效默认值和不可调用的执行函数。**UI 不导入工具模块，不读取清单、原始 spec 或私有索引**，只使用以下接口：

- `registry.list_tools(lang)`：按登记顺序返回本地化的工具目录。
- `registry.get(tool_id, lang)`：返回该工具的 ID、分组、名称和参数元数据。两种查询只返回独立的数据副本，不含执行函数。
- `registry.run(tool_id, inputs, lang="zh-CN")`：按 ID 查找，绑定参数并执行，检查结果后返回。当前请求语言不传给工具，输入和结果不跨请求保存。

**双语是注册契约的一部分。** 名称和自定义参数标签随 spec 一起提交，不允许先交单语版。未自定义标签时，使用双语模板 `param.label` 加参数键。公共文案、分组名 `group.<group>` 和协议错误消息 `error.<code>` 使用两份 UTF-8 词典。工具 ID、参数键和用户数据不翻译。

### 参数绑定

拒绝未声明的键。必填参数未提交、为 `None` 或为空字符串时返回 `required`，不会执行工具。`0` 和 `False` 是合法值。可选参数未提交或为 `None` 时传入 `default`，未设置默认值则传 `None`。非空默认值须使用对应的原生类型，不能依赖表单转换。

| 类型 | 处理方式 |
| --- | --- |
| `string` / `text` | 接收字符串，保留空格与换行；UI 分别使用单行和多行控件 |
| `secret` | 字符串语义与 `string` 完全一致（保留首尾空白、非字符串报 `invalid_text`；**必填判定仅认缺失/`null`/空串 `""`，纯空白按 string 语义保留**，唯一工具内例外为 TOTP verify 的 secret 空白校验，见 crypto 组说明），但**不可声明 `choices` 枚举**；UI 渲染为 `type="password" autocomplete="off"` 并带原生显隐按钮，成功响应后清空、失败保留；任何成功 data、错误 details、日志、URL 与 Web Storage 都不得回显其值。`GET /api/tools` 原样带出 `"type":"secret"` |
| `int` | 接收整数或带可选正负号的十进制整数字符串，不把布尔值当作整数 |
| `bool` | 接收布尔值或字符串 `true/false`、`1/0`、`on/off`，忽略大小写 |
| `enum` | 精确匹配 `choices` 中的字符串；选项不得为空或重复 |

### 返回协议

- 成功：`{"ok": true, "data": ...}`。`data` 必须可序列化为 JSON，允许 `null`。
- 失败：`{"ok": false, "error": {"code": "required", "message": "缺少必填参数：name。"}}`。`code` 和 `message` 都是非空字符串。
- 合规结果直接返回，不重复包装。错误结构或不可序列化的数据转为 `invalid_result`；未预期异常转为 `internal_error`。协议层不向 UI 传递异常原文或堆栈。注册配置错误仍在启动时报告。
- **`SystemExit` 被有意收敛为 `internal_error`**：`ToolRegistry.run` 与 HTTP 层 `_handle` 都捕获 `(Exception, SystemExit)`，因此工具内部的 `sys.exit(...)` 不会终止长驻 HTTP 服务进程，而是返回 500 `internal_error`（有注册表级与 HTTP 级锁定测试）。这是为长驻服务稳定性有意为之；库调用方若需要让 `SystemExit` 直接传播，可绕过注册表调用工具模块的底层 `run()`。

### 编码转换组（`encoding`）

除 `encoding.jwt` 使用多行 `token` 参数外，其余工具都要求非空 `text`。除字符集工具与 JWT 外，`mode` 默认为 `encode`，也可选 `decode`，成功时 `data` 是字符串。枚举值保持不变，`choice_labels` 提供本地化选项名。例如 `registry.run("encoding.base64", {"text": "中文"})` 返回 `{"ok": true, "data": "5Lit5paH"}`。

| 工具 ID | 转换规则 | 格式错误码 |
| --- | --- | --- |
| `encoding.base64` | 标准 Base64 字母表，严格检查填充和末尾未使用位 | `invalid_base64` |
| `encoding.base64url` | RFC 4648 §5：编码把 `+`/`/` 换为 `-`/`_` 并去掉末尾 `=`；解码接受 `-`/`_` 与标准 `+`/`/`，容忍缺失或多余填充，按长度补规范填充后用 `b64decode(validate=True)` 严格校验，并重新编码比对以拒绝末尾未使用位非零的非规范编码 | `invalid_base64url` |
| `encoding.jwt` | 仅解码 `header.payload.signature` 三段的前两段（base64url 容错解码后必须是 UTF-8 JSON 对象），**签名段原文保留、不校验其字符集**（如 `!!!sig` 也原样返回）；**不接受密钥、不做任何签名验证**。输出 `header`、`payload`、`signature`、`times`（仅收集 payload 中为数字且非 bool 的 `iat`/`exp`/`nbf`，给原始值、UTC 与本机时区 ISO 字符串；时间越界时对应 ISO 为 `null` 但不整体失败）、`expired`（仅当 `exp` 为数字时按当前 UTC 时间比较，否则 `null`；超大整数仍按数值比较）、`expires_in_seconds`（可为负；浮点越界时回退为整数秒差，确实无法计算才为 `null`） | `jwt_input_too_large`（超过 1,048,576 字符；仅注册表/CLI 可达，HTTP 超大 body 先得 413，见 §5）、`invalid_jwt`（段数不是 3 或存在空段）、`invalid_jwt_segment`（**仅 header/payload 两段中任一段** base64url 解码失败；签名段不参与解码与校验）、`invalid_jwt_json`（解码结果不是合法 JSON 对象、含非 UTF-8，或数字 token 非有限，如 `1e400`/`1e309` 指数溢出为 inf） |
| `encoding.base32` | 大写输出，解码接受大小写，检查填充和末尾未使用位 | `invalid_base32` |
| `encoding.hex` | 输出小写，解码接受偶数个连续十六进制数字 | `invalid_hex` |
| `encoding.url` | 按 URL 组件编码，空格转 `%20`，解码保留字面 `+`，拒绝残缺或非十六进制的 `%` 转义 | `invalid_url` |
| `encoding.html` | 转义 `&`、尖括号和两种引号；解码时每个 `&` 必须开始一个以分号结尾的命名或数字实体，只解码一层 | `invalid_html` |
| `encoding.unicode_escape` | `style=u`（默认）按 UTF-16 码元输出 `\uXXXX`，非 BMP 字符使用代理对；`style=x` 按 UTF-8 字节输出 `\xHH`。解码自动识别两种格式，可与原文混排，`\\` 表示一个反斜杠 | `invalid_unicode_escape` |
| `encoding.morse` | 支持英文字母、数字和常用标点。字符间用空格，单词间用 `/`；合并连续空白，解码为大写。汉字等不支持的字符报错 | `unsupported_morse_text`、`invalid_morse` |
| `encoding.rot13` | 两个方向均将英文字母循环移动 13 位，保留大小写，中文、数字和标点不变 | 非文本输入返回 `invalid_text` |

Base64、Base64URL、Hex 和 URL 按 UTF-8 处理文本，无效字节返回 `invalid_utf8`。Unicode 转义遇到残缺转义、孤立代理项或非法 UTF-8 字节时返回 `invalid_unicode_escape`。`invalid_url` 为 `encoding.url` 与 `network.url` 共用的通用错误码，消息同时覆盖百分号转义、协议、主机与端口非法等情况。`network.url` 对百分号编码采取收紧校验：`netloc`（含 userinfo）、`path`、`query`、`fragment` 各组件先校验每个 `%` 后必须紧跟两位十六进制数字（`%zz`、`a%2`、裸 `%` 均非法），再对百分号解码字节做严格 UTF-8 解码（如孤立的 `%E4` 非法），校验通过后才进入 `urlsplit`/`parse_qsl`，避免重复解码冲突。

`encoding.jwt` 是查看工具而非验证工具：结果中不包含任何密钥字段，也不会发起网络请求；`expired` 仅表示按本机当前时间对 `exp` 数值的比较结果，不代表签名可信。

### 字符集转换与乱码修复（`encoding.charset`）

`source`（默认 `gbk`）和 `target`（默认 `utf-8`）都可选 `utf-8`、`gbk`、`utf-16`、`latin-1`。结果中的 `data.text` 是可读文本，`data.hex` 是目标编码字节的十六进制表示。UTF-16 输入字节必须带大端或小端 BOM，输出统一为带 BOM 的小端序。

| `mode` | 输入与行为 | 示例 |
| --- | --- | --- |
| `convert`（默认） | 验证输入文本可用源字符集表示，再转成目标字节 | `中文` 从 GBK 转 UTF-8 得到 `e4b8ade69687` |
| `convert_hex` | 把连续十六进制输入当作源字节，严格解码后再转码 | `d6d0cec4` 按 GBK 读取为 `中文` |
| `repair` | `source` 指误用的字符集，先用它还原字节，再按原始字符集 `target` 解读 | `浣犲ソ` 按 GBK 还原字节、按 UTF-8 解读得到 `你好` |

转换不替换、不忽略字符。字符无法编码时返回 `unmappable_character`，消息标出首个失败字符的码点及字符集，例如 `U+1F600 → GBK`。无效字节返回 `invalid_charset_bytes`，缺少 UTF-16 字节序标记返回 `missing_utf16_bom`。修复不猜测编码，已被替换为 `U+FFFD` 的原始字节无法从文本还原，返回 `irreversible_text`。

### 杂项工具组（`misc`）

- `misc.color`：解析 `#RRGGBB`、`#RGB`、`rgb()` 和 `hsl()`，统一输出 HEX、RGB、HSL。
- `misc.endian`：按 16/32/64 位翻转整数的字节序，或翻转十六进制字节串；支持翻转和同时显示大小端序。
- `misc.codepage`：在 UTF-8、GBK、GB18030、UTF-16LE、UTF-16BE 和 Latin-1 之间严格转码，并按指定字符集修复乱码。
- `misc.randstr`：使用 `secrets.choice` 生成指定长度的字母、数字、大小写、符号、十六进制或 Base64 随机串。
- `misc.naming`：在 snake_case、camelCase、PascalCase、kebab-case、CONSTANT_CASE 和 Title Case 之间转换。
- `misc.uuid`：解析并校验 UUID（不生成，生成用 `hash.uuid4`）。接受首尾空白、大小写不敏感的 `urn:uuid:` 前缀、可选一对花括号（允许 `{urn:uuid:...}` 组合顺序），以及 32 位无连字符或标准 8-4-4-4-12 连字符格式（连字符位置必须正确）。返回 `canonical`（小写带连字符）、`hex`、`urn`、`braced`、`version`（nil UUID 为 `null`）、`variant`（`uuid.UUID.variant` 名称字符串）、`rfc4122_variant`、`nil`、`max`。非法输入返回 `invalid_uuid`。空字符串仍由参数绑定层返回 `required`，纯空白字符串进入工具后返回 `invalid_uuid`。

所有杂项工具都限制输入规模，错误经 `ToolRegistry` 转成中英文结构化错误，不向 UI 传递异常。

### 哈希与校验组（`hash`）

所有摘要和校验和均以小写十六进制字符串放在 `data` 中。文本参数 `text` 默认为空串，按 UTF-8 原样编码，不去除空白、不添加换行。空串是合法消息，不改变编码转换组对非空文本的要求。

| 工具 ID | 参数与行为 |
| --- | --- |
| `hash.md5`、`hash.sha1`、`hash.sha256`、`hash.sha512` | 计算 `text` 的摘要 |
| `hash.hmac` | `text` 加必填的非空 UTF-8 密钥 `key`（参数类型为 `secret`，密码框渲染）。`algorithm` 可选 `md5`、`sha1`、`sha256`（默认）、`sha512`。结果不回显密钥 |
| `hash.crc32` | 计算 `text` 的 CRC32，保留前导零，固定 8 位 |
| `hash.file` | 必填 `path`，按原始字节读取普通文件。`algorithm` 接受四种摘要和 `crc32`，默认 `sha256` |
| `hash.compare` | 必填 `path_a`、`path_b`，`algorithm` 同文件哈希（默认 `sha256`，含 `crc32`）。256 KiB 分块同时流式读取两文件，逐块更新双摘要并比较公共前缀字节，记录 `first_difference_offset`（长度不同时取较小尺寸位置）；发现差异仍读完以得到完整哈希。返回 `identical`、`size_a`、`size_b`、`algorithm`、`hash_a`、`hash_b`、`first_difference_offset` |
| `hash.uuid4` | 无参数，使用 `uuid.uuid4()` 生成一个带连字符的 UUID v4 字符串 |

文件路径相对于进程当前目录，也可使用绝对路径。工具以二进制模式每次最多读取 256 KiB，逐块更新摘要，直到文件末尾。路径不存在、非普通文件、权限不足、读取失败分别返回 `file_not_found`、`not_regular_file`、`file_permission_denied`、`file_read_error`，错误消息用 `{field}` 标明是 `path`、`path_a` 还是 `path_b`，不返回部分摘要。网页接入时不得回填或记录 HMAC 密钥。

### 密码学组（`crypto`，Phase 2 共 6 个工具）

本组仅使用 Python 标准库（`hashlib`/`hmac`/`secrets`/`base64`/`struct`/`json`/`math`/`time`/`urllib.parse`/`string`/`re`），完全离线，不提供 AES/RSA 等现代对称/非对称算法（标准库不具备，现代算法路线见 `docs/CRYPTO.md` 与后续 native sidecar 规划）。七个 secret 参数（`hash.hmac.key`、`crypto.pbkdf2.password`、`crypto.password_strength.password`、`crypto.totp.secret`、`crypto.totp.code`、`crypto.jwt.secret`、`crypto.xor.key`）均渲染密码框（`crypto.totp.secret` 例外：generate 留空时自动生成并在响应中返回，verify 不回显；`crypto.totp.code` 为 F4 由 string 改型的 secret）；其中仅 `totp.secret`/`totp.code`/`jwt.secret` 为模式条件必填（spec `required=false`，HTML 无 `required`），`xor.key` 两模式均必填（spec `required=true`）。成功 data 内的说明性文本（警告、命中规则、建议、估算时长、重放/未签名/XOR 不安全提示）统一采用**双语对象约定**：`{"code": "稳定机器码", "message_zh": "中文", "message_en": "English", ...可选数值细节}`，数组同理；`code` 供程序消费，`message_*` 供 CLI/HTTP/注册表直调直接阅读。校验失败仍走 `ToolError` 双语错误通道，不把说明塞进错误信封；但“业务校验不通过”（PBKDF2 错密码、TOTP 不匹配、JWT 签名/声明失败）是 HTTP 200 + `ok:true` 的 `valid/match=false` 结果，不是错误信封（前端信封 `ok:true` 即清空密码框，含这些业务 false，见前端行为小节）。

| 工具 ID | 参数与行为 | 错误码 |
| --- | --- | --- |
| `crypto.pbkdf2` | `mode=hash`（默认）/`verify`；`password`（secret，必填）；`algorithm` 枚举 `sha256`（默认）/`sha512`/`sha1`；`iterations` 默认 200000、范围 1000–10,000,000；`salt` 可选偶数长度 hex（缺省/`null` 时 `secrets.token_bytes(16)` 随机生成；**显式空串 `""` 判 `invalid_salt`，空串不等于省略**）；`dklen` 默认 32、范围 16–128。hash 输出自描述串 `pbkdf2_<alg>$<iterations>$<salt_hex>$<dk_hex>` 及 `algorithm/iterations/salt_hex/dklen/hash_hex/stored`；`iterations<100000` 时 `warnings` 含 `weak_iterations` 双语对象（不报错）。verify 输入 `stored` + `password`，**迭代次数/salt/dklen/algorithm 一律以 stored 内参数为准、忽略调用方覆盖参数**，用 `hmac.compare_digest` 常量时间比较；**校验失败是 `ok:true` 的正常结果** `data.match=false`，不是红框错误；任何返回、错误 details 与日志均不含 password（salt 等可解析参数可回显） | `invalid_iterations`、`invalid_dklen`、`invalid_salt`（details 仅回显 salt 输入本身；显式空串时仅 `length=0`）、`invalid_pbkdf2_format` |
| `crypto.password_strength` | 仅 `password`（secret，必填）。输出 `length`、四类字符命中（小写 26/大写 26/数字 10/符号集 `string.punctuation` 共 32 个：`` !"#$%&'()*+,-./:;<=>?@[\]^_`{|}~ ``）与 `pool_size`、理论熵 `entropy_bits = length × log2(pool_size)`（**理论上界，非真实熵**）、`score` 0–4、`common`（内置 165 条离线常见密码词表 `_common_passwords.py`，小写化归一化比较，不联网）、`rules[]`（重复游程≥3、数字/字母/三行 QWERTY 键盘序列长度≥4 含正逆序、leet 归一化（`@4→a 3→e 1→i 0→o $5→s 7→t 8→b !→i`）命中常见词、纯数字/纯字母、1900–2099 年份；每条为双语 code 对象，`detail` 只给长度/位置/类型等非秘密信息，**不回显密码或命中子串**）、`suggestions[]`（双语 code 对象，按命中规则与熵/长度/字符类针对性生成并去重）、`guess_time` 两档场景 `fast_offline`（1e10 次/秒快速离线哈希）与 `slow_hash`（1e5 次/秒慢哈希），平均猜测次数按 `2^(entropy_bits-1)` 估算（先算 log2 防溢出），给 `crack_seconds`（超 float 上限为 `null` 并给 `crack_seconds_log2`）与双语 `readable` 时长对象，`estimated:true` 并在 `estimate_assumptions` 写明假设 | 必填缺失走通用 `required` |
| `crypto.token` | `kind` 枚举 `token_hex`（默认）/`token_urlsafe`/`token_base64`/`pin`/`api_key`，一律 `secrets` CSPRNG。字节类（hex/urlsafe/base64/api_key）`length` 为随机字节数，默认 32、范围 8–128；`pin` 的 `length` 为位数，默认 6、范围 4–12，`secrets.randbelow(10**digits)` 后零填充定长（前导零保留，输出字符串）。`prefix` 可选，正则 `^[A-Za-z0-9_-]{1,16}$`，`api_key` 缺省前缀 `sk-`，输出 `prefix + token_urlsafe(body)`；**pin 模式完全忽略 prefix（不校验、不拼接、响应 `prefix=null`），非法前缀也不报错（F8）**。返回 `token/kind/bytes`（pin 时为位数）/`entropy_bits`（字节类 8n；pin 为 `digits × log2(10)`）/`prefix`（无则 `null`） | `invalid_token_length`、`invalid_pin_length`、`invalid_prefix`（不回显非法前缀值；仅字节类生效） |
| `crypto.totp` | 四模式 `totp_generate`（默认）/`totp_verify`/`hotp_generate`/`hotp_verify`（RFC 6238/4226，`hmac`+`struct.pack(">Q",counter)` 动态截断）。`secret` 为 Base32（`secret` 类型；generate 留空→`secrets.token_bytes(20)` 并返回无填充大写 Base32；严格解码：大写化、容忍省略填充、字符集/填充位置/规范位校验，失败 details 仅给长度）；`code` 为 **secret 类型**（F4，渲染密码框）、verify 必填，正则 `^\d{6,8}$` 字符串保留前导零；长度与 `digits` 不一致时按 200 `valid:false` 不匹配处理（不截断、不新增错误码，N-4）；`digits` 为 int 仅允许 6（默认）/8（**刻意不用 enum**：全局 `choice.8` 已被进制工具占用，见 `docs/CRYPTO.md` §6.7）；`period` 10–120 默认 30；`algorithm` 复用 `sha1`（默认）/`sha256`/`sha512`；`counter` HOTP 用、uint64 默认 0；`window` 0–5 默认 1（±步/计数器窗口，`compare_digest`）；`timestamp` 可选 Unix 秒（测试注入，缺省 `time.time()`，不用 `datetime.UTC`）；`issuer`/`account` 生成 `otpauth://totp|hotp/...`（issuer/account 分别 `quote(safe="")` 后以唯一字面 `:` 连接，内部冒号等特殊字符全编码，F3；缺省 label `toolbox`）。generate 返回 `secret/code/remaining_seconds/next_step_at/otpauth_uri` 与双语 `replay_protection`（`stateless:true,replay_protection:false`，明示无状态不能防重放）；verify 不回 secret，返回 `valid/matched_step/remaining_seconds`，未命中为 HTTP 200 `valid:false,matched_step:null` | `invalid_base32_secret`（field=secret）、`invalid_totp_code`（field=code）、`invalid_counter`、`invalid_period`、`invalid_window`、`invalid_digits`、`invalid_totp_timestamp`，以及通用 `required/invalid_int/invalid_enum` |
| `crypto.jwt` | 三模式 `decode`（默认）/`sign`/`verify`，**仅 HMAC 族** `HS256`（默认）/`HS384`/`HS512`。`token` 三段式（先 `strip()` 再做长度上限 1 MiB 与分段，F9）；`secret` 为 secret 类型，sign/verify 必填且任何响应/错误不回显；`payload` sign 必填且必须 JSON **对象**（`separators=(",",":")`、`ensure_ascii=False`、`allow_nan=False` 紧凑序列化、保留解析键序）；`verify_exp` 默认 true、`leeway` 0–3600 默认 30。decode 不验签，返回 `header/payload/signature` 原文与双语 `unsigned_token` 警告。verify 严格顺序：①结构/base64url/JSON 对象解析 → ②`header.alg` 白名单（**大小写不敏感拒绝 `none/None/NONE` 与 `RS*/ES*/PS*` 等一切非 HMAC**，空签名不被接受，`unsupported_algorithm` 的 details 仅含非秘密 alg 声明值）→ ③对**原始前两段字节** `hmac.compare_digest`，不匹配为 HTTP 200 `valid:false,reason:"bad_signature"` → ④声明类型与范围（`exp/nbf/iat` 必须数字、bool 不算、浮点有限，且绝对值 ≤ `10**12` 秒，越界如 `10**400` 为 `invalid_claim`，F7）、未来 `iat` 超 leeway、`exp` 过期（`now>=exp+leeway`）→`expired`、`nbf` 未到（`now<nbf-leeway`）→`not_before`；成功 `valid:true` 并返回 `header/payload/claims` | `invalid_jwt`、`invalid_jwt_segment`、`invalid_jwt_json`（field=token 或 payload）、`jwt_input_too_large`、`unsupported_algorithm`（field=algorithm）、`invalid_leeway`、`required`；业务失败 `bad_signature/expired/not_before/invalid_claim` 走 200 正常结果而非错误码 |
| `crypto.xor` | **教学/混淆工具，明确不安全**（成功响应始终带双语 `insecure_xor` 警告：XOR 非加密、无完整性/认证、密钥复用可破，`secure:false,authentication:false`）。`mode=encode`（默认）/`decode`；`text` 必填、上限 1,048,576 字符（`misc_input_too_large`，恰好上限接受）；`key` 为 secret 类型、两模式均必填（spec `required=true`，HTML 带 `required`）、非空、≤4096 字符（`invalid_xor_key`）；`output` 枚举 `hex`（默认）/`base64`。UTF-8 字节循环异或；encode 返回 `ciphertext/encoding/ciphertext_bytes/warning`；decode 先严格解析（hex 正则偶数长度→复用 `invalid_hex`；base64 严格填充：允许无填充，出现 `=` 时长度/位置/填充数必须合法，`AB=` 拒绝而 `AB==`/`AB` 接受，`validate`+重编码复核→复用 `invalid_base64`，F6），异或后严格 UTF-8 解码，失败为 code `invalid_utf8` 但用专用消息键 `invalid_xor_utf8`，**`details` 仅含 `candidate_bytes`（总字节长度）与 `position`（首个非法偏移），不返回任何恢复字节内容/hex 预览（F1/M1 安全偏离，覆盖 CRYPTO_SPEC B.6/C 原 hex 回显要求）**，成功返回 `text` | `invalid_xor_key`、`invalid_hex`、`invalid_base64`、`invalid_utf8`（message_key=`invalid_xor_utf8`）、`misc_input_too_large`、`required`、`invalid_enum` |

评分阈值（确定性，代码注释与 `docs/CRYPTO.md` 同步）：先按理论熵分档——`<28`→0、`28–39.99`→1、`40–59.99`→2、`60–79.99`→3、`≥80`→4；命中常见词直接 0；其余结构弱点（重复/序列/leet 常见替换/纯数字/纯字母/年份）每条扣 1 分、最多扣 2 分，下限 0。

`crypto.token` 与 `misc.randstr` 的分工：前者面向标准令牌格式与密钥材料（固定编码、PIN、API Key 前缀与熵评估），后者面向自定义字符集的随机串生成（长度上限更大、9 种字符集）；两者并存，不改动 `randstr`。

KAT：PBKDF2 以 **RFC 6070 全部 6 组 SHA1 向量**（含第 4 组 c=16777216 高迭代与第 6 组 NUL 字节向量 `pass\0word`/`sa\0lt`）与公开 PBKDF2-HMAC-SHA256 向量（P=`password`、S=`salt`、c=1、dkLen=32 → `120fb6cf…17b`）硬编码于 `tests/test_crypto.py`；因工具强制 `iterations≥1000`，c=1/c=2 向量在模块级 `derive_key()` 验证，c=16777216 超过工具 10,000,000 上限同样只在模块级验证（约 1 秒级），c=4096 走注册表端到端。期望值不使用被测函数自身生成。第二波 KAT 同样硬编码：TOTP 用 RFC 6238 SHA1/8 位 6 个时间向量与 6 位截断（`tests/test_crypto_totp.py`），HOTP 用 RFC 4226 counter 0–9 的 10 个向量；JWT 用 jwt.io 公开 HS256 样例并自签自验 HS256/384/512；XOR 用 `A/B→03`、`AB/abc→202022` 字节向量。

> 设计偏差（审计可见）：`crypto.totp.digits` 规格字面为 enum，但全局 `choice.8` 已被 numeric 进制工具占用（zh「八进制」/en「Octal」），enum 字符串选项会让下拉框显示错误标签，故实现为 int 参数 + `{6,8}` 集合校验 + `invalid_digits`，详见 `docs/CRYPTO.md` §6.7。

### 数值与位运算组（`numeric`）

整数输入、进制选项和计算结果均以字符串传输，避免表单、JSON 或浏览器先将大整数转换为浮点数。支持 `2`、`8`、`10`、`16`、`36` 五种进制。二、八、十六进制使用原生二进制分组转换；十和三十六进制递归拆分数字串和结果，仅对短块调用 `int()` 或 `str()`，不修改 Python 的进程级位数限制。

- `numeric.base`：`value` 支持正负号、大小写字母和与进制匹配的 `0b`、`0o`、`0x` 前缀。`from_base` 默认 `10`，`to_base` 默认 `2`。结果不带进制前缀，字母小写，负数保留负号。
- `numeric.bitwise`：`op` 可选 `and`、`or`、`xor`、`not`、`shl`、`shr`。`base` 指定操作数与结果进制，默认 `10`。`left` 必填，取反时无需 `right`。使用无限符号扩展的有符号整数语义，`~0 = -1`，`-9 >> 2 = -3`。移位时 `right` 是非负十进制位数。为限制单次输出膨胀，左移量最多 1,000,000 位，此限制不用于进制转换。
- `numeric.ieee754`：`precision` 选择 `single`（32 位）或 `double`（默认 64 位）；`mode=encode` 将十进制 `value` 转成位模式，`mode=decode` 接受完整位串、分段位串或带 `0x` 的等宽十六进制。保留原始位模式，包括负零和 NaN 的载荷。

浮点结果中的 `grouped` 按 `sign | exponent | mantissa` 展示符号位、原始指数位和尾数字段，三段也各自返回。`bits`、`hex` 和 `grouped` 都能直接反向输入。`value` 是简短数值字符串，`exact` 给出实际存储值的精确十进制表示。例如单精度 `0.1` 显示为 `0 | 01111011 | 10011001100110011001101`，实际值为 `0.100000001490116119384765625`。
- `numeric.bytes`：`value` 为十进制字符串（可选正负号、整数或小数，长度 ≤128，拒绝指数/NaN/Infinity）。输入口径为 **ASCII 十进制数字**：正则只接受 `[0-9]`，全角 Unicode 数字（如 `１２３`）按 `invalid_decimal` 拒绝；校验前 `strip()` 去掉首尾空白（`" 12 "` 合法），并允许尾点写法（`"1."` 等价于 `1`）。`from_unit`/`to_unit` 为 16 个枚举：`bit`、`Kibit`、`Mibit`、`Gibit`、`Tibit`、`B`、`KiB`、`MiB`、`GiB`、`TiB`、`PiB`、`KB`、`MB`、`GB`、`TB`、`PB`。`bit=1` 位，`B=8` 位；`Kibit=1024 bit`、`KiB=1024 B` 等二进制单位按 1024 递推，`KB=1000 B`、`MB=1000 KB` 等十进制单位按 1000 递推，`PiB`/`PB` 同规则。使用 `decimal.Decimal`（内部上下文精度 400）精确计算，`result` 最多保留 28 位有效数字并去尾零（`ROUND_HALF_EVEN`，含平局 KAT 锁定），`bits`/`bytes` 为以 bit/B 为单位的精确字符串（固定小数写法、不用科学计数法）。负数返回 `negative_number`，非法十进制返回 `invalid_decimal`。

### 文本分析组（`text`）

除 `text.diff` 接收 `old` 和 `new` 外，均接收 `text`。文本参数默认空字符串。按行处理使用 `str.splitlines()`：空文本为 0 行，CRLF 为一个行界，保留空行，末尾的换行符不额外产生一行。

- `text.stats`：返回总字符数、词数、行数（`characters`、`words`、`lines`），以及带 `chinese_`、`english_` 前缀的各三项。总字符按 Unicode 码点计，含空白、标点和换行。中文以单个汉字为一个词，不做词典分词；英文以连续的 A–Z、a–z 为词，允许词内直撇号或弯撇号，英文字符只计字母。混排行分别计入两种语言，纯数字或标点行只计入总行数。
- `text.frequency`：沿用统计的分词规则，返回词到次数的映射，按次数降序，同频按首次出现顺序。英文默认转小写合并，`case_sensitive=true` 时区分大小写。
- `text.dedup`：`mode=line`（默认）按行去重，`character` 按字符去重。精确匹配，保留首次出现的内容和顺序。
- `text.sort`：`mode=line`（默认）按行字典序，`character` 按全文字符码点排序（含空白和换行），`length` 按行长度稳定排序。默认升序，`reverse=true` 降序。按行去重和排序使用输入中第一个换行符的格式，保留末尾换行；最后一行为空行时也补上行界以保留该行。
- `text.case`：`mode` 可选 `upper`（默认）、`lower`、`title`、`capitalize`、`swapcase`，采用 Python 字符串的 Unicode 大小写规则。
- `text.diff`：逐行比较 `old` 和 `new`，忽略行结束符差异，保留行内空白。每条记录包含原行内容 `text` 和操作 `op`：`added`（新增）、`deleted`（删除）、`unchanged`（未变）。先排除只存在于一侧的行，再用手写的滚动行动态规划和分治法求最长公共子序列（LCS）。在相邻未变行之间先列删除再列新增；不调用外部命令或差异库。

### 正则测试器（`text.regex`）

`pattern` 必填，使用 Python `re` 语法，可在表达式开头使用 `(?im)` 等内联标志。`text` 和 `replacement` 默认空字符串。替换模板支持 `\1` 和 `\g<name>` 等分组引用；留空表示预览删除所有匹配项。无匹配时预览保留原文。

- 返回 `matched`、`count`、`matches` 和 `replacement_preview`。`matches` 按顺序列出全部非重叠匹配，包括零宽匹配。每项含 `text`、从零开始的 Unicode 码点位置 `start`（含）和 `end`（不含）、按编号排列的 `groups`、按名称索引的 `named_groups`。未参与匹配的分组为 `null`。
- 每次请求用当前 Python 解释器启动独立的 `_regex_worker.py`，仅通过标准输入输出传递 JSON，不将用户输入放入命令行。Windows 和 POSIX 使用同一套 `subprocess.run` 超时机制。编译、匹配和替换共用 1 秒时限；超时终止并回收子进程，返回 `regex_timeout`，绝不在服务进程中重试。
- 输入合计最多 1,048,576 个字符。子进程限制匹配记录与替换展开的大小，超限返回 `regex_result_too_large`，不返回截断结果。表达式和替换模板错误分别返回 `invalid_regex` 和 `invalid_regex_replacement`。

### 数据格式组（`format`）

三个工具均接收必填参数 `text`。格式化和转换返回文本，中文直接输出。为避免深层缩进或重复列名造成输出膨胀，单次文本输出上限为 33,554,432 个字符，超限返回 `format_output_too_large`，不截断结果。

- `format.json`：`mode=format`（默认）按两空格缩进，`minify` 压缩，`validate` 校验成功时返回 `{"valid": true}`。用显式栈处理容器，只用标准库解码标量，不改变进程递归上限。保留键顺序、重复键和原始数字写法，拒绝 NaN、Infinity 和 -Infinity。语法错误返回 `invalid_json` 并标出行列。
- `format.xml`：两空格缩进，保留声明、注释、命名空间、混合文本、CDATA 和 `xml:space="preserve"` 内容。拒绝 DOCTYPE 声明，不加载外部实体。语法错误返回 `invalid_xml` 并标出行列。
- `format.csv_json`：`mode=csv_to_json`（默认）读取带表头的 CSV，允许开头的 UTF-8 BOM，忽略空白记录行，列名不能为空或重复，行宽须一致。输出 JSON 对象数组，单元格保持字符串，保留前导零。标准库 `csv` 按记录读写，保留引号内逗号、双引号和跨行内容。
- `format.csv_json` 的 `mode=json_to_csv` 接受扁平对象数组，按键首次出现顺序输出表头，每条记录以 CRLF 结束。字段缺失或为 `null` 时留空，布尔值写为 `true` 或 `false`，拒绝嵌套单元格及对象内重复键。空数组输出空文本，仅有表头的 CSV 转为 `[]`。

### 时间工具组（`time`）

日期输入为 `YYYY-MM-DD`，可用空格或 `T` 追加 `HH:MM`、秒、1～3 位小数秒。显式 `Z` 或 `±HH:MM` 偏移优先于输入时区，输出日期时间均带偏移。时区支持 `UTC`、系统本地 `local`、固定偏移（如 `+05:45`、`UTC+8`）和本机 `zoneinfo` 可用的 IANA 名称。缺少对应地区数据时返回 `invalid_timezone`，不联网下载。无偏移的输入遇到夏令时跳过的时间返回 `nonexistent_time`，遇到重复时间取较早的一次。

- `time.timestamp`：`value` 为字符串。`mode=to_datetime`（默认）将整数 Unix 时间戳转为日期时间，`to_timestamp` 反向返回整数。`unit=seconds`（默认）或 `milliseconds`，`timezone=UTC`（默认）。用整数运算处理负值和毫秒，低于所选单位的部分向下取整。
- `time.date_diff`：`start`、`end` 接受与 `time.timestamp` 相同的日期时间格式，`timezone`（默认 `local`）经 `time/_shared.py` 的 `parse_zone`/`parse_datetime` 解析；显式偏移优先，日期-only 输入按所选时区解释，DST 跳时/重复沿用 `nonexistent_time` 语义。以 UTC 瞬时差计算。**取整层级（务必区分）**：`seconds` 为带符号整数秒（`total_microseconds // 1_000_000`，向下取整，负亚秒如 -0.75s 得 -1）；`milliseconds` 为带符号整数毫秒（`total_us // 1000`，亚毫秒向下取整）；`total_seconds` 是**精确总量**——整秒差值返回 `int`（如 `9000`），非整秒返回保留微秒精度的 `float`（`round(total_us / 1e6, 6)` 消浮点尾差，如 `0.75`/`-0.75`）；`total_milliseconds` 与 `milliseconds` 同值（毫秒总量，亚毫秒向下取整）。`direction` 为 `forward`/`backward`/`equal`，`days` 为带符号整日；`breakdown` 是按绝对值分解的非负 `days/hours/minutes/seconds`，**只含整秒分量、不含毫秒**，其按秒加权和等于 `abs(seconds)`（floor 秒），**不等于精确总时长**；`breakdown_signed` 同号，加权和等于 `seconds`（多组正负固定用例锁定）。精确总时长请使用 `total_seconds`/`total_milliseconds`。另给 `start_iso`/`end_iso`（UTC `isoformat()`，原始 HTTP 响应体为 `+00:00`，前端/测试不得经 `datetime` 反序列化后再断言偏移）。错误复用 `invalid_datetime`、`invalid_timezone`、`nonexistent_time`、`time_out_of_range`。
- `time.timezone`：将 `value` 从 `from_tz`（默认 `UTC`）换算到 `to_tz`（默认 `local`），保留非零毫秒。
- `time.cron`：`expression` 为五段数字表达式（分、时、日、月、星期），最多 512 字符。`timezone` 默认 `local`，`start` 留空取当前时间。返回严格晚于起点的 5 个触发时间字符串，不执行任务。按日期匹配后仅展开候选时分，跳过不存在的时间，重复时间按实际先后列出两次。在一个公历 400 年周期或日期上限内不足 5 次时返回 `cron_no_match`。
- 支持 `*`、数值、闭区间、逗号列表及 `*/n`、`a-b/n` 正整数步长。星期日可写 0 或 7。日与星期都不含 `*` 时匹配任一项即可，否则两项均需满足。例如 `*/15 * * * *` 每刻钟触发，`0 9 * * 1-5` 每周一至周五 09:00 触发。

### 网络工具组（`network`）

- `network.cidr`：输入 IPv4 或 IPv6 的 IP/CIDR，返回输入地址、前缀、网络地址、掩码、IPv4 广播地址、可用主机数和首尾范围。IPv4 传统上排除网络地址和广播地址，IPv6 没有广播地址。
- `network.url`：用 `urllib.parse.urlsplit` 解析 `url`。`scheme` 必须非空且匹配 `^[a-zA-Z][a-zA-Z0-9+.-]*$`；`http/https/ftp/ws/wss` 必须有 `hostname`，否则 `invalid_url`；`urlsplit` 或 `.hostname/.port/.username/.password` 访问抛出的 `ValueError`（非法 IPv6、端口非数字等）同样转为 `invalid_url`。**百分号编码收紧校验（F-M2）**：解析前对 `netloc`（含 userinfo）、`path`、`query`、`fragment` 逐个组件先做转义语法检查（每个 `%` 后必须是两位十六进制，`%zz`/`a%2`/裸 `%` 拒绝），再用 `unquote_to_bytes(...).decode("utf-8")` 做严格 UTF-8 校验（孤立 `%E4` 等拒绝）；合法 `%20`、`%E4%B8%AD`（中）正常通过，校验在 `parse_qsl`/`unquote` 之前完成，不重复解码。返回 `scheme`、`username`、`password_present`（**永不返回密码明文**；空密码 `user:@host` 为 `true`，无 userinfo 才为 `false`）、`hostname`、`port`、原始 `path`、`path_decoded`、`query`、`fragment`（原始百分号文本）、`query_params`（`parse_qsl(keep_blank_values=True)`，保留重复键与顺序，键值均为解码后字符串）和 `is_https`。支持合法 IPv6 字面量（如 `http://[2001:db8::1]:8080/`）；密码含 `@`/`:` 等特殊字符时必须百分号编码（如 `p%40ss%3Aword`），结果仍只回显布尔。非 http 方案（如 `mailto:`）允许无主机名。
- `network.tcp`：只探测一个 TCP 端口，返回 `open`、状态和毫秒延迟；拒绝连接、超时和不可达是结构化的关闭结果，主机名解析失败返回 `dns_not_found`。
- `network.dns`：使用本机解析器查询主机名，返回去重后的 IPv4/IPv6 地址列表；解析失败返回 `dns_not_found`，不下载或缓存外部数据。
- `network.http`：只发起 GET 并返回最终 URL、状态码、原因和响应头，不读取或返回响应体。支持 HTTP/HTTPS，非 2xx 状态也作为成功探测结果返回；连接失败和超时返回结构化错误。

### 内置解释器组（`interpreter`）

- `interpreter.expression`：使用白名单递归下降解析器，支持整数/浮点数、变量赋值、`+ - * / % **`、一元正负号、括号、分号/换行分隔语句，以及 `abs`、`sqrt`、`sin`、`cos`、`tan`、`log`、`min`、`max`、`pow`、`round` 和 `pi`/`e`。不调用 Python `eval`，返回最终结果、变量表和实际步数。
- `interpreter.brainfuck`：支持标准 `><+-.,[]` 指令，忽略其他字符作为注释，字节单元按 0～255 循环，磁带按需扩展。返回输出、步数、指针位置和已消费输入字节数。
- `interpreter.lisp`：`program` 接收一个或多个前缀表达式，分号至行末为注释。支持带符号十进制整数、`+ - * / %`（除法向下取整）和 `= < <= > >=`（返回 1 或 0）。`if` 以 0 为假，只求值选中的分支。`define` 可绑定值或使用函数定义简写，`lambda` 按词法作用域捕获环境，支持递归和尾调用。每次运行使用独立环境，返回最后的 `result`（函数显示为 `<procedure>`）和 `steps`。整数最多 1,000 位，语法嵌套和非尾求值深度上限为 256。
- `interpreter.stack_vm`：先把 `program` 汇编成指令列表，再从空栈和第 0 条指令开始执行。返回 `instructions`、逐行输出 `output`、从栈底到栈顶的 `stack` 和实际执行步数 `steps`。
- 四个解释器的程序长度上限均为 1,048,576 个字符。`step_limit` 最大为 10,000,000，表达式求值器默认 10,000，其他三个默认 100,000。超限返回 `interpreter_step_limit`。

#### 栈式虚拟机与汇编器

每行最多一条指令，指令名不区分大小写，分号至行末为注释。标签以冒号结尾，可单独占行或写在指令前，名称匹配 `[A-Za-z_][A-Za-z0-9_]*`，区分大小写。汇编器先记录标签，再将前向和后向引用替换为从 0 开始的指令下标。每条指令保留源行号 `line`（从 1 开始）、`opcode` 和 `operand`（无操作数时为 `null`）。

| 指令 | 执行效果 |
| --- | --- |
| `push 整数`、`pop`、`dup` | 分别压入十进制整数、丢弃栈顶、复制栈顶 |
| `add`、`sub` | 先弹出右操作数，再弹出左操作数，将和或左减右的差压栈 |
| `jmp 标签`、`jz 标签` | 前者直接跳转；后者弹出栈顶，仅当其为零时跳转 |
| `print` | 弹出栈顶，输出十进制数和一个换行符 |
| `halt` | 立即停止，计入步数；顺序执行到列表末尾也会停止 |

整数范围为有符号 64 位，溢出报错。程序最多 65,536 条指令，栈最多 65,536 项，输出最多 1,048,576 个字符。`tests/fixtures/print_1_to_5.asm` 使用 `jmp` 回到循环起点、`jz` 跳到出口，覆盖全部九条指令。

## 5. 本地网页与双语

| 请求 | 行为 |
| --- | --- |
| `GET /` 与 `GET /?profile=<id>` | 从注册表渲染可折叠的双语工具目录和各工具的参数控件；`profile` 选择专业视角（缺省/general 为经典全景），SSR 深链可分享、无 JS 可用；未知/空/重复 profile 返回 400 双语 HTML 错误页（不静默回退）。没有有效工具 ID 时展示引导，选择后显示对应表单与结果区；任何视角都全量渲染 59 个 fieldset |
| `GET /api/tools` | 按登记顺序返回 JSON 数组，每项含 `id`、`group`、`group_name`、`name`、`name_zh`、`name_en` 和 `params`（含本地化标签与枚举选项）；结构与内容不随视角变化，不含 profile 字段 |
| `GET /api/profiles` | 裸数组返回 5 个视角（按 `order`），元素恰 7 键：`id/name_zh/name_en/description_zh/description_en/order/default` |
| `GET /api/catalog?profile=<id>&lang=<zh-CN\|en>` | 返回视角 catalog：`profile` 元数据、`groups[{id,name,collapsed,badge,icon,tools}]`、`hidden[]`、`all[59]`（注册表顺序，含 hidden）、`quick[]`；工具元数据与 `/api/tools` 同一序列化函数且逐对象相等。未知/空/重复 profile → 400 标准信封 `invalid_profile`（双语、无占位符）；非法/重复 `lang` 不 400，回退 `Accept-Language`；缺省 profile=general |
| `POST /api/run` | 提交 UTF-8 的 `application/json` 对象 `{"tool":"encoding.base64","args":{"text":"中文"}}`，只调用 `registry.run`；成功返回 `{"ok":true,"result":"5Lit5paH"}`，失败返回 `{"ok":false,"error":{"code":"…","message":"…"}}`。允许顶层可选 `profile` 键但完全忽略其值；`args.profile` 仍按 `unknown_parameter` 拒绝；其余未知顶层键仍为 `invalid_request` |
| `GET /static/app.css`、`GET /static/app.js`、`GET /static/jsonloss.js`、`GET /static/favicon.svg` | 只返回包内指定文件（`jsonloss.js` 为 `text/javascript`，`favicon.svg` 为 `image/svg+xml`，均附加 `; charset=utf-8`），不开放目录浏览 |
| `GET /builder`、`GET /builder/`、`/api/builder/*`、`/static/builder.{js,css}` | 代码工坊独立子系统路由；非回环监听一律 `403 builder_disabled`，`builder=None` 时 `404 not_found`，详见 §6 |

页面语言优先级为显式 `?lang=zh-CN` 或 `?lang=en`、用户保存的选择、浏览器语言。首次访问不写入偏好。点击语言链接时，浏览器只把目标语言存入 `localStorage` 的 `toolbox.lang`，在 URL 片段中保留工具 ID（如 `/?lang=en#encoding.base64`），不保留输入和结果。重新打开不带 `lang` 的首页时，若已保存的偏好与服务端渲染语言不同，页面用 `location.replace` 转到对应的语言链接。存储不可用时仍可通过链接切换和刷新。浏览器按协议、主机和端口隔离存储，跨次启动要复用偏好请使用固定端口。

服务端按请求选择语言：`lang` 优先于 `Accept-Language`，后者按权重匹配 `zh` 和 `en` 及其地区变体，无匹配时回退中文。无效或重复的 `lang` 返回 400。HTML 和 JSON 响应用 `Content-Language` 标明语言。目录和表单使用注册表从 `name_zh` / `name_en` 选出的名称。表单关闭浏览器原生校验弹窗，提交时显式携带页面语言，参数、工具和 HTTP 错误均按该请求的语言返回，错误码不翻译。公共消息通过 `translate(key, lang)` 查找，缺失时回退到中文，再回退到消息键。

搜索在浏览器本地匹配中文名、英文名和 ID。查询非空时，零匹配分组显式 `group.open = false`（含原本展开的分组），有匹配的分组展开；查询为空时恢复各分组搜索前的 `wasOpen` 展开状态（`app_filter.test.mjs` 以 vm + DOM 桩锁定该行为）。页面显示并复制成功返回的 `result` 的 JSON，错误用红框显示 `code` 和 `message`。耗时由浏览器测量，含请求往返和响应解析，不修改 HTTP 或注册表协议。

**secret 字段的前端行为。** 服务端对 `type=="secret"` 的参数渲染 `<span class="secret-field"><input type="password" name="…" required autocomplete="off"><button type="button" class="secret-toggle" data-toggle-secret aria-pressed="false" aria-label data-show-label data-hide-label>…</button></span>`（保留既有 `name/id/label` 结构，按钮文案与 `aria-label` 随语言切换，无内联事件、无外链、无第三方库；点击事件由 `app.js` 在 `document` 上做事件委托，切换 `input.type`、`aria-pressed` 与文案）。提交循环在构造 `args` 时即捕获密码值，但**不再立即清空输入框**；仅当响应信封 `ok:true` 后调用 `clearSecretsAfterResponse(data, active)` 清空当前表单内所有 `input[type=password]` 并把显隐按钮复位为“隐藏态”——**`ok:true` 同时覆盖 HTTP 200 的业务 false（`data.result.valid=false`/`match=false`，N-6 裁定的安全保守策略：错误口令/验证码也立即清空，避免残留与旁观）**；`ok:false`（含 HTTP 错误信封）与网络异常 `catch` 分支均保留输入以便修正；切换工具面板时 `form.reset()` 后同样复位。显隐按钮无 `name`，提交循环跳过 `button/submit` 与无 `name` 控件，不会以空键触发 `unknown_parameter`。secret 不写入 `localStorage`/`sessionStorage`、不进入 URL query、不写入日志或错误 details，前端也不把请求体写入 DOM；`tests/js/secret_clear.test.mjs` 以 vm + DOM 桩锁定清空/保留两分支、显隐委托与“构造 args 循环内不清空、成功分支才调用”的源码守卫。

**无损 JSON 与下载。** `app.js` 不使用 `response.json()`/`JSON.parse`，而是先 `await response.text()` 再调用 `window.ToolboxJSON.parseLossless`（`static/jsonloss.js`，普通脚本而非 ES module，兼容 `file://` 与旧浏览器；UMD 外壳同时支持 Node `require`）。手写递归下降解析器对安全整数（`Number.isSafeInteger`）输出 `number`，超出范围的整数 token（含负号、含 i64 极值与千位大整数）输出 `BigInt`，小数/指数仍按 `double` 解析，字符串内的数字不做特殊处理；`stringifyLossless(value, 2)` 以两空格缩进输出，`BigInt` 裸 token 不加引号，中文不转义，`undefined`/函数/Symbol 按 `JSON.stringify` 语义在对象中省略、数组中为 `null`。展示、复制与下载统一使用 `stringifyLossless`，HTTP 响应信封与服务端 JSON 逐字输出均不改变。结果区头部的“下载结果”按钮与“复制结果”并列，仅在成功响应后启用，点击把当前结果文本以 `application/json;charset=utf-8` Blob 下载为 `toolbox-<当前工具ID>.json`，使用临时 `<a download>` 与 `URL.revokeObjectURL`，反馈写入 `#copy-status`（`web.download`/`web.downloaded`/`web.download_failed` 三键双语）；失败响应与重置时按钮禁用。

首页展示每组首个工具的快捷链接，不另建工具清单。侧栏各组默认收起，选中工具时打开所在组。在输入控件外可按 `/` 聚焦搜索。宽屏并排展示参数和结果；宽度不超过 `68rem` 时改为上下排列，`52rem` 及以下把同一侧栏移入原生 `dialog`，可通过菜单按钮打开、选择工具或按 `Esc` 关闭。快捷入口随宽度由三列变两列，`36rem` 及以下变为单列。

主题颜色集中定义于 `app.css` 的 `:root` 和 `:root[data-theme="dark"]`。页面默认跟随系统 `prefers-color-scheme`；点击主题按钮时仅更新根元素主题和 `localStorage` 的 `toolbox.theme`，存储不可用时仍可在当前页面切换。界面图标为模板内联 SVG；站点图标为自包含的 `static/favicon.svg`（与页眉图标同风格，纯本地无外链），由 `<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">` 引用。正文和代码使用系统字体。长 JSON 自动折行，在结果区内滚动。

Web 层统一处理以下边界：

- 校验 `Host` 和请求携带的 `Origin`，不符返回 `403`。读取前检查 `Content-Length`，上限 1 MiB（`MAX_BODY`），拒绝重复 JSON 字段。**体积分层（F-N1）**：HTTP 层 1 MiB body 上限先于 `encoding.jwt` 工具的 1,048,576 字符阈值生效——超过 1 MiB 的请求在 JSON 解析与工具执行之前即得 `413 request_too_large`；`jwt_input_too_large` 仅在注册表/CLI 等绕过 HTTP body 限制的调用路径可达（`test_web.py` 锁定 413，`test_base64url_jwt.py` 锁定工具层阈值）。**413 前有界排空（复审 R1/N6）**：判定超限后、发送 413 响应前，服务端以 64 KiB（`DRAIN_CHUNK`）分块读取并丢弃最多 `DRAIN_LIMIT = MAX_BODY + 256 KiB` 字节，复用 handler 的 10 秒 socket 超时，不写日志、不缓存 body（内存占用恒定），以降低客户端整包发送时“服务端未读即关连接”导致的 RST（WinError 10053 / `ConnectionAbortedError`）概率；排空未完成（声明长度远超上限，或慢客户端超时/提前断连）时仍发送同一 413 信封并置 `close_connection=True` 关闭连接，best-effort 下超大 body 客户端仍可能收到连接重置，应按网络错误处理。未超限路径的读取与校验行为完全不变；413 的状态码、信封、Content-Type/Content-Language 与全部安全头/CSP 逐字不变。
- 模板数据通过 `html.escape` 转义，浏览器用 `textContent` 显示结果和错误。未知工具或路径返回 `404`，无效输入返回 `400`，请求过大返回 `413`，未预期异常（含被收敛的 `SystemExit`）返回通用 `500 internal_error`，不暴露堆栈。
- 响应统一携带安全头：`Cache-Control: no-store`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`，以及逐字固定的 `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`（本波不新增 `object-src`；未声明时回退到 `default-src 'self'`，当前页面无插件/对象资源，等效禁止外部对象）。`Server` 头由 `_Handler.version_string()` 固定返回 `Toolbox`，不暴露 `BaseHTTPRequestHandler`/Python 版本指纹。应用不落盘保存输入或结果，也不将其写入日志。静态资源按固定路由返回，不把请求路径直接映射为本机文件名。

### 专业视角投影层（`toolbox/perspectives/`，Phase 2 事项 2）

**定位与依赖方向。** 投影层把同一个 `ToolRegistry` 投影成 5 个角色视角（general/student/frontend/ops/security），只依赖 `core.registry.tool_metadata`、`core.registry.ToolRegistry` 与 `i18n`；不得 import `web`，`core/` 也不得反向 import `perspectives`（`test_perspectives.py` 以 import 语句正则守卫）。`profile` 是查询/视图概念：不进 `ToolSpec`、不进工具执行、不进 `/api/run` 的 `args`；`POST /api/run` 顶层允许可选 `profile` 键但服务端完全忽略其值（含非字符串），`args.profile` 由 core 绑定层拒绝为 `unknown_parameter`。

**数据来源。** `general` 由 `general_profile(registry)` 按注册表 canonical group 顺序代码生成（`order=0`、`default=true`、10 组、quick=每组首工具、hidden 为空），磁盘上没有 `general.json`，保证与注册表零漂移；其余 4 个视角为 `profiles/{student,frontend,ops,security}.json`（`schema_version=1`，`order=10/20/30/40`），`load_profiles()` 自动发现 `*.json`、校验并按 order 排序。每个 JSON 必须把全部 59 个工具显式分配到 `groups[].tools` 或 `hidden[]`（恰好一次、无未知 ID、无重复、hidden 与 group 不相交、quick 合法非 hidden）；`unlisted_group`（`*-more`，默认折叠）只是未来新工具的安全网——`build_catalog` 把未分配工具按注册表顺序自动收纳，已交付 4 个 JSON 由测试锁定不允许实际触发兜底。JSON 损坏/schema/覆盖错误在开发期 fail-loud（带文件名与行列号）；服务启动期捕获后向 stderr 记录并回退仅 general，不影响 `/api/tools` 与 `/api/run`。

**组级折叠与 hidden 两个维度。** v1 只有组级 `collapsed`，没有工具级折叠：student 全显、8 组全部 `collapsed:false`、无 hidden（教学红线）；frontend/ops/security 的主组全部展开，各只有一个 `collapsed:true` 的 `*-advanced`「进阶与实验」组，其成员是 triage §5.4「（收）」工具与全局 12 个进阶保留 ID 的并集再剔除本视角 hidden；hidden 工具（frontend 5、ops 6、security 1、student/general 0）不进任何 group（含折叠组），但仍在 catalog `all[]` 与搜索索引中。各视角完整组→工具 ID 清单与归并判断见 [`docs/PERSPECTIVES.md`](docs/PERSPECTIVES.md) §3、§9.1。

**catalog 与 API。** `build_catalog(registry, profile_id, lang, profiles)` 输出 `{profile(9 键含本地化 name/description), groups[{id,name,collapsed,badge,icon,tools}], hidden[], all[59], quick[]}`；工具元数据复用 `core.registry.tool_metadata`，与 `/api/tools` 逐对象相等。`GET /api/profiles` 返回裸数组（元素恰 7 个公开字段，按 order）；`GET /api/catalog` 的非法/空/重复 `profile` 返回 400 标准信封 `invalid_profile`（双语、消息无占位符），非法/重复 `lang` 不 400 而回退 `Accept-Language`，缺省 profile=general。SSR `GET /?profile=<id>` 无 JS 可用、可分享深链：合法视角渲染对应导航/快捷且始终全量输出 59 个 fieldset；未知/空/重复 profile 返回 **400 `text/html` 双语错误页**（`render_profile_error`，不静默回退）；语言锚点 href 对非 general 保留 `&profile=`，general 保持经典无 profile URL。

**前端控制器（`web/static/app.js`）。** 侧栏 `#profile-switch` 选项由服务端渲染；初始优先级 URL `?profile=`（SSR 已渲染）→ `localStorage["toolbox.profile"]`（try/catch 禁用存储）→ general，非法值逐级回退。切换时 `AbortController` 中止旧 catalog 请求防竞态，成功后只 `replaceChildren` 重建 `#nav-groups` 与 `.shortcuts`，保留选中工具、表单（含 secret 既有清空语义）与结果区，不整页刷新；同步 `localStorage.toolbox.profile` 与 `history.replaceState`（保留 `lang` 与 `#tool-id` hash）。搜索索引 `all[]`：hidden 命中在 `#hidden-results` 显示并带「不在当前视角分类」徽标；`#id` 直达 hidden 工具时显示 `#profile-notice` 双语提示条，「查看全部工具」按钮切到 general。全部 DOM 构建走 `createElement`/`createElementNS`/`textContent`，无 `innerHTML` sink；secret 不写入 storage/URL/DOM；不做 sessionStorage 草稿恢复。纯函数挂 `window.ToolboxProfiles` 供 node vm 测试。

**安全与 CSP。** 新路由与旧路由共用 `_handle` 安全头（CSP 字符串逐字不变，无内联脚本/样式）、`_valid_origin` Host/Origin 校验、`MAX_BODY` 1 MiB 与 413 有界排空；`/api/catalog`、`/api/profiles`、`/?profile=` 均不记录输入。

### 原生加速 sidecar（可选，Phase 2 事项 3）

**定位与依赖方向。** `toolbox/native/` 是一个零第三方 crate 的 Rust 单二进制 JSON Lines sidecar（`toolbox-native`，源码 `src/{main,json,diff,vm,text}.rs`），为 `text.diff`、`interpreter.stack_vm`、`text.stats`、`text.frequency` 四个热点提供可选加速。**Python 标准库实现始终是权威实现与静默回退**：`text/diff.py`、`interpreter/stack_vm.py`、`text/stats.py`、`text/frequency.py` 内保留完整 `_run_python`（stats/frequency 经长度门控调用），阈值满足时才经 `toolbox/tools/_native.py` 尝试 sidecar，任何不可用/协议失败/未知错误码都回退 Python，用户结果（含错误 `code`/`field`/`details` 与双语 message）逐 dict 一致。`core/` 不得导入 `_native`（`tests/test_native_parity.py` 以源码扫描守卫）；桥只位于 `tools/` 层，`/api/tools` 的 7 键 schema、59 工具总数、HTTP 信封与 CSP/安全头均不因本层改变，native 状态只写服务端 stderr，不进任何响应。完整基准数字、阈值依据、协议与构建步骤见 [`docs/RUST_PLAN.md`](docs/RUST_PLAN.md)。

**协议摘要。** stdin/stdout 逐行 JSON：请求 `{"id","tool","params"}`，成功 `{"id","ok":true,"data"}`，失败 `{"id","ok":false,"error":{"code","field"?,"details"?}}`（**不含本地化 message**，文案由 Python locale 渲染；错误码复用既有 `error.*` 模板，VM 白名单 13 码）。坏 JSON/缺 `tool` 回 `id:null` 的 `invalid_request` 并继续服务；未知 tool 回 `unknown_tool`（保留 id）；单行 panic 经 `catch_unwind` 隔离为 `internal_error`，进程不退出；请求行 16 MiB 有界读取。sidecar 不监听网络、不读写业务文件、不读 secret 环境变量，stdout 仅协议行。

**桥接生命周期。** 发现顺序：`TOOLBOX_NATIVE_BIN` → `toolbox/native/bin/<triple>/` → `toolbox/native/target/<triple>/release/` → `target/release/` → PATH（Windows x86_64 gnu 优先于 msvc）。单例长连接 + 后台读线程 + `queue.Queue` + `RLock` 按 id 配对；默认超时 5 s（`TOOLBOX_NATIVE_TIMEOUT` 钳制 1–60 s），超时/死亡/非法信封/id 不匹配/缺 data 立即 `kill()`+`wait()` 回收并进程内熔断，`TOOLBOX_NATIVE_RESTART=1` 可手动恢复；`atexit` 注册 `shutdown()` 防孤儿。`TOOLBOX_NO_NATIVE=1`（`1/true/yes/on`）与 CLI `--no-native`（`toolbox/__main__.py`，英文帮助不进 locale）完全不拉起进程。桥日志仅英文类别级信息（工具名/耗时/错误类别），禁止记录 params。

**阈值（实测锁定，测试断言低于阈值不调桥）。** `text.diff` 为双门：old+new 总字符 ≥ 16 KiB（Unicode 码点）**且**共享行过滤后经公共前后缀裁剪的中段 LCS 规模 `mid_old × mid_new ≥ 20000`（结构门：前缀主导型重复输入裁剪后 cells=0，即使 129K 字符也走 Python，避免 IPC/JSON 地板导致的 0.26× 负向；硬形态 cells ≥ 70,740 才放行）；`interpreter.stack_vm`：`step_limit ≥ 100000` 或程序文本 ≥ 16 KiB（`step_limit` 是执行前唯一可得的工作量代理；高 cap 小工作量程序过桥仅多约 0.06–0.09 ms，见 RUST_PLAN §4.2）。本机基准：diff 76 KiB/1.2 MiB 混合档约 11×/14×，VM 百万/千万步约 48×；小输入存在 IPC 负向开销，故阈值以下直接 Python。`text.stats`/`text.frequency` 各自 `NATIVE_MIN_CHARS = 16 * 1024`（按原始 `text` 的 Unicode 码点 `len()`，非 UTF-8 字节、非分词后长度；测试锁定 16383/16384/16385 码点上下沿）；frequency 大小写不敏感时另过恰好 75 个码点的 Unicode lower 版本漂移风险表（`_NATIVE_LOWER_RISK_RANGES`，命中即回退 Python；`case_sensitive=True` 跳过），15 万键宽词表（约 2 MB JSON 响应）的序列化/传输负向留待 distinct-key 数与响应字节 cardinality 门控。

**构建与分发。** Windows 官方路线为 gnu target（2026-12-28 用户拍板放弃 MSVC：不装 VS Build Tools、不做 msvc 构建/parity/DLL 对比；`_native.py` 的 msvc triple 候选保留为零成本前向兼容，测试不依赖其存在）：`rustup toolchain install stable-x86_64-pc-windows-gnu` 后 `cargo +stable-x86_64-pc-windows-gnu build --release --target x86_64-pc-windows-gnu`；`.cargo/config.toml` 对该 target 加 `-C link-arg=-static`。续作批次加入 `text.rs` 后实测产物 **415,744 字节（406.0 KiB）**（早期 diff/vm 双热点版本为 399,360 字节），`objdump -p` 导入表仅 KERNEL32/ntdll/bcryptprimitives 与系统 UCRT API set（Win10+ 内置），无 MinGW 运行时 DLL。`toolbox/native/target/`、`toolbox/native/bin/` 已 gitignore，二进制不入库；Linux/macOS 不提供预编译二进制，无二进制时全平台静默 Python 回退（vm 三解释器回归只验回退路径）；`.github/workflows/ci.yml` 在 ubuntu-latest/macos-latest 用宿主 gcc/clang 构建 host target 并运行真实 parity，windows-latest 作业不构建 MSVC，仅跑 Python/node 测试（真实二进制类自动 skip）；ubuntu 构建与 parity 已在同构 Ubuntu 22.04 vm 预验证（rustc 1.101.0，Python 3.10/3.11/3.12 均 540 OK），macOS 待首次 CI 实测。

## 6. 代码工坊 Builder Studio（独立子系统）

### 6.1 定位、依赖方向与“非 ToolSpec”理由

代码工坊提供“多文件项目 → 构建 → 运行 → 产物下载”的**有状态本地工作区**，与注册表驱动、单次无状态的 59 个工具本质不同，因此**刻意不实现 `ToolSpec`、不注册进 `BUILTIN_TOOLS`、不经过 `core/registry.py` 与 `/api/run`**：它不出现在 `/api/tools`、`/api/catalog`、视角投影与首页工具 fieldset 中，`len(tools)==59`、分组数 10 与全部既有契约测试保持不变。`toolbox/builder/` 包**不导入 `toolbox.web`，也不依赖 `toolbox.core`**（`builder/__init__.py` 仅再导出 service/sandbox/compiler 公共名），可被 Web 层与测试直接使用；Web 层只依赖 `BuilderService` 与 `BuilderError`（`web/server.py` 顶部导入）。

装配：`toolbox/__main__.py` 启动时无条件 `builder = BuilderService()` 并传入 `ToolboxServer(..., builder=builder)`；`ToolboxServer(builder=None)` 仅用于测试/裁剪部署，此时所有 `/builder*` 路由（含 `/static/builder.*`）统一 `404 not_found`。工坊调用外部 g++/python 子进程，与可选 Rust native sidecar（`toolbox/native/`、`_native.py`）完全无关。

### 6.2 模块职责与关键常量

| 模块 | 职责与关键事实 |
| --- | --- |
| `compiler.py` | `Toolchain` 数据类 + `detect_toolchain(force=False)`（进程内缓存，`reset_cache()` 供测试）。解析顺序：环境变量 `TOOLBOX_CXX`/`CXX`、`TOOLBOX_CC`/`CC`、`TOOLBOX_MAKE`/`MAKE` → `PATH`（`shutil.which`，Windows 自动补 `.exe`）→ 常见安装目录（Windows 含 `D:\mingw64\bin`、`C:\Program Files\mingw-w64\*\mingw64\bin` 等 glob）。`_classify_cxx` 区分 gcc/clang/msvc/unknown；**仅检测到 MSVC `cl.exe` 时把 `cxx`/`cxx_version` 清空（判定不可用）**，落实“Windows 统一 MinGW gnu、不做 MSVC parity”的拍板。make 先按名解析，再找与 cxx 同目录的 `mingw32-make`/`make`；`_run_version` 8s 超时、`CREATE_NO_WINDOW`（Windows），任何探测异常都收敛为“缺失”而不抛出。Python 解释器字段在 runner 运行期可回退 `sys.executable`。 |
| `project.py` | 上限：`MAX_FILES=200`、`MAX_FILE_BYTES=256 KiB`、`MAX_TOTAL_BYTES=4 MiB`、`MAX_NAME_LEN=180`、`MAX_SEGMENT_LEN=120`。`validate_files` 校验对象形状、非空、后缀白名单（C++ `.h/.hpp/.hxx/.c/.cc/.cpp/.cxx`，Python `.py`）、路径段长度、禁止 `..`/绝对路径/盘符/保留设备名/重复名/对象文件撞名；`sanitize_target` 清洗产物名（Windows 补 `.exe`）；`generate_makefile` 生成 **shell 无关**配方（`clean` 用 `ifeq ($(OS),Windows_NT)` 分 `del`/`rm`，白名单环境保留 `OS`/`COMSPEC`），`LDFLAGS ?=` 仅占位（静态运行时标志由 runner 经 make 命令行 `LDFLAGS=` 覆盖或 direct 链接参数注入，Makefile 不内嵌）；`build_source_zip` 打包源码与 Makefile。 |
| `store.py` | 会话根 `Path(tempfile.gettempdir())/"toolbox-builder"`（可注入 `root`）。每会话一个 `<root>/<sid>/`，`sid=secrets.token_urlsafe(12)` 且匹配 `^[A-Za-z0-9_-]{16,64}$`；`DEFAULT_TTL_SECONDS=24h`、`DEFAULT_MAX_SESSIONS=24`，`create_session` 先 `cleanup()` 删最旧会话；`Session` 持久化 `meta.json`；`artifact_path(sid,name)` 做目录穿越校验、只返回真实存在的常规文件；`RLock` + 每会话锁，保证并发安全。 |
| `sandbox.py` | 隔离后端与环境白名单，见 §6.4；`RunResult(returncode,stdout,stderr,timed_out,killed,truncated)`、`SandboxStatus(kind,enforced,network_blocked,filesystem_isolated,platform,detail,prefixes_granted)`。 |
| `runner.py` | `BUILD_TIMEOUT=180`；运行 `RUN_TIMEOUT_DEFAULT=10`、`MIN=1`、`MAX=30`（钳制）。`build_cpp` 支持 `backend=auto/make/direct`（make 不可用或失败回退 direct 编译+链接），`check_python` 先 `python -m py_compile <entry>`；`run_program` 执行已构建产物或 Python 入口，参数经 `split_args` 列表化（无 `shell=True`），stdin 以管道喂入；`toolchain_prefix_for_executable` 推断需授权的工具链前缀（如 `D:\mingw64\bin\g++.exe`→`D:\mingw64`，`python.exe`→其安装根），执行前 `ensure_prefix`。 |
| `service.py` | Web 门面 `BuilderService`（默认自建 `SessionStore`/`Sandbox`/`detect_toolchain()`）。`_exec_lock` 全局串行化构建/运行（本地单用户，避免共享 Job 与编译器并发风暴）。`build()` 顺序：kind 校验（400）→ `validate_files` → `_normalize_options` → `allow_weak`/`_confirm_weak`（403）→ 加锁建会话、写源码、生成 Makefile/zip、构建、列产物。`run()` 顺序：sid 存在（会话 404）→ timeout 解析（400）→ 弱隔离门禁（403）→ 加锁 → 产物存在性（404，留在门禁之后，未确认风险前不进入执行编排）→ 运行。`status()` 惰性 `sandbox.prepare()` 并返回 `toolchain/sandbox/limits`；`artifact()` 安全取文件并给 `content_type_for`。 |
| `errors.py` | 仅 `BuilderError(code,status=400,**params)` 与 `to_dict()`；错误码在各调用点抛出，Web 层翻译为 `error.builder_*` 词条。 |

**10 个错误码与 HTTP 状态**：`builder_invalid_request`(400)、`builder_invalid_files`(400，params `name/reason`)、`builder_invalid_options`(400，params `field/value`)、`builder_no_sources`(400)、`builder_no_compiler`(503，params `platform`)、`builder_session_not_found`(404)、`builder_artifact_not_found`(404，params `name`)、`builder_sandbox_confirmation_required`(403，params `kind/detail`)、`builder_disabled`(403，非回环)、`builder_toolchain_access`(503，params `prefix`)。

### 6.3 HTTP 路由、请求体与前端契约

- **页面/接口/静态**：`GET /builder`、`GET /builder/`（`render_builder_page(lang)` 服务端渲染外壳）；`GET /api/builder/toolchain|strings|sample?kind=cpp|python`；`POST /api/builder/build|run`；`GET /api/builder/artifact/<sid>/<name>`；`GET /static/builder.js|builder.css`（`BUILDER_STATIC_PATHS`）。`/api/builder/strings` 用 `prefixed_catalog(lang, ("builder.","error.builder_"))` 只下发工坊词条。
- **统一守卫 `_builder_guard`**（先于 body 读取与一切业务，含静态资源）：`server.builder is None`→404 `not_found`；`_is_loopback_address(server_address[0])` 为假（如 `--host 0.0.0.0`）→403 `builder_disabled`。因此非回环部署下工坊整体关闭，避免把本地代码执行能力暴露到局域网。
- **请求体**：`_read_builder_json` 强制 `Content-Type: application/json`、无 `Transfer-Encoding`、恰好一个纯数字 `Content-Length`；独立上限 `BUILDER_MAX_BODY=8 MiB`（区别于 `/api/run` 的 `MAX_BODY=1 MiB`），超限按 `BUILDER_DRAIN_LIMIT=8 MiB+256 KiB` 有界排空并 `close_connection=True`，回 413 `request_too_large`；JSON 经 `_unique_fields`（重复键拒绝）与 `_reject_constant`（`NaN/Infinity` 拒绝），非对象/解析失败→400 `invalid_request`。
- **错误信封**：`_error_builder` 输出 `{ok:false,error:{code,message,params}}`；`message` 取 `error.<code>` 双语模板后用安全 `str.format_map` 插值，缺占位符/类型错误时保留模板原文（`except (KeyError,IndexError,ValueError,TypeError): pass`），不向客户端回显堆栈。
- **产物下载**：`_builder_artifact` 对 `artifact/` 后路径 `unquote` 并按第一个 `/` 拆 `sid/name`，缺段→404；`service.artifact` 经 store 穿越校验后 `read_bytes()`；`Content-Disposition` 同时给 ASCII fallback `filename="..."`（非 ASCII 替换为 `_`、引号替换）与 RFC 5987 `filename*=UTF-8''<percent-encoded>`；二进制产物不追加 `charset`。
- **安全头/来源校验**：工坊路由与全站共用 `_valid_origin()`（单一 `Host` 且在 `{getsockname 地址, server.host}` 内，回环额外允许 `localhost`；无 `Origin` 或 `Origin` 等于该 Host）与 `_handle` 安全头；CSP 逐字保持 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`，工坊无内联脚本/样式、仅外链同源 `builder.js/css`，故无需放宽 CSP；另有 `X-Frame-Options: DENY`、`X-Content-Type-Options: nosniff`、`Cache-Control: no-store`。
- **前端**：`builder.html` 仅含 `$...` 占位符、无内联脚本/样式；`builder.js` 为 UMD（浏览器挂全局，Node 下 `module.exports` 暴露纯函数给 `tests/js/builder_state.test.mjs`），`builder.css` 独立；草稿键 `localStorage["toolbox.builder.draft.v1"]`（服务端不存源码草稿，仅会话工作区 TTL）；所有日志/文件名/错误只用 `textContent` 或文本节点，无 `innerHTML` sink；`app.js` 既有的 `localStorage.setItem` 计数不受影响（工坊使用独立键与独立文件）。双语词典当前中英各 **381** 个叶键且键集合/占位符一致（其中 `builder.*` 与 `error.builder_*` 共 76 个），由 `test_i18n.py` 强制 parity。首页顶栏 `#builder-entry` 链接 `/builder/`。

### 6.4 沙箱后端：选择、状态语义、降级与 ACE 清理

`SandboxStatus.kind ∈ {appcontainer-job, job-only, unshare, rlimit, sandbox-exec, none}`，并带 `enforced/network_blocked/filesystem_isolated/detail/prefixes_granted`，`GET /api/builder/toolchain` 与每次 build/run 响应都回传该状态，前端据此渲染强隔离/弱隔离横幅。`prepare()` 按平台分派（`_prepared` 幂等）：

- **Windows 首选 `appcontainer-job`（强隔离）**：`CreateAppContainerProfile`/`DeriveAppContainerSidFromAppContainerName` 创建/复用**机器级 profile `ToolboxBuilderSandbox`**（派生 SID 由系统生成，**代码不硬编码 SID**）；`STARTUPINFOEXW` + `PROC_THREAD_ATTRIBUTE_SECURITY_CAPABILITIES` 以**零 capability** 启动（无网络能力、低完整性）；Job Object 设 `KILL_ON_JOB_CLOSE | ACTIVE_PROCESS(64) | PROCESS_MEMORY(1024 MiB)`，超时或关闭时 `TerminateJobObject` 杀整个进程树；匿名管道 + 独立读线程与按实际 chunk 长度写的 feed 线程收集 stdout/stderr；`_build_env_block` 从白名单构造 Unicode 环境块并显式把 `TEMP/TMP` 指向工作区（AppContainer 运行时也可能重定向到 `%LOCALAPPDATA%\Packages\toolboxbuildersandbox\AC\Temp`，两处均可写，不覆盖系统重定向）。
- **Windows 降级 `job-only`**：AC profile/令牌/授权失败（安全软件拦截、策略限制等）时仅保留 Job 资源限额与进程树回收，`enforced=False, network_blocked=False, filesystem_isolated=False`，`detail` 记录原因；必须 `allow_weak=true` 显式确认，否则 `403 builder_sandbox_confirmation_required`，**绝不静默放行**。
- **工具链 ACE 授权 `ensure_prefix(prefix, probe_argv)`（仅 Windows）**：判定顺序为内存集合 → 沙箱根 `.granted-prefixes/<sha1(normcase(abspath(prefix)))[:16]>.ok` 标记 → 根 ACE 与沙箱内 `[exe, "--version"]` canary（约 20s）→ `icacls <prefix> /grant *<SID>:(OI)(CI)RX /T /C /Q`（`_icacls` 递归上限 1800s）。成功后写 `.ok` 标记；失败抛 `builder_toolchain_access`(503, `prefix`)。runner 在构建前对编译器前缀、运行 Python 前对 Python 安装前缀分别调用。该授权是**持久机器级变更**，产品只检测/复用、不擅自删除；清理命令：`icacls <prefix> /remove:g *<SID> /T /C`，并可用 `DeleteAppContainerProfile` 删除 `ToolboxBuilderSandbox`（开发期一次性探针 profile 若残留也应一并清理）。
- **Linux `unshare`（网络强隔离，文件系统按能力降级）**：`_unshare_probe` 先跑 `unshare --user --map-root-user --mount --net --pid --fork /bin/true` 判 `can_ns`，再在命名空间内尝试 `mount -o remount,ro /` 判 `fs_ro`。`_run_posix` 在 `kind=unshare` 时以 `unshare --user --map-root-user --mount --net --pid --fork sh -c <quoted>` 包裹（绑定挂载工作区为可写、尝试根 remount ro），否则直接运行；两种情况都 `start_new_session=True` 建新进程组，preexec 调 `_posix_rlimits(cpu_seconds)` 设置 `RLIMIT_CPU/RLIMIT_AS/RLIMIT_NOFILE(1024)`，超时 `os.killpg` 杀整组。`_posix_rlimits` 对所有异常 `except Exception: pass`（限额只是纵深防御，**不得因限额设置失败阻断启动**；曾因引用不存在的 `self.DEFAULT_TIMEOUT` 在 Linux preexec 阶段必抛 `AttributeError`，已改为模块级 `DEFAULT_TIMEOUT` 兜底并吞异常，Windows 走 `_run_windows` 不触发该路径，故 Windows 全绿而 Linux 首跑暴露）。
- **Linux 弱隔离的真实边界（必须如实对外）**：非特权用户命名空间里根分区超级块归初始用户命名空间所有，`mount -o remount,ro /` 通常失败，因此 `fs_ro=False`，状态为 `kind="unshare", enforced=False, network_blocked=True, filesystem_isolated=False`，`detail="unshare net/pid/user; fs still DAC-scoped"`：**网络命名空间是强隔离**（新 netns 仅 lo 且默认 down，外联默认被拒，已实测 `getent hosts github.com` 失败），**文件系统仅 DAC 范围**（映射 uid 下只能写其有权限的宿主路径），故仍需 `allow_weak` 显式确认。`unshare` 不存在时退化为 `kind="rlimit", enforced=False, network_blocked=False, filesystem_isolated=False`，同样要求确认。
- **macOS `sandbox-exec`（尽力实现，无真机）**：存在 `sandbox-exec` 时生成最小 SBPL（拒绝网络、可写路径限定工作区、工具链只读），代码置 `kind="sandbox-exec", enforced=True, network_blocked=True, filesystem_isolated=True`；不存在则退 `rlimit`（弱隔离）。**该后端与 darwin 链接参数仅完成代码和测试适配，尚未在 macOS 真机验证**；Apple clang/ld64 不支持 GNU 的 `-static-libgcc/-static-libstdc++`，主程序也不支持 `-static`，故 `runner.link_flags("darwin", static)` 返回 `[]`。
- **环境变量白名单 `sanitized_environ()`**：键名大写比较、保留原键名，仅保留运行必需项（`PATH/PATHEXT/COMSPEC/SystemRoot/SystemDrive/windir/OS/TEMP/TMP/TMPDIR/USERPROFILE/APPDATA/LOCALAPPDATA/PROGRAMDATA/PROGRAMFILES*/PROCESSOR_*` 等）；`*_KEY/*_TOKEN/*_SECRET/*_PASSWORD`、`HTTP_PROXY/HTTPS_PROXY/ALL_PROXY` 及其大写、`PYTHONPATH`、`PYTHONPYCACHEPREFIX`、`PIP_CACHE_DIR`、`CARGO_HOME` 等一律不继承。Python 运行时另注入 `PYTHONIOENCODING=utf-8`、`PYTHONUTF8=1`、`PYTHONNOUSERSITE=1`，运行期再加 `PYTHONDONTWRITEBYTECODE=1`。
- **输出与超时**：`OUTPUT_LIMIT=256 KiB`（stdout/stderr 合并，超长截断并置 `truncated`）；`Sandbox.run` 默认 `DEFAULT_TIMEOUT=60s`，runner 显式传构建 180s、运行 1–30s；超时杀进程树并置 `timed_out/killed`。

### 6.5 测试、skip 约定与跨平台口径

- **Python 三类共 57 项（2026-12-29 E2E 打磨后；原 56）**：`test_builder_project.py` 32 项（校验、Makefile、zip、store、产物穿越，无需编译器）；`test_builder_integration.py` 14 项（真实 g++/python 编译运行、超时、弱隔离门禁、沙箱状态、产物魔数/体积平台分支，以及新增的多文件全量 `py_compile` 检查，无工具链时 `skipUnless`）；`test_http_builder.py` 11 项（线程 HTTP 端到端：非回环 403、`builder=None` 404、8MiB 与 413 排空、sample/strings/toolchain、build/run/download、Host/Origin、“先 400 校验后 403 确认”的顺序）。
- **Node 9 项**：`tests/js/builder_state.test.mjs` 覆盖前端纯函数；`tests/js/index.js` 是**显式 `Promise.all([...])` 列表**（非目录自动发现），新增 `*.test.mjs` 必须手动登记，否则 `node --test tests/js` 不执行它。
- **可移植性约定**：二进制魔数按平台分支断言（Windows `MZ`/PE、Linux `\x7fELF`、macOS 四种 Mach-O 魔数），最小产物体积 Windows/Linux 取 100000 B、macOS 取 8192 B（Mach-O 头与符号表布局不同）；`test_toolchain_status` 用 `sys.platform` 而非硬编码 `win32`；HTTP harness 区分**监听地址** `bind_host` 与**连接地址**（绑 `0.0.0.0`/`::` 时客户端连 `127.0.0.1`/`::1`，避免 Windows `WinError 10049`）；弱隔离环境（Linux vm）不 skip 集成测试，而是断言“`enforced=False` + 未确认 403 + `allow_weak=true` 后真实执行”。
- **skip 与 native 的关系**：`test_http_native`/`test_native_parity` 的 3 个类级 skip（无 Rust sidecar 二进制）与工坊无关；Linux 未构建 host sidecar 时这 3 个类的 24 个真实 parity 方法不计入 `Ran`（类级 skip 仅计 3），构建出 host sidecar 后自动执行。
- **2026-12-29 门禁**：Windows 10/11 + Python 3.13 + MinGW-w64 gnu（GCC 16.1.0 / GNU Make 4.4.1）全量 `Ran 597 tests OK`（基线 540 + builder 57；2026-12-29 E2E 打磨后 +1 个多文件语法检查用例），`node --test tests/js` 47/47；vm Ubuntu 22.04（Python 3.10.12/3.11.13/3.12.11，g++ 11.4、Make 4.3、`unshare` util-linux）未构建 sidecar 时三版本均 `Ran 572 tests OK (skipped=3)`（旧基线 516 + builder 56；3 skip 为 native sidecar，且 24 个真实 parity 方法不计入 `Ran`），打磨前 builder 三模块在三版本各 56 项通过（当时新增 1 用例尚未同步，同日下午已补齐为 57 项，见句末对账）；用 rustc 1.101.0 构建 Linux host sidecar（`toolbox-native 0.1.0 x86_64-unknown-linux-gnu`，469,520 B，`TOOLBOX_NATIVE_BIN` 显式指定）后，三版本均 `Ran 596 tests OK`、**0 skip**，与 Windows 计数完全对齐，24 个用例差异确认为 sidecar 缺失而非平台专属测试。**【12:35 E2E 打磨后】Windows 已为 `Ran 597 tests OK`（+1）；【2026-12-29 下午 vm 对账完成】`git archive 062fc8d`（6,959,644 B，SHA256 `d18ef544f9e85d52ebb9ae88014b9b7971c331c92dd897d7d8d13e23074e3963`）同步至 vm 并复用既有 Linux sidecar 后，Python 3.10.12/3.11.13/3.12.11 均 `Ran 597 tests OK`、0 skip（28.96/28.62/27.15s），Node 47/47，新增多文件用例显式通过；上方 vm 572/596 为打磨前历史口径。**`unshare` 网络阻断与 `-static-libgcc -static-libstdc++` 静态链接手工实测通过。**macOS 仅代码与测试适配，无真机，不得宣称工坊已三平台实测。**
- **前端覆盖与浏览器 E2E**：Node 纯函数与 HTTP 端到端覆盖逻辑与接口；**真实浏览器端到端走查已于 2026-12-29 完成**（内置 Chromium：C++/Python 真实构建运行、按钮触发下载落盘、主题/中英切换、草稿防抖与跨整页导航恢复、清空 confirm、伪造 Host 403 与安全头、控制台无 error/warn）；弱隔离确认分支由 11 个 HTTP 用例覆盖（未为测试把服务绑到 0.0.0.0），窄屏视口未做专门验收。

---

## 7. 启动与测试

从项目根目录执行。Windows 示例使用 `py` 启动器；若未安装启动器，可将 `py -3` 换成指向目标 Python 3 的 `python`。

| 操作 | Linux | Windows |
| --- | --- | --- |
| 标准测试发现 | `python3 -m unittest discover` | `py -3 -m unittest discover` |
| 协议自测 | `python3 -m unittest -v tests.test_protocol` | `py -3 -m unittest -v tests.test_protocol` |
| 编码工具测试 | `python3 -m unittest -v tests.test_encoding tests.test_encoding_extended` | `py -3 -m unittest -v tests.test_encoding tests.test_encoding_extended` |
| 哈希与校验测试 | `python3 -m unittest -v tests.test_hashing` | `py -3 -m unittest -v tests.test_hashing` |
| 密码学组测试 | `python3 -m unittest -v tests.test_crypto tests.test_crypto_totp tests.test_crypto_jwt tests.test_crypto_xor tests.test_http_crypto` | `py -3 -m unittest -v tests.test_crypto tests.test_crypto_totp tests.test_crypto_jwt tests.test_crypto_xor tests.test_http_crypto` |
| 数值与位运算测试 | `python3 -m unittest -v tests.test_numeric` | `py -3 -m unittest -v tests.test_numeric` |
| 文本分析测试 | `python3 -m unittest -v tests.test_text` | `py -3 -m unittest -v tests.test_text` |
| 正则测试 | `python3 -m unittest -v tests.test_regex` | `py -3 -m unittest -v tests.test_regex` |
| 数据格式测试 | `python3 -m unittest -v tests.test_formats` | `py -3 -m unittest -v tests.test_formats` |
| 时间工具测试 | `python3 -m unittest -v tests.test_time` | `py -3 -m unittest -v tests.test_time` |
| 解释器测试 | `python3 -m unittest -v tests.test_interpreter` | `py -3 -m unittest -v tests.test_interpreter` |
| 测试入口 | `python3 -m tests` | `py -3 -m tests` |
| Web 集成测试 | `python3 -m unittest -v tests.test_web` | `py -3 -m unittest -v tests.test_web` |
| 新工具 HTTP 集成测试 | `python3 -m unittest -v tests.test_http_new_tools` | `py -3 -m unittest -v tests.test_http_new_tools` |
| 静态资源/JS 资产测试 | `python3 -m unittest -v tests.test_js_assets` | `py -3 -m unittest -v tests.test_js_assets` |
| 双语词典测试 | `python3 -m unittest -v tests.test_i18n` | `py -3 -m unittest -v tests.test_i18n` |
| Rust sidecar 桥接/parity | `python3 -m unittest -v tests.test_native_parity`（无二进制时真实 parity 类 skip，假 sidecar 用例始终运行） | 同左（gnu 产物存在时含真实二进制 parity） |
| Native HTTP 集成 | `python3 -m unittest -v tests.test_http_native`（启用态类无二进制时 skip） | 同左 |
| R0 基准（非测试，不进 discover） | `python3 benchmarks/run_benchmarks.py --backend python` | `py -3 -B benchmarks/run_benchmarks.py --backend all` |
| 前端无损 JSON（需 Node 18+） | `node --test tests/js` | `node --test tests/js` |
| 代码工坊 Python（项目/集成/HTTP） | `python3 -m unittest -v tests.test_builder_project tests.test_builder_integration tests.test_http_builder`（无 g++/python 时集成用例 skip） | 同左（MinGW gnu 工具链存在时真实编译运行） |
| 代码工坊前端纯函数（需 Node 18+） | `node --test tests/js/builder_state.test.mjs` | 同左 |
| 启动 | `python3 -m toolbox` | `py -3 -m toolbox` |

全量回归的标准命令为 `py -3 -B -m unittest discover -s tests -t . -q`（PATH 上的 `python` 同样执行一遍；Linux/macOS 用 `python3 -B -m unittest discover -s tests -t . -q`，CI 见 `.github/workflows/ci.yml`）。**2026-12-29 代码工坊波最新门禁（E2E 打磨后本机实测，含 builder 57 项）：Windows Python 3.13 全量 `Ran 597 tests OK`、`node --test tests/js` 47/47；vm Linux（Python 3.10.12/3.11.13/3.12.11）打磨前无 sidecar 时各 `Ran 572 tests OK (skipped=3)`、构建 host sidecar 后各 `Ran 596 tests OK`、0 skip（2026-12-29 下午已用 `git archive 062fc8d` 同步复跑：三版本均 597 OK、0 skip，Node 47/47；详见 §6.5 与 HANDOFF 顶部）。** 以下为 2026-12-28 晚续作批次后的历史门禁（当时总数，数字保留当时口径）：**Windows Python 3.13.0 与 PATH `python` 3.13.16 双解释器均 `Ran 540 tests OK`，`node --test tests/js` 38/38；Linux x86_64 vm（Ubuntu 22.04，Python 3.10.12/3.11.13/3.12.11）均 `Ran 516 tests OK (skipped=3)`（无 gnu 二进制时 3 个真实二进制测试类类级 skip、24 个方法不执行；构建出 host sidecar 后这些类自动执行；同机用 rustc 1.101.0 构建 Linux host sidecar 后，三版本均 `Ran 540 tests OK`、真实 parity 全执行）。** 以下为 Rust 受控试点波（503 基线）的历史记录，数字保留当时口径，不再代表当前总数：**2026-12-28 Rust 受控试点波（含编排者提交前复核修订）后，本机 gnu 二进制存在时双解释器均为 `Ran 503 tests … OK`**（视角波基线 460 + 本波 43：`tests/test_native_parity.py` 34 个方法〔假 sidecar 桥接 12 + 阈值/结构门/架构守卫 13 + 真实二进制 parity 5 + 流式分块回归 4〕与 `tests/test_http_native.py` 9 个方法〔禁用态 4 + 启用态 5〕；无 Rust 二进制的环境三个真实二进制测试类在 `setUpClass` 整体 skip（unittest 类级 `skipped=3`，类内 14 个方法不执行），实测 `Ran 489 tests … OK (skipped=3)`）。复核修订修复了 sidecar 合并写多行时块内余量丢失的流式帧缺陷（当前 Python 桥停等串行不触发，详见 `docs/RUST_PLAN.md` §8.4），并对齐 `vm_instruction_limit` 的 field 形状。视角波基线 **460** 的构成：视角波落地时为 457（crypto 审查整改波基线 416 +41，全部来自新建 `tests/test_perspectives.py`），审核整改波再 +3（N2 order=0 拒绝、m2 SSR XSS 转义/重复 profile、N5 折叠组成员集合硬编码）；`tests/test_web.py` 仅 m3 把两处「POST 带 body 但服务端不读 body 的 403/404」用例改为空 body 以消除 Windows 10053 RST 竞态，无断言删减。Rust 波未改动任何既有测试，仅新增两个测试文件。`tests/test_js_assets.py` 在 `shutil.which("node")` 存在时以列表参数、`cwd=项目根`、60 秒超时运行 `node --test tests/js`，node 不存在时 `skipTest`。`tests/js/index.js` 是目录入口兼容垫片（动态导入 `jsonloss.test.mjs`、`app_filter.test.mjs`、`app_profiles.test.mjs`、`secret_clear.test.mjs` 与 `draft_store.test.mjs`），保证部分 Node 22 小版本把显式目录参数当模块入口时该命令仍可运行；支持目录发现的新版本只收集 `*.test.mjs`，不会重复执行。续作批次后 node 用例共 **38** 项：`jsonloss.test.mjs` 13 项、`app_filter.test.mjs` 4 项（搜索折叠 2 + M1/F1 徽标回归 + F6 清搜索词）、`app_profiles.test.mjs` 5 项、`secret_clear.test.mjs` 6 项，以及新增 `draft_store.test.mjs` 10 项（sessionStorage 草稿恢复、secret 字段双层过滤与历史桶清洗，含 VM 集成用例）。双语词典叶子键在视角波后为 **304** 个（crypto 整改波 292；视角波 +12：8 个 `web.profile_*` 壳文案、`error.invalid_profile`、3 个 `perspective.*` 通用文案；视角自带的组名/描述走 JSON 双语不入词典；审核整改波未新增键；zh-CN/en 同键同占位符，`tests/test_i18n.py` 强制 parity）。**Rust 受控试点波零新增用户可见文案**（native 协议只回既有错误码，CLI `--no-native` 英文帮助不进 locale），叶键保持 **304**，工具总数保持 **59**、分组 **10**。

### 分发与启动脚本

- `启动工具箱.bat`（项目根，**CRLF** 行尾、UTF-8 无 BOM、内容纯 ASCII）：`@echo off` + `setlocal`，`cd /d "%~dp0"` 切换到脚本目录，`chcp 65001 >nul` 保证 Python UTF-8 输出；依次探测 `py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"` 与 `python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"`，**两个解释器探测都校验 ≥3.10**（`errorlevel 0` 才设置 `PYCMD` 并跳转 `:run`，不达标则落入下一个探测分支）；命中后统一以 `%PYCMD% -B -m toolbox %*` 透传全部参数（`PYCMD` 为 `py -3` 或 `python`）；均失败时打印英文安装提示与 python.org 地址并 `pause`；工具异常退出（`errorlevel 1`）时 `pause` 保留窗口。
- `start.sh`（**LF** 行尾、UTF-8）：`#!/usr/bin/env sh` + `set -e`，`cd "$(dirname "$0")"`；依次寻找 `python3`、`python` 并校验 ≥3.10，`exec "$PY" -B -m toolbox "$@"` 透传参数；找不到解释器时向 stderr 打印提示并 `exit 1`。可用 `sh -n start.sh` 做语法检查。
- 两个脚本都不安装依赖、不联网，也不修改系统环境变量；`README.md` 提供中英文快速开始、59 个工具清单、CLI 参数、测试命令、目录结构、隐私安全与 FAQ。

协议自测使用仅在测试中注册的回显工具；业务测试调用真实内置注册表。`tests/test_hashing.py` 直接保存输入和预期摘要，包括空串、`abc`、中文、CRC32 的 `123456789`、RFC 2202 与 RFC 4231 的 HMAC 第 2 组用例，以及包含一百万个 `a` 的文件。测试不调用被测算法生成期望值，不需要外网、浏览器驱动或预先启动服务。后续计划覆盖：

- **核心与工具**：通过注册表测试重复注册、未知 ID、输入边界、中文和多行文本、合法结果与错误码；确认查询结果不暴露执行函数。
- **双语手工自测**：在新浏览器配置中打开 `/#encoding.base64`，检查初始语言与浏览器一致。选解码，输入 `!` 并运行，确认 `invalid_base64` 的消息与页面语言一致。切换语言，刷新后再次运行相同输入，再从同一地址和端口打开不带 `lang` 的首页，确认保留手动选择的语言。
- **HTTP 集成**：在后台线程启动 `127.0.0.1:0`，用 `http.client` 访问实际端口，验证目录、表单提交、错误状态、转义和静态资源边界；测试结束后关闭服务、释放套接字并回收线程。
- **两平台手工验收**：分别在 Windows 和 Linux 上断开外网、保留本机回环，从含中文及空格的路径启动。在浏览器中切换语言、提交正确和错误输入，确认页面仅请求本地资源，退出后可重新启动。

## 8. 落地顺序

1. **验证注册机制（已完成）**：用测试替身和编码工具跑通注册、查找、参数校验和错误返回。
2. **接入网页（已完成）**：接入本地服务、双语目录、通用表单和结果区，通过 HTTP 集成测试验证成功与失败两条路径。
3. **验证扩展成本**：在浏览器确认文本分析组无需专用路由即可展示统计和逐行差异。
4. **离线验收后再扩充**：两平台运行全量测试和手工检查，确认干净环境无需安装依赖，再按需求增加工具。
5. **代码工坊 Builder Studio（已完成，2026-12-29）**：在不改动 59 工具注册表契约的前提下，新增独立的多文件 C++/Python“项目→构建→运行→下载”子系统与操作系统沙箱（Windows AppContainer+Job 强隔离，失败降级 Job-only 且须显式风险确认；Linux `unshare` 网络强隔离 + rlimit 兜底，弱文件隔离须确认；macOS `sandbox-exec` 仅代码实现），配套 57 个 Python 用例与 9 个 Node 纯函数用例；E2E 打磨后 Windows 全量 597、Node 47/47，vm Linux 三版本同步 `062fc8d` 后亦 597 OK/0 skip、Node 47/47（打磨前 vm 572〔skip3〕/596 为历史口径），真实浏览器 E2E 已通过。遗留：macOS 真机验证、公开快照重做与推送（推送须用户单独授权并走脱敏 orphan 快照）。
