# Phase2 最终总体一致性审计报告（crypto → perspectives → Rust native 全波次）

- 审计员：`s_000qIcftqYG`（总体一致性审计员，受 `o_000qgXs3Bqw` 派发）
- 审计时间：2026-12-28 早晨（UTC+8），承接 Phase1 复审报告 `audit/phase1-consistency-review.md`（其 §11 为 2026-12-27 深夜返工复审）
- 审计对象：Windows 权威副本 `C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`
- 审计基线：审计开始时 `HEAD = 276617eb5328f84ac15eb6786dc313d5e5165482`；Phase1 基线 `9d753a6ea5cf36258b15e3212634658ecb267d1a`
- 审计方式：只读源码/测试/文档/证据 + 亲自复跑全部门禁与 127.0.0.1:8843 真实 HTTP 驱动；唯一写入为本报告
- 任务书：`FINAL_AUDIT_BRIEF.md`（§0–§4）

---

## 0. 最终结论与计数

# 结论：PASS-WITH-NITS

| 级别 | 数量 | 分布 |
|---|---:|---|
| Blocker | **0** | — |
| Major | **0** | — |
| Minor | **4** | **全部位于尚未提交的 `OVERNIGHT_REPORT.md` 草稿**（M1–M4，均为计数/口径笔误，无产品影响） |
| Nit | **5** | N1–N5（1 项在 OVERNIGHT 措辞、1 项在 HANDOFF 历史状态句、1 项为任务书自身误数更正、2 项可复现性/口径观察） |

**分层判定**：

1. **已提交内容（HEAD `276617e`，含全部产品代码、测试、`docs/` 六份权威文档、`audit/` 全部报告与证据）：PASS**——0 Blocker / 0 Major / 0 Minor。必跑门禁全部亲自复跑通过，HTTP 契约、安全头、架构红线、Rust 双门与两处在提交前复核修订、Linux 证据、git 卫生均与文档一致。
2. **含未跟踪 `OVERNIGHT_REPORT.md` 的完整交付包：PASS-WITH-NITS**——4 个 Minor 均在该草稿，建议编排者在回填 §4.4、提交前一并修正（本报告 §10 给出 file:line 与建议改法）。
3. **Phase2 范围（crypto 安全整改波 → 五视角投影波 → Rust 受控试点波 + 双平台回归）验收通过，可收尾提交。** 任务书未定义 Phase3（crypto→perspectives→Rust 之后的下一阶段），本报告不臆造后续门禁。

### 0.1 必跑门禁原始统计（审计员本轮亲自复跑，非转述）

| # | 门禁 | 命令（要点） | 原始结果 | 退出码 |
|---|---|---|---|---:|
| 1 | Python 3.13.0 全量 | `py -3 -B -m unittest discover -s tests -t . -q` | **Ran 503 tests in 17.787s — OK**（恢复 exe 后复跑 18.030s 同样 OK） | 0 |
| 2 | PATH `python` 3.13.16 第 1 轮 | `python -B -m unittest discover -s tests -t . -q` | **Ran 503 tests in 15.858s — OK** | 0 |
| 2 | PATH `python` 3.13.16 第 2 轮 | 同上 | **Ran 503 tests in 15.941s — OK**；无 WinError 10053 / ConnectionReset / RST | 0 |
| 3 | 无 Rust 二进制回退 | 临时改名 `toolbox-native.exe` → `.hidden`（`try/finally` 保证恢复）后 `py -3` 全量 | **Ran 489 tests in 15.474s — OK (skipped=3)**；恢复后 399,360B 复核，503 复绿 | 0 |
| 4 | Rust 两测试模块 | `py -3 -B -m unittest tests.test_native_parity tests.test_http_native -v` | **Ran 43 tests in 4.655s — OK** | 0 |
| 5 | Node 前端 | `node --test tests/js`（v22.23.2） | **# tests 28 / # pass 28 / # fail 0 / # skipped 0** | 0 |
| 6 | i18n | 加载 `toolbox/locales/{zh-CN,en}.json` | 各 **304** 叶子键；`tests/test_i18n.py` parity 随全量通过 | 0 |
| 7 | 注册表 | `build_registry()` 实载 | **59 工具 / 10 组**：encoding 11、hash 9、crypto 6、numeric 4、text 7、format 3、time 4、network 5、interpreter 4、misc 6 | — |
| 8 | 8843 真实 HTTP | 显式 Python313 解释器起服务 + `http.client` 驱动（20 项断言） | **19 PASS / 1 项审计驱动自身误判**（favicon 的 SVG 命名空间 URI 被误当成外链，详见 §3.6）；早前同会话约 85 项驱动全量通过 | — |

> 说明：`py -3` 解析为 `C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`（3.13.0）；PATH `python` 为 Doubao 沙箱 3.13.16，与任务书一致。

---

## 1. 审计范围、方法与纪律执行

### 1.1 范围

- 已提交内容：`9d753a6..276617e` 全部 13 个提交（含 Phase1 返工 `afc1ba4`、crypto 两波 `7233436/7e08e0f/8dc9c0d/3de3aae`、视角波 `d6c6a09/da681ac`、Rust 波 `7ccfabb`、`6a4a632`、Linux 证据 `276617e`）。
- 未跟踪文件：`OVERNIGHT_REPORT.md`（编排者撰写中，已按补充指令全文纳入 §4.2 核对；其 §4.4 为预留占位，按要求**不计缺陷**）。
- 重点：任务书 §1 六项必跑门禁、§2 文档计数/提交链/架构红线/Rust 桥与 sidecar/Linux 证据/文档可复现、§3 已接受项不重复上报。

### 1.2 方法

1. 全量复跑双解释器、无二进制回退、node、i18n、注册表、Rust 专项模块；
2. 自写 `http.client` 驱动（stdin here-string，**未落盘任何项目内脚本**）对 127.0.0.1:8843 做真实 HTTP 契约/安全头/错误码/视角/静态资源/native 过桥验证；
3. AST 扫描第三方 import、正则扫描危险调用、AST 清点测试类方法数、`objdump -p` 清点导入表、JSON 基准逐数字对账；
4. 逐份通读 `ARCH.md`、`HANDOFF.md`、`README.md`、`docs/PERSPECTIVES.md`、`docs/CRYPTO.md`、`docs/RUST_PLAN.md`、`OVERNIGHT_REPORT.md` 及五份 Phase2 审计报告结论；
5. `git log/show/ls-tree/diff/status/ls-files/remote` 等只读 git 命令；未执行任何 `add/commit/push/checkout/reset`。

### 1.3 纪律确认（详见 §12）

- 自测端口仅用 **8843**，两次启动均 `taskkill /PID <pid> /T /F` 回收进程树；结束后 8843 无监听、无 `toolbox-native.exe` 孤儿。
- **8765 / PID 1888 = `wslrelay.exe` 审计前后均存活且为 LISTEN owner**，全程未触碰（§12.2）。
- 未删除/移动/重建 `toolbox/native/target/.../toolbox-native.exe`；唯一一次改名发生在任务书授权的回退测试内，`try/finally` 恢复，字节数 399,360 复核一致。
- 未修改任何产品代码、测试或既有文档；唯一写入为本报告。`%TEMP%\final-*` 本轮日志/pid 已全部删除（剩余 0 个）。

---

## 2. 必跑门禁与测试构成核对

### 2.1 503 = 460 + 43 的构成自洽

`ARCH.md:410`、`HANDOFF.md:10`、`docs/RUST_PLAN.md:417`、`OVERNIGHT_REPORT.md:14,20,110` 对构成的表述一致，且与 AST 清点/实跑相符：

- `tests/test_native_parity.py` 共 **34** 个测试方法：`BridgeLifecycleTests` 12 + `ThresholdRoutingTests` 13（含 `test_core_does_not_import_native_bridge`、`test_tool_count_unchanged`）+ `RealNativeParityTests` 5 + `RealSidecarStreamingTests` 4。
- `tests/test_http_native.py` 共 **9** 个收集用例：`_HttpNativeMixin` 4 个方法被 `NativeDisabledHttpTests`（自有 0）与 `NativeEnabledHttpTests`（自有 1）继承，收集为 4+5=9。
- 三类真实二进制测试（5+4+5=14 个方法）在 `setUpClass` 类级 skip：unittest 计 `skipped=3`（类数），类内 14 方法不执行、不计入 Ran，故 $503-14=489$，与移走 exe 实测 `Ran 489 ... (skipped=3)` 完全自洽。
- `7ccfabb` 仅新增 `tests/test_native_parity.py`、`tests/test_http_native.py` 两个测试文件，**未修改任何既有测试**（`git show --stat 7ccfabb` 中测试文件仅这两个新增；`ARCH.md:410` 声明属实）。

### 2.2 node 28 构成

`node --test tests/js` 实测 28/28；`ARCH.md:410` 与 `HANDOFF.md:94` 的分项为 jsonloss 13 + app_filter 4 + app_profiles 5 + secret_clear 6 = 28，与各文件 `test(` 计数一致（13/4/5/6）。

### 2.3 i18n 304

`toolbox/locales/zh-CN.json`、`en.json` 均为扁平字典各 **304** 个叶子键；`tests/test_i18n.py:19-29` 强制键集合相等、非空、占位符集合一致，`:31-39` 另强制组名/选项标签无 fallback，parity 随全量通过。Rust 波零新增用户可见文案（`RUST_PLAN.md:421` 与实测一致）。

### 2.4 注册表 59/10 与分组计数

实载分组计数 `{encoding:11, hash:9, crypto:6, numeric:4, text:7, format:3, time:4, network:5, interpreter:4, misc:6}`，合计 59；组 id 为单数 `format`（目录名 `formats/`），与 `ARCH.md:3` 一致。

---

## 3. 8843 真实 HTTP 契约与安全回归（亲自驱动）

服务命令（显式解释器、`-B`、仅回环、`--no-browser`）：

```powershell
& "C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe" -B -m toolbox --port 8843 --no-browser
```

### 3.1 `/api/tools` 与 `/api/profiles`

- `GET /api/tools` → **200**，裸数组 **59** 项；每项键集合恰为
  `{id, group, group_name, name, params, name_zh, name_en}` 共 **7 键**，无 `native` 字段；顺序与注册表一致。
- `GET /api/profiles` → **200**，裸数组 **5** 项，顺序 `general, student, frontend, ops, security`；每项恰 **7 字段**（`id/order/default/name_zh/name_en/description_zh/description_en`）；仅 `general` 的 `default=true`，`order` 为 0/10/20/30/40 唯一递增。

### 3.2 catalog 与五视角

- `GET /api/catalog?profile=security` → 顶层恰 **5 键** `{profile, groups, hidden, all, quick}`；`profile` 是 **9 键对象**（非 id 字符串，符合 `ARCH.md:364`）；`groups` 8 个、每个恰 **6 键** `{id,name,collapsed,badge,icon,tools}`；`all` 59 项与 `/api/tools` 同构同序；`hidden` 1。
- 另测 `frontend` 9 组/54 分配/5 hidden、`ops` 10 组/53/6、`student` 8 组/59/0 hidden；`all` 均为 59。
- 离线直接加载 4 个视角 JSON 复核 hidden 与折叠组（与 `docs/PERSPECTIVES.md:29-33` 表格逐项一致）：

| 视角 | hidden 实测 | 折叠组（成员数） | 文档表 |
|---|---|---|---|
| student | `[]`（0） | 无 | 一致（红线全展开） |
| frontend | morse、rot13、brainfuck、lisp、stack_vm（5） | `fe-advanced`（21） | 一致 |
| ops | 上述 5 个 + `misc.color`（6） | `ops-advanced`（12） | 一致 |
| security | `misc.color`（1） | `sec-advanced`（19） | 一致 |

- `quick` 实测 10/6/6/6/8（general 代码生成 10，其余 6/6/6/8），与 `OVERNIGHT_REPORT.md:169-173`、`PERSPECTIVES.md:29-33` 一致。

### 3.3 安全响应头与 CSP（逐字）

`GET /`、`GET /api/tools`、`GET /nope-404`（错误响应）均返回：

```text
Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Server: Toolbox
Referrer-Policy: no-referrer
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
Cache-Control: no-store
Content-Language: zh-CN
```

- CSP 与 `ARCH.md`/`README.md:304`/`OVERNIGHT_REPORT.md:123` 规定**逐字一致**，**不含 `object-src`**（编排者裁定「CSP 不动、仅加两个头」得到遵守；`object-src` 回退 `default-src 'self'`，当前无插件/对象资源）。
- `Server` 固定 `Toolbox`，不暴露 Python 版本。

### 3.4 请求校验、错误码与来源校验

- 中文 base64 编码 `你好` → 200，成功信封为 `{"ok": true, "result": "5L2g5aW9"}`（`toolbox/web/server.py:200-201`：成功字段名是 **`result`**；错误信封 `{"ok":false,"error":{code,message,details?}}`，`server.py:112`）。
- 顶层 `"profile":"student"` 随 `/api/run` 提交 → **200 被忽略**；`args.profile` → **400 `unknown_parameter`**；未知工具 → **404 `unknown_tool`**；错误 `Content-Type: text/plain` → **400**。
- `Host: other.invalid` → **403**；`Origin: null` → **403**；同源 `Origin: http://127.0.0.1:8843` → **200**。
- 1 MiB + 4096 字节 body → **413 `request_too_large`**（有界排空后返回，服务存活）；常量 `MAX_BODY=1024*1024`、`DRAIN_LIMIT=MAX_BODY+256*1024`、`DRAIN_CHUNK=64*1024`（`server.py:23-29`），与 `ARCH.md:352`、`OVERNIGHT_REPORT.md:133` 一致。
- `GET /?profile=bogus` → **400 `text/html`** 双语错误页（含本地化标记），不静默回退；`/api/catalog?profile=bogus` 走 JSON 400 `invalid_profile`（早前同会话驱动验证）。

### 3.5 Rust 过桥的真实 HTTP 证据

- 服务 stderr 启动行：`[native] enabled: ...\toolbox-native.exe (toolbox-native 0.1.0 rustc 1.101.0 target x86_64-pc-windows-gnu)`。
- 以默认 `step_limit=100000`（`toolbox/tools/interpreter/stack_vm.py:188` 默认值；门 `:165` 为 `step_limit >= NATIVE_MIN_STEPS or len(program) >= NATIVE_MIN_PROGRAM_CHARS`）调用 5 条小程序，输出 `3\n` 正确，stderr 出现 `[native] interpreter.stack_vm ok in 9.5ms`，证明默认参数下真实过桥且结果与 Python 权威一致；`taskkill /T` 后无 `toolbox-native.exe` 孤儿。

### 3.6 静态资源与一个审计驱动误判（非产品缺陷）

- `GET /static/favicon.svg` → 200、`image/svg+xml`（早前驱动实测）；磁盘文件 293B，首字节为 `<svg xmlns="http://www.w3.org/2000/svg" ...>`，**无 `xlink:href`/`@import`/`url()`/外部资源**；其中 `http://www.w3.org/2000/svg` 是 XML 命名空间标识符（不会发起网络请求）。本轮驱动误把该命名空间 URI 当作外链导致 1 项 FAIL，经磁盘复核为**驱动断言过严，产品无问题**。
- 三处一致性：文件 `toolbox/web/static/favicon.svg`、模板 `toolbox/web/templates/index.html:7`（`<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">`）、静态表 `toolbox/web/server.py:35`，均为本地路径。

---

## 4. 文档数字一致性核对

### 4.1 已提交权威文档（全部一致或属明确标注的历史口径）

| 文档 | 核对点 | 实测/命令证据 | 结论 |
|---|---|---|---|
| `ARCH.md` | `:3` 59 工具+10 组计数；`:68` student 8 组 59 无 hidden/折叠；`:329/:332` catalog 契约；`:352` 413 排空常量；`:360/:364` 视角 59/order/9 键 profile/6 键 group；`:372` native 边界与守卫；`:380` 399,360B≈390KiB；`:410` 503=460+43、489 skip3/14 方法、node 28 分项、i18n 304 演进 292+12 | 与实跑、AST 清点、JSON 完全一致；测试树列出 30 个 `test_*.py` 与磁盘 30 个**零差异**（脚本比对 missing/extra 均空） | **一致** |
| `HANDOFF.md` | 顶部凌晨⑤ `:3-12`：503/489 skip3/28/304/59/10、399,360B、两修订、8765 存活；凌晨④ `:14,:37,:42` 保留 499/398,336B/skipped=2；凌晨③视角波 `:107,:139-156` 460/26/304；crypto 波 `:196,:268,:299` 416/21/292、337/20/273；Phase1 `:359,:370-385,:441-443` 281/283/258/15 | 凌晨⑤为当前态且数字全部正确；`:5` 明确横幅「凌晨④的 499/398,336B 等为实现 Agent 交付时的历史数字，以本小节为准」；其余历史小节标题均带「历史小节，最新状态见顶部」（如 `:107,:196,:299,:359`） | **合规**（仅 N2 一处提交前状态句措辞，见 §10） |
| `README.md` | `:8,:17` 59/10；`:18` 5 视角；`:57,:60,:77-88,:104` 端口全部 **8799**（全文 grep 无其他端口）；`:109` 工具清单；`:247,:262` native 小节（59 不变、双门 16KiB/20,000 cells、VM 100000/16KiB、3–48× 注明机器相关）；`:304` CSP 四条逐字+安全头；工具表 59 行与注册表 **ID 集合与顺序完全一致**（脚本比对 missing/extra/order 均空） | 无硬编码测试总数（不存在陈旧 503/489/416 等当前态数字）；CSP 与实测逐字一致 | **一致** |
| `docs/PERSPECTIVES.md` | `:29-33` 五视角总览（general 10/59/0/10、student 8/59/0/6、frontend 9/54+5/6、ops 10/53+6/6、security 8/58+1/8，折叠组 21/12/19）；`:30` student 红线全展开；`:328` ProfileHttpTests 14；`:341` node 28 分项；`:342` 304=292+12；`:384` 三轮复审 0B/0M/0Minor/2Nit | 与 JSON 实测、node 实跑、`phase2-perspectives-crossplatform-rereview.md:27,35` 最终计数一致 | **一致** |
| `docs/CRYPTO.md` | `:3` 6 工具；`:469` 词典 273→292（波次口径）；`:475` 「整改波后测试规模（2026-12-28 实测）」Python **416**/node **21**；`:481-490` 分文件用例表与命令 | 416/21 是 crypto 整改波时点数字，小节标题明确限定「整改波后」，非宣称最终全局值；后续视角波 460、Rust 波 503 由 ARCH/HANDOFF/OVERNIGHT 承接 | **合规（波次时点口径）** |
| `docs/RUST_PLAN.md` | `:81-93` 基准表（0.644/0.431/1.49×、158.122/13.969/11.32×、44359.963/3158.888/14.04×、0.030/0.175/0.17×、193.373/3.967/48.75×、1765.292/36.515/48.34×、握手 7.243ms）；`:100,:345` 399,360/390.0KiB 与首次 398,336/389.0KiB；`:360-371` 导入表清单（**恰列 8 个** `api-ms-win-crt-*`，未写错误总数）；`:417-421` 503/489/28/304；`:423-430` §8.4 两修订与「基准生成于修订前」声明 | 与 `benchmarks/results/*.json`、objdump、实跑逐项吻合（§7.4） | **一致** |

### 4.2 `OVERNIGHT_REPORT.md`（未跟踪草稿，已全文核对，360 行）

**核对一致的关键事实（节选，均有实测支撑）**：

- `:5,:14,:18-28` HEAD、59/10/5、503×双解释器、489 skip3、node28、Linux 489/28/32、i18n304、7 键/7 字段/6 键契约；
- `:38-53` 提交时间线 13 笔与 `git log --oneline -13` 完全一致；`:53` 累计 **301 files, +33,428/−178** 与 `git diff --shortstat 9d753a6 HEAD` 逐字一致；跟踪 **399** 文件与 `git ls-files` 一致；
- `:66,:335-338` 证据目录文件数 39/75/87/3 与磁盘一致；8 份阶段报告清单与 `audit/` 目录一致；
- `:110` 测试数演进 258/11→283/15→416/21→460/28→503/28，与 HANDOFF 各历史小节、ARCH:410 一致；
- `:114` Linux 归档 sha256 `6f3c92b2…1cb2ee` 与 `linux-evidence-6a4a632.log` 记录一致（6,464,022B 为该日志记载的归档大小）；
- `:123-125` CSP 逐字、安全头、1MiB/排空常量、架构守卫双测试，均与实测/源码一致；
- `:133` `DRAIN_LIMIT=MAX_BODY+256KiB`、`DRAIN_CHUNK=64KiB` 与 `server.py:23-29` 一致；
- `:143` 视角三轮复审「0B/0M/0Minor，仅 2 Nit」与 `phase2-perspectives-crossplatform-rereview.md:27,35` 一致；
- `:169-173` 五视角规模表与 JSON 实测一致（仅 `:170` 定位语有 M4 问题）；
- `:198-212` 性能表、双门阈值、形态矩阵数字与 JSON/RUST_PLAN §3 一致；`:205` 「3–48× 仅本机实测区间，不是对外承诺」措辞合规；
- `:216` rustc 1.101.0 (4fe83d837 2026-12-22) 与 `rustc +stable-x86_64-pc-windows-gnu --version` 一致；
- `:224,:235` 399,360B、+1024B 与文件实测（399,360B，mtime 2026-12-28 05:50:46）一致；
- `:326` 电源 AC 待机/休眠索引均 `0x00000000`，与本轮 `powercfg /q` 实测一致（未做任何电源修改）；
- `:327` 8765/PID 1888/wslrelay/2026-12-27 15:11 启动与本轮核查一致；
- `:341` `screenshots/` 9 张与磁盘一致，且相对 `9d753a6` 无修改。

**发现的问题（4 Minor + 2 Nit，详见 §10 编号 M1–M4、N1、N5）**：`:144`、`:161`、`:162`、`:170`、`:225`。

### 4.3 历史数字横幅合规性（任务书 §2 特别关注）

- `HANDOFF.md:5` 顶部即声明凌晨④的 499/398,336B 为历史数字；凌晨④小节标题（`:14`）与正文 `:37,:42` 保留实现时数字，属**有意历史记录，不判陈旧错误**。
- `HANDOFF.md:107,:196,:299,:359` 各历史波次小节标题均带「历史小节，最新状态见顶部……」横幅，旧值 457/416/337/283/281/258 等均处于明确时间线语境。
- `CRYPTO.md:475` 的 416/21 位于「整改波后测试规模（2026-12-28 实测）」波次小节，非当前态声明，合规。
- `ARCH.md:410` 出现的 460 是「视角波基线」构成本次 503 的分解项，语境明确，非陈旧当前值。

---

## 5. 提交链与交付卫生（git 只读核查）

### 5.1 提交链

`git log --oneline -13` 顶端为 `276617e → 6a4a632 → 7ccfabb → da681ac → d6c6a09 → 3de3aae → 8dc9c0d → 7e08e0f → 7233436 → 0f28e25 → afc1ba4 → 7c55180 → 9d753a6`，与 `OVERNIGHT_REPORT.md:38-52` 时间线（含时间戳 00:15/00:52/01:25/01:53/02:20/04:45/05:55/06:01）一致。

- `git diff --shortstat 9d753a6 HEAD`：**301 files changed, 33,428 insertions(+), 178 deletions(-)**，与 OVERNIGHT:53 逐字一致。
- `6a4a632`：`git ls-tree 6a4a632 start.sh` = **100755**（父提交 `6a4a632~1` 为 100644，同一 blob `8908a5a5…`，仅模式变更），与 OVERNIGHT:48、任务书 §3 一致。
- `7ccfabb`：29 files changed, +5,144/−12；其中测试侧仅新增两个文件（§2.1）。
- `git remote -v`：**空**（未 init remote、未 push，符合裁定）。

### 5.2 工作树与跟踪文件

- 审计开始时 `git status --short` 仅 `?? OVERNIGHT_REPORT.md`；本报告写入后预期为该文件 + `?? audit/phase2-final-consistency-review.md` 两个未跟踪项（与 `OVERNIGHT_REPORT.md:329` 的预期一致）。`git diff --stat`（已跟踪文件）为空。
- `git ls-files` = **399**；禁止项扫描（`__pycache__`、`*.pyc`、`toolbox/native/target/`、`toolbox/native/bin/`、`*.exe/*.dll/*.pdb/*.lib`、`audit/evidence-final/`）命中 **0**。
- `.gitignore` 覆盖 `toolbox/native/target/`、`toolbox/native/bin/`、`benchmarks/.generated/`（`git check-ignore` 此前已验证）；`Cargo.lock`（零依赖仅本包）已入库。
- `git diff --stat 9d753a6 HEAD -- screenshots tests/fixtures` 输出**为空**：`screenshots/`（磁盘 9 个文件）与 `tests/fixtures/` 相对 Phase1 基线零修改，符合「不删旧截图/fixtures」裁定。

### 5.3 端口、进程与受保护进程

- 本轮自测端口 **8843** 结束后无 LISTEN；`8847/8861/8862/8863/8799` 审计时均无监听（与 OVERNIGHT:328 的回收声明一致）。
- 无命令行含 `toolbox` 的 `python.exe` / `toolbox-native.exe` 残留进程。
- **8765 保护确认（审计前、写报告前、收尾各一次）**：

```text
8765 LISTEN owner=1888 name=wslrelay start=2026-12-27 15:11:49
CMD: --mode 2 --vm-id {<VM-GUID>} --handle 2056
```

全程未对该 PID/端口执行任何操作。

---

## 6. 架构红线回归（grep + AST + 抽读 + HTTP）

| 红线 | 方法 | 结果 |
|---|---|---|
| 第三方 import 为 0 | AST 遍历 `toolbox/**/*.py`，对照 `sys.stdlib_module_names`，排除 `toolbox` 自身 | `THIRD_PARTY_IMPORTS: []` |
| 无 eval/exec/pickle/marshal/shell=True/os.system/__import__/importlib | 全量正则扫描 `toolbox/` | 0 命中；仅 3 处 `subprocess`：`_native.py:210`（`subprocess.run` 版本探测）、`_native.py:316`（`subprocess.Popen` 长连接）、`tools/text/regex.py:19`（正则隔离 worker），均为列表 argv、无 `shell=True` |
| `core/` 不依赖 web/perspectives/`_native` | 源码扫描守卫测试 + 本轮 grep | 双守卫真实存在：`tests/test_native_parity.py:374-377` 逐文件断言不含 `_native` 子串；`tests/test_perspectives.py:811-817` 用 import 正则 `^\s*(?:from\|import)\s+.*(?:web\|perspectives)` 扫描 `toolbox/core/*.py`。本轮对 core 目录 grep `web\|perspectives\|_native` 为 0 |
| 前端无 `innerHTML` sink | `tests/test_perspectives.py:781` `assertNotRegex(js, r"\.innerHTML\b")`；本轮 grep `app.js` 无 `.innerHTML` | 通过 |
| 无 sessionStorage；localStorage 仅 profile 白名单 | `test_perspectives.py:785-787`（无 `sessionStorage[.`、`localStorage.setItem(` 仅 1 处且在 `remember` 封装内）；本轮枚举实际键：`toolbox.profile`、`toolbox.theme`、`toolbox.lang`（`app.js:17` 语言键变量）。profile 读取经 `resolveInitialProfile`（`app.js:339-345`）对照下拉 `available` 白名单：URL 合法优先 → 存储合法次之 → `general` 兜底 → 首个选项；非法存储值回退 general |
| 视角切换竞态 | `app.js:530-561`：新请求先 `profileController?.abort()`（:532），响应后 `if (controller.signal.aborted) return`（:546），`AbortError` 静默（:554），`finally` 仅在未中止时恢复下拉（:559）；提交表单另有独立 `AbortController`（:309）且提交期间 `run.disabled` 防重入（:299） |
| `/api/run` 请求体仅 tool/args | `app.js:318` `JSON.stringify({tool: active.dataset.tool, args})`；守卫测试 `test_perspectives.py:789` 锁定；顶层 profile 忽略、`args.profile` 400 已 HTTP 实测（§3.4） |
| 无请求体/secret 日志 | 服务端不记录 body（`ARCH.md:352` 声明，代码路径为内存读取+信封响应）；桥 stderr 仅 `[native] <tool> ok in <ms>`/业务错误码（§3.5 实测），不含参数；`_native.py` argv 列表传参、`stderr=DEVNULL`（服务端侧） |
| HTTP 信封未改 | 成功 `{ok:true,result}`（`server.py:200-201`）、错误 `{ok:false,error}`（`:112`）；`/api/tools` 仍 7 键且无 native 字段（§3.1） |
| 默认回环不变 | README 全部示例与启动默认 `--host 127.0.0.1`；8843 仅绑定回环；Host 伪造 403（§3.4） |
| CSP/安全头未被改成含 object-src 新版本 | 本轮 HTTP 实测逐字一致（§3.3），与 ARCH/README 相同 |

> 观察（不计缺陷）：`test_core_does_not_import_native_bridge` 用裸子串匹配（注释提及也会失败，偏严格），而 web/perspectives 守卫用 import 正则（注释允许），两者严格度不完全一致；且正则守卫不能识别 `importlib.import_module("toolbox.web")` 这类动态导入，但 `importlib` 已被全仓扫描确认不存在。属可接受的轻量守卫，建议未来统一为 AST 导入扫描（Nit 级增强，不阻塞）。

---

## 7. Rust 桥与 sidecar 专项

### 7.1 桥接实现（`toolbox/tools/_native.py`，本轮抽读+测试+HTTP 三重确认）

- 二进制发现顺序：`TOOLBOX_NATIVE_BIN` → `native/bin/<triple>/` → `native/target/<triple>/release/` → `native/target/release/` → PATH；显式指定但文件不存在时直接判定不可用、**不回退候选路径**（seam 语义，`test_native_parity.py:186-192` 等锁定）。
- 单例长连接：后台读线程 + `queue.Queue` + `RLock` 按请求 id 配对；`subprocess.Popen` 列表 argv、无 `shell=True`（`:316`），`stderr=DEVNULL`；超时钳制 1–60s（默认 5s），超时 `kill()+wait()` 并熔断；`atexit` 回收；16 MiB 请求行上限与 Rust 侧一致。
- 错误码白名单：`stack_vm.py:17-31` 恰 13 个 VM 业务码；未知码/坏行/非法响应/崩溃均静默回退 Python 权威实现，不伪装成功。
- 已接受观察（任务书 §3，不重复上报）：`json.dumps(..., allow_nan=False)` 位于 try 块外（参数已经 registry 校验与严格 JSON 解析，实际不可达）；成功 `data` 仅做 JSON 可序列化校验，业务形状由 registry `valid_result` 兜底。

### 7.2 双门路由（阈值与代码一致）

- `text.diff`：`NATIVE_MIN_TOTAL_CHARS = 16*1024`（按 Python `len(str)` 的 **Unicode 码点**，非 UTF-8 字节）**AND** `NATIVE_MIN_LCS_CELLS = 20_000`（共享行集合过滤 + 公共前后缀裁剪后的中段行数乘积，`_middle_cells()` 仅用于路由估算）；门未过时复用 `_prepare` 预处理，不重复 split。形态矩阵证明第二道门必要：前缀主导输入 cells=0 留 Python，硬形态 cells≥70,740（相对阈值 3.5× 余量）才过桥。
- `interpreter.stack_vm`：`step_limit >= 100_000` **OR** `len(program) >= 16 KiB`（`stack_vm.py:165`）；参数默认 `step_limit=100000`（`:188`），故默认调用即过桥，高 cap 小工作量代理开销实测仅 +0.059–0.087ms（§7.4）。

### 7.3 两处在提交前复核修订（已核实代码与测试）

1. **流式分块缺陷（潜在，生产桥不可达）**：`toolbox/native/src/main.rs:117-187` 的 `BoundedLineReader` 现基于 `std::io::BufReader`（`:120-127`，8192 容量），`fill_buf()`（`:144`）取块后只 `consume(consume_len)` 到当前 `\n`（`:161,:175`），块内余量保留；无换行时继续 `fill_buf`（`:184`）；超 16MiB 行丢弃语义保留。`RealSidecarStreamingTests` 4 方法锁定合并写两行、一行拆两写、超限行后紧跟合法行、错误 field 形状（`RUST_PLAN.md:402-407`）。
2. **错误信封形状**：`toolbox/native/src/vm.rs:90` 为 `error("vm_instruction_limit", None)`（无 `field`，与 Python 权威一致）；正对照 `vm.rs:176` 附近 `interpreter_step_limit` 仍携带 `field`（`Some(step_limit.to_string())`），由同一流式测试的第 4 例锁定。
- `catch_unwind` 隔离 panic 为 `internal_error`；`Cargo.toml` 无任何 `[dependencies]`（零第三方 crate），`panic="unwind"` 保留。

### 7.4 构建产物、导入表与基准抽验

**产物**：`toolbox/native/target/x86_64-pc-windows-gnu/release/toolbox-native.exe` = **399,360 字节（390.0 KiB）**，mtime 2026-12-28 05:50:46，`--version` 为 `toolbox-native 0.1.0 rustc 1.101.0 target x86_64-pc-windows-gnu`（HTTP 启动 stderr 实测）。

**导入表（本轮用 `D:\mingw64\bin\objdump.exe -p` 亲测，权威计数）**：共 **12 个 DLL Name**：

```text
KERNEL32.dll
ntdll.dll
bcryptprimitives.dll
api-ms-win-crt-environment-l1-1-0.dll
api-ms-win-crt-heap-l1-1-0.dll
api-ms-win-crt-locale-l1-1-0.dll
api-ms-win-crt-math-l1-1-0.dll
api-ms-win-crt-private-l1-1-0.dll
api-ms-win-crt-runtime-l1-1-0.dll
api-ms-win-crt-stdio-l1-1-0.dll
api-ms-win-crt-string-l1-1-0.dll
api-ms-win-core-synch-l1-2-0.dll
```

即 **8 个** `api-ms-win-crt-*` UCRT API set + 1 个 `api-ms-win-core-synch-*` + 3 个系统核心 DLL；无 `libgcc_s_seh-1.dll`、`libwinpthread-1.dll`、`libstdc++-6.dll`。`Delay Import Directory` 仅含 CLR Runtime Header / Reserved 占位项，无额外延迟导入 DLL。`docs/RUST_PLAN.md:360-367` 清单与本结果逐行一致；`ARCH.md:380` 仅作「系统 UCRT API set」概称。**注意：任务书 `FINAL_AUDIT_BRIEF.md:37` 与 `OVERNIGHT_REPORT.md:225` 所写「10 个 `api-ms-win-crt-*`」与实测不符（实为 8 个；若把 `api-ms-win-core-synch` 计入则 UCRT+同步共 9 个，仍非 10），见 M1/N3。**

**基准 JSON 逐项抽验（`benchmarks/results/` 8 份产物，均为修订前生成，`RUST_PLAN.md:430` 已声明修订不触热循环）**：

| 档位 | JSON 实测（py3130 中位 ms） | 文档值 | 结论 |
|---|---|---|---|
| diff small 5,873B/180 行/98 changes | py 0.644 / nat 0.431 = 1.49× | `RUST_PLAN:81`、OVERNIGHT:198 | 一致 |
| diff medium 77,612B/2,400 行/1,300 changes | 158.122 / 13.969 = 11.32× | `:82`、OVERNIGHT:199 | 一致 |
| diff large 1,229,881B/38,000 行/20,539 changes | 44,359.963 / 3,158.888 = 14.04× | `:83`、OVERNIGHT:200 | 一致 |
| vm 45 步 | 0.030 / 0.175 = 0.17×（负向，桥地板） | `:91`、OVERNIGHT:201 | 一致 |
| vm 1,000,002 步 | 193.373 / 3.967 = 48.75× | `:92`、OVERNIGHT:202 | 一致 |
| vm 9,500,002 步 | 1,765.292 / 36.515 = 48.34× | `:93`、OVERNIGHT:203 | 一致 |
| 握手 `--version` | 中位 7.243ms（min 6.732） | `:99`、OVERNIGHT:205 | 一致 |
| 阈值探针 16KiB 档 | 14,842 码点 / 17,558B / 70,740 cells / 4.49× | `:112`、OVERNIGHT:212 | 一致 |
| 阈值探针 32KiB 档 | 29,479 码点 / 282,924 cells / 8.32× | `:113`、OVERNIGHT:212 | 一致 |
| 形态矩阵 | prefix-heavy 32K 0.27×、128K 0.26×；mixed16 4.64×、mixed32 7.59×、long-prefix 2.97× | `:119-123`、OVERNIGHT:210 | 一致 |
| VM 满负荷 | 100k 37.07×、200k 42.22×；cap_proxy +0.059/+0.087ms | `:133-134`、OVERNIGHT:211 | 一致 |

- 8 份结果文件：`benchmark-py3130.json/.md`、`benchmark-py31316.json/.md`、`threshold-probe-py3130.json/.md`、`threshold-probe-py31316.json/.md`。
- 口径观察 N5：`benchmark-py31316.json` 仅 6 行 Python 列（`parity=[]`、`handshake=null`），3.13.16 的 native 复跑数据在 `threshold-probe-py31316.json`；`RUST_PLAN.md` §3 基准表全部标注 py3130，未对 31316 主基准声称 native 加速比，无夸大，仅提示读者注意两文件口径。

### 7.5 测试质量抽读（非恒真）

- `test_native_parity.py`：假 sidecar 用 `subprocess` 构造可驱动的对端并断言请求帧/配对/超时/熔断/禁用/坏路径；阈值类用 mock 桥断言「未过门不调用」与「过门调用且使用返回 data」；真实二进制类在无 exe 时 `setUpClass` skip；固定随机种子 `20261228`（`:384`）做 40 组 fuzz，配合 52 组 diff + 30 组 vm 语料做完整 dict parity（`RUST_PLAN.md:396-397`）。
- `test_http_native.py`：禁用态/启用态双类，启用态在同进程内先 `disable()` 取 Python 权威响应再 `reset/enable` 发 HTTP 做逐 dict 对比，且语料同时覆盖门两侧（硬形态过桥、前缀型被结构门拦截）。
- `test_perspectives.py:777-817` 前端契约与 core 依赖方向守卫均为真实源码断言（§6），不是空断言。
- 本轮 `tests.test_native_parity tests.test_http_native` 实跑 **43 tests OK**（§0.1）。

---

## 8. Linux 回归证据核对

`audit/evidence-linux/linux-evidence-6a4a632.log` 关键行与 `OVERNIGHT_REPORT.md:22-26,114-119`、`RUST_PLAN.md` 引用一致：

```text
archive: toolbox-6a4a632.tar.gz sha256=6f3c92b2482793c2142109cbd4c87fc8ba98c69f333d165283f7a11b3d1cb2ee
Ran 489 tests in 11.169s — OK (skipped=3)   # Python 3.10.12
Ran 489 tests in 10.517s — OK (skipped=3)   # Python 3.12.11
# tests 28 / # pass 28 / # skipped 0          # node v22.24.0
==== 32 passed, 0 failed ====                # HTTP 冒烟 8862（./start.sh）
CJK-path /api/tools = 59                     # 工具箱 回归 6a4a632/ 8863
port 8862 closed / port 8863 closed          # 端口已回收
```

- 同目录 `smoke-http-6a4a632.py`（6,880B）本轮 AST 解析通过、可复跑；日志中可见 CSP、安全头、base64、diff/vm Python 回退、`args.profile` 400、未知顶层键 400、顶层 profile 忽略、step_limit 400 且 details 保留等断言。
- 证据目录文件数：`evidence-x` 39（png25/log6/txt5/json3）、`evidence-perspectives` 75（png35/json32/html5/txt3）、`evidence-perspectives-rereview` 87（png40/json47）、`evidence-linux` 3（log2/py1），合计 204 个文件；与 OVERNIGHT:66 的分目录计数一致。
- Linux 无 cargo，验收的是「无 sidecar 时 Python 权威 + 完整回退」，与任务书 §3 裁定一致；`RUST_PLAN.md:434+` 回退矩阵与 §7.4 Linux 自行构建路径齐备。

---

## 9. 审计证据目录与报告索引

`audit/` 现有 8 份阶段报告（与 OVERNIGHT:335-339 一致）：

- Phase1：`phase1-functional-review.md`、`phase1-crossplatform-review.md`、`phase1-consistency-review.md`（81,027B，含 §11 返工复审）
- Crypto：`phase2-crypto-security.md`（53,880B）、`phase2-crypto-functional-review.md`（36,404B）
- Perspectives：`phase2-perspectives-functional-review.md`（34,138B）、`phase2-perspectives-crossplatform-review.md`（41,168B）、`phase2-perspectives-crossplatform-rereview.md`（48,110B）
- 本报告：`phase2-final-consistency-review.md`

---

## 10. 新发现问题清单（分级，含 file:line 与建议）

> 已提交产品代码/测试/权威文档：**无 Blocker/Major/Minor**。以下 M1–M4 均在**未跟踪的 `OVERNIGHT_REPORT.md`**（编排者撰写中，提交前可直接修正）；N1–N5 为 Nit/观察。

### Minor

| ID | 位置 | 问题（实测证据） | 建议改法 |
|---|---|---|---|
| **M1** | `OVERNIGHT_REPORT.md:225` | 称导入表含「**10 个** `api-ms-win-crt-*` UCRT API set」。本轮 `objdump -p` 实测为 **8 个**（另有 1 个 `api-ms-win-core-synch-l1-2-0`，合计 12 个 DLL Name）；`docs/RUST_PLAN.md:360-367` 清单正确列出 8 个，`ARCH.md:380` 未写数量。任务书 `FINAL_AUDIT_BRIEF.md:37` 沿用了同一误数（见 N3） | 改为「8 个 `api-ms-win-crt-*` UCRT API set 与 1 个 `api-ms-win-core-synch-l1-2-0.dll`」 |
| **M2** | `OVERNIGHT_REPORT.md:144` | 称视角证据 162 文件「含真实 Chromium 截图 **80 张**与 JSON 探针 **87 份**」。实测两个视角目录（`evidence-perspectives/` 75 + `evidence-perspectives-rereview/` 87）合计 **PNG 75 张**（35+40）、**JSON 79 份**（32+47），另有 5 HTML + 3 TXT；「87」是 rereview 目录**文件总数**（40 PNG+47 JSON），并非 JSON 数；80 张在任何口径下均不成立（全部四证据目录 PNG 合计 100 张，含 Phase1 的 25 张） | 改为「162 个文件（75+87）：PNG 截图 75 张、JSON 探针 79 份、HTML 5 个、TXT 3 个」 |
| **M3** | `OVERNIGHT_REPORT.md:162` | 隐藏入口清单写「……`interpreter.stack_vm`（frontend/ops）与 `misc.color`（**security**）」，遗漏 **ops 也隐藏 `misc.color`**。实测 `ops.json` hidden 为 6 个 = 5 个玩具 + `misc.color`；`security.json` hidden 为 1 个 `misc.color`；frontend 为 5 个玩具。同文件 `:172` 表格「ops 53/6」本身正确，正文与表格自相矛盾 | 改为「……（frontend/ops）；`misc.color`（ops/security）」 |
| **M4** | `OVERNIGHT_REPORT.md:170` | 五视角表 student 行定位写「教学顺序重组、**进阶折叠**，能力全保留」。实测 student **0 个折叠组**（`student.json` 无 `collapsed:true` 组、hidden=0），且 `docs/PERSPECTIVES.md:30` 明确「无（红线：全显、全展开、无 hidden）」，`ARCH.md:68`、`HANDOFF.md:140` 同口径 | 改为「教学顺序重组、**全展开**，能力全保留（教学红线）」 |

### Nit / 观察

| ID | 位置 | 说明 | 建议 |
|---|---|---|---|
| **N1** | `OVERNIGHT_REPORT.md:161` | 「专业视角默认收起（进阶折叠，非删除）**12 个 ID**」中的 12 是 `docs/FEATURE_TRIAGE.md:17,:117` 的**建议名单**（11 个「进阶-保留」+ `interpreter.stack_vm`），且这 12 个在交付 JSON 中确均处于折叠组；但四个视角实际折叠组共覆盖 **33 个不同 ID**（52 个分组槽位；fe-advanced 21、ops-advanced 12、sec-advanced 19，student 0）。当前措辞易被读成「实际仅折叠这 12 个」 | 注明「triage 建议的 12 个 ID 全部落地；实际折叠组按角色扩展，共覆盖 33 个不同工具 ID」 |
| **N2** | `HANDOFF.md:5` | 顶部凌晨⑤状态行仍写「**Rust 波仍未提交（HEAD=`da681ac`）**，待统一 `feat(native)` 提交」，与当前 HEAD `276617e`（`7ccfabb` 已提交）不符。该小节是带时间戳的历史交接记录，且同段已声明凌晨④数字为历史，但此句描述的是提交前状态，最新顶部小节保留会让只看开头的读者误判仓库状态 | 加「（提交前状态；提交为 `7ccfabb`，后续 `6a4a632/276617e`）」或在顶部补一行最终提交指针 |
| **N3** | `FINAL_AUDIT_BRIEF.md:37`（任务书，非项目交付物） | 「10 个 `api-ms-win-crt-*` UCRT」与 M1 同源误数；以本轮 objdump 实测 **8 个**为准。记录在此供编排者后续任务书模板更正，不计项目缺陷 | 后续简报模板改为 8 |
| **N4** | `HANDOFF.md:7`、`OVERNIGHT_REPORT.md:232` | 编排者独立对拍脚本 `verify_rust.py`/`verify_fallback_child.py` 与新种子 **99173** 未入库（HANDOFF 说明位于编排者工作区）；提交的 parity 测试以固定种子 `20261228` 锁定且 43 用例全绿，功能可复现性不受影响，仅独立复核过程第三方无法原样重放 | 如追求审计闭环，可将独立对拍脚本脱敏后存入 `benchmarks/` 或 `audit/evidence-final/`（非必须） |
| **N5** | `benchmarks/results/benchmark-py31316.json` | 该文件仅 6 行 Python 列（`parity=[]`、`handshake=null`），3.13.16 的 native 复跑数据在 `threshold-probe-py31316.json`；`RUST_PLAN.md` §3 未对 31316 主基准声称 native 加速比，OVERNIGHT:205「复跑结论一致」由探针 JSON + 双解释器门禁支撑，**不构成错误** | 可在 `benchmark-py31316.md` 加一行指引到 threshold-probe 文件，避免读者误以为主基准漏跑 native |

### 已确认接受、不重复上报（任务书 §3）

F5/TOTP 业务失败清密码框（`tests/js/secret_clear.test.mjs` 锁定，`OVERNIGHT_REPORT.md:139` 记录裁定）；浏览器复审 N2 错误页按钮 inline-flex、N3 合成三连 change 重入守卫；低价值工具仅视角内收起/隐藏、未删除；Rust 受控试点（Python 权威、静默回退）；不 init remote/push；不做 sessionStorage 草稿；`start.sh` 模式已在 `6a4a632` 修复为 100755（§5.1 复核）；vm 无 cargo 仅验收 Python 回退；`_native.call` 两处非阻塞观察（json.dumps 在 try 外、data 仅可序列化校验）。

---

## 11. 遗留与待用户拍板

### 11.1 提交前待编排者处理（文档类，不阻塞代码）

1. 修正 `OVERNIGHT_REPORT.md` M1–M4（`:225`、`:144`、`:162`、`:170`），酌情吸收 N1/N5；
2. 回填 `OVERNIGHT_REPORT.md` §4.4（`:150-152` 预留占位，按要求占位本身不计缺陷），结论可引用本报告 §0；
3. 可选：N2 给 `HANDOFF.md:5` 补提交指针、N4 归档独立对拍脚本；
4. 提交时本报告与修正后的 OVERNIGHT 一起入库；提交后 `git status --short` 应恢复为空（OVERNIGHT:329 的预期）。

### 11.2 待用户拍板（沿用 `OVERNIGHT_REPORT.md` §9.2，审计确认仍为开放项）

1. 低价值/玩具工具是否彻底删除或改为默认隐藏（当前仅视角收起/部分隐藏入口，**未删任何工具**）；
2. Rust 推广范围（仅 diff/vm 两试点）与分发是否默认携带 gnu exe；
3. Windows 分发工具链是否安装 VS Build Tools 验证 MSVC 路线（当前仅验证 gnu 静态单文件）；
4. 是否配置 GitHub 等 remote 并推送（仓库内含 audit 截图/报告，公开前建议再做敏感信息扫描；本轮确认无 remote）；
5. 是否做非敏感文本字段的表单草稿恢复（明确不做 secret 草稿）；
6. TOTP 业务失败清框策略 F5 是否改为「仅清 secret、保留 code」（需同步改 node 锁定用例与 `docs/CRYPTO.md`）；
7. 浏览器复审 N2/N3 两个已知 Nit 是否打磨。

### 11.3 本轮未覆盖项（如实声明）

- `audit/evidence-*` 下 100 张 PNG 未逐张视觉复核；浏览器视觉结论以 `phase2-perspectives-crossplatform-rereview.md` 等并行复审报告与证据 JSON 为准，本轮只做文件计数、哈希/目录一致性与 HTTP 契约复核。
- large 档基准（Python 约 44s）本轮未重跑；已逐数字核对 8 份 JSON/MD 与 `RUST_PLAN.md`/OVERNIGHT 表格，且 threshold-probe 与 small/medium 档数据自洽。
- Linux vm 环境本轮未亲自登录复跑；以 `audit/evidence-linux/linux-evidence-6a4a632.log`（含 sha256、双解释器统计、32/32、CJK 路径、端口回收）+ 可复跑 `smoke-http-6a4a632.py` 的静态/AST 核对为证据。
- 真实浏览器人工点击验收仍未做（历史遗留，由 node vm DOM 桩 + HTTP 集成 + 三轮 Chromium 复审覆盖）。
- 任务书未定义 Phase3（crypto→perspectives→Rust 之后）门禁，本报告不代拟后续阶段结论。

---

## 12. 纪律与收尾确认

### 12.1 写入与 git

- 本轮唯一写入：本报告 `audit/phase2-final-consistency-review.md`；未修改产品代码、测试、`docs/`、其他 audit 报告或 `OVERNIGHT_REPORT.md`（M1–M4 仅在本报告中给出建议改法）。
- 未执行任何 `git add/commit/push/checkout/reset`；未触碰 remote（`git remote -v` 为空）。
- 未创建 `audit/evidence-final/`（无新增证据文件需求；HTTP 驱动全程 stdin here-string，未在项目内落盘脚本）。

### 12.2 端口与受保护进程

- 8843 两次启动（PID 14596 等）均 `taskkill /PID <pid> /T /F` 回收，结束后 `Get-NetTCPConnection -LocalPort 8843 -State Listen` 为 False，`Get-Process toolbox-native` 计数 0；8847/8861/8862/8863/8799 均无监听。
- **8765/PID 1888（`wslrelay.exe --mode 2 --vm-id {<VM-GUID>}`，2026-12-27 15:11:49 启动）审计前、写报告前、收尾三次确认均为 127.0.0.1:8765 LISTEN owner=1888，全程未触碰。**

### 12.3 临时文件与二进制

- `%TEMP%\final-*`（gate/pypath/nonative/native-tests/8843 日志与 pid 共 13 个）已全部删除，复查剩余 0。
- `toolbox-native.exe` 未被删除/重建；回退测试中的临时改名已在 `finally` 内恢复，恢复后字节数 399,360、mtime 保持 2026-12-28 05:50:46，随后 503 全量复绿。
- 非本会话遗留（`audit_probe_*`、`toolbox-rereview*`、`rust-probe-toolbox*`、GUID 名临时目录等）原样保留，未删除。

---

## 13. 审计结论复述

- **最终结论：PASS-WITH-NITS（0 Blocker / 0 Major / 4 Minor / 5 Nit）。**
- 已提交基线 `276617e` 本身 **PASS**；4 个 Minor 全部是未提交 `OVERNIGHT_REPORT.md` 的计数/口径笔误（M1 UCRT 8 非 10；M2 截图 75/JSON 79 非 80/87；M3 ops 也隐藏 misc.color；M4 student 全展开而非「进阶折叠」），修正并回填 §4.4 后即可随本报告提交。
- 必跑门禁：**503 Python OK（py3.13.0 与 PATH python 3.13.16 多轮）、489 OK skipped=3（移走 exe）、node 28/28、i18n 304/304、59 工具/10 组/5 视角**；8843 真实 HTTP 契约与安全头全部符合；Rust 双门、两处在提交前复核修订、导入表与基准、Linux 32/32 证据均核对无误。
- Phase2（crypto → perspectives → Rust）三波范围达到收尾标准，可提交；后续阶段待编排者/用户定义。

---

## 14. 返工修正复核补记（2026-12-28 早）

> 本节为编排者两轮修正后的**最终只读复核**记录：未重跑测试、未启动服务、未执行任何 git 写操作；复核手段为重新通读 `OVERNIGHT_REPORT.md`（当前 371 行）、`HANDOFF.md` 顶部与凌晨④段、`FINAL_AUDIT_BRIEF.md:37`，并以只读方式复算视角 JSON（折叠并集/隐藏计数）、读取 `benchmarks/results/benchmark-py31316.json` 原始行、核对 `git ls-files`/`git status` 与端口。本节是本审计报告唯一的追加写入。

### 14.1 第一轮修正（M1–M4、N1/N2/N5、N3）闭合确认

| 项 | 修正后位置（当前行号） | 复核证据 | 结论 |
|---|---|---|---|
| M1 UCRT 数量 | `OVERNIGHT_REPORT.md:236`（§6.4） | 现写「共 12 个导入 DLL：3 个系统核心（KERNEL32/ntdll/bcryptprimitives）+ **8 个** `api-ms-win-crt-*`（environment/heap/locale/math/private/runtime/stdio/string）+ 1 个 `api-ms-win-core-synch-l1-2-0`」，与本报告 §7.4 的 objdump 清单数量与 8 个名字逐一对齐；完整 `-l1-1-0.dll` 文件名另见 `docs/RUST_PLAN.md:354-372`（§7.3） | **闭合** |
| M2 证据计数 | `OVERNIGHT_REPORT.md:145`（§4.3） | 「162 文件（75+87）：PNG 75（35+40）、JSON 79（32+47）、HTML 5、TXT 3；87 是复审目录总数（40 PNG+47 JSON）」；75+79+5+3=162、35+40=75、32+47=79 自洽 | **闭合** |
| M3 ops 隐藏 misc.color | `OVERNIGHT_REPORT.md:173`（§5.1）；表格 `:182-184` | 「5 个玩具（frontend/ops）+ `misc.color`（**ops 与 security**）；frontend 5 / ops 6 / security 1」。复核员本轮重新解析四个视角 JSON：hidden 实测 student 0、frontend 5（morse/rot13/brainfuck/lisp/stack_vm）、ops 6（同 5 + misc.color）、security 1（misc.color），逐字一致 | **闭合** |
| M4 student 全展开 | `OVERNIGHT_REPORT.md:181`（§5.2 表）；佐证 `:173` | student 行改为「8 组全展开（0 折叠/0 隐藏），能力全保留（教学红线）」；JSON 实测 collapsed=[]、hidden=[]，与 `docs/PERSPECTIVES.md:30`、`ARCH.md:68` 一致 | **闭合** |
| N1 折叠口径 | `OVERNIGHT_REPORT.md:172`（§5.1）；处置说明 `:157`（§4.4） | 补注 triage 12 ID 全部入折叠组、实际并集 **33 个不同 ID / 52 槽位（21/12/19，student 0）**。复核员独立复算：槽位 21+12+19+0=**52**、并集 distinct=**33**；12 个 ID 全部在并集内（missing=[]），名单与 `docs/FEATURE_TRIAGE.md:17`、`:118`（11 进阶 + stack_vm）一致 | **闭合** |
| N2 HANDOFF 状态句 | `HANDOFF.md:5`；处置说明 `OVERNIGHT_REPORT.md:158` | 已补「Rust 波已提交 `7ccfabb`，其后 `6a4a632`/`276617e`；最终审计 PASS-WITH-NITS（0 Blocker/Major）」，并明示原「未提交 da681ac」为提交前历史状态。`git diff -- HANDOFF.md` 证实仅 1 行变更（1 insertion/1 deletion，单个 hunk） | **闭合** |
| N3 任务书误数 | `FINAL_AUDIT_BRIEF.md:37`（编排者工作区，不入库） | 已改为「共 12 个 DLL：3 核心 + **8 个** api-ms-win-crt-* + api-ms-win-core-synch-l1-2-0」 | **闭合** |
| N5 py31316 口径 | `OVERNIGHT_REPORT.md:216`（§6.2）；处置说明 `:161`（§4.4） | 注明主基准仅 Python 列、native 复跑在 `threshold-probe-py31316.json`。读原始 JSON 核实：`large_1MB` median **41187.058ms=41.19s**、`large_9p5Msteps` **1747.233ms=1747ms**，与所引一致；对照 py3130 44359.963ms/1765.292ms（`:211,:214`）无误 | **闭合** |
| 提交指针/§0 门禁行/§4.4 回填 | `OVERNIGHT_REPORT.md:5`、`:28`、`:51-53`、`:151-163` | 文首与 §1 指针为 `276617e` + 后续 docs 提交；§0 新增最终审计行（0/0/4/5，指向 §4.4）；§4.4 结论与 N1–N5 处置齐备 | **闭合** |

### 14.2 第二轮复核意见（新 Minor + 3 Nit + 清晰度项）闭合确认

| 项 | 修正后位置 | 复核证据 | 结论 |
|---|---|---|---|
| 第二轮新 Minor：43 用例归属 | `OVERNIGHT_REPORT.md:160`（§4.4 N4） | 已改为「`tests/test_native_parity.py`（**34 个方法**）与 `tests/test_http_native.py`（**9 个用例**）合计 **43 个用例**」，与同文 `:66`（34 方法/9 方法）及 `HANDOFF.md:10`（parity 34 + http 9）一致 | **闭合** |
| Nit-A：提交前工作树预期 | `OVERNIGHT_REPORT.md:340`（§10） | 已改为「`M HANDOFF.md` 一处修改 + `?? OVERNIGHT_REPORT.md`、`?? audit/phase2-final-consistency-review.md` 两个新增文件；提交后为空；`git ls-files` 由 399 增至 401」。复核时实测 `git ls-files`=**399**、`git status --short` 恰为上述 1 M + 2 ??；HANDOFF 为已跟踪修改不增文件数，399+2=**401** 算术正确 | **闭合** |
| Nit-B：HANDOFF 凌晨④段 10→8 | `HANDOFF.md:38` | 已改为 3 核心 + **8 个** crt（列全 environment/heap/locale/math/private/runtime/stdio/string）+ synch，「合计 12 个 DLL Name」，并注明「凌晨④初稿曾误记 10 个，以凌晨⑤最终 objdump 复核为准」；同段 398,336B/499/skip2 等提交前快照数字按 `:5` 横幅保留，符合历史口径 | **内容闭合**；但该句新增的 RUST_PLAN 小节号引用有误，见 §14.5 R6 |
| Nit-C：附录 A 占位语 | `OVERNIGHT_REPORT.md:350`（附录 A） | 已改为「结论 PASS-WITH-NITS 0B/0M/4Minor/5Nit，修正闭环见 §4.4；审计报告为时点快照，其 §10 行号对应修正前草稿」，原「产出后补链接与结论」占位语消失 | **闭合** |
| 清晰度：浏览器复审编号前缀 | `OVERNIGHT_REPORT.md:146-149`（§4.3） | 已加「**浏览器复审-N2/N3/N4**」前缀，并显式声明「编号为浏览器复审波次内编号，与 §4.4 终审 N1–N5 不同义」；`:163` 接受项句本就带「浏览器复审」前缀。另 `:331`（§9.2 第 7 项）仍用短称「N2/N3」，但由「错误页按钮/合成事件」内容限定，不致误解，可选统一 | **闭合**（可选优化不阻塞） |

### 14.3 本报告 §10 旧行号 → 修正后行号映射

本报告 §10 撰写时 `OVERNIGHT_REPORT.md` 为修正前 360 行草稿；编排者两轮修正后当前为 **371 行**（§0 门禁表 +1 行、§4.4 回填净 +10 行，其余为同行替换不增行）。§10 各发现引用的当前位置如下（行号以本次复核读到的磁盘现状为准）：

| §10 条目 | 审计报告原引用（草稿行号） | 当前行号 / 位置 | 内容锚点 |
|---|---|---|---|
| M1 | `OVERNIGHT_REPORT.md:225` | **`:236`**（§6.4） | 12 DLL / 8 个 crt 表述 |
| M2 | `OVERNIGHT_REPORT.md:144` | **`:145`**（§4.3） | 162 文件类型计数 |
| M3 | `OVERNIGHT_REPORT.md:162` | **`:173`**（§5.1）；其行内引用的旧表格 `:172`（ops 行）→ **`:183`**（§5.2 表 ops 行；表区间 `:180-184`） | hidden 入口与 5/6/1 计数 |
| M4 | `OVERNIGHT_REPORT.md:170` | **`:181`**（§5.2 表 student 行） | 8 组全展开 |
| N1 | `OVERNIGHT_REPORT.md:161` | **`:172`**（§5.1）；处置另见 `:157` | 12 ID 与 33/52 口径 |
| N2 | `HANDOFF.md:5` | **`HANDOFF.md:5`（未移行，已补指针）** | 凌晨⑤状态句 |
| N3 | `FINAL_AUDIT_BRIEF.md:37` | **同文件 `:37`（同行更正为 8）** | 任务书导入表 |
| N4 | `HANDOFF.md:7`、`OVERNIGHT_REPORT.md:232` | `HANDOFF.md:7` 未移行；OVERNIGHT 种子 99173/独立对拍段 **`:243`**（§6.5），处置说明 **`:160`**（§4.4） | 独立对拍脚本未入库 |
| N5 | `OVERNIGHT_REPORT.md:205`（另见 benchmark JSON） | **`:216`**（§6.2）；处置说明 `:161`（§4.4） | py31316 主基准口径 |

漂移规律（可供全文其他引用换算）：旧草稿行号 ≤27 的内容未移位；旧 `:28-149` 区间因 §0 新增 1 行整体 **+1**（如旧 `:123` CSP 段→`:124`、旧 `:143` 复审计数→`:144`）；旧 `≥150` 区间因 §4.4 回填净增 10 行叠加 §0 的 1 行整体 **+11**（如旧 `:198-212` 基准表→`:209-223`、旧 `:216` rustc→`:227`、旧 `:224` exe 体积→`:235`、旧 `:326-329` 环境记录→`:337-340`、旧 `:335-338` 证据索引→`:346-349`、旧 `:341` screenshots→`:352`）。本报告 §4.2、§7.4 等叙述性章节中的 OVERNIGHT 行号同为审计时点快照引用，内容锚点均未改变；§11.1 第 1 项所列旧行号 `:225/:144/:162/:170` 对应本映射 M1–M4 的新行号，第 2 项「§4.4 占位 `:150-152`」现为 **`:151-163` 已回填**，第 4 项旧 `:329`（工作树预期）现为 **`:340`**。

### 14.4 终轮新发现（1 个 Nit，不阻塞提交）

- **R6（交叉引用小节号错误，建议提交前顺手修）**：`HANDOFF.md:38` 在 Nit-B 修正句中写「详见 `docs/RUST_PLAN.md` **§6** 与最终审计报告 §7.4」。经核对 `docs/RUST_PLAN.md` 目录：**§6 是「Python 桥接（`toolbox/tools/_native.py`）」（`:260`，该节无 DLL/objdump 内容）**；DLL 导入表的权威小节是 **§7.3「DLL 依赖核查」（`:354-372`，含 8 个 crt 清单）**。建议将该引用改为「`docs/RUST_PLAN.md` **§7.3**」。同句对本审计报告 §7.4 的引用正确（本报告 §7.4 为「构建产物、导入表与基准抽验」）。此为修正过程中新引入的引用瑕疵，不影响任何事实与门禁结论。

### 14.5 收尾状态确认（本轮只读）

- 工作树：`git status --short` = ` M HANDOFF.md` + `?? OVERNIGHT_REPORT.md` + `?? audit/phase2-final-consistency-review.md`，与 `OVERNIGHT_REPORT.md:340` 预期一致；`HEAD` 仍为 `276617eb5328f84ac15eb6786dc313d5e5165482`；`git ls-files`=399；无源码/测试/其他文档改动，无 git 写操作。
- 端口/进程：本轮未启动服务；只读复查 **8765 仍为 PID 1888（wslrelay.exe）LISTEN**，全程未触碰；8843 空闲，无自测服务残留。
- 本报告追加 §14 是本轮唯一写入；未修改 `OVERNIGHT_REPORT.md`、`HANDOFF.md`、`FINAL_AUDIT_BRIEF.md` 或任何其他文件（R6 仅在此记录建议）。

### 14.6 最终一句话结论

**修正复核通过，可随 docs 提交入库；提交后工作树应为干净，HEAD 以 git log 为准。**（唯一建议提交前顺手处理：`HANDOFF.md:38` 的 `docs/RUST_PLAN.md` 小节号 §6→§7.3，见 §14.4 R6；若不改亦不阻塞事实正确性。）

【提交前闭合 2026-12-28 06:32】R6 已修正：HANDOFF.md:38 引用改为 docs/RUST_PLAN.md §7.3（已核对 :354 标题）；至此第二轮新 Minor 与全部 Nit 均闭合，可提交。
