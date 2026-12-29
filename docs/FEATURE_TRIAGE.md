# 计算机行业工具箱 · 功能实用性评估与视角/分组建议（FEATURE TRIAGE）

- 评估对象：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`（纯 Python 标准库、离线、注册表架构的中英双语工具箱）
- 基线提交：任务指定基线 `9d753a6ea5cf36258b15e3212634658ecb267d1a`（评估首次只读 git 调用时实测 HEAD）。**评估期间并行返工 Agent 有新动作**：23:10:44 提交 `7c55180469c38fee40b34199cf11520e5c2770ad`（仅新增 `audit/` 报告与证据，`git show --stat 7c55180 -- toolbox tests` 为空，即工具代码与 `9d753a6` 完全一致）；23:17 之后工作区出现未提交返工（22 个已跟踪文件修改 + 3 个新文件），已修复多项审计问题，详见 §1.5。
- 评估时间：2026-12-27 23:1x–23:4x（UTC+8）；报告行号除标注【返工后】外均对应基线 `9d753a6`（=`7c55180` 的工具代码）。
- 评估员：实用性评估子 Agent（与 Phase1 审核返工并行；**本报告是本次唯一写入文件**，未修改任何源码/测试/其他文档，未运行全量测试套件，未启动服务，未访问网络；所有 git 操作均为只读）
- 配套文档：`HANDOFF.md`（2026-12-27 交接）、`ARCH.md`（302 行架构契约）、`audit/phase1-functional-review.md`、`audit/phase1-crossplatform-review.md`、`audit/phase1-consistency-review.md`（本报告只引用其已登记问题，不重复审计）

> 结论三选一：**【常用-保留】**（高频/不可替代，general 经典视角默认可见）；**【进阶-保留】**（低频/玩具/教学/重复度高，代码与测试完整保留，仅在专业视角按角色归组或默认折叠，general 与 student 视角完整保留）；**【建议修改】**（保留，但有具体、低风险、不改 I/O 主语义的体验/健壮性修改项，或审计已登记 bug 待修）。**本阶段不删除任何工具、测试、fixtures、screenshots。**

---

## 0. 一页摘要（给组织者）

- 注册表实测 **53 个工具、9 个分组**，与 `HANDOFF.md:5`、`ARCH.md:3` 一致；唯一口径差异：数据格式组的**组 ID 是单数 `format`**（注册表枚举 `group=format`，工具模块位于 `toolbox/tools/formats/` 目录，见 `toolbox/tools/__init__.py:15,67-69`），审计功能报告 §2.4 也特别记录了这一点。
- 三类结论计数：**常用-保留 37 个；进阶-保留 11 个；建议修改 5 个**（5 个「建议修改」工具本身全部保留，修改项见 §6）。
- 建议在专业视角默认收起（进阶折叠，非删除）的工具：**「进阶-保留」结论 11 个**（`encoding.base32`、`encoding.morse`、`encoding.rot13`、`hash.crc32`、`numeric.ieee754`、`format.xml`、`time.timezone`、`interpreter.brainfuck`、`interpreter.lisp`、`misc.endian`、`misc.codepage`）；另有 `interpreter.stack_vm` 结论为「建议修改」但同样建议在专业视角折叠，故**默认收起名单合计 12 个 ID**（`stack_vm` 同时是 Rust 性能试点例外，见 §5.1/§5.3）。
- 建议在部分专业视角**隐藏入口**（搜索仍可命中，不删能力）的仅为娱乐/玩具类：`encoding.morse`、`encoding.rot13`、`interpreter.brainfuck`、`interpreter.lisp`、`interpreter.stack_vm` 在 frontend/ops 视角，以及 `misc.color` 在 security 视角；general/student 一律显示。
- **Rust 优先级前三候选（静态假设，待基准验证，不编造数字）**：① `text.diff`（手写 LCS/Hirschberg 双层循环 + 重复行线性查找，无注册表级行数上限）；② `interpreter.stack_vm`（最高 1000 万步的取指执行循环，同时是「玩具工具做性能试点」的例外）；③ `numeric.base` 大整数进制转换（与 `formats.json` 字符级分词并列候补，基准后二选一）。**hashing 全系（hashlib/binascii C 实现）与 `text.regex`（re C + 子进程超时隔离）预期收益低或语义风险高，不建议重写**，理由见 §5.3。
- 最值得做的 5 项体验修改（性价比排序，详见 §6）：① 修 `interpreter.expression` 错误消息渲染字面量 `None`（审计一致-M1，基线 `expression.py:49-51`）【返工工作区已改，待提交复核】；② 修 `encoding.jwt` 浮点指数溢出 `1e400` 返回 500（审计功能-M1，基线 `jwt_decode.py:49-58`）【返工工作区已改，待复核】；③ 对齐 `network.url` 百分号校验与共用文案（审计功能-M2，基线 `url_parse.py:28-31`）【返工工作区已改，待复核】；④ 修 `time.date_diff` 的 `total_seconds` 亚秒语义（审计功能-M3/一致-M3，基线 `date_diff.py:52-55`）【返工工作区已改，待复核】；⑤ 解释器组一键载入示例（优先 `stack_vm` 载入 `tests/fixtures/print_1_to_5.asm`，lisp/brainfuck 同步）——此项尚未见返工。
- 五视角（general/frontend/ops/security/student）成员分组草案已可直接供后续 perspectives 投影层使用，见 **§5.4**；Phase2 新增的 **crypto 组 6 个密码学工具**已在 security「哈希与密码学」、ops「认证与密钥」、frontend「编码与转义」、student「密码学入门」预留位置（标注「Phase2 新增 crypto 组，待补评」），本报告不臆测其 ID 与算法。

---

## 1. 评估方法、数据来源、评分口径与局限

### 1.1 数据来源（均为只读）

1. **注册表枚举（权威清单）**：在项目根执行只读命令（Python 3.13.0，`py -3`，显式路径 `C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`）：

   ```powershell
   py -3 -B -X utf8 -c "from toolbox.tools import build_registry; r=build_registry(); ts=r.list_tools('zh-CN'); print(len(ts)); [print(t['id'],'|',t['group'],'|',t['name'],'|',[(p['key'],p['type'],p.get('default'),p.get('choices')) for p in t['params']]) for t in ts]"
   ```

   实测输出 **COUNT 53**，分组计数 `encoding=11, hash=9, numeric=4, text=7, format=3, time=4, network=5, interpreter=4, misc=6`。清单与 `toolbox/tools/__init__.py:35-89` 的 `BUILTIN_TOOLS` 登记顺序逐一核对一致（枚举顺序即注册顺序，本报告总表沿用该顺序）。
2. **逐工具读码取证**：读完 `toolbox/tools/` 下全部 9 个子包的 53 个工具模块及共享模块（`_shared.py`、`_base64url.py`、`_integers.py`、`_regex_worker.py`、`_charset.py`），以及 `core/registry.py`、`core/model.py`、`core/protocol.py`、`web/views.py`、`web/server.py`、`__main__.py`、`locales/zh-CN.json`、`ARCH.md`、`HANDOFF.md`、三份 Phase1 审计报告、`tests/fixtures/` 三个夹具。正文证据均给 `文件:行号`（除标注【返工后】外，行号对应基线 `9d753a6`；`7c55180` 的工具代码与该基线一致，见 §1.5）。
3. **环境与现状核对**：首次只读 git 调用时 `git rev-parse HEAD` = `9d753a6ea5cf36258b15e3212634658ecb267d1a`、`git status --short` 无输出；评估后期 HEAD 变为 `7c55180`（23:10:44，仅 audit/ 提交）且出现未提交返工（§1.5）。`screenshots/` 现存 9 张截图（PowerShell `(Get-ChildItem screenshots -File).Count` 实测）；`tests/fixtures/` 为 `factorial.lisp`（7 行）、`fib.lisp`（6 行）、`print_1_to_5.asm`（14 行）。
4. **未做事项（遵守并行约束）**：未运行 `unittest discover`（避免与并行返工进程争用；审计报告记录的 258 tests OK 为 Phase1 审计时数据，本报告不复核）、未启动 HTTP 服务/端口、未做网络访问、未写 `docs/FEATURE_TRIAGE.md` 以外的任何文件、未 git add/commit。

### 1.2 评分口径

| 维度 | 口径 |
| --- | --- |
| 使用频率 | 结合用户画像（网络工程专业学生，修计算机网络/安全/编程与解释器课程；有安全/软件研究与多智能体实践；Windows 本机 + 离线环境）推断的「真实日常/学习/运维/安全工作流」频率，分 高/中/低；**未做真实用户调研**，属专家推断。 |
| 现成替代 | 列举系统命令（如 `certutil`、`Get-FileHash`、`sha256sum`、`openssl`、`curl`、`nslookup`、`nc`、`python -c`、`wc`、`sort`、`diff`、`iconv`、`date`、`numfmt` 等）、IDE/浏览器功能与在线工具的**经验性列举（未在本环境逐一实测）**；重点比较离线/隐私、批量、中文与空格路径、中英双语、无终端、结果结构化等约束下工具箱的相对优势。 |
| 不可替代性 | 高＝有独特能力或离线一体化/结构化输出优势；中＝能力可被替代但整合体验好；低＝仅教学演示或与其他工具高度重复。 |
| 教学/面试/娱乐价值 | 对课程、面试、演示、趣味玩法的价值，分 高/中/低。 |
| 维护成本与风险 | 实现复杂度、资源上限、边界 bug、平台差异；已知问题直接引用 `audit/phase1-*.md` 编号（功能报告 functional-M1~M3/N1~N5、跨平台报告 Minor-1~2/N1~N4、一致性报告 consistency-M1~M5，三份报告各自编号、引用时加报告前缀），不重复审计。 |
| 性能热点 | 仅给**基于代码的静态复杂度推断**（如 O(n·m)）与资源上限，**不提供、不编造任何耗时/吞吐数字**；所有「快/慢」结论均标注「待基准验证」，留给后续 Rust 计划（RUST_PLAN）实测。 |

### 1.3 关键架构事实（评估前提，避免误判）

- 工具只能经注册表调用，`core` 不导入 Web（`ARCH.md:5`、`toolbox/core/registry.py:71-84`）；Web 层按注册表顺序渲染分组（`toolbox/web/views.py:74-90`），每组第一个工具作为首页快捷入口（`views.py:107`），**当前不存在任何视角/角色/分组投影机制**（全仓 grep `perspective/视角/role/frontend/ops/security/student` 仅命中 `operator` 子串与 CSP 头，无现成实现），§5.4 是面向该投影层的纯数据建议。
- HTTP 请求体上限 1 MiB（基线 `toolbox/web/server.py:13` `MAX_BODY = 1024*1024`，`:116-117` 超限 413【返工后行号；基线为 :110-111】）；这意味着**Web 路径**上大多数文本工具天然有 1 MiB 输入兜底，但**注册表/CLI 直调路径**不受此限，部分工具自身也未设上限（如 `text.diff`、`text.stats`、`format.json` 输入侧），评估风险时按两条路径区分。
- 所有工具结果经 `valid_result` 校验且必须可 JSON 序列化，`allow_nan=False`（`toolbox/core/protocol.py:80-96`，其中 :85 为 `json.dumps(..., allow_nan=False)`；HTTP 序列化在 `web/server.py:70`）；错误统一为 `{ok:false,error:{code,message}}`，HTTP 状态码仅 400/403/404/413/500 映射（基线 `server.py:134-135`，返工后 :140-141：`unknown_tool:404`、`internal_error:500`、`invalid_result:500`，其余 400）。
- 资源上限现状（读码核实，行号为基线）：正则输入三参数长度和合计 1,048,576 字符且子进程 1 秒超时（`text/regex.py:11,15-16,19-29`；worker 结果上限 4 MiB，`text/_regex_worker.py:6`）；格式输出 33,554,432 字符（`formats/_shared.py:16-20`）；JWT 1,048,576 字符（`encoding/jwt_decode.py:10` 常量，run 内长度检查基线 :38-39【返工后约 :47-48】）；解释器程序 1,048,576 字符、步数上限最高 10,000,000（`interpreter/_shared.py:4-5`）；stack_vm 指令 65,536/栈 65,536/输出 1,048,576 字符（`stack_vm.py:9-11`）；brainfuck 磁带 1,048,576 单元（`interpreter/_shared.py:6` 常量，检查在 `brainfuck.py:49-50`）；lisp 整数 1,000 位、嵌套深度 256（`lisp.py:11-13,34-35`）；randstr 长度 1,048,576（`misc/randstr.py:23-24`）；endian 十六进制模式 1,048,576 字符（`misc/endian.py:6,44-46`）；codepage 1,048,576 字符（`misc/codepage.py:6,24-25`）；naming 4,096 字符（`misc/naming.py:9,13-14`）；color 128 字符（`misc/color.py:9,82-83`）；bytes 输入 128 字符（基线 `numeric/bytes_units.py:29` 常量、run 检查 :57；返工后常量在 :31、检查在 :59）；CIDR 100 字符（`network/cidr.py:22`）；HTTP URL 2,048 字符（`network/http.py:12`）；TCP 超时 1–30 秒（`network/_shared.py:19-22`）。

### 1.4 局限与免责

1. 频率/替代/视角归属含评估员主观判断，需用户（真实使用者）在 §7 待确认项中拍板，尤其「专业视角是否隐藏」。
2. 性能部分全部是代码级复杂度推断与上限核对，**没有任何基准实测数字**；Rust 改写收益必须以 `RUST_PLAN` 基准（含 Windows 中文+空格路径、Linux 双平台）为准。
3. 替代工具列举基于通用经验，未在本机逐一验证版本与行为；系统命令在 Windows 与 Linux 差异较大（如 `certutil` 仅 Windows、`sha256sum` 主要在类 Unix）。
4. 本报告不重复 Phase1 三份审计的测试质量与跨平台结论，只在相关工具行引用其问题编号。

### 1.5 并行返工状态（评估结束前只读实测，2026-12-27 约 23:40）

评估期间并行返工持续落盘：约 23:40 首次统计为 22 个已跟踪文件修改、3 个未跟踪文件（`tests/test_http_new_tools.py`、`tests/js/app_filter.test.mjs`、`toolbox/web/static/favicon.svg`）；23:43 收尾复查时已增至 26 个已修改（新增 `ARCH.md`、`HANDOFF.md`、`README.md`、`tests/js/index.js`、`tests/js/jsonloss.test.mjs`、`toolbox/web/static/jsonloss.js`）与 4 个未跟踪（另增 `audit/evidence-x/rerereview-favicon.png`）。下表为 **23:40 前后的只读 `git diff`/Read 核实快照**，返工可能在本报告写入期间继续变化（**本报告不替返工正确性背书；按任务约束未跑测试，合并前应由功能/跨平台审核复核**）：

| 审计编号（报告:行） | 问题 | 工作区可见处置（未提交，行号为返工后） |
| --- | --- | --- |
| 功能-M1（functional-review.md:177） | jwt `1e400` 浮点溢出致 500 | `encoding/jwt_decode.py` 新增 `_finite_float`（约 :19-27），header/payload 两处 `json.loads(parse_float=_finite_float)`（约 :61、:65），非有限浮点归入 `invalid_jwt_json` |
| 功能-M2（functional-review.md:212） | url 不校验百分号 | `network/url_parse.py` 新增 `_validate_percent_encoding`（:12-34，校验 `%` 后两位 hex 且 `unquote_to_bytes(...).decode('utf-8')` 严格 UTF-8），run 中对 netloc/path/query/fragment 调用（:56-58） |
| 功能-M3 / 一致-M3（functional-review.md:229；consistency-review.md:355） | date_diff `total_seconds` 是 `seconds` 别名 | `time/date_diff.py:34-46` 改为 `total_microseconds` 整数运算；整秒返回 int、非整秒 `round(...,6)` float；新增 `total_milliseconds`（:66），输出在 :63 |
| 一致-M1（consistency-review.md:353） | expression 错误消息渲染字面量 `None` | `interpreter/expression.py:51` 改为 `raise ToolError("expression_function", "round")`（:214 正确调用范例本就传函数名） |
| 功能-N2（functional-review.md:256） | bytes 输入过度宽容（Unicode 数字/空白/`1.`） | `numeric/bytes_units.py:30` 正则改为 ASCII `[0-9]`（`_MAX_INPUT` 移至 :31） |
| 跨平台-Minor-1（crossplatform-review.md:240） | favicon 404 | 新增 `toolbox/web/static/favicon.svg`；`web/server.py:19` 登记静态路由；模板 head 加 icon 链接（`index.html` 有修改） |
| 跨平台-Minor-2 / 一致-M2（crossplatform-review.md:241；consistency-review.md:354） | `启动工具箱.bat` 的 `py -3` 分支缺 ≥3.10 门槛 | `启动工具箱.bat:8` 已改为 `py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"`（`git diff` 实测仅 1 行变更，与审计建议一致） |
| 跨平台-N1（crossplatform-review.md:247） | Server 头泄露 Python 版本 | `web/server.py:82-85` 覆写 `version_string()` 返回 `"Toolbox"` |
| 跨平台-N3（crossplatform-review.md:249） | 控制台中文编码风险 | `__main__.py` 启动时对 stdout/stderr `reconfigure(encoding="utf-8", errors="replace")` |
| 跨平台-N4（crossplatform-review.md:250） | 安全响应头纵深防御 | `web/server.py:181-182` 新增 `Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`；CSP 四指令（:185-188）逐字未动 |
| 功能-N4/N5（functional-review.md:269,275） | 恒真断言；临时目录建在项目根 | `tests/test_url_parse.py`（+38）、`tests/test_file_compare.py`（+37）有修改，疑似修复，未逐行复核 |
| 其他 | `encoding/_shared.py` UnicodeEncodeError 兜底 | `:28-30` 增加 `UnicodeEncodeError → invalid_utf8`（置于 ValueError 之前） |

23:40 快照时仍未见返工痕迹：功能-N1（jwt 阈值经 HTTP 413 不可达，属设计说明项）、功能-N3（`core/registry.py:82-83` 捕获 `SystemExit`，该文件当时未修改）、一致-M4（`HANDOFF.md:9`「未初始化 git」过时表述）、一致-M5（`ARCH.md` 测试目录树漏 `tests/test_misc.py`）。**23:43 复查时 `HANDOFF.md`、`ARCH.md`、`README.md` 均已进入修改列表，一致-M4/M5 与文档同步可能正在处理，合并时需按最终 diff 复核，不要直接沿用本快照的「未修」判断。** 另需注意：新增未跟踪 `tests/js/app_filter.test.mjs` 与 `app.js`（+3/-1）、`index.html`（+1）的改动，**可能意味着并行 Agent 已在做前端筛选/视角相关功能**；本报告 §5.4 的视角投影分组草案仍可作为输入，但落地前必须与该实现对账，以最终代码为准。

---

## 2. 总览统计

### 2.1 三类结论计数与 ID 清单

| 结论 | 数量 | ID 清单（按注册表顺序） |
| --- | --- | --- |
| **常用-保留** | **37** | `encoding.base64`、`encoding.base64url`、`encoding.hex`、`encoding.url`、`encoding.html`、`encoding.charset`、`encoding.unicode_escape`；`hash.md5`、`hash.sha1`、`hash.sha256`、`hash.sha512`、`hash.hmac`、`hash.file`、`hash.compare`、`hash.uuid4`；`numeric.base`、`numeric.bitwise`、`numeric.bytes`；`text.stats`、`text.frequency`、`text.dedup`、`text.sort`、`text.case`、`text.diff`、`text.regex`；`format.json`、`format.csv_json`；`time.timestamp`、`time.cron`；`network.cidr`、`network.tcp`、`network.dns`、`network.http`；`misc.color`、`misc.randstr`、`misc.naming`、`misc.uuid` |
| **进阶-保留**（角色视角默认收起） | **11** | `encoding.base32`、`encoding.morse`、`encoding.rot13`；`hash.crc32`；`numeric.ieee754`；`format.xml`；`time.timezone`；`interpreter.brainfuck`、`interpreter.lisp`；`misc.endian`、`misc.codepage` |
| **建议修改**（保留，优先修体验/健壮性/审计 bug） | **5** | `encoding.jwt`（审计 functional-M1，**返工工作区已修待复核**）、`time.date_diff`（functional-M3/consistency-M3，**WIP 已修**）、`network.url`（functional-M2，**WIP 已修**）、`interpreter.expression`（consistency-M1，**WIP 已修**）、`interpreter.stack_vm`（一键示例与提示体验，非缺陷；尚未见返工） |

> 说明：`interpreter.stack_vm` 同时属于「建议默认收起的教学/实验工具」（§5.1）与「建议修改」（§6 第 5 项），两个标签维度不同，不矛盾：**可见性**上它在 frontend/ops 收起，**工程动作**上它优先做示例与试点。

### 2.2 按 9 个分组的分布表

| 分组（group key / 中文名 / 模块目录） | 总数 | 常用-保留 | 进阶-保留 | 建议修改 |
| --- | ---: | ---: | ---: | ---: |
| `encoding` 编码转换（`tools/encoding/`） | 11 | 7 | 3 | 1 |
| `hash` 哈希与校验（`tools/hashing/`） | 9 | 8 | 1 | 0 |
| `numeric` 数值与位运算（`tools/numeric/`） | 4 | 3 | 1 | 0 |
| `text` 文本分析（`tools/text/`） | 7 | 7 | 0 | 0 |
| `format` 数据格式（组 ID 单数；目录 `tools/formats/`） | 3 | 2 | 1 | 0 |
| `time` 时间工具（`tools/time/`） | 4 | 2 | 1 | 1 |
| `network` 网络工具（`tools/network/`） | 5 | 4 | 0 | 1 |
| `interpreter` 内置解释器（`tools/interpreter/`） | 4 | 0 | 2 | 2 |
| `misc` 杂项工具（`tools/misc/`） | 6 | 4 | 2 | 0 |
| **合计** | **53** | **37** | **11** | **5** |

### 2.3 建议默认收起/隐藏清单（供 perspectives 投影层直接使用）

- **进阶折叠（专业视角默认收入「进阶/实验」组或组内折叠，general/student 全显）——12 个 ID**：
  `encoding.base32`、`encoding.morse`、`encoding.rot13`、`hash.crc32`、`numeric.ieee754`、`format.xml`、`time.timezone`、`interpreter.brainfuck`、`interpreter.lisp`、`interpreter.stack_vm`、`misc.endian`、`misc.codepage`。
- **部分专业视角建议「隐藏入口」（搜索仍可命中；general/student 不隐藏）**：
  - frontend：`encoding.morse`、`encoding.rot13`、`interpreter.brainfuck`、`interpreter.lisp`、`interpreter.stack_vm`；
  - ops：`encoding.morse`、`encoding.rot13`、`interpreter.brainfuck`、`interpreter.lisp`、`interpreter.stack_vm`、`misc.color`；
  - security：`misc.color`（其余教学类在 security 收入「解释器与 VM 实验」组，仅折叠不隐藏）。
- **不建议隐藏的「低频但高不可替代」工具**：`network.cidr`、`network.dns`、`network.tcp`、`misc.endian`、`numeric.bitwise`、`numeric.ieee754`、`encoding.charset`、`misc.codepage`、`hash.hmac`、`time.cron` —— 它们在对应专业视角应保持「显示」，仅在不相关视角折叠。

---

## 3. 53 工具总表

### 3A. 评估主表（按注册表顺序；「替代」为经验列举，未逐一实测）

| ID（中文名） | 组 | 频率 | 现成替代（离线/隐私/批量/中文路径等约束下的相对优势） | 不可替代性 | 教学/娱乐 | 维护成本与风险（证据） | 性能热点（静态推断，待基准） | 结论 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `encoding.base64`（Base64 编解码） | encoding | 高 | Windows `certutil -encode/-decode`、类 Unix `base64`、`openssl base64`、`python -c`；在线站有数据出本机风险。本工具离线、UTF-8、严格填充校验（`base64_codec.py:10-14`）、双语、无需记命令 | 高（通用基础设施，严格性略胜 `certutil`） | 中 | 低；实现仅 17 行（`base64_codec.py`），标准库 C 实现 | 低；`base64` 为 C，大文本线性 | **常用-保留** |
| `encoding.base64url`（Base64URL 无填充） | encoding | 中高 | `python -c` 手工替换、在线站；JWT/URL-safe 场景专用。本工具严格字符集+非规范尾位拒绝+容忍填充（`_base64url.py:19-45`），且是 `encoding.jwt` 的解码依赖（`jwt_decode.py:7,44-45`） | 中高（与 base64 近似但字母表/填充语义不同，Web 高频） | 中 | 低；共享模块被两工具复用 | 低 | **常用-保留** |
| `encoding.jwt`（JWT 解码不验签） | encoding | 中高 | jwt.io 等在线站（令牌可能含敏感 claim，隐私风险）；`python -c` 手工 base64+json。本工具离线、不接受密钥、不联网、时间 claim 本地化（`jwt_decode.py:60-94`）、密码/签名不外发 | 高（离线安全分析场景独特；「只解码不验签」边界清晰，`jwt_decode.py:109-121`） | 高（安全/后端/面试） | **中**：审计 functional-M1，`1e400` 浮点溢出致 HTTP 500 `invalid_result`（`jwt_decode.py:49-58`）；N1 工具阈值在 HTTP 层被 413 提前拦截；N7 签名段不校验 | 低；仅解码两段 JSON，1 MiB 上限 | **建议修改** |
| `encoding.base32`（Base32 编解码） | encoding | 低 | `python -c base64.b32encode`、`openssl`、在线站；主要用于 TOTP 密钥/打包。本工具严格往返校验（`base32_codec.py:10-15`） | 中（场景窄但 TOTP/密钥场景不可替代） | 中（2FA 原理教学） | 低；18 行 | 低 | **进阶-保留**（security 视角显示） |
| `encoding.hex`（十六进制编解码） | encoding | 高 | `certutil -encodehex`、`xxd`/`od`、`python -c`、IDE 十六进制视图。本工具网页化、中文 UTF-8 往返（`hex_codec.py:6-11`）、无需终端 | 中高（抓包/逆向/字节调试高频；但解码不接受空白分隔，见 §6-6） | 中 | 低；7 行 | 低 | **常用-保留** |
| `encoding.url`（URL 编解码） | encoding | 高 | `python -c urllib.parse`、`curl`、在线站。本工具 `quote(safe="")` 全编码、解码严格校验 `%` 转义（`url_codec.py:7-14`） | 中高（与 `network.url` 分工：本工具做编码转换，后者做组件解析） | 中 | 低；注意与 `network.url` 共用 `invalid_url` 文案造成预期落差（functional-M2） | 低 | **常用-保留** |
| `encoding.html`（HTML 实体） | encoding | 中 | 在线实体转换、`python html.unescape`、IDE。本工具用 `html.entities.html5` 全量命名实体+数字实体，严格一层解码（`html_entities.py:8-27`） | 中（爬虫/前端/CTF 常用，离线） | 中 | 低；裸 `&`/残缺实体报错符合「严格一层」契约 | 低（正则 C） | **常用-保留** |
| `encoding.charset`（字符集转换与乱码修复） | encoding | 中高（中文用户痛点） | Linux `iconv`；Windows 无统一 CLI；在线乱码修复站（编码内容出本机）。本工具支持 convert/convert_hex/repair 三模式、4 字符集（元组 `charset.py:8`）、失败字符定位（`charset.py:23-40`；共享编解码在包级 `toolbox/tools/_charset.py:6-15`，注意不是 `encoding/_charset.py`），repair 不猜测编码 | 高（GBK 老系统/爬虫/乱码修复是本机真实高频；有「误用字符集→还原字节→按原字符集解读」的结构化修复） | 高（编码原理/安全） | 中：与 `misc.codepage` 高度重复（§5.2）；默认 `gbk→utf-8`（`charset.py:55-59`）贴合中文但与 codepage 默认相反，需文档说明 | 低（codecs C） | **常用-保留** |
| `encoding.unicode_escape`（Unicode 转义 `\uXXXX`/`\xHH`） | encoding | 中 | 在线转换、`python -c`、IDE 插件。本工具编码支持 UTF-16 码元代理对与 UTF-8 字节两种风格，解码自动识别混排（`unicode_escape.py:10-32`） | 中高（JS/JSON 逆向、日志与 payload 分析常用） | 中高（编码/JS 教学） | 低；正则+codecs | 低 | **常用-保留** |
| `encoding.morse`（摩斯电码） | encoding | 低 | 大量在线摩斯翻译站、手机 App。本工具离线、支持字母数字与常用标点（`morse.py:5-16`），但仅 ASCII（`morse.py:21`） | 低（玩具/趣味为主，无生产工作流） | 高（通信史/科普/CTF 趣味题） | 低；33 行；汉字直接报错 | 低 | **进阶-保留** |
| `encoding.rot13`（ROT13） | encoding | 低 | `tr A-Za-z N-ZA-Mn-za-m`、在线站、`codecs.encode('rot_13')`（本工具即如此，`rot13.py:6-7`） | 低（教学/趣味混淆，无安全强度） | 高（面试/编码入门） | 极低；5 行包装 | 低 | **进阶-保留** |
| `hash.md5`（MD5 摘要） | hash | 中高 | Windows `certutil -hashfile`、`Get-FileHash -Algorithm MD5`、类 Unix `md5sum`、`openssl dgst -md5`。本工具文本一键、双语、空串合法（`hashing/_shared.py:41-45`） | 中（算法已破，仅兼容/非对抗校验；与文件哈希互补） | 高（哈希教学/面试） | 低；弱算法需在 UI/文档提示「不用于安全签名」 | 低（hashlib C） | **常用-保留** |
| `hash.sha1`（SHA-1 摘要） | hash | 中 | 同上 `sha1sum`/`certutil`。本工具同工厂（`sha1.py` 2 行） | 中（遗留签名/证书/版本库兼容；碰撞已实际化，不建议新安全用途） | 高 | 低 | 低（C） | **常用-保留** |
| `hash.sha256`（SHA-256 摘要） | hash | 高 | `sha256sum`、`Get-FileHash`、`certutil`、`openssl`。本工具为文件哈希默认算法（`file_hash.py:38`），文本/文件/比对三入口一致 | 高（完整性校验通用） | 高 | 低 | 低（C，I/O 分块） | **常用-保留** |
| `hash.sha512`（SHA-512 摘要） | hash | 中 | `sha512sum`、`openssl dgst -sha512`。本工具同工厂，供高安全/签名场景 | 中（与 sha256 同族，低频但常被要求） | 中 | 低 | 低（C） | **常用-保留** |
| `hash.hmac`（HMAC 消息认证码） | hash | 中 | `openssl dgst -hmac`、`python -c hmac`、各语言库。本工具支持 md5/sha1/sha256（默认）/sha512，密钥不回显（`hmac_tool.py:7-12`），UI 密钥框为 password 且提交后清空（`views.py:38-39`、HANDOFF:82） | 高（API 签名/Webhook/安全课程；离线、密钥不落日志） | 高（安全/后端面试） | 低；注意密钥为 UTF-8 文本（`_shared.py:18-22`），不支持原始字节密钥 | 低（C） | **常用-保留** |
| `hash.crc32`（CRC32 校验和） | hash | 低中 | `python zlib.crc32`；`certutil` 不支持 CRC32；归档工具内置。本工具固定 8 位小写十六进制、保留前导零（`_shared.py:26-30`），文件哈希也可选 crc32（`file_hash.py:38`） | 中（压缩包/协议/固件常见 CRC32；非密码学，不能防篡改） | 中（网络工程/协议教学） | 低；文本与文件两入口 | 低（binascii C） | **进阶-保留**（ops/security 显示） |
| `hash.file`（文件哈希） | hash | 中高 | `Get-FileHash`（Windows）、`sha256sum`/`md5sum`（类 Unix）、`certutil -hashfile`。本工具 256 KiB 分块流式（`file_hash.py:9,17-19`），支持中文+空格路径（测试覆盖），四类摘要+crc32，结构化文件错误码（`:20-27`） | 高（大文件不占内存、跨平台、错误可定位 field） | 中 | 低；跟随符号链接（`Path.open`），无目录哈希；路径相对进程 CWD（ARCH:185） | 低（I/O 与 C 摘要，分块） | **常用-保留** |
| `hash.compare`（两个文件比对） | hash | 中 | `fc /b`、`cmp`、`diff`、`Get-FileHash` 后人工比；`sha256sum` 双文件。本工具双文件同块流式、双哈希、首差异字节偏移、尺寸、identical 布尔一次返回（`file_compare.py:57-109`）；差异后循环**无 break、继续读到 EOF** 以产出完整双哈希（`:67-97`，首差异扫描 `:86-92`，短块先 EOF 的偏移在 `:93-95`，注释 `:94`，identical 判定 `:97`，返回字段 `:98-109`） | 中高（完整性比对+首差异偏移的组合是 CLI 碎片能力，网页化独特） | 中（取证/校验） | 低中：差异后仍读完两文件（设计取舍，`file_compare.py:94` 注释）；超大文件+大差异时 I/O 时长；路径错误分 field（`:35-54`） | 低（I/O bound） | **常用-保留** |
| `hash.uuid4`（生成 UUID v4） | hash | 高 | `uuidgen`、PowerShell `[guid]::NewGuid()`、`python -c uuid`、在线生成器。本工具无参一键（`uuid4.py:6-10`），离线、用标准库 `uuid.uuid4`（底层 OS 随机源） | 中（能力普通但高频、零摩擦） | 低 | 极低；与 `misc.uuid` 解析互补（§5.2） | 极低 | **常用-保留** |
| `numeric.base`（整数进制转换） | numeric | 中高 | `python -c int(...,base)`、`calc.exe` 程序员模式（仅 2/8/10/16）、在线进制转换器。本工具支持 2/8/10/16/36、正负号；输入可被 `int()` 按匹配进制接受 `0b/0o/0x` 前缀（如 `0x10` 配 16 进制；工具不主动剥前缀，输出为不带前缀纯数字，`_integers.py:9-50`、`base.py:5-7,18,22`），超大整数分块递归且不改进程位数限制 | 高（学生/面试/逆向；36 进制与超大数是计算器短板） | 高（进制/数制课程） | 中：无输入长度上限（HTTP 1 MiB 兜底）；二/八/十六进制走原生 `int()`（`_integers.py:10`），依赖 CPython 对 2 的幂进制不限制位数的行为，需在 Windows/Linux 双平台回归 | 中（超大整数分块与大整数除法，待基准） | **常用-保留** |
| `numeric.bitwise`（按位运算与移位） | numeric | 中 | `python -c`、`calc.exe` 程序员模式、IDE 进制视图。本工具 and/or/xor/not/shl/shr 六运算、五进制输入输出、无限符号扩展有符号语义（`bitwise.py:11-25`），左移上限 1,000,000 位（`:8,23-24`） | 中高（网络掩码/标志位/逆向/面试；`~0=-1` 语义明确） | 高（计算机组成/网工） | 低；`right` 对 not 可选（`:14-15`），移位量按十进制解析（`:18`） | 低（大移位输出可能大，已有上限） | **常用-保留** |
| `numeric.ieee754`（IEEE 754 浮点位模式） | numeric | 低中 | 在线 IEEE754 转换器、`python struct`、程序员计算器（部分支持）。本工具 single/double、编码/解码、符号/指数/尾数分段、原始位模式与精确十进制（`ieee754.py:54-78`），保留负零与 NaN 载荷，single 中点舍入特判（`:12-20`） | 高（教学/调试独特且严谨，在线工具质量参差） | 高（计组/网络协议浮点） | 中：仅 32/64 位，无 fp16/bf16；编码输入只接受十进制 float（`:23-35`），不接受十六进制浮点；`repr(number)` 为字符串（`:75`） | 低（struct C） | **进阶-保留**（student/security 显示） |
| `numeric.bytes`（容量单位换算） | numeric | 中高 | 在线单位换算、GNU `numfmt`（部分单位）、`python Decimal`。本工具 16 个 bit/B 单位（`bytes_units.py:8-25`）、二进制 1024 与十进制 1000 因子全整数建表、Decimal 400 精度（`:70`）、28 位有效数字（`:32`）、固定小数写法（`:35-54`），run 在 `:57-82` | 中高（运维/带宽/存储/下载速率场景，精确无浮点科学计数法） | 中（单位与进制教学） | 低：审计功能-N2 指出输入比「ASCII 十进制」宽容（Unicode 数字/首尾空白/`1.`，基线 `bytes_units.py:28,56`）；**返工工作区已把数字正则收紧为 ASCII `[0-9]`（返工后 `:30`，`_MAX_INPUT=128` 在 `:31`），待合并复核** | 低（Decimal 为 C 加速） | **常用-保留** |
| `text.stats`（中英文字符词行统计） | text | 中 | `wc -m/-w/-l`（中文按词统计弱）、在线字数统计、Word 字数。本工具总字符/词/行 + 中英分列九项（`stats.py:5-33`），汉字按字、英文按词（`_shared.py:12-21`） | 中高（中英文混排统计是 `wc` 短板，离线） | 中 | 低；`characters` 为 Unicode 码点（`stats.py:23`），与「字节数」不同，UI 需说明 | 低（单遍 O(n)） | **常用-保留** |
| `text.frequency`（词频统计） | text | 中 | 在线词频工具、`python collections.Counter`、`sort|uniq -c`（中文按行）。本工具复用中英分词、英文小写合并、可选区分大小写、按频次降序同频保首次序（`frequency.py:7-9`） | 中（日志/语料/安全文本分析；与 stats 互补：总量 vs 分布） | 中高（NLP/安全分析入门） | 低；大文本无自身上限（HTTP 1 MiB 兜底） | 低中（Counter + 正则 C，待基准） | **常用-保留** |
| `text.dedup`（文本去重） | text | 中 | `sort -u`、`uniq`（需先排序且只去相邻）、Excel 删除重复。本工具行/字符两模式、**保留首次出现顺序**、保留原换行风格（`dedup.py:5-10`、`_shared.py:24-30`） | 中高（名单/日志/IP 列表去重高频，保序是相对 `sort -u` 的差异点） | 低 | 低 | 低（dict 哈希，O(n)） | **常用-保留** |
| `text.sort`（文本排序） | text | 中 | `sort`（行字典序/长度需配合）、Excel、IDE。本工具行/字符/长度三模式、升降序、稳定排序、保留 CRLF 与末尾空行（`sort.py:5-12`） | 中（长度排序与换行保真整合度好；能力本身常见） | 低 | 低 | 低（Timsort C） | **常用-保留** |
| `text.case`（大小写转换） | text | 高 | `tr`、`python str.upper/lower/title/capitalize/swapcase`、IDE 快捷键。本工具五模式一键（`case_convert.py:5-15`） | 低中（能力简单但高频、网页化零命令） | 低 | 极低 | 极低 | **常用-保留** |
| `text.diff`（文本逐行对比） | text | 中高 | `diff -u`、`fc`、VS Code 比较、在线 diff。本工具手写 LCS（无外部命令/依赖）、输出 added/deleted/unchanged 结构化记录、忽略行结束符差异、保留行内空白（`diff.py:4-70`） | 中高（离线、网页、JSON 结构化、中文路径；CLI diff 输出对非终端用户不友好） | 高（算法/面试） | **中**：无注册表级行数/字符上限；`before.index(line, old_start)` 每个公共行线性查找（`diff.py:61-62`），重复行多时额外 O(k·n)；详见 §5.3 | **中高（疑似头号热点，待基准）**：滚动 DP O(n·m)（`diff.py:4-14`）+ Hirschberg 分治（`:17-46`）纯 Python 循环 | **常用-保留**（建议同步做健壮性加固，见 §6-8） |
| `text.regex`（正则测试器） | text | 高 | regex101 等在线站（联网/隐私）、IDE 插件、`python -c re`。本工具子进程隔离 + 1 秒硬超时 + 结果上限，返回零宽匹配、码点位置、分组/命名组、替换预览（`regex.py:14-34`、`_regex_worker.py:13-56`） | 高（安全/开发高频；灾难性回溯防护与结构化分组是亮点） | 高 | 低（隔离设计成熟，审计 consistency §5 红线④通过）；语义为 Python `re`（不支持反向引用以外的 RE2 特性差异无需担心，因为本来就是 Python） | 低（`re` 为 C，且超时杀进程） | **常用-保留** |
| `format.json`（JSON 格式化/压缩/校验） | format | 高 | `jq`、`python -m json.tool`、VS Code、在线 JSON 站。本工具手写 tokenizer **保留键顺序、重复键与原始数字写法**（大整数无损，`json_tool.py:9-21,63-85`），错误带行列（`formats/_shared.py:23-24`） | 高（无损大整数/重复键是相对 `json.tool` 的差异化能力；前端配合 `jsonloss.js`） | 中 | 中：字符级 Python 循环（`json_tool.py:24-58`）；输出 32 MiB 上限（`_shared.py:16-20`）；无 jq 查询/排序键选项 | 中（大 JSON 字符级解析，待基准） | **常用-保留** |
| `format.xml`（XML 格式化） | format | 中低 | `xmllint --format`、`python xml.dom.minidom`、IDE、在线站。本工具保留声明/注释/命名空间/混合文本/CDATA，拒绝 DOCTYPE 防实体攻击（`xml_tool.py:11-13,58-75`） | 中（老系统/配置/报文仍常见；安全上拒绝 DOCTYPE 是加分项） | 中（Web 安全/XXE 教学） | 中：渲染递归遇超深嵌套可能 `RecursionError` 被转 `xml_too_deep`（`xml_tool.py:73-74`）；无缩进宽度/XML→JSON | 低（expat C 解析，渲染为 Python 递归） | **进阶-保留**（frontend/ops/security 显示） |
| `format.csv_json`（CSV↔JSON） | format | 中高 | `csvkit`、`python csv/json`、Excel（编码与前导零问题）、在线转换。本工具带表头双向、BOM 容忍、引号内逗号/换行/双引号、保留前导零（字符串单元格）、CRLF 输出、重复/空列名与列宽校验（`csv_json.py:9-71`） | 中高（数据处理/运维/前端高频，离线且不被 Excel 改类型） | 中 | 低中：仅逗号分隔（无 TSV/分号自动探测）、仅 UTF-8 输入、JSON→CSV 仅扁平对象数组（嵌套拒绝，`csv_json.py:39-46,59-60`） | 低（csv C + 手工 JSON 输出） | **常用-保留** |
| `time.timestamp`（时间戳↔日期） | time | 高 | `date +%s`/`date -d @`（类 Unix）、在线时间戳站、PowerShell `[DateTimeOffset]`。本工具秒/毫秒、UTC/本地/固定偏移/IANA、负时间戳与毫秒整数运算（`timestamp.py:11-23`、`_shared.py:43-61`） | 高（日志/取证/开发高频，离线、时区可控） | 中高（Unix 时间/时区教学） | 低；to_datetime 输入限 1–18 位数字（`timestamp.py:18`），不支持微秒时间戳（仅秒/毫秒单位） | 极低 | **常用-保留** |
| `time.date_diff`（日期时间差） | time | 中 | `python datetime`、在线日期差计算器、Excel DATEDIF。本工具 UTC 瞬时差、带符号秒/毫秒、绝对值与带符号两套分解、ISO 回显与 DST 处理（基线 `date_diff.py:23-60`；返工后 98 行） | 中（运维/取证/项目工期；结构化 breakdown 比在线站细） | 中 | 中（**审计功能-M3/一致-M3，基线 `total_seconds` 是向下取整 `seconds` 的别名、亚秒丢失且与 ARCH:231「精确总量」不符（基线 `date_diff.py:34-37,52-55`）；返工工作区已改为 `total_microseconds` 整数运算、整秒 int/非整秒 float 并新增 `total_milliseconds`（返工后 `:34-46,:63,:66`），待合并复核**）；负亚秒 floor 语义随修复消失，需同步测试与 ARCH 措辞 | 极低（datetime C） | **建议修改**（WIP 已修，复核后可转常用） |
| `time.timezone`（时区换算） | time | 中低 | 在线时差表、`date` 命令 TZ、`python zoneinfo`。本工具 UTC/local/固定偏移/IANA 互转、保留毫秒、DST 跳过/重复语义（`timezone.py:5-12`、`_shared.py:16-40`：`parse_zone` :16-31、`wall_instants` :34-40） | 中（跨时区协作/日志；与 timestamp 的时区参数有重叠但支持任意两时区） | 中 | 低：精简环境缺 tzdata 时结构化 `invalid_timezone` 且不联网（HANDOFF:80） | 极低 | **进阶-保留**（ops/security 显示） |
| `time.cron`（Cron 未来 5 次） | time | 中高（运维） | crontab.guru 等在线站、`crontab` 手册、`python croniter`（第三方）。本工具五段表达式、`*`/区间/列表/步长、日与星期 OR 语义（`either_day` 判定 `cron.py:63`，分支 `:46-50`：OR `:46-48`/AND `:49-50`）、DST 重复时间经 `wall_instants` 展开（`:68-73`）、400 年周期有界扫描（`cron.py:9-78`），不执行任务 | 中高（离线、中文、可指定起点与时区、给出 5 次而非只校验语法） | 高（运维/调度面试） | 低中：仅五段（无秒/年）；最坏扫描 146,097 天（常量 `:11`、扫描 `:39-40`）但有界；表达式 512 字符上限（`:54`）；`cron_no_match` 边界（`:78`） | 低（有界日期循环，datetime C） | **常用-保留** |
| `network.cidr`（IP/CIDR 计算） | network | 中高（网工/安全） | 在线 CIDR 计算器、`ipcalc`、`python ipaddress`、PowerShell。本工具 IPv4/IPv6、网络/掩码/广播/可用主机数/首尾范围，IPv6 无广播且 /127 特殊处理（`cidr.py:6-41`） | 高（网络工程与安全侦察高频，离线、IPv6 支持完整） | 高（网工课程/面试） | 低；基于标准库 `ipaddress`；输入限 100 字符（`cidr.py:22`） | 极低 | **常用-保留** |
| `network.url`（URL 解析） | network | 中高 | 浏览器地址栏、`python urllib.parse.urlsplit`、在线 URL 解析。本工具组件化输出、重复 query 参数保留顺序、中文百分号解码、**密码只回 `password_present` 不回明文**（基线 `url_parse.py:11-47`；返工后 95 行） | 中高（爬虫/安全/调试；密码脱敏与 query 数组结构化是亮点） | 中 | 中（**审计功能-M2：基线不校验百分号转义且 `%E4` 静默替换为 U+FFFD（基线 `url_parse.py:28-31,41`），与共用 `invalid_url` 文案「检查百分号编码」矛盾；返工工作区已新增 `_validate_percent_encoding`（`:12-34`）并对 netloc/path/query/fragment 调用（`:56-58`），待复核**）；用户名仍明文返回（返工后 `:68`，需知悉） | 极低 | **建议修改**（WIP 已修，复核后可转常用） |
| `network.tcp`（TCP 端口探测） | network | 中 | Windows `Test-NetConnection`、类 Unix `nc -vz`/`telnet`、`python socket`。本工具单端口、毫秒延迟、open/refused/timeout/unreachable/dns_not_found 结构化状态、1–30 秒超时（`tcp.py:8-43`、`_shared.py:19-22`） | 中（安全自查/运维；不做端口段扫描，定位克制） | 中（网络/安全实验） | 低：仅单端口、无 banner 抓取；`create_connection` 只覆盖连接阶段超时（`tcp.py:14`） | 低（I/O 等待） | **常用-保留** |
| `network.dns`（DNS 查询） | network | 中 | `nslookup`/`dig`/`Resolve-DnsName`、在线 DNS 查询。本工具走系统解析器 `getaddrinfo(SOCK_STREAM)`、去重排序 A/AAAA 列表、失败结构化 `dns_not_found`（`dns.py:7-16`）；工具自身不做缓存、不下载任何数据（仍受操作系统解析器缓存与本机网络栈影响，HANDOFF:83） | 中（运维/安全；结果结构化） | 中 | **中低**：无 timeout 参数（`dns.py:10` 直接 `getaddrinfo`，超时依赖系统解析器）；无自定义 DNS 服务器/DoH；依赖本机网络栈（HANDOFF:83） | 低（I/O 等待） | **常用-保留** |
| `network.http`（HTTP GET 状态与响应头） | network | 中 | `curl -I`/`curl -sI`、`Invoke-WebRequest`、浏览器 DevTools。本工具仅 GET、不读响应体、非 2xx 也算成功探测、固定 UA、**显式禁用代理**（`http.py:39-60`），超时 1–30 秒（`_shared.py:19-22`） | 中（状态/头检查；禁代理利于内网直连，也意味着代理-only 环境不可用） | 中（HTTP 教学） | 中低：未自定义重定向策略，沿用 urllib 默认跟随 3xx（`http.py:42-47` 仅替换 ProxyHandler）；不支持自定义方法/头/体；URL 限 2048 字符（`:12`） | 低（I/O 等待） | **常用-保留** |
| `interpreter.expression`（表达式求值器） | interpreter | 中 | `python -c`（有注入风险且需记语法）、系统计算器、在线表达式器。本工具白名单递归下降（不调用 `eval`，`expression.py:73-110`）、变量赋值、10 个函数与 pi/e、返回变量表与步数（`:243-260`） | 中高（安全计算器/教学；白名单比 eval 安全，可在离线页面运行） | 高（编译原理/表达式解析） | 中（**审计一致-M1：基线 `round(1.5,1.5)` 错误消息渲染字面量 `None`（`expression.py:49-51` 未传 field，文案 `expression_function` 含 `{field}`，zh-CN.json:51）；返工工作区已在 `expression.py:51` 补传 `"round"`，待复核**）；递归下降无嵌套深度上限，深括号可能以 `internal_error` 而非结构化错误返回（对比 lisp 有 256 深度限制）；除法始终浮点（`4/2=2.0`，`:228-231`） | 中（步数上限 1 万默认、最高 1000 万，`expression.py:270-272`；递归调用开销，待基准） | **建议修改**（WIP 已修错误字段；深度防护仍待做） |
| `interpreter.brainfuck`（Brainfuck 解释器） | interpreter | 低 | 大量在线 BF 解释器、`python` 手写。本工具标准 8 指令、括号配对预编译、字节单元 0–255 循环、磁带按需扩展（上限 `_shared.py:6`，检查 `brainfuck.py:48-51`）、返回输出/步数/指针/输入消费（`brainfuck.py:28-81`） | 低（纯教学/娱乐；无生产用途） | 高（编程语言/图灵完备科普、CTF） | 中低：输出按 latin-1 解码（`brainfuck.py:76`），UTF-8 中文程序输出会乱码且无输出编码选项；步数检查为自增后 `if steps > step_limit`（`:42-44`），与 stack_vm 循环顶 `>=`（`stack_vm.py:87-88`）风格差一——逐行推演两者实际执行指令数都恰为上限值（超限检查发生在第 limit+1 步执行前），不构成越界，仅计数时机不一致；不返回磁带内容/断点 | 中（长循环纯 Python 取指，上限 10 万默认/1000 万，待基准） | **进阶-保留** |
| `interpreter.lisp`（mini-Lisp 解释器） | interpreter | 低 | 真正 Scheme/Common Lisp 实现（功能远超）、在线 Scheme。本工具前缀表达式、`if/define/lambda`、词法作用域、递归与尾调用优化、1000 位整数、256 深度（`lisp.py:107-175`），随仓两个夹具（`tests/fixtures/factorial.lisp` 7 行、`fib.lisp` 6 行） | 低（教学子集，非通用 Lisp；无字符串/quote/IO） | 高（函数式/编译原理/面试） | 中：无字符串字面量（仅整数与符号，`lisp.py:42-49`）；递归参数求值仍受 256 深度限制（`:112-114`）；`_run` 末尾 `result` 依赖解析非空保证（`:169-175`，`_parse` 已拦空，安全）；闭包结果显示为 `<procedure>`（`:174`） | 中（递归/闭包 Python 对象开销，待基准） | **进阶-保留** |
| `interpreter.stack_vm`（栈式虚拟机与汇编器） | interpreter | 低 | 无对应通用工具（自研教学 VM）；GDB/汇编器是真实工具但门槛高。本工具 **9 个操作码**（push/pop/dup/add/sub/jmp/jz/print/halt，操作数元数表 `stack_vm.py:12-15`）汇编+执行一体、标签解析、源行号错误、i64 溢出检查、指令/栈/输出三重上限，返回指令列表/输出/栈/步数（`stack_vm.py:30-129`），随仓 `tests/fixtures/print_1_to_5.asm`（14 行，用到全部 9 个操作码） | 中（独特教学/面试演示；可作为 VM/逆向入门，非生产工具） | 高（组成原理/汇编/VM 设计） | 中：无一键载入示例（夹具在 `tests/` 且不被 Web 静态路由暴露；基线 `server.py:15-19` 静态表仅 3 资源，返工后 `:15-20` 为 4 资源仍无 tests 路由）；无单步/断点/寄存器视图；默认 10 万步、最高 1000 万（`stack_vm.py:145-146`，标签长度 1～1000 万在 :146）；i64 边界严格（`:24-27`） | **中高（Rust 性能试点首选玩具，待基准）**：每步 dict 取指+栈操作（`:86-120`） | **建议修改**（示例/提示，见 §6-5） |
| `misc.color`（颜色格式互转） | misc | 中 | 在线颜色转换、浏览器 DevTools、设计软件取色器。本工具 `#RGB/#RRGGBB/rgb()/hsl()` 自动识别，统一输出 HEX/RGB/HSL（`color.py:12-94`），支持百分比 RGB | 中（前端/设计高频小工具，离线） | 低中（色彩模型教学） | 低：不支持 8 位 HEX alpha、CMYK/OKLCH；HSL 饱和度/亮度要求百分号（`:42-58`） | 极低 | **常用-保留** |
| `misc.endian`（字节序翻转） | misc | 低中 | `python struct`/`int.to_bytes`、在线字节序工具、Wireshark/十六进制编辑器。本工具整数 16/32/64 位与任意 hex 字节串双模式，支持翻转与大小端并排显示（`endian.py:15-60`） | 中高（协议/逆向/网工分析；整数+hex 双模式与并排显示比 `python -c` 顺手） | 高（网络字节序/协议教学） | 低：hex 模式下 `bits` 参数仅校验不参与计算（`endian.py:47,60` 输出按实际字节）；整数模式限 20 位数字（`:22-23`） | 极低 | **进阶-保留**（security/ops 显示） |
| `misc.codepage`（字符集转换与乱码修复） | misc | 中 | `iconv`、在线乱码修复站；与 `encoding.charset` 高度重复（§5.2）。本工具 6 字符集（多 `gb18030`、显式 `utf-16le/be`）、BOM 剥离、三模式（`codepage.py:5-40`） | 中（能力是 charset 超集方向，但默认值与 charset 不同，用户易困惑） | 中 | 中：与 `encoding.charset` 双份近似实现（`codepage.py:23-40` vs `charset.py:23-40`），后续改 bug 需双改；`misc/__init__.py:1-3` 未显式导出 `uuid_parse`（靠 `toolbox/tools/__init__.py:32` 直接导入子模块，可运行但包导出不一致） | 低（codecs C） | **进阶-保留**（建议与 charset 同组并列、文案分工，见 §6-7） |
| `misc.randstr`（安全随机字符串） | misc | 中高 | `pwgen`、`openssl rand -base64`、PowerShell `[Random]`（非安全）/`RNGCryptoServiceProvider`、在线密码生成器。本工具用 `secrets.choice`（CSPRNG）、**9 个字符集**（letters/digits/lower/upper/alphanumeric/symbols/hex/base64/all_chars，`randstr.py:7-17`）、长度 0–1,048,576（`randstr.py:20-27`） | 中高（运维/开发/测试数据；安全随机是相对普通随机的关键差异） | 低中 | 低：逐字符 Python 循环（`:26`），超长可优化；**无独立 URL-safe 字符集**（现有 `base64` 为字母表+`+/` 且无 `=` 填充，`:15`；`all_chars`=字母数字+`string.punctuation`，`:16`）、无强度评估；与未来 `crypto.token` 定位需预留（§5.2） | 低中（1 MiB 逐字符，待基准；可 Python 层优化） | **常用-保留** |
| `misc.naming`（命名风格互转） | misc | 中高（前端/开发） | 在线命名转换站、IDE 插件、`python` 正则。本工具 snake/camel/Pascal/kebab/CONSTANT/Title 六风格，处理缩写与数字边界（`naming.py:12-48`），输入限 4,096 字符 | 中高（前后端联调/代码生成高频，离线） | 中（命名规范教学） | 低中：`\w` 默认含 Unicode，中文片段会被当作一个「词」原样 capitalize（`naming.py:15,18-27`），中英混排结果需实测说明；不支持自定义分隔符 | 极低 | **常用-保留** |
| `misc.uuid`（UUID 解析与校验） | misc | 中 | 在线 UUID 解析、`python uuid`、各语言库。本工具接受 URN/花括号/32 位无连字符/标准格式，返回 canonical/hex/urn/braced/version/variant/RFC4122/nil/max（`uuid_parse.py:15-45`），空串走 `required`、空白串走 `invalid_uuid`（HANDOFF:74 裁定） | 中高（审计/取证/排障：版本与变体判断、nil/max 识别是生成器不具备的） | 中（UUID 规范/面试） | 低；正则先校验再 `uuid.UUID`（`:7-11,29`），格式严格 | 极低 | **常用-保留** |

### 3B. 五视角默认可见性投影表

图例：**显**＝该视角目录中正常显示；**收**＝归入「进阶/实验」组或组内默认折叠（仍在目录/搜索中）；**隐**＝该视角默认不展示入口（建议搜索仍可命中，不删除能力；general 与 student 一律「显」，满足红线）。组名简称见 §5.4 完整草案。

| ID | general | frontend | ops | security | student | 建议归属组（前／运／安，简称） |
| --- | --- | --- | --- | --- | --- | --- |
| `encoding.base64` | 显 | 显 | 显 | 显 | 显 | 编码转义／编码字符集／编码混淆 |
| `encoding.base64url` | 显 | 显 | 显 | 显 | 显 | 编码转义／编码字符集／编码混淆 |
| `encoding.jwt` | 显 | 显 | 显 | 显 | 显 | 编码转义／认证密钥／编码混淆（令牌分析） |
| `encoding.base32` | 显 | 收 | 收 | 显 | 显 | 编码转义（进阶）／编码字符集（进阶）／编码混淆（TOTP） |
| `encoding.hex` | 显 | 显 | 显 | 显 | 显 | 编码转义／编码字符集／编码混淆 |
| `encoding.url` | 显 | 显 | 显 | 显 | 显 | 编码转义／网络运维／网络侦察 |
| `encoding.html` | 显 | 显 | 收 | 显 | 显 | 编码转义／编码字符集（进阶）／编码混淆 |
| `encoding.charset` | 显 | 收 | 显 | 显 | 显 | 编码转义（进阶）／编码字符集／字符乱码 |
| `encoding.unicode_escape` | 显 | 显 | 收 | 显 | 显 | 编码转义／编码字符集（进阶）／编码混淆 |
| `encoding.morse` | 显 | 隐 | 隐 | 收 | 显 | 实验与趣味（隐）／实验工具（隐）／编码混淆（趣味） |
| `encoding.rot13` | 显 | 隐 | 隐 | 收 | 显 | 实验与趣味（隐）／实验工具（隐）／编码混淆（入门） |
| `hash.md5` | 显 | 显 | 显 | 显 | 显 | 哈希校验／文件完整性／哈希密码（弱算法标注） |
| `hash.sha1` | 显 | 收 | 显 | 显 | 显 | 哈希校验（进阶）／文件完整性／哈希密码（遗留标注） |
| `hash.sha256` | 显 | 显 | 显 | 显 | 显 | 哈希校验／文件完整性／哈希密码 |
| `hash.sha512` | 显 | 收 | 显 | 显 | 显 | 哈希校验（进阶）／文件完整性／哈希密码 |
| `hash.hmac` | 显 | 收 | 显 | 显 | 显 | 哈希校验（进阶）／认证密钥／哈希密码 |
| `hash.crc32` | 显 | 收 | 收 | 收 | 显 | 哈希校验（进阶）／文件完整性（进阶）／哈希密码（校验和） |
| `hash.file` | 显 | 收 | 显 | 显 | 显 | 哈希校验（进阶）／文件完整性／文件比对 |
| `hash.compare` | 显 | 收 | 显 | 显 | 显 | 哈希校验（进阶）／文件完整性／文件比对 |
| `hash.uuid4` | 显 | 显 | 显 | 显 | 显 | 标识与随机／标识与命名／随机与标识 |
| `numeric.base` | 显 | 收 | 显 | 显 | 显 | 数值与单位（进阶）／容量与数值／字节数值 |
| `numeric.bitwise` | 显 | 收 | 显 | 显 | 显 | 数值与单位（进阶）／容量与数值／字节数值 |
| `numeric.ieee754` | 显 | 收 | 收 | 收 | 显 | 数值与单位（进阶）／容量与数值（进阶）／字节数值（进阶） |
| `numeric.bytes` | 显 | 显 | 显 | 收 | 显 | 数值与单位／容量与数值／字节数值（进阶） |
| `text.stats` | 显 | 显 | 显 | 收 | 显 | 文本处理／日志与文本／文本与正则（进阶） |
| `text.frequency` | 显 | 显 | 显 | 显 | 显 | 文本处理／日志与文本／文本与正则 |
| `text.dedup` | 显 | 显 | 显 | 显 | 显 | 文本处理／日志与文本／文本与正则 |
| `text.sort` | 显 | 显 | 显 | 显 | 显 | 文本处理／日志与文本／文本与正则 |
| `text.case` | 显 | 显 | 收 | 收 | 显 | 文本处理／日志与文本（进阶）／文本与正则（进阶） |
| `text.diff` | 显 | 显 | 显 | 显 | 显 | 文本处理／日志与文本／文本与正则 |
| `text.regex` | 显 | 显 | 显 | 显 | 显 | 文本处理／日志与文本／文本与正则 |
| `format.json` | 显 | 显 | 显 | 显 | 显 | 数据格式／数据格式转换／格式与载荷 |
| `format.xml` | 显 | 收 | 收 | 收 | 显 | 数据格式（进阶）／数据格式（进阶）／格式与载荷（进阶） |
| `format.csv_json` | 显 | 显 | 显 | 收 | 显 | 数据格式／数据格式转换／格式与载荷（进阶） |
| `time.timestamp` | 显 | 显 | 显 | 显 | 显 | 时间与日期／时间与调度／时间线与取证 |
| `time.date_diff` | 显 | 收 | 显 | 显 | 显 | 时间与日期（进阶）／时间与调度／时间线与取证 |
| `time.timezone` | 显 | 收 | 显 | 收 | 显 | 时间与日期（进阶）／时间与调度／时间线与取证（进阶） |
| `time.cron` | 显 | 收 | 显 | 收 | 显 | 时间与日期（进阶）／时间与调度／时间线与取证（进阶） |
| `network.cidr` | 显 | 收 | 显 | 显 | 显 | 网络与调试（进阶）／网络与运维／网络侦察 |
| `network.url` | 显 | 显 | 显 | 显 | 显 | 网络与调试／网络与运维／网络侦察 |
| `network.tcp` | 显 | 收 | 显 | 显 | 显 | 网络与调试（进阶）／网络与运维／网络侦察 |
| `network.dns` | 显 | 收 | 显 | 显 | 显 | 网络与调试（进阶）／网络与运维／网络侦察 |
| `network.http` | 显 | 显 | 显 | 显 | 显 | 网络与调试／网络与运维／网络侦察 |
| `interpreter.expression` | 显 | 收 | 收 | 收 | 显 | 实验与解释器（进阶）／实验工具（进阶）／解释器与 VM 实验（进阶） |
| `interpreter.brainfuck` | 显 | 隐 | 隐 | 收 | 显 | 实验与趣味（隐）／实验工具（隐）／解释器与 VM 实验（趣味） |
| `interpreter.lisp` | 显 | 隐 | 隐 | 收 | 显 | 实验与趣味（隐）／实验工具（隐）／解释器与 VM 实验（教学） |
| `interpreter.stack_vm` | 显 | 隐 | 收 | 收 | 显 | 实验与趣味（隐）／实验工具（进阶）／解释器与 VM 实验（VM 试点） |
| `misc.color` | 显 | 显 | 隐 | 隐 | 显 | 界面与样式／—（不归类，隐）／界面与样式（隐） |
| `misc.endian` | 显 | 收 | 显 | 显 | 显 | 数值与单位（进阶）／容量与数值／字节与数值 |
| `misc.codepage` | 显 | 收 | 显 | 显 | 显 | 编码转义（进阶）／编码字符集／字符集与乱码 |
| `misc.randstr` | 显 | 显 | 显 | 显 | 显 | 标识与随机／认证与密钥（随机串）／随机与标识 |
| `misc.naming` | 显 | 显 | 显 | 收 | 显 | 界面与样式／标识与命名／界面与样式（进阶） |
| `misc.uuid` | 显 | 显 | 显 | 显 | 显 | 标识与随机／标识与命名／随机与标识 |

---

## 4. 逐工具评估小节（53 个，按注册表顺序；行号除标注【返工后】外均对应基线 `9d753a6`，详见 §1.5）

> 每个工具给出价值论证、结论与理由/修改建议；与 §3A 表格互补，表格已覆盖的维度此处精简。

### 4.1 编码转换组 `encoding`（11）

#### `encoding.base64` Base64 编解码 —— 常用-保留
- **价值**：前后端联调、邮件/MIME、Data URI、日志与配置中最高频的编码之一；离线无隐私顾虑，严格校验填充与末尾未使用位（`base64_codec.py:10-14`），比手工 `python -c` 可靠。
- **替代**：`certutil`/`base64`/`openssl` 均可，但参数与输出格式不统一；在线站有数据外泄风险。
- **风险/性能**：低，标准库 C 实现。**建议**：general/frontend/security/student 全显；可在示例输入中放一段中文，体现 UTF-8 往返。

#### `encoding.base64url` Base64URL（无填充）—— 常用-保留
- **价值**：JWT、URL 安全参数、Web 令牌的事实标准；与 `base64` 的差异（`+//`→`-_`、去填充、解码兼容标准字母表与容错填充，`_base64url.py:14-45`）是真实易错点，本工具处理得比多数在线工具严谨（非规范尾位拒绝）。
- **替代**：系统命令无统一入口；在线站隐私风险。
- **风险/性能**：低；它是 `encoding.jwt` 的底层依赖（`jwt_decode.py:7`），改动需联动测试。**建议**：与 `base64` 在前端同组相邻排列，文案注明「JWT/URL 用这个」。

#### `encoding.jwt` JWT 解码（不验签）—— 建议修改
- **价值**：安全/后端/面试高频；离线解码 header/payload、解析 `iat/exp/nbf` 并给 UTC+本地时间、按本机时间判 `expired`，签名段原文保留且不提供密钥参数（`jwt_decode.py:96-106,109-121`），安全边界清晰。
- **替代**：jwt.io 等在线站（令牌常含身份信息，不宜上传）；`python -c` 需手工拆段。
- **风险**：审计 functional-M1（`jwt_decode.py:49-58`）：payload 含 `1e400` 这类指数溢出为 `inf` 的浮点时，`json.loads` 不触发 `parse_constant`，结果含 `inf` 被协议层 `allow_nan=False` 拦截为 **HTTP 500 `invalid_result`**，应在解码层用 `parse_float` 有限性回调归为 `invalid_jwt_json`（审计给出了现成修法与测试向量）。另 N1（工具 1 MiB 阈值在 HTTP 层被 413 先拦截）、N7（签名段不校验 base64url）为文案/分层说明项。
- **建议**：先修 M1（小改动）；security 视角放「编码与混淆/令牌分析」，ops 视角可放「认证与密钥」。

#### `encoding.base32` Base32 编解码 —— 进阶-保留
- **价值**：TOTP 二次验证密钥（RFC 4648）、部分打包/标识场景；严格往返校验（`base32_codec.py:10-15`）。
- **替代**：`openssl base32`（部分版本）、`python base64.b32encode`、在线站；日常频率低。
- **风险/性能**：低。**建议**：general/student 显示；frontend/ops 收进进阶；security 视角保持显示（TOTP/2FA 分析），并可在描述中补「TOTP 密钥常用」。

#### `encoding.hex` 十六进制编解码 —— 常用-保留
- **价值**：抓包、字节、哈希、协议与逆向调试的通用语；中文 UTF-8 往返（`hex_codec.py:6-11`）。
- **替代**：`certutil -encodehex`、`xxd`/`od`、IDE 十六进制视图。
- **风险/性能**：低；**体验短板**：解码用 `unhexlify`，不接受常见的空格/换行/`0x` 前缀粘贴（`hex_codec.py:10-11`），建议低风险放宽为「去除空白与可选 `0x` 前缀后解码」（见 §6-6，属体验增强，需补测试且不改变合法输入结果）。
- **建议**：security/ops/student 均显示。

#### `encoding.url` URL 编解码 —— 常用-保留
- **价值**：爬虫、Web 调试、query 拼接高频；`quote(safe="")` 全编码（`url_codec.py:8`），解码严格拒绝残缺 `%`（`:12-13`），错误码 `invalid_url`。
- **替代**：`python urllib.parse`、`curl --data-urlencode`、在线站。
- **风险**：与 `network.url` 共用 `invalid_url` 文案，后者不做百分号校验（functional-M2），需在文案/文档层面区分两工具职责（见 `network.url` 小节与 §6-3）。
- **建议**：frontend/security 高优先显示。

#### `encoding.html` HTML 实体 —— 常用-保留
- **价值**：前端/爬虫/CTF 常用；基于 `html.entities.html5` 覆盖全部命名实体，支持十进制/十六进制数字实体并校验码点与代理区（`html_entities.py:8-27`），严格一层解码。
- **替代**：`python html.unescape`、在线实体转换。
- **风险/性能**：低；裸 `&` 与无分号实体按契约报错，用户可能误以为是 bug，可在错误消息中提示「实体需以分号结尾」（可选打磨，不改错误码）。
- **建议**：frontend 显示；security 显示。

#### `encoding.charset` 字符集转换与乱码修复 —— 常用-保留
- **价值**：中文环境真实痛点（GBK 老系统、乱码页面、hex 字节转码）；`repair` 模式先按误用字符集还原字节、再按原始字符集解读，且不猜测编码、遇到 U+FFFD 明确报不可逆（`charset.py:32-36`、`ARCH.md:159`），在离线工具中少见。
- **替代**：Linux `iconv`（Windows 无统一 CLI）、在线乱码修复站（内容出本机，隐私差）。
- **风险**：与 `misc.codepage` 是全仓重复度最高的工具对（§5.2）；默认 `gbk→utf-8`（`charset.py:55-59`）与 codepage 默认 `utf-8→utf-8`（`codepage.py:59-64`）不一致，用户易混淆。
- **建议**：保留为「简版/默认中文场景」入口；security 视角放「字符集与乱码」；与 codepage 在视角组内并列并加差异说明（§6-7），不删 ID。

#### `encoding.unicode_escape` Unicode 转义 —— 常用-保留
- **价值**：分析 JS/JSON 中的 `\uXXXX`、逆向与日志 payload；编码支持 UTF-16 代理对（`style=u`）与 UTF-8 字节（`style=x`），解码可混排并识别 `\\`（`unicode_escape.py:7-32`）。
- **替代**：在线转换、`python -c`、IDE 插件。
- **风险/性能**：低。**建议**：frontend/security 显示；可在示例中给一段 emoji 演示代理对。

#### `encoding.morse` 摩斯电码 —— 进阶-保留
- **价值**：科普/趣味/CTF 趣味题；支持字母数字与常用标点、单词用 `/`（`morse.py:5-16,20-28`）。
- **替代**：大量在线翻译站与 App。
- **风险**：仅 ASCII，汉字直接 `unsupported_morse_text`（`morse.py:21-22`）；无专业报务符号。**建议**：general/student 显示；frontend/ops 视角隐藏、security 收入「编码混淆（趣味）」折叠组；不做 Rust 优先对象。

#### `encoding.rot13` ROT13 —— 进阶-保留
- **价值**：最经典的教学/面试/趣味编码，实现仅 5 行（`rot13.py:1-10`，底层 `codecs`）。
- **替代**：`tr`、在线站、`python codecs`。
- **风险**：无任何安全强度，UI 不应暗示其为加密。**建议**：与 morse 同组折叠；可作为「编码与混淆」教学组的第一个示例。

### 4.2 哈希与校验组 `hash`（9）

#### `hash.md5` MD5 摘要 —— 常用-保留
- **价值**：遗留系统、安装包/固件校验、面试与教学仍高频；文本一键、空串合法（`_shared.py:41-45`）。
- **替代**：`certutil -hashfile`、`md5sum`、`Get-FileHash`、`openssl`。
- **风险**：碰撞已实际化，**不能用于对抗性安全/签名**；建议在名称旁或结果区加「仅用于兼容与非对抗校验」提示（纯文案，可选）。**建议**：security 视角放「哈希与密码学」并标弱算法。

#### `hash.sha1` SHA-1 摘要 —— 常用-保留
- **价值**：Git 提交、旧证书/签名、遗留校验仍常见。
- **替代**：`sha1sum`、`certutil`、`openssl`。
- **风险**：同 md5，SHAttered 后不用于新安全设计。**建议**：与 md5 同组，security 视图保留显示（取证/遗留分析需要）。

#### `hash.sha256` SHA-256 摘要 —— 常用-保留
- **价值**：完整性校验事实标准；文本摘要、文件哈希默认算法（`file_hash.py:38`）、双文件比对默认算法（`file_compare.py:126`）三处一致。
- **替代**：`sha256sum`、`Get-FileHash`、`certutil`、`openssl`。
- **风险/性能**：低（hashlib C）。**建议**：所有视角显示，是哈希组的「锚点工具」。

#### `hash.sha512` SHA-512 摘要 —— 常用-保留
- **价值**：高安全签名、部分固件/校验场景要求；与 sha256 同工厂、零维护成本（`sha512.py` 2 行）。
- **替代**：`sha512sum`、`openssl dgst -sha512`。
- **风险**：低；普通用户频率低于 sha256，pro 视角可折叠但 general 显示。

#### `hash.hmac` HMAC 消息认证码 —— 常用-保留
- **价值**：API 签名、Webhook 校验、安全课程核心；支持四种算法、密钥不回显、UI 用 password 输入框（`hmac_tool.py:7-12`、`views.py:38-39`），提交后清空密钥（HANDOFF:82）。
- **替代**：`openssl dgst -hmac`、各语言 hmac 库、在线 HMAC 工具（密钥上传风险高，离线优势明显）。
- **风险**：密钥按 UTF-8 文本编码（`_shared.py:18-22`），不支持原始字节/hex 密钥；未来 crypto 组若提供密钥派生/签名应明确分工。**建议**：security 核心显示，ops 放「认证与密钥」。

#### `hash.crc32` CRC32 校验和 —— 进阶-保留
- **价值**：压缩包、网络协议、固件与存储校验中常见；固定 8 位小写十六进制、保留前导零（`_shared.py:26-30`）；文件哈希也可选 crc32（`file_hash.py:38`）。
- **替代**：`python zlib.crc32`（系统 CLI 无统一入口，`certutil` 不支持 CRC32）。
- **风险**：CRC32 是错误检测码而非密码学哈希，不能防篡改/伪造，需文案区分。**建议**：ops/security 显示，frontend 折叠。

#### `hash.file` 文件哈希 —— 常用-保留
- **价值**：大文件完整性校验；256 KiB 分块流式读取、内存占用恒定（`file_hash.py:9,17-19`），中文+空格路径经测试覆盖（HANDOFF:30），四类摘要 + crc32，缺失/非普通文件/权限/读取错误分码并标明 `path` 字段（`:20-27`）。
- **替代**：`Get-FileHash`（Windows）、`sha256sum`（类 Unix）、`certutil`。
- **风险**：路径相对进程 CWD（ARCH:185），网页服务模式下用户需手输服务器本机路径（这是本地单机工具的预期行为，但应在参数标签/帮助中说明「路径指运行工具箱的本机路径」，可选文案优化）。

#### `hash.compare` 两个文件比对 —— 常用-保留
- **价值**：一次性给出 identical、双哈希、双尺寸、首差异字节偏移（返回结构 `file_compare.py:98-109`；首差异扫描 `:86-95`、identical 判定 `:97`），把 `cmp`+`sha256sum`+人工定位合并为结构化结果，适合取证与部署校验。
- **替代**：`fc /b`、`cmp -l`、`diff`、双 `Get-FileHash`。
- **风险**：发现差异后循环**不 break、继续读到 EOF** 以产出完整双哈希（`file_compare.py:67-97`，注释在 `:94`），超大文件在「只需是否相同」场景有额外 I/O；可在后续版本增加「首差异即停」选项（新增可选参数，不改现有 I/O 语义，列入可选打磨）。

#### `hash.uuid4` 生成 UUID v4 —— 常用-保留
- **价值**：无参一键生成（`uuid4.py:6-10`），底层 `uuid.uuid4` 使用 OS 随机源；开发/测试/数据标识高频。
- **替代**：`uuidgen`、PowerShell `[guid]::NewGuid()`、在线生成器。
- **风险**：极低；与 `misc.uuid` 是「生成 vs 解析」互补而非重复（§5.2）。

### 4.3 数值与位运算组 `numeric`（4）

#### `numeric.base` 整数进制转换 —— 常用-保留
- **价值**：数制/网络/逆向/面试高频；支持 2/8/10/16/36、正负号；输入字符串可被 `int()` 按匹配进制接受 `0b/0o/0x` 前缀（如 `0x10` 配 16 进制；工具不主动剥离/校验前缀，输出为不带前缀纯数字）；超大整数用分块递归绕开 CPython 整数位数限制且不修改进程级设置（`_integers.py:9-15,32-50`，ARCH:189）。
- **替代**：`python -c`、`calc.exe` 程序员模式（无 36 进制、大整数弱）、在线转换器。
- **风险**：注册表直调无输入长度上限（Web 有 1 MiB 兜底）；二/八/十六进制直接 `int(digits, base)`（`_integers.py:10`）依赖 CPython 对 2 的幂进制不启用位数限制的实现细节，需在 Linux 3.10/3.12 与 Windows 双平台回归（HANDOFF:88 已列 Linux 复核）。**性能**：超大 base36 数字的分块大整数除法是潜在热点，待基准（§5.3）。

#### `numeric.bitwise` 按位运算与移位 —— 常用-保留
- **价值**：掩码、标志位、协议字段、逆向与面试；六种运算、五进制输入输出、有符号无限扩展语义（`~0=-1`、`-9>>2=-3`，`bitwise.py:11-25`，ARCH:192），左移量上限 100 万位防止输出膨胀（`:8,23-24`）。
- **替代**：`python -c`、计算器程序员模式。
- **风险**：低；`right` 对 `not` 可选但对其他运算必填，错误由绑定层/工具层分别处理（`:14-15`），UI 可在选 `not` 时弱化右操作数（前端体验小项，可选）。

#### `numeric.ieee754` IEEE 754 浮点位模式 —— 进阶-保留
- **价值**：计组/协议/浮点教学的独特工具：single/double 编码解码、符号/指数/尾数分段、原始位串与 `0x`、精确十进制值、保留负零与 NaN 载荷，single 中点舍入有专门处理（`ieee754.py:12-20,54-78`）。
- **替代**：在线 IEEE754 转换器、`python struct`（需自己拼）。
- **风险**：仅 32/64 位，无 fp16/bf16（网络/AI 场景常见，后续可评估扩展但非本阶段）；编码只接受十进制 float 字符串（`:23-35`）。**建议**：student 全显，security/ops/frontend 折叠；Rust 重写优先级低（struct C 实现）。

#### `numeric.bytes` 容量单位换算 —— 常用-保留
- **价值**：带宽/存储/内存/下载速率换算高频且易混（KiB vs KB、bit vs B）；16 单位全整数因子表（`:8-25`）+ Decimal 400 精度（`:70`）+ 28 位有效数字（`:32`）+ 固定小数写法（`:35-54`），避免浮点与科学计数法。
- **替代**：在线换算站、`numfmt`（单位集合与二进制/十进制混用支持有限）。
- **风险**：审计功能-N2 指出输入比「ASCII 十进制」宽容（基线正则用 Unicode `\d` 匹配非 ASCII 数字、`strip()`、接受 `1.`，基线 `bytes_units.py:28,56`）；**返工工作区已把正则收紧为 ASCII `[0-9]`（返工后 `:30`，`_MAX_INPUT=128` 在 `:31`，run 检查在 `:59`），待合并复核**。

### 4.4 文本分析组 `text`（7）

#### `text.stats` 文本统计 —— 常用-保留
- **价值**：中英混排文档/代码/翻译的字数统计；总字符/词/行 + 中文/英文/数字/标点/空白/非空白九项分列（`stats.py:5-33`），`wc` 对中文按字统计弱，本工具补齐。
- **替代**：`wc -m/-w/-l`、Word/在线字数统计。
- **风险**：`characters` 是 Unicode 码点数而非 UTF-8 字节数（`stats.py:23`），UI 应注明，避免与 `encoding` 字节数混淆。**性能**：单遍 O(n)，低。

#### `text.frequency` 词频统计 —— 常用-保留
- **价值**：日志/语料/安全文本分析（如高频 IP、关键词）与 NLP 入门；复用中英分词（汉字按字、英文按词，`_shared.py:12-21`），英文大小写可选合并，同频按首次出现序稳定输出（`frequency.py:7-9`）。
- **替代**：`sort|uniq -c`（中文按行）、`collections.Counter`、在线词频站。
- **风险/性能**：低中；无自身输入上限（Web 1 MiB 兜底），大文本待基准。**建议**：security 视角放「文本与正则分析」。

#### `text.dedup` 文本去重 —— 常用-保留
- **价值**：名单/IP/日志/URL 列表去重高频；行/字符两模式，**保留首次出现顺序**（`dedup.py:5-10`），比 `sort -u` 保序且不打乱原顺序，CRLF 与末尾换行保真（`_shared.py:24-30`）。
- **替代**：`sort -u`、`uniq`（仅相邻重复）、Excel。
- **风险/性能**：低（dict O(n)）。可与 `text.sort` 在 UI 上做「排序/去重」联动入口（纯前端跳转/填参，可选增强）。

#### `text.sort` 文本排序 —— 常用-保留
- **价值**：行/字符/长度三模式、升降序、稳定排序（`sort.py:5-12`）；长度排序对日志/URL 列表实用，换行保真。
- **替代**：`sort`、Excel、IDE。
- **风险**：低；长度模式按字符数（码点）而非字节，需与 stats 口径一致（当前实现即码点，`sort.py:9-11`）。

#### `text.case` 大小写转换 —— 常用-保留
- **价值**：五模式（大写/小写/首字母/句首/交换）一键（`case_convert.py:5-15`），前端与文档处理高频。
- **替代**：`tr`、`python str`、IDE 快捷键。
- **风险**：极低；`title` 基于 Python 标准词法，对中文无大小写概念（原样保留），可在帮助中说明。

#### `text.diff` 文本逐行对比 —— 常用-保留（建议同步健壮性加固）
- **价值**：配置/代码/文本对比的离线网页化工具；输出结构化 added/deleted/unchanged 记录与统计，忽略行结束符差异、保留行内空白（`diff.py:4-70`），无需终端与外部 diff。
- **替代**：`diff -u`、`fc`、VS Code 比较、在线 diff（隐私）。
- **风险**：① 无注册表级输入上限（Web 1 MiB body 兜底，`server.py:13`）；② 公共行定位用 `before.index(line, old_start)` 线性查找（`diff.py:61-62`），重复行很多时为 O(k·n)；③ LCS 主体为滚动 DP O(n·m)（`diff.py:4-14`）+ Hirschberg 分治（`:17-46`），千万级行/高相似大文件有明显内存与耗时风险（**静态推断，待基准**）。
- **建议**：结论保留为常用；§6-8 给出低风险加固（直调路径行数/字符上限 + 结构化错误码、重复行索引优化或直接复用 difflib 思路对比基准）；Rust 头号候选（§5.3），但先基准后重写。

#### `text.regex` 正则测试器 —— 常用-保留
- **价值**：开发/安全高频且是本项目工程化最好的工具之一：子进程隔离 + 1 秒超时 + 输出上限（`regex.py:11-29`），返回匹配/零宽匹配、码点起止位置、捕获组与命名组、替换预览（`_regex_worker.py:13-56`）。
- **替代**：regex101（联网/隐私）、IDE、`python -c re`。
- **风险**：语义为 Python `re`（`_regex_worker.py:3`），用户若按 PCRE/JS 习惯写反向引用或零宽断言需注意差异（可在帮助中注明，可选）。**性能**：底层 C + 超时杀进程，**不建议 Rust 重写**（§5.3）。

### 4.5 数据格式组 `format`（3，group key 为单数 `format`）

#### `format.json` JSON 格式化/压缩/校验 —— 常用-保留
- **价值**：高频通用；手写 tokenizer 保留键顺序、重复键与**原始数字词法**（大整数/浮点不丢精度，`json_tool.py:9-21,63-85`），错误带行列与片段（`formats/_shared.py:23-24`），配合前端 `jsonloss.js` 做无损展示（HANDOFF:24）。
- **替代**：`jq`、`python -m json.tool`、VS Code、在线站。
- **风险**：字符级 Python 分词/渲染循环（`json_tool.py:24-58`），输出侧 32 MiB 上限（`_shared.py:16-20`）；无 jq 查询、无排序键/转义选项。**性能**：大 JSON 为候选热点，待基准（§5.3 候补 P3）。

#### `format.xml` XML 格式化 —— 进阶-保留
- **价值**：老系统配置、SOAP/报文、Android 资源等场景仍存在；保留声明/注释/命名空间/混合文本/CDATA，**拒绝 DOCTYPE 以规避实体展开攻击**（`xml_tool.py:11-13,58-75`），安全取向明确。
- **替代**：`xmllint --format`、`python xml.dom.minidom`、IDE、在线站。
- **风险**：渲染递归遍历 DOM，超深嵌套触发 `RecursionError` 后转为 `xml_too_deep`（`xml_tool.py:73-74`），错误码与「深度」文案需在 UI 解释；无缩进宽度、无 XML→JSON。**建议**：frontend/ops/security 显示（安全视角可讲 XXE 防护），general 折叠进进阶。

#### `format.csv_json` CSV↔JSON —— 常用-保留
- **价值**：数据处理/运维/前端联调高频；带表头双向转换，容忍 UTF-8 BOM，正确处理引号内逗号/换行/双引号，JSON→CSV 保留前导零（字符串单元格）、CRLF、重复/空列名与列宽校验（`csv_json.py:9-71`）。
- **替代**：`csvkit`、`python csv/json`、Excel（常改类型/丢前导零/编码问题）。
- **风险**：仅逗号分隔（无 TSV/分号探测）、仅 UTF-8 输入；JSON→CSV 只接受扁平对象数组，嵌套单元格明确拒绝（`csv_json.py:39-46,59-60`）。**建议**：后续可评估分隔符与编码参数（新增可选参数，不破坏默认 I/O），本阶段不做。

### 4.6 时间工具组 `time`（4）

#### `time.timestamp` 时间戳 ↔ 日期 —— 常用-保留
- **价值**：日志/取证/开发高频；秒/毫秒、UTC/本地/固定偏移/IANA 时区、负时间戳与大整数毫秒运算（`timestamp.py:11-23`、`_shared.py:43-61`），时区转换复用 `zoneinfo`。
- **替代**：`date +%s`/`date -d @`、在线时间戳站、PowerShell。
- **风险**：`to_datetime` 仅接受 1–18 位整数（`timestamp.py:18`），不支持微秒/纳秒时间戳；日期字符串正则 `_DATE_TIME` 支持 `T` 或空格分隔、1–3 位小数秒与 `Z`/偏移（`_shared.py:9-13`，解析在 `:43-61`），即空格分隔可用；不支持日历外格式（如 `2024/01/01`），可在帮助中给格式示例（可选）。

#### `time.date_diff` 日期时间差 —— 建议修改
- **价值**：工期/取证/日志区间计算；UTC 瞬时差、带符号秒/毫秒、绝对值与带符号两套分解、ISO 回显与 DST 处理（`date_diff.py:23-60`）。
- **替代**：`python datetime`、在线日期差、Excel DATEDIF。
- **风险**：审计 functional-M3 与 consistency-M3 同一问题：基线 `total_seconds` 直接取 `timedelta.seconds`（**向下取整的秒分量**，丢失微秒且在负差时语义特殊，基线 `date_diff.py:34-37,52-55`），与 ARCH:231「精确总秒数」承诺不符；现有测试只覆盖整秒。**返工工作区已按「补精确总量字段」方向修复**：`total_microseconds` 整数运算，整秒返回 int、非整秒 `round(...,6)` float，并新增 `total_milliseconds`（返工后 `date_diff.py:34-46,63,66`），待合并复核与 ARCH 措辞同步；若最终选择「改文档措辞」方案，则需回退该实现并订正 ARCH:231（consistency-M3 给了两个可选方向）。

#### `time.timezone` 时区换算 —— 进阶-保留
- **价值**：跨时区协作、日志/调度换算；支持 UTC/本地/固定偏移/IANA 互转，保留毫秒，处理 DST 跳过与重复时刻（`timezone.py:5-12`；`_shared.py:16-40`：`parse_zone` :16-31、`wall_instants` :34-40）。
- **替代**：在线时差表、`date` TZ、`python zoneinfo`。
- **风险**：精简版 Windows/Linux 可能缺 tzdata，工具结构化报 `invalid_timezone` 且不联网下载（HANDOFF:80），需在部署说明中提及；与 `timestamp` 的时区参数能力有重叠，UI 可互链。**建议**：ops/security 显示，frontend 折叠。

#### `time.cron` Cron 表达式预览 —— 常用-保留
- **价值**：运维/定时任务高频且比在线站更贴合本地：五段表达式解析、`*`/区间/列表/步长、日与星期「或」语义（Vixie 兼容；`either_day` 判定 `cron.py:63`，OR/AND 分支 `:46-50`）、DST 重复时刻经 `wall_instants` 展开（`:68-73`）、指定起点与时区、返回未来 5 次（`:53-78`），不执行任何任务。
- **替代**：crontab.guru（在线）、cron 手册、`croniter`（第三方）。
- **风险**：仅五段（无秒/年）；最坏情况扫描 400 年周期 146,097 天（`cron.py:11,39-40`）但有界且日期运算为 C；无「下次执行」之外的批量预览。**建议**：ops 视角核心工具。

### 4.7 网络工具组 `network`（5）

#### `network.cidr` IP/CIDR 计算 —— 常用-保留
- **价值**：网络工程/安全/运维高频；IPv4/IPv6 双栈，输出网络地址、前缀、掩码、广播（IPv4）、可用主机数、首尾可用地址，IPv6 无广播且 /127 特殊处理（`cidr.py:6-41`），基于标准库 `ipaddress` 结果可信。
- **替代**：在线 CIDR 计算器、`ipcalc`、`python ipaddress`。
- **风险**：低；输入限 100 字符（`cidr.py:22`）。**建议**：security「网络侦察」与 ops「网络与运维」均显示，是网工课程的招牌工具。

#### `network.url` URL 解析 —— 建议修改
- **价值**：组件化输出协议/主机/端口/路径/查询/片段，重复 query 参数保留为数组，路径与 query 中文百分号解码，密码只回 `password_present` 布尔（`url_parse.py:11-47`）。
- **替代**：浏览器地址栏、`urllib.parse.urlsplit`、在线解析器。
- **风险**：审计 functional-M2：基线不校验百分号转义，`%E4` 这类残缺序列经 `unquote(errors='replace')` 静默变成 U+FFFD（基线 `url_parse.py:28-31,41`），而共用错误文案 `invalid_url` 声称「检查百分号编码」（`locales/zh-CN.json:183`），行为与契约不一致；另外 `username` 明文返回（基线 `:36`，返工后 `:68`），而密码脱敏，若 URL 中含用户名隐私需在帮助中说明。**返工工作区已修复 M2**：新增 `_validate_percent_encoding`（返工后 `url_parse.py:12-34`，校验 `%` 后两位 hex 且 `unquote_to_bytes(...).decode('utf-8')` 严格 UTF-8），run 中对 netloc/path/query/fragment 调用（`:56-58`），待合并复核；建议补 `%E4`/`%zz` 测试向量（审计 N4 另指出 `tests/test_url_parse.py:86` 曾有恒真断言，该测试文件在 WIP 中 +38 行，疑似一并修复，需复核）。

#### `network.tcp` TCP 端口探测 —— 常用-保留
- **价值**：本机/内网端口自查与安全实验；单端口、毫秒延迟、open/refused/timeout/unreachable/dns_not_found 结构化状态（`tcp.py:8-43`、`_shared.py:19-22`），超时 1–30 秒可配且有上下限。
- **替代**：`Test-NetConnection`（Windows）、`nc -vz`/`telnet`（类 Unix）。
- **风险**：仅单端口、无 banner 抓取、无段扫描（定位克制，避免被当成扫描器）；`create_connection` 超时只覆盖连接建立阶段（`tcp.py:14`）。**建议**：security/ops 显示，frontend 折叠。

#### `network.dns` DNS 解析 —— 常用-保留
- **价值**：返回去重排序后的 A/AAAA 列表与耗时，失败给 `dns_not_found` 结构化错误（`dns.py:7-16`），适合网页化排障。
- **替代**：`nslookup`/`dig`/`Resolve-DnsName`、在线 DNS 查询。
- **风险**：**无 timeout 参数**（`dns.py:10` 直接调用 `socket.getaddrinfo`，等待时长由系统解析器决定，极端情况下调用方可能长时间阻塞；Web 服务线程模型下影响有限但值得记录）；不支持指定 DNS 服务器/DoH/记录类型（MX/TXT 等）。**建议**：后续低风险增强为「超时说明 + 可选超时（线程兜底）」，本阶段先在帮助注明依赖本机解析器（§6-9）。

#### `network.http` HTTP 请求探测 —— 常用-保留
- **价值**：只发 GET、不读响应体即可拿状态码、reason、响应头与耗时，非 2xx（4xx/5xx）也作为成功探测返回（`http.py:39-60`），适合健康检查与头信息查看；显式 `ProxyHandler({})` 禁用系统代理（`:45,47`），对内网直连友好。
- **替代**：`curl -I`、`Invoke-WebRequest`、浏览器 DevTools。
- **风险**：① 未自定义重定向处理器，沿用 urllib 默认策略会跟随 3xx（`http.py:42-47`），最终 URL 以 `geturl()` 返回；② 不支持自定义方法/请求头/请求体，不是完整 API 调试器；③ 禁代理意味着仅代理网络不可用。**建议**：帮助中写明上述三点；security 视角可用于轻量侦察。

### 4.8 内置解释器组 `interpreter`（4）

#### `interpreter.expression` 表达式求值器 —— 建议修改
- **价值**：白名单递归下降（不调用 `eval`，`expression.py:73-110`），支持四则/幂/取模/比较/逻辑/三元、变量赋值、10 个函数与 `pi/e`，返回变量表与步数（`:243-260`）；安全的离线「可编程计算器」，也是编译原理教学样本。
- **替代**：系统计算器（无变量/函数）、`python -c`（`eval` 注入风险且需终端）。
- **风险**：① 审计 consistency-M1：基线 `round(1.5,1.5)` 走 `_round` 的 arity/类型分支抛出 `expression_function` 但**未传 `field`**，而文案含 `{field}`（`locales/zh-CN.json:51`），用户看到字面量 `None`（基线 `expression.py:49-51`，对照正确调用 `:214` 传了函数名）；**返工工作区已在 `expression.py:51` 补传 `"round"`，待合并复核与补测试**（审计指出该分支零测试覆盖）；② 递归下降无嵌套深度上限（对比 `lisp.py:11,113-114` 有 256 深度），超深括号可能抛 `RecursionError`，被注册表兜底为 `internal_error` 而非结构化 `expression_*`——此项 WIP 未见处理，仍建议做；③ `/` 始终返回浮点（`4/2=2.0`，`:228-231`），教学时需说明。
- **建议**：M1 复核返工即可；增加解析深度保护与结构化错误；UI 给示例（`sqrt(16)+2^3`、`x=5; x*2`）。

#### `interpreter.brainfuck` Brainfuck 解释器 —— 进阶-保留
- **价值**：8 指令极简图灵完备语言，适合编程语言科普/CTF 趣味；括号预编译配对、单元 0–255 循环、磁带按需扩展、返回输出/步数/指针/输入消费（`brainfuck.py:28-81`），工程完成度高。
- **替代**：大量在线 BF 解释器。
- **风险**：① 输出按 latin-1 解码（`brainfuck.py:76`），程序输出 UTF-8 中文会乱码，且无输出编码选项（BF 本身面向字节，可在帮助说明「输出按单字节字符显示」）；② 步数检查为自增后 `if steps > step_limit`（`:42-44`），与 stack_vm 循环顶 `if steps >= step_limit`（`stack_vm.py:87-88`）写法不一致；逐行推演两者实际执行指令数都恰为上限值（超限判断发生在第 limit+1 条指令执行前，且报错消息渲染的是配置上限而非计数器），**不构成多执行一步的越界**，仅属计数时机/风格一致性瑕疵；③ 不回传磁带内容、无单步调试。**建议**：进阶折叠；提供 Hello World 一键示例（纯前端内嵌，见 §6-5）；不作为 Rust 优先对象（除非与 stack_vm 合并为同一 VM 运行时试点）。

#### `interpreter.lisp` mini-Lisp 解释器 —— 进阶-保留
- **价值**：前缀表达式、`if/define/lambda`、词法作用域、闭包、递归与尾调用优化（`lisp.py:107-166`），1000 位整数与 256 深度保护（`:11-13`），随仓 `factorial.lisp`、`fib.lisp` 两个真实夹具（`tests/fixtures/`），教学与面试演示价值高。
- **替代**：真实 Scheme/Common Lisp 实现（功能远超，需安装）、在线 Scheme。
- **风险**：教学子集：无字符串字面量、无 `quote`、无 I/O（`lisp.py:42-49` 仅整数与符号）；尾调用优化只覆盖求值器自循环（`:115`），实参递归仍受深度限制。**建议**：进阶折叠；一键载入两个夹具示例；student 视角归入「程序设计与解释器」组并完整显示。

#### `interpreter.stack_vm` 栈式虚拟机 + 汇编器 —— 建议修改（同时是 Rust 性能试点候选）
- **价值**：9 个操作码（push/pop/dup/add/sub/jmp/jz/print/halt，元数表 `stack_vm.py:12-15`；注意没有 mul/div/mod）汇编+执行一体，标签解析、源行号错误定位、i64 溢出检查、指令/栈/输出三重上限，返回指令清单、最终栈、输出、步数（汇编 `:30-78`、执行 `:81-129`）；随仓 `tests/fixtures/print_1_to_5.asm` 共 14 行、用到全部 9 个操作码，覆盖循环与输出，是组成原理/VM/逆向教学的独特工具。
- **替代**：无对应网页工具；真实汇编器+模拟器门槛高。
- **风险/体验**：① **没有一键载入示例**：夹具在 `tests/fixtures/`，而 Web 静态路由只放行固定文件（基线 `server.py:15-19` 仅 app.css/app.js/jsonloss.js 三个资源；返工后 `:15-20` 加入 favicon.svg 共 4 个，仍无 tests/ 路由），用户在页面上无法看到示例语法，空状态学习成本高；② 步数超限时错误文案已带上限数字（`locales/zh-CN.json:44` 的 `interpreter_step_limit` 为「执行超过 {field} 步，已终止。」，默认 100,000、最大 10,000,000，`_shared.py:4-5`、`stack_vm.py:145-146`），但页面没有「如何提高上限/当前步数」的主动提示（成功结果里返回 `steps`，`stack_vm.py:127`）；③ 无单步/断点/寄存器/栈可视化，教学深度受限；④ 每步 dict 取指与栈操作，千万步为纯 Python 热点（**待基准**，§5.3）。
- **建议**：优先做「一键示例」（前端内嵌与夹具同源的汇编文本，避免新增后端路由与 I/O 面；§6-5）；结果区展示步数/栈深度徽章与超限引导；Rust 试点优先级见 §5.3。

### 4.9 杂项工具组 `misc`（6）

#### `misc.color` 颜色格式互转 —— 常用-保留
- **价值**：前端/设计高频；自动识别 `#RGB`/`#RRGGBB`/`rgb(...)`/`hsl(...)` 四种输入形态（`color.py:12-78`：hex 解析 `:12-21`、rgb 三通道 `:24-39`、hsl `:42-58`、auto 前缀分派 `:65-78`），统一输出 HEX/RGB/HSL 三种格式（`:89-94`），支持百分比 RGB 与百分比 HSL 饱和度/亮度。
- **替代**：在线颜色转换、浏览器 DevTools、取色器。
- **风险**：**不支持 `rgba()`/`hsla()` 与 8 位 HEX（`#RRGGBBAA`）等 alpha 通道输入，输出也无 alpha 字段**（正则恰好 3 通道，`color.py:25-29,43-47`）；不支持 CMYK、OKLCH；HSL 输入的饱和度/亮度要求百分号（`:44`），错误信息可给示例。**建议**：frontend「界面与样式」显示；security/ops 隐藏入口（非能力问题，是角色不相关）；若后续做 alpha，需同时改解析正则、输出结构与测试，属功能增强而非 bugfix。

#### `misc.endian` 字节序翻转 —— 进阶-保留
- **价值**：网络字节序、协议字段、逆向与固件分析的高频小工具；整数模式支持 16/32/64 位与有符号，hex 模式支持任意字节串，翻转 + 大小端并排显示（`endian.py:15-60`）。
- **替代**：`python struct`/`int.to_bytes`、Wireshark/十六进制编辑器、在线字节序工具。
- **风险**：hex 模式下 `bits` 参数只做范围校验、不参与计算（`endian.py:47,60` 输出位宽按实际字节），UI 应在 hex 模式隐藏位宽选择器以免误解；整数模式限 20 位十进制数字（`:22-23`）。**建议**：security/ops 显示，frontend 折叠；与 `numeric.bitwise` 在视角分组中相邻。

#### `misc.codepage` 字符集转换与乱码修复 —— 进阶-保留
- **价值**：与 `encoding.charset` 同能力族但字符集更全（多 `gb18030`、显式 `utf-16le/utf-16be`，`codepage.py:5-13`），解码时剥离 BOM（`:10-13`），三模式（convert/convert_hex/repair）与错误定位（`:23-40`）。
- **替代**：`iconv`、在线乱码修复站；**最大替代者是本工具箱内的 `encoding.charset`**（§5.2）。
- **风险**：双份近似实现，后续 bugfix/新增字符集需双改；默认值（`utf-8→utf-8`，`:59-64`）与 charset（`gbk→utf-8`）相反；`misc/__init__.py:1-3` 未导出 `uuid_parse`（`toolbox/tools/__init__.py:32` 直接导入子模块所以功能正常，但包导出风格不一致，可在并行返工中顺手补齐，属可选）。**建议**：不删；与 charset 同组并列，描述中明确「扩展字符集版（gb18030/UTF-16LE/BE、BOM 处理）」，并在 §5.4 视角草案中同组。

#### `misc.randstr` 安全随机字符串 —— 常用-保留
- **价值**：测试数据、临时密码、随机标识；使用 `secrets.choice`（CSPRNG），**9 个字符集**（letters/digits/lower/upper/alphanumeric/symbols/hex/base64/all_chars，`randstr.py:7-17`），长度 0–1,048,576（`:20-24`）。
- **替代**：`pwgen`、`openssl rand`、PowerShell `RNGCryptoServiceProvider`、在线生成器（密码类不建议用在线站）。
- **风险**：逐字符 Python 循环（`:26`），1 MiB 上限下仍可接受但可优化；现有 `base64` 字符集为字母表+`+/` 且不含 `=` 填充（`:15`），**工具没有 URL-safe（`-/_`）专用选项**，需要时只能自行替换或后续新增字符集（低风险增强，见 §6-9）；`all_chars` 即字母数字+`string.punctuation`（`:16`），与 `alphanumeric`+`symbols` 等价但作为独立选项便于记忆；无强度评估/去歧义字符选项。**定位预留**：未来 crypto 组的 `crypto.token`（高熵令牌/密钥）上线后，本工具保留为「可配置字符集的人类可读随机串」，二者不互相替代（§5.2）。

#### `misc.naming` 命名风格互转 —— 常用-保留
- **价值**：前后端联调、代码生成、数据库字段映射高频；snake/camel/Pascal/kebab/CONSTANT/Title 六风格，缩写与数字边界处理较细（`naming.py:12-48`），输入限 4,096 字符。
- **替代**：在线命名转换站、IDE 插件、`python` 正则。
- **风险**：正则 `\w` 默认匹配 Unicode，中文片段会被当作单个「词」并参与 capitalize（`naming.py:15,18-27`），中英混排输出可能不符合预期；建议补中文混排测试与帮助说明（可选，不改 I/O）。

#### `misc.uuid` UUID 解析与校验 —— 常用-保留
- **价值**：审计/取证/排障时解析 UUID：canonical/hex/URN/braced 四种形式、版本与 variant、RFC4122 布尔、nil/max 标识（`uuid_parse.py:15-45`），接受 32 位无连字符（hex 正则 `:7`、连字符正则 `:8-11`，`uuid.UUID` 构造在 `:29`）。
- **替代**：`python uuid`、在线 UUID 解析器。
- **风险**：低；空串按 `required`、纯空白按 `invalid_uuid` 是 HANDOFF:74 记录的刻意裁定，勿在返工中改回。与 `hash.uuid4` 互补（§5.2）。

---

## 5. 重点专题

### 5.1 玩具/教学工具处置建议（stack_vm / brainfuck / mini-lisp / morse / rot13 等）

**总原则（与红线一致）**：本阶段不删除任何工具模块、测试、fixtures、screenshots；低价值/玩具属性只通过 **perspectives 投影层的分组、默认折叠与角色视角隐藏**处理，general 经典视角与 student 视角完整保留全部 53 个工具（见 §5.4）。

| 工具 | 定性 | 建议处置 | 一键示例性价比 | 是否 Rust 试点 |
| --- | --- | --- | --- | --- |
| `interpreter.stack_vm` | 教学 VM，且有明确步数压力（默认 10 万、上限 1000 万步，`_shared.py:4-5`） | 专业视角收入「解释器与 VM 实验」折叠组；frontend/ops 可隐藏入口，security/student 显示；**结论标「建议修改」** | **最高**：`tests/fixtures/print_1_to_5.asm` 已存在且用到全部 9 个操作码（14 行），前端内嵌同文本做「载入示例」即可，零新后端路由（基线 `server.py:15-19` 静态白名单仅 3 资源、返工后 `:15-20` 为 4 资源，均不暴露 tests/；不要为此开目录穿越面） | **是，性能试点例外**：它是被收起玩具中唯一同时具备「千万步循环」性能特征的工具；若基准显示热点，可作为 Rust 运行时试点，但应先有 Python 基准与等价性测试（`tests/test_interpreter.py` 等现有测试可作正确性基线，具体用例数未在本阶段统计） |
| `interpreter.brainfuck` | 纯娱乐/科普 | 同组折叠；frontend/ops 隐藏；security 可放「编码混淆（趣味）」 | 中：内置 Hello World（如 `++++++++[>++++[>++>+++>+++>+<<<<-]>+>+>->>+[<]<-]>>.>---.+++++++..+++.>>.<-.<.+++.------.--------.>>+.>++.`），前端内嵌 | 否（除非与 stack_vm 共用 Rust 解释器内核，否则不单独重写） |
| `interpreter.lisp` | 教学语言子集 | 同组折叠；frontend/ops 隐藏；student 课程视角完整显示 | 高：`tests/fixtures/factorial.lisp`、`fib.lisp` 已在仓内，前端内嵌或在示例下拉中提供 | 否（递归/闭包场景 Rust 化收益与风险都不划算，且无性能压力证据） |
| `encoding.morse` | 趣味编码 | 「编码与混淆」组内折叠；frontend/ops 隐藏；security 折叠展示（CTF 趣味题） | 低（示例可直接用 `SOS`） | 否（纯查表，C/字典即可） |
| `encoding.rot13` | 教学/趣味 | 与 morse 同组；可作为「编码与混淆」组的入门第一个 | 低 | 否 |
| `numeric.ieee754` | 高教学价值、低频率 | 进阶折叠，student/security 显示；不隐藏 | 中（给 `0.1` 解码示例） | 否（`struct` 为 C） |
| `misc.endian` | 协议/逆向教学 | 进阶折叠，security/ops 显示 | 中（`0x12345678` 翻转） | 否 |
| `format.xml` | 遗留格式 + 安全教学 | 进阶折叠，frontend/ops/security 显示 | 中 | 否（expat C） |

**统一体验建议（跨解释器）**：① 每个解释器参数区提供「示例」下拉/按钮，示例文本与 `tests/fixtures/` 同源（建议构建期复制或在 `app.js` 维护并加测试防止与夹具漂移；不要让后端新增读取 `../tests` 的路径）；② 步数/深度/输出上限触发时，错误消息与结果区都给出「当前值/上限值/如何调整」（stack_vm 的错误文案已含上限数字，`zh-CN.json:interpreter_step_limit`，缺的是页面内主动引导与结果徽章）；③ 解释器结果区统一展示 `steps`/输出字节数/耗时（若后续在 `ToolResult.data` 增加字段，属加法变更，需同步 `web/views.py` 与 i18n，不在本报告实施）；④ 玩具工具的描述文案应明确「教学/实验用途」，避免用户误判为生产工具。

### 5.2 重复 / 近似工具的定位区分（避免后续视角分组与 Rust 立项误判）

1. **Base64 家族**：`encoding.base64`（RFC 4648 标准字母表、`+//`、填充）vs `encoding.base64url`（`-_`、无填充、容忍输入填充、严格尾位，`_base64url.py:14-45`）——**不是重复**，是两种线格式；后者是 JWT 依赖。分组相邻、文案互指即可，不合并（ID 稳定是 ARCH 红线）。
2. **UUID 家族**：`hash.uuid4`（**生成**，无参，`uuid4.py:6-10`）vs `misc.uuid`（**解析/校验**，版本/变体/nil/max，`uuid_parse.py:15-45`）——生成与解析互补；注意 `hash` 组里放 `uuid4` 是历史分组，视角投影可把二者都放进「标识与随机」组，但**不移动 group key**（移动会改变 `/api/tools` 与测试，属返工范围）。
3. **哈希五兄弟 + CRC32 + HMAC**：`md5/sha1/sha256/sha512` 是同工厂的四种摘要（`hashing/_shared.py:41-45`），差异仅算法与安全强度；`crc32`（`_shared.py:26-30`）是非密码学校验和；`hmac`（`hmac_tool.py`）是带密钥的消息认证码。**文本摘要 vs 文件哈希 vs 文件比对**是三条入口：`hash.*` 文本走 UTF-8 字节（`_shared.py:18-22,42-43`），`hash.file` 流式 256 KiB（`file_hash.py:9,17-19`），`hash.compare` 双文件 + 首差异偏移（`file_compare.py:57-109`）。视角分组建议：摘要/CRC/HMAC 归「哈希与密码学」，file/compare 归「文件完整性与比对」（security 可分两组，ops 合为「文件完整性」）。
4. **文本四件套 `sort/dedup/frequency/stats`**：操作正交——`stats` 给总量计数（`stats.py:22-32`），`frequency` 给分布（`frequency.py:7-9`），`sort` 改变顺序（`sort.py:10-12`），`dedup` 去重并保序（`dedup.py:9`）；共享同一套中英分词（`text/_shared.py:12-21`），**不建议合并**（合并会改变参数与 I/O 语义、破坏 53 个稳定 ID）；可在 UI 做「结果一键送入下一工具」的联动（纯前端，后续增强）。
5. **字符集双工具（最高重复度）**：`encoding.charset`（4 字符集 utf-8/gbk/utf-16/latin-1，元组 `charset.py:8`；默认 gbk→utf-8，`charset.py:55-59`；utf-16 解码要求 BOM，校验在 `charset.py:12-13`，编码侧 BOM 由包级共享 `tools/_charset.py:8-9` 添加）vs `misc.codepage`（6 字符集 utf-8/gbk/gb18030/utf-16le/utf-16be/latin-1，`codepage.py:5`；默认 utf-8→utf-8（`:59,:63`）；解码剥离 BOM，`:9-13`）。二者 convert/convert_hex/repair 三模式与错误结构几乎同构（`charset.py:23-40` vs `codepage.py:23-40`）。**处置**：本阶段不删不并；视角中同组并列，命名上区分「字符集转换（中文场景默认 GBK→UTF-8）」与「字符集转换·扩展版（GB18030/UTF-16LE/BE、BOM 剥离）」；中期可在不改 ID 的前提下把共享逻辑下沉到包级 `toolbox/tools/_charset.py`（当前该共享模块仅被 charset 导入，`charset.py:4`；codepage 另有独立实现），减少双改风险（属重构，需功能+跨平台审核与全量测试，排在 Phase1 返工之后）。
6. **URL 双工具**：`encoding.url` 做百分号编解码（`url_codec.py`），`network.url` 做 URL 组件解析（`url_parse.py`）；共用 `invalid_url` 错误码/文案是 functional-M2 的根源，修复时注意不要让两个工具的错误语义互相牵制。
7. **时间三件套**：`timestamp`（点时间↔时间戳）、`date_diff`（两时刻区间）、`timezone`（两时区换算）边界清晰；`timestamp` 自带时区参数与 `timezone` 有少量能力重叠，视角中同组相邻、文案互链即可。
8. **随机串与未来 crypto 组的定位预留**：`misc.randstr`（可配置字符集的人类可读随机串，`randstr.py:7-27`）与 `hash.uuid4`（标准 UUID）当前覆盖「通用随机」；Phase2 新增 crypto 组 6 个密码学工具后，建议把「高熵令牌/API key/密钥生成」类能力放在 `crypto.*`（以实际 SPEC 为准，本报告不臆测 ID），`randstr` 保留字符集可配置与离线批量（上限 1 MiB）定位，`uuid4` 保留标识格式定位；三者在 security「随机与标识」、ops「认证与密钥」组中相邻但不合并。
9. **格式族**：`format.json`（无损 JSON）、`format.csv_json`（表格数据双向）、`format.xml`（XML 格式化+XXE 防护）面向不同数据模型，不是重复；`json` 与 `csv_json` 可在前端做格式互转入口但后端不合并。

### 5.3 性能与 Rust 优先级输入（静态推断，**全部待基准验证**）

> 方法：只依据代码复杂度、资源上限与底层库实现判断；未运行基准，不提供任何数字。建议 `RUST_PLAN` 先在 Windows（中文+空格路径）与 Linux 各跑一套基准（小/中/大三档输入，覆盖 HTTP 1 MiB 边界与注册表直调大输入），再决定重写顺序；Rust 组件必须遵守 `ARCH.md` 红线：Python 3.10 最低兼容且纯标准库可回退、完全离线、保留全部错误码与资源上限、不改 HTTP 协议与 `/api/tools` schema、跨平台构建脚本与超时（HANDOFF.md:89）。

**候选排序假设（P1→P3+）**：

| 排序 | 工具/模块 | 代码证据 | 静态热点推断 | 底层现状 | Rust 预期收益 | 主要风险 |
| --- | --- | --- | --- | --- | --- | --- |
| **P1** | `text.diff` | `text/diff.py:4-14` 滚动 DP 每格 Python 运算；`:17-46` Hirschberg 递归；`:61-62` 每行 `list.index` 线性查找 | 最坏 O(n·m) 时间 + O(min(n,m)) 滚动空间，重复行叠加 O(k·n)；注册表直调无上限，Web 有 1 MiB 兜底 | 纯 Python（无 C 依赖） | 高（算法与解释器开销双重收益；也可先在 Python 层换 `difflib`/索引优化做 A/B） | 必须保持行级 LCS 结果、`added/deleted/unchanged` 顺序与统计完全一致（现有测试可做等价性基线）；Rust 需提供 Python 回退 |
| **P2** | `interpreter.stack_vm`（及解释器族运行时） | `stack_vm.py:86-120` 每步 dict 取指+栈操作；上限 1000 万步（`_shared.py:5`）；同类 `brainfuck.py:41-72`、`lisp.py:112-166`、`expression.py:158-240` | 长循环/递归下 Python 分派开销大；stack_vm 是唯一明确给出「千万步」上限的工具 | 纯 Python | 中高（取指循环适合编译为 Rust；可作为工具箱第一个 Rust 性能试点，沉淀构建/回退/基准流水线） | 教学工具被收起，**不应为低频率玩具优先投入**——但 stack_vm 以「性能试点」身份例外（用户点名评估）；需保留 i64 溢出、步数、输出、栈四类上限与相同错误码；brainfuck/lisp/expression 随后复用内核，不各自重写 |
| **P3（并列候补，基准后二选一）** | `format.json` | `formats/json_tool.py:24-58` 字符级 tokenizer 纯 Python 循环，标量才调 C 的 `raw_decode`；输出上限 32 MiB（`formats/_shared.py:16-20`） | 大/深 JSON 的逐字符 Python 开销；Web 输入 1 MiB、输出最多约 2–3 MiB（缩进膨胀） | 半 Python 半 C（标量解析 C） | 中（可用 Rust 重写分词/渲染并保持原始数字词法与重复键；或先评估 `json` 模块 C 解析 + 自定义渲染） | 无损数字/重复键/行列错误是差异化能力，重写必须逐字保持；深嵌套已用显式栈（`json_tool.py:24-58`），Rust 侧也要避免递归栈溢出 |
| **P3（候补）** | `numeric.base` 大整数进制 | `numeric/_integers.py:9-50` 分块递归 + 大整数 `int()`/除法；`base.py:5-41` | 超大基数 36/10 数字串的分块大整数除法；Web 1 MiB 输入兜底，直调无上限 | Python 大整数本身为 C | 低中（C 大整数已高度优化；Rust 需 `num-bigint` 等依赖，与「仅标准库/离线」红线冲突，需 vendor 或静态链接，复杂度高） | 引入第三方 crate 与离线构建链；收益可能不抵成本，**基准证伪则不做** |
| P4 | `text.frequency` / `text.stats` | `text/frequency.py:7-9`、`stats.py:22-32`；分词 `_shared.py:12-21` | 单遍 O(n)，正则匹配在 C，Python 层每匹配循环 | 正则 C + Counter C 容器 | 低中 | 1 MiB 内绝对耗时可能很小；可先做 Python 层优化（`str.split`/`Counter` 直接统计） |
| P5 | `misc.randstr` | `misc/randstr.py:20-27` 逐字符 `secrets.choice` | 1 MiB 长度逐字符 Python 循环 + 系统随机调用 | `secrets`/`os.urandom` C | 低（Rust 无必要；Python 层可用 `secrets.token_urlsafe`/`token_hex` 再做字符映射优化，注意保持字符集与分布语义） | 随机安全性与字符集精确性；优化需统计分布测试 |

**明确不建议 Rust 重写的模块（预期收益低或风险高）**：

1. **hashing 全系（`hash.md5/sha1/sha256/sha512/hmac/crc32/file/compare`）**：摘要底层是 `hashlib`/`hmac`（OpenSSL，C）与 `binascii.crc32`（C），见 `hashing/_shared.py:25-38`、`hashing/file_compare.py:26-32`；文件哈希已分块流式（`file_hash.py:9,17-19`），瓶颈在磁盘 I/O 与摘要库，Rust 重写不会更快，反而要维护原生依赖与错误码兼容（HANDOFF.md:89 已预判）。
2. **`text.regex`**：匹配底层是 C 的 `re`（`_regex_worker.py:3`），且已用子进程 + 1 秒超时 + 输出上限做资源隔离（`regex.py:11-29`）。换 Rust `regex` crate 会改变语义（不支持反向引用/回溯、部分 PCRE 特性差异），可能改变匹配结果、分组与错误行为，兼容性风险高、性能收益小；如未来要做，应作为「新增 Rust 引擎选项」而非替换。
3. **network 全系（`cidr/url/tcp/dns/http`）**：时间主要花在 socket/DNS/HTTP 等待与系统解析器，CPU 占比低；Rust 重写不改善网络延迟，且会引入异步运行时与跨平台坑。`cidr` 基于 `ipaddress`（C 加速的标准库）。
4. **`format.xml` / `format.csv_json`**：expat（C，`xml_tool.py:2,61`）与 `csv`（C，`csv_json.py:1,10`）为解析底层；瓶颈若有也在 Python 渲染/输出，优先级低于 json/diff。
5. **`time.cron` / `timestamp` / `timezone` / `date_diff`**：`datetime`/`zoneinfo` 为 C 实现，cron 扫描有 146,097 天上界（`cron.py:11`），无重写必要。
6. **`numeric.bytes`**：`Decimal` 为 C 加速（`bytes_units.py` 顶部导入与 `_format_result`），且输入仅 128 字符（基线 `_MAX_INPUT` 在 `:29`，返工后在 `:31`）。
7. **`encoding.*` 多数编解码**：`base64`/`codecs`/`html.entities`/`urllib.parse` 均为标准库 C 或成熟实现，工具层只是薄封装；Rust 化属于负收益。

### 5.4 五视角成员分组草案（供后续 perspectives 投影层直接实现）

> 实现建议（不在本报告实施）：新增一份**纯数据投影映射**（tool_id → `{perspective: {group_id, visibility}}`），不移动 `group` 字段、不改注册表与 `/api/tools` schema；`general` 直接沿用现有 9 组与注册顺序（`views.py:74-90`），`student` 全量显示（红线），专业视角用本草案；「隐藏」建议仅作用于目录分组，**搜索/直接输入 ID 仍可命中**，并提供「显示全部工具」开关，避免能力被悄悄删除。组名为角色语言，可直接作为投影层 i18n 键的中文值。下列成员均为实际 ID；标注「收」=组内/进阶折叠，「隐」=该视角目录不展示。

#### 5.4.1 `general` 经典视角（现状，53 全显）

沿用 9 个现有组与 `locales/zh-CN.json` 的 `group.*` 名称：编码转换（11）、哈希与校验（9）、数值与位运算（4）、文本分析（7）、数据格式（3，group key `format`）、时间工具（4）、网络工具（5）、内置解释器（4）、杂项工具（6）。首页快捷入口仍取每组第一个（`views.py:107`），如要调整快捷工具可在投影层加 `shortcut` 标记（建议：encoding.base64、hash.sha256、text.regex、format.json、time.timestamp、network.cidr、interpreter.expression、misc.color 等高频项，但属产品决策，待用户确认）。

#### 5.4.2 `student` 学生视角（53 全显，按课程组织，组名课程化）

1. **程序设计与解释器**：`interpreter.expression`、`interpreter.stack_vm`、`interpreter.brainfuck`、`interpreter.lisp`（四件套全显，建议加示例）。
2. **计算机组成与数制**：`numeric.base`、`numeric.bitwise`、`numeric.ieee754`、`misc.endian`、`numeric.bytes`。
3. **编码与字符集**：`encoding.base64`、`encoding.base64url`、`encoding.base32`、`encoding.hex`、`encoding.url`、`encoding.html`、`encoding.unicode_escape`、`encoding.charset`、`misc.codepage`、`encoding.morse`、`encoding.rot13`。
4. **密码学入门（哈希与认证）**：`hash.md5`、`hash.sha1`、`hash.sha256`、`hash.sha512`、`hash.hmac`、`hash.crc32`、`hash.uuid4`；**【Phase2 新增 crypto 组 6 个密码学工具，待补评，预留位置】**。
5. **计算机网络**：`network.cidr`、`network.url`、`network.tcp`、`network.dns`、`network.http`。
6. **文本与数据处理**：`text.stats`、`text.frequency`、`text.dedup`、`text.sort`、`text.case`、`text.diff`、`text.regex`、`format.json`、`format.csv_json`、`format.xml`。
7. **时间与调度**：`time.timestamp`、`time.date_diff`、`time.timezone`、`time.cron`。
8. **开发效率与杂项**：`misc.color`、`misc.naming`、`misc.randstr`、`misc.uuid`、`hash.file`、`hash.compare`。

#### 5.4.3 `frontend` 前端视角（建议 10 组；收/隐见 §3B）

1. **文本处理**：`text.case`、`text.sort`、`text.dedup`、`text.frequency`、`text.stats`、`text.diff`、`text.regex`。
2. **数据格式**：`format.json`、`format.csv_json`、`format.xml`（收）。
3. **编码与转义**：`encoding.base64`、`encoding.base64url`、`encoding.hex`、`encoding.url`、`encoding.html`、`encoding.unicode_escape`、`encoding.jwt`、`encoding.charset`（收）、`misc.codepage`（收）、`encoding.base32`（收）。
4. **界面与样式**：`misc.color`、`misc.naming`。
5. **标识与随机**：`hash.uuid4`、`misc.uuid`、`misc.randstr`。
6. **时间与日期**：`time.timestamp`、`time.date_diff`（收）、`time.timezone`（收）、`time.cron`（收）。
7. **网络与调试**：`network.url`、`network.http`、`network.cidr`（收）、`network.tcp`（收）、`network.dns`（收）。
8. **哈希与校验**：`hash.md5`、`hash.sha256`、`hash.sha1`（收）、`hash.sha512`（收）、`hash.hmac`（收）、`hash.crc32`（收）、`hash.file`（收）、`hash.compare`（收）。
9. **数值与单位**：`numeric.bytes`、`numeric.base`（收）、`numeric.bitwise`（收）、`numeric.ieee754`（收）、`misc.endian`（收）。
10. **实验与解释器**：`interpreter.expression`（收）；`interpreter.brainfuck`、`interpreter.lisp`、`interpreter.stack_vm` **隐**；`encoding.morse`、`encoding.rot13` **隐**。

#### 5.4.4 `ops` 运维视角（建议 10 组；含 crypto 预留）

1. **网络与运维**：`network.cidr`、`network.tcp`、`network.dns`、`network.http`、`network.url`。
2. **时间与调度**：`time.cron`、`time.timestamp`、`time.date_diff`、`time.timezone`（收）。
3. **文件完整性与哈希**：`hash.file`、`hash.compare`、`hash.sha256`、`hash.sha512`、`hash.md5`、`hash.sha1`（收）、`hash.crc32`（收）。
4. **日志与文本处理**：`text.regex`、`text.frequency`、`text.stats`、`text.dedup`、`text.sort`、`text.diff`、`text.case`（收）。
5. **数据格式转换**：`format.json`、`format.csv_json`、`format.xml`（收）。
6. **编码与字符集**：`encoding.charset`、`misc.codepage`、`encoding.base64`、`encoding.base64url`、`encoding.hex`、`encoding.url`、`encoding.html`（收）、`encoding.unicode_escape`（收）、`encoding.jwt`、`encoding.base32`（收）。
7. **容量与数值计算**：`numeric.bytes`、`numeric.base`、`numeric.bitwise`、`numeric.ieee754`（收）、`misc.endian`。
8. **认证与密钥**：`hash.hmac`、`misc.randstr`、`encoding.jwt`（令牌解析，与第 6 组交叉引用）；**【Phase2 新增 crypto 组 6 个密码学工具，待补评，预留：密钥/令牌/签名/对称非对称等以实际 SPEC 为准】**。
9. **标识与命名**：`hash.uuid4`、`misc.uuid`、`misc.naming`。
10. **实验工具**：`interpreter.stack_vm`（收）、`interpreter.expression`（收）；`interpreter.brainfuck`、`interpreter.lisp`、`encoding.morse`、`encoding.rot13`、`misc.color` **隐**。

#### 5.4.5 `security` 安全视角（建议 12 组；含 crypto 预留）

1. **编码与混淆**：`encoding.base64`、`encoding.base64url`、`encoding.base32`、`encoding.hex`、`encoding.url`、`encoding.html`、`encoding.unicode_escape`、`encoding.jwt`、`encoding.morse`（收）、`encoding.rot13`（收）。
2. **哈希与密码学**：`hash.sha256`、`hash.sha512`、`hash.md5`（弱算法标注）、`hash.sha1`（遗留标注）、`hash.hmac`、`hash.crc32`（收，校验和非密码学）；**【Phase2 新增 crypto 组 6 个密码学工具，待补评，预留：建议作为本组主力并与 hmac/randstr 划清边界】**。
3. **文件完整性与比对**：`hash.file`、`hash.compare`。
4. **网络侦察**：`network.cidr`、`network.dns`、`network.tcp`、`network.http`、`network.url`。
5. **文本与正则分析**：`text.regex`、`text.frequency`、`text.stats`（收）、`text.dedup`、`text.sort`、`text.diff`、`text.case`（收）。
6. **数据格式与载荷**：`format.json`、`format.xml`（收，含 XXE/DOCTYPE 防护说明）、`format.csv_json`（收）。
7. **字节、数值与位运算**：`numeric.base`、`numeric.bitwise`、`numeric.ieee754`（收）、`misc.endian`、`numeric.bytes`（收）。
8. **字符集与乱码修复**：`encoding.charset`、`misc.codepage`。
9. **时间线与取证**：`time.timestamp`、`time.date_diff`、`time.timezone`（收）、`time.cron`（收）。
10. **随机数与标识**：`misc.randstr`、`hash.uuid4`、`misc.uuid`。
11. **解释器与 VM 实验**：`interpreter.stack_vm`（收，VM/Shellcode 教学）、`interpreter.expression`（收）、`interpreter.brainfuck`（收，趣味）、`interpreter.lisp`（收，教学）。
12. **界面与样式**：`misc.color`、`misc.naming`（收）——与安全工作流弱相关，默认折叠/隐藏 `color`。

> 跨视角共用工具（如 `encoding.jwt`、`hash.hmac`、`network.url`）允许在多个组出现（投影层用「主组 + 快捷引用」实现，避免复制工具实例）；每个工具在每个视角只有一个默认归属组，其他组以「相关工具」链接呈现。

## 6. 「建议修改」清单汇总（按性价比排序）

> 分两部分：**6.1** 是 5 个「建议修改」结论工具的处置状态（前 4 个对应审计 bug，评估结束前返工工作区已见修复，需合并复核）；**6.2** 是全仓仍未落地的体验/健壮性项，按性价比排序，逐条标注【审计已知】或【新建议】、成本与是否改变 I/O 语义。本报告只提建议，不代为修改代码（红线：仅写本文件）。

### 6.1 五个「建议修改」工具：审计 bug 与体验项处置状态

| # | 工具 | 事项 | 审计编号 | 基线位置（9d753a6） | 评估结束前工作区状态（约 23:40，未提交） | 合并前复核要点 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `interpreter.expression` | `round(1.5,1.5)` 错误消息渲染字面量 `None`（`expression_function` 模板含 `{field}` 但调用未传参） | 一致-M1（consistency-review.md:353） | `interpreter/expression.py:49-51`；文案 `locales/zh-CN.json:51`、`en.json:51`；正确范例 `:214` | **WIP 已修**：`expression.py:51` 改为 `raise ToolError("expression_function", "round")` | 补 `round(1.5,1.5)`/`round(1.5,"x")` 双语用例并断言不含 `None`；建议加「所有含占位符错误码调用点必须传参」的静态检查防回归（审计原建议）；深度上限问题仍未处理，见 6.2-③ |
| 2 | `encoding.jwt` | `1e400` 等非有限浮点经 `json.loads(parse_float=float)` 产生 `inf`，`allow_nan=False` 致 HTTP 500 `invalid_result` 而非 JWT 错误码 | 功能-M1（functional-review.md:177） | `encoding/jwt_decode.py` run 内解析（基线 `:49-58` 一带） | **WIP 已修**：新增 `_finite_float`（约 `:19-27`），header/payload 两处 `json.loads(..., parse_float=_finite_float)`（约 `:61`、`:65`），非有限浮点归入 `invalid_jwt_json` | 验证 header 与 payload 两条路径、`NaN/Infinity/-Infinity` 与 `1e400` 向量；确认正常大整数（JWT `exp` 等）仍按既有字符串/整数策略解析；功能-N1（1 MiB 阈值经 HTTP 413 不可达，functional-review.md:249）属设计说明项，可在帮助/文档注明 |
| 3 | `network.url` | 不校验百分号转义，`%E4` 经 `unquote(errors='replace')` 静默变 U+FFFD，与共用文案「检查百分号编码」矛盾 | 功能-M2（functional-review.md:212） | `network/url_parse.py:28-31,41`；文案 `locales/zh-CN.json:183` | **WIP 已修**：新增 `_validate_percent_encoding`（`:12-34`，校验 `%` 后两位 hex + `unquote_to_bytes(...).decode('utf-8')` 严格 UTF-8），run 对 netloc/path/query/fragment 调用（`:56-58`） | 补 `%E4`/`%zz`/`%2` 测试向量与合法中文百分号编码回归；确认错误码仍为 `invalid_url`、不改变成功结果字段；`username` 明文返回（返工后 `:68`）需在帮助说明，密码仍只回 `password_present`（`:69`）；功能-N4 恒真断言（tests/test_url_parse.py:86，functional-review.md:269）疑似随 +38 行测试修改一并修复，需复核 |
| 4 | `time.date_diff` | `total_seconds` 是向下取整 `seconds` 的别名，亚秒总量丢失，与 ARCH.md:231「精确总量」措辞不符；负亚秒语义特殊 | 功能-M3（functional-review.md:229）/ 一致-M3（consistency-review.md:355） | `time/date_diff.py:34-37,52-55` | **WIP 已修（采用审计推荐的「补精确字段」方向）**：`total_microseconds` 整数运算；整秒返回 int、非整秒 `round(...,6)` float（`:34-46`）；输出 `:63`；新增 `total_milliseconds`（`:66`） | 核对 int/float 返回类型稳定性与前端 `app.js` 消费字段；补亚秒、负差、跨 DST 用例；同步订正 `ARCH.md:231` 措辞与测试（审计 M3 给了「改文档措辞」备选，若最终选备选需回退实现） |
| 5 | `interpreter.stack_vm` | 无一键示例、空状态学习成本高；步数/输出徽章与超限引导不足（**体验项，非审计 bug**） | 无（本报告新建议） | `interpreter/stack_vm.py:121-129`（steps 已返回）；夹具 `tests/fixtures/print_1_to_5.asm`（14 行） | **未见返工**（`stack_vm.py` 不在 WIP 修改列表） | 按 6.2-①② 实施；不得为此新增 `tests/` 静态路由（避免目录穿越面） |

> 另有 4 项审计问题虽不属本报告 5 个「建议修改」工具结论，但工作区同样已见修复，合并前需一并复核：功能-N2（`numeric.bytes` 输入收紧为 ASCII `[0-9]`，`bytes_units.py:30`）、跨平台-Minor-1（favicon，`server.py:19` + `static/favicon.svg`）、跨平台-Minor-2/一致-M2（`启动工具箱.bat:8` 版本门槛）、跨平台-N1/N3/N4（`server.py:82-85` 隐藏 Server 头、`__main__.py` UTF-8 reconfigure、`server.py:181-188` 安全头与 CSP 保持）。详见 §1.5。

### 6.2 仍未落地的体验/健壮性项（按性价比从高到低）

| 优先级 | 建议 | 性质 | 成本 | 是否改 I/O 语义 | 证据/位置 |
| --- | --- | --- | --- | --- | --- |
| 1 | **解释器一键示例**：`stack_vm` 内嵌 14 行 `print_1_to_5.asm` 同源文本；`lisp` 内嵌 `factorial.lisp`（7 行）/`fib.lisp`（6 行）；`brainfuck` 内嵌 Hello World；morse/rot13 给 `SOS`/`HELLO` 短示例。纯前端「载入示例」按钮，示例文本放 `app.js` 或独立 `static/examples.js`，加测试防与 `tests/fixtures/` 漂移（项目已有 `tests/js/` 与 `tests/test_js_assets.py` 模式可复用） | 【新建议】 | S | 否（仅前端默认值/按钮） | 夹具 `tests/fixtures/`；静态白名单基线 `server.py:15-19`（返工后 `:15-20`）不暴露 tests/；§5.1 |
| 2 | **解释器结果徽章与超限引导**：结果区展示 `steps`/输出字符数/栈深度（字段已在返回 data：`stack_vm.py:127`、`brainfuck.py:77`，lisp/expression 同类）；步数超限错误（`zh-CN.json:44` 已含上限数字）旁提示「可调高 step_limit（上限 10,000,000）」并定位参数 | 【新建议】 | S | 否（仅展示；错误码不变） | `interpreter/_shared.py:4-5`；`locales/zh-CN.json:44` |
| 3 | **`expression` 解析深度保护**：递归下降增加嵌套深度计数（对照 lisp 的 256 限制，`lisp.py:113-114`），超深返回结构化错误（新增错误码需同步中英 locale 与测试；若不加错误码则复用 `invalid_expression` 并带位置），避免 `RecursionError` 被注册表兜底成 500 `internal_error`（`core/registry.py:82-83`） | 【新建议】（与一致-M1 同文件，可同批） | M | 否（失败路径错误码可能更具体，成功 I/O 不变） | `expression.py:73-110`（解析）、`:243-260`（run） |
| 4 | **`encoding.hex` 解码容忍空白与可选 `0x` 前缀**：工具层先去除空白字符、检测并剥离 `0x/0X` 前缀后再 `unhexlify`；奇数长度/非法字符仍按原错误码拒绝；帮助文案说明与 `numeric.base` 前缀语义的区别；补空白/前缀测试向量 | 【新建议】 | S | 否（仅放宽合法输入，成功输出格式不变；需回归既有错误用例） | `encoding/hex_codec.py:10-11`（`unhexlify` 不接受空白） |
| 5 | **`text.diff` 健壮性与复杂度加固**：① 消除 `before.index(line, old_start)` 对重复行的 O(k·n) 线性查找（改为行值→位置队列/字典索引，注意保持 `added/deleted/unchanged` 输出顺序与统计完全一致）；② 注册表/CLI 直调路径增加默认行数/字符上限与结构化超限错误（Web 路径已有 1 MiB body 兜底，`server.py:13,116-117`）；③ 可先做 Python 层优化与等价性测试，再评估 Rust（§5.3 P1） | 【新建议】（性能+DoS 健壮性；审计未单列） | M | ② 为新增失败路径；① 不改输出 | `text/diff.py:4-14,17-46,52-70`（线性查找在 `:61-62`） |
| 6 | **字符集双工具视角并列与文案分工**：perspectives 投影层把 `encoding.charset` 与 `misc.codepage` 放同组，组内说明「简版（默认 GBK→UTF-8）」vs「扩展版（GB18030/UTF-16LE/BE、BOM 剥离）」；中期再评估把共享逻辑下沉到包级 `toolbox/tools/_charset.py`（重构，需全量测试，排在 Phase1 返工合并后） | 【新建议】（重复度问题见 §5.2-5） | S（视角层）/ M（重构） | 否 | `charset.py:8,23-40`；`codepage.py:5,23-40`；`tools/_charset.py:6-15` |
| 7 | **网络工具帮助文案补全**：`network.dns` 注明无独立超时参数、等待由系统解析器决定（`dns.py:10`）；`network.http` 注明默认跟随 3xx（`http.py:42-47`）、显式禁用系统代理（`:47`）、拒绝 URL userinfo（`:21`）、仅 GET 且不读响应体（`:39-60`）。纯 i18n/帮助文本 | 【新建议】 | S | 否 | `network/dns.py:10`；`network/http.py:21,42-47` |
| 8 | **`misc.randstr` 增加 URL-safe 字符集与长度快捷档**：新增 `-/_` 字母表（与现有 `base64` 的 `+/`、无 `=` 区分，`randstr.py:7-17`），长度参数旁给 16/32/64 快捷档；不做强度评分；与未来 `crypto.token` 的分工见 §5.2-8 | 【新建议】 | S | 新增 enum choice（`/api/tools` schema 加法变更，需同步测试、i18n choice 标签与文档） | `misc/randstr.py:7-27` |
| 9 | **高频工具空状态/示例输入/结果复制与错误定位打磨**：优先 `base64`、`jwt`、`url`、`cidr`、`cron`、`timestamp`；复用现有 copy/download 消息体系（`web/views.py:91-100`）。**注意**：WIP 中 `tests/js/app_filter.test.mjs` 与 `app.js` 改动暗示前端筛选/视角功能在做，本项需与其落盘代码对账后再动手，避免冲突 | 【新建议】 | S-M | 否（前端） | `web/views.py:91-111`；WIP 文件 `tests/js/app_filter.test.mjs` |
| 10 | **brainfuck 步数判断风格统一 + 输出编码说明**：`if steps > step_limit`（`brainfuck.py:42-44`）与 stack_vm 循环顶 `>=`（`stack_vm.py:87-88`）统一并补「实际执行步数恰为上限」的断言测试（经推演无越界执行，仅一致性瑕疵）；帮助说明输出按 latin-1 单字节解码（`brainfuck.py:76`） | 【审计已知·一致性小瑕疵】（本报告复核细化；审计未单列编号） | S | 否（若改判断位置需测试保证步数语义不变） | `brainfuck.py:42-44,76`；`stack_vm.py:87-93` |
| 11 | **审计遗留 Nit/文档项**：① 功能-N1：jwt 输入阈值经 HTTP 413 不可达（functional-review.md:249），建议文档说明而非改架构；② 功能-N3：`core/registry.py:82-83` 与 `web/server.py:171` 捕获 `SystemExit` 转 `internal_error`，需安全/功能审核拍板是否应放行；③ 一致-M4：`HANDOFF.md:9` 仍称「未初始化 git」，实际已有 `9d753a6` 与 `7c55180` 两个提交；④ 一致-M5：`ARCH.md` 测试目录树补 `tests/test_misc.py` 及 WIP 新增的 `test_http_new_tools.py`、`test_date_diff.py`、`test_bytes_units.py` 等（当前 `tests/test_*.py` 共 22 个） | 【审计已知】 | S | ② 可能改变错误语义，需评审 | `core/registry.py:82-83`；`web/server.py:171`；`HANDOFF.md:9`；`ARCH.md` 测试目录树 |
| 12 | **跨平台 WIP 项合并复核**：favicon 404（跨平台-Minor-1）、bat `py -3` 版本门槛（Minor-2）、Server 头指纹（N1）、控制台 UTF-8（N3）、安全响应头（N4）在工作区均已见修改（§1.5）；合并前在 Windows 双解释器（3.13.0 / 3.13.16）与 Linux 3.10.12/3.12.11 复跑测试与浏览器 console 检查 | 【审计已知】 | S（复核） | 否 | §1.5 表内逐项文件:行号 |

**明确不建议在本阶段做的事**：① 删除或合并任何工具 ID（ARCH 稳定性红线，重复工具只做视角分组与文案区分）；② 为被收起的玩具工具（morse/rot13/brainfuck/lisp）优先投入 Rust 重写（原则见 §5.1/§5.3，唯一例外是作为性能试点的 `stack_vm`）；③ 在未跑基准前承诺任何 Rust 性能收益数字；④ 改动 `core` 导入 `web`、注册表调用链、HTTP 协议与 `/api/tools` schema 等架构契约。

---

## 7. 遗留与待确认

### 7.1 需用户/产品拍板的事项（本报告只给倾向，不做决定）

1. **专业视角「隐藏入口」是否采纳**：§3B/§5.4 对 morse/rot13/brainfuck/lisp/stack_vm（frontend/ops）与 `misc.color`（security，ops 亦隐）给出「隐藏入口、搜索仍可命中」建议。倾向：**先只做「默认折叠进进阶/实验组 + 全局『显示全部工具』开关」，把『隐藏』作为开关关闭时的可选策略**；general 经典视角与 student 学生视角必须完整显示全部 53 个工具（任务红线，无讨论空间）。
2. **是否删除任何低价值工具**：本报告不做删除决定。建议即使未来清理，也优先用视角可见性解决；`interpreter.stack_vm`、`interpreter.brainfuck`、`interpreter.lisp`、`encoding.morse`、`encoding.rot13` 等的代码、测试、`tests/fixtures/`、`screenshots/` 全部保留。若用户明确要求删除，需单独评审 ID 稳定性（`BUILTIN_TOOLS` 顺序、`/api/tools`、测试与 i18n 键）并同步清理文档与截图引用。
3. **Rust 试点顺序**：§5.3 给出静态假设 P1 `text.diff`、P2 `interpreter.stack_vm`（玩具性能试点例外）、P3 候补 `format.json`/`numeric.base`；需先批准基准方案（Windows 中文+空格路径 + Linux 双平台，小/中/大三档，覆盖 HTTP 1 MiB 边界与注册表直调），用实测数据确认排序后再立项；`hashing`/`regex`/`network`/`xml`/`csv`/`cron`/`bytes`/多数 encoding 不重写的预期理由见 §5.3。
4. **`expression` 除法语义**：当前 `/` 始终返回 float（`expression.py:228-231`，`4/2=2.0`），是否需要整数除法运算符或与 `//` 对齐，属产品/教学决策（`lisp` 中 `/` 是 floordiv，`lisp.py:18`，两套解释器语义不同，UI 需分别说明）；本报告不建议在未评估测试与文档前改变现有输出类型。

### 7.2 Phase2 crypto 组 6 个新工具的补评计划

截至本次评估，`toolbox/tools/__init__.py:35-89` 的 `BUILTIN_TOOLS` 中**不存在 `crypto.*` ID，`toolbox/tools/` 下也无 crypto 子包**（以注册表与导入清单为准；任务背景所称「后续新增 crypto 组 6 个密码学工具」为规划信息）。新工具上线后应按本报告同一套六维框架（频率/替代/不可替代性/教学娱乐/维护风险/性能热点）+ 三选一结论 + 五视角投影补评，重点核对：

1. **边界划分**：与 `hash.hmac`（带密钥摘要，`hmac_tool.py`）、`misc.randstr`（可配置字符集随机串，`randstr.py`）、`hash.uuid4`（标识）的定位差异；若提供 `crypto.token`/`crypto.keygen` 等，应在 security「哈希与密码学」、ops「认证与密钥」、frontend/student 对应组中与上述工具互链（§5.4.2 第 4 组、§5.4.4 第 8 组、§5.4.5 第 2 组已预留位置，标注「Phase2 新增 crypto 组，待补评」）。
2. **密钥输入 UI**：当前 Web 层仅对参数 key 恰为 `"key"` 的参数渲染 password 框（`web/views.py:38-39`）；crypto 工具若使用 `secret`/`private_key`/`passphrase` 等参数名，需扩展密钥参数识别规则（纯前端/视图层改动，需同步测试），并评估密钥不落日志、不进 URL query、响应不回显等安全要求。
3. **性能与实现**：密码学原语底层为 C/OpenSSL（`hashlib`/`hmac` 同构），**预期不做 Rust 重写**；重点是参数校验、常量时间比较（如签名校验）、弱算法标注与错误码，这些属安全审核范畴，本报告不替代。
4. **注册与 i18n**：新组需同步 `group.*` 双语文案、`views.py` 分组聚合（`views.py:74-90` 自动按注册顺序渲染，无需改渲染器）、`/api/tools` schema 与全部测试计数（当前 53/9 组，补评后更新 §2 统计与 §3 总表）。

### 7.3 与后续评审/返工的关系

1. 本报告是**实用性（产品与用户工作流）视角**评估，不替代 Phase1 功能/跨平台/一致性三份审计；§1.5 记录的 WIP 修复状态基于评估结束前的只读 `git diff`，**未运行测试验证正确性**，合并前以返工 Agent 与审核 Agent 的最终结论为准。
2. 报告行号采用「基线 `9d753a6`（=`7c55180` 工具代码）+ 返工后标注」双轨；WIP 合并后建议把全部行号收敛到合并提交，并复核 §1.5 表中每项的实际 diff。
3. **视角投影层对账**：评估末期发现未跟踪的 `tests/js/app_filter.test.mjs` 与 `app.js`（+3/-1）、`index.html`（+1）改动，可能意味着前端筛选/视角投影已在实现；§5.4 的 12+10+10+12+8 个分组草案与 §3B 可见性矩阵应作为输入与其数据结构（投影映射格式、组名 i18n 键、visibility 枚举、搜索命中规则、「显示全部」开关）对账，若实现采用不同组名/粒度，以最终代码与用户确认为准，本报告不要求逐字落地。
4. **Rust 计划衔接**：§5.3 的候选排序是代码复杂度静态推断，不是性能结论；`RUST_PLAN` 基准报告产出后应回填本报告「性能热点」列（实测吞吐/延迟/内存），并据基准决定 P1–P3 顺序；任何 Rust 组件必须满足 ARCH.md 红线（Python 3.10 最低兼容且纯标准库可回退、完全离线、保留全部错误码与资源上限、不改 HTTP 协议与 `/api/tools` schema、跨平台构建）。
5. **本报告局限**：① 未做真实用户调研或使用埋点，频率与视角归属为基于用户画像（网络工程专业、安全/软件研究、多智能体实践、Windows 本机离线环境）的专家推断；② 现成替代工具（`certutil`/`sha256sum`/`openssl`/`nslookup`/`nc`/在线站等）为经验性列举，未在本机逐一实测版本与行为；③ 无任何性能基准数字；④ 评估全程未运行测试套件、未启动服务、未访问网络，遵守与返工 Agent 的并行约束。

---

## 附录 A. 可复跑的只读枚举命令与取证索引

### A.1 工具枚举（PowerShell 7，项目根目录执行；只读，不启动服务）

```powershell
py -3 -B -X utf8 -c "from toolbox.tools import build_registry; r=build_registry(); ts=r.list_tools('zh-CN'); print(len(ts)); [print(t['id'],'|',t['group'],'|',t['name'],'|',[(p['key'],p['type'],p.get('default'),p.get('choices')) for p in t['params']]) for t in ts]"
```

评估时输出 `COUNT 53`，分组计数 `encoding=11, hash=9, numeric=4, text=7, format=3, time=4, network=5, interpreter=4, misc=6`；注册顺序以 `toolbox/tools/__init__.py:35-89` 的 `BUILTIN_TOOLS` 为准，`build_registry()` 在 `:92-93`。

辅助只读命令：

```powershell
git rev-parse HEAD; git status --short; git diff --stat; git show --stat --format="" 7c55180 -- toolbox tests
(Get-ChildItem screenshots -File).Count          # 9
(Get-ChildItem tests\test_*.py).Count             # 22（含 WIP 新增 test_http_new_tools.py）
```

### A.2 关键架构证据索引

| 主题 | 文件:行号 |
| --- | --- |
| 注册表 ID/分组/参数/choices 输出 | `toolbox/core/registry.py:42-69`（`list_tools`/`get`） |
| 注册表执行、错误兜底、SystemExit 捕获 | `toolbox/core/registry.py:71-84`（ToolError `:80-81`；`except (Exception, SystemExit)` `:82-83`；invalid_result `:84`） |
| 参数绑定与 required 空串语义 | `toolbox/core/protocol.py:57-72`（空串/None → required 在 `:69-70`） |
| 结果校验与 allow_nan=False | `toolbox/core/protocol.py:80-96`（`:85`） |
| Web 分组渲染（注册顺序）、密码框、快捷入口 | `toolbox/web/views.py:38-39`（key=password）、`:74-90`（details 导航）、`:107`（每组首个快捷入口） |
| HTTP 1 MiB 上限/状态码/路由/安全头（返工后） | `toolbox/web/server.py:13`（MAX_BODY）、`:15-20`（静态表）、`:82-85`（version_string）、`:106-141`（body 校验与状态映射）、`:143-166`（路由）、`:173-190`（响应头与 CSP） |
| 审计报告 | `audit/phase1-functional-review.md`（M1:177/M2:212/M3:229/N1:249/N2:256/N3:262/N4:269/N5:275）；`audit/phase1-crossplatform-review.md`（Minor-1:240/Minor-2:241/N1:247/N3:249/N4:250）；`audit/phase1-consistency-review.md`（M1:353/M2:354/M3:355/M4:356/M5:20） |
| 测试夹具 | `tests/fixtures/print_1_to_5.asm`（14 行，9 操作码）、`factorial.lisp`（7 行）、`fib.lisp`（6 行） |

## 附录 B. 计数核对（53 = 37 + 11 + 5；收起名单 12）

- 按组：encoding 11（常用 7 / 进阶 3 / 修改 1）、hash 9（8/1/0）、numeric 4（3/1/0）、text 7（7/0/0）、format 3（2/1/0）、time 4（2/1/1）、network 5（4/0/1）、interpreter 4（0/2/2）、misc 6（4/2/0），合计 **53（37/11/5）**，与 §2.2 一致。
- 「进阶-保留」11 ID：`encoding.base32`、`encoding.morse`、`encoding.rot13`、`hash.crc32`、`numeric.ieee754`、`format.xml`、`time.timezone`、`interpreter.brainfuck`、`interpreter.lisp`、`misc.endian`、`misc.codepage`。
- 「建议默认收起」12 ID（11 进阶 + `interpreter.stack_vm`；两个标签维度不同，见 §2.1 说明）：上述 11 个加 `interpreter.stack_vm`。
- 「建议修改」5 ID：`encoding.jwt`、`time.date_diff`、`network.url`、`interpreter.expression`、`interpreter.stack_vm`（前 4 项审计 bug 在 WIP 已修待复核，第 5 项为体验建议）。
- 本报告所有工具 ID 均来自 `build_registry().list_tools('zh-CN')` 实测枚举与 `BUILTIN_TOOLS` 源码，未新增、删除或重命名任何工具。

