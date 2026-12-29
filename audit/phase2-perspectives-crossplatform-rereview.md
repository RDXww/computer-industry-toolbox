# Phase2 事项2「专业视角投影层」修复后定向浏览器复审报告（Rereview）

- 审核角色：独立跨平台 / 浏览器审核 Agent（只审不改；本次仅新建 `audit/evidence-perspectives-rereview/` 与本报告，未修改任何产品代码 / 测试 / 文档，未执行 git 写操作）
- 复审时间：2026-12-28 04:05 – 04:19（UTC+8，Asia/Shanghai；浏览器控制台时间戳 UTC 20:09 – 20:14）
- 被审版本：工作区未提交修复波，`HEAD = 3de3aae`（复审前后均未变）；`toolbox/web/static/app.js`、`toolbox/web/static/app.css`、`toolbox/web/views.py` 为修复波修改文件（`git status` 显示 ` M`）
- 被审服务：本次新起 **端口 8851**（`py -3 -B -m toolbox --port 8851 --no-browser`），`py.exe` PID **21740** → `python.exe` PID **42908**（无子进程）；`GET /api/profiles` 200，stderr 空、stdout 仅启动行
- 浏览器：内置 Chromium（gcu `browserId='bib'`），UA `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36`；系统 Windows 11 家庭版中文版、`prefers-color-scheme: dark`、系统缩放 125%
- 视口：CDP `Emulation.setDeviceMetricsOverride` 两档——1280×800 dpr1（全页截图物理 1600×1000）、390×844 `mobile:true` dpr2；`setEmulatedMedia` 亮色模拟仍返回 `UNSUPPORTED_CAPABILITY`（见 F3 说明，按任务约定不算 FAIL）
- 证据目录：`audit/evidence-perspectives-rereview/`，首轮复审 **52 个文件（23 PNG + 29 JSON）**；N1 补记（8852）新增 **14 个（7 PNG + 7 JSON）**；N4 补记 2（8853）新增 **21 个（10 PNG + 11 JSON）**；合计 **87 个文件（40 PNG + 47 JSON）**；原始 `audit/evidence-perspectives/` 75 个文件全程只读、未改动

---

## 0. 总结论

# 结论：PASS（修复波 5 项全部实测通过；回归抽查通过；F5 按裁定维持）

| 修复项 | 结论 | 一句话证据 |
|---|---|---|
| **F1 / M1 徽标与计数选择器** | **PASS** | security 与 student 首屏徽标恒为「新/New」、计数独立正确；jwt 过滤只更新 `.group-count`，徽标不变；清空恢复；切视角重建后仍正确；无徽标组计数行为不变（`r01–r05b`、`r04b`） |
| **F2 错误页桌面两列错位** | **PASS**（附 N2 说明） | 1280 下 h1 / 错误码段 / 按钮段 y=137 / 207 / 256 严格纵向堆叠，不再同排；重复参数页与 390px 窄屏同样堆叠，无横向滚动（`r06–r08`） |
| **F3 错误页跟随暗色** | **PASS** | 系统暗色下 body `#10151f`、卡片 `#191f2d`，对比度 7.31–16.61:1；CSSOM 证实新媒体块仅命中 `body:has(> main.error-page)` 与 `.error-page`，主应用 `:root` / `[data-theme="dark"]` 未改（`r06`、`r09`） |
| **F4 英文 hidden 行挤压** | **PASS** | 桌面英文 security/frontend 名称恢复单行 171×22（行高 21.7），徽标换行至第二行右缘对齐；390 抽屉、中文、student 密码搜索均无溢出（`r10–r13b`） |
| **F6「查看全部工具」清搜索** | **PASS** | 点击后搜索框立即清空、hidden 容器与提示条消失、切回 general 且 10 组全部可见、URL 去 `profile` 保 `#misc.color`（`r14`） |
| **F5 TOTP 清空密钥（WON'T-FIX 裁定）** | **维持裁定，不计 FAIL** | `app.js:177-181,326` 仍只按信封 `ok:true` 清空；`tests/js/secret_clear.test.mjs:178-202` 锁定该保守策略；`node --test tests/js/` **28/28 通过** |
| **回归抽查** | **PASS** | 竞态 AbortController 中止+失败回退正常（`r15/r16`，边界观察见 N3）；中英切换保 profile+hash（`r17`）；XSS 仍转义 400（`r18`）；`/api/run` 请求体恰为 `{tool,args}`（`r19`）；77 请求全同源、外部 0、CSP 违规 0、favicon 200、console 仅 4 条预期 400（`r20`） |

**最终计数（经 N1 补记 8852、N4 补记 2 8853 两轮定向复核后）：Blocker 0 ｜ Major 0 ｜ Minor 0（N1、N4 均已修复关闭）｜ Nit 2（N2 错误页按钮同排属原设计、N3 合成重入守卫边界在真实 UI 不可达）。**

> 修复波复审时曾记录：Blocker 0 ｜ Major 0 ｜ Minor 1（N1，既有问题、非本次回归；**已于 2026-12-28 凌晨修复并经 8852 定向复核关闭，见文末「补记」**）｜ Nit 2（N2、N3）；N1 复核另记 N4（Minor，英文徽标组摘要挤压/词中断行），**N4 亦已于 8853 结构化修复并复核 PASS，见文末「补记 2」**。

> 若发布质量门把 N1（英文徽标组侧栏 16px 横向溢出，修复前旧版同样存在）计入本次范围，则整体可记 **PASS-WITH-NITS**；但它不在 F1–F6 修复范围内、非修复波引入，故修复复审结论为 **PASS**。

> **【2026-12-28 凌晨 N1 补记结论】N1 几何缺陷复核 PASS（英文 security/student 的 nav `scrollWidth=clientWidth=237`、越界元素 0、chevron 回到内容盒内），N1 关闭；补记另记录 1 项新 **Minor N4**（英文徽标组 h2 列被压至 66px、折 5–6 行并出现 `Cryptogr/aphy` 词中断行，徽标/计数/箭头相对多行标题垂直居中、偏离首行；无溢出、无重叠、无功能影响，不阻断 N1 验收）。当前累计：Blocker 0 ｜ Major 0 ｜ Minor 1（N4）｜ Nit 2（N2、N3）。实测与证据见文末补记及 `r21–r26` 文件。**

> **【补记 2 更新 · 最终】N4 已按「`.summary-title` + `.summary-meta` 两段结构、徽标组 `has-badge` 换行」方案修复，8853 真实 Chromium 复核 PASS（英文徽标组摘要 118/138px → 83px，标题 2 行完整单词、meta 第二行右对齐，无溢出/重叠，F1/F4/F2/F3 回归通过，node 28/28）。N1、N4 均关闭；最终计数 Blocker 0 / Major 0 / Minor 0 / Nit 2（N2、N3）。详见文末「补记 2」与 `r27–r33` 证据。**

---

## 1. 修复项逐条实测

### 1.1 F1（Major）徽标被计数覆盖 —— PASS

**代码复核（只读）**：计数 span 已在两处加类名 `group-count`——服务端 `toolbox/web/views.py:105`（`<span class="group-count">{n}</span>`，位于 badge span `views.py:100` 之后）；客户端 `toolbox/web/static/app.js:408-410`（先建 badge `:402-407`，再建 `count.className="group-count"`）。选择器已改为 `app.js:118` `group.querySelector("summary .group-count").textContent = count;`；样式收敛为 `app.css:155` `summary .group-count { margin-left:auto; ... }`。

**真实浏览器实测（1280×800，未做任何输入的首屏）**：

| 视角 / 状态 | summary 内 span 实测（className → textContent） | 证据 |
|---|---|---|
| security 首屏 `sec-crypto` | `group-badge → "新"`；`group-count → "14"`（两个 span 独立，不再是两个 14） | `r01-security-onload.json/.png` |
| security 首屏 `sec-network`（无徽标对照） | 仅 `group-count → "5"` | `r01` JSON |
| security 输入 `jwt` | 徽标 **仍为「新」**；计数 span 更新为 `"1"`；可见链接 1；`sec-encoding` 同步为 1 | `r02-security-jwt.json/.png` |
| security 清空搜索 | 徽标「新」仍在；计数恢复 `"14"`；8 组展开态还原（7 开、`sec-advanced` 折叠） | `r03-security-cleared.json/.png` |
| security 输入 `cidr` | 无徽标组 `sec-network` 计数 5→**1**；被隐藏的 `sec-crypto` 徽标保持「新」、计数 span 为 `0`（旧版徽标会被写成 0，现也不再被覆盖） | `r03b-security-cidr.json` |
| student 首屏 `stu-crypto` | `group-badge → "新"`；`group-count → "13"` | `r04-student-onload.json/.png`、`r04b-student-badge-scrolled.json/.png`（滚动特写：徽标胶囊 25×19 位于 (157,562)，计数 13 位于 (193,562)） |
| student 输入 `jwt` | `stu-crypto` 徽标「新」不变、计数 `"1"`；`stu-encoding` 计数 1（jwt 解码工具） | `r05-student-jwt.json/.png` |
| student → 切回 security（DOM 重建） | 8 个 `sec-*` 组重建，`sec-crypto` 徽标「新」+ 计数 14，搜索框为空，URL `?profile=security` | `r05b-security-rebuilt.json/.png` |

- 截图目视：`r01` 中「新」为蓝色胶囊、右侧独立数字 14；`r02` 搜 jwt 后胶囊仍为「新」、数字变 1；`r04b` student 同样正确。
- 全仓徽标组仍仅 2 个（`security.json:16-17`、`student.json:61-62`），影响面与上轮一致，现已全部修复。
- 测试侧：`node --test tests/js/` 全量 **28 tests / 28 pass / 0 fail**（含 `app_filter.test.mjs` 与 `secret_clear.test.mjs`）。

### 1.2 F2（Minor）错误页桌面两列网格错位 —— PASS（按钮组排列见 N2）

修复：`toolbox/web/static/app.css:400-401` `.error-page { display: block; ... }`，覆盖全局 `main { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); }`（`app.css:164-172`）。

**1280×800 实测 `?profile=bogus`（`r06-error-bogus-desktop.json/.png`）**，全部元素 x=337、宽 606（卡片内容盒）：

| 块 | y | bottom | 与上一块关系 |
|---|---|---|---|
| `h1` | 137 | 193 | — |
| `p.error-profile-id`（含 `code=bogus`） | 207 | 230 | 纵向在下，不同排 |
| `p`（两个 `.error-action` 按钮） | 256 | 300 | 纵向在下，不同排 |

`h1CodeSameRow=false`、`codeActionsSameRow=false`、`h1AboveCode=true`、`codeAboveActions=true`；`scrollWidth=1280` 无横向滚动。截图 `r06` 目视标题、`bogus`、按钮组依次居中堆叠。

**重复参数 `?profile=security&profile=ops`（`r07-error-dup-desktop.json/.png`）**：h1 y=137；该场景无单个非法值，`<code>` 为空，其 `p` 高度 0（y=207）；按钮段 y=218，仍在 h1 下方，无两列并排，`scrollWidth=1280`。空 code 段保留的外边距造成约 11px 间隙，属可接受的轻微留白，未单列问题。

**390×844 移动档 `?profile=bogus`（`r08-error-mobile390.json/.png`）**：卡片 (0,101,390×245)；h1 (33,142,325×56)、code 段 (33,212,325×23)、按钮段 (33,261,325×44) 纵向堆叠；`scrollWidth=390`，无溢出；暗色同样生效。

### 1.3 F3（Minor）错误页跟随系统暗色 —— PASS

- **计算样式（系统暗色偏好，`r06`）**：`body` 背景 `rgb(16,21,31)` = **#10151f**、文字 `rgb(240,244,255)` = #f0f4ff；`main.error-page` 背景 `rgb(25,31,45)` = **#191f2d**；`code` 为 `rgb(157,174,200)` = #9daec8；主按钮文字 `rgb(16,28,55)` on 底 `rgb(147,181,255)` = #93b5ff。与修复说明的色值量级一致。
- **WCAG 对比度（页内相对亮度公式实测）**：正文/body 16.61:1、卡片正文 14.97:1、错误码 code 7.31:1、主按钮 8.28:1、次按钮 14.97:1，均超 AA 4.5:1。
- **CSSOM 作用域静态确认（`r06` `mediaRules`）**：样式表中唯一的 `(prefers-color-scheme: dark)` 媒体块（源码 `app.css:429-449`）仅含两条规则选择器 `body:has(> main.error-page)` 与 `.error-page`，`errorScopeOnly=true`；其余 4 个媒体块均为既有响应式断点（68rem/52rem/36rem/30rem），与主题无关。
- **主应用主题未被改动**：CSSOM 同时取到 `:root` 与 `:root[data-theme="dark"]` 两条规则（`r06.rootRules`）；源码复核 `app.css:1-47` 亮色 `:root` 变量与 `:root[data-theme="dark"]` 变量块保持原样，暗色仍由 `data-theme` + `app.js:63-76` 主题切换驱动，未新增全局 `prefers-color-scheme` 规则。
- **亮色模拟限制（按任务约定记录，不算 FAIL）**：CDP `Emulation.setEmulatedMedia` 仍返回 `UNSUPPORTED_CAPABILITY`（`r09-light-emulation.json`，`lightOk=false`），无法在 gcu 内切换 `prefers-color-scheme: light` 实测；已用静态方式确认亮色默认变量（`app.css:1-26`，`--background:#f6f8fc`、`--surface:#fff` 等）未变，且新暗色块被媒体查询限定，亮色系统下不会命中。

### 1.4 F4（Minor）英文 hidden 结果行挤压 —— PASS

修复：`app.css:352-361` 锚点 `flex-wrap:wrap; row-gap:.3rem`；`app.css:363` 名称 `flex:1 1 auto; min-width:0`；`app.css:364-374` 徽标 `flex:0 0 auto; margin-left:auto; white-space:nowrap`。

**桌面 1280 英文 security 搜 `color`（`r10-en-hidden-color.json/.png`）**：

- 结果锚点 (52,360) 195×61；名称 `.hidden-tool-name` 矩形 **171×22**，`lineHeight=21.7px`，`scrollHeight=clientHeight=22`，**单行可读**（修复前为 22px 宽、195px 高逐词竖排）；
- 徽标 141×20 位于第二行（top=393 ≥ 名称 bottom=389），其右缘 **235 与名称右缘 235 完全对齐**（相对内容盒右对齐；锚点 border-box 右缘 247 含 12px 内边距，此前脚本按 border-box 比对的 `badgeRightAlignedToAnchor:false` 为判定口径误差，原始几何数据正确）；
- 侧栏宽 272、`sidebarScrollWidth=271`，文档 `scrollWidth=1280`，无横向溢出。

**桌面 1280 英文 frontend 搜 `morse`（`r11-en-hidden-morse.json/.png`）**：几何与 color 完全同型（名称 171×22 单行，徽标换行右对齐），文本 `Morse code / Not in this perspective`。

**390×844 移动抽屉英文 security 搜 `color`（`r12-mobile-hidden.json/.png`）**：`#drawer.open=true`，锚点宽 260、名称 236×22 单行、徽标换行，`documentElement.scrollWidth=390`，无溢出、无重叠。

**中文不劣化**：security 搜「颜色」（`r13-zh-hidden-color.json/.png`）名称 171×22 单行、徽标 104 宽换行；student 搜「密码」（`r13b-student-password.json/.png`）命中 `stu-crypto` 2 个普通导航链接，`overflowRows=[]`、`scrollWidth=1280`。

### 1.5 F6（Nit）「查看全部工具」清空搜索 —— PASS

真实路径：security 中文页搜 `color` → 点 `#hidden-results a[href="#misc.color"]` → 提示条出现（`r14-f6-viewall.json` pre 段：文案「「颜色格式互转」不在当前视角的分类中，但仍可直接使用。」、按钮「查看全部工具」、搜索值 `color`、hash `#misc.color`）→ 真实点击 `#profile-notice-general`。

点击后（post 段 + `r14-f6-viewall.png`）：

- 搜索框 `value=""`；`#hidden-results a` 数量 0、容器子节点 0；`#profile-notice.hidden=true`；
- 下拉值 `general`，导航重建为 **10 个 details 且 10 个全部可见**（encoding/hash/crypto/numeric/text/format/time/network/interpreter/misc），快捷入口 10 个，状态文案为空；
- URL 为 `http://127.0.0.1:8851/?lang=zh-CN#misc.color`：**profile 参数已移除、`#misc.color` hash 保留**（语言参数保留，符合预期）；取色器面板仍展开可用。
- 代码：`app.js:581-589` 点击处理先清 `search.value`、立即 `filterTools()`，再 `switchProfile(PROFILE_GENERAL)`；catalog 应用后 `app.js:544` 再次 `filterTools()`。

---

## 2. 回归抽查

### 2.1 视角快速切换竞态与失败回退 —— PASS（合成重入边界见 N3）

**竞态（`r15-race.json/.png`）**：在主世界注入 fetch 记录器后，于同一同步任务内连续派发 `frontend → ops → security` 三个 `change`（与上轮 `audit/evidence-perspectives/05-race-result.json` 同方法）。结果：

- `frontend` 的 `/api/catalog` 记录 `aborted:true, error:"AbortError"`（`app.js:526` 旧 controller `abort()` 生效）；
- `ops` 请求 200 并被应用；第三个 `security` 事件被 `app.js:558` 的 `profileId === currentProfile` 守卫丢弃（详见 N3），最终 DOM 与 URL 为 ops（10 个 `ops-*` 组、6 快捷、`?profile=ops`），**无旧响应覆盖新视图**，下拉 `disabled=false`、状态为空；
- 防陈旧覆盖守卫 `app.js:540`（`if (controller.signal.aborted) return;`）与 `finally` 恢复（`:552-553`）代码未变。

**失败回退（`r16-failure-fallback.json/.png`）**：主世界注入 fetch 包装，令 `profile=ops` 的 catalog `Promise.reject(new TypeError('simulated offline'))`，随后真实 `selectOption` 选择「运维与 SRE」。应用捕获非 Abort 错误后：下拉值回退 `security`、`disabled=false`、`#profile-status`（`role=status`）显示「视角切换失败，请检查服务后重试。」，导航保持 8 个 `sec-*` 组 + 8 快捷，URL 不变。gcu `selectOption` 因应用自动回退抛出 `ACTION_FAILED: Select did not reach the requested state`，属预期，已用 DOM 复核。

### 2.2 中英切换保 profile/hash —— PASS（`r17-lang-en.json/.png`）

中文 security 页带 `#crypto.jwt` 点 `#language` 后：URL `?lang=en&profile=security#crypto.jwt`，`html lang=en`，JWT fieldset（`data-tool="crypto.jwt"`）可见；`sec-crypto` 徽标英文为 **New**、计数 14；下拉标签 `Perspective`；可见 CJK 文本仅语言切换链接自身的「中文」（目标语言名，预期）。切回中文未在本轮重复（上轮已验证，且本次未改语言逻辑）。

### 2.3 XSS 错误页转义 —— PASS（`r18-xss.json/.png`）

`?profile=<img src=x onerror="window.__xss=1">`：导航 `responseStatus=400`；主世界 `window.__xss === undefined`；`img` 元素 0、带 `onerror` 属性元素 0、`script` 0；`<code>` 的 `textContent` 为原始 payload，`innerHTML` 为 `&lt;img src=x onerror=&quot;window.__xss=1&quot;&gt;`；截图 `r18` 显示为等宽文本，无元素注入。

### 2.4 `/api/run` 请求体 —— PASS（`r19-run-body.json/.png`）

真实 UI 操作 general（实际按存储偏好恢复为 security 视角，不影响结论）`encoding.base64` 输入 `hello` 点 Run：`POST /api/run?lang=en`，请求体逐字为

```json
{"tool":"encoding.base64","args":{"text":"hello","mode":"encode"}}
```

顶层仅 `tool` / `args` 两键，**无 `profile` 字段**；响应 `200 {"ok":true,"result":"aGVsbG8="}`，结果区显示 `"aGVsbG8="`，耗时 4.9ms。

### 2.5 Console / Network / CSP / favicon —— PASS（`r20-console-warn-error.json`、`r20-network-raw.json`、`r20-network-summary.json`）

- 网络请求 **77 条，host 全部为 `127.0.0.1:8851`，外部域名 / CDN / 字体 / 统计请求 0**；状态分布 `ok` 76 + `net::ERR_ABORTED` 1（竞态用例预期中止的 frontend catalog）；`/static/favicon.svg` 状态 ok（200，无 404）。
- console `warn+error` 共 **4 条 error，全部是 `Failed to load resource: 400 (Bad Request)`**，时间戳对应：bogus 桌面错误页、重复参数错误页、390 移动错误页、XSS 错误页各 1（`r06/r07/r08/r18`）；**无 JS 未捕获异常、无 warning、无 CSP 违规**（`cspViolationInLogs=false`，响应 CSP 仍为 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`，与零外部请求互证）。
- 服务端 `%TEMP%\toolbox8851.err.log` 为空，stdout 仅启动行。

### 2.6 F5 维持裁定确认（不计 FAIL）

- 代码接线未变：`app.js:177-181` `clearSecretsAfterResponse(data, root)` 仅在 `data && data.ok === true` 时清空密码框，调用点 `app.js:326`；`ok:false` / 网络错误分支保留输入（`:328` catch 不清空）。
- 锁定测试仍在：`tests/js/secret_clear.test.mjs:178-202` 用例名即「200 business-false result (valid/match=false) still clears because envelope ok:true」，注释明确引用 **N-6 裁定**：TOTP/JWT `valid=false`、PBKDF2 `match=false` 均为 200 + `ok:true` 业务结果，密码框同样清空；同文件 `:159-176` 锁定 `ok:false` / 网络错误保留。
- `node --test tests/js/` 全量 28/28 通过。本次未就 F5 重新计缺陷。

---

## 3. 新发现 / 观察问题

### N1【Minor，既有问题，非本次修复波回归；✅ 2026-12-28 凌晨已做最小 CSS 修复并经 8852 定向复核关闭，见文末「补记：N1 修复复核」】桌面英文界面两个徽标组侧栏出现 13–16px 横向溢出与横向滚动条

- **现象与实测**（`r21-nav-horizontal-overflow.json/.png`、`r21-nav-overflow-scope.json`、`r21c-nav-overflow-student-general.json`）：
  - 1280×800、英文 security：`nav.clientWidth=237 / scrollWidth=253`（溢出 16px）；唯一越界元素是 `sec-crypto` 摘要末尾 chevron `svg`（right=265，摘要 right=245，越界 20px）；`sec-crypto` 摘要 `scrollWidth=249 / clientWidth=229`（+20）。
  - 英文 student：`nav` 溢出 13px，越界组为 `stu-crypto`。
  - 英文 general（无徽标组）：溢出 0；中文 security：溢出 0；390×844 抽屉英文 security：溢出 0；所有场景 `documentElement.scrollWidth === innerWidth`，**页面级无横向滚动**，仅侧栏 `nav` 内部出现横向滚动条。
- **复现**：`http://127.0.0.1:8851/?lang=en&profile=security`（或 `profile=student`），桌面宽度下观察左侧栏底部滚动条；根因是摘要行 flex 不换行（`app.css:94-95` 对 `summary` 设 `display:flex;align-items:center`，`:148` 设 gap/padding，`:155` 计数 `margin-left:auto`，徽标样式 `:332-342`），长英文组名 + `New` 徽标 + 计数 + chevron 的最小内容宽度超过 272px 侧栏。
- **是否回归**：**否**。修复前证据 `audit/evidence-perspectives/14-security-en.png`（8849 旧版）左下角已可见同一横向滚动条（当时徽标还被错误覆盖为两个 14）。F1 修复只改 span 类名与选择器，未改摘要 flex 结构。
- **影响**：英文桌面端两个徽标组的摘要行右侧 chevron 轻微越界、侧栏出现横向滚动条；文字与功能不受影响，中文与移动端正常。
- **建议（仅供参考，本次未改）**：为 `summary` 增加 `flex-wrap:wrap; row-gap:.25rem`，或给 `summary h2 { min-width:0; flex:1 1 auto; }` 并允许徽标/计数在窄宽下换行；修复后补英文桌面截图回归。

### N2【Nit，设计确认】错误页两个操作按钮仍在同一行（与任务书字面「两个按钮纵向堆叠」存在解释差异）

- 实测 `r06`：两个 `.error-action` 按钮矩形为 (516,256,132×44) 与 (663,256,102×44)，**y 相同、横向排列**（间距 16px）；它们是 `views.py:242-243` 放在同一个 `<p>` 内的 inline-flex 按钮组（`app.css:414-423`），属原有居中按钮组设计，并非 F2 的两列 grid 错位。
- F2 要修的「h1 与错误码同排、按钮段落到第二列」已消除（见 §1.2）。若编排者要求两个按钮也必须上下堆叠，可给错误页按钮段加 `display:flex; flex-direction:column; align-items:center; gap:.6rem`；当前视觉为标准居中双按钮组，不影响可读性与响应式，故仅记 Nit。

### N3【Nit，健壮性 / 测试可达性】同步重入的视角切换事件可能丢弃「切回当前已提交视角」的请求

- 现象（`r15`）：同一同步任务内连发 frontend→ops→security 三个 `change` 时，第三个 `security` 被 `app.js:558` 的 `if (profileId === currentProfile) return;` 丢弃——`currentProfile` 只在 catalog 成功应用后于 `app.js:520` 更新，在途期间仍为初始值 `security`；最终 ops 请求完成并应用，UI 与 URL 一致、下拉恢复可用，无陈旧响应覆盖。
- **用户可达性评估**：真实 UI 不可达——首次 change 的同步处理会在 `app.js:530` 将 `profileSwitch.disabled=true`，请求在途期间下拉框禁用，鼠标/键盘无法再次触发 `change`；AbortController（`:526`）与 aborted 守卫（`:540`）仍保证任何重叠请求下最后完成的有效响应才会应用。该问题仅在程序化 `dispatchEvent` 重入或未来出现不经过禁用下拉的调用方时暴露。
- 与上轮差异：上轮同方法（`audit/evidence-perspectives/05-race-result.json`）记录到 frontend/ops 均 aborted、security 200 应用；当前代码因上述守卫行为不同（可能来自修复波期间对切换逻辑的调整，HEAD 同为 3de3aae，无法从 git 区分波次）。
- **建议**：如需对所有调用方保证 last-request-wins，可在发起请求时同步记录 `requestedProfile`（或去掉相等守卫、改由 AbortController 统一取消），并补一条「在途期间重入切回原视角」的 node/浏览器测试。

---

## 4. 证据文件索引（`audit/evidence-perspectives-rereview/`，合计 87 个 = 首轮 52 + N1 补记 14 + N4 补记 21）

- **F1 徽标**：`r01-security-onload.json/.png`、`r02-security-jwt.json/.png`、`r03-security-cleared.json/.png`、`r03b-security-cidr.json`、`r04-student-onload.json/.png`、`r04b-student-badge-scrolled.json/.png`、`r05-student-jwt.json/.png`、`r05b-security-rebuilt.json/.png`
- **F2/F3 错误页**：`r06-error-bogus-desktop.json/.png`、`r07-error-dup-desktop.json/.png`、`r08-error-mobile390.json/.png`、`r09-light-emulation.json`
- **F4 hidden 行**：`r10-en-hidden-color.json/.png`、`r11-en-hidden-morse.json/.png`、`r12-mobile-hidden.json/.png`、`r13-zh-hidden-color.json/.png`、`r13b-student-password.json/.png`
- **F6**：`r14-f6-viewall.json/.png`
- **回归**：`r15-race.json/.png`、`r16-failure-fallback.json/.png`、`r17-lang-en.json/.png`、`r18-xss.json/.png`、`r19-run-body.json/.png`、`r20-console-warn-error.json`、`r20-network-raw.json`、`r20-network-summary.json`
- **N1 溢出排查**：`r21-nav-horizontal-overflow.json/.png`、`r21b-mobile-en-nav.png`、`r21-nav-overflow-scope.json`、`r21c-nav-overflow-student-general.json`
- **N1 修复补记（8852，2026-12-28 凌晨，14 个）**：`r21-n1-security-en.json/.png`、`r22-n1-student-en.json/.png`、`r23-zh-security.json` + `r23-zh.png`、`r23b-zh-student.json/.png`、`r24-en-general.json/.png`、`r25-mobile390.json/.png`、`r26-f1-jwt-after-n1.json/.png`
- **N4 结构化修复补记 2（8853，2026-12-28 凌晨，21 个）**：`r27-n4-security-en.json/.png`、`r27b-n4-security-toggle.json/.png`、`r27c-n4-student-en.json/.png`、`r27d-n4-client-rebuild.json`、`r28-zh-security.json/.png`、`r28b-zh-student.json/.png`、`r29-n4-general-en.json/.png`、`r30-n4-mobile390.json/.png`、`r31-regression-jwt.json/.png`、`r32-regression-hidden.json/.png`、`r33-regression-error.json/.png`

---

## 5. 合规与回收确认

1. 本次仅新建 `audit/evidence-perspectives-rereview/`（52 文件）与本报告；未修改产品代码、测试、`docs/`、`audit/evidence-perspectives/`（75 文件）、`audit/evidence-x/`、`screenshots/`、并行 Agent 的 `audit/phase2-perspectives-functional-review.md`，未执行任何 `git add/commit`（`git status -- audit` 仅显示两个 `??` 新目录/报告与既有未跟踪文件）。
2. 8851 进程树已回收：`Stop-Process -Id 42908,21740 -Force`（42908 无子进程），2 秒后两 PID 均退出；`Get-NetTCPConnection -LocalPort 8851` 无任何条目，`Invoke-WebRequest http://127.0.0.1:8851/` 连接被积极拒绝。
3. 禁碰项完好：PID **1888（wslrelay，启动于 2026-12-27 15:11:49）** 全程未操作，仍存活；**8765** 仍由其监听。
4. `%TEMP%\toolbox8851.out.log/.err.log` 为本次会话重定向文件，保留未删；未删除 `%TEMP%` 中任何非本会话遗留文件，未触碰 8849 旧会话临时文件。

---

## 补记：N1 修复复核（2026-12-28 凌晨，端口 8852）

- **触发**：实现者对 N1 做最小纯 CSS 修复（工作区未提交，`HEAD` 仍为 `3de3aae`），要求定向复核；本轮仅新建/覆盖 `audit/evidence-perspectives-rereview/` 内本补记证据并追加本报告，未修改任何产品代码 / 测试 / 文档，未执行 git 写操作。
- **被审服务**：新起 **8852**（`py -3 -B -m toolbox --port 8852 --no-browser`，项目根启动），`py.exe` PID **45248** → `python.exe` PID **32804**（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe -B -m toolbox --port 8852 --no-browser`），另有控制台子进程 conhost PID 20368；`GET /api/profiles` HTTP 200（2300 字节），stderr 空、stdout 仅启动行 `http://127.0.0.1:8852/`。
- **浏览器 / 视口**：内置 Chromium（gcu `browserId='bib'`，UA Chrome/147.0.0.0，Windows 11 中文版、系统深色、OS 缩放 125%）；CDP `Emulation.setDeviceMetricsOverride` 两档——1280×800 dpr1、390×844 `mobile:true` dpr2（`setEmulatedMedia` 仍为 UNSUPPORTED_CAPABILITY，本轮无需亮色模拟）。gcu `full:true` 桌面截图物理 1600×1000、移动档 488×1264（OS 缩放所致），所有几何判定以 `tab.evaluate` 返回的 CSS 像素矩形为准。时间窗 2026-12-28 04:22–04:30（UTC+8）。

### 补记 1　修复代码只读复核（`toolbox/web/static/app.css`）

- `summary h2` 新增 `min-width: 0; overflow-wrap: anywhere;`（`app.css:154-163`，含 N1 修复注释；**未设 flex-grow**，短标题时徽标仍紧随标题）。
- 新增 `summary > svg { flex: 0 0 auto; }`（`app.css:164`）；`summary .group-count` 增加 `flex: 0 0 auto`（`app.css:165`，原有 `margin-left:auto` 保留）；`summary .group-badge` 为 `flex: 0 0 auto`（`app.css:342-343`）。
- 真实浏览器计算样式复核：`sec-crypto summary h2` 为 `min-width:0px; overflow-wrap:anywhere; flex:0 1 auto`；徽标、计数、两个 `svg`（分类图标 + chevron）计算值均为 `flex:0 0 auto`，与修复说明一致。

### 补记 2　修复前后几何对比（1280×800，英文，nav = `#tool-list`）

| 视角 / 组 | 指标 | 修复前（8851，`r21-nav-overflow-scope.json` / `r21c-...json`） | 修复后（8852，本轮 JSON） | 判定 |
|---|---|---|---|---|
| English **security** | `nav.clientWidth / scrollWidth` | 237 / **253**（+16，有横向滚动条） | **237 / 237**（0） | ✅ 消除 |
|  | `sec-crypto summary` scroll/client | 249 / 229（+20） | **229 / 229**（0） | ✅ |
|  | chevron `right` | **265**（超摘要/nav 内容盒右缘 245 共 **20px**；超 nav 边框右缘 259 共 **6px**，即任务书所指「越界 6px」） | **235**（内容盒右缘 245 之内 10px、nav 边框右缘 259 之内 24px） | ✅ 回盒 |
|  | nav 内越界后代元素 | 唯一为 `sec-crypto` 末尾 chevron | **0 个**（`overflowers=[]`） | ✅ |
| English **student** | `nav.clientWidth / scrollWidth` | 237 / **250**（+13） | **237 / 237**（0） | ✅ 消除 |
|  | `stu-crypto summary` scroll/client | 246 / 229（+17） | **229 / 229**（0） | ✅ |
|  | chevron `right` | **262**（超内容盒右缘 245 共 17px；按 nav 外框右缘 259 计约越界 3px） | **235**（盒内） | ✅ |
|  | nav 内越界后代元素 | `stu-crypto` chevron | **0 个** | ✅ |
| 两视角页面级 | `documentElement.scrollWidth` vs `innerWidth` | 1280 = 1280（仅 nav 内部横向滚动） | 1280 = 1280（无任何横向滚动条） | ✅ 不劣化 |

修复后截图：`r21-n1-security-en-fixed.png`（1600×1000，sec-crypto 在首屏）、`r22-n1-student-en-fixed.png`（已将 stu-crypto 滚动入镜）；完整几何：`r21-n1-security-en.json`、`r22-n1-student-en.json`（含每个摘要子元素的 x/right/w/h、computed flex、h2 行数、相邻摘要间距与重叠检测）。

### 补记 3　任务书四条验收逐项

1. **英文 `?profile=security` 无横向溢出、chevron 在盒内 —— PASS。** nav `scrollWidth=clientWidth=237`、`scrollLeft=0`；内容盒左右缘 16/245；摘要 `x=16 right=245 w=229`，五个子元素右缘依次为分类图标 47、h2 124、徽标 182、计数 207、chevron 235，全部 ≤245；`overflowers=[]`；截图目视 nav 仅余纵向滚动条。
2. **英文 `?profile=student` 同样无溢出 —— PASS。** nav 237/237；`stu-crypto` 摘要 229×138、`scrollWidth=clientWidth=229`，chevron right=235；`overflowers=[]`、`overlaps=[]`（`r22-n1-student-en.json/.png`）。
3. **不劣化与 F1 保持：**
   - **中文 security / student**：nav 均 237/237、0 越界元素；`sec-crypto` 摘要 229×**79**、h2 80×59（**3 行**），`新` 徽标 25×19（x157–182）+ 计数 14（x193–207）+ chevron（right235）；`stu-crypto` 同为 229×79、h2 80×59（3 行）、`新` + 13（`r23-zh.png`/`r23-zh-security.json`、`r23b-zh-student.png/.json`）。**事实更正**：任务书预期「中文摘要仍单行」与修复前实际不符——修复前 8851 证据 `r01-security-onload.png`（F1 已修、N1 未修）中中文 sec-crypto 已是相同的 3 行折行（「密码学：哈 / 希、口令与 / 令牌」），8849 首轮 `audit/evidence-perspectives/02-student-badge-bug.png` 中中文 stu-crypto 同样为 3 行；本轮 CSS 未改变中文布局，**未见劣化**，且徽标/计数分离正确（旧截图中被 F1 覆盖的数字现恢复为独立的「新」胶囊 + 计数）。
   - **英文 general**：清除 localStorage 中既有的 `toolbox.profile` 后访问 `http://127.0.0.1:8852/?lang=en`，服务端/客户端均为 **10 个 canonical 组**（encoding/hash/crypto/numeric/text/format/time/network/interpreter/misc）、**0 个徽标组**，nav 237/237、0 越界、0 重叠，`docScrollW=1265`（<1280，滚动条占位所致）；普通组摘要高 44px（单行）或 59px（2 行），布局与修复前一致（`r24-en-general.png/.json`）。测试备注：若浏览器存有 `toolbox.profile=student`，裸 `/?lang=en` 会被前端按既有持久化逻辑恢复为 student 并 replaceState 补 `profile=student`（该键为首轮已确认的允许非密键，属既有设计，非本次回归）；清除后即 true general。
   - **390×844 抽屉**：点 `#menu`（`aria-controls="drawer"`）后 `dialog#drawer[open]` 矩形 336×844（x=0）；抽屉内 nav `clientWidth=scrollWidth=312`、内容盒右缘 320、sec-crypto chevron right=310，`overflowers=[]`；`documentElement.scrollWidth=390` 无页面级横向滚动；视角下拉（x16 y87 w304）与搜索框（y158，w251）纵向排列不重叠；抽屉内 sec-crypto 摘要 304×79、h2 141×59（3 行，比桌面 66px 列宽松），徽标/计数/箭头同排且在盒内（`r25-mobile390.png/.json`）。
   - **F1 徽标/计数仍分离**：英文 security 首屏 `[group-badge:"New", group-count:"14"]`、student `["New","13"]`、中文 `["新","14"]`/`["新","13"]`（见上述 JSON）；在英文 security 搜索框真实输入 `jwt` 后，徽标仍为 `New`、计数 span 更新为 `"1"`，清空后恢复 `"14"`，nav 始终 237/237（`r26-f1-jwt-after-n1.png/.json`）。
4. **高度变化、间距与重叠**：全部四个桌面/移动场景 `overlaps=[]`（相邻 `summary` 矩形无相交），`details` 间距仍为既有 `margin-bottom:.5rem` 与 summary padding，无重叠、无裁切、无元素遮挡；但英文两个徽标组摘要高度显著增加，排版密度问题见下方 **N4**。

### 补记 4　新发现 N4【Minor，视觉/排版质量；不阻断 N1 几何验收】英文徽标组标题列被压至 66px、折 5–6 行并出现词中断行，徽标垂直居中偏离首行

- **实测**：英文 security `sec-crypto` 的 `h2` 仅 **66×98（5 行，line-height 19.6px）**，摘要行高 **229×118px**（无徽标普通组为 44px）；英文 student `stu-crypto` 的 h2 **66×118（6 行）**、摘要 **229×138px**。`overflow-wrap:anywhere` 使长单词被硬拆：截图可见 `Cryptogr / aphy:`（`r21-n1-security-en-fixed.png`、`r22-n1-student-en-fixed.png`）。徽标 `New`、计数与 chevron 因 summary 的 `align-items:center`（`app.css:94-95`）相对 5–6 行标题块整体垂直居中，视觉上落在标题第 3 行附近、与标题首行脱节（徽标 x142–182 紧贴 66px 窄列右缘，而非标题首行末端）。
- **成因（只读分析，未改代码）**：摘要为单行 flex（`app.css:94-95`、`:148` gap/padding），徽标、计数、两个 svg 全部 `flex:0 0 auto` 后，h2 是唯一可收缩项，被压到「内容宽 205px − 固定项 92px − 4 个 gap 43px ≈ 66–70px」的剩余宽度；修复前 h2 `min-width:auto` 时其自动最小尺寸为最长词宽度，标题按词折成约 4 行但整行 min-content 仍超宽，表现为 +16/+13px 的 nav 横向溢出与底部横向滚动条（修复前 `r21-nav-horizontal-overflow.png` 可见）。因此「窄列多行 + 徽标居中」在修复前已存在，本次修复**消除了横向溢出、越界与滚动条**，但 `overflow-wrap:anywhere` 引入了词中断行（Cryptogr/aphy）并使英文徽标组摘要更高（118/138px）、断词更碎。
- **影响面**：仅英文两个徽标组（security `sec-crypto`、student `stu-crypto`）；功能、可读性、点击热区、无横向滚动、无重叠均正常；中文（h2 80px/3 行、摘要 79px）、英文 general（无徽标组）、390 抽屉（h2 141px/3 行）均不受影响。
- **建议（仅供参考，本次未改）**：为 `summary` 增加 `flex-wrap:wrap; row-gap:.25rem`，让分类图标 + h2 占第一行（h2 `flex:1 1 100%; min-width:0`），徽标/计数/chevron 在第二行右侧排列；或给 h2 更合理的 flex 基准并允许徽标组在窄宽时整体换行。修复后补英文桌面两视角截图回归。
- **定级理由**：非功能缺陷、非溢出回归、无控制台/网络异常，定为 **Minor（视觉密度与断词观感）**；N1 的既定验收（无溢出、chevron 回盒、不劣化中文/移动端/general、F1 保持）已全部达成，故 **N1 关闭**；N4 是否纳入发布质量门由编排者裁定。

### 补记 5　控制台 / 网络 / 回收确认

- 本轮最终安全页 `tab.dev.logs({levels:['error','warn']})` 返回 **`[]`**（无 error/warn；本轮未访问 400 错误页，故无预期 400 资源错误）。
- `performance.getEntriesByType('resource')` 共 5 条资源，origin 全部为 `http://127.0.0.1:8852`，**外部域名 0**；仅加载 `/static/app.css` 一个样式表，其计算样式证明新 CSS 规则已生效；无 CSP 违规迹象（未触发违规报告）。
- **8852 进程树已回收**：`Stop-Process -Id 32804,45248 -Force` 并清理 conhost 20368；2 秒后三个 PID 均不存在，`Get-NetTCPConnection -LocalPort 8852` 无任何条目，`Invoke-WebRequest http://127.0.0.1:8852/` 连接被积极拒绝。
- **禁碰项完好**：PID **1888（wslrelay，启动于 2026-12-27 15:11:49）** 全程未操作，复核结束后仍存活，**8765** 仍由其监听（owner=1888）。
- 合规：未修改产品代码、测试、`docs/`、`audit/evidence-perspectives/`（首轮 75 文件）、`audit/evidence-x/`、`screenshots/` 与并行 Agent 产物，未执行 git add/commit；`%TEMP%\toolbox8852.out.log/.err.log` 为本会话重定向文件，保留未删，未删除任何非本会话临时文件。
- 本补记新增证据 **14 个文件（7 PNG + 7 JSON）**，证据目录合计 **66 个文件（30 PNG + 36 JSON）**。

**补记总结论：N1 修复 PASS（横向溢出与 chevron 越界已消除，中文/general/移动/F1 均无劣化）；新记录 N4（Minor，英文徽标组摘要挤压与词中断行，非阻断）；N2/N3 维持原 Nit 记录。**

> 编号说明：本「补记：N1 修复复核（8852）」内部的 `### 补记 1–5` 是该轮的小节编号；N4 的最终结构化修复复核为文末顶层章节 **「## 补记 2：N4 结构化修复最终复核（8853）」**，两者层级不同，勿混淆。

---

## 补记 2：N4 结构化修复最终复核（2026-12-28 凌晨，端口 8853）

- **触发**：实现者按补记 1 建议的方向做结构化修复（不再压窄 h2）：`views.py _nav_details`（`views.py:101-111`）与 `app.js buildGroupDetails`（`app.js:397-417`）把 summary 内部改为 `<span class="summary-title">`（分类图标 + h2）与 `<span class="summary-meta">`（徽标 + 计数 + chevron）两段；带徽标组 summary 额外加 `has-badge` class。CSS（`app.css:154-184`）：`.summary-title{flex:1 1 auto;min-width:0}`、`.summary-meta{flex:0 0 auto;margin-left:auto}`；`summary.has-badge{flex-wrap:wrap;row-gap:.3rem}` 且 `summary.has-badge .summary-title{flex:1 1 100%}`，即徽标组第一行图标+完整标题、第二行右侧徽标+计数+箭头；普通组保持单行。
- **只读复核**：上述代码均在工作区（未提交，`HEAD=3de3aae`）；`filterTools()` 选择器仍为 `app.js:118` `group.querySelector("summary .group-count")`（计数 span 现位于 `.summary-meta` 内，后代选择器仍命中）；`node --test tests/js/` 本轮独立复跑 **28 tests / 28 pass / 0 fail**。
- **被审服务**：新起 **8853**（`py -3 -B -m toolbox --port 8853 --no-browser`），`py.exe` PID **39736** → `python.exe` PID **42664**（conhost PID 46704）；`GET /api/profiles` HTTP 200，stderr 空、stdout 仅启动行。
- **浏览器**：内置 Chromium（gcu `browserId='bib'`，Chrome/147，系统深色、OS 缩放 125%）；CDP 模拟 1280×800 dpr1 与 390×844 mobile dpr2；几何均以 CSS 像素 `getBoundingClientRect`/`getComputedStyle` 为准，单词硬断用 Range 逐词 `getClientRects()` 计数（一个单词跨多行即 >1 个 rect）。

### 补记 2-1　逐条实测结果

| # | 验收项 | 结论 | 关键实测（证据文件） |
|---|---|---|---|
| 1a | 英文 security `sec-crypto` 无横向溢出 | **PASS** | nav `clientWidth=scrollWidth=237`（修复前 253、N1 修复后 237）；`overflowers=[]`、`overlaps=[]`、`docScrollW=1280`；summary 229×**83**、`scrollWidth=clientWidth=229`（`r27-n4-security-en.json/.png`） |
| 1b | 标题单词完整、无 `Cryptogr/aphy` 硬断；记录 h2/摘要尺寸 | **PASS** | `.summary-title` flex `1 1 100%`、205×39；h2 **175×39、2 行**（line-height 19.6），逐词 Range 检测 `broken=[]`（无任何单词跨两行）；summary 总高 **83px**，明显小于 N1 方案的 118px（student 由 138→83） |
| 1c | 第二行 meta 右对齐、在盒内、chevron 不越界 | **PASS** | `.summary-meta` 位于第二行（top 401 ≥ title bottom 396），90×19、`right=233`，与摘要内容盒右缘（summary right 245 − padding-right 12 = 233）对齐；`New` 40×19（x142–182）、计数 14 right=207、chevron right=235；chevron 距 summary 边框右缘 10px、距 nav 外框 24px；summary/nav `scrollWidth=clientWidth`，无滚动溢出 |
| 1d | 点击展开/折叠、chevron 旋转、链接可见性 | **PASS** | 真实点击 summary：`open true→false→true`；chevron transform 展开 `matrix(0,1,-1,0,0,0)`（rotate90）↔ 折叠 `none`；折叠截图中组内链接消失、下一组上移，展开后链接恢复（`r27b-n4-security-toggle.json/.png`） |
| 1e | 英文 student `stu-crypto` 同样表现 | **PASS** | nav 237/237、0 越界；summary 229×**83**（N1 方案 138）；h2 **175×39、2 行**、`broken=[]`（"Cryptography Basics: Hashing, Auth & Secrets" 按空格折行）；meta 第二行 right=233，`New`+13，chevron right=235（`r27c-n4-student-en.json/.png`） |
| 2 | 中文 security/student 两行结构、无溢出/重叠、徽标计数正常 | **PASS** | 中文 security `sec-crypto` summary 229×**64**：h2 168 宽**单行**「密码学：哈希、口令与令牌」，meta 第二行右对齐，`新`+14（`r28-zh-security.json/.png`）；中文 student `stu-crypto` summary 229×**83**：h2 175×39 两行「密码学入门：哈希、认证与口令」，`新`+13（`r28b-zh-student.json/.png`）；两视角 nav 均 237/237、`overflowers=[]`、`overlaps=[]` |
| 3 | 英文 general 普通组保持单行、标题左计数右、高度不异常 | **PASS** | 清 `toolbox.profile` 后 `/?lang=en`：10 个 canonical 组、0 个 `has-badge`；nav 237/237；7 个短标题组 summary **h=44 单行**（encoding/crypto/text/format/time/network/interpreter），hash/numeric/misc 三个长标题组 h=59、2 行——与 N4 修复前 `r24-en-general.json` 的高度/h2 宽度**逐组一致**（63/93/83/87/70/95/130/131 等），属原有按词换行而非本次新增；所有组 `meta.secondLine=false`、`title.flex=1 1 auto`（`r29-n4-general-en.json/.png`） |
| 4 | 390×844 抽屉两行布局、无横向滚动 | **PASS** | `#menu` 点击后 `dialog#drawer[open]` 336×844；nav **312/312**、`docScrollW=390`、`overflowers=[]`；下拉（y87 w304）与搜索框（y158）不重叠；sec-crypto summary 304×83，h2 **250×39 两行**、`broken=[]`，meta 第二行 right=308（=320−12），chevron right=310 在 summary right=320 内（`r30-n4-mobile390.json/.png`） |
| 5a | 回归：jwt 过滤计数与徽标（DOM 结构变更后选择器仍命中） | **PASS** | 真实输入 `jwt`：sec-crypto 内 `.group-count` 文本变 `"1"`、`.group-badge` 仍为 `New`（`countSelectorHit=true`）；清空后恢复 `New`+`14`；搜索态 nav clientW=247（滚动条因内容变短消失）且 scrollW=247，清空后恢复 237/237（`r31-regression-jwt.json/.png`） |
| 5b | 回归：F4 hidden 结果行 | **PASS** | 英文 security 搜 `color`：`#hidden-results.hidden-results` `display:grid` 可见，1 条结果「Color format converter」+ 徽标「Not in this perspective」，href `#misc.color`；名称单行、徽标在下一行，nav 247/247、docScrollW=1280 无溢出（`r32-regression-hidden.json/.png`） |
| 5c | 回归：F2/F3 错误页 | **PASS** | `?lang=en&profile=bogus` → **HTTP 400**，`main.error-page` `display:block`，h1(337,137,606×56) / code(621,211,37×16) / actions(337,256,606×44) 纵向堆叠（`stacked=true`）；body `rgb(16,21,31)`=#10151f、卡片 `rgb(25,31,45)`=#191f2d，对比度 h1 14.97 / code 7.31 / 按钮文字 8.28:1；`body > main.error-page` 直接子级成立；重复参数 `?profile=security&profile=ops` 同样 **400**、block、纵向堆叠（code 为空时 actions 上移至 y218）（`r33-regression-error.json/.png`）。两按钮仍同排（y=256，x=517/675），即 **N2 原设计，维持 Nit** |
| 5d | 回归：客户端 `buildGroupDetails` 重建路径 | **PASS** | 下拉 `#profile-switch` 选 Student（真实 selectOption，无报错）：URL 变 `?lang=en&profile=student` 且无整页刷新，8 组由 app.js 重建；stu-crypto 同为 `group-summary has-badge`、229×83、h2 175×39 两行无硬断、meta 第二行 right=233、New+13；普通组 stu-program `title.flex=1 1 auto`、meta 同行；nav 237/237（`r27d-n4-client-rebuild.json`） |
| 5e | console / 网络 / 测试 | **PASS** | 普通页与视角切换后 `dev.logs(error,warn)=[]`；全程仅有的 2 条 error 为两次故意访问错误页产生的预期 `400 Bad Request` 资源日志（UTC 20:40:10 / 20:40:23），无 JS 异常、无 CSP 违规；普通页 4 条 resource 全部同源 `127.0.0.1:8853`、外部域名 0；`node --test tests/js/` 28/28 |

### 补记 2-2　观察项（不计新增缺陷）

- 展开态 chevron 因图标盒尺寸（CSS 宽 .95rem=15.2px、高度约 18.4px）旋转 90° 后，其变换包围盒右缘（235）比 `.summary-meta` 布局右缘（233）多约 2px；但 chevron 仍在 summary 边框（right=245）内 10px，且 summary/nav 的 `scrollWidth===clientWidth`，不产生可滚动溢出，截图目视无越界。该现象在 N4 修复前各轮同样存在，属既有图标尺寸/旋转的亚像素表现，仅作记录。
- 中文 security 徽标组标题在 100% 标题行内可单行容纳（摘要总高 64px），中文 student 因标题更长折 2 行（83px）；两者均为按空格/字符的正常换行，无硬断词、无重叠。

### 补记 2-3　回收与合规

- **8853 进程树已回收**：`Stop-Process` 结束 python PID 42664、py PID 39736 及 conhost PID 46704；复查无任何 8853 连接（拆除瞬间曾见临时条目，稍后 `Get-NetTCPConnection` 已无记录）、无命令行含 8853 的 python/py 进程，HTTP 积极拒绝；`%TEMP%\toolbox8853.err.log` 为空。
- **禁碰项完好**：PID **1888（wslrelay，启动于 2026-12-27 15:11:49）** 全程未操作，复核后仍存活，**8765** 仍由其监听（owner=1888）。
- 未修改产品代码 / 测试 / `docs/` / 旧证据目录（`evidence-perspectives/` 75 文件、`evidence-x/`、`screenshots/`）与并行 Agent 产物，未执行 git add/commit；`%TEMP%\toolbox8853.out.log/.err.log` 为本会话日志，保留未删。
- 本轮新增证据 **21 个文件（10 PNG + 11 JSON，r27–r33 系列）**，证据目录合计 **87 个文件（40 PNG + 47 JSON）**。

**补记 2 总结论：PASS。N4 结构化修复在真实 Chromium 1280×800 与 390×844 下全部达标——溢出保持为 0、英文徽标组摘要由 118/138px 降至 83px 且标题单词完整、meta 第二行右对齐在盒内、展开折叠与客户端重建正常；F1/F4/F2/F3 回归通过，console 无 JS 错误、无外部请求，node 28/28。最终问题计数：Blocker 0 / Major 0 / Minor 0（N1、N4 均关闭）/ Nit 2（N2 原设计、N3 不可达合成边界）。**
