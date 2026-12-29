# Phase 1 独立功能审核报告（2026-12-27 轮次新增 7 工具 + 无损 JSON/下载前端）

- **审核角色**：Phase 1 独立【功能审核员】（只读源码与测试；项目内唯一写入本报告）
- **审核时间**：2026-12-27（UTC+8，周日）
- **项目根**：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`（路径本身含中文与空格，作为非 ASCII/空格路径验收用例）
- **基线提交**：`9d753a6`（`git rev-parse --short HEAD` 实测；全程仅使用 `git status/log/show/diff` 只读命令，未做任何 add/commit/checkout/reset）
- **审核对象**：`encoding.base64url`、`encoding.jwt`、`network.url`、`numeric.bytes`、`time.date_diff`、`misc.uuid`、`hash.compare` 共 7 个新工具；前端 `toolbox/web/static/jsonloss.js`、`app.js` 接线与“下载结果”按钮；配套测试、双语词典、HTTP 信封与分发脚本。
- **审核方式**：通读 `ARCH.md`（302 行）与 `HANDOFF.md` 顶部 2026-12-27 章节 → 精读全部新增源码/测试/前端 → 双解释器全量测试 + node 测试 → 注册表级独立探针（自构向量，不复用实现方期望值）→ 真实 HTTP 服务端到端探针（含原始响应体逐字核对）→ 静态安全/隔离 grep 与词典全量覆盖扫描。

---

## 一、审核范围、环境与实际执行记录

### 1.1 环境（实测）

| 项 | 值 |
| --- | --- |
| 操作系统 | Windows（本机 <HOSTNAME>，当前环境 `<CLIENT-ID>`） |
| Shell | PowerShell 7.6.4（Bash 工具在本机禁用，全程 PowerShell 语法） |
| `py -3` | Python 3.13.0，`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe` |
| PATH 默认 `python` | Python 3.13.16（Doubao 沙箱运行时） |
| Node | v22.23.2（`node --test tests/js`） |
| 测试服务 | `py -3 -B -m toolbox --port 8811 --no-browser`，仅绑定 `127.0.0.1`，审核结束已 `Stop-Process` 回收（PID 47412，已确认 8811 释放） |
| 未触碰项 | 8765 端口 / PID 1888（`wslrelay`，与本项目无关）全程未操作，结束时仍在监听 |

### 1.2 实际执行的命令与结果（均为本审核员亲自跑出）

| # | 命令（工作目录=项目根） | 实测结果 | 退出码 |
| --- | --- | --- | --- |
| 1 | `py -3 -B -m unittest discover -s tests -t . -q` | `Ran 258 tests in 5.689s` / `OK`（无 warning、无 skip 计数） | 0 |
| 2 | `python -B -m unittest discover -s tests -t . -q` | `Ran 258 tests in 6.489s` / `OK` | 0 |
| 3 | `node --test tests/js` | `# tests 11 / # pass 11 / # fail 0` | 0 |
| 4 | 词典校验脚本（内联 Python） | `zh-CN.json`、`en.json` 各 **256** 个叶子键；键集合差集为空；同名占位符 `{x}` 完全一致；无空值 | 0 |
| 5 | 注册表探针 `probe_registry.py`（`build_registry().run(...)`，含成功/边界/非法/缺参/未知参数/类型错误/枚举/双语） | **SUMMARY: PASS=577 FAIL=0** | 0 |
| 6 | 注册表边界探针 `probe_edge.py`（JWT 溢出、URL 畸形、UUID 空串、core 隔离子进程等） | **SUMMARY PASS=173 FAIL=0**；子进程 `sys.modules` 中 `toolbox.web/http.server/urllib/http.client` 为 `LEAK=[]` | 0 |
| 7 | HTTP 探针 `probe_http.py`（`http://127.0.0.1:8811`，成功+错误+信封+状态码+安全头+畸形请求+静态资源） | **SUMMARY PASS=311 FAIL=0** | 0 |
| 8 | `Invoke-WebRequest` 原始响应体核对 `time.date_diff`（见 2.2.5） | 原始体逐字含 `+00:00`；PowerShell `ConvertFrom-Json` 反序列化后显示本地时间 `18:00:00`（UTC+8 假象），与 `HANDOFF.md:62` 一致 | — |
| 9 | Node 独立大整数保真探针 `probe_jsonloss.mjs`（9223372036854775807、-9223372036854775808、1000 位整数、嵌套、负号、`__proto__`、非法 JSON 等 41 项断言） | **39 PASS / 2 FAIL**；2 个 FAIL 经复核为**探针脚本自身期望错误**（见 2.3.3），非产品缺陷 | 1（探针） |
| 10 | 全量双语覆盖探针 `probe_i18n_coverage.py`（扫描源码全部 `ToolError("code")`/`message_key=` 共 118 个错误码 + 全部枚举 `choice.*` 标签，逐码逐语查词典与占位符） | `PROBLEMS: 0`（zh/en 均无缺键、无空值、无占位符不一致） | 0 |
| 11 | 静态扫描：`innerHTML|outerHTML|insertAdjacentHTML|document.write|eval(|new Function` 在 `toolbox/web/static/` | **0 命中** | — |
| 12 | `cmd /c "启动工具箱.bat --help"` | 正确探测 `py -3` 并打印 argparse 帮助，`BAT_EXIT=0` | 0 |
| 13 | 字节级检查 `启动工具箱.bat` / `start.sh` | bat 611B、29 个 CRLF、0 裸 LF、无 BOM、纯 ASCII；sh 26 LF、0 CR | — |
| 14 | 结束前 `git status --short` 与项目根 `compare*` 目录列举 | 审核测试未留下临时目录（`tests/test_file_compare.py` 的 tearDown 已清理）；开始时已存在的未跟踪项仅 `audit/evidence-x/`（并行审核员产物，未改动、未引用为证据） | — |

> 探针脚本与完整输出原存放于 `%TEMP%\toolbox-review-f\`（`probe_registry.py/_out.txt`、`probe_edge.py/_out.txt`、`probe_http.py/_out.txt`、`probe_jsonloss.mjs/_out.txt`、`probe_i18n_coverage.py`、`repro_inf.py`、`server8811.*`），按任务约束在报告写入后整个删除；本报告第三章保留了全部关键输出原文与可复现命令，任何结论均可按命令重新取得。

### 1.3 审核覆盖与未覆盖声明

- **已覆盖**：7 个新工具的注册表直调与 HTTP 双入口；参数绑定/未知参数/枚举/缺参与双语错误；HTTP 信封、状态码映射、安全响应头、Origin/Host 校验、请求体上限、静态资源边界；前端无损序列化的 node 级独立验证、XSS sink 静态扫描、展示/复制/下载三路径代码走查；`core` 隔离；全量词典覆盖；Windows 启动脚本。
- **未覆盖（限制）**：① 未做真实浏览器人工点击（下载 Blob 落盘文件名/剪贴板权限/响应式布局/CSP 违规），`HANDOFF.md:81` 亦声明此项留待浏览器验收；② Linux/macOS 与跨平台适配属另一审核 track，本报告仅在 Windows 本机执行，未独立运行云主机（`audit/evidence-linux/` 为并行审核员产物，未作为本报告证据）；③ Phase 2 的 Rust 改写不在本阶段范围，未做任何 cargo 构建或代码改动。

---

## 二、7 个新工具 + 前端核验结论

### 2.1 总览表

| 工具 ID | 仓库新增测试（`def test_` 计数） | 本次独立探针 | 功能结论 | 关联问题 |
| --- | --- | --- | --- | --- |
| `encoding.base64url` | 8（`tests/test_base64url_jwt.py` `Base64UrlTests`，行 22–103） | 注册表 + HTTP 成功/边界/错误，全部 PASS | **通过**（严格性实现与 ARCH:135 一致；审核任务书“拒绝 +/”的说法与 ARCH 冲突，以 ARCH 为准，见 4-①） | N8 |
| `encoding.jwt` | 11（同文件 `JwtDecodeTests`，行 105–219） | 段数/空段/非 JSON/坏段/时间 claim/大整数/溢出/无密钥参数 | **基本通过，1 个 Minor** | **M1**、N1、N7 |
| `network.url` | 6（`tests/test_url_parse.py`） | 凭据脱敏/重复参数/中文百分号/IPv6/mailto/fuzz/畸形 | **基本通过，1 个 Minor（文案/契约一致性）** | **M2**、N4 |
| `numeric.bytes` | 7（`tests/test_bytes_units.py`） | 16 单位因子、1.5 MiB 精确值、负数/非数字/越界/类型 | **通过**（数值与精度正确） | N2 |
| `time.date_diff` | 11（`tests/test_date_diff.py`） | 正负多日、负亚秒 floor、时区、原始 ISO 逐字、加权自洽 | **基本通过，1 个 Minor（total_* 语义）** | **M3** |
| `misc.uuid` | 7（`tests/test_uuid_parse.py`） | 固定向量四形态、nil/max、version/variant、空串/空白 | **通过**（空串偏差处理符合 ARCH:113/168 最高优先级契约，见 4-⑥） | — |
| `hash.compare` | 9（`tests/test_file_compare.py`） | 中文+空格路径、与 hashlib 独立交叉核对、分块边界 offset、缺失/目录/二进制/自比 | **通过** | N5 |
| 前端 `jsonloss.js` + 下载按钮 | node:test 11 + `tests/test_js_assets.py` 4 | node 独立向量 41 项检查（39 PASS，2 项为探针自身期望错误）；静态 XSS 扫描；三路径走查 | **通过**（2 个独立探针误报已澄清） | N9 |
| 合计 | **59** 个工具用例 + 4 个 JS 资产用例；node 11 | 注册表 750 项 + HTTP 311 项，FAIL=0（另有 2 个探针自身期望错误） | 门禁 **PASS-WITH-NITS** | Blocker 0 / Major 0 / Minor 3 / Nit 9 |

> 说明：`tests/test_base64url_jwt.py` 共 19 个用例（8+11）；6 个新增 Python 测试文件合计 8+11+6+7+11+7+9 = **59**，与 `HANDOFF.md:30,55` 自述一致。

### 2.2 逐工具核验要点（关键实测值均来自本次执行）

#### 2.2.1 `encoding.base64url` —— 通过

- 共享实现 `toolbox/tools/encoding/_base64url.py`：字符集白名单正则（行 11，含标准 `+/=` 兼容）→ 剥离尾部 `=` 后检查内部 `=`（行 29–31）→ 纯填充拒绝（行 32–34）→ 长度模 4 余 1 拒绝（行 35–36）→ 补规范填充后 `b64decode(validate=True)`（行 37–41）→ 重新编码比对拒绝非规范尾位（行 42–44，`Zh==` 类被拒）。
- 实测：中文 UTF-8 往返 `中文` → `5Lit5paH`（与 ARCH:130 示例一致）；标准 `+/` 字母表与缺失/多余填充按 ARCH:135 **被容忍**（探针 `PASS 标准 +/ 与填充被容忍（ARCH 允许）`）；非法字符、错误填充、模 4 余 1、非规范尾位均返回 `invalid_base64url`；空串在绑定层返回 `required`（工具不执行）。
- 枚举/模式参数 `mode=encode/decode` 非法值由 `protocol.py:34-36` 拒为 `invalid_enum`；`text` 传 JSON 数字被拒 `invalid_text`（`protocol.py:11-14`）。

#### 2.2.2 `encoding.jwt` —— 基本通过，发现 M1 / N1 / N7

- 安全边界正确：`jwt_decode.py:109-121` SPEC 只有 `token` 一个参数，**无密钥参数**；返回键精确为 `header/payload/signature/times/expired/expires_in_seconds`（行 96–106），不回显任何密钥；工具不 import 网络模块，不发起请求。
- 段数与空段：`token.split(".")` 必须恰好 3 段且无空段，否则 `invalid_jwt`（行 40–42）；header/payload 解码失败 `invalid_jwt_segment`（行 43–47）；非 UTF-8、非 JSON 对象（含数组/字符串/数字）`invalid_jwt_json`（行 48–58）。
- 时间 claim：仅收集 `iat/exp/nbf` 中 **int/float 且非 bool**（行 62–64）；字符串 claim 忽略；越界时间戳对应 `utc/local=null` 但不整体失败（`_claim_time` 行 19–34 捕获 `OverflowError/OSError/ValueError`）。
- 大整数路径正确（独立构造 `exp=10**400` 的原始 payload）：`expired=False` 可比较、`expires_in_seconds` 为精确 Python `int` 大整数（JSON 可序列化，前端 BigInt 保真）、`times` 的 utc/local 为 `null`，**无 OverflowError**；与 ARCH:136“超大整数仍按数值比较/整数秒差回退”一致。
- **M1（Minor）**：浮点指数溢出 `1e400` 走了另一条未被覆盖的路径，详见第三章。
- 签名段原文保留（行 101），不做 base64url 解码，详见 N7。

#### 2.2.3 `network.url` —— 基本通过，发现 M2

- 凭据脱敏彻底：`url_parse.py:21` 仅取 `parts.password is not None` 布尔；递归检查整个返回 dict（含 `query_params`、`path_decoded`、`fragment`）确认无明文密码，实测 `https://user:p%40ss@example.com:8443/...` 返回 `password_present=true` 且结果中既无 `p@ss` 也无 `p%40ss`（`tests/test_url_parse.py:30-32` 亦有断言，本次独立复跑通过）。
- 查询参数：`parse_qsl(keep_blank_values=True)`（行 28–31）保序、保重复键、保空值（实测 `x=1&x=2&a=&b=hi` → 4 个参数，顺序与空值正确）；中文百分号 `%E4%B8%AD...` 正确解码为“中文”，未编码 Unicode 路径原样保留；端口非数字/越界（`abc`、`99999`）、非法 IPv6（`http://[::1`）、无 scheme、host 方案缺主机均 `invalid_url`；`mailto:` 等非 host 方案允许无主机名；`fragment`、IPv6 字面量、`%20` 空格均正确。
- 畸形 URL 模糊测试（含控制字符、超长、括号、反斜杠、裸 `%`）未抛出未捕获异常，HTTP 层均为结构化 400。
- **M2（Minor）**：百分号转义不校验且共享文案声称覆盖，详见第三章。

#### 2.2.4 `numeric.bytes` —— 通过（N2 为宽容度 Nit）

- 16 个单位因子表 `bytes_units.py:8-25` 全部为整数精确建表：`bit=1`、`B=8`、二进制 `Kibit=1024`…`PiB=1024^5`、十进制 `KB=8*1000`…`PB=8*1000^5`。
- 独立 KAT 交叉核对（非复制实现期望值）：
  - `1.5 MiB → B` = **`1572864`**（1.5×1024²=1 572 864）；`bits` = **`12582912`**（×8）；
  - `1.5 MiB → Kibit` = `8192`；`1.5 MiB → KiB` = `1536`；
  - `1024 B → KiB` = `1`、`bits=8192`、`bytes=1024`；
  - `PiB=1024^5` 字节、`PB=1000^5` 字节因子与表一致。
- 精度：`Decimal` 上下文 400（行 66–68），`result` 最多 28 位有效数字并 `ROUND_HALF_EVEN`（行 43–52），`bits/bytes` 固定小数写法、无科学计数法（行 33–40）；128 字符输入上限（行 29、57）。
- 错误路径：负数 `negative_number`；非数字/指数 `1e3`/`NaN`/`Infinity`（正则行 28 不含 `e`/`N`/`I`，实测 `1e3` → `invalid_decimal`，符合 ARCH:196“拒绝指数/NaN/Infinity”）；未知单位经枚举绑定拒为 `invalid_enum`（不会进入工具）；JSON 数字类型的 `value` 被 `invalid_text` 拒绝（ARCH:196 规定十进制字符串）。
- **N2（Nit）**：正则 `\d` 匹配 Unicode 数字且实现 `.strip()`，全角 `１２３`、首尾空格、`1.` 均被接受（数值正确但比“ASCII 十进制字符串”更宽容）。

#### 2.2.5 `time.date_diff` —— 基本通过，发现 M3

- 时区与 ISO：naive 输入按 `timezone`（默认 `local`）经 `time/_shared.py` 解释后统一转 UTC aware，故 `isoformat()` 必带偏移。`Invoke-WebRequest` 取**原始响应体**实测（`timezone=UTC`，10:00→12:30）：
  ```json
  {"ok": true, "result": {"start_iso": "2024-01-01T10:00:00+00:00", "end_iso": "2024-01-01T12:30:00+00:00", "direction": "forward", "seconds": 9000, "total_seconds": 9000, "milliseconds": 9000000, "total_milliseconds": 9000000, "days": 0, "breakdown": {"days": 0, "hours": 2, "minutes": 30, "seconds": 0}, "breakdown_signed": {"days": 0, "hours": 2, "minutes": 30, "seconds": 0}}}
  ```
  同一响应经 PowerShell `ConvertFrom-Json` 反序列化后 `start_iso` 被显示为 `2024年1月1日 18:00:00`（本机 UTC+8），**证明是客户端反序列化时区假象，服务端逐字输出正确**，与 `HANDOFF.md:62` 一致。
- 取整与自洽（独立构造，不依赖现成测试）：
  - `0.750s` 正向：`seconds=0`、`milliseconds=750`，`breakdown` 全 0；
  - `-0.750s`（反向）：`seconds=-1`、`milliseconds=-750`（`date_diff.py:34-36` 整除向下取整，正确）；`breakdown` 为绝对值 `{0,0,0,1}`，`breakdown_signed.seconds=-1`；
  - 多日：`-25h`（2024-01-02 13:00 → 2024-01-01 12:00）`seconds=-90000`、`days=-1`，`breakdown={1d,1h}`、`breakdown_signed={-1d,-1h}`；`+49h` → `days=2`、`breakdown={2d,1h}`；
  - 加权自洽：`days*86400+hours*3600+minutes*60+seconds` 对 `breakdown_signed` 等于 `seconds`、对绝对值 `breakdown` 等于 `abs(seconds)`，全部独立验算通过（与 `tests/test_date_diff.py:6-12,72,94,102-103` 的加权函数一致，本次另行构造向量复核）。
- 错误：坏日期 `invalid_datetime`、未知 IANA `invalid_timezone`、春令时跳时 `nonexistent_time`（测试在无 tzdata 时 skip，本次双解释器均无 skip，说明本机 tzdata 可用）；显式 `Z`/`±HH:MM` 偏移优先于输入时区。
- **M3（Minor）**：`total_seconds` 直接别名自向下取整的 `seconds`，亚秒部分丢失，与 ARCH:231“`total_seconds`/`total_milliseconds` 精确总量”措辞不符，详见第三章。

#### 2.2.6 `misc.uuid` —— 通过

- 固定 v4 向量 `550e8400-e29b-41d4-a716-446655440000` 四形态一致：`canonical` 小写连字符、`hex=550e8400e29b41d4a716446655440000`、`urn=urn:uuid:550e8400-...`、`braced={550e8400-...}`；`version=4`、`variant="specified in RFC 4122"`（即标准库 `uuid.RFC_4122` 常量的字符串值，非字面量 `"RFC 4122"`）、`rfc4122_variant=true`。
- 32 位无连字符、大写、`urn:` 前缀、花括号及 `{urn:uuid:...}` 组合顺序均接受（`uuid_parse.py:18-24` 两轮剥离）；`nil`（全 0）`version=null`、`variant="reserved for NCS compatibility"`、`nil=true`；`max`（全 f）`version=null`、`variant="reserved for future definition"`、`max=true`（标准库对非 RFC4122 变体返回 `None`，行为正确）。
- 非法串（位数错、连字符位置错、非法字符、残缺括号）→ `invalid_uuid`；首尾空白经 `.strip()` 容忍（ARCH:168 明确“接受首尾空白”）。
- **空串偏差裁定**：`""` 在绑定层 `protocol.py:69-70` 因 `required and value == ""` 返回 `required`，工具 `run()` 不执行；纯空白 `"   "` 非空，进入 `uuid_parse.py:16` strip 后为空，正则失败返回 `invalid_uuid`。实测两条路径均符合 ARCH:113 与 ARCH:168 明文，**实现正确**（详见 4-⑥）。

#### 2.2.7 `hash.compare` —— 通过

- 中文+空格路径：在项目根下 `compare 临时 <随机>/中文 目录/` 中写入中文名文件，成功比对；`path_a`/`path_b` 缺失分别返回 `file_not_found` 且消息含对应字段名（`file_compare.py:39-40,65-66`）；目录输入返回 `not_regular_file`（行 45-46），字段归属正确。
- 哈希独立交叉核对：相同中文内容两文件 `identical=true`，`hash_a/hash_b` 与独立 `hashlib.sha256` 计算一致；空文件 sha256=`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`；CRC32 向量 `123456789` → `cbf43926`（`_Crc32Digest` 分块续算正确，行 15-23）。
- offset 语义：第 5 字节不同 → `4`（0-based，行 88-92）；短文件前缀相同、长度不同 → 较短文件长度 `3`（行 93-95）；320 KiB 文件（跨越 256 KiB 分块，`_CHUNK_SIZE` 行 12）在偏移 280000 处翻转 → `280000`（正确跨过 262144 块边界，行 67-95 逐块比较）；同路径自比、空文件互比、二进制字节均正确。
- 资源与错误：`ExitStack` 保证两文件句柄关闭（行 64）；读中途 `OSError` 按字段转 `file_read_error`（行 68-75）；`algorithm` 枚举 5 项（md5/sha1/sha256/sha512/crc32，行 126），非法值绑定层拒绝；不修改/不上传文件（ARCH:235）。

### 2.3 前端：`jsonloss.js` 无损 JSON 与“下载结果”按钮

#### 2.3.1 无损解析/序列化（node 独立验证）

- 仓库自带 `tests/js/jsonloss.test.mjs` 11/11 通过（含 i64 边界、1000 位整数、字符串内数字、unicode/emoji、浮点、非法 JSON、缩进、BigInt 不加引号、`undefined` 语义、`__proto__`、compact 模式）。
- 审核员另写独立向量（`probe_jsonloss.mjs`，不引用仓库期望值）：`9223372036854775807`、`-9223372036854775808`、`9007199254740992`、30 位整数、999/1000 位正负整数、嵌套对象+数组、中文键值、`__proto__`、非法 JSON 等共 **41 项检查，39 项 PASS**（另 2 项 FAIL 经复核为探针自身期望错误，见 2.3.3）：超安全整数范围的整数 token 解析为 `bigint` 且 `stringifyLossless` 逐字还原（含前导负号与 1000 位长度）；安全整数保持 `number`；字符串内数字保持字符串；中文不转 `\uXXXX`；二次序列化幂等；`Object.prototype` 未被污染（`jsonloss.js:177-183` 使用 `Object.defineProperty`）。
- 对照原生 `JSON.parse("9223372036854775807")` 实测得到 `9223372036854776000`（丢精度），证明修复必要且有效。

#### 2.3.2 展示/复制/下载三路径统一与 XSS 面

- 展示：`app.js:125-133` `showResponse` 对成功 `data.result` 与失败 `data.error` 统一 `window.ToolboxJSON.stringifyLossless(payload, 2)` 后赋给 `result.textContent`（行 130）；错误时切换 `.error` 样式并禁用复制/下载（行 131-132）。
- 复制：`app.js:135-145` 复制的是 `result.textContent`（行 138），即无损文本；剪贴板失败时降级为选中结果区并给 `data-failed` 反馈。
- 下载：`app.js:147-165` 以 `result.textContent` 构造 `Blob`（`application/json;charset=utf-8`，行 150）→ `URL.createObjectURL`（行 151）→ 文件名 `` `toolbox-${active?.dataset.tool ?? "result"}.json` ``（行 153-155；工具 ID 正则限定 `[a-z][a-z0-9_-]*(\.[a-z0-9_-]+)*`，无路径分隔符/穿越风险）→ 点击后 `remove()` 锚点（行 158）→ `setTimeout(() => URL.revokeObjectURL(url), 0)` 回收（行 159）→ 成功/失败写入 `#copy-status` 的 `data-downloaded/data-download-failed`（行 160、163）；失败与切换工具/重置时按钮禁用（`resetResult` 行 116-123、`selectTool` 行 197）。
- 按钮初始 `disabled` 且 `type="button"`（`templates/index.html:86-87`，不会触发表单提交）；`jsonloss.js` 以普通 `defer` 脚本排在 `app.js` 之前（`index.html:8-9`）；`views.py:91-100` 提供 `web.download/downloaded/download_failed` 三键双语；`app.css:244-248` 有 `.result-actions`/禁用态样式。
- **XSS 静态扫描 0 命中**：`innerHTML/outerHTML/insertAdjacentHTML/document.write/eval(/new Function` 在 `toolbox/web/static/` 无任何匹配；结果与错误全部经 `textContent` 渲染（`app.js:122,130`），工具返回的 URL/文件路径/错误消息均无 HTML 注入落点。CSP 响应头为 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`（`server.py:175-178`），且页面无内联 `<script>`/`<style>`，与 CSP 兼容。

#### 2.3.3 Node 探针 2 个 FAIL 的澄清（非产品缺陷）

1. **`-0` 逐字保真期望错误**：探针要求 `parseLossless("-0")` 再序列化得到文本 `-0`；实现按设计把安全整数（含 `-0`）转为 JS `number`，`Number(BigInt("-0"))` 为 `+0`，`JSON.stringify(0)` 输出 `"0"`。JSON 数值语义上 `-0 == 0`，且仓库测试 `test("safe integers stay numbers", ... assert.equal(parseLossless("-0"), 0))` 已锁定该行为；服务端 Python 整数 `0` 也不会产生 `-0` token。不构成缺陷（极端负零浮点见 N9）。
2. **原生精度对照断言写法错误**：探针用 `native !== 9223372036854775807` 比较两个 JS double 字面量（两者都被舍入为同一 double，故恒等）；同次运行的 INFO 已直接打印 `native JSON.parse(i64max) = 9223372036854776000`，足以证明原生丢精度。断言本身应与字符串 token 比较。

### 2.4 契约红线、HTTP 信封与隔离核查

- **HTTP 信封未被破坏**：成功严格为 `{"ok":true,"result":...}`（`server.py:131-133`，HTTP 200）；失败严格为 `{"ok":false,"error":{"code","message"}}`（`server.py:135` + `protocol.py:75-77`），311 项 HTTP 探针全部核对。状态码映射（`server.py:134`）：`unknown_tool=404`、`internal_error/invalid_result=500`、其余工具错误 `400`；实测 `unknown_tool` 404、非法参数 400、`1e400` 溢出 500（见 M1）、超大 body 413。
- **协议层序列化红线**：`protocol.py:80-88` `valid_result` 对 `data` 执行 `json.dumps(..., allow_nan=False)`，不可序列化即判 `invalid_result`；HTTP 层 `server.py:68-70` `_json` 同样 `allow_nan=False`。实测 `inf` 不会泄漏到响应（M1 场景响应为错误信封，无 `Infinity`/`NaN` 字面量）。
- **请求健壮性**：畸形 JSON、重复键（`object_pairs_hook=_unique_fields`，`server.py:57-61,117-119`）、顶层多余键、`args` 为数组、错误 `Content-Type`、`Transfer-Encoding`、Content-Length 缺失/非数字均 400 `invalid_request`；`Content-Length` 超 1 MiB 返回 413（`server.py:110-111`）；伪造 `Host`/`Origin` 403、同源 Origin 放行（`server.py:85-98,145-146`）；`?lang=` 非法/重复 400（`server.py:140-144`）；静态资源仅白名单三个文件且 `resolve()` 后校验父目录（`server.py:15-19,155-159`），`/static/../server.py`、`%2e%2e` 编码穿越、未知静态路径均 404；安全头 `Cache-Control: no-store`、`X-Content-Type-Options: nosniff`、`Content-Language`、`Content-Type: application/json; charset=utf-8` 齐全（`server.py:169-178`）。
- **core 隔离**：全新子进程 `import toolbox.core` 后检查 `sys.modules`，`toolbox.web`/`http.server`/`urllib`/`http.client` 均未加载（探针 `LEAK=[]`）；grep `toolbox/core/` 无 `web/http/urllib` 引用。
- **工具不接触 HTTP/语言**：`toolbox/tools/` 下无 `i18n`/`toolbox.web` 导入；`urllib` 仅出现在 `network/url_parse.py`（只用 `urllib.parse`，无网络 IO）、`network/http.py`（网络探测工具自身职责）与 `network/cidr.py` 等既有网络工具；7 个新工具的错误消息全部经 `ToolError(code, field)` + 词典解析（`registry.py:80-81`、`protocol.py:75-77`），工具内不拼自然语言。
- **双语覆盖**：118 个源码错误码 + 全部枚举 `choice.*`（含 bytes 16 单位、compare 5 算法、各 mode）在 zh/en 词典均存在且非空，占位符一致（探针 0 问题）；`/api/tools` 实测 **53** 项，分组计数 `encoding=11, hash=9, numeric=4, text=7, format=3（组 id 为单数 `format`，包目录为 `formats`）, time=4, network=5, interpreter=4, misc=6`，每个新工具 `id/group/group_name/name/name_zh/name_en/params` 字段齐全，bytes 两个单位枚举各 16 项、compare 算法 5 项。
- **分发脚本**：`启动工具箱.bat --help` 退出 0；bat 纯 ASCII/CRLF/无 BOM，`start.sh` LF（跨平台运行时验证属另一审核 track）。
- **注册表架构**：`toolbox/tools/__init__.py:35-89` 登记 53 项，新工具均经 `BUILTIN_TOOLS` 注册；未知工具经 `registry.py:36-40` 抛 `unknown_tool`；未知参数经 `protocol.py:62-65` 拒绝；必填空串经 `protocol.py:69-70` 返回 `required`（`0`/`False` 为合法值，不会被误判为空）。

---

## 三、问题清单

**分级统计：Blocker 0 / Major 0 / Minor 3 / Nit 9。** 三个 Minor 均为边界健壮性或“契约文案/语义一致性”问题，不影响主路径计算正确性与安全边界；9 个 Nit 为打磨项。

### Minor

#### M1. `encoding.jwt` 浮点指数溢出（`1e400`）导致 HTTP 500 `invalid_result`，而非 JWT 错误码

- **位置**：`toolbox/tools/encoding/jwt_decode.py:49-58`（`json.loads` 未对指数溢出为 `inf` 的浮点做有限性校验）；`jwt_decode.py:60-69`（`times[].value` 原样透传 `inf`）、`jwt_decode.py:96-106`（返回体含 `inf`）；协议层 `toolbox/core/protocol.py:80-88`（`allow_nan=False` 序列化失败 → `invalid_result`）；HTTP 映射 `toolbox/web/server.py:134`（`invalid_result=500`）。
- **复现**（服务 `py -3 -B -m toolbox --port 8811 --no-browser` 后，可直接运行；payload 为原始 JSON 文本 `{"exp":1e400}` 的 base64url，注意不能用 Python `json.dumps({"exp":1e400})` 构造——那会写成 `Infinity` 字面量，走另一条已正确处理的路径）：
  ```python
  import base64, json, urllib.request, urllib.error
  def b64u(b): return base64.urlsafe_b64encode(b).decode().rstrip("=")
  token = b64u(b'{"alg":"none"}') + "." + b64u(b'{"exp":1e400}') + ".sig"
  body = json.dumps({"tool": "encoding.jwt", "args": {"token": token}}).encode()
  req = urllib.request.Request("http://127.0.0.1:8811/api/run?lang=zh-CN", data=body,
                               headers={"Content-Type": "application/json"}, method="POST")
  try:
      urllib.request.urlopen(req)
  except urllib.error.HTTPError as e:
      print(e.code, e.read().decode())
  ```
  实测输出（本次新鲜复现，`repro_inf.py`）：
  ```
  json.loads('1e400') = inf
  parse_constant calls for 1e400: []
  payload={"exp":1e400}  -> HTTP 500 {"ok": false, "error": {"code": "invalid_result", "message": "工具返回的结果格式不正确。"}}
  payload={"x":1e400}   -> HTTP 500 {... "code": "invalid_result" ...}
  payload={"exp":-1e400} -> HTTP 500 {... "code": "invalid_result" ...}
  payload={"exp":Infinity} -> HTTP 400 {"ok": false, "error": {"code": "invalid_jwt_json", ...}}
  ```
  注册表直调同样为 `ok=False code=invalid_result`（`probe_edge.py` A 节：`{"exp":1e400}`/`{"x":1e400}`/`{"exp":-1e400}` 三条）。
- **实际 vs 预期**：
  - 实际：`1e400` 是合法 JSON 数字 token（RFC 8259 未限制数值范围），Python 3.13 `json.loads` 对指数溢出直接返回 `inf`，且**不会**调用 `parse_constant`（已实测 `calls=[]`；`parse_constant` 只拦截 `Infinity`/`NaN` 字面量，后者已正确返回 `invalid_jwt_json` 400）。工具把含 `inf` 的 dict 作为成功结果返回，协议层序列化兜底失败，最终对客户端输入返回 **500 + `invalid_result`**（通用“结果格式不正确”），错误分类不符合 ARCH:136 列举的 JWT 错误码体系，也与 `HANDOFF.md:70` 强调的“超大数容错”目标在浮点溢出分支上不对称（整数 `10**400` 路径完全正确，见 2.2.2）。
  - 预期：在 JWT 解码层把“数字溢出为非有限浮点”视为非法 claim/JSON，返回 400 类结构化错误（建议复用 `invalid_jwt_json` 或新增 `invalid_jwt_number`），不进入结果序列化。
- **安全评估**：`inf` 不会泄漏到响应（协议层 `allow_nan=False` 与 HTTP 层双重兜底，实测响应为错误信封而非 `Infinity`），服务不崩溃、不泄露堆栈，默认仅回环监听，故不定 Major。
- **修复建议**（任选其一，推荐前者）：
  1. 给 `jwt_decode.py:49-54` 的 `json.loads` 增加 `parse_float` 回调：`def _finite_float(s): f=float(s); if not math.isfinite(f): raise ValueError("float overflow"); return f`，与现有 `parse_constant=_reject_constant` 并列，使 `1e400`/`-1e400`/`1e309` 统一落入行 55 的 `(UnicodeDecodeError, ValueError)` → `invalid_jwt_json`；
  2. 或在 `json.loads` 成功后递归遍历 `header/payload`，拒绝任何 `isinstance(x, float) and not math.isfinite(x)`。
  同时补测试：原始 token 文本 `{"exp":1e400}`、无 claim 的 `{"x":1e400}`、数组内 `[1e309]`、负溢出，并断言 HTTP 400 且错误码为 JWT 类而非 500。

#### M2. `network.url` 不校验百分号转义，而共享 `invalid_url` 文案声称覆盖“百分号转义”

- **位置**：`toolbox/tools/network/url_parse.py:28-31`（`parse_qsl`/`unquote` 宽松解码，无百分号合法性校验）、`toolbox/tools/network/url_parse.py:41`（`path_decoded=unquote(parts.path)`，默认 `errors="replace"`）；共享错误文案 `toolbox/locales/zh-CN.json`、`en.json` 的 `error.invalid_url`（`HANDOFF.md:43` 记录本次扩写为“同时覆盖协议/主机/端口/百分号编码”）；契约 `ARCH.md:145`（“`invalid_url` 为 `encoding.url` 与 `network.url` 共用的通用错误码，消息同时覆盖百分号转义、协议、主机与端口非法等情况”）对照 `ARCH.md:239`（`network.url` 详细契约仅要求 `urlsplit` + `ValueError` 映射，**未要求**百分号校验）。
- **复现**（注册表或 HTTP 均可，HTTP 实测见 `probe_http_out.txt` 第 337-338 行）：
  ```powershell
  py -3 -B -X utf8 -c "import sys; sys.path.insert(0,'.'); from toolbox.tools import build_registry; r=build_registry();
  [print(u, r.run('network.url', {'url':u})['ok']) for u in ['http://example.com/%zz','http://example.com/%E4','http://example.com/a%2','http://example.com/%']]"
  ```
  实测四个畸形百分号 URL 全部 `ok=True`（HTTP 200）：`%zz`、`a%2`、裸 `%` 原样保留在 `path_decoded`；`%E4`（非法 UTF-8 百分号字节）经 `unquote(errors="replace")` 解码，实测 `ascii(path_decoded)` 为 `'/\ufffd'`、非 ASCII 码点列表为 `['0xfffd']`，即恰好产生 1 个 U+FFFD 替换字符。
- **实际 vs 预期**：
  - 实际：`network.url` 对百分号转义完全宽松，且对非法 UTF-8 的 `%E4` 静默产出 U+FFFD 替换字符；但用户在其他畸形 URL 上看到的 `invalid_url` 消息明确声称“百分号转义非法”，造成“该工具会校验百分号”的预期落差。
  - 预期：`ARCH.md:239` 的详细契约本身允许这种宽松（实现严格遵循了所选 `urllib.parse.urlsplit` 与枚举的 `ValueError` 映射，主路径无错误计算）；问题在于 `ARCH.md:145` 与共享文案把 `encoding.url` 的校验职责（`ARCH.md:139` 要求 `encoding.url` 解码“拒绝残缺或非十六进制的 `%` 转义”）描述成了两个工具共用的能力承诺。
- **修复建议**（二选一闭环，并补测试）：
  1. **文档/文案对齐（成本最低，符合 ARCH:239 现状）**：将 `ARCH.md:145` 改为“`invalid_url` 为两工具共用错误码，文案为通用描述；百分号转义严格校验仅由 `encoding.url` 解码承担，`network.url` 按 `urlsplit` 宽松解析”；或为 `network.url` 单独使用不含“百分号”措辞的错误码/文案；
  2. **行为收紧（若产品希望 URL 解析器拒绝畸形转义）**：在 `url_parse.py` 对 path/query/fragment/userinfo 做 `%[0-9A-Fa-f]{2}` 合法性与 UTF-8 字节校验，非法时 `invalid_url`，并明确 `%E4` 这类非 UTF-8 序列是拒绝还是保留字节；注意与 `encoding.url` 的错误码/消息保持一致，避免两套语义。
  无论选哪种，建议补 `%zz`、`%E4`、`a%2`、裸 `%`、合法 `%20` 的固定向量测试（现有 `tests/test_url_parse.py` 仅覆盖合法中文百分号）。

#### M3. `time.date_diff` 的 `total_seconds` 是 `seconds` 的别名，亚秒总量丢失，与 ARCH“精确总量”措辞不符

- **位置**：`toolbox/tools/time/date_diff.py:52-55`（`"total_seconds": seconds`、`"total_milliseconds": milliseconds`，其中 `seconds` 来自行 35 的整除向下取整、`milliseconds` 来自行 36 的毫秒整除）；契约 `ARCH.md:231`：“另给 `start_iso`/`end_iso` 与 `total_seconds`/`total_milliseconds` **精确总量**”。
- **复现**：
  ```python
  r.run("time.date_diff", {"start":"2024-01-01 10:00:00.000","end":"2024-01-01 10:00:00.750","timezone":"UTC"})
  # 实测：seconds=0, total_seconds=0, milliseconds=750, total_milliseconds=750
  ```
  （`probe_registry_out.txt` 第 560 行附近：`fractional total_seconds/total_milliseconds = total_seconds=0 total_ms=750`。）
- **实际 vs 预期**：
  - 实际：`total_seconds` 与向下取整的 `seconds` 逐值相同，0.75 秒输入返回 `0`，亚秒部分在该字段丢失；`total_milliseconds` 与 `milliseconds` 完全重复（毫秒精度输入下后者本身已是精确总量，数值正确）。两个 `total_*` 字段既不“总”也不“精确”（对秒而言），且与同结构中 `seconds`/`milliseconds` 冗余。
  - 预期：按 ARCH:231“精确总量”的字面含义，`total_seconds` 应保留亚秒（如 `0.75`，或改用定点字符串/毫秒整数表达），`total_milliseconds` 应是精确毫秒总量；或由实现方修订 ARCH，明确 `total_*` 为兼容别名并删除冗余字段，使契约与实现一致。
- **影响面**：当前无前端/其他工具消费这两个字段（全仓 grep 仅 `date_diff.py` 与 `tests/test_date_diff.py:41,43` 引用），主字段 `seconds`/`milliseconds`/`breakdown` 均正确，故定 Minor；但属于对外返回键的语义缺陷，且现有测试只在整秒用例（`test_date_diff.py:37-52`）断言 `total_*`，亚秒用例（行 86-103）未覆盖该字段，缺陷被测试盲区掩盖。
- **修复建议**：
  1. 推荐：`total_seconds` 改为精确浮点总量（`total_microseconds / 1_000_000`，保留符号与小数；注意 JSON 浮点在极大时间差下的表示，必要时改用定点字符串），`total_milliseconds` 保持与 `milliseconds` 同源并在文档说明二者关系；或
  2. 若认定整数秒/毫秒即设计意图：修订 `ARCH.md:231` 删除“精确总量”表述、注明 `total_*` 为别名，并考虑从返回键中移除冗余字段（需同步前端与测试，属于对外契约变更，应在 Phase 1 验收前由负责人确认）。
  补亚秒与负亚秒的 `total_seconds/total_milliseconds` 断言（如 0.75s → 0.75/750；-0.75s → -0.75/-750）。

### Nit

#### N1. `jwt_input_too_large` 经 HTTP 层不可达（413 前置拦截），仅注册表/CLI 直调可达

- **位置**：`toolbox/web/server.py:13`（`MAX_BODY = 1024*1024`）、`server.py:110-111`（`Content-Length > MAX_BODY` 先返回 413 `request_too_large`）；工具阈值 `toolbox/tools/encoding/jwt_decode.py:10`（`_MAX_TOKEN = 1_048_576`）与 `jwt_decode.py:38-39`（`len(token) > _MAX_TOKEN` 抛 `jwt_input_too_large`）。
- **实测**：请求骨架 `{"tool": "encoding.jwt", "args": {"token": ""}}` 紧凑序列化 43 字节、带空格 `json.dumps` 47 字节；1 MiB body 最多容纳约 **1,048,529–1,048,533** 字符 token，小于工具阈值 1,048,576（差约 44–48 字符）。HTTP 探针实测：1,048,509 字符 token 可到达工具并返回 `invalid_jwt`（行 331-332）；1,048,577 字符 token 在 HTTP 层即被拒 `413 request_too_large`（行 333）。
- **评估**：两层都安全拒绝，无绕过；仅错误码分层与 ARCH:136 把 `jwt_input_too_large` 列为 API 可观察错误码存在落差，且 `tests/test_base64url_jwt.py:212 test_oversized_token` 只覆盖注册表直调。
- **建议**：在 ARCH/注释中说明“HTTP 层 413 先于工具阈值”，或将工具阈值下调到 HTTP 可达上限以下（如 1,048,000 字符）并补一条 HTTP 413/400 分层测试；无需改安全逻辑。

#### N2. `numeric.bytes` 输入比“ASCII 十进制字符串”更宽容（Unicode 数字、首尾空白、`1.`）

- **位置**：`toolbox/tools/numeric/bytes_units.py:28`（正则 `[+-]?(?:\d+(?:\.\d*)?|\.\d+)\Z`，Python `\d` 默认匹配 Unicode Nd 数字）、`bytes_units.py:56`（`text = value.strip()`）。
- **实测**：`１２３`（全角）→ 成功并规范化为 `123`（`bits=984`、`bytes=123`）；`" 12 "` → 成功（strip）；`"1."` → 成功（`Decimal("1.")=1`）；`1e3` 与 `NaN/Infinity` 被正确拒绝（符合 ARCH:196）。
- **建议**：若产品意图为严格 ASCII 十进制，将 `\d` 改为 `[0-9]` 并明确是否允许首尾空白（注意 ARCH:117 对 `string/text` 参数有“保留空格”的绑定层表述，工具层 trim 属解析决策，建议在 ARCH:196 注明）；若接受当前宽容度，建议补测试锁定行为，避免后续被误判为 bug。

#### N3. `registry.run` 与 HTTP 边界捕获 `SystemExit`，会把退出语义转为 `internal_error`

- **位置**：`toolbox/core/registry.py:82-83`（`except (Exception, SystemExit): return failure(ToolError("internal_error"))`）；`toolbox/web/server.py:165`（`_handle` 同样 `except (Exception, SystemExit)`）。
- **实测**：探针让临时工具 `sys.exit(7)`，注册表返回 `{'ok': False, 'error': {'code': 'internal_error', ...}}`（`probe_edge_out.txt`：`SystemExit 行为 = ... internal_error`，并 PASS“会吞掉退出语义”）。
- **评估**：偏离 Python 惯例（`SystemExit` 继承 `BaseException`，通常应放行）与 ARCH:126“未预期异常转为 `internal_error`”的表述；当前没有任何内置工具调用 `sys.exit`，实际影响可忽略。
- **建议**：改为仅 `except Exception`（让 `SystemExit`/`KeyboardInterrupt` 正常传播），或在 ARCH 明确声明有意捕获。

#### N4. `tests/test_url_parse.py:86` 为恒真断言（零覆盖）

- **位置**：`tests/test_url_parse.py:86`：`self.assertEqual(tool["params"][0]["label"], tool["params"][0]["label"])`（同一表达式自比，永远通过）。
- **评估**：该用例 `test_bilingual_metadata` 的真实双语断言在第 89-90 行（`zh["name"] != en["name"]`、label 互异），第 86 行是冗余/笔误。
- **建议**：删除该行，或改为与词典键/另一语言实际值比较（例如断言中文 label 含“URL”且不等于英文 label，与 90 行合并）。

#### N5. `tests/test_file_compare.py:18` 把临时目录建在项目根

- **位置**：`tests/test_file_compare.py:18`：`tempfile.mkdtemp(prefix="compare 临时 ", dir=PROJECT_ROOT)`。
- **评估**：正常 tearDown（行 22-23）会清理，本次全量测试后 `git status` 与目录列举均无残留；但测试进程被强杀/中断时会在用户项目目录留下 `compare 临时 *` 目录，且会让测试期间 `git status` 出现未跟踪目录。
- **建议**：改用系统临时目录 `tempfile.mkdtemp(prefix="toolbox-compare-")`（中文+空格路径覆盖可放在系统 temp 下的子目录，同样能覆盖非 ASCII/空格场景）。

#### N6. 7 个新工具缺少 HTTP 层集成测试（现有 web 测试只覆盖 HTML/静态资源）

- **位置**：`tests/test_web.py:127-131` 仅断言下载按钮 HTML 与双语属性，行 199-203 断言 `jsonloss.js` 等静态资源；grep 7 个新工具 ID 在 `tests/test_web.py` **0 处** `/api/run` 用例。
- **评估**：通用 `/api/run` 信封、状态码映射、413/400/403 已被既有测试覆盖，注册表级 59 个用例与本次 311 项临时 HTTP 探针也验证了新工具，风险低；但临时探针未沉淀进仓库，后续重构 HTTP 层时新工具的端到端回归无保护（尤其 M1 的 500 映射、N1 的 413 分层、`+00:00` 原始体这类 HTTP 专属行为）。
- **建议**：每个新工具至少补 1 条 HTTP 成功用例（校验 `ok/result` 信封与 Content-Type/Language）和 1 条错误用例（校验状态码与 `error.code`），并把 M1/N1 的边界固化为 HTTP 测试。

#### N7. JWT 签名段不做 base64url 校验，与 ARCH:136“某段解码失败”措辞存在张力

- **位置**：`toolbox/tools/encoding/jwt_decode.py:43-47` 仅解码 `parts[0]`、`parts[1]`，`parts[2]` 原文返回（行 101）；ARCH:136 同条先写“仅解码…前两段…签名段原文保留”，错误码说明又写“`invalid_jwt_segment`（某段 base64url 解码失败）”。
- **实测**：签名段为非法字母表（如 `!!!sig`）时工具仍成功返回，`signature="!!!sig"`。
- **评估**：行为与“签名段原文保留”的主句一致，且“不验签”定位下不校验签名段可辩护；问题仅在“某段”措辞可能被理解为三段都校验。
- **建议**：把 ARCH:136 括号改为“header/payload 两段中任一段 base64url 解码失败”，或在不改变返回原文的前提下对签名段做宽容字符集检查并单独决定错误码；补一条“非法签名段不影响解码”的测试锁定当前行为。

#### N8. 编码工具对 lone surrogate 编码失败的错误码/文案略误导

- **位置**：`toolbox/tools/encoding/_shared.py:23-29`：仅 `except UnicodeDecodeError → invalid_utf8`，其余 `ValueError`（含 `UnicodeEncodeError`，它是 `UnicodeError`→`ValueError` 子类）统一映射 `invalid_<key>`；以 `encoding.base64url`/`encoding.base64` 的 **encode** 模式传入含孤立代理项的字符串（如 `"a\ud800b"`）实测返回 `invalid_base64url`/`invalid_base64`，消息提示“字符集/填充非法”，而真实原因是无法按 UTF-8 编码。
- **评估**：错误被结构化拒绝、无崩溃、无乱码写出；ARCH:145 有“按 UTF-8 处理文本，无效字节返回 `invalid_utf8`”的表述，编码侧代理项更贴近 `invalid_utf8`。属错误码精度 Nit。
- **建议**：在共享 `run()` 中增加 `except UnicodeEncodeError: raise ToolError("invalid_utf8")`（置于 `UnicodeDecodeError` 分支旁），并补 encode 侧代理项测试；或在 ARCH 注明该码仅覆盖解码字节。

#### N9. `jsonloss.js` 独立使用时的两个极端边界（应用内不可达）

- **位置**：`toolbox/web/static/jsonloss.js:124`（指数 token `Number(token)` 可得到 `Infinity`，无有限性检查）、`jsonloss.js:230`（number 序列化走 `JSON.stringify`，`Infinity/NaN` 输出 `null`）；对象 `toJSON()` 返回 `undefined` 时，对象键路径 `jsonloss.js:259-262` 未像数组路径（行 245-248 有 `undefined → "null"` 兜底）那样处理，可能拼出非法 token `"key":undefined`；另 `-0`/`-0.0` 的负号在 number 路径不逐字保留（行 119-124、230，`JSON.stringify(-0)==="0"`）。
- **可达性评估**：应用内数据来自服务端响应，服务端 `allow_nan=False`（`server.py:69`、`protocol.py:85`）保证不下发 `Infinity/NaN`，且 `parseLossless` 产出的是普通对象/数组（无 `toJSON`），故这些分支在当前产品中不可达；`-0` 与 `0` JSON 数值等价且服务端不产生整数负零。
- **建议**：若该文件作为可复用库交付，可在 `parseNumber` 对非有限结果抛错、在对象序列化路径补 `rendered === undefined → "null"`，并在文件头注明“仅保证服务端合法 JSON 的无损往返”；否则可保留现状但在 README/注释说明边界。

---

## 四、实现方自述偏差逐条裁定（`HANDOFF.md:69-75`，共 7 条）

| # | 自述（HANDOFF 行号） | 审核裁定 | 依据 |
| --- | --- | --- | --- |
| ① | **base64url 严格性**：容忍缺失/多余填充、拒绝非规范尾位（行 69） | **接受（实现与 ARCH:135 一致，无需修正）** | `_base64url.py:29-44` 与 ARCH:135 逐条对应；实测 `Zh==` 类非规范尾位、`====` 纯填充、模 4 余 1 均拒绝，标准 `+/` 与容忍填充被接受。**注意**：审核任务书曾写“拒绝标准 base64 的 +/”，该说法与 ARCH:135 明文“解码接受 `-`/`_` 与标准 `+`/`/`”冲突；按“ARCH 为最高优先级契约”，实现正确，任务书该表述应作废，不得据此提缺陷。 |
| ② | **JWT 安全边界**：不验签、无密钥；超大整数 `10^400` 双容错（行 70） | **部分接受，需补 1 项（M1）** | 不验签/无密钥/不联网/无密钥字段已核实；`10**400` 整数路径（`expired` 比较、整数秒差回退、大整数 JSON）实测正确。但浮点指数溢出 `1e400` 未被容错，产生 500 `invalid_result`（M1），属自述“超大数容错”未覆盖的兄弟分支，建议修复并补测。 |
| ③ | **URL 密码只回布尔**；`invalid_url` 因两工具共用而扩写文案（行 71） | **行为接受；文案/契约需闭环（M2）** | 密码脱敏经递归检查与独立向量验证，无明文泄漏（含 URL 编码形态）。共用文案扩写本身符合 ARCH:145 字面，但与 `network.url` 实际不校验百分号转义（ARCH:239 未要求）形成预期落差，按 M2 二选一处理（改文档措辞或收紧校验）。 |
| ④ | **容量单位 16 个、Decimal 400 精度、28 位有效数字**（行 72） | **接受** | 因子表 `bytes_units.py:8-25` 全整数；`1.5 MiB=1572864 B/12582912 bit`、`1.5 MiB→Kibit=8192` 等独立 KAT 全部一致；`bits/bytes` 精确串与 `result` 舍入逻辑符合 ARCH:196；仅输入宽容度见 N2（不影响正确性）。 |
| ⑤ | **date_diff 取整与分解自洽**（行 73） | **取整/分解接受；`total_*` 语义需修正或勘误（M3）** | 负亚秒 floor（-0.75s→seconds=-1、milliseconds=-750）、绝对值/带符号两套 breakdown、加权和自洽均独立验算通过。但 `total_seconds` 别名导致亚秒总量丢失，与 ARCH:231“精确总量”不符（M3），自述未提及该冗余/语义问题。 |
| ⑥ | **UUID 空串返回 `required` 而非 `invalid_uuid`**：保守遵循 ARCH（行 74） | **接受（裁定为正确，无需修正）** | ARCH:113 规定必填参数为空字符串时绑定层返回 `required`、工具不执行；ARCH:168 更针对 UUID 明文重申“空字符串仍由参数绑定层返回 `required`，纯空白字符串进入工具后返回 `invalid_uuid`”。实测 `""`→`required`、`"   "`→`invalid_uuid`，与最高优先级契约完全一致。审核任务书“空串→invalid_uuid”的初版说法被 ARCH 覆盖，实现方的偏差说明成立。 |
| ⑦ | **node 目录命令兼容垫片 `tests/js/index.js`**（行 75） | **接受** | 实测 `node --test tests/js` 在 node v22.23.2 退出 0、11/11 通过且无重复执行；垫片仅动态 `import("./jsonloss.test.mjs")`（`tests/js/index.js:9-12`），支持目录发现的新版 Node 不会把 `index.js` 当测试文件；`tests/test_js_assets.py` 另有 subprocess 兜底（4 个用例之一）。 |

---

## 五、测试质量评估

### 5.1 用例规模与分布（实测计数）

| 测试文件 | 用例数 | 覆盖重点 |
| --- | --- | --- |
| `tests/test_base64url_jwt.py` | 19（base64url 8 + jwt 11） | 已知向量、字母表/填充/尾位、UTF-8、往返、双语；JWT 全字段、过期/未来、超大整数、小数 exp 与 bool 排除、段数/空段/坏段/非对象/超大 token/无密钥参数 |
| `tests/test_url_parse.py` | 6 | 凭据脱敏、重复/空 query、中文百分号、mailto、非法输入、双语 |
| `tests/test_bytes_units.py` | 7 | 单位换算、精确字符串、负数/非法十进制、枚举与双语 |
| `tests/test_date_diff.py` | 11 | 常规/跨日/反向/相等/偏移/毫秒 floor/负亚秒/固定偏移/坏输入/DST/双语 |
| `tests/test_uuid_parse.py` | 7 | v4 固定向量、多形态、nil/max、空串 required、非法、双语 |
| `tests/test_file_compare.py` | 9 | 相同/差异 offset/不同大小/空文件/自比/CRC32/320KiB 跨块/缺失与目录字段/双语 |
| `tests/test_js_assets.py` | 4 | 静态资源、引用顺序、下载按钮 HTML、node 子进程运行 |
| `tests/js/jsonloss.test.mjs` | 11（node:test） | 大整数保真、字符串内数字、unicode、浮点、非法 JSON、缩进、BigInt 不加引号、undefined 语义、`__proto__`、compact |
| **合计** | Python 新增 **63**（59 工具 + 4 资产）；node **11** | 全量套件 **258**（基线 195 + 新增 63）双解释器全绿 |

### 5.2 优点

- 关键 KAT 来自外部标准向量而非复制实现：CRC32 `123456789→cbf43926`（CRC-32/ISO-HDLC 标准校验值）、空串 SHA-256、固定 UUID `550e8400-...`、base64 中文 `5Lit5paH`、`1.5 MiB` 换算等，具备独立判别力。
- 错误路径覆盖较扎实：字段级 `field` 归属（`path_a/path_b`）、双语消息互异断言（`assert_error` 双语言跑并 `assertNotEqual`）、DST 跳时的 skip 兜底、超大整数与大文件分块边界（280000 跨越 262144）都有真实用例。
- 前端测试覆盖了最易回归的精度问题（i64/千位整数逐字往返、`__proto__` 原型污染），并通过 `test_js_assets.py` 把 node 测试纳入 Python 全量套件（检测到 node 才运行，不污染无 node 环境）。

### 5.3 弱测试与未覆盖分支（按重要性）

1. **恒真断言**：`tests/test_url_parse.py:86`（N4），应清理。
2. **新工具无 HTTP 集成测试**：`tests/test_web.py` 不调用 7 个新工具的 `/api/run`（N6）；HTTP 专属行为（400/404/413/500 映射、原始 `+00:00` 体、信封键）目前仅靠临时探针与通用测试保证，未沉淀。
3. **JWT 浮点溢出分支缺失**：现有 `test_out_of_range_exp_keeps_comparison_and_bigint_delta`（`test_base64url_jwt.py:157`）只覆盖整数 `10**400`；没有 `1e400`/`Infinity` 字面量/数组内溢出用例，导致 M1 漏网。`test_oversized_token`（行 212）仅注册表直调，未覆盖 HTTP 413 分层（N1）。
4. **date_diff 亚秒 `total_*` 未断言**：`test_date_diff.py:41-43` 只在整秒用例校验 `total_seconds/total_milliseconds`，亚秒用例（行 86-103）不断言这两个字段，M3 因此未被发现；也缺少“total 与 seconds 关系”的契约测试。
5. **network.url 百分号与边界用例不足**：缺 `%zz`/`%E4`/`a%2`/裸 `%`、合法 IPv6 字面量（如 `http://[2001:db8::1]:8080/`）、空密码（`user:@host`）、密码含特殊字符（`p@ss:word`）、fragment 含 `#` 编码等用例；现有 `test_invalid_inputs` 覆盖了非法 IPv6 但没有合法 IPv6 成功路径。
6. **file_compare 测试目录污染项目根**（N5）；缺少“两文件长度不同且差异在重叠前缀之后/之前”的更多分块组合（现有 320KiB 用例只在块边界后翻转一个字节，未覆盖恰好 256KiB 边界两侧、一块为空、两个文件都跨多块且首差在第二块等矩阵）；未测 `PermissionError`（Windows 下构造只读/无权限文件成本高，可接受）。
7. **bytes 测试未锁定输入宽容度**：全角数字、首尾空白、`1.` 等当前实际接受的行为没有测试，N2 的“宽容 or 严格”决策一旦做出，无论收紧还是保留都缺回归保护；也未覆盖 128 字符上限边界（128 接受/129 拒绝）与 28 位有效数字舍入（ROUND_HALF_EVEN）的具体 KAT。
8. **jsonloss 边界测试**：未覆盖 `1e400`/`Infinity`（N9 应用内不可达，优先级低）、对象 `toJSON` 返回 `undefined`、循环引用（实现有 WeakSet 抛错但无测试）、`-0` 语义；node 测试与浏览器真实 `JSON.parse`/`JSON.stringify` 的等价性主要靠 11 个用例保证，建议补一个与原生序列化器在普通 JSON 夹具上逐字节 diff 的属性测试（现有 indent 用例已部分覆盖）。
9. **测试隔离小问题**：`test_file_compare.py` 在项目根建目录（N5）；多个测试类各自 `build_registry()`（无共享 fixture，开销可接受，258 测试约 5-6 秒）。

---

## 六、门禁结论与限制

### 6.1 门禁结论

# ✅ PASS-WITH-NITS（功能审核通过，建议合入前处理 3 个 Minor）

- **Blocker 0 / Major 0 / Minor 3 / Nit 9**。
- 7 个新工具主路径（成功、边界、非法、缺参、未知参数、枚举、双语、HTTP 信封、安全头、脱敏、精确数值、文件分块）经注册表 **750 项**与 HTTP **311 项**独立探针及全量 **258×2 解释器 + 11 node** 测试验证，全部通过；`core` 隔离、离线无 CDN、默认回环、无 XSS sink、无 NaN/Infinity 泄漏、无密钥字段等红线均满足。
- 3 个 Minor 均为**边界输入错误分类**（M1）、**契约文案与行为一致性**（M2）、**返回字段语义/冗余**（M3），不影响任何合法输入的计算正确性，也不构成安全漏洞；建议在 Phase 1 收尾时修复 M1（改动小、有明确复现），M2/M3 可按“改代码或勘误 ARCH”二选一闭环并补测试。9 个 Nit 可排入后续打磨。
- 实现方 7 条自述偏差中 5 条接受（①④⑥⑦ 完全接受，③⑤ 行为接受但附带 M2/M3 闭环项），② 部分接受（M1）；其中 ⑥ UUID 空串与 ① base64url 接受 `+/` 两处，审核任务书的初版说法与 ARCH 冲突，**以 ARCH 最高优先级契约为准，实现正确**。

### 6.2 未覆盖项与限制

1. **未做真实浏览器人工验收**：下载 Blob 落盘文件名/内容、剪贴板权限与降级、BigInt 在真实浏览器的渲染、窄屏 `dialog` 响应式、CSP 实际无违规，仍建议按 `HANDOFF.md:87` 由浏览器验收环节执行（本次仅完成 node 级逻辑验证、静态 XSS 扫描与 HTTP 层验证）。
2. **跨平台适配不在本报告范围**：Linux/macOS 运行时、`start.sh`、Python 3.10 兼容性、中文+空格路径在 Linux 副本的表现，以跨平台审核员报告为准；本报告仅在 Windows + Python 3.13.0/3.13.16 + node v22.23.2 实测。并行审核员留在 `audit/evidence-linux/`、`audit/evidence-x/` 的日志未被本报告引用为证据。
3. **Rust 高性能改写属 Phase 2**：本阶段未实现、未引入 cargo 构建；后续若启动，应遵守 `HANDOFF.md:89` 的约束（保留纯标准库回退、不改变 HTTP 协议与错误码、跨平台构建与资源上限），并对 `numeric.bytes`/大整数、文件哈希分块、正则/解释器等热点先做基准测量再改写。
4. **审核期间合规声明**：未修改任何源码、测试、词典、脚本或文档（本报告是项目内唯一新增写入）；未执行任何 git 写操作；未改动电源设置；未触碰 8765 端口 PID 1888；测试服务仅使用 `127.0.0.1:8811` 且已停止并确认端口释放；临时探针与夹具目录 `%TEMP%\toolbox-review-f\` 在报告完成后整个删除；结束前以 `git status --short` 复核无测试残留。

---

*附：本报告所有“实测”输出均来自 2026-12-27 本机执行；关键复现命令已内嵌于第三章对应条目，可在项目根按相同命令重新取得。*

---

## 七、返工复审记录（2026-12-27 深夜）

> 复审员：功能审核员（SubAgent）。复审方式：**只读源码/测试/文档**，独立复跑全套测试并新写临时探针（注册表直调 + 真实 HTTP 127.0.0.1:8831 + node 独立探针 + 变异测试），不依赖实现方说明。唯一项目内写入为本小节；未执行任何 git 写操作；未触碰 8765 端口 PID 1888（wslrelay，复审前后均确认在监听）。临时探针全部位于 `%TEMP%\toolbox-review-f2\`，结束前整目录删除。

### 7.1 复审结论

# ✅ PASS-WITH-NITS（返工波功能复审通过；原 12 项问题全部闭环，新发现 1 个预存 Nit）

- **原问题闭环：12/12**（M1/M2/M3 三个 Minor 全部“已修复”；N1–N9 九个 Nit 全部“已修复/已闭环”，其中 N3 采用实现方在原建议中给出的第二方案——ARCH 明确声明有意捕获 `SystemExit` 并补注册表/HTTP 双级锁定测试，代码行为未改，复审认可该处置）。
- **新发现问题计数：Blocker 0 / Major 0 / Minor 0 / Nit 1**（R1：HTTP 413 提前响应时大 body 整包发送存在连接重置时序竞争；**预存代码、非本次返工引入**，且 `HANDOFF.md:27` 已自行披露，实测真实 JWT 越界幅度下稳定返回 413）。
- 返工未引入新的契约偏差：成功/失败信封键集合、状态码映射、错误码体系、中英双语（两份词典独立复核仍各 **256** 个叶子键、差集为空）、`allow_nan=False`、1 MiB body 与 1,048,576 字符工具阈值、资源上限均保持；新增安全头与 favicon 路由为纯增量且有测试锁定，CSP 四条指令逐字未变（`server.py:185-188`），静态排查无内联脚本/样式/事件处理器/`eval`/外链资源，不存在 CSP 拦截页面功能的兼容性问题。
- 若编排者将“已披露的预存 Nit”视为接受项，本返工波可按 **PASS** 放行；本报告按首轮同口径（仍有 Nit 即 PASS-WITH-NITS）给级。

### 7.2 原问题 ID 闭环表

| ID | 原问题（摘要） | 结论 | 独立验证证据（文件:行 + 本次实测） |
| --- | --- | --- | --- |
| **M1** | JWT payload 原始数字 token `1e400` 指数溢出为 inf，`json.loads` 不触发 `parse_constant`，最终 HTTP 500 `invalid_result` | **已修复** | `jwt_decode.py:19-25` 新增 `_finite_float`（`float(token)` 后 `math.isfinite`），header/payload 两处 `json.loads` 同时挂 `parse_constant` 与 `parse_float`（`jwt_decode.py:58-67`），非有限浮点落入 `jwt_decode.py:68-69` 的 `invalid_jwt_json`。探针 4 个指定原始 payload（`{"exp":1e400}`、`{"x":1e400}`、数组 `[1e309]`、`{"exp":-1e400}`）**注册表直调与 HTTP 8831 均为 400 `invalid_jwt_json`**，无 500、响应体无 `Infinity/NaN`；`{"exp":10**400}` 整数路径仍 `ok=true`，`payload.exp` 为 Python `int`（值等于 \(10^{400}\)）、`expired` 为 bool、`expires_in_seconds` 为正整数（整数秒差回退生效），`json.dumps(allow_nan=False)` 可序列化。对抗向量 `1e99999`、`1e`+10000/100000 位指数、100000 位小数串、负超大指数均收敛为 `invalid_jwt_json`，**未发现 `OverflowError` 逃逸**；`Infinity/-Infinity/NaN` 字面量仍走 `parse_constant` 返回同一错误码。回归测试：`tests/test_base64url_jwt.py:224-240`、`tests/test_http_new_tools.py:104-126`（HTTP 用例显式手工 base64url 拼原始 JSON 字节并注释禁止 `json.dumps`，构造方法正确）。 |
| **M2** | `network.url` 不校验百分号转义，`%zz`/`%E4` 等被放行且 `%E4` 产生 U+FFFD，与共享 `invalid_url` 文案不符 | **已修复（采用“行为收紧”方案）** | `url_parse.py:12-34` 新增 `_validate_percent_encoding`：先线性检查每个 `%` 后必须两位十六进制（边界条件 `index+2 >= length` 正确覆盖尾 `%`、`a%2`），再 `unquote_to_bytes(...).decode("utf-8")` 严格 UTF-8；`url_parse.py:54-58` 对 `netloc/path/query/fragment` 四个非空组件校验，位于 `urlsplit` 取值之后、`parse_qsl/unquote` 之前，无重复解码。实测非法 9 向量（`%zz`、`%E4`、`a%2`、裸 `%`、`path%E4`、`user%zz@host`、query/fragment 内 `%E4`、截断的 `%E4%B8`）注册表与 HTTP 全部 400 `invalid_url`；合法向量全部成功：`%20`/`%E4%B8%AD` 路径与 query 解码正确（`/a b/中`、`x=中`）、fragment 保留原文 `frag%20ok`、裸中文 fragment 成功、IPv6 `http://[2001:db8::1]:8080/` 得 `hostname=2001:db8::1,port=8080`、`http://user:@host/` 得 `username=user,password_present=true`（空密码与无 userinfo 的 `false` 区分）、`http://user:p%40ss%3Aword@host/` 成功且序列化结果不含 `p%40ss%3Aword`/`p@ss:word`/`ss:word`、基础认证 `user:secret@` 结果不含 `secret`、重复 query 键顺序保留、`mailto:` 无主机名仍可用。任务书提到的**未编码裸 `p@ss:word` 形态实测也返回 200**（`urlsplit` 以最后一个 `@` 切分 userinfo，密码段不进入任何输出字段，仅回布尔，无泄漏），与“应成功”一致；ARCH:245 已说明特殊字符推荐百分号编码。另测 `;params` 形态：`urlsplit` 不拆 params，`/path;%zz` 留在 `path` 中同样被拒，无校验缺口。回归测试：`tests/test_url_parse.py:81-115`（含 netloc/query/fragment 非法向量与全部合法向量）、`tests/test_http_new_tools.py:128-135`。 |
| **M3** | `date_diff.total_seconds` 是 floor 后 `seconds` 的别名，0.75s 丢亚秒，与 ARCH“精确总量”不符 | **已修复** | `date_diff.py:41-46`：整秒差值 `total_seconds=seconds`（`int`），非整秒 `round(total_microseconds/1e6, 6)`（`float`）；`total_milliseconds` 与 floor 毫秒同源（`date_diff.py:66`）；`date_diff.py:35-38` 注释明确 breakdown 加权和等于 floor `seconds` 而非精确总量。实测：`0.750s` → `seconds=0(int)`、`milliseconds=750`、`total_seconds=0.75(float)`、`total_milliseconds=750(int)`；`-0.750s` → `-1`/`-750`/`-0.75(float)`/`-750`；`0.25s` 同口径；整秒 ±9000 两个 `total_*` 均为 `int`。8 组正负/跨日/亚秒用例（含 `-1.25s` 正确 floor 为 `-2`、`+1.25s` floor 为 `1`）的 `breakdown_signed` 加权和（days×86400+hours×3600+minutes×60+seconds）全部等于 `seconds`，`breakdown` 加权和等于 `abs(seconds)`，分量均为 int。HTTP 8831 原始响应体（未经过 `ConvertFrom-Json`/`datetime`）含 `+00:00` 且不含 `+08:00`，JSON 原文为未加引号的数字 token `"total_seconds": 0.75` / `-0.75`，整秒为 `"total_seconds": 9000`（无 `.0`）。前端全仓 grep 无 `total_seconds/total_milliseconds/breakdown` 消费方，int→float 类型细化无前端回归。ARCH:237 已重写“取整层级”契约。回归测试：`tests/test_date_diff.py:42-45、94-100、108-133`（含 `assertIs(type(...), int/float)` 与多组加权和）、`tests/test_http_new_tools.py:149-172`（原始字节断言）。 |
| **N1** | `jwt_input_too_large`（工具阈值 1,048,576 字符）经 HTTP 不可达，1 MiB body 先返回 413 | **已修复（分层文档化 + 测试锁定）** | ARCH:142 工具表与 ARCH:295 §5“体积分层（F-N1）”明确：HTTP 层 `MAX_BODY=1 MiB`（`server.py:13`、`server.py:116-117` 读取 body 前判定）先于工具阈值生效，`jwt_input_too_large` 仅注册表/CLI 可达，分层说明与代码一致、准确。实测工具阈值边界：构造 `header.payload.signature` 使总长度恰为 **1,048,576** 字符 → `ok=true`（签名段不校验），**1,048,577** 字符 → `jwt_input_too_large`；HTTP 层 `Content-Length: MAX_BODY+1` 空 body 即得 `413 request_too_large`（`tests/test_web.py:192-200` 既有测试锁定，本次复跑通过），完整大 body 与头仅发探针均收到 413 信封且服务在随后 `GET /api/tools` 仍 200。残留的大 body 传输竞争见 R1（Nit，不改变分层结论）。 |
| **N2** | `numeric.bytes` 正则 `\d` 接受全角数字，且 `.strip()`/`"1."` 宽容度未锁定 | **已修复（收紧 + 口径文档化）** | `bytes_units.py:30` 正则改为 `[0-9]`（`[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)\Z`），`bytes_units.py:58` 保留 `value.strip()`，尾点 `\.[0-9]*` 保留；ARCH:202 注明 ASCII 口径、strip 与尾点行为。实测：`１２３`（全角）与 `1e3` → `invalid_decimal`；`" 12 "` → `value="12"`、`"1."` → `"1"`、`"+12"` → `"12"`；128 个 `1` 接受（回显长度 128）、129 个拒绝；`-1` 仍为 `negative_number`；KAT 回归 `1.5 MiB→1572864 B / 12582912 bit / 12288 Kibit` 全部一致。另测全角空格 `　12　` 被 Python `str.strip()`（含 Unicode 空白）去除后接受——ARCH 写的是“`strip()` 去掉首尾空白”，未限定 ASCII 空白，行为与文档自洽，不计缺陷（信息性记录）。回归测试：`tests/test_bytes_units.py:91-113`（含 128/129 边界与 ROUND_HALF_EVEN 两条手算 KAT，复审员另用 Decimal 规则独立复算期望值一致）。 |
| **N3** | `registry.py:82-83` 与 `server.py:171` 捕获 `SystemExit` 转 `internal_error`，偏离惯例且未声明 | **已闭环（采用“ARCH 声明有意捕获 + 双级锁定测试”方案；代码行为未改）** | `toolbox/core/registry.py:82` 仍为 `except (Exception, SystemExit)`，`server.py:171` 同样保留；ARCH:132 新增“**`SystemExit` 被有意收敛为 `internal_error`**”条目，说明这是长驻 HTTP 服务稳定性的有意设计、库调用方可绕过注册表调用底层 `run()`。新增注册表级 `tests/test_protocol.py:56-66`（`SystemExit(7)` → 固定 `internal_error` 信封且 mock 被调用一次）与 HTTP 级 `tests/test_web.py:265-273`（PATCH `registry.run` 抛 `SystemExit` → 500 `internal_error`，随后正常请求仍 200，服务线程存活）。原 Nit 建议为“改为仅捕 `Exception`，**或**在 ARCH 明确声明有意捕获”，实现方选择后者并加测试，满足闭环要求。 |
| **N4** | `tests/test_url_parse.py:86` 恒真自比较断言 `assertEqual(label, label)` | **已修复** | 全文件 grep 该自比较表达式命中数为 **0**；`tests/test_url_parse.py:82-115` 新增 2 个真实行为测试（非法百分号 8 向量 + 合法编码/IPv6/空密码/特殊密码/fragment 断言），双语测试保留 `zh["name"] != en["name"]` 等真实断言。 |
| **N5** | `tests/test_file_compare.py:18` 临时目录建在项目根 | **已修复** | `tests/test_file_compare.py:17` 改为 `tempfile.mkdtemp(prefix="toolbox-compare-")`（系统 temp，无 `dir=PROJECT_ROOT`），`tests/test_file_compare.py:21-22` `tearDown` 整目录 `rmtree(ignore_errors=True)`；中文+空格覆盖保留并增强：子目录 `中文 目录`（行 18）、文件名 `a 文件.bin`/`b 文件.bin`（行 54-55）；新增 HTTP 侧 `tests/test_http_new_tools.py:33-39、182-199` 使用系统 temp 下“中文 空格 目录”与“a 文件.bin”。全量测试后 `git status` 无项目根临时目录残留，系统 temp 无 `toolbox-compare-*`/`toolbox-http-compare-*` 遗留。 |
| **N6** | 7 个新工具无 HTTP 层集成测试 | **已修复** | 新增 `tests/test_http_new_tools.py`（204 行，7 个测试方法，真实 `ToolboxServer` 临时端口 + 线程 + `HTTPConnection`，`setUpClass` 建系统 temp 中文空格夹具、`tearDownClass` 关服务并清理）。复审员 `py -3 -B -m unittest -v tests.test_http_new_tools` 亲跑 **Ran 7 tests OK**；每个工具均有成功 + 错误用例，`assert_envelope`（行 67-87）断言 `Content-Type` 主类型、`Content-Language`、状态码映射、成功/失败顶层精确键集合、`error` 精确键集合与非空 message；JWT 溢出 4 向量、URL 坏百分号、date_diff 原始 `+00:00` 字节断言、中文空格文件 HTTP 比较均在列。质量审查见 7.5。 |
| **N7** | JWT 签名段 `!!!sig` 不校验，与 ARCH“某段解码失败”措辞有张力 | **已修复（改措辞 + 锁定行为）** | `jwt_decode.py:114` 仍原样返回 `parts[2]`，仅 header/payload 两段解码（`jwt_decode.py:52-56`）；ARCH:142 改为“**签名段原文保留、不校验其字符集**（如 `!!!sig` 也原样返回）”，并把 `invalid_jwt_segment` 限定为“**仅 header/payload 两段中任一段** base64url 解码失败；签名段不参与解码与校验”。新增 `tests/test_base64url_jwt.py:217-223` 断言 `signature == "!!!sig"`；复审探针同结果。 |
| **N8** | lone surrogate encode 抛 `UnicodeEncodeError`（`ValueError` 子类）被误归为 `invalid_base64*` | **已修复** | `_shared.py:28-30` 在 `except UnicodeDecodeError` 之后、通用 `except ValueError`（行 31-32）之前新增 `except UnicodeEncodeError → invalid_utf8`，注释强调顺序。实测 `encoding.base64url` 与 `encoding.base64` 的 encode 模式输入 `"a\ud800b"`（zh-CN/en 双语）均返回 `invalid_utf8`；正常“中文”编码不受影响。HTTP 路径用 JSON `\ud800` 转义（孤立代理项无法直接编码为 UTF-8 字节，这是 HTTP 传输层固有约束）实测 **400 `invalid_utf8`**。回归测试：`tests/test_base64url_jwt.py:82-92`（双工具×双语）。 |
| **N9** | `jsonloss.js` 独立使用时 `1e400→Infinity→null`、对象 `toJSON()` 返回 undefined 可能拼出非法 `"k":undefined` | **已修复** | `jsonloss.js:128-134` 浮点 token 经 `Number(token)` 后 `Number.isFinite` 检查，非有限抛 `SyntaxError`；`jsonloss.js:269-274` 对象键序列化对 `rendered === undefined` 输出 `"null"`，与数组路径（行 255-258）一致。复审员独立 node 探针 **20/20 PASS**：`1e400/1e309/-1e400/1E9999/1e`+22 位指数均抛 `SyntaxError`，`1e3=1000`、`1e-400` 下溢为 0 不抛；对象/嵌套对象/数组内 `toJSON→undefined` 分别输出 `{"a": null}`、`{"a":{"b":null}}`、`[null]`，产物不含裸 `undefined`；原大整数 i64 逐字、`__proto__` 不污染（实测解析对象以自身属性持有 `__proto__`，`Object.prototype` 无 `polluted`）等回归全过。新增 node 用例 `tests/js/jsonloss.test.mjs:111-125`；原 11 个用例全部保留，现文件 13 个 + `app_filter.test.mjs` 2 个 = **15**。 |

### 7.3 新增测试质量专项审查（任务第 5、6 项）

1. **`tests/test_http_new_tools.py`（7 方法）——断言真实有效，非恒真、非“只断言不抛异常”。** 期望值全部为硬编码 KAT（`中文→5Lit5paH`、`1.5 MiB→1572864`、固定 UUID `550e8400-...` 的 version=4、`9000` 秒、固定中文空格文件名），错误用例精确断言 `error.code` 与 HTTP 状态码；`assert_envelope` 对 Content-Type/Content-Language/顶层与 error 键集合做精确集合比较，不存在“仅断言不抛异常即通过”的空壳。JWT 溢出用例（行 110-126）显式手工拼原始 JSON 字节并注释禁止 `json.dumps`，正确避开 `Infinity` 字面量分支。
2. **`tests/js/app_filter.test.mjs`（2 用例）——断言真实有效，且经变异测试证明非恒真。** 该文件用 `vm.runInNewContext` 加载**真实的** `toolbox/web/static/app.js`，手写 DOM 桩驱动 `#search` 的 `input` 事件，断言零匹配分组的 `hidden/open`、`#no-matches.hidden`、计数 `summary span.textContent`、清空后 `wasOpen` 恢复（含 `dataset.wasOpen` 被删除）以及匹配时折叠组展开并记忆原状态。复审员在 `%TEMP%\toolbox-review-f2\mut\` 镜像目录中做变异：未变异副本 **2/2 pass**；把 `app.js:107` 的修复行 `group.open = count > 0;` 回退为旧实现 `if (count) group.open = true;` 后，**用例 1 立即失败（tests 2 / pass 1 / fail 1）**，证明该测试能捕获 X-N2 回归。
3. **“用被测函数自身生成期望值”排查：未发现循环预言机。** 本轮新增/修改的 16 个跟踪文件测试方法 + 7 个新文件方法中：换算/编码/日期/偏移期望值均为独立硬编码 KAT；`breakdown_signed` 加权和属于“内部一致性不变量”，且对照的 `seconds` 期望值在每个用例中独立硬编码（如 `-86400`、`-90000`、floor 亚秒 `1/-2`），不是用被测输出反推；分块偏移 `256KiB`/`256KiB+50` 由夹具构造（`chunk` 常量与翻转下标）独立算出；`"1"*128` 同时作为输入与 B→B 恒等换算的期望回显，属恒等变换的合理断言而非自生成预期。
4. **测试计数核对**：`git diff -U0 -- tests` 中跟踪测试文件新增 `def test_` **16** 个，未跟踪 `test_http_new_tools.py` 含 **7** 个，合计 **+23**，与 258→281 完全对账；node 由 11 增至 **15**（jsonloss +2、app_filter +2）。

### 7.4 契约回归与返工夹带改动审查（任务第 6 项）

- **信封/状态码**：HTTP 成功 `{"ok":true,"result":...}`、失败 `{"ok":false,"error":{code,message}}` 精确键集合在成功、400（M1/M2/N2/N8/坏 JSON）、404（unknown_tool）、413 上逐一验证；`unknown_tool=404`、`internal_error/invalid_result=500`、其余 400、超限 413 的映射未变（`server.py:140-141`）。
- **错误码/双语**：本轮修复全部复用既有错误码（`invalid_jwt_json`/`invalid_url`/`invalid_utf8`/`invalid_decimal`），**未新增错误码**；独立复核 `toolbox/locales/zh-CN.json` 与 `en.json` 各 **256** 个叶子键、键集合差集为空；5 个相关错误码 zh/en 消息非空且互异，`invalid_url` 中文文案已包含“每个 % 后需两位十六进制数字”，与新行为一致。
- **allow_nan**：`server.py:70` 仍 `json.dumps(..., allow_nan=False)`；M1 修复后 inf 在工具层被拒，探针所有 HTTP 响应体与注册表结果（`allow_nan=False` 序列化）均无 `Infinity/NaN`。
- **资源上限**：`MAX_BODY=1 MiB`（`server.py:13`）、JWT `_MAX_TOKEN=1,048,576`（`jwt_decode.py:10`）未变；M2 校验为对 ≤1 MiB 组件的线性扫描 + 一次严格 UTF-8 解码，无回溯/无放大；bytes 正则仍限制在 ≤128 字符输入；新增测试服务均用临时端口且 `shutdown/server_close/join` 与 `rmtree` 清理完整。
- **安全头/指纹/favicon（并行安全轨改动，复审顺带做契约检查）**：`server.py:82-85` `version_string()` 固定返回 `Toolbox`；`server.py:179-188` 统一追加 `Cache-Control: no-store`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY` 与逐字固定的 CSP（`default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`），对首页、静态资源、`/api/tools`、成功/错误 POST 五类响应实测全部存在且值精确；`/static/favicon.svg` 走 `STATIC_FILES` 白名单精确路由（`server.py:15-20、161-165`），`resolve()` 后校验父目录且 `is_file()`，无路径穿越面；SVG 仅 306 字节、纯静态元素、无脚本/外链。`index.html:8` 新增 favicon `<link>`。
- **其他夹带改动（均为增量、测试全绿）**：`toolbox/__main__.py` 启动时对 stdout/stderr `reconfigure(utf-8, errors="replace")`（`hasattr`+`try/except` 守卫，`tests/test_web.py:295-313` 以 `PYTHONIOENCODING=cp1252` 子进程锁定中文 `--help`）；`expression.py:51` 给 `_round` 非 int 第二参数补 `field="round"`（并行 C-M1，zh/en 模板 `error.expression_function` 均含 `{field}`，另一调用点 `expression.py:214` 也传 `name`，无遗漏渲染 `None` 的分支）；`app.js:107` 零匹配分组显式折叠（见 7.3 变异测试）；`启动工具箱.bat` 两个解释器探测均加 ≥3.10 版本门槛并以 `%PYCMD%` 透传（纯脚本改动，未在本次复审中重复执行 bat，以其字节/语法检查与全量 Python 测试为准）。
- **core 隔离**：grep `toolbox/core/*.py` 无 `web`/`ui` 导入，红线保持。

### 7.5 新发现问题

#### R1（Nit，预存代码、非本次返工引入；`HANDOFF.md:27` 已自行披露）HTTP 413 在客户端整包发送超大 body 时存在连接重置时序竞争，个别客户端可能读不到结构化 413

- **位置**：`toolbox/web/server.py:116-117`（`Content-Length > MAX_BODY` 时在 `self.rfile.read(size)` **之前**直接 `_error(413)`）→ `_handle` 发送响应后连接关闭（`server.py:168-192`，`BaseHTTPRequestHandler` 默认 HTTP/1.0、不读请求体）。
- **复现（2026-12-27 深夜，127.0.0.1:8831，本机 loopback）**：
  1. 仅发送请求头（声明 `Content-Length: 1048676`，不发 body）：稳定收到完整 `HTTP/1.0 413` + 安全头 + `{"ok": false, "error": {"code": "request_too_large", ...}}`（495 字节）。
  2. `http.client` 整包发送精确尺寸 body 扫描：`MAX_BODY+1`、`+48`（即 JWT token 1,048,577 字符的真实越界幅度，body=1,048,624）、`+1024`、`+262144`、`+1048576` 均收到 `status=413 code=True`；`+65536` 一次复现 `ConnectionAbortedError [WinError 10053]`（服务端未读 body 即关闭，内核在未读接收缓冲上发 RST，客户端发送途中被中止，来不及读响应）。结果具时序/缓冲相关性，重复运行可能变化。
  3. 边发送边 `select` 读取的交错客户端：6 个尺寸均先读到 `HTTP/1.0 413` 状态行（部分响应体在 RST 时被截断）。
  4. 异常后 `GET /api/tools` 仍 200、53 个工具，服务线程/进程存活。
- **影响评估**：仅回环、无安全影响、服务不崩；真实业务中唯一接近上限的 JWT 工具经 HTTP 越界幅度仅约 48 字节，实测稳定收到 413；其他文本参数正常输入远小于 1 MiB。仅当用户粘贴数 MB 级文本且客户端整包发送时，浏览器/fetch 可能表现为网络错误而非结构化 413 文案。
- **建议（可选打磨）**：对略超限的 body（如声明长度 ≤ `MAX_BODY`+2 MiB）在回 413 前先 `self.rfile.read(min(size, 上限))` 排空请求体再响应，避免 RST；对声明长度极大的请求保持快速拒绝并可在响应中显式 `Connection: close`；或维持现状但在 ARCH/API 文档注明“超限请求可能在客户端侧表现为连接重置”。`tests/test_web.py:199-200` 目前以空 body + 伪造 `Content-Length` 的头探针方式锁定 413，恰好规避了该竞争，可补一条“整包发送 +1 字节”的客户端测试观察平台行为。

**信息性观察（不计级，无需修改）**：① 全角空格 U+3000 被 `str.strip()` 当作首尾空白去除，与 ARCH 现行“strip() 去掉首尾空白”表述一致；② 未编码的裸 `p@ss:word` 因 `urlsplit` 末位 `@` 切分而被接受，密码不进入任何响应字段，任务书亦要求该形态成功；③ 本轮新增安全头为纯增量，CSP 静态兼容性排查无阻断项，但复审员未做真实浏览器人工复测（与首轮 6.2 限制相同，建议浏览器验收时确认下载 Blob 与 `dialog` 交互）。

### 7.6 最终测试统计与实际执行命令（均为本复审员本次亲自运行）

| 命令（项目根 `C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`，PowerShell 7.6.4） | 结果 |
| --- | --- |
| `py -3 -B -m unittest discover -s tests -t . -q`（Python 3.13.0 官方） | **Ran 281 tests in 4.217s — OK**（exit 0） |
| `python -B -m unittest discover -s tests -t . -q`（PATH 默认 Doubao 沙箱 Python 3.13.16） | **Ran 281 tests in 4.549s — OK**（exit 0） |
| `node --test tests/js`（node v22.23.2） | **tests 15 / pass 15 / fail 0**（jsonloss 13 + app_filter 2） |
| `py -3 -B -m unittest -v tests.test_http_new_tools` | **Ran 7 tests — OK**（7/7，含 4 个 JWT 溢出子测试向量） |
| `node --test --test-reporter spec tests/js` | 15 个用例逐条列名全部 ✔，含 2 个新 app_filter 与 2 个新 jsonloss 用例 |
| `node tests/js/index.js`（目录垫片直跑） | tests 15 / pass 15 / fail 0，exit 0，无重复执行 |
| 独立探针 `%TEMP%\toolbox-review-f2\probe_all.py`（注册表 5 节 + HTTP 8831 端到端） | **PASS=329 / FAIL=0**（首跑 4 个 FAIL 经核对全部为探针自身断言错误：3 处把 `password_present` 中的子串 “word” 误判为密码泄漏、1 处把 `-1.25s` 的 floor 期望值误写为 -1；修正后全绿，被测产品代码无失败） |
| 独立 node 探针 `probe_jsonloss.mjs` | **20/20 PASS**（N9 修复 + 大整数/原型污染回归） |
| 413 尺寸扫描 `probe_413.py` | 头仅请求稳定 413；整包发送时序竞争见 R1；交错客户端均收到 413 状态行；异常后服务存活 |
| app_filter 变异测试（TEMP 镜像） | 未变异 2/2 通过；回退 `app.js:107` 修复后 1 pass / 1 fail，证明用例有效 |
| 双语词典独立复核（内联 Python 叶子键遍历） | zh 256 / en 256，`only_zh=[]`、`only_en=[]` |

服务与合规：复审 HTTP 服务仅使用 `127.0.0.1:8831`（首次 PID 22444，后续两次短时重启用于补充 HTTP 抽查，均 `Stop-Process -Force` 回收），结束后 `Get-NetTCPConnection -LocalPort 8831` 确认无监听；**8765 端口 PID 1888（wslrelay）复审前后均在监听，未对其执行任何操作**；未执行 `git add/commit/checkout/reset` 等写操作（仅 `git status/log/diff` 只读命令）；项目内唯一写入为本第七节，`audit/phase1-consistency-review.md`、`audit/evidence-x/`、`docs/`（含 `FEATURE_TRIAGE.md`）等并行 Agent 产物未修改、未评审其内容；临时目录 `%TEMP%\toolbox-review-f2\`（含探针、镜像、服务日志与 PID 文件）在本报告完成后整目录删除；`git status --short` 复核项目内无探针/临时目录残留（测试自身的 `__pycache__` 由 `-B` 抑制且被 gitignore）。

### 7.7 复审员最终意见

返工波对首轮 3 个 Minor 与 9 个 Nit 的处置**真实、完整、可验证**：修复均落在正确层级（M1 在 JSON 解析回调、M2 在解析前组件校验、M3 在总量计算与契约文档、N8 在异常捕获顺序、N9 在 JS 解析/序列化双路径），并配套了硬编码 KAT 与 HTTP 端到端回归；新增测试质量经逐行审查与变异测试确认有效，未发现循环预言机或恒真断言；全量 281×2 解释器 + 15 node 复跑全绿，契约红线无回归。唯一遗留 R1 为**预存的、已被实现方自行披露的 Nit 级传输健壮性问题**，不阻塞本次返工验收。

**复审结论：PASS-WITH-NITS（返工范围等同通过；R1 可排入后续打磨，无需返工波返工）。**
