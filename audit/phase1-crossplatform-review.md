# Phase 1 跨平台适配 + 真实浏览器审核报告

- **审核角色**：Phase 1 独立审核员（跨平台适配 + 真实浏览器验收，只读源码；仅新增 `audit/` 下证据与本报告）
- **审核日期**：2026-12-27 22:31–22:56（UTC+8，长沙）
- **项目根（含中文+空格路径，同时作为验收用例）**：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`
- **基线提交**：`9d753a6ea5cf36258b15e3212634658ecb267d1a`（短 `9d753a6`，2026-12-27 22:24:21 +0800，提交说明：Phase1 53 工具 + 无损 JSON 前端 + 下载按钮 + README 与启动脚本）
- **审核范围**：Windows 11 本机双解释器测试、启动脚本、真实浏览器逐项验收、可移植性静态扫描；Linux 云主机（Python 3.10.12 / 3.12.11、Node 22.24.0）亲自复核。**不含** Phase 2 的 Rust 改写（本阶段未做任何代码修改）。
- **审核结论（总）**：**PASS-WITH-NITS** —— Blocker 0 / Major 0 / Minor 2 / Nit 4，另有 3 项观察（非缺陷）。Windows 与 Linux 门禁均为 **PASS-WITH-NITS**；浏览器功能验收**全部通过**，唯一意外 console 红错为 `/favicon.ico` 404（Minor-1）。

> 证据目录：`audit/evidence-x/`（Windows 原始日志、23 张浏览器截图、HTTP/网络/CSP 证据、下载件副本、Linux 复核日志）。Linux 组织者旧证据 `audit/evidence-linux/linux-evidence.log` 仅作对照，所有 Linux 结论均为本审核员重新执行所得，见 `evidence-x/linux-review.log`。

---

## 1. 审核环境

| 项 | Windows 本机 | Linux 云主机（env-id=`vm`） |
|---|---|---|
| 系统 | Microsoft Windows 11 家庭版 中文版，Build 26300，x64 | Linux 6.6.95.bck.4-rc6-amd64 x86_64（Debian 系） |
| Shell | PowerShell 7.6.4（Bash 工具在本机禁用） | Bash（`sh`/`bash`/`dash` 均可用） |
| Python | `py -3` = **3.13.0**（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`）；PATH `python` = **3.13.16**（Doubao 运行时） | `/usr/bin/python3.10` = **3.10.12**；`python3` = `/opt/python3.12/bin/python3` **3.12.11** |
| Node.js | v22.23.2 | v22.24.0（`/opt/nodejs/22/bin/node`） |
| 浏览器 | 内置 Chromium 内核浏览器（`omni_device_use`，browserId=`bib`；自动化环境未取到具体 Chromium 版本号） | 无 GUI 浏览器，仅 curl/HTTP + 自动化测试 |
| 其他 | Git Bash `C:\Program Files\Git\bin\sh.exe`；cargo/rustc 已装（本阶段未使用） | 分发包 `toolbox-phase1.tar.gz`（757,835 B，155 个 tar 条目） |

**服务与进程卫生**：Windows 审核服务固定 `http://127.0.0.1:8812`（PID 47548，Python 3.13.0，`py -3 -B -m toolbox --port 8812 --no-browser`），结束后已 `Stop-Process` 回收，`Get-NetTCPConnection -LocalPort 8812` 确认释放、PID 退出。审核期间发现 **8811 端口**另有 `py -3 -B -m toolbox --port 8811 --no-browser`（PID 47412/46112）非本审核员启动，**未触碰**；8765 端口 PID 1888（WSL 中继）按要求**未触碰**。测试产生的 `C:\Users\<user>\Downloads\toolbox-interpreter.stack_vm.json` 已在哈希核对后删除；`%TEMP%\toolbox-review-x\` 临时目录已清理；自建浏览器标签已关闭。

---

## 2. 执行命令清单（摘要，原始输出见证据目录）

### 2.1 Windows

```powershell
# 全量测试（两个解释器各一次）
py -3 -B -m unittest discover -s tests -t . -q
python -B -m unittest discover -s tests -t . -q
node --test tests/js

# 启动脚本字节/语法/实测
#   字节：CR/LF 计数、BOM 前三字节、非 ASCII 字节计数
& "C:\Program Files\Git\bin\sh.exe" -n start.sh
cmd /c "<项目根>\启动工具箱.bat --help"
Start-Process cmd /c "启动工具箱.bat --port 8813 --no-browser"   # 真实启动冒烟后回收

# 服务与 HTTP 安全边界（8812）
py -3 -B -m toolbox --port 8812 --no-browser
Invoke-WebRequest http://127.0.0.1:8812/ ; /api/tools ; /static/jsonloss.js
#   坏 Origin / 坏 Host / 404 / 非法 lang / 重复 JSON 键 / 1.1MiB 体 / numeric.bytes

# 真实浏览器（omni_device_use + CDP）
#   首页/语言持久化、stack_vm i64、lisp 千位整数、复制 spy、下载 Blob+真实落盘、
#   搜索/主题/390px 响应式抽屉、performance 资源 + getNetworkRequests + dev.logs、
#   CSP 内联脚本/样式探针、encoding.jwt 与 numeric.bytes 成功+错误态
```

### 2.2 Linux 云主机（详见 `evidence-x/linux-review.log`）

```bash
sha256sum toolbox-phase1.tar.gz                       # 与期望值比对
tar -xzf toolbox-phase1.tar.gz -C /tmp/tb-verify && diff -rq 解包树 审计目录
/usr/bin/python3.10 -B -m unittest discover -s tests -t . -q
python3 -B -m unittest discover -s tests -t . -q      # 3.12.11
node --test tests/js
sh -n start.sh && bash -n start.sh && dash -n start.sh
file start.sh 启动工具箱.bat ; tr -cd '\r' < 文件 | wc -c
mkdir -p "../中文 空格 目录-xreview" && cp -a 项目/. 目标/  # 中文+空格全新副本
(cd 目标 && /usr/bin/python3.10 -B -m unittest discover -s tests -t . -q)
sh ./start.sh --port 8812 --no-browser                # curl 冒烟后按端口回收
sh "../中文 空格 目录-xreview/start.sh" --port 8813     # 中文空格路径启动冒烟
ss -ltnp | grep 8812                                   # 确认仅绑定 127.0.0.1
```

---

## 3. Windows 测试结果

| 测试 | 解释器/运行时 | 结果 | 原始日志 |
|---|---|---|---|
| `unittest discover -s tests -t . -q` | Python **3.13.0**（`py -3`） | **Ran 258 tests in 5.403s — OK**（exit 0） | `evidence-x/win-unittest-py3.log` |
| 同上 | Python **3.13.16**（PATH `python`，Doubao 沙箱） | **Ran 258 tests in 6.058s — OK**（exit 0） | `evidence-x/win-unittest-pathpython.log` |
| `node --test tests/js` | Node **v22.23.2** | **tests 11 / pass 11 / fail 0 / skipped 0**（exit 0） | `evidence-x/win-node-tests.log` |

> 说明：`-q` 模式下 unittest 仅输出汇总行（故日志仅含分隔线与 `Ran/OK`），不是输出被截断。

---

## 4. 启动脚本审核（Windows `.bat` 与 `start.sh`）

### 4.1 字节级检查（Windows 本机实测）

| 文件 | 大小 | CR 数 | LF 数 | BOM | 非 ASCII 字节 | `file` 判定（Linux 侧复核） |
|---|---:|---:|---:|---|---:|---|
| `启动工具箱.bat` | 611 B | **29** | 29（全部 CRLF） | 无（前三字节 `40 65 63` = `@ec`） | **0（纯 ASCII）** | `DOS batch file, ASCII text, with CRLF line terminators` |
| `start.sh` | 656 B | **0** | 26（LF） | 无（`23 21 2f` = `#!/`） | 0 | `a /usr/bin/env sh script, ASCII text executable` |

- `.gitattributes:3-6` 规定 `*.sh eol=lf`、`*.bat/*.cmd/*.ps1 eol=crlf`，与工作区字节现状一致；`*.png/*.ico/*.tar.gz` 标记 binary。
- `start.sh`：`sh -n`、`bash -n`（Windows Git Bash）以及 Linux `sh -n`/`bash -n`/**`dash -n`** 均退出 0；脚本 `set -e`、`cd "$(dirname "$0")"`、对 `python3`/`python` 分别做 **≥3.10 版本门槛探测**（`start.sh:8-18`），`exec "$PY" -B -m toolbox "$@"` 透传参数，POSIX 兼容。
- `启动工具箱.bat`：`chcp 65001 >nul`（`启动工具箱.bat:4`）、`cd /d "%~dp0"`（`:3`，正确处理中文+空格路径）、失败时 `pause` 保窗（`:28`）。`cmd /c "<绝对路径>\启动工具箱.bat --help"` **退出码 0**，中文帮助在 UTF-8 代码页下显示正常；另用 `Start-Process cmd /c 启动工具箱.bat --port 8813 --no-browser` 做真实启动冒烟：`GET /api/tools` 返回 200 且 53 个工具，随后回收（8813 已释放）。

### 4.2 发现的脚本问题

- **Minor-2（见 §8）**：`.bat:8-12` 的 `py -3` 分支只探测启动器是否存在，**未做 ≥3.10 版本门槛校验**即 `goto run`；`python` 回退分支（`:14`）反而有版本校验。在“`py -3` 默认指向 3.8/3.9、但 PATH 上另有合格 Python”的多版本机器上会误选旧解释器。审核机 `py -3=3.13.0`，**本机未复现**，属代码路径确定的边缘环境缺陷。

---

## 5. 真实浏览器验收（Windows 内置 Chromium，重点项）

> 方法：先以 `py -3 -B -m toolbox --port 8812 --no-browser` 起服务，再用 `omni_device_use` 操作内置浏览器；DOM 断言走 `tab.evaluate`（隔离世界），主世界取证（`window.ToolboxJSON`、fetch/Clipboard 钩子、CSP 探针）走 CDP `Runtime.evaluate`；网络用 `performance.getEntriesByType('resource')` + `tab.getNetworkRequests()`，console 用 `tab.dev.logs`。截图 23 张已归档 `evidence-x/win-*.png`，清单见 `evidence-x/screenshot-manifest.txt`，终检 JSON 见 `evidence-x/browser-final-check.json`。

### 5.1 首页、分组、数量与中英双语（对应任务 A.3.a）—— 通过

- 中文默认（`lang="zh-CN"`、`Content-Language: zh-CN`）；首页渲染 9 个 `<details>` 分组、**53 个工具链接**，计数文案“共 53 个工具”，分组计数 encoding 11 / hash 9 / numeric 4 / text 7 / formats 3 / time 4 / network 5 / interpreter 4 / misc 6（与 `/api/tools` 原始 JSON 一致，`evidence-x/api-tools.json`）。截图 `win-01-home-zh.png`、`win-01b-home-initial-narrow.png`。
- 点 **English** 后：`<html lang="en">`、标题 “IT Toolbox”、搜索占位符 “Search tools…”、按钮 “Run / Download result / Copy result”、菜单与主题 `aria-label` 全部变英文；`localStorage.toolbox.lang="en"`。截图 `win-02-home-en.png`。
- 刷新后保持英文；裸 `http://127.0.0.1:8812/` 被 `restoreLanguage()` 用 `location.replace` 跳到 `/?lang=en`（语言偏好持久化与恢复正确）。截图 `win-03-lang-persist.png`。随后已切回中文（`stored=zh-CN`）。

### 5.2 大整数无损（i64 上限 + 千位整数）—— 通过（协议层/UI/复制/下载四处一致）

**(1) `interpreter.stack_vm`，i64 最大值**

- 程序：`push 9223372036854775807` / `dup` / `print`（默认 `step_limit=100000`）。
- 结果区完整显示 `9223372036854775807`（`instructions[0].operand`、`output`、`stack[0]` 三处一致），**无** `9223372036854776000` 舍入、无科学计数法；耗时约 15.1 ms（补拍复跑 4.2 ms）。截图 `win-04-i64-stackvm.png`、`win-04b-i64-result.png`、`win-20-i64-result-stacked.png`。
- CDP 主世界取证：服务端原始响应为**裸整数 token**；`ToolboxJSON.parseLossless` 对 `stack[0]`/`operand` 返回 `typeof bigint`；`#result.textContent === ToolboxJSON.stringifyLossless(parsed.result, 2)` 为 `true`。

**(2) `interpreter.lisp`，1000 位幂 `2^3321`**

- 尾递归程序 `(define (pow acc n) (if n (pow (* acc 2) (- n 1)) acc))` + `(pow 1 3321)`，`step_limit` 调至 10,000,000；实际 **39,860 步、47.3 ms**。
- 期望值由本机 Python 计算并留存 `evidence-x/expected-2pow3321.txt`（**1000 位**，首 `52555188738244169036`、尾 `96023697137731633152`）；页面提取的 1000 位 token 与期望值**逐字相等**，主世界解析为 `bigint`，原始响应为裸 token。
- 选 `2^3321` 而非 `2^3322` 的原因：`2^3322` 为 1001 位，会触发 lisp 工具 1000 位输出上限（属预期保护）。截图 `win-07-lisp-bigint.png`。

**(3) 复制**

- 点 `#copy-result` 后 `#copy-status` 显示“已复制”，未走降级选中分支。
- 自动化环境的 `navigator.clipboard.readText()` 被权限弹窗拦截（`DEADLINE_EXCEEDED`，持续 pending 的 `clipboard` 权限请求），**无法直接读系统剪贴板**；改用主世界 spy 包裹 `navigator.clipboard.writeText` 捕获入参：捕获 **260 字符，与 `#result.textContent` 逐字 `equal: true`**。复制实现见 `toolbox/web/static/app.js:135-145`（失败降级 `getSelection().selectAllChildren(result)`，`:140-144`）。

### 5.3 下载结果（文件名 / Blob / 真实落盘 / 哈希）—— 通过

- 主世界钩子捕获 `URL.createObjectURL` 与 `HTMLAnchorElement.prototype.click`；真实点击 `#download-result` 后：
  - 锚点 `download="toolbox-interpreter.stack_vm.json"`（命名规则 `toolbox-<工具ID>.json`，`app.js:155`）；
  - Blob `type="application/json;charset=utf-8"`、**size=362 B**（`app.js:150`）；
  - 状态反馈“**已开始下载 JSON 文件。**”（`app.js:160` 写入 `#copy-status`）；
  - Blob 文本与 `#result.textContent` **逐字相等**；钩子内容存 `evidence-x/win-downloaded-toolbox-interpreter.stack_vm.json`。
- **真实落盘验证**：`C:\Users\<user>\Downloads\toolbox-interpreter.stack_vm.json`（362 B，22:38:54），SHA256 = `A35AD42FB5E63BF5B8EB70E2BF6765449A8666282B7B7E3C020BAD7D8327A844`，与 evidence-x 副本哈希一致、内容一致；该测试件在核对后已删除。截图 `win-06-download-status.png`。
- 下载实现：`app.js:147-165`（临时 `<a download>` + `URL.revokeObjectURL`，失败显示 `download_failed`）；按钮仅在成功响应后启用（`app.js:131-132`、`resetResult` `:116-123`）。

### 5.4 搜索过滤、主题、390px 窄屏响应式 —— 通过

**搜索（中/英/无结果/清空）**

- `base64` → 2 条（`encoding.base64` / `encoding.base64url`）；中文“摘要” → 4 条（`hash.md5/sha1/sha256/sha512`）；`zzz_no_match_xyz` → 0 条且 `#no-matches` 显示“没有匹配的工具，请换个关键词。”；清空后恢复 53 链接 / 9 组。截图 `win-08-search-cleared.png`、`win-09-search-noresult.png`。
- 观察到逐字符输入时，曾匹配的分组在零匹配后仍保留 `open=true` 但同时 `hidden=true`（用户不可见），清空时按 `dataset.wasOpen` 正确恢复；无视觉/功能影响，记 **Nit-2**（`app.js:103-111`）。

**主题**

- 初始跟随系统为深色（`localStorage` 为 null、主题按钮 `aria-pressed=true`）；点 `#theme` → 浅色且 `toolbox.theme=light`、`pressed=false`；再点 → 深色 `toolbox.theme=dark`。截图 `win-10-theme-light.png`。

**390px 窄屏（CDP `Emulation.setDeviceMetricsOverride`：390×844、`deviceScaleFactor=2`、`mobile=true`，并以 `matchMedia('(max-width:52rem)')`/`(max-width:36rem)` 确认断点生效）**

- 首页：`innerWidth=390`，`documentElement.scrollWidth=390`、`horizontalOverflow=false`；`#menu` 汉堡按钮 `display:flex`、`#sidebar` `display:none`；快捷入口网格变为单列（`358.4px`），头部无溢出。截图 `win-15-390-home.png`。
- 点汉堡：原生 `<dialog id="drawer">` 打开，矩形 `{x:0,y:0,w:336,h:844}` 完全在视口内（`width:min(21rem,89vw)`），`#sidebar` 被移入抽屉且 `display:flex`，`aria-expanded=true`，页面级仍无横向溢出。截图 `win-16-390-drawer.png`。
- 抽屉内搜索 `jwt` → 仅 1 条结果（`win-17-390-drawer-search.png`）；点结果后**抽屉自动关闭**、JWT 表单可见、`#sidebar` 移回 `.workspace`，无溢出（`win-18-390-tool.png`）；`Esc` 可关闭抽屉（实测 `drawer.open=false`）。
- 长结果：`encoding.base64` 输入 300 个 `A`，结果 JSON 长 402 字符，`#result` 内 `scrollWidth=clientWidth=323`（`overflow-wrap:anywhere` 正常折行，无内部横向滚动条），页面 `scrollWidth=390` 无横向溢出。截图 `win-19-390-long-result.png`。

### 5.5 安全与网络（任务 A.3.e）—— 通过（附 1 项 favicon  Minor）

**同源/离线**

- `performance.getEntriesByType('resource')` 仅 `http://127.0.0.1:8812/static/app.css`、`/static/jsonloss.js`、`/static/app.js` 与同源 `/api/run`；`external=[]`。
- CDP `getNetworkRequests()` 全量请求（含多次导航）主机全部为 `127.0.0.1:8812`，**无任何 CDN/外网/字体/统计请求**；HTML 无内联 `<script>`/`<style>`、无 `url()`/`@import`（静态扫描一致）。

**响应头（`evidence-x/http-security.txt`，Linux 侧复现完全一致）**

```
Cache-Control: no-store
X-Content-Type-Options: nosniff
Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
Content-Language: zh-CN
```

**CSP 实际强制（主世界探针，非仅看头）**：动态插入内联 `<script>window.__cspInline=1</script>` 被拦（`securitypolicyviolation`：`script-src-elem`，`inlineScriptRan=false`）；动态 `style="color:rgb(255,0,0)"` 属性被拦（`style-src-attr`，计算样式仍为默认 `rgb(240, 244, 255)`）。证明 CSP 真实生效且应用自身零内联代码/样式，无功能影响。

**边界与输入校验（curl 实测）**：坏 `Origin: http://evil.example` → **403**；坏 `Host: evil.example` → **403**（`server.py:85-98` 主机/Origin 双重校验，兼防 DNS rebinding）；`/missing` → 404 JSON；`/?lang=fr` → 400；重复 JSON 键 → 400（`object_pairs_hook` 拒绝）；1.1 MiB 请求体 → **413 `request_too_large`**（上限 1 MiB，`server.py:13,110-111`）；非法 JSON/`NaN`/`Infinity` 常量同样 400。

**Console 记录（`browser-final-check.json`）**：共 4 条 error 级网络日志——

1. `GET /favicon.ico` **404**（22:33:14 +08，首次加载）：**唯一非预期红错，记 Minor-1**；
2. 22:44:32、22:45:32、22:47:42 三条 **400**：分别对应本审核员**故意提交**的 `invalid_jwt`（两次）与 `negative_number`（一次）错误态。工具校验失败由服务端按 `server.py:134-135` 映射为 HTTP 400（ARCH/测试既定契约），Chromium 对 4xx 响应即使被 JS 正常处理也会在 console 留网络级红错；页面均正确渲染红色错误框并保留输入（见 5.6）。**无任何未捕获 JS 异常、无 CSP 违规报告。**

### 5.6 两个 Phase 1 新工具完整表单→执行→结果→错误态 —— 通过

- **`encoding.jwt`（不验签）**：有效三段 token（164 字符，含中文 `name="测试用户"`）成功解码 header/payload，展示 3 个时间声明（UTC `Z` 与本地 `+08:00` 双格式）、`expired=false`、`expires_in_seconds=201617332.36551094`，签名段按原样显示为 `sig`，复制/下载启用（`win-11-jwt-success.png`）。错误输入 `aaa.bbb`（仅两段）→ 结果区红色 `.error` 框：`code=invalid_jwt`，中文消息“JWT 无效：必须由点号分隔的三段非空内容组成，即 header.payload.signature。”，**textarea 输入保留**，复制/下载禁用（`win-12-jwt-error-retain.png`、`win-21-jwt-error-stacked.png`）。
- **`numeric.bytes`**：`value` 参数类型为 text，渲染为 `<textarea name="value">`（非 input）；`from_unit`/`to_unit` 各 **16 个选项**，默认 `B`/`KiB`。`1.5 MiB → B` 成功：`result="1572864"`、`bits="12582912"`、`bytes="1572864"`（`win-13-bytes-success.png`）；`-1` 提交 → 红框 `negative_number`“数值不能为负数。”，数值与两个单位下拉均保留，下载禁用（`win-14-bytes-error-retain.png`）。

---

## 6. Linux 云主机亲自复核（env-id=`vm`）

完整原始记录：**`evidence-x/linux-review.log`**。要点：

1. **分发包完整性**：`toolbox-phase1.tar.gz` SHA256 = `cb8e1e82c2c596a141e8b9f4eb8d5033c0c15462383e98e4942fece34fe7c936`，与任务书期望值**完全一致**；解包后 `diff -rq` 与审计目录 `计算机行业工具箱` **逐文件相同（IDENTICAL）**，确认审计对象即哈希固定交付物。
2. **双解释器全量测试**：`/usr/bin/python3.10`（3.10.12）**Ran 258 tests in 3.023s OK**；`python3`（`/opt/python3.12/bin/python3`，3.12.11）**Ran 258 tests in 2.735s OK**；`node --test tests/js`（v22.24.0）**11/11 pass**。
3. **脚本**：`sh -n`/`bash -n`/`dash -n start.sh` 均通过；`start.sh` CR=0/LF=26/无 BOM，`启动工具箱.bat` CR=29/LF=29/无 BOM/纯 ASCII；`file` 判定与 Windows 字节检查一致。
4. **中文+空格路径**：既有副本 `../中文 空格 目录` 与源码 `diff -rq` 无差异；审核员另建全新副本 `中文 空格 目录-xreview`（避免覆盖既有目录），在其中用 Python 3.10.12 跑 **Ran 258 tests in 2.833s OK**。
5. **`start.sh` 真实启动冒烟（8812）**：`sh ./start.sh --port 8812 --no-browser`（PATH python3=3.12.11）启动成功；`ss -ltnp` 确认**仅监听 `127.0.0.1:8812`**（非 `0.0.0.0`）；`GET /` 200（39,572 B，安全头与 Windows 完全一致）、`GET /api/tools` 200（32,254 B，顶层为长度 **53** 的数组）、`POST numeric.bytes` 返回 `1572864` 正确、`GET /static/jsonloss.js` 200 `text/javascript; charset=utf-8`（9,572 B）、坏 Origin **403**；`kill` 后端口释放、无残留进程。
6. **中文+空格路径启动器冒烟（8813）**：直接 `sh "/home/<user>/.../中文 空格 目录-xreview/start.sh" --port 8813 --no-browser` 成功绑定 `127.0.0.1:8813`，`GET /` 200、`/api/tools` 53、`jsonloss.js` 200；结束后 8812/8813 均释放，无 toolbox 残留进程。

> 与组织者旧证据 `evidence-linux/linux-evidence.log` 对照：其 258 OK / node 11 / CR 计数 / 中文空格路径 / 8802 冒烟结论本次全部**独立复现**；本次额外补齐了 tar 哈希与解包一致性、`dash -n`、Linux 侧安全头与坏 Origin、`ss` 绑定地址核验、中文空格路径下 `start.sh` 真实启动（8813）与进程回收。

---

## 7. 跨平台可移植性静态扫描

对全项目 `.py/.js/.bat/.sh` 扫描（grep + 人工读关键文件）：

1. **平台专属 API：零使用**。`os.startfile`、`winreg`、`shell=True`、`os.system`、`os.popen`、`sys.platform`、`platform.`、`locale`、`os.name`、`os.sep`、`os.path` **均无真实命中**（3 条 `locale` 命中是 `locales` 目录名的子串误报：`toolbox/i18n.py:16`、`tests/test_i18n.py:13`、`tests/test_misc.py:55`）。即代码不做平台分支，跨平台一致性由标准库保证。
2. **文件 IO 与编码**：
   - 文本读全部显式 UTF-8：`toolbox/i18n.py:18` `read_text(encoding="utf-8")`、`toolbox/web/views.py:101` 模板 `read_text(encoding="utf-8")`；请求体 `body.decode("utf-8")`（`server.py:118`），响应 `body.encode("utf-8", "backslashreplace")`（`server.py:70`）。
   - 二进制 IO 用 `read_bytes()`/`"rb"`：静态资源 `server.py:159`、`toolbox/tools/hashing/file_hash.py:17`、`file_compare.py:48`；测试夹具 `wb/rb` 同样显式。
   - 全部路径基于 `pathlib.Path`（`Path(__file__).with_name(...)` 等），**未发现硬编码反斜杠路径拼接**；反斜杠仅出现在正则/转义字符串字面量中。
3. **子进程安全（唯一运行时 `subprocess`）**：`toolbox/tools/text/regex.py:19-26` 使用**列表参数** `[sys.executable, "-I", "-S", "-B", str(_WORKER)]`（无 shell、无注入面；`-I -S -B` 隔离环境/站点包/字节码），stdin 为 ASCII JSON、`stderr=DEVNULL`、`timeout=1`；`TimeoutExpired → regex_timeout`（`:28-29`），`OSError/CalledProcessError/JSONDecodeError → regex_worker_failed`（`:30-31`），输入总量上限 1 MiB（`:15-16`）。`tests/test_js_assets.py` 调 node 同样为列表参数、`cwd=项目根`、`encoding="utf-8"`、60 s 超时。
4. **Python 版本兼容（最低 3.10）**：未发现 `tomllib`、`datetime.UTC`、`ExceptionGroup/TaskGroup`、`StrEnum`、`int.bit_count()` 等 3.11+ API；`functools.cache`（3.9+）可用；`zoneinfo`（`toolbox/tools/time/_shared.py`）对 `ZoneInfoNotFoundError/ValueError/OSError` 优雅降级为结构化 `invalid_timezone`，**不联网下载时区数据**（与 `HANDOFF.md:80` 一致）。
5. **控制台编码**：运行时唯一 `print` 是 `toolbox/__main__.py:21` 输出纯 ASCII 的服务 URL；`webbrowser.open`（`:24`）在守护线程中调用标准库跨平台实现，无头环境失败不影响服务。中文仅出现在 argparse 描述（`:10`）与错误消息中，正常服务运行不向控制台打印中文；Windows 交互入口 `启动工具箱.bat:4` 已 `chcp 65001`。残留风险见 **Nit-3**。
6. **前端离线与 CSP 友好**：无外链、无 `@import`/`url()`、无内联脚本/样式（CSP `default-src 'self'` 可直接满足，且探针证明强制生效）；图标为模板内联 SVG（`ARCH.md:285`），系统字体栈。CSS 使用了 `:has()` 等现代特性，旧浏览器仅损失部分渐进增强（如抽屉滚动锁定），不影响核心功能（见 §10 限制）。
7. **服务端安全基线**：默认仅回环绑定（`ARCH.md:21`，`__main__.py:11` 默认 `127.0.0.1`；Linux `ss` 实测仅 `127.0.0.1:8812`）；主机名/Origin 白名单（`server.py:85-98`）；静态资源白名单 + `resolve().parent == STATIC_DIR` 防目录穿越（`server.py:15-19,155-159`）；请求体上限与严格 JSON 解析（`:13,100-129`）；统一安全头（`:173-178`）；`log_message` 静默（`:78-79`）避免把请求路径（可能含参数）写入控制台。
8. **分发与依赖**：纯标准库、无第三方依赖、无网络请求；两个启动脚本均不安装依赖、不改环境变量（`ARCH.md:322`）；`requirements` 不存在即符合预期。

---

## 8. 问题清单

严重级别：**Blocker**（无法使用/数据错误/安全漏洞）＞ **Major**（主要功能或跨平台核心受损）＞ **Minor**（局部缺陷/验收项瑕疵/边缘环境）＞ **Nit**（打磨与加固建议）。

### Blocker：0 项

### Major：0 项

### Minor：2 项

| ID | 位置 | 问题与证据 | 复现 | 建议 |
|---|---|---|---|---|
| **M1** | `toolbox/web/server.py:15-19`（`STATIC_FILES` 仅 3 个资源）；`toolbox/web/templates/index.html` `<head>` 无 icon 链接（全 `toolbox/web` 目录 grep `favicon` 零命中） | 浏览器每次首屏自动请求 `/favicon.ico`，服务端返回 **404 JSON**（`evidence-x/favicon-404.txt`：`{"ok": false, "error": {"code": "not_found", ...}}`），并在 console 留下唯一一条**非预期**红色网络错误（`browser-final-check.json`，22:33:14）。功能无影响，但与“console 无红色错误”的验收要求存在字面差距，且产生一次无意义 404。 | 启动服务后用浏览器打开 `http://127.0.0.1:8812/`，观察 Network/Console；`curl -i http://127.0.0.1:8812/favicon.ico` 得 404。 | 新增 `toolbox/web/static/favicon.svg`（与内联 SVG 图标同风格），在 `STATIC_FILES` 登记 `"/static/favicon.svg": ("favicon.svg", "image/svg+xml")`（`server.py:15-19`），并在模板 `<head>` 加 `<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">`。CSP `default-src 'self'` 已允许同源图标，无需放宽策略。 |
| **M2** | `启动工具箱.bat:8-12`（对比正确实现 `start.sh:8-18`） | `.bat` 用 `py -3 --version` 探测启动器，**只要存在任意 Python 3.x 即判定通过**并 `goto run`，未校验 `>=3.10`；仅当 `py` 启动器不存在时才走 `python` 版本门槛分支（`:14-18`）。在 `py -3` 默认解析到 3.8/3.9、而 PATH 上另有 3.10+ 的多版本 Windows 机器上，会用不合格解释器启动，最终以 SyntaxError/导入错误失败，而非显示脚本准备好的友好安装提示（`:20-24`）。审核机 `py -3=3.13.0`，**未在本机复现**，代码路径确定。 | 在装有 `py` 启动器且 `py -3` 指向 3.9 的机器上双击 `.bat`（或临时构造 `py -3` 旧版本环境），观察未进入友好报错分支。 | 将第 8 行探测改为与 `start.sh` 等价的版本门槛：`py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1`，`if not errorlevel 1` 再 `set "PYCMD=py -3"`。 |

### Nit：4 项

| ID | 位置 | 问题与证据 | 建议 |
|---|---|---|---|
| **N1** | `toolbox/web/server.py:4`（`BaseHTTPRequestHandler` 默认 `Server` 头；`_Handler` 定义于 `:73`） | 响应头泄露精确 Python 版本：`Server: BaseHTTP/0.6 Python/3.13.0`（`evidence-x/http-security.txt`；Linux 3.12 同理）。回环服务风险低，但属不必要的指纹暴露。 | 在 `_Handler` 中覆写 `version_string()` 返回固定值（如 `"Toolbox"`），或设置 `server_version="Toolbox"`、`sys_version=""`。 |
| **N2** | `toolbox/web/static/app.js:103-111` | 搜索时零匹配分组被 `hidden=true`，但此前因中间查询被展开的 `<details>` 仍保留 `open=true`（`:103` 只对有匹配组置 `open=true`，未关闭零匹配组）；清空搜索时 `dataset.wasOpen` 能正确恢复。用户不可见、无功能影响，仅 DOM 状态卫生问题（审核中用 `HTMLDetailsElement.prototype.open` setter 陷阱定位）。 | 查询分支中对 `count===0` 的组显式 `group.open=false`，清空时仍由 `wasOpen` 恢复；或在 `filterTools()` 末尾统一按“有匹配且查询非空”设置展开态。 |
| **N3** | `toolbox/__main__.py:10,21` | 运行时仅打印 ASCII URL（`:21`），但 argparse 中文描述（`:10`）及 `parser.error` 可能向 stdout/stderr 输出中文；Windows 交互入口已由 `.bat:4 chcp 65001` 覆盖，但若在非中文 Windows（如 cp1252）控制台直接 `python -m toolbox --help` 且输出被重定向，理论上存在 `UnicodeEncodeError`。 | 启动时对 `sys.stdout/stderr` 做 `reconfigure(encoding="utf-8", errors="replace")`（先 `hasattr` 判断，兼容旧版），或在 `--help` 路径显式容错。 |
| **N4** | `toolbox/web/server.py:175-178` | 现有 CSP 已满足 ARCH 明文要求且实测生效；可做纵深防御加固（非缺陷）：未显式声明 `object-src`（当前回退到 `default-src 'self'`）、缺少 `Referrer-Policy`/`Permissions-Policy` 等。 | 可在后续版本增补 `object-src 'none';` 与 `Referrer-Policy: no-referrer`（如启用 `Permissions-Policy`，需保留 `clipboard-write` 给同源复制功能）；任何变更需同步更新 `ARCH.md` 并回归 CSP 探针。 |

### 观察项（非缺陷，记录以免误判）

- **O1（console 400 红错）**：工具参数/业务校验失败返回 HTTP 400 是 ARCH 与测试锁定的契约（`server.py:134-135`），Chromium 会为每个 4xx 响应打印网络级 console 错误，即使页面已优雅处理。本次浏览器验收中的 3 条 400 即故意提交的错误态。若未来希望 console 完全干净，可在**不破坏协议与测试**的前提下评估“200 + `ok:false` 信封”，但属于协议变更，本阶段不建议动。
- **O2（`--host 0.0.0.0`）**：默认仅回环；显式对局域网开放时无身份认证（`HANDOFF.md:83` 已提示）。维持文档提示即可，无需代码改动。
- **O3（并行进程）**：审核期间 Windows 8811 端口存在非本审核员启动的同类服务（PID 47412/46112），未做任何干预；本审核员的 8812 服务与 8813 冒烟服务均已确认回收。

---

## 9. 门禁结论

| 平台 | 门禁 | 依据 |
|---|---|---|
| **Windows 11（3.13.0 / 3.13.16 + Node 22.23.2）** | **PASS-WITH-NITS** | 双解释器 258 tests OK、Node 11/11；bat/start.sh 字节与语法合格；真实浏览器 6 大项（语言/无损大整数/复制/下载落盘/搜索主题响应式/安全网络）全部通过；0 Blocker、0 Major；仅 M1（favicon 404）、M2（bat 版本探测边缘缺陷）与 4 项 Nit。 |
| **Linux（3.10.12 / 3.12.11 + Node 22.24.0，云主机）** | **PASS-WITH-NITS** | 双解释器 258 tests OK、Node 11/11；`sh/dash/bash -n` 通过；CR/BOM/ASCII 合格；中文+空格全新副本 258 OK；`start.sh` 在常规路径与中文空格路径均冒烟通过（53 工具、bytes、jsonloss.js、403、仅绑定回环）；tar 哈希与解包一致性核验通过。**限制**：Linux 未做真实图形浏览器验收，浏览器层证据来自 Windows Chromium；M1 为服务端资源缺失，在 Linux 浏览器下同样存在（推断，未直接实测）。 |
| **总体 Phase 1 跨平台审核** | **PASS-WITH-NITS** | 核心功能、无损 JSON、下载、双语、离线、安全头与双平台启动链路均达标；建议合入/进入 Phase 2 前顺手修复 **M1、M2**（均为小改动，且 M1 可消除唯一意外 console 红错），Nit 可排期。**未发现阻塞 Rust 改写规划的跨平台问题**；Phase 2 可按 `HANDOFF.md:89` 候选热点（regex 子进程、大整数/容量单位运算、文件哈希分块）推进，并保留纯标准库回退、跨平台构建脚本、超时与资源上限，不得改变 HTTP 协议与错误码。 |

---

## 10. 未覆盖项与受限说明（如实声明）

1. **剪贴板读取未直接验证**：自动化浏览器的 `navigator.clipboard.readText()` 被权限弹窗拦截（`DEADLINE_EXCEEDED`）；已通过主世界 spy 证明 `writeText` 入参与结果区文本逐字一致且状态反馈“已复制”，但未做真实系统剪贴板粘贴的人工确认；降级选中复制分支（`app.js:140-144`）因写入成功而未被触发。
2. **浏览器覆盖范围**：仅在 Windows 内置 **Chromium 内核**浏览器完成真实交互；**未测** 真实 Google Chrome / Microsoft Edge / Firefox / Safari，**未测 IE 与旧版 Edge（EdgeHTML）**；CSS `:has()` 等特性在旧内核仅影响渐进增强。Linux 云主机无 GUI 浏览器，未做 Linux 真实浏览器验收（仅 HTTP/CLI + 自动化测试，后者含 ARCH 要求的 HTTP 集成测试）。
3. **移动端**：以 CDP 移动设备模拟（390×844、DPR2、`mobile=true`）验证响应式布局与抽屉，**未使用实体触屏设备**，未验证触屏手势/虚拟键盘遮挡。
4. **截图机制限制**：自动化截图被统一降采样为 547×678 且只覆盖物理视口（CDP `Page.captureScreenshot`、`Browser.grantPermissions` 在该环境为 `UNSUPPORTED_CAPABILITY`）；长表单/长结果通过滚动补拍（`win-20`、`win-21`），关键状态均有截图与 DOM/JSON 双重证据。
5. **工具遍历深度**：浏览器手工走查覆盖首页/搜索/主题/响应式与 4 个代表工具（stack_vm、lisp、jwt、bytes，含成功与错误态）；其余工具由 **258 个 unittest**（含各工具与 HTTP 集成测试）与 `/api/tools` 元数据/冒烟覆盖，未在浏览器中对 53 个工具逐一手工点击。
6. **下载落盘**：Windows 已验证真实下载文件并核对 SHA256；Linux 无浏览器，下载 Blob 未在 Linux 实测（该能力为纯前端标准 API，且 Blob 内容已在 Windows 逐字比对）。
7. **网络类工具**：`network.*`（TCP/DNS/HTTP）依赖宿主机网络栈与系统解析器，本次以本地夹具/回环与错误路径验证为主，未对真实外网做穿透测试（产品本身离线定位，且默认回环）。
8. **性能数据**：浏览器中“耗时”为前端从发请求到解析响应的端到端时间（`HANDOFF.md:17` 已说明），非纯服务端执行时间；本次未做基准压测。
9. **审核范围边界**：本报告不评估 Phase 2 Rust 改写的任何实现（尚未开始）；未修改任何源码、测试、脚本或 git 历史（仅只读 git 命令；`git status --short` 审核后仅新增未跟踪的 `audit/` 证据与本报告）。

---

## 11. 证据索引（`audit/evidence-x/`）

| 文件 | 内容 |
|---|---|
| `win-unittest-py3.log` / `win-unittest-pathpython.log` | Windows 双解释器 258 tests OK 原始汇总 |
| `win-node-tests.log` | Node 22.23.2 无损 JSON 测试 11/11 TAP 输出 |
| `http-security.txt` | 8812 响应头、CSP、403/404/400/413、bytes 成功响应 |
| `api-tools.json` | `GET /api/tools` 原始响应（53 项，32,254 B） |
| `browser-final-check.json` | console 日志、全量网络请求、performance 资源、CSP 探针、复制 spy 结果 |
| `favicon-404.txt` / `favicon-link-check.txt` | M1 证据：favicon 404 响应体与模板无 icon 链接 |
| `win-downloaded-toolbox-interpreter.stack_vm.json` | 浏览器下载 Blob 内容副本（362 B，SHA256 `A35AD42F…7A844`） |
| `expected-2pow3321.txt` | `2^3321` 期望值（1000 位，Python 计算） |
| `srv8812.out.log` | 审核服务启动输出（ASCII URL） |
| `win-01` ~ `win-21`（含 `win-01b`、`win-04b`，共 23 张 PNG） | 首页/英文/语言持久化/i64/复制/下载/千位整数/搜索/主题/390px 抽屉与长结果/JWT 与 bytes 成功错误态 |
| `screenshot-manifest.txt` | 截图文件名 ↔ 临时源路径 ↔ 大小清单 |
| `linux-review.log` | **Linux 云主机亲自复核完整命令与原始统计**（哈希、双版本测试、node、脚本、中文空格副本、8812/8813 冒烟、回收） |

> 组织者前一轮 Linux 证据（仅对照）：`audit/evidence-linux/linux-evidence.log`。

---

## 12A. 与并行功能/一致性审核的交叉核对（首轮补充，2026-12-27 23:0x）

审核期间 `audit/phase1-consistency-review.md`（并行的功能/一致性审核员产物，非本审核员创建，**未读取其证据目录、未做任何修改**）完成。仅就结论层面交叉核对：

- 双方门禁一致：均为 **PASS-WITH-NITS**，Blocker/Major 均为 0。
- **M2 被双方独立发现**：本报告 Minor-2（`启动工具箱.bat:8-12` 的 `py -3` 分支缺 ≥3.10 版本门槛与回退缺口）与其报告 M2 为同一问题；该报告额外指出 README:29/ARCH:320 对 bat 探测逻辑的表述与实现不符（文档侧），本报告不重复展开，建议修复代码时同步订正文档。
- 其报告 N5（可选纵深防御安全头）与本报告 Nit-4 重合；其 M1（边缘错误消息在中英双语下渲染字面量 `None`，8813 冒烟复现）属**功能/文案缺陷**，不在本跨平台+浏览器审核的测试路径内，本审核员未独立复核，提请组织者在功能审核汇总中采纳并定级。
- 双方测试基线数字一致（Windows 258 tests / Node 11；Linux 3.10.12 与 3.12.11 均 258）；其 8813 冒烟与本审核员早期 8813 bat 冒烟时间错开，结束时双方端口均已回收，无进程冲突。
- 本报告的浏览器实测（真实 Chromium、下载落盘哈希、i64/千位整数、390px 响应式、CSP 探针）与 Linux 云主机亲自复核为该功能审核报告未覆盖的增量证据，两者互补。

---

## 12. 返工复审记录（2026-12-27 深夜）

> 本节为 Phase 1 返工波（X-M1 / X-M2 / X-N1 / X-N2 / X-N3 / X-N4）的**第二轮针对性复审**，由跨平台审核员亲自执行。复审期间只读源码/测试/其他文档，未做任何 git 写操作。本次唯一写入：①本报告追加本节（并把首轮临时编号的旧 §12 标题改标为 §12A 以消除编号重复，旧正文一字未改）；②`audit/evidence-x/rerereview-favicon.png`；③`audit/evidence-x/rerereview-search.png`；④`audit/evidence-x/linux-rereview.log`。Windows 服务仅使用 127.0.0.1:**8832** 且全部回收；8765 端口 PID 1888（wslrelay）全程未触碰（复审前后均确认在监听）。

### 12.0 复审对象与基线

- 工作树状态：HEAD `7c55180`（Phase1 三审核报告提交）之上的**未提交返工**；`git status` 显示 26 个已跟踪文件修改，另有新增 `toolbox/web/static/favicon.svg`、`tests/js/app_filter.test.mjs`、`tests/test_http_new_tools.py`、`docs/` 等。Linux 复核使用重新打包的**当前 Windows 工作树**（非首轮旧包、非首轮短链）。
- Windows：Win11 家庭中文版 Build 26300 x64 / PowerShell 7.6.4；`py -3` = Python 3.13.0（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`），PATH `python` = 3.13.16，node v22.23.2。
- Linux vm（env-id=`vm`，内核 6.6.95 x86_64，`LANG=en_US.UTF-8`）：`/usr/bin/python3.10` = 3.10.12；`python3` = `/opt/python3.12/bin/python3` = 3.12.11；node v22.24.0。
- 返工改动面（`git diff --stat`）：除 X 项外，还含 6 个工具文件（`toolbox/tools/encoding/_shared.py`、`encoding/jwt_decode.py`、`interpreter/expression.py`、`network/url_parse.py`、`numeric/bytes_units.py`、`time/date_diff.py`）与 `toolbox/web/static/jsonloss.js` 的功能加固，以及对应测试与 ARCH/HANDOFF/README 文档；`start.sh` **无改动**（`git diff -- start.sh` 为空，656 B）。源码 diff 静态扫描未发现平台 API、shell 拼接、路径分隔符或 locale 相关跨平台隐患（见 12.3）。

### 12.1 Windows 逐项闭环（127.0.0.1:8832）

#### X-M1 favicon 缺失 —— 已修复并闭环

- 代码：`toolbox/web/server.py:19` 登记 `/static/favicon.svg` → `("favicon.svg", "image/svg+xml")`；`toolbox/web/templates/index.html:7` 输出 `<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">`；新增 `toolbox/web/static/favicon.svg`（306 B，合法 SVG：含 `xmlns="http://www.w3.org/2000/svg"` 与 `viewBox="0 0 24 24"`，蓝色圆角底 `#245bd6` + 白色终端符）。
- HTTP（`curl.exe -sS -D -`，py 3.13.0 服务，监听 PID 2180）：
  - `GET /static/favicon.svg` → `HTTP/1.0 200 OK`；`Content-Type: image/svg+xml; charset=utf-8`；`Content-Length: 306`；`Server: Toolbox`；安全头齐全（见 X-N4）。
  - `GET /`（200，39,640 B）HTML 中逐字含 `<link rel="icon" type="image/svg+xml" href="/static/favicon.svg">`。
- 真实浏览器（内置 Chromium，omni `bib`）：干净加载后 `performance.getEntriesByType('resource')` 的 favicon 条目为 `responseStatus=200 / decodedBodySize=306 / transferSize=606 / duration=3ms`；`tab.getNetworkRequests()` 见 `GET /static/favicon.svg` 状态 ok；干净重载后 `tab.dev.logs({levels:['warn','error']})` 为 `[]`，**无 favicon 404、无红色网络错误**；同一 SVG 经 `Image.decode()` 成功（`naturalWidth/naturalHeight = 64×64`）。
- 截图：`audit/evidence-x/rerereview-favicon.png`（43,500 B，相对项目根；画面含页面真实头部图标与审核员临时注入的 96px 渲染放大卡，卡内标注 200 / 类型 / 306 B；注入卡仅为取证放大，取证后已移除，非产品 UI）。
- 测试锁定：`tests/test_web.py:216-224` `test_favicon_link_in_index`（断言 link 标签逐字存在、SVG 含 `<svg` 与 `xmlns=`）；`tests/test_web.py:230` 安全头用例覆盖 favicon 响应。
- 审核员操作说明（避免误读）：本会话浏览器 console 曾出现 2 条 CSP「Applying inline style ... blocked」记录，时间点与审核员注入取证卡的两处内联 `style` 完全对应，属**测试探针自身被 CSP 拦截**；移除探针后全新重载 console 为 `[]`。另对 `toolbox/web/static` 全量 grep `.style|cssText|innerHTML|insertAdjacentHTML|createElement("style")` **0 匹配**，加载后 DOM 无任何 `[style]` 元素与 `<style>` 标签，产品自身不写内联样式。

#### X-M2 bat 版本门槛 —— 已修复并闭环

- 字节检查（新文件 676 B，首轮为 611 B）：`CR=29、LF=29`（纯 CRLF）、非 ASCII 字节 `0`（纯 ASCII）、**无 BOM**（首三字节 `40 65 63` = `@ec`）。
- 门槛代码：`启动工具箱.bat:8` 为 `py -3 -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1`；`:9-12` 仅在 `if not errorlevel 1` 时 `set "PYCMD=py -3"` 并 `goto run`；`:14` 对 `python` 分支有**同构门槛**，`:15-18` 不达标自然落到 `python` 分支；`:20-24` 两者均缺失时打印安装提示并 `exit /b 1`；`:27` 执行 `%PYCMD% -B -m toolbox %*`，`:28` 错误时 `pause`。
- `cmd /c "启动工具箱.bat --help"` → **exit 0**，正常输出双语 usage（`计算机行业工具箱 / IT Toolbox`）。
- bat 本体真实启动（8832，`Start-Process` 直接拉起 .bat，参数 `--port 8832 --no-browser`）：进程树为 `cmd.exe 21760`（`cmd /c "...\启动工具箱.bat" --port 8832 --no-browser`）→ `py.exe 46680`（`py  -3 -B -m toolbox --port 8832 --no-browser`）→ `python.exe 25248`（`Python313\python.exe -B -m toolbox ...`），证明走的是第 8 行门槛通过后的 `py -3` 分支；`GET /api/tools` 计数 **53**；favicon 200 且 `Server: Toolbox`；stdout 仅 `http://127.0.0.1:8832/`，stderr 为空。回收：按 8832 监听 PID 及命令行含 `8832` 的 cmd/py/python 进程树全部终止，回收后 8832 监听数=0、残留进程=NONE。

#### X-N1 Server 指纹 —— 已修复并闭环

- `toolbox/web/server.py:82-85` 重写 `version_string()` 固定返回 `"Toolbox"`（注释说明避免拼接 `server_version/sys_version` 留下 Python 版本指纹）；`send_response` 经该方法发送 `Server` 头（`server.py:174`）。
- 原始头实测（`curl.exe -sS -D -`）：`GET /`、`GET /static/favicon.svg`、`GET /missing`（404）以及 bat 启动的服务，均为逐字 `Server: Toolbox`，**不含** `Python/3.13.0`、`BaseHTTP/...` 等任何版本 token；`Date` 头正常。
- 测试锁定：`tests/test_web.py:246-247` 对 5 个用例（GET `/`、favicon、`/api/tools`、POST uuid4、POST 坏 base64）断言 `Server == "Toolbox"` 且 `"Python" not in Server`；`test_security_headers_and_server_fingerprint` 显式 `-v` 运行 ok。

#### X-N4 安全响应头加固 —— 已修复并闭环（CSP 逐字未变）

- `toolbox/web/server.py:181` 新增 `Referrer-Policy: no-referrer`；`:182` 新增 `X-Frame-Options: DENY`；`:185-188` CSP 逐字仍为：
  `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`
- 8832 原始响应头（`GET /`，200）：

  ```text
  HTTP/1.0 200 OK
  Server: Toolbox
  Content-Type: text/html; charset=utf-8
  Content-Language: zh-CN
  Content-Length: 39640
  Cache-Control: no-store
  X-Content-Type-Options: nosniff
  Referrer-Policy: no-referrer
  X-Frame-Options: DENY
  Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'
  ```

  favicon 200 与 `/missing` 404 响应同样携带 `Referrer-Policy`、`X-Frame-Options` 与上述 CSP（安全头在 `_handle` 统一发送，覆盖静态资源 / API / 错误响应）。
- 测试锁定：`tests/test_web.py:244-253` 断言两个新头逐字值、`Server` 指纹，并以相邻字符串拼接断言 CSP 四指令逐字相等，显式运行 ok。

#### X-N2 搜索零匹配残留 open=true —— 已修复并闭环（真实浏览器 + node 双证据）

- 代码：`toolbox/web/static/app.js:105-112`：查询分支先 `group.dataset.wasOpen ??= String(group.open)` 记忆原状态，再无条件 `group.open = count > 0`（零匹配组显式折叠，含原本展开者）；清空分支按 `wasOpen` 恢复并 `delete group.dataset.wasOpen`。
- 真实浏览器（1280×900 CDP 桌面布局，真实点击与键盘输入，非 JS 改值）：
  1. 初始 9 个 `nav details` 全部 `open=false`；
  2. 真实点击展开「编码转换」组 → `manualOpen=["encoding"]`；
  3. 输入 `base64`：encoding 组 `open=true hidden=false vis=2`，其余 8 组 `hidden=true open=false`，`#no-matches` 隐藏，可见链接 2；
  4. 输入无结果词 `zzz_no_match_xyz`：**9 组全部 `open=false` 且 `hidden=true`，`anyOpen=false`**；`#no-matches` 显示「没有匹配的工具，请换个关键词。」；可见链接 0（关键回归对照：encoding 在上一步为 `open=true`，本步被强制折叠）；
  5. 截图 `audit/evidence-x/rerereview-search.png`（29,844 B，画面为无结果词、分组全部折叠/隐藏与提示文案）；
  6. 清空（点击搜索框 + `Ctrl+A` + `Delete`）：encoding 组按记忆恢复 `open=true hidden=false`，其余 8 组恢复 `open=false`，9 组均 `hidden=false`，`#no-matches` 隐藏，可见链接恢复 **53**，输入框为空，`dataset.wasOpen` 残留数=0。
- JS 单测锁定：新增 `tests/js/app_filter.test.mjs` 两个用例（`:119` 零匹配显式折叠 + 清空恢复 wasOpen；`:146` 匹配查询展开并记忆原状态），随 node 15/15 通过。

#### X-N3 cp1252 控制台 UTF-8 reconfigure —— 已修复并闭环

- 代码：`toolbox/__main__.py:10-19` 新增 `_configure_utf8_output()`，对 `sys.stdout/sys.stderr` 取 `reconfigure`（可调用才使用），执行 `reconfigure(encoding="utf-8", errors="replace")`，捕获 `(ValueError, OSError)`，无该方法的流（如 StringIO）直接跳过；`main()` 在 argparse 之前（`:23`）调用。
- 自动化用例：`tests/test_web.py:295-313` `StartupTests.test_stdout_reconfigured_utf8_under_cp1252_encoding` 以 `PYTHONIOENCODING=cp1252` 子进程运行 `[sys.executable, "-B", "-m", "toolbox", "--help"]`，stdout 重定向到临时文件，断言 returncode=0、文件可严格 UTF-8 解码且含「计算机行业工具箱」；显式 `-v` 运行 **ok（0.347s）**。（注：该用例属于 `StartupTests` 类而非 `WebTests`；审核员首次按类名调用报 AttributeError，修正类名后通过，与产品无关。）
- 手工等价复现：`cmd /c "set PYTHONIOENCODING=cp1252&& py -3 -B -m toolbox --help > %TEMP%\toolbox-rereview\help-cp1252.txt 2>&1"` → **exit 0**，333 B；用 `UTF8Encoding(throwOnInvalidBytes=true)` 严格解码成功且包含「计算机行业工具箱」，输出为正常双语 usage（首行 `usage: __main__.py [-h] ...`）。

#### Windows 全量复跑（任务第 6 项）

| 解释器 / 运行时 | 命令 | 结果 | 退出码 |
|---|---|---|---|
| Python 3.13.0（`py -3`） | `py -3 -B -m unittest discover -s tests -t . -q` | **Ran 281 tests in 4.128s — OK** | 0 |
| Python 3.13.16（PATH `python`） | `python -B -m unittest discover -s tests -t . -q` | **Ran 281 tests in 4.463s — OK** | 0 |
| Node v22.23.2 | `node --test tests/js` | **tests 15 / pass 15 / fail 0**（79.87 ms） | 0 |

另在 8832 服务上做 POST 功能冒烟：`POST /api/run?lang=zh-CN`（`numeric.bytes`，1.5 MiB→B）→ 200，`result="1572864"`、`bits="12582912"`、`bytes="1572864"`；服务 stderr 为空。

### 12.2 Linux 最终复核（env-id=`vm`，亲自执行）

**打包与哈希链（确保测的是当前 Windows 工作树）**

- Windows 打包（系统 bsdtar，`%TEMP%\toolbox-rereview.tar.gz`）：`tar -czf` 自项目父目录打包 `计算机行业工具箱`，排除 `.git`、`__pycache__`、`*.pyc`、`evidence-x`、`.pytest_cache`；895,499 B、168 个归档条目（解包 144 个文件）；`tar -tzf` 核验无 `.git/`、`__pycache__/`、`*.pyc`、`evidence-x/` 条目。SHA256 `2D3EB234FFFCBB8F66C638398A630C5DC9626C91B963E8ECCA6F3C8E6FB42E9D`。
- 新短链（非首轮旧包）：`<REDACTED-CDN-LINK>`。
- vm 下载至 `/home/<user>/toolbox-rereview-pkg.tar.gz`（895,499 B，`file` 识别为 gzip，`gzip -t` 通过）；`sha256sum` = `2d3eb234fffcbb8f66c638398a630c5dc9626c91b963e8ecca6f3c8e6fb42e9d`，**与 Windows 完全一致**；解包到全新目录 `/home/<user>/toolbox-rereview/`（`--strip-components=1`，144 个文件），未复用首轮 `~/Doubao/chats/.../toolbox-audit/` 旧目录与旧包。

**测试矩阵（完整输出 tee 至 vm `/home/<user>/linux-rereview.log`，已回传本目录）**

| 环境 / 目录 | 命令 | 结果 | 退出码 |
|---|---|---|---|
| `/usr/bin/python3.10` 3.10.12 | `python3.10 -B -m unittest discover -s tests -t . -q` | **Ran 281 tests in 3.096s — OK** | 0 |
| `python3` 3.12.11 | `python3 -B -m unittest discover -s tests -t . -q` | **Ran 281 tests in 2.962s — OK** | 0 |
| node v22.24.0 | `node --test tests/js` | **tests 15 / pass 15 / fail 0**（83.67 ms） | 0 |
| 脚本语法 | `sh -n start.sh`（另跑 `bash -n`） | 无输出、通过（bash 同样为 0） | 0 |
| 中文+空格副本 | `cp -a` 到 `/home/<user>/中文 空格 目录/toolbox-rereview` 后以 3.10.12 跑全量 | **Ran 281 tests in 2.997s — OK**（`pwd` 确认路径含中文与空格） | 0 |

`start.sh` 为 656 B、ASCII、LF-only（无 CR）、可执行位保留；逻辑为 `python3`（≥3.10 门槛，`:8-12`）→ `python` 回退（`:14-18`）→ 报错退出（`:20-24`）→ `exec "$PY" -B -m toolbox "$@"`（`:26`）。

**8832 冒烟（`sh ./start.sh --port 8832 --no-browser`，PID 1207，`exec` 后该 PID 即监听进程）**

- 启动行 `http://127.0.0.1:8832/`；`GET /api/tools` → HTTP 200、32,254 B、`tools_count=53`（脚本内断言通过）。
- `GET /static/favicon.svg` → 200、`Content-Type: image/svg+xml; charset=utf-8`、306 B、`<svg ` 开头；响应头含 `Server: Toolbox`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY`、`Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`。
- `GET /` 同样携带 `Server: Toolbox` 与上述三个安全头。
- POST 成功 2 例：`numeric.bytes` 1.5 MiB→B = `1572864` / bits `12582912`（200）；`hash.uuid4` = `<RANDOM-UUID>`（200）。
- 回收：kill 监听 PID 1207（`exec` 后无独立子进程），`PORT_8832_FREE_AFTER_KILL`；`ps -ef | grep -E 'toolbox|start\.sh'` = NONE。

**日志回传与逐文件哈希互证**

- vm 日志 `/home/<user>/linux-rereview.log`（6,294 B，SHA256 `74662aea8f7230f67fe25102999d4c37bb6b33a8b91d40660b0006a0b905d16e`）经 FileBatchUpload 取短链 `<REDACTED-CDN-LINK>`；切回 Windows 后 `curl.exe -sSL` 下载为 `audit/evidence-x/linux-rereview.log`，本地大小 6,294 B、SHA256 与 vm **完全一致**。
- vm 解包树与 Windows 工作树 10 个关键文件 SHA256 逐一比对**全部 MATCH**（Windows 侧 `Get-FileHash` 实测）：

| 文件（相对项目根） | SHA256 | 比对 |
|---|---|---|
| `toolbox/web/server.py` | `3953b1251d3fe2c8b8470bc968334d2fc300199040a4884af589b29f04ef26e2` | MATCH |
| `toolbox/web/static/app.js` | `8c83e9897eeb8f4b173a58571aeb08b4b40109c1a117108010301733d136be9c` | MATCH |
| `toolbox/web/templates/index.html` | `bd72a8f312facc50c7589f1c64499d1a12f6c5804346b169985735c7b779e023` | MATCH |
| `toolbox/web/static/favicon.svg` | `b7ec649cc88a637c8d4b3cf003dc96b462838f1d7bc8b7330d20b07eb421da0a` | MATCH |
| `toolbox/__main__.py` | `8d1145f2155a34635c937cb56e00496c80e1d6eb174402bdf0ecf1060da52571` | MATCH |
| `start.sh` | `560fe4d3a6774a8e91d645ce909b4cdaed2060c891fb58cc3c4bb7562e227f2b` | MATCH |
| `启动工具箱.bat` | `b233a1f619a1f6fc68c640568b087b6fd17b009e9236579552ee847bfdf0c22f` | MATCH |
| `tests/test_web.py` | `53b91001fe61c6961d20792b17aa265d25cf2baa9ad4f7b860ce0e808411e4d2` | MATCH |
| `tests/test_http_new_tools.py` | `b383df6e7fcc2f9dc77f6d6c540bc373f30a16c0c913f00822b47c16de5bc00e` | MATCH |
| `tests/js/app_filter.test.mjs` | `4d532db9be8f1e83d9857094ad8b72bc6fced1ee452f562c85cc34fd826f07a6` | MATCH |

### 12.3 返工附带功能改动的跨平台扫描

6 个工具文件与 `jsonloss.js` 的改动属功能加固：JWT 对 `1e400/1e309` 等溢出浮点显式拒绝（`jwt_decode.py` 新增 `_finite_float`，`math` 已在 `:2` 导入），使其落入 `invalid_jwt_json`（400）而非序列化阶段 500；URL 解析新增百分号转义语法 + 严格 UTF-8 字节校验（`url_parse.py`，仅用标准库 `urllib.parse.unquote_to_bytes`）；容量单位正则由 `\d` 收紧为 ASCII `[0-9]` 以拒绝全角数字（`bytes_units.py`）；日期差 `total_seconds` 整秒返回 int、非整秒返回保留微秒精度的 float，并补充毫秒口径注释（`date_diff.py`）；表达式 `round` 错误带参数名（`expression.py`）；`_shared.py` 把 `UnicodeEncodeError` 捕获置于通用 `ValueError` 之前（子类顺序正确）；`jsonloss.js` 对非有限数字 token 抛 `SyntaxError`、对象序列化遇 `undefined` 值输出 `null`。静态扫描未见 `os` 路径拼接、subprocess/shell、平台分支或 locale 依赖；Windows 3.13.0/3.13.16 与 Linux 3.10.12/3.12.11 全量 281 全绿，含 `tests/test_file_compare.py` 中文+空格路径 HTTP 用例及 Linux 中文空格副本回归。功能正确性定级归功能审核员，本报告仅确认无跨平台回归。

### 12.4 新发现问题（本轮复审）

- **Blocker：0；Major：0；Minor：0。**
- 观察项 O1（Nit 级，**既有行为、非本次返工引入**，不阻塞）：`toolbox/web/server.py:175` 对所有响应统一追加 `; charset=utf-8`，因此 `image/svg+xml` 的实际响应头为 `image/svg+xml; charset=utf-8`。该参数对 SVG/XML 媒体类型合法（UTF-8 为 XML 默认编码），Chromium 与自动化测试均接受，不影响 favicon 渲染；若追求响应头严谨，可对 `image/*` 等二进制类型跳过 charset 追加。
- 观察项 O2（测试覆盖限制，非产品缺陷）：bat 与 start.sh 的「首选解释器不满足 ≥3.10 → 回退次选」以及「两者均缺失 → 报错 exit 1」分支，因 Windows `py -3`/`python` 与 vm `python3` 均满足版本要求，本轮未做故障注入运行时验证；仅完成逐行静态核对 + 主分支真实启动（bat 进程树证明走 `py -3` 分支；start.sh 经 `exec python3` 启动）。
- 观察项 O3（取证手段限制）：内置浏览器页面截图无法捕获浏览器标签栏上的 favicon 像素；标签图标以资源 timing（200/306 B）、网络请求、console 零错误、`<link rel="icon">` 声明及同一 SVG 的页面内解码渲染（64×64，见 `rerereview-favicon.png`）共同证明。
- 审核员探针说明（非缺陷）：见 X-M1 末，2 条 CSP 内联样式报错来自审核员临时注入的取证卡，干净重载后 console 为零错误。

### 12.5 最终门禁结论

**PASS（返工波次复审通过）**：首轮 2 个 Minor（X-M1 favicon、X-M2 bat 版本门槛）与 4 个 Nit（X-N1 Server 指纹、X-N2 搜索折叠、X-N3 cp1252 编码、X-N4 安全响应头）**全部修复并经运行时闭环**；Windows 双解释器各 281 tests OK + node 15/15，Linux 3.10.12/3.12.11 各 281 OK + node 15/15 + `sh -n` 通过 + 中文空格副本 281 OK + 8832 `start.sh` 冒烟（53 工具 / favicon / 三个安全头 / CSP 逐字 / 两个 POST）通过；包与日志哈希链完整，10 个关键文件双平台逐字节一致。**无 Blocker、无 Major、无 Minor**，仅余 O1–O3 三条不阻塞的观察/限制。若汇总口径要求把 O1 计入 Nit，则结论等价于 **PASS-WITH-NITS**，但不影响放行。

**遗留限制**：①未对 bat/sh 的解释器回退与缺失分支做故障注入（O2）；②本轮浏览器未重跑首轮的大整数/下载落盘/390px 响应式等深度用例——返工对 `jsonloss.js` 的改动为边界加固（非有限数字、`undefined` 值），由 node 15/15 与页面零 console 错误覆盖，首轮浏览器证据对未改动路径仍然有效；③Linux 仅在 vm 云主机 x86_64 Debian 系验证，未覆盖 ARM 或其他发行版；④8811 端口的他人服务在本轮复审时已无监听，审核员未触碰（本审核员回收范围严格限定命令行含 `8832` 的进程，8765/PID 1888 全程未动）。
