# Phase2 事项 4：crypto 密码学组（C1+C2，HEAD `7e08e0f`）功能与契约复审报告

> 复审员：功能审核员（SubAgent）。复审时间：2026-12-28 01:00–01:48（UTC+8）。
> 复审对象：`0f28e25..7e08e0f` 两提交（`7233436` 第一波 secret+pbkdf2/strength/token；`7e08e0f` 第二波 totp/jwt/xor），工作区复审开始时干净。
> 复审方式：**只读源码/测试/文档** + 新鲜全量门禁复跑 + 两套独立临时探针（注册表直调 187 项 + 补充契约 32 项，全部 PASS）+ node 变异测试 + 127.0.0.1:**8843** 真实 HTTP 冒烟（已回收）。不依赖实现方说明，KAT 全部用标准库独立预言机复算。
> 唯一项目内写入：本报告。未修改任何源码/测试/其他文档；未执行任何 git 写操作（仅 `git log/status` 只读）；未修改或评审 `docs/FEATURE_TRIAGE.md` 与并行安全审查员产物（`audit/phase2-crypto-security.md` 未读取）。

---

## 一、复审结论

# ✅ PASS-WITH-NITS（功能与契约复审通过，可进入交付；1 个 Minor 为文档/契约表述矛盾，建议顺手修正，不阻塞功能放行）

| 级别 | 数量 | 概要 |
| --- | --- | --- |
| **Blocker** | **0** | 无崩溃、无 500 逃逸、无密钥回显、无信封/状态码/双语契约破坏 |
| **Major** | **0** | 6 工具参数、默认值、范围、错误码、业务 200 语义、secret 端到端、资源上限均与规格一致 |
| **Minor** | **1** | **M-1**：`docs/CRYPTO.md:25` 与 `ARCH.md:130` 称“纯空白必填 secret 由绑定层返回 required”，但 `core/protocol.py:69-70` 与锁定测试 `tests/test_protocol.py:99-108` 均为“仅 None/空串 required，空白保留”，规格 A.1 原文也只要求“保留空格”。文档（含最高优先级 ARCH）与代码/测试相反，且各工具对空白 secret 口径不统一 |
| **Nit** | **9** | 2 条文档失实/转录（N-1、N-8）、2 条输入处理健壮性（N-3、N-4）、1 条回显一致性（N-2）、1 条错误文案（N-5）、1 条前端体验边界（N-6）、1 组测试覆盖缺口（N-7）、2 条信息性建议（N-9，含 otpauth 冒号、`allow_nan` 纵深防御） |

**关键正面结论**：

1. **门禁新鲜复跑全绿**：`py -3`（3.13.0）与 PATH `python`（3.13.16）双解释器均 **Ran 408 tests OK**；`node --test tests/js` **20/20 pass**；crypto 六模块 + protocol 定向 **128 tests OK**；中英词典 **292/292 叶子键、键集合与占位符完全一致**。
2. **独立 KAT 全部复算一致**：RFC 6070（4 组 + NUL 额外向量）、PBKDF2-SHA256 公开向量、RFC 6238 六组 8 位 + 6 位截断、RFC 4226 HOTP 前十、jwt.io HS256 样例与 HS256/384/512 自签、XOR `03`/`202022`，期望值均为硬编码常量，**未发现“用被测函数自身生成期望值”的循环预言机**。
3. **业务失败 200 语义正确**：PBKDF2 错密码 `match=false`、TOTP 错码 `valid=false`、JWT 坏签名/过期/未生效/非法声明均为 HTTP 200 + 信封 `ok:true`；只有结构/算法/参数非法才 400 错误信封；`alg=none`（含大小写变体）与 RS*/ES*/PS* 均 400 `unsupported_algorithm`，无任何 500。
4. **secret 端到端有效且零回显**：6 个 secret 控件（含 `hash.hmac.key` 迁移）渲染 `type=password autocomplete="off"` + 无 name 显隐按钮；仅信封 `ok:true` 后清空、400/网络异常保留、切工具 `form.reset()`+清空、语言切换为整页导航重建；11 类响应（含错误 details、HTTP 原始字节）独立探针均无密钥原文；node 变异测试证明清空/保留/守卫断言真实有效（非恒真）。
5. **追认偏差（TOTP `digits` 不用 enum）复核为合理**，未破坏 enum 契约、双语与测试，**不强制返工**（详见第四节）。

---

## 二、规格逐项符合性表

### 2.1 横切契约（信封 / 状态码 / 注册顺序 / 元数据 / i18n / 资源上限）

| 检查项 | 规格/契约要求 | 独立验证证据 | 结论 |
| --- | --- | --- | --- |
| 成功信封 | 注册表 `{ok:true,data}`；HTTP `{ok:true,result}` | 探针与 `tests/test_http_crypto.py:93-95` 精确断言顶层键；`web/server.py:178-179` | ✅ |
| 失败信封 | `{ok:false,error:{code,message}}`，HTTP 状态码映射仅 `unknown_tool=404`、`internal_error/invalid_result=500`、其余 400 | `web/server.py:180-181`；HTTP 冒烟：400 双语错误、404 unknown_tool、413 超限、畸形 JSON 400 | ✅ |
| 业务 false 状态码 | pbkdf2 错密码 / totp 错码 / jwt 坏签名·过期等为 **200 + `ok:true`** | 探针 6 组 + HTTP 冒烟全部 200；`test_http_crypto.py:107-113,311-317,379-386` | ✅ |
| `/api/tools` 裸数组 | 契约未变，无 `{tools:[...]}` 包装 | HTTP 冒烟 `isinstance(list)` 且长度 59；`server.py:200-201` 直接 `_json(200, tool_metadata(...))`；`test_http_crypto.py:56-66` | ✅ |
| 工具/组数量与顺序 | 53→**59**；9→**10** 组；crypto 位于 hash 之后、numeric 之前 | 注册表实测 59；组序 `encoding,hash,crypto,numeric,text,format,time,network,interpreter,misc`；crypto 六工具 ID 序 `pbkdf2,password_strength,token,totp,jwt,xor`，与 `tools/__init__.py:57-62` 一致；`test_crypto.py::test_six_tools_registered_after_hash_group` | ✅ |
| 元数据默认值 | `token.length` 元数据 `default=null`（按 kind 解析 32/6）；`digits` 默认 6；jwt `verify_exp=true`、`leeway=30`；pbkdf2 默认 sha256/200000/32 | 探针逐项读取 `ParamSpec`；运行时 hex=64 字符、urlsafe=43、base64=44、pin=6 位 | ✅ |
| i18n parity | 新错误码/choice/双语文案 zh/en 齐全，占位符一致 | 独立加载两份 JSON：**292/292 叶子键、键集合差集为空、`{placeholder}` 集合完全一致**；23 个新错误码 + `invalid_xor_utf8` 专用模板在 zh-CN/en 均渲染成功；`tests/test_i18n.py` 全绿 | ✅ |
| 双语 data 对象 | 说明性文本统一 `{code,message_zh,message_en,...}` | 探针遍历 pbkdf2 warnings、strength rules/suggestions/guess_time 两档/assumptions、totp replay_protection、jwt unsigned、xor warning，zh/en 均非空且 code 稳定 | ✅ |
| secret 类型协议 | 字符串语义、保留空格、拒非字符串、不可声明 choices、元数据带出 `type=secret` | `core/protocol.py:69-71`（必填）、`_convert` 走 string 语义；`test_protocol.py:93-113`；注册校验拒绝 secret+choices（`test_protocol.py:125-136`）；`GET /api/tools` 实测含 `"type":"secret"` | ✅（空白口径见 **M-1**） |
| 资源上限 | PBKDF2 迭代 1k–10M、dklen 16–128；TOTP 数值边界与 uint64；XOR text 1,048,576 字符/key 4096 字符；JWT token 1 MiB；HTTP body 1 MiB + 413 有界排空 | 边界探针：stored 迭代 10,000,001 与 5000 位数字串均结构化错误（无 500）；xor text 恰 1,048,576 接受、+1 拒绝，key 4096 字符（含 4096 emoji 按字符计）接受、4097 拒绝；8843 发送超 1 MiB body 得 413；`ARCH.md:326` 分层说明与 `server.py:112-159` 一致 | ✅ |
| 安全头/CSP | 既有头与逐字 CSP 不被新控件破坏 | 8843 响应头实测 CSP 逐字 `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`，安全头齐全；`test_http_crypto.py:196-200` | ✅ |
| 离线/无第三方依赖 | 仅标准库 | `ARCH.md:203` 所列 import 全部为 stdlib；源码无 requests/urllib 请求外发（`urllib.parse` 仅编码 otpauth）；全量测试离线通过 | ✅ |

### 2.2 A 节：`secret` 参数类型端到端

| 要求 | 验证结果 |
| --- | --- |
| 协议层新增类型、校验与 string/text 一致、保留空格、不可枚举 | ✅ `core/model.py` ParamType、`protocol.py` 转换/注册校验；`test_protocol.py` 9 方法锁定（含空格保留、`12345` 拒绝为 `invalid_text`、secret+choices 注册报错） |
| 前端 `input[type=password] autocomplete="off"` + 原生显隐 | ✅ `web/views.py:38-51`（按钮 `type=button`、无 name、`aria-pressed`、双语 `data-show/hide-label`）；8843 首页 zh/en 各 6 个密码框、按钮 aria 文案正确、密码框无 `value=` |
| 仅成功后清空、失败保留；不进 storage/URL/日志 | ✅ `app.js:161-167`（纯函数）、`262-269`（构造 args 只捕获不清空）、`287`（`ok:true` 后清空）、`289-292`（catch 保留）；`secret_clear.test.mjs` 5 例 + 源码守卫；grep 无 secret 写 localStorage/sessionStorage/URL |
| 切工具/语言切换 | ✅ 切工具 `selectTool()` 先 `form.reset()` 再 `clearSecretInputs(form)`（`app.js:228-229`）；语言切换是服务端整页链接/`location.replace`（`app.js:45-49`），页面重建后输入框为空，无跨语言残留 |
| `hash.hmac.key` 迁移为 secret | ✅ 注册表与 HTML 均为 password 控件；`test_http_crypto.py:82-84` |
| 清空时机的业务 false 边界 | ⚠️ 见 **N-6**（200 `ok:true` 但 `valid/match=false` 时也会清空，属体验可议，不违反文档化的信封规则） |

### 2.3 B 节：六工具逐项

#### ① `crypto.pbkdf2`（`toolbox/tools/crypto/pbkdf2.py`）

| 规格点 | 实测 | 结论 |
| --- | --- | --- |
| mode hash 默认 / verify；password secret 必填；algorithm sha256 默认/sha512/sha1 | 元数据默认值实测一致；`test_crypto.py` 覆盖三算法 | ✅ |
| iterations 默认 200000、1000–10,000,000；<100000 给 `weak_iterations` 警告不报错 | 4096 向量响应含 1 条双语 warning（HTTP 测试断言 `len==1`）；越界 400 `invalid_iterations` | ✅ |
| salt 可选 hex，缺省随机 16 字节；dklen 默认 32、16–128 | 两次 hash 自描述串 salt 不同；奇数长度/非 hex 报 `invalid_salt` | ✅ |
| 自描述串 `pbkdf2_<alg>$<iter>$<salt_hex>$<dk_hex>` + 各字段 | 实测格式与字段齐全（`stored` 可直接回灌 verify） | ✅ |
| verify 常量时间比较、`ok:true,data.match`、错密码 200、不回显口令 | `hmac.compare_digest`（`pbkdf2.py:188`）；探针正确/错误密码均 200，错误为 `match=false`；11 类响应零回显 | ✅ |
| verify 以 stored 为权威、防资源放大 | **代码+探针双证**：`_run` verify 分支仅传 `password/stored`（`pbkdf2.py:203-206`），调用方附带的 `iterations=1000/salt=ff*16/dklen=16` 被完全忽略，仍按 stored 的 100000/原 salt/32 字节校验通过；stored 内迭代/dklen 越界同样 400（`pbkdf2.py:180-184`） | ✅ |
| 错误码 `invalid_pbkdf2_format/invalid_salt/invalid_iterations` | 全部实测；5000 位迭代数字串经 `\d{1,8}` 正则与 `ValueError` 捕获收敛为 400，无 500（`pbkdf2.py:169-182`） | ✅ |

#### ② `crypto.password_strength`（`password_strength.py` + `_common_passwords.py`）

- 输出 `length`、四类字符池（lower 26/upper 26/digit 10/symbol 32=`string.punctuation`，另含 `other` 类覆盖非 ASCII）与理论熵、score 0–4、`common`、`rules[]`、`suggestions[]`、`guess_time` 两档（1e10 快哈希 / 1e5 PBKDF2）+ `estimate_assumptions`，全部双语 code 对象。
- 实测：`123456` → `common=true,score=0`；`p@ssw0rd` 命中常见词 0 分；强口令 score≥3；`abc` 熵=3×log2(26)；120,000 字符超长输入正常返回且估算字段为有限数（先算 log2 防溢出，超 float 给 `null`+log2）；中日韩字符（11 字符混合）正常分类（`other.present=true`、大写类命中）。
- 规则 detail 只给长度/位置/类型，不回显密码子串（`test_crypto.py::test_repeated_run_rule_detail_has_no_char` 等锁定）；词表 165 条，落在规格“约 100–200 条”区间，纯离线文件。
- 结论：✅（空密码由绑定层 `required` 拦截；纯空白见 M-1）。

#### ③ `crypto.token`（`token_tool.py`）

- 五 kind 齐全；字节类 length 默认 32、范围 8–128；pin 默认 6、范围 4–12、`secrets.randbelow(10**n)` + `zfill` 保前导零（有确定性前导零测试）；api_key 默认前缀 `sk-`，字节类统一拼接前缀（含 hex/urlsafe/base64，属合理泛化）；`secrets` CSPRNG；1000 个 hex 唯一；非法 length/prefix/kind 结构化错误，前缀非法值不回显。
- 实测默认长度：hex 64 字符、urlsafe 43、base64 44、pin 6 位。
- 小瑕疵：pin 分支忽略 prefix 但响应仍回显，见 **N-2**。

#### ④ `crypto.totp`（`totp_tool.py`）

- 四模式、RFC 6238/4226 实现（`struct.pack(">Q")` 大端、动态截断、`compare_digest`、±window 遍历、负步/超 uint64 步跳过防 `struct.error` 逃逸，`totp_tool.py:285-294`）；`period` 10–120、`window` 0–5、`counter` uint64、`timestamp` 0–int64、`digits` {6,8} 入口统一校验（`311-334`，任何模式都先校验全部数值参数，避免未用分支漏检）。
- Base32 严格解码：大写化、容忍首尾空白与省略填充、字符集/填充位置/模 8 余数/非规范填充位校验，失败 details 仅给长度；探针用 1 字节密钥翻转未使用位构造非规范串，确认 400 `invalid_base32_secret`；小写+空白+无填充正常接受。
- generate 返回 `secret/code/remaining_seconds/next_step_at/otpauth_uri/replay_protection`；verify 返回 `valid/matched_step/remaining_seconds`，错码 200 `valid:false,matched_step:null`，响应不回 secret；`replay_protection` 双语对象明示 `stateless:true,replay_protection:false`，文档 §6.6 说明无状态防重放局限。
- `otpauth://` query 参数全部 `quote(safe='')`；label 编码小瑕疵见 **N-9**。
- `code` 正则与 digits 不联动见 **N-4**；`digits` 偏差见第四节。

#### ⑤ `crypto.jwt`（`jwt_tool.py`）

- 三模式 decode/sign/verify；仅 HS256/384/512；sign 紧凑序列化（`separators=(',',':')`、`ensure_ascii=False`、保留解析键序），payload 必须 JSON 对象（数组/标量/null/坏 JSON 均 400 `invalid_jwt_json`）。
- verify 严格顺序与规格一致：①结构/段/base64url/JSON 对象 → ②`header.alg` 白名单（`none/None/NONE` 与 RS*/ES*/PS* 均 400 `unsupported_algorithm`，details.alg 仅非秘密声明值、缺失给 `<missing>`，空签名不接受）→ ③**原始前两段字节** `compare_digest`，不匹配 200 `bad_signature`（`jwt_tool.py:251-261`）→ ④声明类型与时间窗（`263-284`）。
- 声明边界独立探针：`exp=1.5`（float 有限）→ expired；`exp=true`（bool 冒充数字）→ `invalid_claim`；`exp=10**400`/`nbf=10**400` 超大 int → 分别按 expired 判定路径/`not_before` 正常处理，**无 OverflowError/500**；`iat=10**400` 比较抛 OverflowError 被捕获收敛为 `invalid_claim`；未来 float nbf → `not_before`；未来 iat 超 leeway → `invalid_claim`（`CRYPTO.md:401` 明确，且 `test_crypto_jwt.py::test_future_iat_beyond_leeway_invalid` 锁定，属设计内映射，非缺陷）。
- leeway 0–3600 默认 30，入口统一校验（sign/decode 同样校验）；`verify_exp=false` 仅跳过 exp，nbf/iat 仍校验（`CRYPTO.md:409`）。
- secret 零回显：错误码 details、bad_signature 结果、HTTP 原始字节均不含密钥（探针用标记串 `topsecret-marker-xyz` 对 5 种 alg 逐一断言）。
- 输入健壮性小瑕疵见 **N-3**、错误文案见 **N-5**、纵深防御见 **N-9**。

#### ⑥ `crypto.xor`（`xor_tool.py`）

- 两模式、UTF-8 字节循环、key ≤4096 字符（按字符数，emoji 多字节不影响上限，探针 4096 emoji 通过）、text ≤1,048,576 字符（`misc_input_too_large`，field 传上限字符串）。
- hex 严格正则+偶数长度+`fromhex`；base64 字符集+补填充+`validate=True`，复用 `invalid_hex/invalid_base64`；decode 后严格 UTF-8，失败 code=`invalid_utf8` 但 `message_key=invalid_xor_utf8`，details 给 `candidate_bytes/preview_bytes/candidate_hex`（前 256 字节，仅派生自用户密文，不含 key）；8843 实测 `fffe`+key A → 400 且英文消息含 `bebf`。
- 成功响应始终带双语 `insecure_xor` 警告（`secure:false,authentication:false`）。
- `key` 实际为 spec 层必填（`xor_tool.py:40-44`，渲染带 `required`），文档失实见 **N-1**。

### 2.4 C 节：测试与 KAT

- 测试方法数与 `docs/CRYPTO.md:477-484` 表**逐一相符**：`test_crypto.py` 43、`test_crypto_totp.py` 24、`test_crypto_jwt.py` 26、`test_crypto_xor.py` 15、`test_http_crypto.py` 11（6+5 两波）、`test_protocol.py` 9、`test_web.py` 21；node 20（jsonloss 13 + app_filter 2 + secret_clear 5）。
- KAT 全部硬编码且与独立预言机一致（明细见第五节）；未发现以被测函数输出为期望值的用例（c=1/c=2 的 PBKDF2 因工具强制 ≥1000 迭代而在模块级 `derive_key()` 验证，但期望值仍是 RFC 硬编码常量，非函数自生成）。
- HTTP 测试断言真实有效：精确状态码/`Content-Language`/信封键集合/`assertNotIn(SECRET, raw)` 原始字节/首页 `type="password"` 计数 6/逐字 CSP，无“只断言不抛异常”的空转用例。
- node 变异测试（TEMP 镜像，变异后即删）：①把 `clearSecretsAfterResponse` 的 `data.ok===true` 守卫强制为真 → `ok:false 保留`用例变红；②删除成功分支 `clearSecretsAfterResponse(data, active)` 调用 → 源码守卫用例变红；③删除函数内 `clearSecretInputs(root)` → 成功清空行为用例变红。证明三类断言均有杀伤力，非恒真。

### 2.5 E 节：文档与 ARCH

- `docs/CRYPTO.md` 11 节齐全（参数/输出/示例/KAT/安全边界/偏差说明/路线）；`ARCH.md:201-220` crypto 章节六行工具表、`:130` secret 类型行、`:316` 前端行为、`:326` 413 分层（与 Phase1 F-N1 结论一致且准确）、`:355` 408/292/20 统计；`README.md` 当前态为 59 工具/10 组；`HANDOFF.md` 顶部两节为最新统计（59/408/292/20），其历史小节中的 53/256 等旧数字位于带日期的阶段记录中，属正常时间线，不计缺陷。
- 文档问题：**M-1**、**N-1**、**N-8**。

---

## 三、新发现问题清单（分级）

### Minor

#### M-1　纯空白必填 secret 的“required”口径：文档/ARCH 与代码+锁定测试+规格相反

- **位置**：
  - 文档：`docs/CRYPTO.md:25`（“必填参数为空串或**纯空白**时由绑定层返回 `required`”）；`ARCH.md:130`（secret 类型表行同义表述“必填空串/纯空白按 `required` 处理”）。
  - 代码：`toolbox/core/protocol.py:69-70` 仅 `if param.required and (value is None or value == "")`。
  - 锁定测试：`tests/test_protocol.py:99-108` 明确断言 `"   "` 被接受且原样保留（注释“纯空格是非空字符串：与 string 一致保留，不做 strip”）。
  - 规格：`CRYPTO_SPEC.md` A.1 原文为“字符串语义，校验与 string/text 一致，**保留空格**”，未要求纯空白判空。
- **复现（探针实测，注册表直调）**：`crypto.pbkdf2.password="   "`、`crypto.password_strength.password="   "`、`crypto.xor.key="   "`、`crypto.jwt` sign `secret="   "`、`hash.hmac.key="   "` 均 `ok:true`（jwt/xor 会把三个空格当作真实密钥）；`crypto.totp` generate 传空白 secret 也 `ok:true`（自动生成新密钥），仅 `totp_verify` 经 `totp_tool.py:278` 的 `_resolve_secret(required=True)` 内 strip 检查返回 400 `required`——**六个工具口径不统一**。
- **影响**：ARCH 是仓库最高优先级契约，集成方按文档会预期 400 却得到 200 与派生结果；空白密钥在 jwt/xor/pbkdf2 中会被静默使用（无崩溃、无泄漏，强度工具对纯空白给 0 分，风险有限）。
- **建议（二选一，推荐 A）**：
  - **A（改动最小，与锁定测试一致）**：修订 `CRYPTO.md:25`、`ARCH.md:130` 为“仅 `None` 或空串 `""` 触发 `required`；首尾空白按 string 语义保留、不做 strip；TOTP verify 的 secret 另在工具内做空白校验，generate 留空/空白自动生成”，并在 CRYPTO.md TOTP 节注明该例外。
  - **B（若编排者坚持规格字面“纯空白即缺失”）**：在绑定层对 required 参数（建议先仅 secret，避免影响全部 string/text）增加 `value.strip()==""` 判断，同步修改 `tests/test_protocol.py:99-108`、补充全部工具回归与双语文案；注意这与“保留首尾空格”可并存（`" a "` 保留、`"   "` 拒绝），但属行为变更，需评估 CLI/HTTP 既有调用。

### Nit

#### N-1　`docs/CRYPTO.md:48` 称 `crypto.xor.key` spec 层 `required=False`，与实际不符

- **位置**：`docs/CRYPTO.md:48`：“`crypto.totp.secret`/`crypto.jwt.secret`/`crypto.xor.key` 因模式条件必填，spec 层 `required=False`……HTML 不带 `required` 属性。”
- **实测**：`xor_tool.py:40-44` 的 `_PARAM_KEY` 未设 `required=False`（默认 True），注册表元数据 `required=true`，渲染 HTML 为 `<input type="password" name="key" required ...>`（8843 首页实测）；xor 两模式都需要 key，工具内 `_validate_key`（`xor_tool.py:71-73`）的 required 分支实际不可达。同句中 totp/jwt 两个 secret 为 `required=False` 是正确的。
- **建议**：将 xor.key 从该句移除，改为“totp/jwt secret 为条件必填、spec 层 `required=False`；xor.key 两模式均必填，spec 层 `required=true`”。

#### N-2　`crypto.token` 的 `pin` 模式忽略 prefix，但响应仍回显 prefix

- **位置**：`toolbox/tools/crypto/token_tool.py:67`（所有 kind 先 `_validate_prefix`）、`:69-76`（pin 分支不拼接 prefix）、`:102`（返回体固定 `"prefix": prefix`）。
- **复现**：`crypto.token {kind:"pin", length:6, prefix:"X"}` → `ok:true`，`data.token="302869"`（无前缀）而 `data.prefix="X"`；非法 prefix 在 pin 下仍会先 400 `invalid_prefix`（校验了一个不会被使用的值）。
- **影响**：仅响应语义误导，无安全影响；字节类（含 api_key）拼接 prefix 的行为合理且被测试锁定。
- **建议**：pin 分支将返回 `prefix` 置为 `null`（或跳过 prefix 校验并在文档注明 prefix 仅作用于字节类/api_key）；补一条 pin+prefix 测试。

#### N-3　JWT 粘贴带首尾空白/换行的 token 得到 400 `invalid_jwt_segment`，建议先 strip

- **位置**：`toolbox/tools/crypto/jwt_tool.py:126` 仅用 `token.strip()` 判空，`:130` 却对未 strip 的原文 `token.split(".")`。
- **复现（探针）**：`" eyJ... . ... . ... "`（首尾空格）或尾部 `\n` 的合法 token → 400 `invalid_jwt_segment`（段正则失败），而非正常验签结果。
- **建议**：`token = token.strip()` 后再做长度检查与 split（长度上限口径建议按 strip 后长度并在文档注明）；补首尾空白用例。属粘贴体验问题，不影响安全（不会误验签）。

#### N-4　TOTP `code` 长度正则不随 `digits` 联动，7 位码在 digits=6 时返回业务 `valid:false`

- **位置**：`toolbox/tools/crypto/totp_tool.py:280` 正则 `^\d{6,8}$`（`code.strip()` 后），与 `digits`（仅 6/8）独立校验。
- **复现（探针）**：`digits=6, code="1234567"`（7 位）与 `digits=8, code="123456"`（6 位）均语法合法，返回 200 `valid:false` 而非 400 `invalid_totp_code`。
- **说明**：`ARCH.md:210` 与 `docs/CRYPTO.md:269` 已明确写“正则 `^\d{6,8}$`”，属有意宽松，不算契约违背；但用户选错位数时得不到“位数不符”的明确反馈。
- **建议**：verify 时按 `digits` 校验长度（不符报 `invalid_totp_code` 或新增 `invalid_code_length`），或在文档显式说明“长度不符一律按不匹配处理”。

#### N-5　`invalid_jwt_segment` 错误文案只提 header/payload，签名段非法时指向错误

- **位置**：文案 `toolbox/locales/zh-CN.json:240` / `en.json:240`（“JWT 的 header 或 payload 不是有效的 Base64URL 编码。”）；复用点 `jwt_tool.py:252-255`（签名段 base64url 解码失败也抛同一 code），而 `docs/CRYPTO.md:399` 已记载签名段非法走该码。
- **复现**：构造三段、前两段合法、签名段末字符填充位非规范（如末两字符替换为 `aa`）的 token → 400 `invalid_jwt_segment`，消息却称 header/payload 有问题。
- **建议**：文案改为“JWT 段（header/payload/signature）不是有效的 Base64URL 编码”，或为签名段单列错误码/在 details 带 `segment:"signature"`。

#### N-6　前端在“业务失败但信封 ok:true”时也清空 secret，错密码/错码重试需重新输入

- **位置**：`toolbox/web/static/app.js:161-167`（仅判 `data.ok === true`）、`:287`（成功响应统一调用）；HTTP 信封层 `server.py:178-179` 把业务 `{valid:false}/{match:false}` 包成 200 `{ok:true,result:...}`。
- **复现（代码路径+探针锁定信封形状）**：PBKDF2 verify 错密码、TOTP verify 错码、JWT 坏签名均为 200 `ok:true`，故 `clearSecretsAfterResponse` 会清空当前面板全部密码框；而 400 错误信封（`ok:false`）与网络异常 catch 分支正确保留。
- **定性**：**不违反** `CRYPTO.md:44` 与 `ARCH.md:316` 的字面规则（“仅响应 `ok:true` 后清空”，文档把“失败”定义为 `ok:false` 信封）；但与规格 A.2“失败保留以便修正”的直觉存在偏差——TOTP 错码后 secret 与 code 同时被清，重试成本高。node 测试未覆盖该业务 false 分支（现有用例 1 用空 `result:{}`）。
- **建议（可选，不阻塞）**：若产品上希望重试友好，可在清空函数中对 `data.result?.valid === false || data.result?.match === false` 跳过 secret 清空（注意 jwt `bad_signature` 同样适用），并补 node 用例锁定；若维持现状，建议在 `docs/CRYPTO.md` 清空时机小节明确“业务校验不通过（200 valid/match=false）也会清空”。

#### N-7　测试覆盖小缺口（复审探针已独立补测通过，风险低）

1. PBKDF2 verify “stored 为权威、忽略调用方 iterations/salt/dklen”无专门测试（探针实测正确，`pbkdf2.py:203-206`）；
2. XOR text 恰为 1,048,576 字符的接受边界未测（现仅 +1 拒绝，探针补测通过）；
3. `crypto.token` pin + 自定义 prefix 的行为未测（对应 N-2）；
4. JWT 首尾空白/换行 token 未测（对应 N-3）；
5. 前端“200 业务 false 仍清空”的实际行为无 node 用例锁定（对应 N-6）；
6. TOTP 7 位 code 在 digits=6 下的行为未测（对应 N-4）。
- **建议**：随 N-2/N-3/N-6 返工一并补齐，均为小用例。

#### N-8　`docs/CRYPTO.md:119` NUL 向量输入串转录错误，且 RFC 6070 出处表述含混

- **位置**：`docs/CRYPTO.md:113-119` 与 `ARCH.md:218`；测试实际向量 `tests/test_crypto.py:31-33`。
- **复算（标准库 hashlib 独立预言机）**：
  - 文档所写 `P="password\0PASSWORD" S="salt\0SALT" c=4096 dkLen=16` 实算为 `0c0200d7c642ad8c0493bc2d4efcf71f`，**不是**文档写的 `56fa6aa75548099dcc37d7f03425e0c3`；
  - 测试使用的 `P="pass\0word" S="sa\0lt" c=4096 dkLen=16` 实算恰为 `56fa6aa75548099dcc37d7f03425e0c3`（探针与硬编码期望一致，实现正确）。
- **出处问题**：RFC 6070 正文只有 4 组向量且不含该 NUL 向量；`docs/CRYPTO.md:113`“硬编码全部 4 组，含 NUL 字节向量”、`ARCH.md:218`“RFC 6070 全部 4 组 SHA1 向量（含 NUL 字节向量）”、测试注释“RFC 6070 第 6 组”均把额外向量与 RFC 组混称。
- **建议**：把文档输入串改为 `pass\0word`/`sa\0lt`，并将该向量标注为“额外 NUL 字节覆盖向量（非 RFC 6070 原文组）”；ARCH 同步措辞。

#### N-9　信息性建议（2 条，不要求返工）

1. **otpauth label 冒号编码**：`totp_tool.py:194,208` 以 `label = issuer:account` 拼接后 `quote(label, safe=":")`，当 issuer/account 本身含 `:` 时 label 会出现多余冒号（query 参数值已正确编码，`parse_qs` 与主流验证器可正常解析，仅 label 展示可能歧义）。建议 label 段对 issuer/account 分别 percent-encode 后再以字面 `:` 连接，或 `safe=""`。
2. **JWT sign 纵深防御**：`jwt_tool.py:199` 的 `json.dumps(claims, ...)` 未显式 `allow_nan=False`；当前不可达——payload 经 `jwt_tool.py:185-187` 的 `parse_constant=_reject_constant`、`parse_float=_finite_float` 已拒绝 NaN/Infinity/非有限浮点。建议显式加 `allow_nan=False`，防止未来解析路径变更引入非有限数。

---

## 四、追认偏差复核：TOTP `digits` 用 int + 集合校验而非 enum（编排者已追认）

- **规格字面**：`CRYPTO_SPEC.md` B.4“`digits` 枚举 6(默认)/8”。
- **实现**：`totp_tool.py:68-72` 为 int 参数（默认 6，无 choices），入口 `_validate_digits` 仅允许 `{6,8}`，否则 400 `invalid_digits`（field=`digits`，zh/en 文案齐全）；前端经通用 int 分支渲染 `<input type="number" name="digits" value="6">`（`views.py:55`，8843 实测）。
- **冲突真实性核实**：全局 `choice.*` 标签共享，`toolbox/locales/zh-CN.json:133` 与 `en.json:133` 确为 `"choice.8": "八进制" / "Octal"`（numeric 进制工具占用），而 `views.py:35` enum 选项标签直接取 `choice_labels[choice]`（即 `choice.<value>`）。若把 digits 做成字符串 enum `"6"/"8"`，下拉框必然把“8”显示为“八进制/Octal”，双语体验破坏属实；`choice.6` 目前无键（若用 6 还会遇到缺标签回退）。
- **契约影响评估**：① 未改变算法与输出（digits 仅影响截断位数与 `data.digits` 回显）；② 未破坏 enum 元数据契约——该参数 `type=int, choices=[]`，不存在“声明 enum 却无选项”的不一致；③ 错误码为新增 `invalid_digits`，不在既有错误码体系冲突；④ i18n parity（292/292）与 `test_http_crypto.py:272` 的 `type=="int"` 锁定一致；⑤ `docs/CRYPTO.md:367-369` 与 `ARCH.md:220` 已完整记录偏差原因与未来方案。
- **裁定**：**追认合理，PASS，不强制返工**。更优解（供后续）：为 ParamSpec 增加工具级/参数级 choice 标签覆盖（如 `choice_label_keys={"6":"totp.digits.6","8":"totp.digits.8"}`），在保留全局 `choice.*` 共享的同时让 digits 回归真正 enum；在此之前 int+集合校验是符合仓库既有受限数值参数惯例（port/timeout/iterations/PIN 长度）的最小正确方案。另建议前端 number 控件可加 `min=6 max=8`（HTML 原生不支持集合，仅作软提示），非必须。

---

## 五、独立测试与 KAT 复核记录

### 5.1 门禁原始统计（本人 2026-12-28 凌晨新鲜复跑，项目根，未改任何文件）

| 命令 | 解释器/环境 | 原始结果 |
| --- | --- | --- |
| `py -3 -B -m unittest discover -s tests -t . -q` | Python 3.13.0（`C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe`） | **Ran 408 tests in 7.853s — OK** |
| `python -B -m unittest discover -s tests -t . -q` | PATH `python` 3.13.16（Doubao 沙箱） | **Ran 408 tests in 8.056s — OK** |
| `node --test tests/js` | node v22.23.2 | **tests 20 / pass 20 / fail 0**（jsonloss 13、app_filter 2、secret_clear 5） |
| `py -3 -B -m unittest tests.test_crypto tests.test_crypto_totp tests.test_crypto_jwt tests.test_crypto_xor tests.test_http_crypto tests.test_protocol` | 定向 | **Ran 128 tests in 0.807s — OK**（43+24+26+15+11+9） |
| 词典 parity（独立脚本加载两份 JSON） | — | zh-CN/en 各 **292** 叶子键；键集合差集为空；占位符集合 0 mismatch |

### 5.2 独立 KAT 预言机（标准库 hashlib/hmac/struct/base64，探针硬编码期望值）

| 套件 | 结果 |
| --- | --- |
| RFC 6070 SHA1 四组（c=1 `0c60c80f…e037a6`；c=2 `ea6c014d…de8957`；c=4096 `4b007901…a429c1`；长口令长盐 25B `3d2eec4f…f2f07038`） | 独立预言机与注册表（c=4096 端到端）全部一致 ✅ |
| NUL 额外向量 `pass\0word`/`sa\0lt` c=4096 dk16 → `56fa6aa7…25e0c3` | 预言机、注册表、`test_crypto.py:31-33` 三方一致 ✅（文档输入串错误见 N-8） |
| PBKDF2-HMAC-SHA256 公开向量（password/salt c=1 dk32 `120fb6cf…0be17b`） | 一致 ✅ |
| RFC 6238 SHA1 8 位六时间点（59→`94287082`、1111111109→`07081804`、1111111111→`14050471`、1234567890→`89005924`、2000000000→`69279037`、20000000000→`65353130`） | 预言机与注册表（固定 timestamp）全部一致 ✅ |
| RFC 6238 6 位截断 t=59 → `287082` | 一致 ✅ |
| RFC 4226 HOTP counter 0–9（`755224 287082 359152 969429 338314 254676 287922 162583 399871 520489`） | 前十全部一致 ✅ |
| jwt.io 公开 HS256 样例（`your-256-bit-secret`，iat=1516239022） | 独立 HMAC 签名与样例一致；注册表 verify 通过（`verify_exp=false`）✅ |
| JWT HS256/384/512 自签 | 独立 hmac 重算签名一致，注册表往返通过 ✅ |
| XOR `B^A=03`、`abc^AB=202022` | 注册表 encode/decode 一致 ✅ |

### 5.3 独立探针与 HTTP 冒烟（127.0.0.1:8843，子进程 `python -B -m toolbox --port 8843 --no-browser`）

- 探针一（`%TEMP%\toolbox-phase2-review\probe.py`）：**187 项 PASS / 0 FAIL**，覆盖元数据/注册序、全部 KAT、边界矩阵（JWT float/bool/超大 int、TOTP 非规范 Base32/小写无填充/7 位码、PBKDF2 畸形 stored、XOR 1MiB/4096 字符边界、强度 120k 字符与 CJK）、23 个错误码中英渲染、双语 data 对象、11 类 secret 零回显、8843 HTTP 全矩阵（裸数组 59、CSP 逐字、6 密码框双语、三类业务 200、alg=none 400、413、畸形 JSON 400、404、零回显）、端口释放自检。
- 探针二（`probe2.py`）：**32 项 PASS / 0 FAIL**，补充 JWT 四类 reason 矩阵、TOTP generate 输出键与空白 secret 分歧、元数据默认值、i18n parity、alg 五变体拒绝且不回显密钥、PBKDF2 verify 权威来源、业务 false 信封形状。
- 过程中出现过 3 个探针自身错误（组 id 期望误写 `formats` 实为 `format`；NUL 向量误用文档错误输入；XOR 错误矩阵漏传 `mode=decode`；坏签名变异误改末字符触发非规范 base64 严格拒绝；iat 未来 reason 期望误写 `not_before`），均经独立复算/读源码甄别为**探针问题**，产品行为正确且有文档/测试锁定；未据此提出产品缺陷。
- **node 变异测试**：见 2.4，3 处变异分别杀死对应测试，证明非恒真。

### 5.4 端口与进程清理（合规）

- 8843 冒烟子进程在 `finally` 中 `terminate()+wait()`，探针结束后 `Get-NetTCPConnection -LocalPort 8843` 确认**无监听**（最终复查 `8843 free`）。
- 全程未使用安全审查员的 8841；自动化测试自身使用端口 0（临时端口）。
- **8765 端口 PID 1888（wslrelay）复审前与结束后均确认 LISTEN、进程存在，全程未连接、未操作、未 kill**。
- 临时探针目录 `%TEMP%\toolbox-phase2-review\`（含变异测试镜像）已整目录删除；项目内 `git status --short` 复审开始时为空，报告写入后预期仅新增本报告（未跟踪），无其他改动。

---

## 六、遗留与建议（按优先级）

1. **建议本次交付前修 M-1**（文档两处措辞 + 可选的 TOTP 例外说明），改动仅文档，避免 ARCH 最高契约与代码长期相反；是否把“纯空白 required”上升为绑定层行为变更由编排者裁定（推荐方案 A 改文档）。
2. 顺手修 N-1、N-8（均为文档事实错误，成本极低）。
3. N-2/N-3/N-5 为小的输入/回显健壮性改进，可列入下一返工波并补 N-7 所列测试；N-6 请产品/编排者裁定清空策略后再决定是否改前端。
4. N-4、N-9 为体验/信息性，可记录 backlog，不阻塞。
5. 安全专项（常量时间比较、注入面、日志、sidecar 路线等）以并行安全审查员 `audit/phase2-crypto-security.md` 结论为准，本报告不替代安全审查。

---

## 七、合规声明

- 本轮复审唯一项目内写入为本文件 `audit/phase2-crypto-functional-review.md`；未修改任何源码、测试、词典、文档或其他 audit 产物；未执行 `git add/commit/checkout/reset` 等写操作（仅 `git log --oneline -3`、`git status --short` 只读）。
- 未修改或评审并行 Agent 产物 `docs/FEATURE_TRIAGE.md`；未读取/评审并行安全审查报告。
- HTTP 冒烟仅绑定 `127.0.0.1:8843` 并已回收；未触碰 8765/PID 1888；未使用 8841。
- 所有临时探针与变异镜像均位于 `%TEMP%` 并已删除；测试以 `-B` 运行，未在项目内留下缓存或临时文件。
