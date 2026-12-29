# 专业视角投影层（Perspectives）

> Phase 2 事项 2。把同一份工具注册表按角色投影成 **5 个视角**：经典全景 `general`、学生 `student`、前端 `frontend`、运维与 SRE `ops`、白帽安全 `security`。
> 本层是**纯展示投影层**：只依赖 `core` 注册表与 `i18n`，不参与工具执行，不修改任何 `ToolSpec`，也不被 `core` 反向依赖。

---

## 1. 设计边界与兼容承诺

1. **`profile` 只是查询/视图概念，绝不进入执行参数。**
   - `POST /api/run` 的请求体仍只接受 `tool`、`args` 两个业务键；允许出现顶层可选 `profile` 键，但**值被完全忽略**（含字符串、数字、`null`、数组、对象、布尔），不参与工具绑定。
   - `args` 内出现 `profile` 仍由 `core` 参数绑定层按未知参数拒绝（HTTP 400 `unknown_parameter`）。
   - 其余未知顶层键（如 `bogus`）仍返回 400 `invalid_request`；`profile` 也不会掩盖未知工具（未知工具仍 404 `unknown_tool`）。
2. **`GET /api/tools` 裸数组结构与内容不变**：全 59 个工具、每项恰 7 键（`id/group/group_name/name/params/name_zh/name_en`），不含任何 `profile` 字段。
3. **依赖方向单向**：`web → perspectives → core/i18n`；`core/` 不得 `import` `web` 或 `perspectives`（`tests/test_perspectives.py::test_no_profile_in_core_layer` 以 import 语句正则守卫，注释/docstring 中提及不算违规）。
4. **仅标准库、完全离线、无第三方前端库/CDN**；CSP 四条指令逐字不变（无内联脚本/样式，全部走外部 `app.js`/`app.css` 与服务端渲染）。
5. **不删任何工具/测试/fixtures/screenshots**；视角只决定导航分组、hidden 菜单与快捷入口。**表单始终全量渲染 59 个 `<fieldset>`**，hidden 工具仍可通过搜索、`#id` 直达或「查看全部工具」使用。
6. 所有新增的**界面壳文案**（切换器、提示条、错误码等）中英双语进 `toolbox/locales/zh-CN.json` 与 `en.json`，过 `test_i18n.py` parity；视角自带的名称/描述/组名/badges 是数据，走 JSON 内 `name_zh/name_en`，**不入 locale 文件**。
7. 新路由与旧路由过完全相同的安全中间件：安全响应头、`Host`/`Origin` 校验、1 MiB body 上限与 413 有界排空；默认仅绑定 `127.0.0.1`；不记录请求输入（尤其 secret）。

---

## 2. 五个视角总览

`general` 由注册表 10 个 canonical group **代码自动生成**（`toolbox/perspectives/loader.py::general_profile`，`order=0`、`default=true`），磁盘上不存在 `general.json`，保证与注册表零漂移。其余 4 个为 `toolbox/perspectives/profiles/*.json`（`schema_version=1`），启动时自动发现并按 `order` 排序（10/20/30/40）。

| ID | 中文名 / English | order | 组数 | 组内工具（分配） | hidden | quick | 折叠组（`collapsed:true`） |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `general` | 经典全景 / Classic | 0 | 10 | 59 | 0 | 10 | 无（10 个 canonical 一级组） |
| `student` | 学生视角 / Student | 10 | 8 | 59 | 0 | 6 | 无（红线：全显、全展开、无 hidden） |
| `frontend` | 前端开发 / Frontend | 20 | 9 | 54 | 5 | 6 | `fe-advanced`（21） |
| `ops` | 运维与 SRE / Operations | 30 | 10 | 53 | 6 | 6 | `ops-advanced`（12） |
| `security` | 白帽安全 / Security | 40 | 8 | 58 | 1 | 8 | `sec-advanced`（19） |

> 「组内工具」= 所有 `groups[].tools` 之和；它与 `hidden` 恰好拼成 59，且同一工具在同一视角内最多属于一个组（不做跨组复制）。`quick` 是顶部/侧栏快捷入口，只引用非 hidden 的已分配工具，每份 catalog 仅一份 `quick`，group 对象不含 quick 字段。

### 2.1 折叠口径（组级，无工具级折叠）

v1 schema 只有**组级** `collapsed`，没有工具级折叠：

- 三个专业视角（`frontend`/`ops`/`security`）的**主组全部 `collapsed:false`**，只放角色高频主干，SSR 首屏与前端重建均默认展开。
- 每个专业视角**唯一**一个 `collapsed:true` 的「进阶与实验 / Advanced & Experiments」组（id 以 `-advanced` 结尾）。
- 该折叠组的成员 = ① `docs/FEATURE_TRIAGE.md` §5.4 各组标「（收）」的工具 与 ② 全局 12 个进阶保留 ID 的**并集**，再剔除该视角的 hidden（hidden 优先，不进任何 group，含折叠组）。
- `student` 与 `general` 不使用折叠组：student 全部 `collapsed:false`；general 的 10 个 canonical 组在数据层同样全部 `collapsed:false`（没有进阶收纳组）。
- **general 的手风琴初始开合说明**：基线旧页 SSR 的 `<details>` 不带 `open`（首屏全部收起，选中工具时由 JS 展开所在组），`test_web.py` 以 `<details data-group="` 前缀计数锁定该结构。为保持「旧体验不变」，general 的 SSR 走独立的动态分组旧路径（`_general_navigation`，不经过 profile JSON/catalog 缓存，兼容测试对 `registry.list_tools` 的单工具 patch），前端 `buildGroupDetails` 对 `general` 也强制沿用默认收起；这与 `collapsed:false` 不矛盾——该字段在专业视角表达「是否为进阶收纳折叠组」，general 不存在收纳组，其视觉收起是原生手风琴的初始态。

### 2.2 hidden 与折叠是两个维度

`hidden[]` 表示「不在该视角菜单中展示」，但：

- 仍进入 catalog 的 `all[]`（注册表顺序、含 hidden）与搜索索引；
- 搜索命中时在 `#hidden-results` 独立容器展示，并带「不在当前视角分类 / Not in this perspective」徽标；
- 点击结果或用 `#<tool-id>` 直达时正常打开工具面板，结果区上方显示双语提示条 `#profile-notice`（含工具名与「查看全部工具」按钮，按钮推荐切到 `general`，因为 general 全显）；
- hidden 工具的 `<fieldset>` 仍随页面全量渲染（共 59 个），因此直达无需额外请求表单。

hidden 清单（与 `docs/FEATURE_TRIAGE.md` §2.3/§5.4 及编排者裁定一致）：

- `frontend`（5）：`encoding.morse`、`encoding.rot13`、`interpreter.brainfuck`、`interpreter.lisp`、`interpreter.stack_vm`（趣味玩具/冷门解释器）。
- `ops`（6）：上述 5 个 + `misc.color`。
- `security`（1）：仅 `misc.color`（安全视角保留三个解释器与摩斯/ROT13 于折叠进阶组）。
- `student`：空（教学红线，59 个全部可见）；`general`：空。

---

## 3. 各视角组 → 工具 ID 完整清单（复核用）

> 以下为磁盘上 4 个 JSON 的权威内容快照（2026-12-28 实测）。组名后 `[展开]`/`[折叠]` 对应 `collapsed`；`★` 为 `badge_zh/badge_en="新/New"`。

### 3.1 student（order 10，8 组 59 工具，hidden 0，quick 6）

1. `stu-program` 程序设计与解释器 / Programming & Interpreters `[展开]`（4）：
   `interpreter.expression`, `interpreter.stack_vm`, `interpreter.brainfuck`, `interpreter.lisp`
2. `stu-numeric` 计算机组成与数制 / Computer Organization & Number Systems `[展开]`（5）：
   `numeric.base`, `numeric.bitwise`, `numeric.ieee754`, `numeric.bytes`, `misc.endian`
3. `stu-encoding` 编码与字符集 / Encoding & Character Sets `[展开]`（12）：
   `encoding.base64`, `encoding.base64url`, `encoding.jwt`, `encoding.base32`, `encoding.hex`, `encoding.url`, `encoding.html`, `encoding.charset`, `encoding.unicode_escape`, `encoding.morse`, `encoding.rot13`, `misc.codepage`
4. `stu-crypto` 密码学入门：哈希、认证与口令 / Cryptography Basics: Hashing, Auth & Secrets `[展开]` **★新/New**（13）：
   `hash.md5`, `hash.sha1`, `hash.sha256`, `hash.sha512`, `hash.hmac`, `hash.crc32`, `hash.uuid4`, `crypto.pbkdf2`, `crypto.password_strength`, `crypto.token`, `crypto.totp`, `crypto.jwt`, `crypto.xor`
5. `stu-network` 计算机网络 / Computer Networks `[展开]`（5）：
   `network.cidr`, `network.url`, `network.tcp`, `network.dns`, `network.http`
6. `stu-text-data` 文本与数据处理 / Text & Data Processing `[展开]`（10）：
   `text.stats`, `text.frequency`, `text.dedup`, `text.sort`, `text.case`, `text.diff`, `text.regex`, `format.json`, `format.csv_json`, `format.xml`
7. `stu-time` 时间与调度 / Time & Scheduling `[展开]`（4）：
   `time.timestamp`, `time.date_diff`, `time.timezone`, `time.cron`
8. `stu-misc` 开发效率与杂项 / Productivity & Miscellaneous `[展开]`（6）：
   `misc.color`, `misc.naming`, `misc.randstr`, `misc.uuid`, `hash.file`, `hash.compare`

- **quick（6）**：`encoding.base64`, `hash.sha256`, `crypto.jwt`, `text.regex`, `format.json`, `network.cidr`
- **unlisted 安全网**：`stu-more` 其他工具 / More tools（折叠）

### 3.2 frontend（order 20，9 组：54 分配 + 5 hidden，quick 6）

1. `fe-text` 文本处理 / Text Processing `[展开]`（7）：
   `text.case`, `text.sort`, `text.dedup`, `text.frequency`, `text.stats`, `text.diff`, `text.regex`
2. `fe-format` 数据格式 / Data Formats `[展开]`（2）：`format.json`, `format.csv_json`
3. `fe-encoding` 编码与转义 / Encoding & Escaping `[展开]`（8）：
   `encoding.base64`, `encoding.base64url`, `encoding.hex`, `encoding.url`, `encoding.html`, `encoding.unicode_escape`, `encoding.jwt`, `crypto.xor`
4. `fe-style` 界面与样式 / UI & Styling `[展开]`（2）：`misc.color`, `misc.naming`
5. `fe-identity` 标识与随机 / IDs & Randomness `[展开]`（3）：`hash.uuid4`, `misc.uuid`, `misc.randstr`
6. `fe-network` 网络与调试 / Network & Debugging `[展开]`（3）：`network.url`, `network.http`, `time.timestamp`
7. `fe-hash` 哈希校验与容量单位 / Hashing, Checksums & Units `[展开]`（3）：`hash.md5`, `hash.sha256`, `numeric.bytes`
8. `fe-auth` 接口与认证 / APIs & Authentication `[展开]`（5）：
   `crypto.jwt`, `crypto.password_strength`, `crypto.pbkdf2`, `crypto.token`, `crypto.totp`
9. `fe-advanced` 进阶与实验 / Advanced & Experiments `[折叠]`（21）：
   `encoding.base32`, `encoding.charset`, `hash.sha1`, `hash.sha512`, `hash.hmac`, `hash.crc32`, `hash.file`, `hash.compare`, `numeric.base`, `numeric.bitwise`, `numeric.ieee754`, `format.xml`, `time.date_diff`, `time.timezone`, `time.cron`, `network.cidr`, `network.tcp`, `network.dns`, `interpreter.expression`, `misc.endian`, `misc.codepage`

- **hidden（5）**：`encoding.morse`, `encoding.rot13`, `interpreter.brainfuck`, `interpreter.lisp`, `interpreter.stack_vm`
- **quick（6）**：`encoding.base64`, `format.json`, `text.regex`, `crypto.jwt`, `network.url`, `misc.color`
- **unlisted 安全网**：`fe-more`（折叠）

### 3.3 ops（order 30，10 组：53 分配 + 6 hidden，quick 6）

1. `ops-network` 网络与运维 / Network & Operations `[展开]`（5）：
   `network.cidr`, `network.tcp`, `network.dns`, `network.http`, `network.url`
2. `ops-time` 时间与调度 / Time & Scheduling `[展开]`（3）：`time.cron`, `time.timestamp`, `time.date_diff`
3. `ops-integrity` 文件完整性与哈希 / File Integrity & Hashing `[展开]`（4）：`hash.compare`, `hash.sha256`, `hash.sha512`, `hash.md5`
4. `ops-log` 日志与文本处理 / Logs & Text Processing `[展开]`（6）：
   `text.regex`, `text.frequency`, `text.stats`, `text.dedup`, `text.sort`, `text.diff`
5. `ops-format` 数据格式转换 / Data Format Conversion `[展开]`（2）：`format.json`, `format.csv_json`
6. `ops-encoding` 编码与字符集 / Encoding & Character Sets `[展开]`（7）：
   `encoding.charset`, `encoding.base64`, `encoding.base64url`, `encoding.hex`, `encoding.url`, `encoding.jwt`, `crypto.xor`
7. `ops-capacity` 容量与数值计算 / Capacity & Numeric Computing `[展开]`（3）：`numeric.bytes`, `numeric.base`, `numeric.bitwise`
8. `ops-auth` 认证与密钥 / Authentication & Secrets `[展开]`（8）：
   `crypto.totp`, `crypto.pbkdf2`, `crypto.token`, `crypto.jwt`, `crypto.password_strength`, `hash.hmac`, `hash.file`, `misc.randstr`
9. `ops-identity` 标识与命名 / IDs & Naming `[展开]`（3）：`hash.uuid4`, `misc.uuid`, `misc.naming`
10. `ops-advanced` 进阶与实验 / Advanced & Experiments `[折叠]`（12）：
    `encoding.base32`, `encoding.html`, `encoding.unicode_escape`, `hash.sha1`, `hash.crc32`, `numeric.ieee754`, `misc.endian`, `misc.codepage`, `format.xml`, `time.timezone`, `text.case`, `interpreter.expression`

- **hidden（6）**：`encoding.morse`, `encoding.rot13`, `interpreter.brainfuck`, `interpreter.lisp`, `interpreter.stack_vm`, `misc.color`
- **quick（6）**：`network.cidr`, `hash.file`, `text.regex`, `crypto.totp`, `crypto.pbkdf2`, `crypto.jwt`
- **unlisted 安全网**：`ops-more`（折叠）

### 3.4 security（order 40，8 组：58 分配 + 1 hidden，quick 8）

1. `sec-crypto` 密码学：哈希、口令与令牌 / Cryptography: Hashing, Secrets & Tokens `[展开]` **★新/New**（14）：
   `crypto.pbkdf2`, `crypto.password_strength`, `crypto.token`, `crypto.totp`, `crypto.jwt`, `crypto.xor`, `hash.md5`, `hash.sha1`, `hash.sha256`, `hash.sha512`, `hash.hmac`, `hash.file`, `hash.compare`, `hash.uuid4`
2. `sec-encoding` 编码、字符集与混淆 / Encoding, Charsets & Obfuscation `[展开]`（8）：
   `encoding.base64`, `encoding.base64url`, `encoding.hex`, `encoding.url`, `encoding.html`, `encoding.unicode_escape`, `encoding.jwt`, `encoding.charset`
3. `sec-network` 网络侦察 / Network Reconnaissance `[展开]`（5）：
   `network.cidr`, `network.dns`, `network.tcp`, `network.http`, `network.url`
4. `sec-text` 文本、正则与数据格式 / Text, Regex & Data Formats `[展开]`（6）：
   `text.regex`, `text.frequency`, `text.dedup`, `text.sort`, `text.diff`, `format.json`
5. `sec-numeric` 字节、数值与位运算 / Bytes, Numbers & Bit Operations `[展开]`（2）：`numeric.base`, `numeric.bitwise`
6. `sec-time` 时间线与取证 / Timeline & Forensics `[展开]`（2）：`time.timestamp`, `time.date_diff`
7. `sec-random` 随机数与标识 / Randomness & IDs `[展开]`（2）：`misc.randstr`, `misc.uuid`
8. `sec-advanced` 进阶与实验 / Advanced & Experiments `[折叠]`（19）：
   `encoding.base32`, `encoding.morse`, `encoding.rot13`, `hash.crc32`, `numeric.ieee754`, `misc.endian`, `misc.codepage`, `numeric.bytes`, `format.xml`, `format.csv_json`, `time.timezone`, `time.cron`, `text.stats`, `text.case`, `interpreter.stack_vm`, `interpreter.expression`, `interpreter.brainfuck`, `interpreter.lisp`, `misc.naming`

- **hidden（1）**：`misc.color`
- **quick（8）**：`crypto.jwt`, `crypto.pbkdf2`, `crypto.totp`, `hash.sha256`, `hash.hmac`, `network.cidr`, `network.dns`, `text.regex`
- **unlisted 安全网**：`sec-more`（折叠）

### 3.5 general（自动生成，无 JSON）

按注册表 canonical group 顺序生成 10 组，组成员顺序与 `tool_metadata(registry)` 完全一致：`encoding`(11)、`hash`(9)、`crypto`(6)、`numeric`(4)、`text`(7)、`format`(3)、`time`(4)、`network`(5)、`interpreter`(4)、`misc`(6)；`quick` 为每组第一个工具（10 个）；`hidden=[]`。

---

## 4. profile JSON Schema（schema_version=1）

文件位于 `toolbox/perspectives/profiles/<id>.json`，文件名必须等于 `id`，启动时自动发现 `*.json`（按文件名排序读取，再按 `order` 排序输出）。

```json
{
  "schema_version": 1,
  "id": "security",
  "order": 40,
  "default": false,
  "name_zh": "白帽安全",
  "name_en": "Security",
  "description_zh": "……",
  "description_en": "……",
  "groups": [
    {
      "id": "sec-crypto",
      "name_zh": "密码学：哈希、口令与令牌",
      "name_en": "Cryptography: Hashing, Secrets & Tokens",
      "collapsed": false,
      "badge_zh": "新",
      "badge_en": "New",
      "tools": ["crypto.pbkdf2", "..."]
    }
  ],
  "hidden": ["misc.color"],
  "quick": ["crypto.jwt", "hash.sha256"],
  "unlisted_group": {
    "id": "sec-more",
    "name_zh": "其他工具",
    "name_en": "More tools",
    "collapsed": true
  }
}
```

| 字段 | 必填 | 规则 |
| --- | --- | --- |
| `schema_version` | 是 | 必须为整数 `1`（`SCHEMA_VERSION`）。 |
| `id` | 是 | `^[a-z][a-z0-9_-]*$`，与文件名一致、全局唯一；不得为 `general`（general 代码生成，JSON 声明即校验错误）。 |
| `order` | 是 | JSON 视角为 **1–9999** 整数（N2：`0` 是代码生成 general 的保留值，JSON 声明 `order=0` 直接校验失败），全局唯一；general 固定 `0`，已交付四视角为 10/20/30/40。 |
| `default` | 是 | 布尔；JSON 必须为 `false`（仅自动生成的 general 允许 `true`）。 |
| `name_zh` / `name_en` | 是 | 非空字符串，视角名（`/api/profiles` 与切换器 option 使用）。 |
| `description_zh` / `description_en` | 是 | 非空字符串，视角简介（catalog `profile.description` 按语言本地化）。 |
| `groups[]` | 是 | 非空数组；组 `id` 在同一 profile 内唯一，正则 `^[a-z][a-z0-9_-]*(?:\.[a-z0-9_-]+)*$`。 |
| `groups[].name_zh/name_en` | 是 | 非空双语组名。 |
| `groups[].collapsed` | 是 | 布尔；仅专业视角唯一 advanced 组为 `true`，其余 `false`。 |
| `groups[].badge_zh/badge_en` | 否 | 必须**同时**提供非空字符串或同时省略；当前仅两个密码学入门主组使用「新/New」徽标。 |
| `groups[].tools` | 是 | 非空数组，工具 ID 有序、组内不重复、必须存在于注册表；同一 profile 内一个工具只能属于一个组。 |
| `hidden` | 是 | 工具 ID 数组（可为空）；ID 必须存在，不得与任何 `groups[].tools` 相交（hidden 优先），数组内不重复。 |
| `quick` | 是 | 非空工具 ID 数组；必须存在且不得是 hidden；不要求覆盖全部组。 |
| `unlisted_group` | 否 | 未来新工具安全网：`{id, name_zh, name_en, collapsed?}`；`id` 不得与显式 group 冲突，`collapsed` 缺省 `true`。省略时内置兜底组 id `__unlisted__`、组名取 i18n `perspective.unlisted_group_name`（中英双语）。 |

### 4.1 全量覆盖硬门禁

传入真实注册表加载时（服务启动与测试均如此），`validate_profile(..., require_full_coverage=True)` 要求**每个已交付 profile 的 59 个工具在 `groups[].tools` 与 `hidden` 的并集中恰好出现一次**：

- 未知 ID（groups/hidden/quick）→ `ProfileError`；
- 同一工具跨组重复、组内重复、hidden 与 group 相交、quick 命中 hidden → `ProfileError`；
- 有工具既未分组也未 hidden → `ProfileError`（已交付 JSON 不允许依赖 `unlisted_group` 兜底）。

`unlisted_group` 只在 `build_catalog` 构建时生效：若注册表出现 profile 未显式分配的新工具（未来新增），按注册表顺序自动收纳进该组，保证线上不丢工具；该安全网由 `tests/test_perspectives.py::test_unlisted_group_safety_net_for_future_tool` 用 fake registry 验证，`test_shipped_profiles_have_no_unlisted_tools` 反向锁定已交付 JSON 不允许实际触发兜底。

### 4.2 加载失败策略

- 开发期 `load_profiles(registry)` 对 JSON 解析错误（带文件名与行列号）、schema/覆盖校验错误 **fail-loud** 抛 `ProfileError`/`UnknownProfileError`。
- 服务启动时（`ToolboxServer.__init__`）捕获全部加载异常，向 **stderr** 打印 `[perspectives] 视角配置加载失败，回退仅 general：…`（只含配置错误，不含请求体/secret），并以 `[general_profile(registry)]` 继续启动；`/api/tools`、`/api/run` 与首页 general 不受影响。`test_server_fallback_to_general_when_profiles_broken` 锁定该回退。

---

## 5. HTTP API 与 SSR

### 5.1 `GET /api/profiles`

裸数组（与 `/api/tools` 风格一致），按 `order` 升序，元素恰 7 个公开字段：

```json
[
  {"id": "general", "name_zh": "经典全景", "name_en": "Classic",
   "description_zh": "……", "description_en": "……",
   "order": 0, "default": true}
]
```

### 5.2 `GET /api/catalog?profile=<id>&lang=zh-CN|en`

返回 `build_catalog` 结果：

```json
{
  "profile": {"id", "order", "default", "name_zh", "name_en",
              "description_zh", "description_en", "name", "description"},
  "groups": [
    {"id", "name", "collapsed", "badge", "icon",
     "tools": [ /* 与 /api/tools 元素完全同构的 7 键元数据 */ ]}
  ],
  "hidden": [ /* hidden 工具元数据，按注册表顺序 */ ],
  "all": [ /* 全部 59 个工具元数据，注册表顺序，含 hidden */ ],
  "quick": [ /* quick 工具元数据，按 JSON 顺序 */ ]
}
```

- `icon` 取组内第一个工具的 canonical group 图标键（sprite 仅含 canonical 图标）；空组不会出现（schema 要求 `tools` 非空）。
- 工具元数据复用 `core.registry.tool_metadata`（与 `/api/tools` 同一序列化函数，`web/views.py` 仅再导出兼容）；`tests/test_catalog_tools_match_api_tools_exactly` 以 **5 视角 × zh-CN/en 矩阵**（HTTP 层循环）断言 catalog 的 `all` 与 `GET /api/tools?lang=` 列表（含顺序与每对象键值）逐对象相等。
- `lang` 处理：合法 `zh-CN`/`en` 覆盖 `Accept-Language`；**非法、空值或重复的 `lang` 不返回 400**，回退 `Accept-Language` 权重匹配，再回退中文。
- `profile` 处理：
  - 缺省（不带参数）= `general`（宽容默认，与 `GET /` 一致）；
  - 未知 ID、空串 `profile=`、重复参数 `profile=a&profile=b` → **400** 标准信封 `{"ok":false,"error":{"code":"invalid_profile","message":"…"}}`，消息按 `lang` 双语，**无占位符**（`_error` 不做 format，测试锁定消息中不含 `{`）。

示例：

```sh
curl -s "http://127.0.0.1:8846/api/profiles"
curl -s "http://127.0.0.1:8846/api/catalog?profile=security&lang=en"
curl -i "http://127.0.0.1:8846/api/catalog?profile=bogus"   # 400 invalid_profile
```

### 5.3 SSR 深链 `GET /?profile=<id>&lang=…`

- 合法 profile（含 `general`）返回 200 `text/html`：侧栏切换器服务端渲染 5 个 `<option>`（当前项 `selected`），`#nav-groups` 按该视角渲染 `<details data-group data-profile-group>`，主组带 `open`、advanced 组不带；快捷行渲染 `quick`；**59 个 fieldset 全量输出**。
- 语言切换锚点 `#language` 的 href 保留 `profile` 与语言切换语义：非 general 为 `/?lang=<other>&profile=<id>`，general 为经典的 `/?lang=<other>`（不带 profile，保持旧 URL 与 `test_web.py` 精确 href 断言）。
- 未知/空/重复 `profile` → **400 `text/html` 双语错误页**（`render_profile_error`，与主页面共用 `app.css`、无内联脚本/样式），**不静默回退 general**，便于发现拼写错误；错误页提供「查看全部工具」（`/?profile=general`）与「首页」两个链接。
- 不带 `profile` 的 `GET /` 与 `/?profile=general` 均渲染经典 general 页面（旧结构、旧语言 href）。

### 5.4 `POST /api/run` 兼容行为

见 §1 第 1 条。`profile` 不出现在工具绑定、日志或错误 details 中；`/api/run` 的响应信封与状态码（200/400/404/413/500）完全不变。

---

## 6. 前端行为（原生 JS/CSS，无新依赖）

- **切换器**：侧栏（窄屏抽屉内）`#profile-switch` 为服务端渲染的 `<select>`，含双语 `<label for>` 与 `aria-label`；旁侧 `#profile-status` 以 `role="status"` 播报「正在切换视角…/切换失败」。
- **初始视角优先级**：URL `?profile=`（SSR 已渲染）→ `localStorage["toolbox.profile"]`（与 `toolbox.lang`/`toolbox.theme` 同样经 `try/catch` 封装，禁用存储时静默降级）→ `general`。非法 URL/存储值按优先级回退。
- **切换过程**：`change` 后 `fetch('/api/catalog?profile=…&lang=…')`，用 `AbortController` 中止上一次未完成请求防竞态；切换期间禁用下拉框；成功后**只重建 `#nav-groups` 与 `.shortcuts`**（`replaceChildren` + `createElement/textContent/createElementNS` 构建，**不新增任何 innerHTML sink**），并：
  - 写 `localStorage.toolbox.profile`；
  - `history.replaceState` 同步 `?profile=`（保留 `lang` 与当前 `#tool-id` hash，不新增历史条目）；
  - 重新执行搜索过滤与 `selectTool()`，**保留当前选中工具、表单输入（含 secret 已在成功后清空的既有行为）与结果区**，不整页刷新；
  - 失败时下拉框回退到原视角并显示双语失败状态，SSR 导航仍可手动使用。
- **搜索索引 `all[]`（含 hidden）**：`filterTools()` 实时查询 DOM（视角重建后旧 NodeList 失效，故不缓存静态集合）；hidden 命中由独立的 `#hidden-results` 容器渲染，链接带 `hidden-tool-badge` 徽标；无命中时 `#no-matches` 计数包含 hidden 结果。
- **侧栏总数口径（N7）**：侧栏 `.category-label` 中的 `59` 是**全部工具总数**（含当前视角 hidden、可搜索并直达，与 `/api/tools` 长度一致），**不是**当前视角导航内的分配数；各视角「组内分配数 / hidden 数」以 §2 总览表与 `/api/catalog` 的 `groups`+`hidden` 计数为准（如 frontend 导航分配 54 + hidden 5 = 59）。
- **计数与徽标分离（M1/F1）**：每个组 `<summary>` 内徽标 `<span class="group-badge">`（仅「新/New」等静态徽标）与计数 `<span class="group-count">` 是两个独立节点；`filterTools()` 只写 `.group-count` 的 `textContent`（可见数/总数），绝不覆盖徽标。`summary span` 通用计数样式已收敛为 `summary .group-count`（N8），避免未来新增 summary span 被 `margin-left:auto` 误伤。
- **hidden 结果行可换行（F4）**：`#hidden-results` 为 `minmax(0,1fr)` 单列网格；结果行 `flex-wrap:wrap`，名称 `.hidden-tool-name{flex:1 1 auto;min-width:0;overflow-wrap:anywhere}`，徽标 `.hidden-tool-badge{flex:0 0 auto;white-space:nowrap;margin-left:auto}`；窄侧栏（约 272px 内容宽）或 390px 抽屉中，英文长徽标「Not in this perspective」放不下时换到第二行右对齐，名称占满首行且不被压成竖排。
- **直达 hidden 工具**：`selectTool()`/`hashchange` 打开对应面板（fieldset 全量存在），`updateProfileNotice()` 显示 `#profile-notice`，文案模板 `web.profile_hidden_notice` 的 `{name}` 由 `catalog.all` 元数据替换；「查看全部工具」按钮 `#profile-notice-general` 调用 `switchProfile("general")`（推荐方案：general 全显，无需临时分组）。
- **语言切换**：`#language` 锚点 href 在服务端已带当前 profile；`rewriteLanguageHref()` 在前端切换视角时同步重写（保留 `lang`、profile 与工具 hash；切到 general 时删除 `profile` 参数）。语言点击本身只负责 remember，整页重载后由 SSR 保持 profile。
- **持久化边界**：仅 `localStorage.toolbox.profile` 一个新键（`tests/js/secret_clear.test.mjs` 的 remember 白名单已最小更新）；**不做** `sessionStorage` 表单草稿恢复（secret 不得持久化，本波保守跳过）；secret 不进入 storage/URL/DOM 文本。
- **可测试纯函数**：`window.ToolboxProfiles` 暴露 `resolveInitialProfile`、`hiddenIdsOf`、`filterHiddenTools`、`languageHrefForProfile`、`profileUrlFor`、`withProfileParam`，由 `tests/js/app_profiles.test.mjs` 在 node `vm` + 最小 DOM 桩中直接驱动。
- **样式**：`app.css` 追加 `.profile-switch`、`.group-badge`、`.hidden-results`、`.hidden-tool-badge`、`.profile-notice`、`.error-page` 等规则，全部复用现有 CSS 变量，适配暗色主题与 `52rem` 抽屉断点。错误页 `.error-page` 显式 `display:block`（F2，避免被全局 `main` 两列 grid 命中错位）；系统暗色偏好下通过 `@media (prefers-color-scheme: dark)` 在 `.error-page` 作用域重声明暗色变量（F3，纯 CSS、无内联脚本、不改 CSP），并以 `body:has(> main.error-page)` 同步卡片外页面底色，该规则只在错误页命中，不影响主应用 `data-theme` 主题逻辑。

---

## 7. 如何新增一个角色视角

1. 复制 `toolbox/perspectives/profiles/student.json` 为 `<new-id>.json`（文件名 = `id`，正则 `^[a-z][a-z0-9_-]*$`）。
2. 填 `schema_version: 1`、唯一 `order`（现有占用 0/10/20/30/40，建议间隔 10）、双语 `name_*`/`description_*`。
3. 按角色组织 `groups[]`（组 id 建议 `<角色前缀>-<语义>`），把 **59 个工具 ID 全部显式分配**到 `groups[].tools` 或 `hidden[]`（恰好一次；hidden 不得进组）；填写非空 `quick[]`（不得 hidden）；按需配置 `unlisted_group`（未来工具兜底，已交付视角不会实际触发）。
4. 主组保持 `collapsed:false`；若需要进阶收纳组，全 profile 只允许一个 `collapsed:true` 组，且不得把高频主干整组折叠；hidden 与折叠组互斥（hidden 优先）。
5. 不需要改 Python 代码、模板或前端：`load_profiles()` 自动发现，`/api/profiles`、`/api/catalog`、`/?profile=` SSR、侧栏切换器与搜索/提示行为全部自动生效；视角自带文案走 JSON 双语，无需动 locale。
6. 跑门禁：`py -3 -B -m unittest discover -s tests -t . -q`、`python -B ...`、`node --test tests/js`。`test_perspectives.py` 的覆盖/计数/折叠策略测试若对新视角有硬编码期望（如 `EXPECTED_GROUP_COUNTS`、`EXPECTED_HIDDEN`、`PROFILE_IDS`），按新视角的实际编排增量更新；**不得为了过测试把工具从 JSON 中删掉或让 `unlisted_group` 兜底已交付工具**。
7. 若新增的是**工具**而非视角：在 `toolbox/tools/` 登记并同步 `group.*` 双语与计数测试后，四个专业视角 JSON 必须显式补入该工具（否则全量覆盖校验失败）；在补入前，`unlisted_group` 会在运行时安全网收纳，但门禁测试会因「已交付 profile 存在 unlisted 工具」失败，提醒完成编排。

---

## 8. 测试与门禁（2026-12-28 实测）

### 8.1 Python：`tests/test_perspectives.py`（44 个测试方法，4 个测试类；双审核整改波后）

- `ProfileCoverageTests`（8）：发现/排序/general 代码生成；四 JSON 全量恰好一次覆盖；hidden 集合裁定；组数/quick/折叠策略（N1：唯一 advanced 组 id 精确为 `fe/ops/sec-advanced`、位于末位、其余组 `collapsed is False`）；**N5 三个折叠组精确成员集合硬编码**（fe 21/ops 12/sec 19，不从 JSON 反推）；全局 12 进阶并集入唯一折叠组且剔除 hidden；badge 仅出现在 crypto 入门组；catalog 形状与 `/api/tools` 同构。
- `ValidateProfileTests`（19）：规范化、schema_version、id=文件名、禁止 general.json、order 唯一、**N2 JSON `order=0`/负数/越界拒绝（1–9999，general 固定 0 由代码生成）**、JSON 禁 default=true、双语必填、未知 ID、跨组重复、hidden 相交、quick hidden、缺覆盖、badge 双语成对、空 groups、unlisted id 冲突、损坏 JSON 文件名报错、fake registry 的 unlisted 安全网、已交付 JSON 无 unlisted 工具。
- `ProfileHttpTests`（14）：`/api/profiles` 裸数组 7 键；catalog 五视角与缺省 general；**N6 catalog 与 `/api/tools` 逐对象相等矩阵化到 5 视角 × zh-CN/en（HTTP 循环）**；非法/空/重复 profile 400 双语信封且消息无占位符；**N4 非法/空/重复 lang 不 400 且断言回退后的中英视角名/组名**；`/api/tools` 裸数组 7 键不变；`/api/run` 顶层 profile 忽略（六种值含 `True`）+ args.profile 拒绝 + 未知顶层键 + 未知工具；五视角 SSR（option/分组数/quick/59 fieldset）；hidden 不在 nav 但 fieldset 仍在；student 全展开/专业视角 advanced 收起；未知 profile 400 HTML 非 JSON；**m2 SSR XSS 载荷转义（无原始 `<img`/`onerror="`，含 `&lt;img`/`&quot;`）与重复 profile 400 HTML**；语言 href 保 profile（general 除外）；profiles 损坏时服务回退仅 general。
- `I18nAndFrontendGuardTests`（3）：12 个新 i18n 键中英 parity 与占位符契约；模板/app.js 源码契约（挂载点、无 `.innerHTML` sink、`toolbox.profile` remember、catalog fetch、AbortController、run body 仍仅 tool/args）；`core/` 不 import web/perspectives。

### 8.2 Node：`tests/js/app_profiles.test.mjs`（5 个用例，已登记 `tests/js/index.js`）

vm 加载真实 `app.js` + 最小 DOM 桩，覆盖：初始视角优先级（URL→存储→general，非法值回退）、`hiddenIdsOf`、`filterHiddenTools`（id/中文/英文/大小写/非 hidden 排除/空 query/异常入参/数组形态 hidden）、`languageHrefForProfile`/`withProfileParam`/`profileUrlFor`（general 删 profile 保 lang+hash、切换替换而非重复、无 hash 不追加 `#`、绝对 URL 归一、旧 hash 覆盖）、源码守卫（catalog URL、AbortController、remember 键、无 `.innerHTML`、run body 不含 profile）。

`tests/js/app_filter.test.mjs`（4 个用例）在同一 vm 桩上覆盖搜索折叠/恢复，以及双审核整改新增的 **M1/F1 徽标回归**（带「新」徽标组初始/搜索/清空后 `.group-badge` 文本不变、`.group-count` 计数正确，无徽标控制组照常）与 **F6**（点击「查看全部工具」先清空搜索词并同步 `filterTools()` 复位，再请求 `profile=general` catalog）。

### 8.3 原始统计（项目根，双审核整改波最终复跑）

- `py -3 -B -m unittest discover -s tests -t . -q`（Python 3.13.0）：**`Ran 460 tests … OK`**（视角波 457；整改波净 +3 个测试方法：N2 order=0、m2 SSR 转义/重复、N5 折叠组成员集合；`tests/test_web.py` 仅 m3 两处空 body 加固，无断言删减）。
- `python -B -m unittest discover -s tests -t . -q`（PATH Python 3.13.16）：**`Ran 460 tests … OK`**（m3 后连跑 5 次均 OK，无 WinError 10053）。
- `node --test tests/js`（v22.23.2）：**`# tests 28 / # pass 28 / # fail 0`**（jsonloss 13、app_filter 4、app_profiles 5、secret_clear 6；视角波为 26，整改波 +2：M1/F1 徽标回归、F6 清搜索词）。
- 词典：zh-CN/en 各 **304** 个叶子键（292 → 304，视角波 +12：8 个 `web.profile_*`、`error.invalid_profile`、3 个 `perspective.*`），parity（键集合 + 占位符）通过；整改波未新增 locale 键。

### 8.4 真实 HTTP 冒烟（127.0.0.1:8846，临时脚本，105 项全 PASS）

覆盖：五视角 `/api/profiles` 与 `/api/catalog` 计数/结构/同构/覆盖；折叠与 hidden 口径；中英双语与 lang 回退；非法 profile 400 信封；`/api/tools` 59×7 键不变；`/api/run` 顶层 profile 六种值忽略、args.profile `unknown_parameter`、未知顶层键；五视角 SSR 深链、student 展开/frontend 折叠/hidden 不出现在 nav 但 fieldset 存在、语言 href、未知 profile 400 HTML；4 个静态资源与 `ToolboxProfiles` 源码；四条安全头 + CSP 逐字；伪造 Host/Origin 403、合法 Origin 200；1.1 MB body → 413 排空且服务存活；未知 API 404。验毕按监听 PID 与启动器 PID 回收，8846 释放。

### 8.5 双审核合并修复波（8850 真实 HTTP + 真实 Chromium 几何实测）

- HTTP 冒烟（`%TEMP%` 临时脚本，28 项全 PASS）：五视角 `/api/catalog` 200/all=59、非法 profile 400 `invalid_profile`、`/?profile=security` SSR 含 `class="group-count"`/`class="group-badge"` 且 sec-crypto 为「徽标 `新` + 计数 14」两个独立节点、student 页 stu-crypto「新 + 13」、未知 profile 400 `text/html` 错误页、XSS 载荷转义（无原始 `<img`/`onerror="`，含 `&lt;img`/`&quot;`）、app.css/app.js 新规则与 F6 代码、`/api/tools` 结构不变、`/api/run` 顶层 profile 忽略与 `args.profile` 拒绝、CSP 逐字与安全头。
- 内置 Chromium（CDP 模拟 1280×960 与 390×844）实测：
  - **M1/F1**：security 搜 `color`（hidden）时 sec-crypto 计数实时变 `0` 而徽标仍为 `New`；student 搜 `jwt` 时 stu-crypto 计数 `1`、徽标仍为 `新`（`summaryText=密码学入门：哈希、认证与口令新1`，徽标未被数字覆盖）。
  - **F4 几何**：1280 桌面侧栏（行内容宽 171.2px）英文 security 搜 `color`、frontend 搜 `morse` 时，名称均为 **171.2×21.7px 单行**（`scrollHeight=clientHeight=22`，无竖排），141.4px 英文长徽标换到第二行且 `margin-left:auto` 右对齐（右缘 235.2=内容右缘），`row-gap=4.8px`（`.3rem`；实测发现 `gap:.5rem` shorthand 在前会覆盖，已调整声明顺序），`document.scrollWidth=1280` 无横向滚动；390px 抽屉（抽屉宽 336、行内容 236px）名称 236×21.7px 单行、徽标第二行右对齐、无溢出；547px 抽屉中文 security 搜「颜色」时短徽标「不在当前视角分类」(104px) 与名称 (124px) 同行容纳，不劣化。未启用「名称 `flex:1 1 100%` 独占一行」退化方案，补充裁定的 `flex:1 1 auto;min-width:0` 实测即满足。
  - **F2/F3**：错误页 `getComputedStyle(main).display === "block"`（全局两列 grid 不再命中）；浏览器系统偏好为暗色时，错误页实测 `body` 底 `rgb(16,21,31)`、卡片 `rgb(25,31,45)`、标题 `rgb(240,244,255)`、主按钮 `rgb(147,181,255)`/文字 `rgb(16,28,55)`、code `rgb(157,174,200)`，与主应用暗色变量一致；CSSOM 确认媒体规则仅含 `body:has(> main.error-page)` 与 `.error-page` 两个作用域规则。390px 下错误页卡片 390px 宽、无横向溢出；真实窗口截图确认中文标题/`bogus` code/两按钮排版正常。
  - **F6**：security 搜 `color` → 点 hidden 结果 `#misc.color` → 提示条出现（英文文案含工具名）→ 点「View all tools」后**同步** `search.value=""`，600ms 后 `select=general`、general 分组重建（`details[data-group="crypto"]` 存在、`sec-crypto` 消失）、hidden 容器与提示条收起、侧栏总数 59。
- 验毕回收监听 PID（8850 释放），无 toolbox python 残留；8765/PID 1888（wslrelay）全程未碰。

---

## 9. 归并判断、已知取舍与遗留

### 9.1 成员归并判断（在简报授权的「组归属可微调」范围内，供编排者复核）

1. **frontend 认证组**：除 CRYPTO_SPEC E 点名的 `crypto.jwt`、`crypto.password_strength` 外，`crypto.pbkdf2`/`crypto.token`/`crypto.totp` 同归 `fe-auth`（接口与认证，5 个）；`crypto.xor` 归 `fe-encoding`（编码转义/混淆教学定位，与 `encoding.*` 同组），不进认证组。
2. **security 密码学主组与全局 12 进阶口径的调和**：E 节建议「密码学」主组放 crypto 6 + hash 全 9；但编排者补充的组级折叠统一口径要求全局 12 个进阶 ID（含 `hash.crc32`）进唯一 `sec-advanced` 折叠组。落地为：`sec-crypto` 主组 = crypto 6 + hash 8（md5/sha1/sha256/sha512/hmac/file/compare/uuid4）= **14**，`hash.crc32` 入 `sec-advanced`（仍在该视角内，可搜索、可展开、可直达，不丢失能力）。
3. **单工具主组归并**（避免只剩 1 个工具的组，符合简报「组内工具数 ≥2，单工具并入邻近主组」）：
   - frontend：`time.timestamp` → `fe-network`（网络与调试，3 个，时间戳常用于 HTTP/日志调试）；`numeric.bytes` → `fe-hash`（哈希校验与容量单位，3 个）。
   - security：`format.json` → `sec-text`（文本、正则与数据格式，6 个）；`encoding.charset` → `sec-encoding`（编码、字符集与混淆，8 个）。
4. **ops 认证与哈希归属**：按 E 节 `hash.file` 放 `ops-auth`（认证与密钥，与 HMAC/密钥/随机串同组，8 个），**不**进 `ops-integrity`（该组为 compare/sha256/sha512/md5 四个校验摘要工具）；`encoding.jwt` 主归属 `ops-encoding`（编码与字符集，7 个），不与 `crypto.jwt` 在 `ops-auth` 重复（一工具一主归属，不做跨组复制）。
5. **student 补漏**：triage §5.4 学生草案写于 53 工具时代，编码组漏列 `encoding.jwt`；本波按 59 工具全量覆盖补入 `stu-encoding`（encoding 全 11 + `misc.codepage` = 12），`stu-crypto` 按 E 节编入 crypto 6 + hash 7（md5/sha1/sha256/sha512/hmac/crc32/uuid4）= 13。

### 9.2 明确不做 / 取舍

- **不做跨组「相关工具」互链**：同一工具在一个视角只有一个主归属；triage 提到的关联跳转不在本波范围。
- **不做工具级折叠**：v1 只有组级 `collapsed`；triage 各组内「（收）」标记通过「并集进唯一 advanced 折叠组」统一落地，无法把单个工具在主组内折叠。
- **不做 sessionStorage 表单草稿恢复**：避免 secret 持久化；切语言/切视角/刷新的草稿保留不在本波范围（切换视角本身不刷新、保留当前表单与结果；整页刷新后表单重置为既有行为）。
- **`/api/catalog` 缺省 `profile` 宽容回退 general**：仅「不带参数」时默认 general；空串、重复参数、未知 ID 一律 400 `invalid_profile`（SSR 对空/重复/未知同样 400 HTML 错误页，不静默回退）。
- **general 的 `collapsed:false` 数据语义与手风琴初始收起**：见 §2.1 说明；这是「无进阶收纳组」与「旧页首屏收起」两个概念的区分，前端对 general 保留旧的默认收起交互。
- 视角切换的真实浏览器交互（窄屏抽屉、键盘可达性、暗色主题、`#id` 直达提示条视觉）由后续跨平台审核 Agent 做浏览器实测；本波以 node vm 纯函数桩 + 105 项真实 HTTP 冒烟 + 双解释器/Node 全量测试覆盖。
- 未开始 Rust / `toolbox/native`，未改 `audit/` 与 `docs/FEATURE_TRIAGE.md`，未执行 git commit（由编排者统一提交）。

### 9.3 双审核合并修复波处置（2026-12-28 晚，端口 8850）

审核报告：`audit/phase2-perspectives-functional-review.md`（0 Blocker / 1 Major M1 / 3 Minor m1–m3 / 9 Nit N1–N9）与 `audit/phase2-perspectives-crossplatform-review.md`（F1 Major + F2–F5 Minor + F6 Nit，75 个证据文件在 `audit/evidence-perspectives/`，本波未改动 audit 目录）。

- **M1/F1（同一缺陷，徽标被计数覆盖）已修复**：计数 span 独立为 `.group-count`（SSR `views._nav_details` 与前端 `buildGroupDetails` 同构），`filterTools()` 只写 `summary .group-count`；node 新增徽标生命周期回归用例，真实浏览器复测通过。
- **F2 已修复**：`.error-page{display:block}` 覆盖全局 `main` 两列 grid，未改全局规则。
- **F3 已修复**：纯 CSS `@media (prefers-color-scheme: dark)` 在 `.error-page` 作用域重声明 12 个暗色变量；另加 `body:has(> main.error-page)` 同步卡片外页面底色（变量作用域不会向上继承到 body，此规则只在错误页命中，不影响主应用主题）；无内联脚本、未改 CSP。
- **F4 已修复**：hidden 结果行可换行布局（详见 §8.5 几何数据），未改 locale 英文文案。
- **F5 经编排者裁定不改**：浏览器报告建议 TOTP `valid:false`（HTTP 200 `ok:true`）时保留密钥；这与 crypto 波已锁定的 **F11/N-6 安全保守裁定**（信封 `ok:true` 即清空当前密码框，**含业务 valid/match=false**，`tests/js/secret_clear.test.mjs` 有 node 锁定用例）直接冲突。维持现状：`clearSecretsAfterResponse` 语义、app.js 调用点、相关 node/Python 测试一律不动。未来若优化，可做「TOTP 业务失败仅清 code、保留 secret」，需用户拍板并同步改 F11/N-6 锁定用例。
- **F6 已修复**：「查看全部工具」先清空搜索词并立即 `filterTools()` 复位旧导航，再切 general；node vm 用例 + 真实浏览器点击双验证。
- **m1/m2/m3**：m1 徽标回归 node 用例（见 §8.2）；m2 SSR XSS 转义 + 重复 profile 400 用例；m3 仅改测试：`tests/test_web.py` 两处「POST 带 body 但服务端不读 body 的 403（Origin=null）/404（未知路由）」改发 `b""`（仍带 Content-Type 与 Content-Length:0、保持 POST），消除 Windows HTTP/1.0 未读 body 关连接的 WinError 10053 RST 竞态；其余 POST 用例均打 `/api/run`（服务端先读 body）或为故意的 413 排空/非法 JSON 用例，未改动。`python`（3.13.16）连跑 5 次、`py -3`（3.13.0）连跑 2 次全部 `Ran 460 tests … OK`，输出无 10053/ConnectionAborted/ConnectionReset。
- **N1–N9**：N1 折叠组 id/末位/其余展开有效断言；N2 JSON `order=0` 拒绝（1–9999，general 固定 0 代码生成）+ 单测 + 本文件 §4 schema 更新；N3 顶层 profile 忽略取值补 `True`；N4 lang 回退补中英视角名/组名内容断言；N5 三折叠组精确成员集合硬编码（21/12/19）；N6 catalog↔`/api/tools` 相等矩阵化 5 视角 × zh-CN/en；N7 侧栏 59 总数口径说明（见 §6）；N8 `summary span` 选择器收敛为 `summary .group-count`；N9（错误页 `color-scheme`）随 F3 一并落地。

### 9.4 跨平台复审三轮与复审 N1/N4 闭环（2026-12-28 凌晨，端口 8851–8853）

合并修复波后浏览器审核员完成三轮定向复审（报告 `audit/phase2-perspectives-crossplatform-rereview.md`，证据 `audit/evidence-perspectives-rereview/` 87 个文件 = 40 PNG + 47 JSON；首轮报告与 75 个证据见 `audit/evidence-perspectives/`）。首轮 F1/F2/F3/F4/F6 全部 PASS、F5 维持 §9.3 安全裁定；新发现复审 N1（英文 security/student 徽标组摘要侧栏横向溢出）、N2（错误页两按钮同排，views.py 原有 inline-flex 设计，接受）、N3（合成三连 change 的重入守卫边界；真实 UI 在途下拉禁用不可达，接受为未来程序化调用方加固项）。

N1 初修（仅 CSS 把 h2 压窄并允许任意断词）虽消除溢出，却引入 **N4**：英文长标题被压到 66px、折 5–6 行并硬断 `Cryptography:` 单词，摘要高 118/138px，徽标/计数/箭头垂直居中错位。最终改为摘要**两段式结构**：`.summary-title`（图标+h2）与 `.summary-meta`（徽标+计数+箭头），徽标组 `.has-badge` 在窄侧栏把元数据整行换到第二行右对齐；普通组（含 general）保持单行。8853 真实 Chromium 终审 PASS：英文 sec-crypto/stu-crypto 摘要 229×83、标题 175×39 两行且逐词检测无硬断词、nav 237/237；中文（64/83px）、英文 general 普通组（与基线逐组同高）、390px 抽屉（312/312）、jwt 过滤计数、F4 hidden 行、F2/F3 错误页、下拉客户端重建 DOM、chevron 旋转全部无回归。最终审核计数：**0 Blocker / 0 Major / 0 Minor / 2 Nit**（N2、N3 为已记录的已知取舍）。
