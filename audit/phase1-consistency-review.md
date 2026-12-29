# Phase 1 总体一致性 + 架构红线审计报告

- **审计角色**：Phase 1 独立审计员（总体一致性 / 架构红线，只读审计）
- **审计时间**：2026-12-27 22:40–23:05（UTC+8，本机时间）
- **审计对象**：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`（路径含中文与空格，作为非 ASCII/空格路径验收用例）
- **基线提交**：`9d753a6ea5cf36258b15e3212634658ecb267d1a`（`git log` 仅此 1 个提交，提交信息："基线：Phase1 53工具+无损JSON前端+下载按钮+README与启动脚本（Win双解释器258测试/Node11通过，Linux 3.10/3.12复核）"；`git ls-files` = 137 个跟踪文件）
- **审计环境**：Windows 11 本机 <HOSTNAME>，PowerShell 7.6.4；`py -3` = Python 3.13.0（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`），PATH `python` = 3.13.16（Doubao 沙箱运行时），node v22.23.2；另有在线 Linux 云主机 `vm`（Python 3.10.12 / 3.12.11）用于跨版本入口语义旁证
- **审计方式**：独立临时脚本（`%TEMP%\toolbox-review-c\s1–s5`，审计结束后整体删除）+ 只读命令 + 8813 端口独立 HTTP 冒烟；未修改任何项目文件、未执行任何 git 写操作、未触碰 8765 端口 PID 1888（`wslrelay`，WSL 中继）
- **唯一项目写入**：本报告 `audit\phase1-consistency-review.md`

---

## 0. 门禁结论（摘要）

| 项 | 结论 |
| --- | --- |
| **门禁结论** | **PASS-WITH-NITS** |
| Blocker | **0** |
| Major | **0** |
| Minor | **5**（M1 边缘错误消息渲染 `None`；M2 bat 版本校验与 README/ARCH 表述不符且存在回退逻辑缺口；M3 ARCH 对 `total_*` 的"精确总量"措辞与实现不符；M4 HANDOFF 仍称"未初始化 git"；M5 ARCH 测试目录树漏 `tests/test_misc.py`） |
| Nit | **5**（N1 恒真断言；N2 测试在项目根建临时目录；N3 README 安全头摘要漏列 3 条 CSP 指令；N4 README 示例端口 8765 与本机占用/统一端口不一致；N5 可选纵深防御头缺失） |
| 架构红线（9 项） | **全部合规**，无违规项；N5 为非强制加固建议，不构成违规 |
| 测试复跑 | Python **258 tests OK**（3.13.0 与 3.13.16 各一次）；Node **11/11 pass**；`tests.test_i18n` 2/2 OK |
| 注册表事实 | **53 个工具 / 9 组**，组计数与 README、ARCH 状态行、HANDOFF **完全一致**；ID 与顺序与 README 表格逐行一致，无缺失/多余 |
| i18n | zh-CN.json / en.json 各 **256 个叶子键**，键集合、占位符、enum choice、group 键**完全对齐**，en.json 零汉字；119 个静态错误码全部闭环 |
| 冒烟 | 8813 端口 14 项用例：13 项符合预期；M1 缺陷被实测复现（中英双语均出现字面量 "None"） |

**总体评价**：项目完成度高，架构契约（纯标准库、注册表唯一入口、core 不依赖 web、双语、回环默认、离线、CSP、请求体上限与 Host/Origin 校验、无损 JSON 前端）在代码层面全部落地并有真实测试锁定；文档数字与磁盘高度一致。发现的问题均为边缘文案、文档措辞/遗漏与测试卫生级别，不影响主流程、安全边界与跨平台基线。**建议在 Phase 1 收尾前修掉 M1、M2（改动小、用户可感知），M3–M5 与 N 项可作为文档/测试清理批次一并处理，不阻塞进入功能与跨平台专项审核。**

---

## 1. 审计范围、方法与命令清单

### 1.1 通读的契约与实现文件

- 文档：`ARCH.md`（337 行，架构契约，审计基准）、`HANDOFF.md`（139 行）、`README.md`（282 行）
- 核心：`toolbox/tools/__init__.py`、`toolbox/core/{model,protocol,registry}.py`、`toolbox/i18n.py`
- Web：`toolbox/web/{server,views}.py`、`toolbox/web/templates/index.html`、`toolbox/web/static/{app.js,app.css,jsonloss.js}`
- 词典：`toolbox/locales/{zh-CN,en}.json`
- 测试：`tests/` 全部 21 个 `test_*.py`（重点 `test_i18n.py`、`test_web.py`、`test_js_assets.py`、`test_regex.py`、`test_url_parse.py`、`test_file_compare.py`、`test_uuid_parse.py`、`test_base64url_jwt.py`、`test_date_diff.py`）、`tests/js/index.js`、`tests/js/jsonloss.test.mjs`
- 启动脚本：`启动工具箱.bat`、`start.sh`；根目录 `.gitattributes`、`.gitignore`

### 1.2 独立执行的命令与脚本（均为只读或临时目录写入）

```powershell
# 测试复跑（项目根，PowerShell 7）
py -3 -B -m unittest discover -s tests -t . -q          # Ran 258 tests OK（5.293s, exit 0）
python -B -m unittest discover -s tests -t . -q        # Ran 258 tests OK（6.224s, exit 0）
py -3 -B -m unittest tests.test_i18n -v                # Ran 2 tests OK
node --test tests/js                                    # tests 11 / pass 11 / fail 0
py -3 -B -m tests                                       # Ran 258 tests OK（验证 ARCH:309 入口，3.13.0）

# 注册表 / 文档 / i18n / 红线 / 卫生（临时脚本，输出重定向到 %TEMP%\toolbox-review-c\out1–out4.txt）
py -3 -B s1_registry_i18n.py     # 注册表全量 dump、README 机器对账、词典 parity、键引用
py -3 -B s2_arch_i18n.py         # 错误码闭环、import 审计、危险调用、CSP、前端 sink、open 编码
py -3 -B s3_tests_docs_hygiene.py # core 导入解析、测试计数/skip/网络/tempfile、文档数字、脚本字节
py -3 -B s4_closure.py           # 占位符-ToolError 传参闭环、恒真断言、上限常量、README 数字

# 8813 端口 HTTP 冒烟（独立 python.exe 后台启动，验完 Stop-Process 并确认端口释放）
& "C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe" -B -m toolbox --port 8813 --no-browser
py -3 -B s5_smoke.py 8813        # 14 项原始 HTTP 响应取证（含原始响应体，规避 PS 日期反序列化）

# 交付卫生
git log --oneline; git rev-parse HEAD; git ls-files; git status --short
git hash-object -- <file>; git rev-parse HEAD:<file>     # screenshots/ 与 tests/fixtures/ 12 个 blob 比对
Get-NetTCPConnection -State Listen -LocalPort 8799,8801,8802,8803,8813,8765
Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='node.exe'"
cmd /c "启动工具箱.bat --help"                           # 实测 bat 探测与透传（exit 0）
```

- 云主机 `vm` 仅做一项旁证：用与 `tests/__main__.py` 相同的 `unittest.main(module=None)` 垫片在 `/tmp` 最小复现包上验证 `python3 -m tests` 在 **3.10.12 / 3.12.11** 均能发现并运行测试（均 Ran 1 test OK），未向项目目录写入任何内容。
- 审计期间 `git status --short` 全程仅见并行审计员的未跟踪目录 `?? audit/evidence-x/`（未读取改动、未删除、未触碰）；本报告写入后新增 `?? audit/phase1-consistency-review.md`（审计允许的唯一写入）。

---

## 2. 注册表事实与 README 对账

### 2.1 总量与分组计数（`BUILTIN_TOOLS` 实测，`toolbox/tools/__init__.py:35-89`）

| 组 ID（注册顺序） | 工具数 | ARCH.md:3 / README §4 / HANDOFF:5 | 结论 |
| --- | ---: | --- | --- |
| `encoding` | 11 | 11 | 一致 |
| `hash` | 9 | 9 | 一致 |
| `numeric` | 4 | 4 | 一致 |
| `text` | 7 | 7 | 一致 |
| `format`（目录名 `formats/`，组 ID 为单数，ARCH.md:217 有说明） | 3 | 3 | 一致 |
| `time` | 4 | 4 | 一致 |
| `network` | 5 | 5 | 一致 |
| `interpreter` | 4 | 4 | 一致 |
| `misc` | 6 | 6 | 一致 |
| **合计** | **53** | **53** | 一致 |

`GET /api/tools` 实测返回**裸 JSON 数组**（非 `{ok,result}` 信封，与 ARCH.md:271 一致），`n=53`，分组计数同上；每项键为 `group, group_name, id, name, name_en, name_zh, params`（冒烟用例 1）。

### 2.2 全量 ID / 中文名 / 参数键（审计脚本从 `BUILTIN_TOOLS` 直接导出；`*` = 必填，`def=` = 默认值，枚举仅列取值）

| # | ID | 注册表中文名（name_zh） | 参数（键:类型；*必填；默认/枚举） |
| --: | --- | --- | --- |
| 1 | `encoding.base64` | Base64 编解码 | `text`:text*；`mode`:enum `encode,decode` def=encode |
| 2 | `encoding.base64url` | Base64URL 编解码（无填充） | `text`:text*；`mode` def=encode |
| 3 | `encoding.jwt` | JWT 解码（不验签） | `token`:text*（多行） |
| 4 | `encoding.base32` | Base32 编解码 | `text`:text*；`mode` def=encode |
| 5 | `encoding.hex` | 十六进制编解码 | `text`:text*；`mode` def=encode |
| 6 | `encoding.url` | URL 编解码 | `text`:text*；`mode` def=encode |
| 7 | `encoding.html` | HTML 实体 | `text`:text*；`mode` def=encode |
| 8 | `encoding.charset` | 字符集转换与乱码修复 | `text`:text*；`mode` `convert,convert_hex,repair` def=convert；`source` `utf-8,gbk,utf-16,latin-1` def=gbk；`target` 同枚举 def=utf-8 |
| 9 | `encoding.unicode_escape` | Unicode 转义 | `text`:text*；`mode` def=encode；`style` `u,x` def=u |
| 10 | `encoding.morse` | 摩斯电码 | `text`:text*；`mode` def=encode |
| 11 | `encoding.rot13` | ROT13 字母转换 | `text`:text*；`mode` def=encode |
| 12 | `hash.md5` | MD5 摘要 | `text`:text def='' |
| 13 | `hash.sha1` | SHA-1 摘要 | `text`:text def='' |
| 14 | `hash.sha256` | SHA-256 摘要 | `text`:text def='' |
| 15 | `hash.sha512` | SHA-512 摘要 | `text`:text def='' |
| 16 | `hash.hmac` | HMAC 消息认证码 | `text`:text def=''；`key`:string*；`algorithm` `md5,sha1,sha256,sha512` def=sha256 |
| 17 | `hash.crc32` | CRC32 校验和 | `text`:text def='' |
| 18 | `hash.file` | 文件哈希 | `path`:string*；`algorithm` `md5,sha1,sha256,sha512,crc32` def=sha256 |
| 19 | `hash.compare` | 两个文件比对 | `path_a`:string*；`path_b`:string*；`algorithm` 同 file 枚举 def=sha256 |
| 20 | `hash.uuid4` | 生成 UUID v4 | 无参数 |
| 21 | `numeric.base` | 整数进制转换 | `value`:string*；`from_base` `2,8,10,16,36` def=10；`to_base` 同 def=2 |
| 22 | `numeric.bitwise` | 按位运算与移位 | `op`:enum* `and,or,xor,not,shl,shr`；`left`:string*；`right`:string；`base` 进制枚举 def=10 |
| 23 | `numeric.ieee754` | IEEE 754 浮点位模式 | `value`:string*；`precision` `single,double` def=double；`mode` `encode,decode` def=encode |
| 24 | `numeric.bytes` | 容量单位换算 | `value`:text*；`from_unit` 16 单位 def=B；`to_unit` 同 def=KiB（`bit,Kibit,Mibit,Gibit,Tibit,B,KiB,MiB,GiB,TiB,PiB,KB,MB,GB,TB,PB`） |
| 25 | `text.stats` | 中英文字符、词和行统计 | `text`:text def='' |
| 26 | `text.frequency` | 词频统计（汉字与英文单词） | `text`:text def=''；`case_sensitive`:bool def=false |
| 27 | `text.dedup` | 文本去重 | `text`:text def=''；`mode` `line,character` def=line |
| 28 | `text.sort` | 文本排序 | `text`:text def=''；`mode` `line,character,length` def=line；`reverse`:bool def=false |
| 29 | `text.case` | 大小写转换 | `text`:text def=''；`mode` `upper,lower,title,capitalize,swapcase` def=upper |
| 30 | `text.diff` | 文本逐行对比 | `old`:text def=''；`new`:text def='' |
| 31 | `text.regex` | 正则表达式测试器 | `pattern`:text*；`text`:text def=''；`replacement`:text def='' |
| 32 | `format.json` | JSON 格式化、压缩与校验 | `text`:text*；`mode` `format,minify,validate` def=format |
| 33 | `format.xml` | XML 格式化 | `text`:text* |
| 34 | `format.csv_json` | CSV 与 JSON 互转 | `text`:text*；`mode` `csv_to_json,json_to_csv` def=csv_to_json |
| 35 | `time.timestamp` | 时间戳与日期互转 | `value`:string*；`mode` `to_datetime,to_timestamp` def=to_datetime；`unit` `seconds,milliseconds` def=seconds；`timezone`:string def=UTC |
| 36 | `time.date_diff` | 日期时间差计算 | `start`:text*；`end`:text*；`timezone`:string def=local |
| 37 | `time.timezone` | 时区换算 | `value`:string*；`from_tz`:string def=UTC；`to_tz`:string def=local |
| 38 | `time.cron` | Cron 表达式解析（未来 5 次） | `expression`:string*；`start`:string def=''；`timezone`:string def=local |
| 39 | `network.cidr` | IP 与 CIDR 计算 | `cidr`:string* |
| 40 | `network.url` | URL 解析 | `url`:string* |
| 41 | `network.tcp` | TCP 端口探测 | `host`:string*；`port`:int*；`timeout`:int def=3 |
| 42 | `network.dns` | DNS 查询 | `hostname`:string* |
| 43 | `network.http` | HTTP GET 状态与响应头 | `url`:string*；`timeout`:int def=5 |
| 44 | `interpreter.expression` | 表达式求值器 | `program`:text*；`step_limit`:int def=10000 |
| 45 | `interpreter.brainfuck` | Brainfuck 解释器 | `code`:text*；`input`:text def=''；`step_limit`:int def=100000 |
| 46 | `interpreter.lisp` | mini-Lisp 解释器 | `program`:text*；`step_limit`:int def=100000 |
| 47 | `interpreter.stack_vm` | 栈式虚拟机与汇编器 | `program`:text*；`step_limit`:int def=100000 |
| 48 | `misc.color` | 颜色格式互转 | `value`:string*；`source` `auto,hex,rgb,hsl` def=auto；`target` `hex,rgb,hsl,all` def=all |
| 49 | `misc.endian` | 字节序翻转 | `value`:string*；`mode` `integer,hex` def=integer；`bits`:int def=32；`operation` `swap,display` def=swap；`byte_order` `big,little` def=big |
| 50 | `misc.codepage` | 字符集转换与乱码修复 | `text`:text def=''（注意：此处非必填，与 `encoding.charset` 不同）；`mode` `convert,convert_hex,repair` def=convert；`source`/`target` 6 枚举 `utf-8,gbk,gb18030,utf-16le,utf-16be,latin-1`，均 def=utf-8 |
| 51 | `misc.randstr` | 安全随机字符串 | `length`:int def=16；`charset` 9 枚举 `letters,digits,lower,upper,alphanumeric,symbols,hex,base64,all_chars` def=alphanumeric |
| 52 | `misc.naming` | 命名风格互转 | `text`:string*；`target` `snake_case,camelCase,PascalCase,kebab-case,CONSTANT_CASE,Title Case` def=camelCase |
| 53 | `misc.uuid` | UUID 解析与校验 | `value`:text* |

### 2.3 与 README.md §4 工具清单的机器对账

- README 共 **9 个分组标题**，各组标注数量与表格实际解析数量 **9/9 全部相等**（11/9/4/7/3/4/5/4/6）。
- 9 个组内工具 **ID 序列与注册表顺序逐行完全一致**（脚本逐组 `OK 组 <g> ID 顺序完全一致 (n)`），**无缺失、无多余、无顺序错位**。
- 中文名存在 **24 处编辑性扩写**（README 在注册表短名后追加括号说明），例如：
  - `encoding.base64url`：README「Base64URL 编解码（无填充，RFC 4648 §5）」 vs 注册表「Base64URL 编解码（无填充）」
  - `encoding.jwt`：README「JWT 解码（**不验签**）」（含 Markdown 加粗） vs 注册表「JWT 解码（不验签）」
  - `hash.file`：README 追加「（分块流式读取）」；`text.regex` 追加「（子进程隔离 + 超时）」；`network.url` 追加「（查询参数、端口、用户名脱敏）」；`misc.uuid` 追加「（URN/花括号/大写/ nil/max）」等，共 24 处。
- **裁定**：这些差异是文档目录的说明性扩写，不构成工具身份不一致，记为 **Nit/Info（N-文档）**，无需阻塞；若追求严格单一事实源，可让 README 由注册表生成或统一括注口径。
- README 其余工具数表述（:8、:17、:79）均为 53；ARCH.md:3、ARCH.md:322、HANDOFF.md:5、:41 均为 53，未发现当前状态下的旧数字"46/52"。

---

## 3. 双语词典一致性（i18n parity）

### 3.1 结构 parity（独立脚本比对 `zh-CN.json` / `en.json`）

| 检查项 | 结果 |
| --- | --- |
| 叶子键数量 | zh-CN **256** / en **256** |
| 仅 zh 有 / 仅 en 有 | **无 / 无**（键集合完全相同） |
| `{placeholder}` 集合 | **全部一致**（`string.Formatter` 逐键解析，含顺序无关的字段集合比较） |
| 空值键 | **无**（两语均非空字符串） |
| `enum choice.*` 键 | 注册表全部枚举值均有 `choice.<值>`，无缺失、无未被使用的孤立 choice 键 |
| `group.*` 键 | 9 个分组均有 `group.<id>`，无缺失、无多余 |
| en.json 汉字残留 | **无**（键与值全文扫描零汉字；专有名词如 JWT/Base64 等本就为拉丁字母） |
| `tests.test_i18n` | 2 个测试方法通过：`test_keys_and_placeholders_match`（键/非空/占位符）、`test_builtin_groups_and_choices_need_no_fallback`（分组名与枚举标签双语齐全） |

### 3.2 代码引用闭环

- 静态收集 `ToolError("code")` / `message_key="code"` / `_error(status, code)` 中的错误码去重 **119 个**，**"代码使用但词典缺失" = 0**。
- 动态拼接点共 5 处，均已人工核实闭环：
  1. `core/protocol.py:76` → `error.{message_key}`；
  2. `core/registry.py:50` → `group.{spec.group}`；
  3. `core/registry.py:63` → `choice.{choice}`（`fallback=choice` 兜底）；
  4. `web/server.py:82` → `error.{code}`（含 `forbidden`、`not_found`、`invalid_request`、`request_too_large`、`internal_error`）；
  5. `web/views.py:92` → `web.{key}`，其 `key` 元组（views.py:93-99，25 个）加 `app.title`、`web.language_name`、`catalog.empty`、`web.count` 经脚本逐一核对**两语均存在**。
- 表面"孤儿/缺失"码的误报已全部排除：
  - `invalid_base64/base32/hex/url/html/morse/base64url` 等由 `tools/encoding/_shared.py:29` 的 `f"invalid_{key}"` 动态生成，词典键齐全；
  - `text/regex.py:33` 的 `ToolError(response["error"])` 透传子进程错误码 `invalid_regex` / `invalid_regex_replacement` / `regex_result_too_large`（连同 `regex_timeout`、`regex_worker_failed`），`error.*` 键两语均在（实测 `error.invalid_regex` 等 3 键 True/True）；
  - 首轮粗扫报告的 `charset_repair_encode`、`charset_source_check`、`invalid_codepage_hex` "缺键"是脚本未加 `error.` 前缀的误报，加前缀后两语均存在。
- 前端 `app.js` / `jsonloss.js` 中的中文仅出现在**代码注释**（共 10 行，如 app.js:223 无损解析说明），无面向用户的硬编码文案；`index.html` 所有可见文本均为 `$placeholder`，由 `views.py` 转义后填充；`app.js` 运行时使用的 `dataset.*`（copied/downloaded/failed/running/empty/elapsed/label 等）全部来自服务端渲染的 `data-*` 属性（`dataset.theme` 为 JS 自身在 `<html>` 上设置，app.js:54）。

### 3.3 新增 7 工具相关键

7 个新工具：`encoding.base64url`、`encoding.jwt`、`network.url`、`numeric.bytes`、`time.date_diff`、`misc.uuid`、`hash.compare`（另有配套 `hash.file` 与下载前端）。新增错误码：`invalid_base64url`、`jwt_input_too_large`、`invalid_jwt`、`invalid_jwt_segment`、`invalid_jwt_json`、`negative_number`、`invalid_decimal`、`invalid_uuid`，以及 `invalid_url` 文案扩写（ARCH.md:145 明确为 `encoding.url` 与 `network.url` 共用）、4 条 `file_*` 消息的 `{field}` 占位、16 个容量单位 `choice.*` 键、`web.download/downloaded/download_failed`。上述键在两份词典中均成对存在（256/256 parity 与 119 码闭环覆盖），中英译文齐全。

---

## 4. 文档一致性问题清单（位置 / 现状 / 应然 / 严重级）

> 代码与测试类问题见 §9 问题登记总表；本节只列文档。行号以审计时磁盘版本为准。

| ID | 位置 | 现状（证据） | 应然 | 严重级 |
| --- | --- | --- | --- | --- |
| **M2** | `README.md:29`；`ARCH.md:320`；`启动工具箱.bat:8-25` | README 称 bat"自动寻找 `py -3` 启动器或 PATH 上的 `python`，**并校验版本 ≥ 3.10**"。实际 bat 对 `py -3` 仅执行 `py -3 --version` 探测存在性（:8-12），**不校验版本**；版本判断 `sys.version_info >= (3,10)` 只存在于 `python` 回退分支（:14-18）。且 `py -3` 探测成功后直接 `goto run`，若 `py -3` 指向 3.9 而 PATH `python` 是 3.13，不会再尝试后者。ARCH.md:320 括号"（要求 `sys.version_info >= (3, 10)`）"挂在 `python` 之后尚可读作仅修饰回退分支，但同句"命中后以 `python -B -m toolbox %*` 透传"与实际 `%PYCMD% -B -m toolbox %*`（bat:27，可能是 `py -3`）不符，表述不精确。实测 `cmd /c "启动工具箱.bat --help"` 经 `py -3` 路径 exit 0、帮助双语正常。 | 二选一：①给 `py -3` 探测也加版本校验（如 `py -3 -c "import sys; raise SystemExit(0 if sys.version_info>=(3,10) else 1)"`），版本不达标时落到 `python` 回退；②若保持现状，把 README:29 改为"先探测 `py -3`（存在即使用，不校验版本），否则探测 `python` 并校验 ≥3.10"，并修正 ARCH:320 的命令表述为 `%PYCMD% -B -m toolbox %*`。 | **Minor**（边缘解释器组合下的友好性/回退缺口；不影响 3.10+ 正常环境） |
| **M3** | `ARCH.md:231`；实现 `toolbox/tools/time/date_diff.py:34-37,53-55`；冒烟用例 7/7b | ARCH 称 `total_seconds`/`total_milliseconds` 为"**精确总量**"。实现中 `seconds = total_microseconds // 1_000_000`（向下取整整数秒）、`milliseconds = total_microseconds // 1_000`，而 `total_seconds`/`total_milliseconds` 只是二者的**同值别名**（:53、:55）。冒烟原始响应体：`-0.75s` 输入（end 早于 start）返回 `"seconds": -1, "total_seconds": -1, "milliseconds": -750, "total_milliseconds": -750`；即负亚秒时 `total_seconds=-1` 而非 `-0.75`。同条 ARCH 前半句已正确描述 `seconds` 向下取整（含 -0.75s→-1），"精确总量"措辞与该语义自相矛盾。 | 改文档为"`total_seconds`/`total_milliseconds` 为 `seconds`/`milliseconds` 的同值整数别名（均为向下取整；毫秒在输入毫秒精度下精确），需要亚秒小数请使用 `start_iso/end_iso` 或 `milliseconds`"；或在代码中补充真正的浮点/微秒精确字段并加测试。 | **Minor**（文档契约语义误导；代码行为本身与 ARCH 前半句及测试一致，见 §8 裁定②） |
| **M4** | `HANDOFF.md:9`（当前 2026-12-27 章节） | 仍写"……未新增顶级分组（沿用现有 9 组）；未引入第三方依赖，**未初始化 git**，未删除 `screenshots/` 与 `tests/fixtures/`"。实测项目已是 git 仓库，仅 1 个提交 `9d753a6`（137 个跟踪文件），`git status` 可正常运行。 | 将"未初始化 git"更新为当前事实（如"已建立本地基线提交 9d753a6，仅只读使用 git"），或删除该过时表述。 | **Minor**（交接文档过时，可能误导后续 agent 以为无版本控制） |
| **M5** | `ARCH.md:62-88`（tests/ 目录树） | 目录树列出 **20** 个 `test_*.py`，磁盘实际 **21** 个；机器比对（basename 级）唯一缺失为 **`tests/test_misc.py`**（15,337 B，29 个 `def test_`，在 discover 套件内，258 计数已包含）。同树也未列 `audit/`、`screenshots/`、`.gitignore`、`.gitattributes`（后四者属支撑/证据文件，影响更小，可一并补注或注明"仅列源码与测试"）。 | 在 ARCH 测试树补 `test_misc.py 颜色/字节序/字符集/随机串/命名/UUID 解析等杂项工具用例`；如保持树为"源码视图"，在树标题注明未列支撑目录。 | **Minor**（契约文档的测试清单不完整；不影响测试执行） |
| **N3** | `README.md:239` | 安全头摘要写"固定 `Content-Security-Policy: default-src 'self'`、`X-Content-Type-Options: nosniff`、`Cache-Control: no-store`"，CSP 仅列 1 条指令；代码 `server.py:175-178` 与 ARCH 体系内的完整值为 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`（冒烟逐字比对 `True`）。 | README 补全为完整 CSP 字符串或加"完整策略见 ARCH.md"指引。 | Nit |
| **N4** | `README.md:74` | CLI 示例使用 `--port 8765`；本机审计时 8765 被无关的 WSL 中继 `wslrelay` PID 1888 监听（按要求未触碰），且 README 快速开始（:56-59）与 HANDOFF 冒烟统一使用 8799。 | 示例端口统一改为 8799（或 8800 段），避免用户照抄时在本机撞端口。 | Nit |
| 旧数字合规性 | `HANDOFF.md:95-130` vs `HANDOFF.md:55` | 旧数字"46"出现于 :97、:118、:123、:125、:127，"194"于 :122，"226"于 :130，均位于 :95 显式归档横幅（"以下为上一轮交接原文，其中'46 个工具'等数字反映当时状态"）之后，**合规**。当前章节 :55 的"基线 195 + 新增 63"是增量口径算式（当前值 258 正确，$258-195=63$ 自洽），但"195"出现在归档段之外，且 git 只有一个提交、无法从版本史复核该基线，建议措辞改为"上一轮交接基线 195（非 git 提交）"以免与 `9d753a6` 混淆。 | 建议性文字优化，不计缺陷。 | Info/Nit |
| 其他已核对一致项 | `ARCH.md:3,85,309-322`；`README.md:8,17,79,187-200,206-227`；`HANDOFF.md:5,34,41,55-57,64` | 状态行 53 与 9 组计数、node 11 项、测试入口表（`python3 -m tests`/`py -3 -m tests`，已在 3.13 与云主机 3.10/3.12 验证）、bat/sh 字节与行尾、测试命令、目录结构（README §6）、256 键表述均与磁盘/实测一致；README §5 与 HANDOFF:64 的 256 键、258/11 测试数一致。 | 无需修改。 | — |

### 4.1 启动脚本与实际文件一致性（专项核对）

- `启动工具箱.bat`：611 B，**29 个 CRLF、0 裸 LF、0 裸 CR、无 BOM、纯 ASCII**（与 ARCH.md:320 一致）；`chcp 65001`、`cd /d "%~dp0"`、`py -3` 探测、`python` 版本校验、失败英文提示 + `pause`、`%PYCMD% -B -m toolbox %*` 透传、异常退出 `pause` 均与 ARCH 描述相符（版本校验范围问题见 M2）。
- `start.sh`：656 B，**纯 LF、0 CR、无 BOM、纯 ASCII**（与 ARCH.md:321 一致）；`python3` 与 `python` **均**做 `sys.version_info >= (3,10)` 校验（:8-18），`exec "$PY" -B -m toolbox "$@"`（:26），失败向 stderr 提示并 `exit 1`。
- `.gitattributes` 已强制 `*.sh eol=lf`、`*.bat/*.cmd/*.ps1 eol=crlf`、图片二进制，行尾策略有版本控制保障。

---

## 5. 架构红线逐项合规表

> 方法：AST 解析 + 正则扫描 + 人工读码 + 8813 黑盒冒烟交叉验证。结论"合规"均附可复核证据。

| # | 红线（ARCH 契约） | 结论 | 证据 |
| --: | --- | --- | --- |
| ① | `toolbox/` 下所有 import 仅限标准库与项目内模块，第三方 import = 0 | **合规** | AST 全量扫描：第三方 import **0 个**；出现的外部模块仅 `json/re/socket/pathlib/http.server/urllib.parse/dataclasses/collections.abc/subprocess/sys/time/hmac/hashlib/base64/binascii/decimal/datetime/zoneinfo/ipaddress/...` 等标准库；`toolbox/web` 亦仅用标准库 + 项目内 `..core/..i18n/.views`。 |
| ② | `core/` 不得导入 `web`（也不得导入 `tools`） | **合规** | 导入解析（out3 §1）：`core/__init__.py`→`core.model/registry`；`protocol.py`→`json/re`、`..i18n`、`core.model`；`registry.py`→`re/collections.abc`、`..i18n`、`core.model/protocol`。**无任何 `..web` / `web` 导入**。（注：s2 粗扫脚本曾把 `..i18n` 行误挂到"core→web"标题下，经 out3 AST 解析证伪，特此说明。） |
| ③ | 工具只经 `toolbox/tools/__init__.py` 的 `BUILTIN_TOOLS` 登记，无散落注册/装饰器/动态导入旁路 | **合规** | 全仓 grep：`BUILTIN_TOOLS` 仅出现于 `tools/__init__.py:35`（定义）与 `:93`（`build_registry()` 返回 `ToolRegistry(BUILTIN_TOOLS)`）；无 `@register`、无 `registry.register(` 调用、无 `importlib`/`__import__`/`import_module`；`registry.py:17` 对 ID 做正则校验 `^[a-z][a-z0-9_-]*(?:\.[a-z0-9_-]+)*$`，重复 ID/空分组/单语名称等注册期拒绝。 |
| ④ | 无 `eval/exec/pickle/marshal/shelve`、无 `shell=True`/`os.system`；正则子进程必须列表参数 + stdin JSON + 超时 | **合规** | 精确 AST 扫描内建 `eval/exec/compile/__import__` 调用：**NONE**（out2 的 18 个 `compile` 命中全部是 `re.compile` 属性调用）；无 `pickle/marshal/shelve/os.system/subprocess(shell=True)`。唯一子进程 `tools/text/regex.py:19-26`：`subprocess.run([sys.executable, "-I", "-S", "-B", str(_WORKER)], input=json.dumps(request).encode("ascii"), stdout=PIPE, stderr=DEVNULL, timeout=1, check=True)`——列表参数、隔离标志、stdin JSON（`json.dumps` 默认 `ensure_ascii=True`，中文转义为 ASCII，编码安全）、stderr 丢弃、1 秒超时、`check=True` 齐备；`TimeoutExpired→regex_timeout`（:28-29），`OSError/CalledProcessError/JSONDecodeError→regex_worker_failed`（:30-31），worker 错误码经 `ToolError(response["error"])` 透传且词典闭环（§3.2）。`tests/test_regex.py:71-81` 用真实灾难性回溯 `(a+)+$` + 30 个 `a` 验证 5 秒内返回 `regex_timeout` 且后续请求恢复；`:67-69` mock `OSError` 验证不回退宿主执行。 |
| ⑤ | HTTP 成功/失败信封结构未被改动 | **合规** | 成功：`{ok:true,result:<data>}`（`server.py:132-133`，冒烟 7/10 实测）；失败：原样透传注册表失败 `{ok:false,error:{code,message}}`（`server.py:135`，冒烟 8/9/11/12/13 实测）。状态码映射：`unknown_tool→404`、`internal_error/invalid_result→500`、其余业务错误 400（`server.py:134`）；`/api/tools` 为裸数组（`server.py:154`，ARCH:271 明确，非信封）。请求体必须恰好含 `{"tool","args"}` 且 `args` 为对象（`server.py:122-129`；字段名是 **`args`** 不是 `params`，ARCH.md:272 示例与 `app.js:220` 一致）。 |
| ⑥ | CSP 字符串逐字符合 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'` | **合规** | `server.py:175-178` 字面量与要求**逐字相同**；冒烟响应头 `CSP exact: True`（含空格与分号）。无 `unsafe-inline`/`unsafe-eval`；模板无内联 `<script>`、无 `on*` 属性、无 `style=` 属性；`app.css` 无 `http(s)://`、`@import`、`url()` 外链（s2 扫描 0 命中）。 |
| ⑦ | 默认 host 127.0.0.1（回环），端口默认 0 | **合规** | `__main__.py:11` 与 `server.py:43`（`ToolboxServer(host="127.0.0.1", port=0)`）；冒烟启动后仅监听 127.0.0.1:8813；README:233 明示无认证、`--host 0.0.0.0` 仅限可信网络。 |
| ⑧ | 服务端不打印请求体/密钥；日志静默；500 不泄漏异常细节 | **合规** | `log_message` 被静默（`server.py:78-79`）；全仓唯一 `print` 为 `__main__.py:21` 启动 URL（冒烟 server stdout 仅 `http://127.0.0.1:8813/`，stderr 为空）；无 `logging` 配置、无请求体/参数输出。500 统一 `internal_error` 通用消息（`server.py:162-166`），`tests/test_web.py:207-213` mock `RuntimeError("private detail")` 断言响应不含该细节且服务后续请求正常。HMAC 工具返回仅 `digest.hex()`（`hmac_tool.py:12`），不回显 `key`；前端密码控件 `app.js:206-209` 在收集参数时立即清空 `field.value`（`views.py:39` 渲染 `type="password"` + `autocomplete="off"`），README:234 声明与实现一致。 |
| ⑨ | 所有用户可见文本走 i18n（模板/JS 无硬编码面向用户字符串） | **合规** | 见 §3.3：模板全部 `$placeholder` 服务端替换；JS 中文仅注释；错误消息经 `translate` 双语；`tests/test_web.py:89-113` 覆盖语言优先级、显式 `lang`、非法/重复 `lang` 的 400 与错误语言；`test_i18n` 锁定词典 parity。`index.html` 的 `aria-keyshortcuts="/"` 为按键符号，非文案。 |

### 5.1 其他 Web 安全边界（冒烟 + 读码）

- **请求体上限**：`MAX_BODY=1MiB`（`server.py:13`）；拒绝 `Transfer-Encoding`、重复/非数字/非 ASCII `Content-Length`（`:101-111`）；`Content-Length > 1MiB` 返回 **413 `request_too_large`**（`:110-111`，`test_web.py:191-192` 用 `MAX_BODY+1` 锁定）。
- **JSON 解析加固**：重复键经 `object_pairs_hook=_unique_fields` 拒绝（`:57-61,118`，冒烟用例 13 与 `test_web.py:185-186` 覆盖重复 `args`/重复 `text`）；`NaN/Infinity` 经 `parse_constant=_reject_constant` 拒绝（`:64-65,118`）；响应序列化 `allow_nan=False` 双保险（`server.py:69` 与 `core/protocol.py:85`，扫描共 2 处）；非法 UTF-8 体→400（`test_web.py:185` 的 `b"\xff"`）。
- **Host/Origin 校验**：`server.py:85-98` 要求唯一 Host 且权威名匹配本机套接字地址/配置 host（回环时额外允许 `localhost`），`Origin` 必须缺失或与 Host 同源；冒烟：伪造 `Host: other.invalid`→403 `forbidden`，`Origin: null`→403；`test_web.py:194-196` 锁定。
- **静态文件白名单与穿越防护**：仅 `/static/{app.css,app.js,jsonloss.js}` 三个白名单文件（`:15-19`），`resolve()` 后校验 `parent == STATIC_DIR` 且为文件（`:155-159`）；冒烟 `/static/../server.py`、`/static/%2e%2e/toolbox/__main__.py` 均 **404**；`test_web.py:198-205` 另覆盖 `%2e%2e/templates/index.html` 与反斜杠变体 `..%5Cserver.py`、目录与 `.gitkeep`。
- **安全响应头实测**：`Content-Type: text/html; charset=utf-8`、`Content-Language: zh-CN`（HTML/JSON 均发，`server.py:170-171`）、`Cache-Control: no-store`、`X-Content-Type-Options: nosniff`、完整 CSP。**未发送** `Referrer-Policy` 与 `X-Frame-Options`（见 N5；ARCH 与 README 均未要求这两个头，不构成契约违规）。
- **前端注入面**：全仓无 `innerHTML/outerHTML/insertAdjacentHTML/document.write/eval/new Function`（s2 扫描 0 命中），工具结果一律 `textContent`（`app.js:122,130`）；服务端元数据经 `views.escape`（`views.py:53,66,81,87,92` 等），`test_web.py:157 test_html_escapes_metadata` 锁定。
- **下载文件名**：`app.js:147-155` 用 `Blob([result.textContent], {type:"application/json;charset=utf-8"})` + `URL.createObjectURL`，`anchor.download = toolbox-${toolId}.json`；`toolId` 取自当前激活面板的 `dataset.tool`（`app.js:153`），该值由服务端从注册表 ID 渲染（`views.py:53`），且 ID 受 `registry.py:17` 正则约束（仅小写字母/数字/下划线/连字符/点，不含 `/ \ :` 等路径字符），不存在路径穿越；下载按钮仅在 `ok` 时启用（`app.js:132`，`test_web.py:129-130` 校验初始 `disabled` 与双语标签）。
- **文件类工具边界（设计说明，非缺陷）**：`hash.file`/`hash.compare` 按用户给定路径只读打开任意本机普通文件（256 KiB 分块，ARCH.md:182-185、README:235 明示"仅限本机读取、不修改不上传"）。**ARCH 未要求目录沙箱/允许根目录**，且服务默认回环、无认证，属本地单用户工具箱的设计取舍；若未来以 `--host 0.0.0.0` 开放局域网，应重新评估任意文件读取面（Host/Origin 校验可挡浏览器跨站，但挡不住非浏览器客户端），README:233 已有"可信网络"警告。

### 5.2 资源上限抽查（防资源耗尽）

| 资源 | 上限/机制 | 证据 |
| --- | --- | --- |
| 正则输入总量 | pattern+text+replacement ≤ 1,048,576 字符，否则 `regex_input_too_large` | `text/regex.py:15-16`；`test_regex.py:63-65` |
| 正则执行时间 | 子进程 1 秒超时杀进程，`regex_timeout` | `regex.py:11,24,28-29`；`test_regex.py:71-81` |
| 正则结果/替换预览 | worker 侧结果上限，超限 `regex_result_too_large`（测试用 50,000 字符替换触发） | `test_regex.py:65`；错误码双语闭环 |
| 格式工具输出 | `FormatOutput` 超 `32*1024*1024 = 33,554,432` 字符抛 `format_output_too_large`（与 ARCH.md:219 一致） | `formats/_shared.py:16-20` |
| Cron 表达式长度 | ≤ 512 字符 | `time/cron.py:54` |
| 表达式/解释器步数 | `interpreter.expression` 默认 10,000 步；brainfuck/lisp/stack_vm 默认 100,000 步（注册表默认值，§2.2），另有栈/磁带/输出/整数上限错误码（`vm_stack_limit/vm_output_limit/lisp_depth_limit/...`，out2 错误码清单） | 注册表 dump；`tests/test_interpreter.py`（20 用例） |
| JWT 输入 | ≤ 1,048,576 字符，否则 `jwt_input_too_large` | ARCH.md:136；`encoding/jwt_decode.py:39` |
| 容量单位输入 | value 长度 ≤128，`decimal.Decimal` 精度 400，输出 ≤28 位有效数字 | ARCH.md:196；`test_bytes_units.py`（7 用例） |
| HTTP 体 | 1 MiB（见 §5.1） | `server.py:13,110` |
| JSON 数值 | 拒绝 NaN/Infinity；响应 `allow_nan=False` | `server.py:64-69`、`protocol.py:85` |

---

## 6. 交付卫生、进程与端口核查

### 6.1 Git 与跟踪文件

- `git log --oneline`：仅 `9d753a6` 一个提交；`HEAD=9d753a6ea5cf36258b15e3212634658ecb267d1a`；`git ls-files` = **137**。
- `git status --short`（本报告写入前）：仅 `?? audit/evidence-x/`（并行审计员的未跟踪证据目录，**未触碰**）；本报告写入后增加 `?? audit/phase1-consistency-review.md`。
- `git ls-files` 中**无** `__pycache__/`、`*.pyc`、`.tmp`、临时探针；`audit/evidence-linux/linux-evidence.log` 是**已跟踪的跨平台审计证据**（非遗留日志），`audit/evidence-x/` 为未跟踪证据。
- `.gitignore` 覆盖 `__pycache__/`、`*.py[cod]`、`.pytest_cache/`、虚拟环境、`build/dist`、`*.tar.gz`；**未**忽略测试在项目根创建的 `compare 临时 *` 目录（见 N2），崩溃残留会出现在 `git status`。

### 6.2 资产完整性（相对基线 blob 哈希）

对 `screenshots/` 9 张 PNG 与 `tests/fixtures/` 3 个夹具执行 `git hash-object`（工作区 blob SHA1）与 `git rev-parse HEAD:<path>` 比对，**12/12 全部 OK**（`i18n-en.png`、`i18n-zh-CN.png`、`visual-dark/drawer/error/light/mobile-tool/mobile/workspace.png`；`factorial.lisp`、`fib.lisp`、`print_1_to_5.asm`），审计未修改既有截图与夹具。

### 6.3 端口与进程（审计冒烟后回收）

| 端口 | 状态 |
| --- | --- |
| 8799 / 8801 / 8802 / 8803 | 审计开始前即空闲，结束后复查仍 **free** |
| 8813（本次冒烟专用） | 启动 PID 43872；14 项用例执行后 `Stop-Process -Force`，复查 **PORT 8813 freed**、进程不存在 |
| 8765 | 监听者 **PID 1888 = `wslrelay`**（WSL 中继，非本项目进程），按要求**未触碰**，仅记录 |

- `Get-CimInstance Win32_Process` 过滤 `python.exe/pythonw.exe/node.exe` 且 `CommandLine` 含"计算机行业工具箱"：**无残留进程**。
- 项目根目录清单干净：仅 `.git/`、`.gitattributes`、`.gitignore`、`ARCH.md`、`HANDOFF.md`、`README.md`、`audit/`、`screenshots/`、`tests/`、`toolbox/`、`start.sh`、`启动工具箱.bat`；**无实现方遗留的临时脚本、日志、探针或下载文件**（`audit/` 下为两份审计证据目录）。

---

## 7. 测试体系健康

### 7.1 规模与计数口径对账

- `tests/` 下 **21** 个 `test_*.py`；AST 统计 `def test_` 共 **258** 个；`unittest discover` 实测 **Ran 258 tests OK**（3.13.0 与 PATH `python` 3.13.16 两次一致）。三者口径一致：本套件无参数化展开（`subTest` 不计为独立用例），故"文件数 / def 数 / discover 数"可直接对账。
- 21 个文件的 `def test_` 分布（合计 258，脚本统计）：

| 文件 | 用例 | 文件 | 用例 |
| --- | --: | --- | --: |
| test_base64url_jwt.py | 19 | test_misc.py | 29 |
| test_bytes_units.py | 7 | test_network.py | 7 |
| test_date_diff.py | 11 | test_numeric.py | 16 |
| test_encoding.py | 18 | test_protocol.py | 3 |
| test_encoding_extended.py | 18 | test_regex.py | 8 |
| test_file_compare.py | 9 | test_text.py | 15 |
| test_formats.py | 17 | test_time.py | 14 |
| test_hashing.py | 14 | test_url_parse.py | 6 |
| test_i18n.py | 2 | test_uuid_parse.py | 7 |
| test_interpreter.py | 20 | test_web.py | 14 |
| test_js_assets.py | 4 | | |

- Node 侧：`tests/js/jsonloss.test.mjs` 内 **11** 个 `test()`，`node --test tests/js` → **tests 11 / pass 11 / fail 0 / skipped 0**（node v22.23.2；与 `audit/evidence-x/win-node-tests.log` 一致）。
- `python -m tests` 入口（ARCH.md:309 表格所列）在本机 3.13.0 实测 Ran 258 OK；云主机最小垫片复现确认 3.10.12 / 3.12.11 同样自动发现（§1.2），跨版本入口声明成立。

### 7.2 跳过/预期失败与外网依赖

- 条件 `skipTest` 仅 **3** 处：`test_date_diff.py:134`、`test_time.py:136`（缺 IANA tzdata 时）、`test_js_assets.py:61`（缺 node 时）；**无 `expectedFailure`**。本机 tzdata 与 node 均可用，复跑输出无 skipped 计数，即 3 个分支本次均未触发。
- 无外网依赖：`test_network.py` 的 socket 用例仅连 `127.0.0.1` 本机回环服务器（:83 起 `http://127.0.0.1:{port}/check`），`192.168.x/10.x` 为 CIDR 计算字符串；`test_url_parse.py` 中 `example.com` 仅作 URL 解析输入字符串（含 `https://user:p%40ss@example.com...` 脱敏用例），不发起连接；`test_web.py` 用随机端口本地 `ThreadingHTTPServer`（`test_web.py:17-24`）。
- 临时目录：`test_hashing.py` 4 处使用系统默认 `tempfile.TemporaryDirectory()`（:108/117/126/144）；**唯一例外**是 `test_file_compare.py:18` 在**项目根下** `tempfile.mkdtemp(prefix="compare 临时 ", dir=PROJECT_ROOT)`（为覆盖中文+空格路径），tearDown（:22-23）`rmtree`，全套跑完 `git status` 干净、无 `compare*` 残留；README:200 与 HANDOFF:30 已披露该做法。问题定级 **N2**（与"测试临时目录一律走系统 temp"的审计通用准则有偏差，且 `.gitignore` 未覆盖崩溃残留）。

### 7.3 关键断言真实性（防恒真/空断言）

- `test_web.py:129-133`：断言下载按钮初始 `disabled`、按钮文案与 `data-downloaded/data-download-failed` 均等于词典译文（非恒真）；`:184-192` 覆盖畸形 JSON/非法 UTF-8/null/重复键/类型错误 → 400 与 1MiB+1 → 413；`:194-196` Host/Origin 403；`:198-205` 静态 MIME（含 `?v=1` 查询串）与 6 类穿越/未知路由 404；`:207-213` 500 不泄漏异常细节且服务存活；`:217+` 随机端口、`--no-browser` 与端口释放。
- `test_js_assets.py:36-56`：jsonloss.js 200 + `text/javascript` + 含 `parseLossless/stringifyLossless`；首页脚本顺序 `jsonloss.js` 早于 `app.js`（`assertLess(html.index(...))`）；下载按钮 `id` 与英文标签真实存在；`:58-76` 以列表参数、`cwd=PROJECT_ROOT`、60 秒超时真实执行 `node --test tests/js`，仅在 node 缺失时 skip。
- **唯一恒真断言**：`tests/test_url_parse.py:86` `self.assertEqual(tool["params"][0]["label"], tool["params"][0]["label"])`（自比较，两参数语法相同，永远通过）；真正的双语断言在 :89-90（中英 `name` 与 `label` 不相等）。记 **N1**，建议删除 :86。
- `test_regex.py` 见 §5 红线④（真实超时与恢复，非 mock 空转）；`test_hashing.py:125-127` 存在一百万个 `a` 的流式哈希用例（`test_million_a_sha256_with_bounded_reads`），验证分块边界。

---

## 8. 实现方自述偏差裁定（6 项）

| # | 自述偏差 | 裁定 | 证据与理由 |
| --: | --- | --- | --- |
| ① | `misc.uuid` 空串返回 `required` 而非 `invalid_uuid` | **接受** | ARCH.md:168 明确："空字符串仍由参数绑定层返回 `required`，纯空白字符串进入工具后返回 `invalid_uuid`"；`core/protocol.py:70` 必填文本空值先于工具执行返回 `required`；`misc/uuid_parse.py:24,27` 对纯空白/非法值抛 `invalid_uuid` 并传 `field="value"`；`tests/test_uuid_parse.py:69-73` `test_empty_string_is_required_by_protocol` 锁定该行为（注释说明"全局参数绑定契约"）。实现与契约、测试三者一致。 |
| ② | `time.date_diff` 加权自洽 + 负亚秒向下取整 | **接受行为；文档措辞需改（M3）** | `date_diff.py:34-37` 以微秒整数整除得到向下取整的 `seconds/milliseconds`，`_decompose`（:12-20）按绝对值分解、`breakdown_signed` 同号，保证加权和等于 `seconds`；冒烟：+2.5h → `seconds=9000`、`breakdown` 2h30m；-0.75s → `seconds=-1`、`milliseconds=-750`、`breakdown={seconds:1}`（绝对值）、`breakdown_signed={seconds:-1}`，与 ARCH.md:231 前半句及 `test_date_diff.py`（11 用例，含负亚秒/固定偏移/DST）一致。唯一问题是同条"total_* 精确总量"措辞（M3）。 |
| ③ | JWT 只解码不验签；超大 `exp`（如 $10^{400}$）容错 | **接受** | ARCH.md:136 明确不接受密钥、不验签，`times` 仅收集数字且非 bool 的 `iat/exp/nbf`，时间越界 ISO 为 `null` 但不整体失败，`expires_in_seconds` 浮点越界回退整数秒差；`jwt_decode.py:39` 输入上限；`tests/test_base64url_jwt.py:158-172` 用 `10**400` 未来/过去 exp 锁定：未来 `expires_in_seconds` 为 int 且 >0、`utc/local` 为 `null`；过去为负 int；`:178-179` 非数字 exp 时 `expired/expires_in_seconds` 为 `null`；`:145` 锁定输出键集合恰好 6 个、无密钥字段。冒烟用例 10（普通 exp=1999999999）返回 header/payload/signature/times/expired/expires_in，本机时区 `+08:00` 转换正常。 |
| ④ | `network.url` 复用 `invalid_url` 并扩写文案 | **接受** | ARCH.md:145 明确"`invalid_url` 为 `encoding.url` 与 `network.url` 共用的通用错误码，消息同时覆盖百分号转义、协议、主机与端口非法"；`network/url_parse.py:16,23,26` 三类失败均抛 `invalid_url`；`zh-CN.json`/`en.json` 该键为扩写后的通用文案（parity 已验证）；`test_url_parse.py:74-78` 对 7 类非法 URL 锁定同一错误码。 |
| ⑤ | `tests/js/index.js` 目录垫片 | **接受** | `tests/js/index.js` 仅 13 行：动态 `import("./jsonloss.test.mjs")`，失败打印错误并 `process.exitCode=1`；注释说明兼容部分 Node 22 小版本把显式目录参数按 CJS 入口解析的行为，支持目录发现的新版本只收集 `*.test.mjs` 不会重复执行；ARCH.md:86 与 :316 已记载；本机 node v22.23.2 `node --test tests/js` 11/11 通过（垫片未造成重复执行，否则用例数会翻倍）。 |
| ⑥ | PowerShell 时区显示"假象"（ISO 被显示成 `+08:00`） | **接受为客户端反序列化显示问题，非服务端缺陷** | 本次用 `http.client` 取**原始响应体**复核（冒烟用例 7）：`start_iso/end_iso` 为 `2026-12-27T10:00:00+00:00`、`...12:30:00+00:00`，服务端按 UTC 瞬时差与输入 `timezone=UTC` 正确输出偏移；JWT `times[].utc` 为 `2033-05-18T03:33:19Z`、`local` 为 `2033-05-18T11:33:19.000+08:00`（本机 Asia/Shanghai），符合"UTC 与本机时区 ISO 字符串"契约。HANDOFF.md:62 所述 `Invoke-RestMethod/ConvertFrom-Json` 自动反序列化为本地 `DateTime` 再格式化的显示效应成立。 |

---

## 9. 问题汇总与门禁结论

### 9.1 问题登记总表（按严重级）

| ID | 级别 | 文件:行号 | 问题 | 修复建议 |
| --- | --- | --- | --- | --- |
| M1 | **Minor** | `toolbox/tools/interpreter/expression.py:49-51`（缺陷点）；文案 `toolbox/locales/zh-CN.json:51`、`en.json:51`；同类正确调用见 `expression.py:214` | `_round()` 在第二参数为非 int（如 `round(1.5, 1.5)`、`round(1.5,"x")`）时 `raise ToolError("expression_function")` **未传 `field`**，而 `error.expression_function` 模板含 `{field}`，两语均向用户渲染字面量 "None"。8813 冒烟实测：中文「函数调用参数不正确：None。」、英文「Invalid function arguments: None.」（HTTP 400，错误码正确，无崩溃）。`tests/` 全量 grep `expression_function`/`round(1.5` **无任何测试覆盖该分支**，故未被 258 套件拦截。 | 改为 `raise ToolError("expression_function", "round")`（与 :214 传函数名的口径一致；若模板语义是参数名则传 `"ndigits"`，并同步文案）；在 `tests/test_interpreter.py` 增加 `round(1.5, 1.5)` 双语用例，断言消息不含 `"None"` 且 `field` 正确；可在 `test_i18n.py` 增加"所有含占位符的错误码调用点必须传参"的静态/注册表级检查，防止同类回归。 |
| M2 | **Minor** | `README.md:29`；`ARCH.md:320`；`启动工具箱.bat:8-25`（逻辑缺口在 :8-12 与 :14-18 的分支关系） | 见 §4 M2：bat 对 `py -3` 不做版本校验且命中即 `goto run`，旧版 `py -3` 会阻断更新版 `python` 回退；文档"两个探测都校验 ≥3.10"的表述过度承诺；ARCH:320 命令名表述不精确。 | 给 `py -3` 探测加同款版本检查，不达标则继续探测 `python`；或修正 README/ARCH 措辞；同步 ARCH:320 的 `%PYCMD%` 透传描述。 |
| M3 | **Minor** | `ARCH.md:231`；`toolbox/tools/time/date_diff.py:53,55`（别名）、`:34-37`（取整） | "`total_seconds`/`total_milliseconds` 精确总量"与"二者为向下取整整数别名"的实现不符；负亚秒 `total_seconds=-1`。 | 改文档措辞（推荐，行为与测试自洽），或补精确亚秒字段 + 测试。 |
| M4 | **Minor** | `HANDOFF.md:9` | 当前章节仍称"未初始化 git"，实际已有提交 `9d753a6`。 | 更新为当前 git 事实。 |
| M5 | **Minor** | `ARCH.md:62-88` | 测试目录树漏列 `tests/test_misc.py`（29 用例）；`audit/`、`screenshots/`、`.gitignore`、`.gitattributes` 亦未在树中说明。 | 补列 `test_misc.py` 并注明树的范围；支撑目录可加一行说明。 |
| N1 | Nit | `tests/test_url_parse.py:86` | 恒真自比较断言 `assertEqual(label, label)`。 | 删除该行（:89-90 已有有效双语断言）。 |
| N2 | Nit | `tests/test_file_compare.py:18`（tearDown :22-23） | 在项目根 `mkdtemp(dir=PROJECT_ROOT)` 建中文+空格临时目录；虽正常清理且 README 已披露，但崩溃残留不被 `.gitignore` 忽略。 | 改用系统 `tempfile.mkdtemp()` 后在其下创建"中文 空格"子目录（仍覆盖非 ASCII 路径，且不写项目目录）；或在 `.gitignore` 增加 `compare 临时 */`。 |
| N3 | Nit | `README.md:239` | CSP 摘要仅写 `default-src 'self'`，漏列 `frame-ancestors/base-uri/form-action`。 | 补全为完整策略或指向 ARCH。 |
| N4 | Nit | `README.md:74` | CLI 示例端口 8765 在本机被 WSL 中继占用，且与统一示例 8799 不一致。 | 改为 8799（或文档注明端口可换）。 |
| N5 | Nit（可选加固，**非违规**） | `toolbox/web/server.py:167-178` | 响应未带 `Referrer-Policy: no-referrer` 与 `X-Frame-Options: DENY`；ARCH/README 均未要求。现代浏览器下 CSP `frame-ancestors 'none'` 已提供点击劫持防护，缺 XFO 仅影响老旧浏览器；`Referrer-Policy` 可减少外站 Referer 泄漏（本站无外站资源，风险很低）。 | 纵深防御可在 `_handle` 统一增加两个响应头并在 `test_web.py` 加断言；不阻塞验收。 |

**计数：Blocker 0 / Major 0 / Minor 5 / Nit 5。**

### 9.2 门禁结论

**PASS-WITH-NITS**。

- 架构红线 9 项**全部合规**（§5），未发现第三方依赖、core→web 反向依赖、注册旁路、危险执行原语、信封/契约篡改、CSP 偏差、回环默认失效、密钥/请求体日志泄漏或前端注入面。
- 测试与文档数字高度一致（53 工具 / 9 组 / 258 Python / 11 Node / 256 双语键 / 119 错误码），且关键安全断言真实有效；8813 黑盒冒烟与静态扫描、单元测试三方互证。
- 放行建议：M1（用户可见 "None" 文案，改动一行 + 回归测试）与 M2（启动器回退/文档）建议在进入功能与跨平台专项前修复；M3–M5、N1–N5 可并入文档与测试清理批次。所有问题均不改变 HTTP 协议、错误码与注册表结构，不影响 Rust 改写阶段的架构基线（Rust 化属初步成品之后的后续阶段，本阶段未实现、无 cargo 构建，与 HANDOFF.md:89 一致）。

---

## 10. 未覆盖项与局限

1. **未做真实浏览器/GUI 验收**：下载 Blob 点击与文件名落盘、CSP 在浏览器中的实际执行、响应式布局/dialog 抽屉、`localStorage` 语言记忆、剪贴板降级、键盘快捷键等，属功能性与跨平台审核员范围；本报告仅从架构面确认无 `innerHTML` 等 sink、下载文件名来源安全、静态资源与头正确。`audit/evidence-x/` 内并行审计员的浏览器截图与 `browser-final-check.json` 未被本审计独立复核。
2. **未在云主机对项目副本复跑全量套件**：本机与云主机文件系统不互通，未做打包同步；Linux 3.10.12/3.12.11 的 258 OK + node 11/11 结论引用已跟踪证据 `audit/evidence-linux/linux-evidence.log`（1,643 B）及 `audit/evidence-x/win-*.log` 作为旁证；本审计在 `vm` 上仅用最小复现包验证了 `python -m tests` 入口在 3.10/3.12 的发现行为。Windows 侧未实测 3.10/3.11/3.12 解释器（本机仅 3.13.0/3.13.16），但代码扫描未见 3.11+ 专属 API（无 `datetime.UTC`、`tomllib`、`ExceptionGroup` 等；`match` 语句未发现使用，`zoneinfo`/`bit_count` 等为 3.9+ 可用）。
3. **未做大规模动态 fuzz/渗透**：依赖 258 个单元/集成测试、14 项定向 HTTP 冒烟与静态闭环扫描；未对 53 个工具逐一做边界 fuzz（功能审核员职责）。
4. **`app.css` 仅做外链/`@import`/`url()` 扫描**，未做视觉与可访问性审计（对比度、焦点态、aria 实际行为等由前端/跨平台审核覆盖）。
5. **文件类工具的任意路径读取**是 ARCH 未要求沙箱的设计取舍（§5.1），本报告记录其在"默认回环 + 无认证"模型下的风险边界，但未评估 `--host 0.0.0.0` 显式开放场景的完整威胁模型。
6. **Rust/高性能语言改写未启动**：按任务约定在初步成品与多 agent 审核完成后进行；本报告不评估任何 Rust 代码（仓库中不存在），仅确认当前 Python 实现的热点候选在 HANDOFF.md:89 已记录（正则子进程、大整数/容量单位、文件哈希分块），且现有资源上限与协议约束可作为改写时不得突破的基线。
7. 审计临时脚本与原始输出位于 `%TEMP%\toolbox-review-c\`（项目外），报告完成后整体删除；报告内引用的所有行号以 2026-12-27 23:05 前磁盘版本为准，后续若代码改动需重新核对行号。

---

## 11. 返工复审与 Phase1 定稿核对（2026-12-27 深夜）

> 本节为返工波（C-M1~M5、C-N1~N5 及并行的 F-/X- 修复）完成后的独立复审，由同一总体一致性审计员执行。复审时间窗 **2026-12-27 23:38–23:50（+08:00）**；复审期间 HEAD 为 `7c55180`（仅含三份审核报告与 evidence 归档），返工波 25 个已跟踪文件修改与 3 个本波新文件均在**工作区未提交**状态。本节是本报告唯一的复审追加写入；未修改任何源码/测试/其他文档，未执行任何 git 写操作，未在项目内创建临时文件（核对脚本均经 `py -3 -B -` 标准输入执行，测试全程 `-B`），未起常驻服务（8833 冒烟为进程内 daemon 线程，退出即释放），未触碰 8765 端口 PID 1888（`wslrelay`）。

### 11.1 复审方法与变更范围

**方法（全部亲自执行，未只看实现说明）**：① 双解释器全量 unittest 与 node:test 复跑（含重复跑排查偶发）；② 内联 Python 机器对账注册表/i18n/README/ARCH 测试树/AST 用例计数；③ 8833 端口真实 HTTP 栈 21 项原始响应冒烟（原始响应头/体，不经框架断言）；④ 全部 25 个 M 文件与 3 个新文件的 `git diff`/全文逐行读；⑤ 红线重新 grep + 读码；⑥ `git status`/`git diff --stat 9d753a6`/端口/进程/字节级行尾核查。

**`git status --short` 实测（25 M + 本波 3 个未跟踪新文件 + 并行 Agent 产物）**：

- 25 个修改：`ARCH.md`、`HANDOFF.md`、`README.md`、`tests/js/index.js`、`tests/js/jsonloss.test.mjs`、`tests/test_base64url_jwt.py`、`tests/test_bytes_units.py`、`tests/test_date_diff.py`、`tests/test_file_compare.py`、`tests/test_interpreter.py`、`tests/test_protocol.py`、`tests/test_url_parse.py`、`tests/test_web.py`、`toolbox/__main__.py`、`toolbox/tools/encoding/_shared.py`、`toolbox/tools/encoding/jwt_decode.py`、`toolbox/tools/interpreter/expression.py`、`toolbox/tools/network/url_parse.py`、`toolbox/tools/numeric/bytes_units.py`、`toolbox/tools/time/date_diff.py`、`toolbox/web/server.py`、`toolbox/web/static/app.js`、`toolbox/web/static/jsonloss.js`、`toolbox/web/templates/index.html`、`启动工具箱.bat`。
- 本波新增（未跟踪）：`toolbox/web/static/favicon.svg`、`tests/test_http_new_tools.py`、`tests/js/app_filter.test.mjs`，与任务预期完全一致。
- **并行 Agent 产物（按要求仅注明存在，不评审、不修改、不提交）**：未跟踪目录 `docs/`（仅 `docs/FEATURE_TRIAGE.md`，141,525 B，并行评估 Agent）；`audit/evidence-x/rerereview-favicon.png`（43,500 B，23:42:53）与 `audit/evidence-x/rerereview-search.png`（29,844 B，23:43:58）为并行复审浏览器证据（未跟踪，位于既有 evidence-x 目录）。
- `git diff --stat 9d753a6 -- screenshots tests/fixtures` 输出为**空**：9 张 screenshots 与 3 个 fixtures 相对基线未被修改。`git ls-files` = **176**（与 HANDOFF:21 所述 `7c55180` 时 176 一致；返工未提交故跟踪数不变）。

### 11.2 C-M1~M5、C-N1~N5 闭环表

| 编号 | 结论 | 独立证据（文件:行号 / 命令输出） |
| --- | --- | --- |
| **C-M1** `round(1.5,1.5)` 消息渲染字面量 `None` | **已修复** | `toolbox/tools/interpreter/expression.py:51` 现为 `raise ToolError("expression_function", "round")`，与同文件 `:214` 正确调用口径一致。新增双语回归 `tests/test_interpreter.py:51` `test_round_invalid_ndigits_reports_field_bilingually`（注册表路径断言 code/消息不含 "None"/含 `round`，并直接调 `expression._round([1.5, "x"])` 锁定 `ToolError.field=="round"`）。**实测**（注册表 + 8833 HTTP 双路径）：zh-CN = `函数调用参数不正确：round。`，en = `Invalid function arguments: round.`，均无 `None`；HTTP 状态 400。 |
| **C-M2** bat 仅 `py -3` 探测不校验版本、ARCH/README 措辞与 `%PYCMD%` 不符 | **已修复** | `启动工具箱.bat:8-12` 为 `py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"` 且 `if not errorlevel 1` 命中即 `set "PYCMD=py -3"` + `goto run`；`:14-18` 对 `python` 同样做版本门槛，旧 `py -3` 不达标会落入下一分支；`:27` 统一 `%PYCMD% -B -m toolbox %*`。`ARCH.md:327` 与 `README.md:29` 均改为"两个解释器探测都校验 ≥3.10、命中后以 `%PYCMD%` 透传"。**实测**：两条门槛命令在本机 `EXIT=0`；`cmd /c "启动工具箱.bat --help"` 经 `py -3` 分支 `EXIT=0` 且中文帮助正常。字节复核：676 B、29 个 CRLF、0 裸 LF、无 BOM（首三字节 `64,101,99` = `@ec`）、0 个非 ASCII 字节。 |
| **C-M3** `total_*` "精确总量"措辞与 floor 别名实现不符 | **已修复（代码+文档+测试三方一致）** | `toolbox/tools/time/date_diff.py:34-46`：`total_microseconds = delta // timedelta(microseconds=1)`；`seconds`/`milliseconds` 为 floor 整数（`:39-40`）；`total_seconds` 整秒差值返回 `int`（`:41-43`），非整秒返回 `round(total_us/1e6, 6)` 的 `float`（`:44-46`）；`total_milliseconds` 与 `milliseconds` 同值（`:64-66`，亚毫秒向下取整）；`:35-38` 注释明确 breakdown 为 floor 秒分解、加权和等于 `seconds` 而非精确总量。`ARCH.md:237` 重写为"取整层级（务必区分）"整段，语义与代码逐句对应。**实测三向量**：2.5h → `seconds=9000 int`、`total_seconds=9000 int`、`total_milliseconds=9000000`、breakdown 加权和 9000；+0.75s → `seconds=0 int`、`total_seconds=0.75 float`、`total_milliseconds=750`、加权和 0；−0.75s → `seconds=-1 int`、`total_seconds=-0.75 float`、`total_milliseconds=-750`、`breakdown_signed` 加权和 −1。新增类型断言与 5 组负向量测试（`tests/test_date_diff.py`，diff 可见 `assertIs(type(...), int/float)` 与 `test_negative_fixed_vectors_breakdown_weighted_sum`）。 |
| **C-M4** HANDOFF 仍称"未初始化 git"、可能写死错误 hash | **已修复** | `HANDOFF.md:21` 与 `:39` 均改为"本地 git 仓库**已初始化**"，基线 `9d753a6`（137 跟踪文件）与开工时 HEAD `7c55180`（176 跟踪文件）均经本次 `git log`/`git ls-files` 核实正确；`:21` 明确"当前 HEAD 以 `git log` 实际为准，本文件不写死本波之后产生的新 hash"。全文 grep `未初始化 git` **0 命中**。 |
| **C-M5** ARCH 测试树漏 `test_misc.py` 等 | **已修复** | `ARCH.md:68` 新增 `test_http_new_tools.py` 行、`:86` 补 `test_misc.py`、`:61` static 目录补 `favicon.svg`、树内补 `js/app_filter.test.mjs`（2 项）并把 `jsonloss.test.mjs` 改为 13 项、`index.js` 改为"动态导入全部 `*.test.mjs`"；树后新增说明段（`ARCH.md:61-91`）注明目录树仅列 toolbox/tests，`audit/`、`screenshots/`、`.gitignore`、`.gitattributes` 等支撑文件未列；`:323` node 总数更新为 **15（13+2）**。**机器对账**：解析 ARCH 代码树得到 22 个 `test_*.py`，与磁盘 `tests/` 下 22 个文件 **22/22 完全一致**（MISSING/EXTRA 均为空），JS 三文件名（`index.js`、`jsonloss.test.mjs`、`app_filter.test.mjs`）一致。 |
| **C-N1** `test_url_parse.py:86` 恒真自比较断言 | **已修复** | 该 `assertEqual(tool["params"][0]["label"], tool["params"][0]["label"])` 已在 diff 中删除（真实断言 `name` 非空、中英 label 不等保留）。对 `tests/` 全量做 AST 扫描（`assert` 且 `Compare` 两侧 `ast.dump` 相同）：**`TAUTOLOGY_HITS []`**，无其他自比较断言。 |
| **C-N2** `test_file_compare.py` 在项目根建临时目录 | **已修复** | `tests/test_file_compare.py:17` 改为 `tempfile.mkdtemp(prefix="toolbox-compare-")`（不传 `dir`，走系统 temp），`tearDown` `:21-22` `shutil.rmtree(..., ignore_errors=True)`，中文+空格子目录保留（`:18-19`）；新 HTTP 集成测试同样用系统 temp（`tests/test_http_new_tools.py:33`，清理在 `:42-46`）。项目根目录列举无 `compare*`/`toolbox-*`/`*.log` 残留；`.gitignore` 无需新增规则（不再向项目根写目录）；`git ls-files` 无 `__pycache__`/`*.pyc` 跟踪。 |
| **C-N3** README CSP 摘要仅 `default-src 'self'` | **已修复** | `README.md:239` 现为完整四条 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`，并补 `Referrer-Policy`/`X-Frame-Options`/`Server: Toolbox` 说明；与 `toolbox/web/server.py:185-188` 逐字一致；`tests/test_web.py:249-253` 用精确字符串锁定。 |
| **C-N4** README 示例端口 8765 与统一示例 8799 不一致 | **已修复** | `README.md:56`、`:59`、`:74` 三处均为 **8799**；README 全文 grep `8765` **0 命中**。8765 仅保留在 `HANDOFF.md:157` 归档原文段（`:125` 归档横幅之后），属合规历史记录。 |
| **C-N5** 缺 `Referrer-Policy`/`X-Frame-Options`，CSP 需保持不动 | **已修复且符合编排者决定** | `toolbox/web/server.py:181-182` 新增 `Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`；`server.py:185-188` CSP 字符串**逐字未改**（仍为四条指令、**未引入 `object-src`**，`:183-184` 注释说明未声明时回退 `default-src 'self'`）；`ARCH.md:297` 同步安全头清单与 object-src 回退说明；`tests/test_web.py:226-255` `test_security_headers_and_server_fingerprint` 对首页/favicon/API/POST 成功/POST 错误 **5 类响应**锁定两个新头、`Server: Toolbox`（且不含 `Python`）与 CSP 精确值。8833 原始响应头冒烟全部 PASS（见 11.6）。 |

**闭环统计：C-M1~M5 全部已修复（5/5），C-N1~N5 全部已修复（5/5），无"部分修复"项。**

### 11.3 全量数字一致性核对表

| 口径 | 文档/声明值 | 独立实测值 | 结论 |
| --- | --- | --- | --- |
| Python 用例总数 | HANDOFF:14-15、:85-86 称 **281** | `py -3`（3.13.0）与 PATH `python`（3.13.16）`unittest discover -s tests -t . -q` 均 **Ran 281 tests OK**；AST 统计 22 个 `test_*.py` 共 **281** 个 `def test_`（无参数化展开，三口径一致） | ✅ |
| 用例增量自洽 | 返工波 +23 个 Python 方法（HANDOFF:11、:85） | 跟踪测试文件 `git diff` 新增 **16** 个 `def test_` + 新文件 `test_http_new_tools.py` **7** 个 = **23**；`258+23=281` | ✅ |
| Node 用例数 | HANDOFF:16、:29、:87 与 ARCH:323 称 **15**（jsonloss 13 + app_filter 2） | `node --test tests/js`（v22.23.2）两次均 `tests 15 / pass 15 / fail 0 / skipped 0`；`tests/js/` 磁盘为 `index.js`+2 个 `.test.mjs`；增量 11+2+2=15 | ✅ |
| 工具总数/分组 | ARCH:3、README:8/17/79、HANDOFF:35 称 **53 / 9 组** | 内联导入 `BUILTIN_TOOLS` 实测 **53**；组计数 `encoding 11 / hash 9 / numeric 4 / text 7 / format 3 / time 4 / network 5 / interpreter 4 / misc 6`（组 ID 仍为单数 `format`，目录名 `formats/`，ARCH 既有说明保留） | ✅ |
| README 工具清单 | README §4 表格 53 行 | 脚本解析 §4 表格 ID 顺序与注册表 **53/53 完全一致**：`README_MISSING []`、`README_EXTRA []`、`README_ORDER_OK True`（返工未增删工具） | ✅ |
| 双语文典 | HANDOFF:29、:72、:94 称各 **256** 叶子键 | `zh-CN.json`/`en.json` 各 **256**；叶子键集合差集 `[]`；`{placeholder}` 集合不一致项 `[]`；`choice.*` 87 个键且全部参数枚举值可解析（`MISSING_CHOICE []`）；9 个 `group.*` 齐全；en.json 汉字扫描 `EN_HAN []`。本波 `git status` 无 locales 文件修改，与上轮审计基线相同 | ✅ |
| ARCH 测试树 | C-M5 要求补全 | 树内 22 个 `test_*.py` 与磁盘 22/22 一致；JS 3 个文件名一致 | ✅ |
| 历史数字合规 | 旧 46/195/226/258/11 等 | 旧 `46`（HANDOFF:127、:148）、旧端口 8765（:157）、`226` 键（:160）均在 `:125` 显式归档横幅（"以下为上一轮交接原文，其中'46 个工具'等数字反映当时状态"）**之后**；`195` 仅在 :85 增量算式中出现并已标注"非 git 提交，仅为上一轮交接文档中的计数基线"；`258`/`11` 在 :85-87 以"首轮 258/11 → 返工波最终 281/15"的历史对比口径出现，当前态数字均为 281/15。README 不写测试总数与词典键数（无过时数字）；ARCH 仅给测试命令不写 Python 总数，node 数已为 15 | ✅ |
| 文档其他当前态表述 | README 快速开始、目录结构、安全头；ARCH 路由表/启动脚本小节；HANDOFF 服务入口 | README:29 与 bat 实际一致；README:225 目录树已补 `favicon.svg`；ARCH:279 路由表已补 favicon；ARCH:327 bat 小节与字节实测一致；ARCH:297 安全头与 server.py 一致；HANDOFF:44 端口示例为 8799 | ✅ |

### 11.4 新增/修改测试质量评审（防恒真、防空断言）

1. **`tests/test_http_new_tools.py`（新，7 个用例，:99-199）——真实有效**：`setUpClass` 在 `127.0.0.1` 随机端口起真实 `ThreadingHTTPServer`（:27-35），`tearDownClass`  shutdown/close/join 并 `rmtree`（:41-46）；`assert_envelope`（:67-87）严格断言成功响应键集合恰为 `{ok,result}`、失败恰为 `{ok,error}` 且 error 键恰为 `{code,message}`、Content-Type 与 Content-Language；7 个工具各覆盖成功+错误（base64url、JWT 含 4 个 `1e400/1e309/-1e400` 溢出 `subTest` 并断言 **400 `invalid_jwt_json` 而非 500**、URL 坏百分号、bytes、date_diff、UUID、中文+空格路径的 hash.compare）。`test_date_diff_raw_body_keeps_utc_offset`（:149-172）在 JSON 反序列化前对**原始字节文本**断言 `+00:00` 存在且 `+08:00` 不存在，方法正确，能防时区往返假象。
2. **`tests/js/app_filter.test.mjs`（新，2 个用例，:119、:146）——真实有效**：用 `node:vm` 加载**真实的** `toolbox/web/static/app.js`（:13-14、:111），以最小 DOM 桩驱动 `#search` 的真实 `input` 事件（:124-125、:135-136）；断言零匹配时两个分组 `hidden=true`/`open=false`、`#no-matches` 显示、计数 span 为 `"0"`，清空后按 `wasOpen` 恢复（A 组展开、B 组保持折叠）并清除 `dataset.wasOpen`；第二例覆盖"匹配时展开原折叠组并记忆 `wasOpen`、清空恢复"。若 `app.js` 过滤逻辑被删改，这些断言会失败，非空转。
3. **`tests/test_web.py` 新增用例——真实有效**：`:216` `test_favicon_link_in_index` 精确匹配 link 标签并校验 SVG 含 `<svg`/`xmlns=`；`:226` `test_security_headers_and_server_fingerprint` 用裸 `HTTPConnection` 覆盖首页/favicon/`/api/tools`/POST 成功/POST 错误 5 类响应，逐头断言并锁定 CSP 精确字符串；`:295` `test_stdout_reconfigured_utf8_under_cp1252_encoding` 以 `PYTHONIOENCODING=cp1252` 起**真实子进程**跑 `--help`，断言 exit 0 且输出可按 UTF-8 解码并含中文（修复前会因 `UnicodeEncodeError` 失败，回归有效）；`:210-213` 静态边界用例补 favicon 200 与 4 种路径穿越 404。
4. **既有测试增强均为有效断言**（已逐行读 diff）：JWT 签名段原文保留（`test_signature_segment_is_kept_raw_and_not_validated`）、非有限浮点溢出（3 个新方法）、URL 百分号语法+UTF-8 双校验与 IPv6/空密码/密码脱敏（2 个新方法）、bytes ASCII 口径/128 长度边界/28 位五成双 KAT（3 个）、date_diff 类型与负向量（1 个）、file_compare 256KiB 边界两侧分块矩阵（1 个）、interpreter M1 双语+field（1 个）、protocol 与 web 双层 `SystemExit` 收敛（2 个）、jsonloss 非有限 token 抛错与对象 `undefined→null`（2 个 node 用例）。
5. **测试隔离**：所有临时目录均为系统 temp（`test_file_compare.py:17`、`test_http_new_tools.py:33`、`test_web.py:298`、`test_hashing.py` 4 处 `TemporaryDirectory()`）；无项目目录写入；无 skip/expectedFailure 新增（全量复跑无 skipped 计数）。

### 11.5 架构红线回归（返工后重新扫描，9 项全部合规）

| # | 红线 | 结论 | 证据 |
| --- | --- | --- | --- |
| 1 | 第三方 import = 0 | **合规** | 全量扫描 `toolbox/**/*.py` 130 条 import，全部为标准库（`json/re/socket/http.server/urllib/dataclasses/pathlib/collections/typing/decimal/hashlib/hmac/zoneinfo/subprocess/...`）或包内相对导入；本波新增导入仅 `sys`（`__main__.py:2`）、`math`（`jwt_decode.py:2`）、`unquote_to_bytes`（`url_parse.py:2`）等标准库。 |
| 2 | `core/` 不得导入 web | **合规** | `toolbox/core/` 内 grep `web|server|views|templates` **0 命中**；且 `core/` 三个文件本波均未修改。 |
| 3 | 工具只经 `BUILTIN_TOOLS` 登记 | **合规** | `toolbox/tools/__init__.py` 不在 25 个修改文件中；注册表实测仍 53；全仓无 `importlib`/`__import__`/装饰器旁路（危险模式 grep 0 命中）。 |
| 4 | 无 eval/exec/pickle/marshal/`shell=True`/`os.system`；正则子进程合规 | **合规** | 上述模式 grep **0 命中**（`compile` 命中均为 `re.compile`）。唯一子进程 `toolbox/tools/text/regex.py:19-26` 仍为严格列表参数 `[sys.executable, "-I", "-S", "-B", str(_WORKER)]` + stdin JSON ASCII + `stdout=PIPE`/`stderr=DEVNULL` + `timeout=1` + `check=True`，无 shell。 |
| 5 | HTTP 信封成功/失败结构未改 | **合规** | `core/protocol.py` 未修改；`git diff toolbox/web/server.py` 显示仅**新增** favicon 路由（:19）、`version_string`（:82-85）、两个响应头（:181-182）与注释，信封仍为成功 `{"ok":true,"result":...}`（:139）/失败 `{"ok":false,"error":{"code","message"}}`（:89、:141），状态码映射 `unknown_tool→404`、`internal_error/invalid_result→500`、其余 400 不变；8833 冒烟实测畸形 JSON 仍为 400 `invalid_request`。 |
| 6 | CSP 字符串逐字符合契约 | **合规（且符合编排者"CSP 不动、仅加两头"决定）** | `server.py:185-188` 实测响应头逐字为 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`，**无 `object-src`**；`test_web.py:249-253` 精确锁定；`ARCH.md:297` 与 `README.md:239` 文档同步。8833 原始响应头 PASS。 |
| 7 | 默认仅回环监听 | **合规** | `toolbox/__main__.py:25` `--host default="127.0.0.1"`；`web/server.py:44` `ToolboxServer(host="127.0.0.1", ...)`；`--host 0.0.0.0` 显式开放路径未变。 |
| 8 | 不打印请求体/密钥；异常 details 不外泄 | **合规** | `log_message` 静默（`server.py:79-80`）；全 `toolbox/` 仅 `__main__.py:35` `print(server.url)`（启动 URL）与 `_regex_worker.py:61` 向父进程管道写结果 JSON，无 logging 调用、无请求体/key/password/secret 日志；HMAC 仅返回 `digest.hex()`（本波未改）；`test_web.py:257-263` 锁定异常文本 `private detail` 不进入 500 响应。 |
| 9 | 前端无 HTML 注入 sink；所有用户文本走 i18n | **合规** | `toolbox/web/static/` grep `innerHTML|outerHTML|insertAdjacentHTML|document.write` **0 命中**，结果渲染仍走 `textContent`；`index.html` 本波仅新增 1 行 `<link>`（:7），无硬编码可见文案；`favicon.svg` 为纯本地静态文件（仅 `xmlns` 命名空间标识符，非网络请求；grep `http(s)://` 前端目录仅此 1 处）。 |

**附加回归核对**：`allow_nan=False` 两处（`server.py:70`、`core/protocol.py:85`）未改；注册表参数类型仅 `bool/enum/int/string/text` 五类（无 float/number 参数），外层请求 JSON 中的 `1e400` 溢出为 `inf` 后无法绑定到浮点参数（int/string 绑定即拒），JWT 内层溢出这一已知路径已由 `parse_float=_finite_float`（`jwt_decode.py:19-27`、`:59-66`）收敛为 `invalid_jwt_json`，未发现新的 NaN/Infinity 泄漏到响应的可达路径。资源上限（1 MiB body、正则 1 MiB 输入/1s、JWT 1,048,576 字符、各解释器上限）代码未放松；HTTP 1 MiB 先于 JWT 阈值的分层已在 `ARCH.md:295` 附近写明。

### 11.6 8833 独立 HTTP 冒烟（21 项全部 PASS，验完端口释放）

以进程内 daemon 线程在 `127.0.0.1:8833` 启动**真实 `ToolboxServer`**（非测试夹具），用 `http.client` 发原始请求：`GET /` 200 且 CSP 逐字、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`、`Server: Toolbox`、`X-Content-Type-Options: nosniff`、`Cache-Control: no-store`、`Content-Language: zh-CN`、首页含 favicon link；`GET /static/favicon.svg` 200、`image/svg+xml; charset=utf-8`、体以 `<svg` 开头且无外链；`GET /api/tools` 200 且 **n=53**；`GET /?lang=fr` 400；伪造 `Host: other.invalid` 403；`Origin: null` POST 403；`POST /api/run` 调 `interpreter.expression` 的 `round(1.5, 1.5)` 返回 400 且消息为 `函数调用参数不正确：round。`（无 "None"）；畸形 JSON 体 400 `invalid_request`。结果 `SMOKE_FAILURES 0`，`server_close()` 后复查 **8833 released**，无残留进程。

### 11.7 交付卫生与进程/端口核查

- `git status --short`：25 M + 本波 3 个未跟踪新文件 + 并行产物（`docs/`、2 张 rerereview PNG）；无 `__pycache__`/`*.pyc`/临时探针出现在未跟踪列表（`-B` 运行，且 `.gitignore` 已忽略）；`git diff --check` 无 trailing whitespace/冲突标记（仅有 Git 的 LF→CRLF 转换提示，属 autocrlf 告警；`启动工具箱.bat` 实测仍为 CRLF）。
- 资产完整性：`git diff --stat 9d753a6 -- screenshots tests/fixtures` 为空；根目录仅 `audit/ docs/ screenshots/ tests/ toolbox/` 五个目录与预期文件，无实现方遗留临时脚本/日志/探针。
- 端口：8833（本次冒烟）已释放；8799/8801/8802/8803/8813 均空闲；**8765 为 PID 1888 `wslrelay`（WSL 中继），仅只读查询确认，未触碰**。
- 进程：`Get-CimInstance Win32_Process` 查命令行含"计算机行业工具箱"的 `python/pythonw/node` 进程 = **none**（测试与冒烟均已回收）。
- 脚本字节：`启动工具箱.bat` 676 B / 29 CRLF / 0 裸 LF / 无 BOM / 纯 ASCII；`start.sh` 656 B / 26 LF / 0 CRLF（本波未修改，与上轮一致）。

### 11.8 复跑统计（2026-12-27 23:39–23:48 实测）

| 命令 | 解释器/运行时 | 结果 |
| --- | --- | --- |
| `py -3 -B -m unittest discover -s tests -t . -q` | Python 3.13.0（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`） | 首次 **1 error**（见 11.9-N1）；随后连续 **6 次**复跑均 `Ran 281 tests … OK`（4.205–4.501s） |
| `python -B -m unittest discover -s tests -t . -q` | PATH Python 3.13.16（Doubao 沙箱） | **3 次**均 `Ran 281 tests … OK`（4.530/4.557/4.576s） |
| `py -3 -B -m unittest tests.test_web tests.test_http_new_tools -q` | 3.13.0 | 连续 **5 次**均 `Ran 25 tests … OK`（1.210–1.411s） |
| `node --test tests/js` | node v22.23.2 | **2 次**均 `tests 15 / pass 15 / fail 0 / skipped 0` |

### 11.9 复审新发现问题（分级）

- **N6（Nit / 测试稳定性观察，非确认缺陷，不阻塞）**：首次 `py -3` 全量复跑出现 1 个 error，末帧为 `ConnectionAbortedError: [WinError 10053] 你的主机中的软件中止了一个已建立的连接。`；因当时命令用 `Select-Object -Last 6` 截断输出，**未捕获出错用例名与完整 traceback**。其后同一解释器 6 次全量 + 5 次 HTTP 模块（合计 11 次 `py -3` 调用、约 1,600 用例次）全部通过，PATH python 3 次与 node 2 次亦全绿，**未能复现**。返工波未改动任何连接处理代码（`server.py` 仅新增响应头与静态路由），且审计窗口内有并行 Agent 活动（`audit/evidence-x/rerereview-*.png` 写入时间 23:42–23:43），疑似并发测试/浏览器活动下 Windows 本地 socket 瞬时抖动。建议：若再次出现，用 `py -3 -B -m unittest discover -s tests -t . -v` 保留完整 traceback 后定位（重点怀疑 413 用例"声明 Content-Length 大于空请求体"与服务端提前响应的连接复位竞态，`test_web.py:199-200`）；可选加固为 HTTP 测试 client 对 `ConnectionAbortedError` 做一次重试，或在 tearDown 中先 `shutdown()` 再 `server_close()`（当前顺序已正确，仅记录观察）。
- **N7（Nit / i18n 完备性）**：`toolbox/web/static/favicon.svg:1` 的 `aria-label="Toolbox"` 仅英文。该图标仅经 `<link rel="icon">`（`index.html:7`）用于浏览器标签栏/收藏夹，**不在页面 DOM 可见文本中**，不违反 ARCH"所有用户可见文本中英双语"的硬约束；如追求完备，可将该装饰性 SVG 改为 `aria-hidden="true"`（推荐，favicon 本就无需朗读）或补双语 `aria-label`。不阻塞。
- **Info（非本波范围）**：`docs/FEATURE_TRIAGE.md`（并行评估 Agent，未跟踪）与 `audit/evidence-x/rerereview-favicon.png`、`rerereview-search.png`（并行复审证据，未跟踪）均非返工波交付物；本审计按要求未评审其内容、未修改、未提交，仅在本报告登记其存在。
- **Blocker 0 / Major 0 / Minor 0 / 新增 Nit 2（N6、N7）**；原 C-M1~M5、C-N1~N5 共 10 项全部闭环，无回归。

### 11.10 Phase1 总体门禁最终结论与 Phase2 准入

**返工复审门禁：PASS-WITH-NITS。**

- 原 Phase1 一致性审计的 5 Minor + 5 Nit（M1–M5、N1–N5）经逐项独立取证**全部已修复且有有效回归测试锁定**；返工波顺带修复的 F-/X- 项（JWT 溢出、URL 百分号、bytes 口径、favicon、安全头、cp1252 编码、搜索折叠、Server 指纹等）代码与文档一致、测试真实，未发现红线回归。
- 当前态数字（**53 工具 / 9 组 / 256 双语键 / 281 Python 用例 / 15 node 用例**）在注册表、测试实测、ARCH/HANDOFF/README 之间完全对账；历史数字均在明确横幅或历史对比口径内，合规。
- 架构红线 9 项在返工后**继续全部合规**；CSP 按编排者决定逐字未动，仅新增两个安全响应头。
- 遗留仅 N6（一次未复现的 Windows 本地连接瞬时错误，建议观察）与 N7（favicon 英文 aria-label，可选优化）两个 Nit，**均不阻塞进入下一阶段**。

**Phase2 准入意见：可以进入 `crypto → perspectives → Rust` 顺序的下一阶段。** 建议：① Phase2 首次全量回归时留意 N6 是否复现，若复现保留完整 `-v` traceback；② N7 可在下次前端改动时顺手处理；③ Rust 改写仍按总计划在初步成品与多 Agent 审核完成后启动，本波无任何 Rust 代码或构建产物，现有资源上限与协议/错误码契约（本节 11.5、11.6）应作为 Rust 重写不得突破的基线；④ Linux 云主机返工后复跑（281/15）尚未进行，HANDOFF:28 已如实声明，建议在 Phase2 开工前或 crypto 阶段按既有打包→短链→校验流程补一次 Linux 3.10/3.12 复跑。

### 11.11 本节未覆盖项

1. 未做真实浏览器人工复测（favicon 标签页渲染、安全头在浏览器的实际执行、搜索折叠 DOM 行为的视觉/无障碍效果）；`app_filter.test.mjs` 为 vm+DOM 桩级验证，浏览器端结论以并行跨平台复审报告为准。
2. 未在云主机 `vm` 对返工后工作区复跑 281/15（本机与云主机文件系统不互通；既有 Linux 证据为返工前 258/11，见 `audit/evidence-linux/linux-evidence.log`）。
3. 未评审 `docs/FEATURE_TRIAGE.md` 及并行 Agent 的两张 rerereview 截图内容（按任务边界仅登记存在）。
4. 未做大规模 fuzz/渗透；返工新增的 URL 百分号校验、JWT 浮点回调仅覆盖已识别向量。
5. 本节所有行号以 2026-12-27 23:50 前工作区磁盘版本为准；返工波尚未提交，若后续提交或继续修改，行号需重新核对。
