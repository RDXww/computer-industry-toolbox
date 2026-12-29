# Phase2 事项2「专业视角投影层（Perspectives）」跨平台 / 真实浏览器审核报告

- 审核角色：独立跨平台 / 浏览器审核 Agent（只审核、只写证据与本报告；未修改任何产品代码 / 测试 / 文档，未执行 git 写操作）
- 审核时间：2026-12-28 03:14 – 03:41（UTC+8，Asia/Shanghai）
- 被审服务：本地 `http://127.0.0.1:8849`（`python -B -m toolbox --port 8849 --no-browser`，Python 3.13.0；启动器 `py.exe` PID 43540 → `python.exe` PID 39152）
- 浏览器：内置 Chromium（gcu `browserId='bib'`），UA `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36`
- 操作系统：Microsoft Windows 11 家庭版中文版（NT 10.0）；PowerShell 7.6.4
- 视口 / 模拟：CDP `Emulation.setDeviceMetricsOverride` 两档——桌面 1280×800、dpr 1（全页截图物理尺寸 1600×1000，系统显示缩放 125%）；移动 390×844、`mobile:true`、dpr 2（视口截图 547×678 物理像素）
- 证据目录：`audit/evidence-perspectives/`（截图 35 张、JSON/TXT/HTML 数据与存档 40 份，合计 75 个文件）
- 审核依据：`docs/PERSPECTIVES.md`（5 视角 / 59 工具 / SSR+API+前端行为规格）、任务书 `PERSPECTIVES_BRIEF.md`

---

## 0. 总体结论

# 结论：FAIL（严格口径）——1 个 Major 缺陷（F1）在 2/5 视角首屏必现；无 Blocker

**核心投影功能（视角切换、竞态中止、深链与 400、hidden 工具与提示条、语言、响应式、隐私、回归）全部真实可用，8 组用例中 7 组 PASS。** 但编排者预判的 `app.js:118` 徽标 / 计数选择器缺陷在 **security（白帽安全）与 student（学生视角）两个视角 100% 复现**：JS 加载后首屏即把「新 / New」徽标覆盖成计数数字，搜索时真正的右侧计数不更新，清空搜索后徽标永不恢复。该缺陷使一个已交付的徽标特性在旗舰 security 视角完全失效并展示错误的双数字，定级 **Major**。

- 若项目组将 F1 视为“纯展示瑕疵”下调为 Minor，则整体可记 **PASS-WITH-NITS**（其余问题均为 Minor/Nit）；审核方保留 Major 定级，理由见 §4-F1。
- 修复面很小（计数 span 加类名并按类选取 + 补一个带 badge span 的测试桩），建议修复后仅复审 F1 及其关联计数，无需全量回归。

**问题计数：Blocker 0 ｜ Major 1 ｜ Minor 4（F2–F5）｜ Nit 1（F6），合计 6。**

---

## 1. 用例结果总表

| # | 审核用例 | 结论 | 关键证据（`audit/evidence-perspectives/`） |
|---|---|---|---|
| 1 | 顶部 5 视角下拉；fetch 局部重建（导航组/快捷卡/计数/URL）；快速切换竞态；下拉不卡死；失败态提示 | **PASS** | `01-security-onload-dom.json`、`02-student-onload-dom.json`、`05-race-result.json`、`05-race-final-security.png`、`06-switch-failure.json`、`06-switch-failed-status.png`、`34-network-requests-raw.json`（2 条 `ERR_ABORTED` 为预期中止） |
| 2 | 深链 `?profile=security` SSR；`bogus`/空值/重复参数 400 双语 HTML；XSS 转义 | **PASS** | `ssr-security.html`、`http-checks.txt`、`http-checks-reconcile.txt`、`07-error-pages.json`、`07-error-bogus-zh.png`、`08-error-xss-escaped.png`、`error-xss-escaped.html`、`25-error-dark-os.png` |
| 3 | hidden 工具搜索结果 + 「不在当前视角分类」徽标；点击展开面板 + 琥珀提示条；「查看全部工具」回 general；frontend/ops 各一 | **PASS（附 F6 Nit）** | `09-hidden-color-search.json/.png`、`10-hidden-notice.json`、`10-hidden-notice-full.png`、`11-view-all-general.json/.png`、`11b-general-after-clear.json`、`12-frontend-hidden-morse.json/.png`、`13-ops-hidden-lisp.json/.png` |
| 4 | 搜索过滤、组显隐、右侧计数、无结果提示；**徽标覆盖疑似缺陷复现（security + student）** | **FAIL（F1 Major）**；过滤显隐与无徽标组计数 PASS | `01-security-onload-dom.json/.png`、`02-student-onload-dom.json/.png`、`03-security-jwt-dom.json/.png`、`04-security-cleared-dom.json/.png`、`05-security-cidr-dom.json` |
| 5 | 中英切换保 profile、整页翻译无中文残留（语言切换链接本身除外）、hash 保留；general 语言 href 无 profile；错误页英文 | **PASS** | `14-language-en.json`、`14-security-en.png`、`15-security-en-hidden.png`、`16-general-lang-href.json`、`ssr-security-en.html`、`error-bogus-en.html`、`http-checks-en.txt` |
| 6 | 1280×800 / 390×844 响应式；抽屉与切换器；键盘 Tab 焦点；暗色/亮色对比度；错误页可读性；无横向滚动 | **PASS-WITH-NITS（F2/F3/F4）** | `18-mobile-drawer.json`、`18-mobile-drawer.png`、`19-mobile-drawer-ops.png`、`20-mobile-after-link.png`、`21-keyboard-tab-sequence.json`、`21-focus-profile-switch.png`、`22-focus-search.png`、`23-focus-notice-button-full.png`、`24-theme-contrast.json`、`24-light-theme-security.png`、`25-error-theme-responsive.json`、`26-error-mobile-390.png`、`35-en-hidden-wrap.json/.png` |
| 7 | console 无 error（预期 400 除外）、无 CSP 违规；全同源无外部请求；secret 不入存储；`/api/run` 请求体无 profile | **PASS** | `34-console-warn-error.json`、`34-network-requests-raw.json`、`34-network-summary.json`、`34-environment.json`、`27-secret-storage.json`、`32-regression-runs.json`、`33-xor-biz-error.json` |
| 8 | general 回归：10 组全折叠/10 快捷；base64；XOR 成功清密码；业务 `ok:false` 保留密码 | **PASS（附 F5 Minor 观察）** | `28-general-home.png`、`16-general-lang-href.json`、`29-base64-run.png`、`30-xor-success-cleared.png`、`31-totp-fail-retain.png`、`32-xor-biz-error-retain-full.png`、`32-regression-runs.json`、`33-xor-biz-error.json` |

> 无 BLOCKED 项：任务书允许跳过的“错误密钥构造”已用 XOR 畸形 hex 成功构造出信封级 `ok:false`（见 §3-8）。

---

## 2. 测试环境与方法

1. 先完整阅读 `docs/PERSPECTIVES.md` 与父 Agent 任务书，并按 RECALL_CONTRACT 重读 `browser-operator/SKILL.md`，随后静态定位 `app.js / views.py / server.py / app.css / profiles/*.json / tests/js` 关键实现。
2. 启动服务前确认 8849 空闲；用任务书指定命令后台启动并记录双 PID（`py.exe` 43540 → `python.exe` 39152，后者监听 127.0.0.1:8849）。全程未触碰 8765 端口与 PID 1888（wslrelay，测试结束时仍存活并正常监听 8765）。
3. 取证三层：
   - **HTTP 层**：`curl.exe` 直连，存响应头 / 正文 / 状态码（`http-checks*.txt`、`ssr-*.html`、`error-*.html`、`catalog-security.json`）。
   - **真实浏览器层**：omni 内置 Chromium（`browserId='bib'`）真实 `goto / click / typeText / selectOption / pressKey`，CDP `Runtime.evaluate`（主世界）与 `tab.evaluate`（隔离世界）双世界取证，`tab.screenshot({full:true})` 存全页图。
   - **网络 / 控制台层**：`tab.getNetworkRequests()`、`tab.dev.logs({levels:['warn','error']})`，并在页面主世界注入 `fetch` 包装钩子记录 `/api/run` 的请求体与响应体（钩子随文档销毁，每次整页跳转后重装）。
4. 所有结论均有落盘证据；截图编号与用例顺序对应。

---

## 3. 逐条用例实测详情

### 用例 1：视角切换、竞态、失败回退 —— PASS

- 下拉共 **5 项**，文案与顺序正确（`01-security-onload-dom.json`）：经典全景 `general` / 学生视角 `student` / 前端开发 `frontend` / 运维与 SRE `ops` / 白帽安全 `security`；`security` 为选中态。
- 真实 `selectOption` 切到 student：URL 经 `history.replaceState` 变为 `?profile=student`（无整页刷新，CDP navigation 条目仍为旧文档），导航重建为 **8 个 `stu-*` 组**、快捷卡 **6 个**、分类总数 59、下拉保持 enabled、`#profile-status` 为空、语言链接同步为 `/?lang=en&profile=student`（`02-student-onload-dom.json`）。
- security 深链初始渲染：8 个 `sec-*` 组，其中 **7 组默认展开、`sec-advanced` 折叠**（`01` JSON `open:true/false`；HTTP 层 `<details>` 8 个、带 `open` 7 个，见 `http-checks-reconcile.txt`），快捷入口 **8** 个，59 个 fieldset。
- **竞态**：主世界钩子记录同步连发 frontend → ops → security 三个 `change` 后，`/api/catalog?profile=frontend` 与 `?profile=ops` 均 `aborted:true`（`AbortError: signal is aborted without reason`，`app.js:525` 每次切换先 `profileController?.abort()`），仅 security 返回 200 并被应用；最终 DOM 全部为 `sec-*` 组、8 快捷、计数 59，**无旧响应覆盖新视角**，下拉 `disabled:false`（`05-race-result.json`、`05-race-final-security.png`；网络面板两条 `net::ERR_ABORTED` 与之一一对应）。
- **失败态**：注入 `fetch` 对 ops catalog reject 后真实选择 ops，应用立即把下拉值回退为 security（`app.js:549`），`#profile-status` 带 `role="status" aria-live="polite"` 显示「视角切换失败，请检查服务后重试。」（`06-switch-failure.json`、`06-switch-failed-status.png`），导航仍为 8 个 sec 组、URL 不变、下拉恢复可用（`finally` 中 `app.js:552` 仅在未 abort 时解除禁用）。工具层 `selectOption` 因应用自动回退会抛 `ACTION_FAILED: Select did not reach the requested state`，属预期，已用 DOM 复核。
- 代码层 AbortController 行为与实测一致：`app.js:523-553`（abort 旧请求 → 禁用 → `aborted` 守卫丢弃过期响应 `:539` → 失败回退 + 状态文案 → finally 恢复禁用）。

### 用例 2：深链、400 错误页、XSS 转义 —— PASS

- `?profile=security` 服务端直出正确（HTTP 200，48,826 字节）：`sec-crypto` 等 7 组 `open`、`sec-advanced` 无 `open`；SSR 徽标为原始 `<span class="group-badge">新</span>`（JS 覆盖问题见 F1）；8 快捷卡；语言 href `/?lang=en&profile=security`；59 fieldset；安全头齐全（`Server: Toolbox`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`、`Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`）。
- `?profile=bogus`、`?profile=`（空值）、`?profile=security&profile=ops`（重复参数）**均为 HTTP 400 + `text/html; charset=utf-8` 双语 HTML 错误页**（`07-error-pages.json`、`http-checks.txt`）：含正确中文标题「未知的专业视角（profile），请使用 /api/profiles 返回的视角 ID。」、`<code>bogus</code>`（空值/重复参数无 code）、两个链接「查看全部工具」`/?profile=general` 与「工具首页」`/`；**无 JSON 信封、0 个 `<script>`**，不是静默回退。
- XSS：`?profile=<img src=x onerror="window.__xss=1">` 返回 400，`<code>` 内为转义实体 `&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;`（`error-xss-escaped.html`、`08-error-xss-escaped.png`）。浏览器主世界实测：`window.__xss === undefined`、`querySelectorAll('img').length === 0`、带 `onerror` 属性元素 0；`code.textContent` 是原始 payload，`code.innerHTML` 是转义实体（`07-error-pages.json` xss 段）。
  - 澄清：该 JSON 中 `rawOnerrorInHtml:true` 仅表示**转义后的文本节点**里含有 `onerror="..."` 子串，不是 HTML 属性，不构成注入。

### 用例 3：hidden 工具、搜索结果容器与琥珀提示条 —— PASS（附 F6）

- security 侧栏导航中 `#nav-groups a[href="#misc.color"]` 数量为 **0**（`09-hidden-color-search.json`）。搜索框输入「颜色」：导航组全部隐藏，导航下方出现 `#hidden-results` 容器（`aria-label="其他视角工具的搜索结果"`），内有 1 条结果 `#misc.color`「颜色格式互转」+ 琥珀色胶囊徽标「不在当前视角分类」；`#no-matches` 因 hidden 命中而保持隐藏（`09-hidden-color-search.png`）。
- 点击该结果（或直达 `?profile=security#misc.color`）：hash 变为 `#misc.color`，对应 fieldset 从 `hidden + disabled` 变为可见可用（实测 397×252）；主区顶部出现琥珀色提示条，完整文案「「颜色格式互转」不在当前视角的分类中，但仍可直接使用。」，右侧按钮「查看全部工具」（`10-hidden-notice.json`、`10-hidden-notice-full.png`），标题/代码 `颜色格式互转 / misc.color` 正确。
- 点「查看全部工具」：切回 general（下拉值 `general`、`#profile-notice` 隐藏、hidden 容器清空、导航重建为 **10 个 details**、快捷 10、计数 59、URL 变为 `/#misc.color`（删 `profile` 保留 hash）、取色器面板仍可见（`11-view-all-general.json`、`11-view-all-general.png`）。**但搜索词「颜色」未清空**，导致视觉上仅 `misc` 1 组可见、其余 9 组被过滤隐藏（`11-view-all-general.png`）；手动清空搜索后恢复 10 组且首屏全折叠（`11b-general-after-clear.json`、`11b-general-cleared.png`）。记为 **F6 Nit**。
- 其他视角抽样：frontend 搜 `morse` → hidden `#encoding.morse`「摩斯电码」+ 同款徽标（9 组 / 6 快捷，`12-frontend-hidden-morse.json/.png`）；ops 搜 `lisp` → hidden `#interpreter.lisp`「mini-Lisp 解释器」（10 组 / 6 快捷，`13-ops-hidden-lisp.json/.png`）。

### 用例 4：搜索过滤与徽标 / 计数缺陷 —— 过滤 PASS，徽标缺陷 FAIL（F1 Major，已复现）

**过滤主体功能正确**：输入 `jwt` 时组显隐、展开/折叠、无结果提示均正常（`03-security-jwt-dom.json`）；无徽标的 `sec-network` 搜 `cidr` 时右侧计数 5 → 1 正确更新（`05-security-cidr-dom.json`），其余无徽标组计数在搜索时也正确变为可见数 / 0。

**但编排者预判的选择器缺陷 100% 复现，security 与 student 两个徽标组均中招：**

1. **页面刚加载、未输入任何内容**（`01-security-badge-onload.png`、`01-security-onload-dom.json`）：`sec-crypto` 的 summary 内两个 span 为
   `[{cls:"group-badge", text:"14"}, {cls:"", text:"14"}]`——SSR 原文的蓝色「新」胶囊（`ssr-security.html` 中 `<span class="group-badge">新</span>`）在 JS 初始化后被覆盖成 `14`，右侧计数 span 也是 `14`，出现两个相同数字。
2. **student 视角同样复现**（`02-student-badge-bug.png`、`02-student-onload-dom.json`）：`stu-crypto` 徽标胶囊被覆盖为 `13`，计数 span 同为 `13`（`student.json:61-62` 配置 `badge_zh:"新"/badge_en:"New"`，全仓库仅 sec-crypto、stu-crypto 两个徽标组，已逐文件核对）。
3. **输入 `jwt` 后**（`03-security-jwt-filter.png`、`03-security-jwt-dom.json`）：徽标 span 被写成可见数 `1`，而真正的计数 span 停在 `14` 不更新；同组两个数字 `1 / 14` 并存。无徽标组（如 `sec-encoding`）第一个 span 即计数 span，正确显示 `1`。
4. **清空搜索后**（`04-security-cleared.png`、`04-security-cleared-dom.json`）：徽标 span 回到 `14`，但**永远不会恢复为「新」**；计数 span 恢复 `14`；分组展开状态经 `wasOpen` 正确还原（`sec-advanced` 仍折叠，其余展开，`wasOpenResidue:0`）。
5. 搜索 `cidr` 时隐藏的 `sec-crypto` 徽标 span 还会被写成 `0`（`05-security-cidr-dom.json`）。

**根因（file:line 已核对）**：`toolbox/web/static/app.js:118`

```js
group.querySelector("summary span").textContent = count;
```

`querySelector("summary span")` 取 summary 内**第一个** span；而带徽标组的 DOM 顺序在服务端（`toolbox/web/views.py:100-105`：badge span 在前、计数 span 在后）与客户端构建（`app.js:402-410`：先 `badge` 后 `count`）中均为 **badge span 是第一个**。`filterTools()` 在初始化（`app.js:599`）、catalog 应用后（`app.js:543`）、每次 input（`app.js:596`）都会执行，因此无需用户输入，首屏即覆盖徽标；且代码只写第一个 span，真正的计数 span（第二个）在带徽标组上永远不被更新。

**测试漏网原因**：`tests/js/app_filter.test.mjs:72-84` 的 `makeGroup` 每组只造一个 `summarySpan`，且 `:79-80` 对 `"summary span"` 选择器永远返回同一桩对象，未建模 badge span，故 node 测试无法暴露该问题。

### 用例 5：语言切换 —— PASS

- security 中文页（带 `#crypto.jwt`）点 `#language`：跳转 `/?lang=en&profile=security#crypto.jwt`（href 已含 profile 与 hash，`14-language-en.json` preLang），整页重载后 `document.documentElement.lang="en"`，URL 保留 `profile=security` 与 hash，JWT 面板仍展开可见（`jwtVisible:true`）。
- 英文页实测：下拉 5 项为 `Classic / Student / Frontend / Operations / Security`；8 个组名全部英文（如 `Cryptography: Hashing, Secrets & Tokens`）；标签 `Perspective`；hidden 结果为 `Color format converter` + 徽标 `Not in this perspective`，无结果提示 `No tools found. Try another search.`；提示条模板为英文 `“{name}” is not grouped in this perspective, but it is still available directly.`（`14-language-en.json`、`14-security-en.png`、`15-security-en-hidden.png`）。
- 可见文本 CJK 扫描（TreeWalker 遍历可见文本节点、排除 `code`）：**仅 1 处中文——语言切换链接本身的「中文」**（目标语言名称，属预期），无其他中文残留；工具 ID 与 `code` 按要求保留。
- 切回中文：URL `/?lang=zh-CN&profile=security#crypto.jwt`，`lang=zh-CN`、security 选中、JWT 面板仍在、H1 恢复中文（`14-language-en.json` backZh）。
- general 语言 href：清空存储后裸开 `/` 与带过期 `toolbox.profile=security` 显式开 `?profile=general` 两种场景，初始化后均规范化为 `http://127.0.0.1:8849/`，`#language` href 均为 **`/?lang=en`（不带 profile）**，10 组 / 0 展开 / 10 快捷（`16-general-lang-href.json`）。HTTP 层 `views.py:136-140` 对 general 也显式生成无 profile href。
- 英文错误页：`?profile=bogus&lang=en` 为 HTTP 400 英文 HTML，H1 `Unknown perspective (profile). Use an ID returned by /api/profiles.`、含 `bogus` 与 `View all tools`、全文无 CJK（`http-checks-en.txt`、`error-bogus-en.html`）。

### 用例 6：响应式 / 可访问性 / 主题 —— PASS-WITH-NITS（F2/F3/F4）

**窄屏 390×844（CDP mobile 模拟）**：

- 首屏 `#menu` 可见（`display:flex`，39×39，位于 (10,10)），`#sidebar` 为 `display:none`（`app.css:285-287` 断点 52rem）；`documentElement.scrollWidth=390`，无横向滚动。
- 点菜单打开 `<dialog id="drawer">`：侧栏被移入抽屉（`inDrawer:true`），对话框宽 336（`width:min(21rem,89vw)`，`app.css:294`）；视角切换器矩形 (16,87) 304×39、搜索框 (56,158) 251×41，**两者不重叠**，`elementFromPoint` 命中分别为 `SELECT#profile-switch` 与 `INPUT#search`（无遮挡），`scrollWidth=390`（`18-mobile-drawer.json`、`18-mobile-drawer.png`）。
- 抽屉内真实选择 `ops`：10 个 `ops-*` 组重建、状态空、下拉可用、无溢出（`19-mobile-drawer-ops.png`）；**选择视角后抽屉保持打开**——这与既有设计一致：`app.js:87-89` 仅在点击遮罩或抽屉内 `<a>` 链接时关闭，`select` 的 change 不触发关闭。随后点击 `#network.cidr` 工具链接，抽屉关闭（`open:false`、`#menu aria-expanded=false`）、hash 更新、CIDR 面板可见、`scrollWidth=390`（`20-mobile-after-link.png`）。

**键盘可达性（1280 桌面，真实 Tab）**：

- Tab 顺序：品牌链接 → `#language` → `#theme` → `#profile-switch` → `#search` → `#home` → 分组 `summary` → 工具链接……逻辑合理；前 14 个停靠点全部 `:focus-visible=true`，计算样式焦点环 `outline: 1.6px solid rgb(147,181,255)`（`21-keyboard-tab-sequence.json`）。
- 切换器与搜索框焦点环截图清晰（`21-focus-profile-switch.png`、`22-focus-search.png`；搜索框的可见环由 `.search-box:focus-within` 盒阴影提供，计算 `outline-style:none` 但视觉环存在）。
- hidden 结果 + 提示条场景：搜索「颜色」→ 点结果后，从 hidden 链接再 Tab 1–2 次即到达 `#profile-notice-general`「查看全部工具」按钮，`focus-visible=true` 且焦点环可见（`23-focus-notice-button.png`、`23-focus-notice-button-full.png`）。

**主题与对比度**：

- 本机 `prefers-color-scheme: dark`（`24-theme-contrast.json` systemDark=true），未存主题时应用跟随系统为暗色（`app.js:63-76`）；点右上角 `#theme` 可切亮色并持久化 `toolbox.theme`，再点恢复暗色（`24-light-theme-security.png`，恢复后 `theme=dark, stored=dark`）。
- WCAG 对比度（页面内按相对亮度公式实测，`24-theme-contrast.json`）：暗色可见控件 **7.31–16.61:1**（正文 16.61、切换器 14.97、hidden 徽标 10.75、提示条 16.61、主按钮 8.28、状态 7.31；徽标胶囊计算值 5.90）；亮色 **4.66–15.53:1**（正文 14.61、切换器 15.53、hidden 徽标 4.66、提示条 14.61、主按钮 5.93、次要计数/状态 4.93；徽标胶囊 5.23）。均达到普通文本 AA 4.5:1（11px 加粗徽标按普通文本计亦通过）。
- 错误页不跟随主题，见 **F3**；错误页桌面两列布局缺陷见 **F2**；英文 hidden 行挤压见 **F4**。
- 两档均无横向滚动：桌面 security `scrollW=1280`（`01` JSON）、general `scrollW=1265 ≤ 1280`（含纵向滚动条槽，`35-en-hidden-wrap.json` backZh/general）；移动 security/错误页均 390。

### 用例 7：控制台 / 网络 / 隐私 —— PASS

**控制台（`34-console-warn-error.json`，全量会话 `warn+error`）**：共 10 条 `error`，**全部是 `Failed to load resource: 400 (Bad Request)` 资源错误**，可逐条归因于本次有意构造的负向测试：网络日志中 9 次非法 profile 文档导航（`bogus`×6、空值×1、重复参数×1、XSS payload×1，含用例 2 批量验证、截图复核与错误页暗色/窄屏/桌面探针）+ XOR 畸形 hex 的 `POST /api/run` 400 一次（03:36:26）；英文错误页走 curl 核验（`http-checks-en.txt`），不产生浏览器控制台记录。**无任何 JS 未捕获异常、无 console warning、无 CSP 违规报告**（`34-network-summary.json` `cspViolation:false`）。

**网络（`34-network-requests-raw.json`，107 条）**：

- Host 统计：**107 / 107 全部为 `127.0.0.1:8849`，外部域名 / CDN / 字体 / 统计脚本请求数 = 0**。
- 静态资源全部成功：`/static/app.css` 24、`/static/app.js` 15、`/static/jsonloss.js` 15、`/static/favicon.svg` 3（**favicon 200，无 404**）。
- `/api/catalog` 21 次，其中 2 次 `net::ERR_ABORTED` 为竞态用例预期中止；其余 200。
- `POST /api/run` 4 次（base64 / xor 成功 / totp 校验 / xor 畸形输入），传输层均完成；经 fetch 钩子读取真实 HTTP 状态为 200×3、400×1（`32-regression-runs.json`、`33-xor-biz-error.json`）。
- 所有响应带前述 CSP 等安全头；CSP 为 `default-src 'self'`，与零外部请求互相印证。

**secret 隐私（`27-secret-storage.json`，主世界 + 隔离世界双读）**：

- 在 security 的 `crypto.xor` 密钥框输入 `test-secret-123`（14 字符，`27-secret-entered.png` 可见圆点），随后依次：切到 student → 搜索 `jwt` → 点语言链接整页重载为 `?lang=en&profile=student#crypto.xor`。
- 重载后读取 `localStorage`：**仅 3 个允许键** `toolbox.profile=student`、`toolbox.theme=dark`、`toolbox.lang=en`；`sessionStorage={}`；`document.cookie=""`。
- 主世界与隔离世界对全部存储键值做 `test-secret-123` 子串扫描：**均无泄漏**（`mainWorldLeak:false / isolatedWorldLeak:false`）；URL 中也不含该串。
- 静态审计补充：`app.js` 无 `sessionStorage`、无 `innerHTML/insertAdjacentHTML/document.write/eval`；`fetch` 仅同源 `/api/run`（`app.js:315`）与 `/api/catalog`（`:533`）；密码框仅在业务响应 `ok:true` 后清空（`app.js:177-183,326`）。

**`/api/run` 请求体（`32-regression-runs.json`）**：三次成功提交与一次 400 提交的 body 均**恰好为 `{"tool":...,"args":{...}}` 两个顶层键，无 `profile` 字段**（`hasProfile:false`）；URL query 仅 `?lang=en`（`app.js:315-318`）。

### 用例 8：general 经典页回归 —— PASS（附 F5）

- 打开 `/`（存储被清后）：**10 个 canonical 组**（encoding/hash/crypto/numeric/text/format/time/network/interpreter/misc）、**首屏 0 个 details 展开**、**10 个快捷入口**（`28-general-home.png`、`16-general-lang-href.json`）。
- `encoding.base64` 输入 `hello` 运行：结果区为 JSON 字符串 `"aGVsbG8="`，fetch 钩子记录响应信封 `{"ok":true,"result":"aGVsbG8="}`（`29-base64-run.png`、`32-regression-runs.json`）。
- `crypto.xor`（模式 encode、明文 `abc`、密钥 `k`）：`ok:true`，密文 `0a0908`（与 `a^k=0x0a, b^k=0x09, c^k=0x08` 一致），成功后密钥框 `value=""`、`type=password`（`30-xor-success-cleared.png`）。
- 业务失败保留密码（构造成功）：`crypto.xor` 切 decode，输入非法 hex `!!!@@@###`、密钥 `k`，服务端 **HTTP 400** 返回 `{"ok":false,"error":{"code":"invalid_hex","message":"Enter an even number of consecutive hexadecimal digits."}}`，结果区加 `.error` 红底样式，**密钥框值保留为 `k`**（`32-xor-biz-error-retain-full.png`、`33-xor-biz-error.json`），与 `app.js:177-183` 仅在 `ok===true` 清空的逻辑一致。
- TOTP 错误码的语义差异见 **F5**（错误验证码在本工具中是信封 `ok:true` + `result.valid:false`，密码框会被清空）。

---

## 4. 问题清单（分级）

### Blocker

无。

### Major

#### F1【Major】徽标胶囊被计数覆盖、带徽标组右侧计数永不更新、清空后徽标不可恢复（security / student 两视角首屏必现）

- **位置**：`toolbox/web/static/app.js:118`（`group.querySelector("summary span").textContent = count;`）；DOM 顺序根因 `toolbox/web/views.py:100-105`（SSR）与 `toolbox/web/static/app.js:402-410`（客户端）；触发点 `app.js:543`（catalog 应用后）、`:596`（input）、`:599`（初始化）；徽标配置 `toolbox/perspectives/profiles/security.json:16-17`、`toolbox/perspectives/profiles/student.json:61-62`；测试漏网 `tests/js/app_filter.test.mjs:72-84`。
- **复现步骤**：
  1. 打开 `http://127.0.0.1:8849/?profile=security`，不做任何输入，观察 `sec-crypto` 组 summary；
  2. 导出该 summary 全部 span 的 `className/textContent`；
  3. 搜索框输入 `jwt` 后再次导出并截图；
  4. 清空搜索框后再次截图；
  5. 切到「学生视角」重复步骤 1–2。
- **实测**：见 §3-用例 4 与证据 `01/02/03/04/05` 系列 JSON+PNG。security 首屏 `[{group-badge,"14"},{"","14"}]`；搜 jwt 后 `[{group-badge,"1"},{"","14"}]`；清空后徽标仍为 `14`；student 首屏徽标 `13` + 计数 `13`。无徽标组（sec-network 等）计数全部正确，影响面严格限定为 2 个徽标组。
- **影响**：
  - 「新 / New」徽标特性在 JS 加载后的 security、student 两视角完全失效（SSR 原始 HTML 正确，属客户端回归）；
  - 这两个组首屏出现两个相同数字（14/14、13/13），搜索时胶囊显示可见数、右侧计数停在总数，形成错误的计数表达；
  - 徽标被覆盖后无任何恢复路径（除非整页刷新，而刷新后又立即被覆盖）；
  - 不影响工具查找、打开与运行，故不定 Blocker；但属于旗舰 security 视角首屏即见的错误数据，定 **Major**。
- **修复建议（仅供开发参考，本次未改代码）**：给计数 span 增加稳定类名（SSR `views.py:105` 与 `app.js:408` 同步加 `class="group-count"`），`app.js:118` 改为 `group.querySelector("summary .group-count").textContent = count;`；徽标 span 不参与计数写入（如需在搜索时隐藏徽标，可单独切 `hidden`，清空后恢复）；在 `tests/js/app_filter.test.mjs` 的 `makeGroup` 中为带徽标组建模 badge span 与 count span 两个桩，补“首屏徽标文本不被覆盖 / 搜索时计数 span 更新 / 清空后徽标恢复”三条断言。

### Minor

#### F2【Minor】400 错误页在桌面端落入全局两列网格，标题与错误码并排、按钮错位

- **位置**：全局 `main { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }`（`toolbox/web/static/app.css:164-172`）命中错误页根元素 `<main class="error-page">`（`toolbox/web/views.py:239`）；`.error-page`（`app.css:396-419`）只设宽度/居中/卡片外观，**未重置 `display` 与 `grid-template-columns`**。
- **实测（1280×800）**：卡片 672px 居中（x=304）；`<h1>` 位于第 1 列 (x=337,y=137,w=294)，`<p class="error-profile-id">` 与 `<code>bogus</code>` 被自动放到第 2 列同一行 (x=650,y=137,w=294)；两个操作按钮所在的第三个 `<p>` 落到第 2 行第 1 列（`25-error-theme-responsive.json`、`07-error-bogus-zh.png`、`25-error-dark-os.png`）。与“居中卡片、标题/错误码/按钮纵向堆叠”的设计不符，但无横向溢出（`scrollWidth=1280`）、文字可读。
- **窄屏正常**：≤68rem 媒体查询 `app.css:275-278` 改单列，390px 下 h1(y142) → 错误码(y228) → 按钮(y293) 纵向堆叠，`scrollWidth=390`（`26-error-mobile-390.png`）。
- **建议**：为 `.error-page` 增加 `display:block; grid-template-columns:none;`（或错误页改用独立容器类，不套用全局 `main` 网格）。

#### F3【Minor】错误页不跟随暗色主题 / 已保存主题，暗色系统偏好下仍为浅色

- **位置**：错误页是独立极简 HTML（`views.py:229-246`），只引 `app.css`、不加载 `app.js`，因此不会执行 `applyTheme()`（`app.js:63-76`），`<html>` 无 `data-theme`；`app.css` 中暗色仅由 `:root[data-theme="dark"]`（`app.css:27-47`）提供，**全仓 CSS 无 `prefers-color-scheme` 媒体查询**（系统暗色仅在 `app.js:15` 用于初始判定）。
- **实测**：本机系统偏好为 dark、主应用为暗色时，`?profile=bogus` 错误页 `document.documentElement.dataset.theme === null`，body 仍为浅色变量 `rgb(246,248,252)`、卡片纯白（`25-error-dark-os.png`、`25-error-theme-responsive.json`）。对比度仍达标（正文 14.61:1、次要错误码 `#63718a` on `#fff` 约 4.93:1），无白底白字；问题是暗色模式下的视觉跳变与主题一致性。
- **建议**：错误页内联极小段主题初始化脚本（读 `localStorage.toolbox.theme` 与 `prefers-color-scheme` 后给 `<html>` 加 `data-theme`），或在服务端渲染错误页时按 Cookie / `?lang` 之外的主题偏好输出 `data-theme`（注意错误页 CSP 为 `default-src 'self'`，内联脚本会被 CSP 拦截，优先用外链小 JS 或服务端判定）。

#### F4【Minor】英文界面下 hidden 结果行工具名被压成 22px 窄列、逐词竖排（仅桌面侧栏）

- **位置**：`.hidden-results a` 为 flex（`app.css:351-358`），徽标 `.hidden-tool-badge{flex:none;white-space:nowrap}`（`:361-370`），名称 `.hidden-tool-name{flex:1;min-width:0;overflow-wrap:anywhere}`（`:360`）；侧栏宽 272px，结果行内容宽仅约 195px。
- **实测（security + en，搜 color）**：徽标「Not in this perspective」宽 141px，名称列被压到 **22px**，「Color format converter」以约每词/每字符换行、名称高 **195px**（`35-en-hidden-wrap.json`、`15-security-en-hidden.png`、`35-en-hidden-wrap.png`）；无横向溢出（`scrollWidth=clientWidth=195`），功能正常。中文名称（如「颜色格式互转」）因 CJK 可任意断行，表现可接受（`09-hidden-color-search.png`、`23-focus-notice-button-full.png`）；390px 抽屉内可用宽度更大，换行约 3 行，不严重。
- **建议**：让徽标在窄行换行到名称下方（如 `flex-wrap:wrap`，徽标 `margin-left:auto`），或允许徽标 `white-space:normal` / 缩短英文文案（如 `Not in view`），并给名称设置合理 `min-width` 与 `overflow-wrap:break-word`。

#### F5【Minor】TOTP 校验验证码错误时，密钥与验证码仍被清空（信封 `ok:true` + `valid:false` 语义错位）

- **位置**：清空逻辑只判断信封 `data.ok === true`（`app.js:177-183`、调用点 `app.js:326`）；TOTP 工具把“验证码不匹配”建模为 HTTP 200 + `{"ok":true,"result":{"mode":"totp_verify","valid":false,...}}`（`32-regression-runs.json` 第三次运行）。
- **实测**：填合法 Base32 密钥 `JBSWY3DPEHPK3PXP` 与错误码 `000000` 提交后，结果区显示 `"valid": false`（业务校验失败），但 `secretValue` 与 `codeValue` 均变为空（`31-totp-fail-retain.png`）；用户重试需重新输入较长的 Base32 密钥。作为对照，信封级 `ok:false`（XOR 畸形 hex，HTTP 400 `invalid_hex`）时密钥正确保留为 `k`（`32-xor-biz-error-retain-full.png`、`33-xor-biz-error.json`），说明“失败保留”机制本身有效，缺口在工具结果内的业务失败标志未被纳入判断。
- **影响**：仅体验问题，且清空密码框属于偏保守的安全行为，不构成泄密；但与 `app.js:175` 注释“失败（含网络错误）保留输入以便修正”的意图在“校验不通过”场景下不完全一致。
- **建议**：对 `result.valid === false`（或工具约定的 `result.ok === false`）这类业务失败也跳过清空，或在 TOTP 校验失败时保留 `secret`、仅清空 `code`；补充对应 node 测试。

### Nit

#### F6【Nit】「查看全部工具」切回 general 后保留搜索词，导航仍被过滤为单组

- **位置**：`app.js:579-581` 提示条按钮仅调用 `switchProfile(PROFILE_GENERAL)`，未清空 `#search.value` / 未触发 `filterTools()`。
- **实测**：security 搜「颜色」→ 点提示条「查看全部工具」后已切到 general、提示条消失、导航重建为 10 组，但搜索框仍为「颜色」，过滤后仅 `misc` 组可见（`11-view-all-general.json` `searchValue:"颜色"`、`visibleDetails:["misc"]`、`11-view-all-general.png`）；手动清空后 10 组恢复（`11b-general-after-clear.json`）。
- **建议**：点击该按钮时同步清空搜索框并执行一次 `filterTools()`，使“查看全部工具”名副其实；若有意保留搜索上下文，可在按钮文案或提示中说明。

---

## 5. Console / Network / 隐私摘要

| 项目 | 结果 |
|---|---|
| Console error 总数 | 10，全部为预期负向测试产生的 HTTP 400 资源错误（非法 profile 错误页导航 9：bogus×6/空×1/重复×1/XSS×1；XOR 400 接口 1）；**0 个 JS 异常、0 warning** |
| CSP 违规 | **0**（控制台无 `Refused to ... Content Security Policy`；响应头 CSP 逐字为 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`） |
| 外部请求 | **0**（107/107 均为 `127.0.0.1:8849`；无外部域名 / CDN / 字体 / 统计 / 外部图片） |
| favicon | `/static/favicon.svg` 200（3 次），无 404 |
| 中止请求 | 2 条 `/api/catalog?profile=frontend|ops` `net::ERR_ABORTED`，竞态用例预期（`app.js:525` AbortController） |
| 存储 | 仅 `toolbox.lang` / `toolbox.theme` / `toolbox.profile` 三个非密键；`sessionStorage` 空、Cookie 空；测试密钥串在主世界 / 隔离世界均无残留 |
| `/api/run` 请求体 | 4 次均为 `{"tool":...,"args":{...}}`，**无 `profile` 顶层字段**；query 仅 `?lang=` |
| 服务端日志 | `%TEMP%\toolbox8849.err.log` 为空；`toolbox8849.out.log` 仅启动地址一行，无服务端异常 |

---

## 6. 证据文件清单（`audit/evidence-perspectives/`）

### 6.1 截图（35 张，PNG）

| 文件 | 内容 |
|---|---|
| `01-security-badge-onload.png` | security 首屏：sec-crypto 徽标被覆盖为 14、右计数 14（缺陷现场） |
| `02-student-badge-bug.png` | student 首屏：stu-crypto 徽标被覆盖为 13、计数 13 |
| `03-security-jwt-filter.png` | 搜 jwt：胶囊 1、右侧计数仍 14 |
| `04-security-cleared.png` | 清空后胶囊为 14，「新」未恢复 |
| `05-race-final-security.png` | 连切三视角竞态后最终 security |
| `06-switch-failed-status.png` | 切换失败红色状态提示 |
| `07-error-bogus-zh.png` | 400 错误页桌面端两列错位（全页） |
| `08-error-xss-escaped.png` | XSS payload 转义为文本（全页） |
| `09-hidden-color-search.png` | 「颜色」hidden 结果 + 琥珀徽标 |
| `10-hidden-notice.png` / `10-hidden-notice-full.png` | 取色器面板 + 琥珀提示条（视口 / 全页） |
| `11-view-all-general.png` | 切 general 后搜索词仍在、仅 misc 组可见 |
| `11b-general-cleared.png` | 清空搜索后 general 10 组折叠 |
| `12-frontend-hidden-morse.png` | frontend 搜 morse 的 hidden 结果 |
| `13-ops-hidden-lisp.png` | ops 搜 lisp 的 hidden 结果 |
| `14-security-en.png` | security 英文界面（全页，徽标同样被覆盖为 14） |
| `15-security-en-hidden.png` | 英文 hidden 结果名称逐词竖排（F4） |
| `18-mobile-drawer.png` | 390px 抽屉打开、切换器与搜索框不重叠 |
| `19-mobile-drawer-ops.png` | 抽屉内切到 ops，10 组重建、抽屉保持打开 |
| `20-mobile-after-link.png` | 点工具链接后抽屉关闭、CIDR 面板可见 |
| `21-focus-profile-switch.png` | Tab 聚焦视角下拉的焦点环 |
| `22-focus-search.png` | Tab 聚焦搜索框的焦点环 |
| `23-focus-notice-button.png` / `23-focus-notice-button-full.png` | 提示条按钮键盘焦点环（视口 / 全页） |
| `24-light-theme-security.png` | 亮色主题 security + 提示条 |
| `25-error-dark-os.png` | 系统暗色偏好下错误页仍为浅色（全页，F2/F3） |
| `26-error-mobile-390.png` | 390px 错误页单列堆叠（全页） |
| `27-secret-entered.png` | XOR 密钥框输入 test-secret-123（圆点掩码） |
| `28-general-home.png` | general 经典首页：10 组折叠 + 10 快捷（英文 UI） |
| `29-base64-run.png` | base64 hello → aGVsbG8= |
| `30-xor-success-cleared.png` | XOR 成功后密钥框清空（全页） |
| `31-totp-fail-retain.png` | TOTP 校验 valid:false 后密钥/验证码被清空（F5） |
| `32-xor-biz-error-retain.png` / `32-xor-biz-error-retain-full.png` | 信封 ok:false（invalid_hex）后密钥保留 |
| `35-en-hidden-wrap.png` | 英文 hidden 行名称列 22px 竖排特写（F4） |

### 6.2 数据与日志（JSON / TXT / HTML）

- HTTP 层：`http-checks.txt`、`http-checks-en.txt`、`http-checks-reconcile.txt`（含早期匹配器 MISS 方向澄清）、`catalog-security.json`、`ssr-security.html`、`ssr-security-en.html`、`ssr-general.html`、`error-xss-escaped.html`、`error-bogus-en.html`
- 用例 1/4：`01-security-onload-dom.json`、`02-student-onload-dom.json`、`03-security-jwt-dom.json`、`04-security-cleared-dom.json`、`05-security-cidr-dom.json`、`05-race-result.json`、`06-switch-failure.json`
- 用例 2/3：`07-error-pages.json`、`09-hidden-color-search.json`、`10-hidden-notice.json`、`11-view-all-general.json`、`11b-general-after-clear.json`、`12-frontend-hidden-morse.json`、`13-ops-hidden-lisp.json`
- 用例 5/6：`14-language-en.json`、`16-general-lang-href.json`、`18-mobile-drawer.json`、`21-keyboard-tab-sequence.json`、`24-theme-contrast.json`、`25-error-theme-responsive.json`、`35-en-hidden-wrap.json`
- 用例 7/8：`27-secret-storage.json`、`28-regression-runs.json`（首次中断现场，含 home 数据）、`32-regression-runs.json`（三次运行完整请求/响应与 body 键检查）、`33-xor-biz-error.json`、`34-console-warn-error.json`、`34-network-requests-raw.json`、`34-network-summary.json`、`34-environment.json`
- 早期会话日志（被 34 号全量日志取代，保留备查）：`01-console-warn-error.json`、`01-network-requests.json`

---

## 7. 合规、回收与遗留说明

1. 本次仅新建 `audit/evidence-perspectives/` 目录与本报告；**未修改**任何产品代码、测试、`docs/`（含 `docs/FEATURE_TRIAGE.md`）、`audit/evidence-x/`、`screenshots/` 下任何既有文件，未执行 `git add/commit`（`git status` 中产品代码的 `M` 条目为开发 Agent 既有未提交改动，非本次产生；`audit/phase2-perspectives-functional-review.md` 为并行审核产物，未读未改）。
2. 8849 服务进程树已回收：`Stop-Process -Id 39152,43540 -Force`（39152 无子进程），复查两 PID 均退出，`Get-NetTCPConnection -LocalPort 8849` 无任何连接（含非 Listen 状态），HTTP 访问被积极拒绝。
3. 禁碰项确认：PID 1888（wslrelay，启动于 2026-12-27 15:11:49）仍存活，8765 端口仍由其监听，全程未对其执行任何操作。
4. `%TEMP%` 下本次产生的 `p8849\` 与 `toolbox8849.out.log/.err.log` 为会话内临时文件，保留未删；未删除 `%TEMP%` 中任何非本会话遗留文件。
5. 截图工具说明：`tab.screenshot({full:true})` 在页面滚动后偶发 sticky 顶栏重复的合成伪影（如 `30/31` 全页图），属截图工具合成问题，非产品缺陷；相关结论均以 CDP DOM 实测 JSON 与视口截图为准。
