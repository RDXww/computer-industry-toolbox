# Phase2 事项 2「专业视角投影层」功能与契约复审报告

- 审核员：功能审核 Agent（独立复审，只读源码/测试/文档）
- 审核时间：2026-12-28 03:00–03:40（UTC+8）
- 项目根：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`
- 审核对象：HEAD=`3de3aae` 之上**未提交**的视角波工作区（14 个 M + 未跟踪 `toolbox/perspectives/`、`docs/PERSPECTIVES.md`、`tests/test_perspectives.py`、`tests/js/app_profiles.test.mjs`）
- 权威依据：父 Agent 任务书 `PERSPECTIVES_BRIEF.md`、`docs/PERSPECTIVES.md`、`ARCH.md` 视角章
- 审核方式：逐文件 diff/通读 + 双解释器/Node 全量复跑 + 独立 HTTP 契约探针（127.0.0.1:**8848**，336 项断言）+ Node vm 加载**真实 app.js** 复现 + 独立 i18n 探针；未改任何产品代码/测试/文档/既有 audit 报告，未做任何 git 写操作
- 边界：未读取/评审 `docs/FEATURE_TRIAGE.md`；未触碰 8765 端口与 PID 1888（wslrelay）；未触碰并行审核员的 8849/PID 39152

---

## 一、总体结论

# 结论：**FAIL（1 Major，0 Blocker）**

**唯一 Major（M1）** 已用两种独立方式复现：`app.js:118` 的组计数选择器 `group.querySelector("summary span")` 在新增徽标后命中的是**徽标 `<span class="group-badge">`** 而非计数 span，导致 **student（stu-crypto，13）与 security（sec-crypto，14）两个视角在页面加载后徽标立即被数字覆盖、搜索时真实计数 span 不更新、清空搜索后徽标不恢复**。该缺陷在无任何用户操作的首屏 `filterTools()`（`app.js:599`）即触发；视角切换成功后 `applyCatalog()` 经 `buildGroupDetails` 重建的 DOM 仍是徽标在前（`app.js:500-509`、`:406`、`:408-410`），随后 `app.js:543` 再次调用 `filterTools()`，缺陷在切换视角后复现。

- 影响面：仅两个带徽标视角的**摘要区显示与搜索计数反馈**；工具过滤、组折叠/隐藏、hidden 独立结果、`#profile-notice` 直达提示、视角切换/竞态/URL 同步、安全头与全部 API 信封均验证正确，**无安全、数据、执行影响**。
- 定级说明：审核员定 **Major（下沿）**——规格明确要求的双语「新/New」徽标在 2/5 视角（含旗舰 security）100% 不可见，且搜索计数写入错误节点造成确定性错误状态；但它不阻断工具使用、修复极小（计数 span 加 class + 改一个选择器 + 补一个 DOM 测试）。**若编排者将徽标与组计数视为纯装饰、按 Minor 裁定，总体结论可相应降为 PASS-WITH-NITS；但建议修复 M1 并补回归测试后再提交。**

其余契约（五视角规模/覆盖/折叠/hidden/quick、`/api/profiles` 7 键、`/api/catalog` 形状与同构、profile 忽略与非法值 400、SSR 59 fieldset 与 XSS 转义、语言 href 精确形态、CSP 逐字与安全头、413 有界排空、secret 边界、依赖方向、Py3.10 兼容、i18n 304 键 parity、node 26 用例）**全部符合**，未发现 Blocker。

### 问题计数

| 级别 | 数量 | 编号 |
| --- | --- | --- |
| Blocker | 0 | — |
| Major | 1 | M1 |
| Minor | 3 | m1（徽标 DOM 测试缺口）、m2（错误页 XSS/重复参数回归测试缺口）、m3（PATH python 既有 flaky 用例，非本波引入） |
| Nit | 9 | N1–N9 |

---

## 二、问题分级清单（文件:行号 + 复现 + 预期 vs 实际 + 建议）

### Blocker

无。

### Major

#### M1. `filterTools()` 首 span 选择器错位：徽标被计数覆盖、真计数不更新、清空不恢复（student + security）

- **位置**
  - `toolbox/web/static/app.js:118`：`group.querySelector("summary span").textContent = count;`（缺陷行；`filterTools()` 起于 `app.js:105`）
  - 触发点：`toolbox/web/static/app.js:599`（脚本末尾加载即执行一次空查询过滤）；视角切换成功后 `app.js:543` 再次调用
  - SSR DOM 顺序：`toolbox/web/views.py:100`（徽标 span）→ `views.py:104-105`（`summary` 内依次为 icon、`<h2>`、**badge**、**计数 span**、chevron）
  - JS 重建 DOM 同序：`toolbox/web/static/app.js:406`（先 append badge）、`app.js:408-410`（后创建并 append 无 class 的计数 span）
  - 受影响组：`toolbox/perspectives/profiles/student.json:61-62`（`stu-crypto`，badge_zh=新/badge_en=New，13 工具）、`toolbox/perspectives/profiles/security.json:16-17`（`sec-crypto`，14 工具）。其余三视角无徽标组，选择器命中的就是计数 span，行为正确（vm 控制组验证通过）。

- **根因**：`summary span` 是「summary 内第一个 span」。徽标加入前第一个 span 是计数；徽标作为第一个 span 插入后，选择器语义被静默改变。`querySelector` 返回文档序第一个匹配元素，与计数 span 的 class 无关。

- **复现 A：Node vm 加载真实 `app.js`（审核员独立执行，探针已按要求在 `%TEMP%` 编写并删除）**
  - 用忠实于 `views._nav_details` 的桩构造 `sec-crypto`（badge「新」+ 14 链接）、`stu-crypto`（badge「新」+ 13 链接）、无徽标控制组 `sec-encoding`（8 链接）；桩的 `group.querySelector("summary span")` 按浏览器语义返回 summary 内第一个后代 span；`document.querySelectorAll("nav details")` 返回三组。
  - `vm.runInNewContext(真实 app.js)` 后，脚本末尾 `filterTools()` 自动执行，快照：

    ```json
    [
      { "label": "after initial load (empty query)",
        "secCrypto": { "badge": 14, "count": "14" },
        "stuCrypto": { "badge": 13, "count": "13" },
        "secEncoding": { "count": 8 } },
      { "label": "after filter query=jwt",
        "secCrypto": { "badge": 1, "count": "14" },
        "stuCrypto": { "badge": 1, "count": "13" },
        "secEncoding": { "count": 1 } },
      { "label": "after clearing query",
        "secCrypto": { "badge": 14, "count": "14" },
        "stuCrypto": { "badge": 13, "count": "13" },
        "secEncoding": { "count": 8 } }
    ]
    ```

  - 即：加载即把「新」写成 14/13；搜 `jwt` 时徽标位显示命中数 1，右侧真计数滞留 14/13；清空后徽标永久为数字、不恢复「新」。控制组（无徽标）计数 8→1→8 完全正确。

- **复现 B：HTTP + SSR 证明服务端输出正确、缺陷纯在客户端**
  - `GET http://127.0.0.1:8848/?profile=security`（审核员自启服务，PID 31624）返回的 `sec-crypto` summary 为：
    `<details data-group="crypto" data-profile-group="sec-crypto" open><summary>…<span class="group-badge">新</span><span>14</span>…`，徽标在计数之前且文本正确；`?profile=student` 同样输出 `<span class="group-badge">新</span>`。
  - 同一工作区的并行浏览器审核员在 8849 端口用真实 Chromium 留下只读证据 `audit/evidence-perspectives/01-security-onload-dom.json`、`02-student-onload-dom.json`、`03-security-jwt-dom.json`、`04-security-cleared-dom.json`、`05-security-cidr-dom.json` 与两张截图（`01-security-badge-onload.png`、`03-security-jwt-filter.png`），其记录与本审核员 vm 复现逐字段一致（加载后 badge 文本 "14"/"13"、jwt 过滤时 badge="1" 而 count="14"、清空后 badge 仍为 "14"、cidr 零命中时 badge="0" 且组 hidden）。**该证据目录由并行 Agent 创建，本审核员仅只读交叉核对，未修改其中任何文件；结论以本人代码审查 + vm + HTTP 复现为准。**

- **预期 vs 实际**
  - 预期：徽标始终显示「新/New」；每组右侧计数 span 随搜索实时显示可见链接数，清空恢复总数；零命中组计数为 0 且组折叠隐藏。
  - 实际：徽标被总数/命中数/0 覆盖并套用 `.group-badge` 主色药丸样式（截图中为高亮的错误数字）；真正的计数 span 在两个徽标组中永不更新（滞留总数）；清空搜索不恢复徽标文本，只能整页刷新（刷新后又被立即覆盖，无规避手段）。
  - 不受影响：链接 `hidden` 切换、`details.hidden` 整组隐藏、`wasOpen` 展开/恢复、`#hidden-results`、`#no-matches` 计数均正确（vm 与并行浏览器证据一致）。

- **修复建议（不代改，仅建议）**
  1. `views.py:105` 与 `app.js:408-409` 给计数 span 加稳定 class（如 `class="group-count"`）；
  2. `app.js:118` 改为 `group.querySelector(".group-count").textContent = count;`（或 `summary .group-count`）；
  3. 同步把 `app.css:155` 的通用 `summary span` 计数样式收敛到 `summary .group-count`（见 N8）；
  4. 按 m1 补一个带徽标 summary 结构的 node vm DOM 测试，锁定「徽标文本不变 + 计数 span 随 input 更新 + 清空恢复 + 切换视角重建后仍正确」，student/security 各至少一条。

### Minor

#### m1. 徽标/过滤 DOM 交互零自动化覆盖，M1 漏网（测试缺口，产品缺陷见 M1）

- `tests/test_perspectives.py:168-174` `test_badges_only_on_crypto_intro_groups` 只在**数据层**断言 JSON 的 `badge_zh/badge_en` 值与组 id 含 `crypto`，不渲染 DOM、不执行 `filterTools()`。
- `tests/js/app_profiles.test.mjs` 5 个用例只覆盖 6 个纯函数与源码守卫；其 vm 桩 `querySelectorAll: () => []`（`tests/js/app_profiles.test.mjs:84`，另见 `:62-65`）使 `document.querySelectorAll("nav details")` 恒为空集合，`filterTools()` 的 for 循环体在 node 测试中**从不执行**——尽管 `app.js:599` 在 vm 加载时被调用，也只会跑空集合。
- 建议：随 M1 补真实 summary 结构（含 badge/count 两个 span）的过滤测试；可复用本报告 M1 复现中的桩形态。

#### m2. 错误页反射 XSS 与重复 profile 参数缺少回归测试（实现本身正确）

- 实现已正确：`toolbox/web/views.py:223` `render_profile_error()` 在 `views.py:228` 对反射值 `html.escape(str(profile_id))`（默认 `quote=True`，转义 `& < > " '`）。
- 审核员实测 `GET /?profile=<img src=x onerror="window.__xss=1">`（百分号编码）返回 **400 text/html**，正文为 `&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;`，无原始 `<img` 标签、无 `onerror="` 事件属性；`/?profile=ops&profile=security` 与 `/?profile=` 均为 400 HTML 双语错误页（`server.py:205` `_single_query_value` 对重复/空值返回 `well_formed=False`，`server.py:252-265` 分流）。
- 缺口：`tests/test_perspectives.py:584-596` 只覆盖 bogus 与空串，未覆盖 XSS payload 转义，也未覆盖 SSR 重复 `profile`（API 侧重复参数已在 `:473-485` 覆盖）。安全门禁建议补两类断言防回归。

#### m3. PATH Python 全量套件偶发既有 flake：`test_web.py:363` WinError 10053（非本波引入，建议另行治理）

- 审核员在 PATH `python`（3.13.16，Doubao 沙箱运行时）下共跑 8 次全量：**6 次 OK、2 次 ERROR**，两次均为同一既有用例 `tests/test_web.py::WebTests::test_static_file_boundaries_and_unknown_routes`，报错：
  `ConnectionAbortedError: [WinError 10053] 你的主机中的软件中止了一个已建立的连接。`（`tests/test_web.py:363`，`self.request("/missing", {}, 404)`，POST 带 2 字节 JSON body）。
- 隔离复跑该单用例 **12/12 通过**；最终连续 3 次全量均 OK（11.161s/10.795s/11.337s）。`py -3`（系统 Python 3.13.0）全量 2/2 OK（12.797s 等）。
- 归属判断：`tests/test_web.py` 本波**零修改**（`git status` 可证）；`/missing` 的 404 回退分支在 `server.py` diff 中未改，本波仅在其前插入新路由、并把 `_run` 的顶层键集合从严格相等放宽为允许 `profile`（`server.py:186-197`）。机理推断为：测试向不读取请求体的 404 路由 POST body，服务端以 HTTP/1.0 关闭连接时接收缓冲中仍有未读 body，Windows 发 RST，客户端 `getresponse()` 竞态收到 10053；本机同时有并行审核员的 8841/8849 服务与浏览器负载，放大了时序概率。
- 建议（不阻塞本波）：该测试改发 GET `/missing`，或服务端在 404 前按 `Content-Length` 有界排空请求体（与 413 排空同一处理思路），或为该用例加有限重试；低负载环境复跑确认。

### Nit

- **N1 同义反复断言**：`tests/test_perspectives.py:152-155` 在 `:150` 已断言「恰好一个 collapsed 组」的前提下，比较
  `[g["id"] for g in groups if not g["collapsed"]]` 与 `[g["id"] for g in groups if g is not collapsed[0]]`——两个列表在该前提下必然相等，不提供额外覆盖，也未校验折叠组位置。建议改为显式断言折叠组 id 与末位顺序（如 `collapsed[0]["id"] == groups[-1]["id"]` 且其余 `collapsed is False`），或删除。

- **N2 JSON `order=0` 与 general 的全局唯一性未在 loader 强制**：`toolbox/perspectives/loader.py:156` 允许 JSON `order` 取 0–9999；`:341-343` 的 order 唯一性只检查 4 个 JSON profile，general 在 `:347` 以 `order=0` 前置。若未来有人在 JSON 写 `order:0`，会出现两个 order=0（id 不重复、不崩溃、排序稳定 general 在前），与 `docs/PERSPECTIVES.md:199`「order 全局唯一；general 固定 0」及 `ARCH.md` 描述不符。现网 JSON 为 10/20/30/40，无实际影响。建议 `validate_profile` 直接拒绝 JSON `order=0`，或在 `load_profiles` 把 general 纳入唯一性检查。

- **N3 `/api/run` 顶层 `profile` 忽略测试少一个布尔值**：`tests/test_perspectives.py:511` 仅遍历 `("ops", 123, None, {"nested": True}, ["x"])` 五种值，任务书点名六种（含 `true`）。实现对任意 JSON 类型均忽略（`server.py:189-197` 从不读取该键），审核员已用 `True` 独立验证响应与基线 `{"ok": true, "result": "5Lit5paH"}` 逐字节相等。建议测试补 `True`。

- **N4 catalog `lang` 回退测试断言偏弱**：`tests/test_perspectives.py:487-494` 对 `lang=fr`/空/重复只断言 200 与 `profile.id=="ops"`，未断言回退后的语言内容（`profile.name`/组名）。审核员独立探针验证：`lang=fr` + `Accept-Language: en` → `Operations`；`lang=` + `Accept-Language: zh-CN` → `运维与 SRE`；重复 `lang=en&lang=zh-CN` + `Accept-Language: en` → `Operations`，行为正确。建议补语言内容断言锁定回退。

- **N5 折叠进阶组成员未做精确集合锁定**：`tests/test_perspectives.py:157-166` 仅断言全局 12 个进阶 ID 的子集进入折叠组、hidden 不进入；triage「（收）」额外成员（如 `ops-advanced` 的 `encoding.html`/`encoding.unicode_escape`/`text.case`/`interpreter.expression`，`fe-advanced` 的 21 项、`sec-advanced` 的 19 项）与组大小没有逐 ID 断言，未来误增/误删成员测试可能仍绿。审核员已逐组把 4 个 JSON 与 `docs/PERSPECTIVES.md` §3.2–3.5 快照核对，**当前完全一致**；建议补精确集合断言防漂移。

- **N6 catalog 与 `/api/tools` 逐对象相等仅覆盖 security/en 单组合**：`tests/test_perspectives.py:176` 起的同构测试只请求 `profile=security&lang=en`。两侧共用 `tool_metadata` 序列化函数（`toolbox/core/registry.py`，见契约表第 2 行），漂移风险低；审核员探针已对**五视角 × 中英双语**全部做 `catalog["all"] == GET /api/tools?lang=` 列表（含顺序）相等断言，336 项全过。建议测试矩阵化到五视角 × 双语。

- **N7 专业视角侧栏「工具分类」计数恒为 59 的口径提示**：`toolbox/web/views.py:188` 与 `app.js:516-517` 都把 `.category-label span` 设为 `catalog.all.length`（59，全局含 hidden），因此 security 侧栏导航实际分配 58 个（+1 hidden）时标题右侧仍显示 59（并行截图 01 可见）。这与「59 fieldset 全量渲染、hidden 可搜索」的设计一致（`docs/PERSPECTIVES.md` §5.2/§5.3），不算缺陷；但用户可能把它误读为当前视角导航计数。建议在该 label 或 `docs/PERSPECTIVES.md` §6 说明「59 为全部工具（含其他视角隐藏项，可搜索直达）」，或专业视角显示「59（含 N 个隐藏）」。

- **N8 CSS 通用 `summary span` 选择器是 M1 的同源风险点**：`toolbox/web/static/app.css:155` 为 `summary span { margin-left:auto; font-size:.75rem; … }`，同时命中徽标与计数 span。经特异性核算，`.group-badge` 规则（`summary .group-badge`，特异性 0,1,1）覆盖了 `margin-left`（.5rem）、`font-size`、`color`、背景/边框等，故**不存在独立视觉缺陷**；仅有 `font-variant-numeric: tabular-nums` 泄漏到徽标（对中文/英文徽标无实际影响）。M1 修复时建议把计数样式收敛为 `summary .group-count`，避免未来新增 summary 内 span 再被 `margin-left:auto` 误伤。

- **N9 工作区存在任务书未提及的未跟踪目录 `audit/evidence-perspectives/`**：含 14 个文件（8849 端口的并行浏览器审核证据、截图、`catalog-security.json`、`ssr-security.html` 等，时间戳 03:14–03:33，晚于本审核启动）。本审核员未创建、未修改其中任何文件；提示编排者提交时决定该证据目录是否随波纳入（本报告不依赖其作为唯一证据，M1 已由本人 vm + HTTP 独立复现）。

---

## 三、任务书契约逐条符合表

| # | 契约项 | 结论 | 独立验证证据 |
| --- | --- | --- | --- |
| 1 | 仅标准库、完全离线、Python 3.10 兼容（禁 tomllib/datetime.UTC/ExceptionGroup） | ✅ 符合 | `toolbox/perspectives/loader.py:7` 有 `from __future__ import annotations`；全包仅 `json/re/collections/pathlib/typing` + 包内导入；grep 无禁用 API；双解释器（3.13.0/3.13.16）全量通过 |
| 2 | 依赖方向：`core` 不 import web/perspectives；perspectives 只依赖 core+i18n | ✅ 符合 | grep `toolbox/core/*.py` 无 web/perspectives 导入；`loader.py:15-16` 仅 `..core.registry`、`..i18n`；`__init__.py` 仅再导出 `.loader`；`test_perspectives.py` 有源码正则守卫且通过 |
| 3 | `GET /api/tools` 裸数组、工具对象恰 7 键、param 恰 7 键、不含 profile；`name_zh/name_en` 为旧 `tool_metadata` 纯下沉 | ✅ 符合 | 探针：59 项、键集恰为 `{id,group,group_name,name,name_zh,name_en,params}`，param 键恰为 `{key,type,label,required,default,choices,choice_labels}`；`git show HEAD:toolbox/web/views.py` 旧函数与 `core/registry.py` 新函数逐行比对逻辑一致（仅加类型标注与默认值、改 import 位置），`web/views.py:18` 再导出保持兼容；`registry.get()` 每次返回新 dict，`tool_metadata` 原地加键无跨语言污染 |
| 4 | `POST /api/run` 信封不变；顶层 `profile` 六值完全忽略；`args.profile` 拒为 unknown_parameter；其他未知顶层键 400；未知工具 404 | ✅ 符合（测试少 bool，见 N3） | 探针用 `"security"/123/null/[]/{}/true` 六值，响应均与基线 `{"ok": true, "result": "5Lit5paH"}` 完全相等；`args.profile` → 400 `unknown_parameter`；`{"bogus":1}` → 400 `invalid_request`；未知工具+profile → 404 `unknown_tool`；`server.py:186-197` 键集白名单 `{tool,args,profile}` 且从不读取 profile 值 |
| 5 | 五视角规模：general 10 组/59/0 hidden/quick10/order0/default；student 8/59/0/6/order10 全展开；frontend 9/54 分配/5 hidden/quick6/order20/唯一 fe-advanced(21)；ops 10/53/6/6/order30/ops-advanced(12)；security 8/58/1/8/order40/sec-advanced(19)+双徽标 | ✅ 符合 | 探针逐视角×双语独立计数并与 4 个 JSON、`docs/PERSPECTIVES.md` §3 快照核对：组数/分配数/hidden 数与 ID 集合/quick 数/折叠组 id 与计数/order/default/徽标组（仅 stu-crypto、sec-crypto，中英值正确）全部一致；hidden 清单与任务书完全相同（frontend 5、ops 6、security 1、student/general 0）；全量覆盖（groups+hidden 恰好 59、无重复/未知 ID、hidden∩group 空、quick 非 hidden）通过 |
| 6 | general 数据层 collapsed=false；SSR 经典手风琴首屏全折叠、前端对 general 强制 `details.open=false`（有意裁定，非 bug） | ✅ 符合（裁定成立） | catalog 中 general 各组 `collapsed=false`；`views._general_navigation` 以 `open_by_default=False` 渲染（无 `open` 属性）；`app.js buildGroupDetails` 对 general 强制不开；`test_web.py` 旧断言零修改并通过 |
| 7 | `GET /api/profiles` 裸数组、元素严格 7 字段、按 order | ✅ 符合 | 探针：5 元素、顺序 general/student/frontend/ops/security、键集恰为 `id,name_zh,name_en,description_zh,description_en,order,default`，仅 general `default=true`，order 0/10/20/30/40 |
| 8 | `GET /api/catalog` 顶层 5 键；profile 9 键；group 恰 6 键无 quick；all 为注册表顺序 59 项且与 `/api/tools` 同构同序；hidden/quick 为工具对象数组；hidden 注册表序、quick JSON 序 | ✅ 符合 | 探针五视角×双语校验键集/数量/对象相等（`catalog["all"] == /api/tools?lang=` 列表相等，含顺序）、组/quick 内对象与 all 同一对象、hidden 按注册表顺序、quick 不命中 hidden；group 键恰 `{id,name,collapsed,badge,icon,tools}` |
| 9 | 非法/空串/重复 profile → 400 JSON `invalid_profile`，双语 message 且无未替换 `{占位符}`；非法/重复 lang 不 400，回退 Accept-Language | ✅ 符合 | 探针：bogus/空/重复三路径均 400 `{ok:false,error:{code:"invalid_profile",message}}`，中英消息无 `{`；`lang=fr`、`lang=`、重复 lang 均 200 且按 Accept-Language 回退（en/zh 内容断言通过）；`/api/profiles?lang=fr` 仍保持旧的 400 `invalid_request`（旧路由行为未放松） |
| 10 | `GET /?profile=` 未知/空/重复 → 400 `text/html` 双语错误页；`profile_id` 经 `html.escape`；缺省 general；SSR 59 fieldset 全量；hidden 不在侧栏导航但 fieldset 在 DOM；语言 href 精确形态 | ✅ 符合（XSS/重复缺测试，见 m2） | 探针：五视角均 200 HTML、`<fieldset data-tool=` 计数 59、切换器 5 option 且 selected 正确、shortcut 数=quick、hidden 的 `href="#id"` 不在 `#nav-groups` 但 fieldset 存在；student 8 个 ` open>`、ops 9 open 且 ops-advanced 无 open；错误页中英双语、含 `/ ?profile=general`、非 JSON 信封；XSS payload 被转义；语言 href：security 中→英 `/?lang=en&profile=security`、英→中 `/?lang=zh-CN&profile=security`，general 精确 `/?lang=zh-CN`（无 profile），general 整页无 `profile=` 子串 |
| 11 | 前端无 innerHTML/insertAdjacentHTML/outerHTML/document.write sink；切换 fetch + AbortController 防竞态、失败回退下拉值并显示状态；localStorage 键白名单；URL 优先于存储再回退 general；hidden 独立容器 + 提示条 textContent 替换 `{name}` + 「查看全部」回 general；纯函数挂 `window.ToolboxProfiles` | ✅ 符合（M1 除外） | 全 static 目录 grep 仅 `app.js:377` 注释提及 innerHTML（无实际 sink）；`fetchAndApplyProfile`（`app.js:523-554`）abort 旧控制器、`finally` 仅在未 abort 时恢复 disabled、失败 `profileSwitch.value=previous` + `setProfileStatus(failed)`；`resolveInitialProfile` 白名单校验（node 5 用例）；`renderHiddenResults`（`:451-466`）用 createElement/textContent；`updateProfileNotice`（`:468-479`）用 `dataset.template` + textContent 替换；`window.ToolboxProfiles` 六纯函数齐备；`#hidden-results` 位于 `#nav-groups` 之外（`index.html:62-66`），故 `#nav-groups a` 选择器不会污染 hidden 结果 |
| 12 | CSP 逐字不变（无 object-src）；Server/Referrer-Policy/X-Frame-Options/X-Content-Type-Options/Cache-Control；Host/Origin 校验；1MiB body + 有界排空 413；secret 不进 storage/URL/日志/错误 details/返回值 | ✅ 符合 | 探针逐路由（`/`、`/api/profiles`、`/api/catalog`、`/static/app.css`、400 JSON、400 HTML）断言 CSP 逐字等于 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'` 及其余五头；伪造 Host `other.invalid` → 403 forbidden、evil Origin → 403、同源 Origin → 200；1.10MB JSON → 413 `request_too_large` 且随后 `/api/tools` 200 服务存活；`secret_clear.test.mjs` diff 仅把 `"toolbox.profile"` 加入 remember 白名单，`setItem` 唯一调用断言与 `/password\|secret\|token/i` 负向正则均未弱化（node 6/6）；`server.py` 不记录请求体/query，invalid_profile 消息不含回显值（HTML 错误页转义后反射） |
| 13 | i18n：两 locale 叶键集合与 `{placeholder}` 一致、每个 choice 有 `choice.<值>`、每个组有 `group.<id>`；叶键 256→292→304（本波 +12） | ✅ 符合 | 独立探针：zh-CN/en 各 **304** 叶键、键集完全相等、占位符集合逐一相同；59 工具的全部 canonical group 键与全部 param choice 键零缺失；无空值；新增 12 键为 8 个 `web.profile_*` + `error.invalid_profile` + 3 个 `perspective.*`，实际文案已逐条核对（英文提示使用弯引号，放在 `data-template` 属性中无引号注入风险） |
| 14 | 注册顺序与组顺序：工具注册顺序不变；profile 按 order；general 由注册表代码生成、零漂移 | ✅ 符合 | `core/registry.py` 本波仅追加 `tool_metadata`（+15 行），无工具注册/顺序改动；`load_profiles` 按文件名 glob 后按 order 排序、general 前置；catalog `all` 直接遍历 `tool_metadata(registry)` 保持注册表顺序，`groups` 保持 JSON 顺序（general 按 canonical group 首次出现顺序） |
| 15 | 测试真实性：无「用被测函数自身生成期望值」、无恒真断言、新测试实际运行 | ✅ 基本符合（一处同义反复 N1，弱断言 N4–N6） | 期望计数/ID 集合/文案均硬编码自任务书与 `docs/PERSPECTIVES.md`，未从被测函数反向生成；`test_perspectives.py` 41 方法单独运行 `Ran 41 tests … OK`；node 26 用例真实断言（deepEqual/match/doesNotMatch，非「不抛异常即可」）；同构测试共用序列化器只守护传输漂移，属合理设计；发现 N1 恒真倾向断言与 m1/m2 覆盖空白 |

---

## 四、独立验证与门禁原始统计

### 4.1 门禁复跑（项目根，PowerShell 7.6.4，2026-12-28 凌晨）

| 命令 | 解释器/运行时 | 原始结果 |
| --- | --- | --- |
| `py -3 -B -m unittest discover -s tests -t . -q` | Python **3.13.0**（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`） | **`Ran 457 tests in 12.797s — OK`**（审核员共跑 2 次，均 OK；首次约 13s） |
| `python -B -m unittest discover -s tests -t . -q` | PATH `python` = **3.13.16**（Doubao 沙箱运行时） | 共 8 次全量：**6 OK / 2 ERROR**；两次 ERROR 均为 `tests/test_web.py:363` `ConnectionAbortedError [WinError 10053]`（详见 m3，既有 flake）；最终连续 3 次 **`Ran 457 tests … OK`**（11.161s / 10.795s / 11.337s） |
| `python -B -m unittest tests.test_web.WebTests.test_static_file_boundaries_and_unknown_routes`（连跑 12 次） | 3.13.16 | **12/12 OK**（隔离不复现，支持时序竞态判断） |
| `py -3 -B -m unittest tests.test_perspectives -v` | 3.13.0 | **`Ran 41 tests in 0.618s — OK`**（Coverage 7 + Validate 18 + HTTP 13 + I18n/前端守卫 3，与文档 §8.1 一致） |
| `node --test tests/js` | Node **v22.23.2** | **`# tests 26 / # pass 26 / # fail 0`**；分文件：`jsonloss.test.mjs` 13、`app_filter.test.mjs` 2、`app_profiles.test.mjs` 5、`secret_clear.test.mjs` 6 |
| 独立 i18n 探针（`%TEMP%`，已删） | 3.13.0 | zh-CN/en 叶键 **304/304**、键集相等、占位符零不匹配、group/choice 键零缺失、无空值：`I18N_PROBE OK` |

> 与编排者「双解释器 457 OK、node 26/26」的声称总体一致；差异仅为 PATH python 在本机高负载下复现了 2 次**既有测试**的 10053 flake（m3），审核员未将其计入视角波问题，但如实记录原始频率（2/8）供编排者判断是否需要在提交前治理。

### 4.2 独立 HTTP 契约探针（127.0.0.1:8848，仅标准库 http.client，336 项断言）

- 服务：`py -3 -B -m toolbox --port 8848 --no-browser`，审核员自启进程 **PID 31624**，日志重定向至 `%TEMP%\toolbox8848-review.{out,err}.log`；全程 stderr 为空、无 traceback；结束已 `Stop-Process -Id 31624`，`Get-NetTCPConnection -LocalPort 8848` 确认释放。
- 结果：**`===== PROBE SUMMARY: 336 PASS / 0 FAIL =====`**（探针初稿曾把页面内工具参数 `<option>` 误计入切换器 option 数得到 5 个假 FAIL，修正为在 `<select id="profile-switch">` 范围内计数后 336/0；该 5 项为探针自身缺陷，非产品问题）。
- 覆盖：`/api/profiles` 7 键/顺序/default；五视角×双语 catalog 键集/计数/覆盖/折叠/hidden/quick/badge/icon/同构；缺省 general；非法/空/重复 profile 的 JSON 400 与双语；lang 回退与旧路由严格 400；`/api/tools` 7+7 键；`/api/run` 六值忽略 + args.profile + 未知顶层键 + 未知工具；五视角 SSR（59 fieldset、option、nav 组数、shortcut、hidden 导航缺席/fieldset 在场、容器、无内联脚本、student/ops 展开策略、security 徽标 DOM 顺序、语言 href 精确形态）；SSR 错误页双语/非 JSON/XSS 转义/重复参数；六类安全头逐字；伪造 Host/Origin 403、合法 Origin 200；1.10MB body → 413 且服务存活；`/static/app.js` 200 与四个 sink 关键字缺席、`window.ToolboxProfiles` 暴露。

### 4.3 M1 的独立 vm 复现

见 M1「复现 A」。要点：审核员未使用并行 Agent 的浏览器产物作为唯一证据；vm 桩加载的是磁盘上**真实的** `toolbox/web/static/app.js`，桩结构按 `views.py:100-105` 的真实 summary 顺序构造，断言结果与真实 Chromium 证据方向、数值完全一致。

### 4.4 端口与进程清理确认

- 审核员自启：**8848 / PID 31624 已停止，端口已释放**；`%TEMP%` 内本审核员创建的 11 个探针/日志/pid 文件已全部删除（未删除任何非本会话文件，如既有的 `toolbox8846-review.log`）。
- 红线复查：**8765 仍为 127.0.0.1:8765 LISTEN，OwningProcess=1888（wslrelay），全程未连接/未杀/未触碰**。
- 并行审核员的 **8849 / PID 39152 保持运行，未触碰**；8841/8843/8846 非本审核员占用，未操作。
- 审核后 `git status --short` 与审核开始时一致（14 M + 5 个未跟踪项，其中 `audit/evidence-perspectives/` 为并行 Agent 产物），**唯一新增写入为本报告文件**；未执行 `git add/commit/checkout/reset`。

---

## 五、测试真实性与「期望值自生成」专项审查

1. **未发现「用被测函数自身生成期望值」的反模式**：`tests/test_perspectives.py` 的 `EXPECTED_GROUP_COUNTS`/`EXPECTED_HIDDEN`/`PROFILE_IDS`/`GLOBAL_ADVANCED` 等均为硬编码，来源是任务书与 `docs/PERSPECTIVES.md` §3 快照；node 用例的期望数组/字符串同样硬编码。
2. **断言有效性**：Python 41 个方法均有实质断言（键集、计数、集合相等、状态码、`Content-Type`、HTML 子串、源码正则）；node 5 个新用例使用 `deepEqual`/`match`/`doesNotMatch`，不是「只断言不抛异常」。`test_catalog_tools_match_api_tools_exactly` 与 HTTP 同构测试虽共用 `tool_metadata` 序列化器，但定位是守护 API/SSR/构建层之间的传输漂移，且与独立的注册表/计数断言组合，不构成循环论证。
3. **弱断言/缺口**：N1（同义反复）、N4（lang 回退未验语言内容）、N5（进阶组成员未精确锁定）、N6（同构仅单组合）、m1（徽标 DOM 零覆盖）、m2（XSS/重复 SSR 参数零覆盖）、N3（bool 取值漏测）。这些不影响当前实现正确性（审核员已用探针补齐验证），但会降低回归防护强度，建议在 M1 修复波一并补强。
4. **前端源码守卫测试有效**：`I18nAndFrontendGuardTests` 对挂载点、无 `.innerHTML` sink、`toolbox.profile` remember、catalog fetch、AbortController、run body 不含 profile、core 依赖方向均有源码级断言；`secret_clear.test.mjs` 的白名单改动经逐行 diff 确认仅新增一个非敏感偏好键，未弱化任何 secret 断言。

---

## 六、遗留与建议（按优先级）

1. **提交前修复 M1**：计数 span 加 class、修正 `app.js:118` 选择器、收敛 `app.css:155` 选择器，并按 m1 补徽标组过滤/清空/重建的 DOM 回归测试（student + security）。修复后建议重跑：双解释器全量 + `node --test tests/js` + 针对两视角的 8848 冒烟（含清空恢复）。
2. **补 m2 安全门禁测试**：错误页 XSS payload 转义断言、SSR 重复 `profile` 参数 400 HTML 断言。
3. **治理 m3 flake**：`test_web.py:363` 的 POST 未知路由 body 竞态（GET 化或服务端排空），避免后续审核/CI 被偶发 10053 干扰；提交前在低负载环境再跑 2–3 轮 PATH python 全量。
4. **补 N1–N6 测试强度**：删除/改写同义反复断言；order=0 唯一性前移到 loader；run 忽略测试补 `true`；lang 回退断言本地化内容；advanced 组精确成员集合；catalog↔tools 同构矩阵化到五视角×双语。
5. **N7/N8/N9 为产品口径与提交卫生建议**：专业视角计数 59 的文案说明；CSS 选择器收敛；确认 `audit/evidence-perspectives/` 是否随提交纳入（并行 Agent 产物，本审核员不处置）。
6. 设计文档 `docs/PERSPECTIVES.md` §8.4 与 `HANDOFF.md` 顶部记录的冒烟端口为 8846（历史记录），本次按编排者最新指令使用 8848；端口差异不影响结论，无需改文档。
7. 本波未触及 `toolbox/native`/Rust、`docs/FEATURE_TRIAGE.md` 与 `audit/` 既有报告；未做任何 git 写操作，符合只读审核约束。

---

### 附：审核员独立产物清单

- 本报告（唯一写入项目的文件）：`audit/phase2-perspectives-functional-review.md`
- `%TEMP%` 临时探针（已删除）：`tb8848_probe.py`（336 项 HTTP 断言）、`tb8848_badge_probe.mjs`（M1 vm 复现）、`tb8848_i18n_probe.py`（304 键 parity）及对应日志/pid。
- 未对产品代码、测试、文档、既有 audit 报告做任何修改；未执行 git add/commit/checkout/reset。
