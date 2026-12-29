# 密码学组（`crypto`）说明

> 适用版本：Phase 2 事项 4，**第二波（收尾）已于 2026-12-28 完成**。本组共 **6 个工具**：
> 第一波 `crypto.pbkdf2`、`crypto.password_strength`、`crypto.token`；
> 第二波 `crypto.totp`（RFC 6238/4226）、`crypto.jwt`（仅 HS256/HS384/HS512）、`crypto.xor`（教学用重复密钥 XOR）。
> 本文件同时记录 secret 参数类型端到端约定、KAT 来源、安全边界与 native sidecar 路线。

---

## 1. 安全边界与设计立场

1. **仅 Python 标准库、完全离线**：本组只使用 `hashlib`、`hmac`、`secrets`、`base64`、`struct`、`json`、`math`、`time`、`urllib.parse`、`string`、`re` 等标准库，不安装依赖、不发起任何网络请求。
2. **标准库不提供现代密码学原语**：Python 标准库没有 AES-GCM、ChaCha20-Poly1305、RSA、Ed25519/ECDSA、Argon2 等实现，**禁止手写这些算法冒充安全实现**。现代对称/非对称密码学的路线是后续 Rust native sidecar（候选 crate：`aes-gcm`、`chacha20poly1305`、`rsa`、`ed25519-dalek`、`argon2`、`x25519-dalek`，以 `RUST_PLAN.md` 与审计结论为准），Python 侧保留同一套 `ToolSpec`、错误码与双语约定及回退实现。
3. **不记录、不回显秘密**：`password`/`key`/`secret` 等 secret 参数只在工具内部参与计算，不进入成功 data（`crypto.totp` 的**生成模式**按 RFC 惯例返回新生成的 `secret`，这是唯一例外，且该 secret 由用户主动触发生成）、错误 `details`、日志、URL、浏览器存储（`localStorage`/`sessionStorage`）或前端 DOM 文本；HTTP 层也不打印请求体。`crypto.jwt` 的 `secret`、`crypto.xor` 的 `key` 在任何模式（含错误路径）都不回显。
4. **校验失败是正常结果时不用错误信封**：例如 PBKDF2 verify 的 `match:false`、TOTP 验证码不匹配、JWT 签名/声明校验不通过，都是 `{"ok":true,"data":{...}}` 中的布尔/原因字段（HTTP 200）；只有参数非法、格式无法解析等才返回 `ToolError`（HTTP 400）。
5. **本工具集面向本机单用户工具箱**：服务默认只绑定 `127.0.0.1`，无身份认证；不要在未评估风险的情况下以 `--host 0.0.0.0` 暴露到不可信网络。
6. **教学工具明确标注不安全**：`crypto.xor` 不是加密（无完整性/认证、密钥复用可破），不得用于真实保密；TOTP/HOTP 是无状态口令算法，**不能防重放**（见 §6.6）。

---

## 2. `secret` 参数类型（协议扩展）

`core/model.py` 的 `ParamType` 在 `string`/`text`/`int`/`bool`/`enum` 之外增加 `"secret"`：

- **字符串语义与 `string` 完全一致**：保留首尾空格（不做 strip）、非字符串输入报 `invalid_text`；**必填判定采用方案 A：仅当参数缺失、为 `null` 或空字符串 `""` 时由绑定层返回 `required`**——首尾空白（如 `"   "`）按 string 语义原样保留，仍是合法非空值（锁定测试 `tests/test_protocol.py`）；`0`/`False` 等非字符串不会被当作合法值。唯一工具内例外是 TOTP verify 的 `secret`：`totp_tool._resolve_secret` 对 `strip()` 后为空的密钥按缺失处理（`required`），且 Base32 解码容忍首尾空白（见 §6.4）。此外 PBKDF2 的 `salt` 为可选参数，省略（`null`）时随机生成，但**显式 `""` 由工具层判为 `invalid_salt`**（空串不等于省略，见 §3.1）。
- **不可为枚举**：`secret` 不能声明 `choices`（注册校验拒绝），因为枚举值不应是秘密，且会在元数据中明文列出。
- `GET /api/tools` 原样带出 `"type":"secret"`，不改变既有类型的元数据字段。

### Web 与前端行为

- `toolbox/web/views.py` 对 secret 渲染：

  ```html
  <span class="secret-field">
    <input type="password" name="…" required autocomplete="off">
    <button type="button" class="secret-toggle" data-toggle-secret
            aria-pressed="false" aria-label="显示密码"
            data-show-label="显示密码" data-hide-label="隐藏密码">显示密码</button>
  </span>
  ```

  保留既有 `name`/`id`/`label` 结构；按钮文案与 `aria-label` 随页面语言切换，无内联事件、无外链、无第三方库。
- `app.js` 通过 `document` 事件委托处理显隐切换（切换 `input.type`、`aria-pressed` 与文案）。
- **清空时机（重要，N-6 裁定的保守策略）**：提交循环在构造 `args` 时捕获密码值，但**不在构造时清空输入框**；仅当 HTTP 信封 `ok:true` 后调用 `clearSecretsAfterResponse(data, active)` 清空当前表单内全部 `input[type=password]` 并把显隐按钮复位为“隐藏态”。**注意信封 `ok:true` 同时覆盖 HTTP 200 的业务判定结果**——例如 `data.result.valid=false`（TOTP/JWT 不匹配）或 `data.result.match=false`（PBKDF2 口令错误）时仍会清空（安全保守：避免错误口令残留在框内被再次提交/旁观）；只有 `ok:false` 错误信封（含 4xx/5xx，如 400 校验错误）与网络异常的 `catch` 分支才**保留输入**以便修正。切换工具面板时 `form.reset()` 后同样复位。该行为由 `tests/js/secret_clear.test.mjs` 的“200 业务 false 仍清空”用例锁定，不得改为按 `valid/match` 判定。
- 显隐按钮没有 `name`，提交循环跳过 `button`/`submit` 与无 `name` 控件，不会以空键触发 `unknown_parameter`。
- 自动化测试：`tests/test_protocol.py`（绑定/元数据）、`tests/test_web.py`（7 个密码框控件渲染与 aria）、`tests/test_http_crypto.py`（两波共 12 个方法：HTTP 端到端、双语错误与零回显）、`tests/js/secret_clear.test.mjs`（vm + DOM 桩：成功清空、200 业务 false 清空、失败/网络错误保留、显隐委托、源码守卫）。

> 现状：共 **7 个 secret 控件**：`hash.hmac.key`、`crypto.pbkdf2.password`、`crypto.password_strength.password`、`crypto.totp.secret`、`crypto.totp.code`（F4 由 string 改为 secret 类型，渲染为密码框）、`crypto.jwt.secret`、`crypto.xor.key`。旧版 views 中按参数名 `key=="key"` 特判密码框的死代码已删除，控件完全按类型渲染。其中仅 `crypto.totp.secret`（generate 可留空随机）、`crypto.totp.code`（仅 verify 模式）与 `crypto.jwt.secret`（decode 不需要，sign/verify 必填）为模式条件必填，spec 层 `required=False`（HTML 不带 `required`），由工具按模式校验并返回 `required`；其余 secret 参数（含两模式均必填的 `crypto.xor.key`，spec `required=true`，HTML 带 `required`）为无条件必填。

---

## 3. `crypto.pbkdf2` —— PBKDF2-HMAC 密码派生与校验

### 3.1 参数

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `mode` | enum | 否 | `hash` | `hash` 派生 / `verify` 校验 |
| `password` | **secret** | 是 | — | 口令，UTF-8 编码后参与派生 |
| `algorithm` | enum | 否 | `sha256` | `sha256` / `sha512` / `sha1` |
| `iterations` | int | 否 | `200000` | 1000–10,000,000；低于 100,000 给警告但不报错 |
| `salt` | string(hex) | 否 | 随机 16 字节 | 偶数长度十六进制；缺省 `secrets.token_bytes(16)` |
| `dklen` | int | 否 | `32` | 派生密钥长度（字节），16–128 |
| `stored` | text | verify 必填 | — | hash 模式产出的自描述串 |

错误码：`invalid_iterations`（field=`iterations`）、`invalid_dklen`（field=`dklen`）、`invalid_salt`（field=`salt`，`details.salt` 仅回显 salt 输入本身）、`invalid_pbkdf2_format`（field=`stored`）。

### 3.2 hash 输出与自描述串

```json
{
  "ok": true,
  "data": {
    "mode": "hash",
    "algorithm": "sha256",
    "iterations": 200000,
    "salt_hex": "73616c74...",
    "dklen": 32,
    "hash_hex": "…",
    "stored": "pbkdf2_sha256$200000$73616c74...$…",
    "warnings": []
  }
}
```

自描述串格式（`$` 分隔，可直接作为 verify 的 `stored`）：

```text
pbkdf2_<algorithm>$<iterations>$<salt_hex>$<dk_hex>
```

当 `iterations < 100000` 时，`warnings` 数组含一个双语对象（不影响 `ok:true`）：

```json
{
  "code": "weak_iterations",
  "message_zh": "迭代次数 1000 低于 100000 的最低建议值……",
  "message_en": "Iteration count 1000 is below the minimum recommended 100000 …",
  "iterations": 1000,
  "minimum_recommended": 100000,
  "recommended": 200000
}
```

### 3.3 verify 语义

- 输入 `stored` + `password`；正则解析算法白名单、迭代范围（1000–10,000,000，防止构造超大迭代次数消耗资源）与派生长度（16–128 字节），任一不符返回 `invalid_pbkdf2_format`。
- 使用 `hmac.compare_digest` 对派生结果做常量时间比较。
- **匹配与不匹配都是 HTTP 200 / `ok:true`**：`data.match` 为 `true`/`false`；密码错误不是红框错误。
- verify 响应回显 `algorithm/iterations/salt_hex/dklen/hash_hex`（均来自 stored，属非秘密参数），不回显 password。

### 3.4 已知向量（KAT）

- **RFC 6070 共 6 组向量，本仓全部覆盖**（PBKDF2-HMAC-SHA1，`tests/test_crypto.py` 硬编码；第 6 组即 NUL 字节向量）。注意：任务简报中给出的第 1/2/4 组串与 RFC 原文不符，实现以 <https://www.rfc-editor.org/rfc/rfc6070.txt> 原文为准（开发期经本机 `hashlib.pbkdf2_hmac` 交叉核对）：
  - 第 1 组 `P="password" S="salt" c=1 dkLen=20` → `0c60c80f961f0e71f3a9b524af6012062fe037a6`
  - 第 2 组 `P="password" S="salt" c=2 dkLen=20` → `ea6c014dc72d6f8ccd1ed92ace1d41f0d8de8957`
  - 第 3 组 `P="password" S="salt" c=4096 dkLen=20` → `4b007901b765489abead49d926f721d065a429c1`
  - 第 4 组 `P="password" S="salt" c=16777216 dkLen=20` → `eefe3d61cd4da4e4e9945b3d6ba2158c2634e984`（高迭代，模块级 `derive_key()` 层验证）
  - 第 5 组 长口令/长盐 `P="passwordPASSWORDpassword" S="saltSALTsaltSALTsaltSALTsaltSALTsalt" c=4096 dkLen=25` → `3d2eec4fe41c849b80c8d83662c0e44a8b291a964cf2f07038`
  - 第 6 组 NUL 向量 `P="pass\0word" S="sa\0lt" c=4096 dkLen=16` → `56fa6aa75548099dcc37d7f03425e0c3`
  - 因工具强制 `iterations≥1000`，c=1/c=2 向量在模块级 `derive_key()` 上验证；c=16777216 超过工具 10,000,000 次上限，同样只在模块级验证（`hashlib` C 实现约 1 秒级）；c=4096 向量走注册表端到端。
- **PBKDF2-HMAC-SHA256 公开向量**：`P="password" S="salt" c=1 dkLen=32` → `120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b`。

---

## 4. `crypto.password_strength` —— 离线口令强度评估

### 4.1 输出字段

```json
{
  "ok": true,
  "data": {
    "length": 8,
    "classes": {
      "lower":  {"present": true, "pool_size": 26},
      "upper":  {"present": false, "pool_size": 0},
      "digit":  {"present": false, "pool_size": 0},
      "symbol": {"present": false, "pool_size": 0},
      "other":  {"present": false, "pool_size": 0}
    },
    "pool_size": 26,
    "entropy_bits": 37.603…,
    "score": 1,
    "common": false,
    "rules": [ { "code": "…", "message_zh": "…", "message_en": "…", "...": "..." } ],
    "suggestions": [ { "code": "…", "message_zh": "…", "message_en": "…" } ],
    "guess_time": {
      "fast_offline": { "code": "fast_offline", "rate_per_second": 10000000000,
                        "average_guesses": …, "crack_seconds": …,
                        "crack_seconds_log2": …, "estimated": true,
                        "readable": {"code":"duration_estimate","message_zh":"…","message_en":"…"} },
      "slow_hash": { "…": "…" }
    },
    "estimate_assumptions": { "code": "estimate_assumptions", "message_zh": "…", "message_en": "…" }
  }
}
```

### 4.2 字符集池与理论熵

| 字符类 | 池大小 | 说明 |
| --- | --- | --- |
| 小写字母 `lower` | 26 | `a-z` |
| 大写字母 `upper` | 26 | `A-Z` |
| 数字 `digit` | 10 | `0-9` |
| 符号 `symbol` | 32 | Python `string.punctuation`（32 个 ASCII 标点，含反引号与竖线）：`` !"#$%&'()*+,-./:;<=>?@[\]^_`{|}~ `` |
| 其他 `other` | 出现过的不同字符数 | 如中文、Unicode 符号；按不同字符计数 |

`pool_size` 为**所有命中类**池大小之和（未命中类计 0；`other` 取不同字符数）。理论熵上界：

\[
H_{\text{bits}} = L \times \log_2(P)
\]

其中 \(L\) 为长度、\(P\) 为 `pool_size`。**这是理论上界，不是真实熵**：人类口令字符分布高度不均，且未计入词表、模式与用户习惯。

### 4.3 评分规则（确定性）

1. 先按理论熵分档给出基础分：

   | 熵区间（bits） | 基础分 |
   | --- | --- |
   | `< 28` | 0 |
   | `28 – 39.99` | 1 |
   | `40 – 59.99` | 2 |
   | `60 – 79.99` | 3 |
   | `≥ 80` | 4 |

2. 命中内置常见词表（含 leet 归一化命中）直接 `score=0`。
3. 其余结构弱点每条扣 1 分，**最多扣 2 分**，下限 0。扣分规则码：
   - `repeated_chars`：连续重复游程长度 ≥ 3（如 `aaa`）；
   - `sequence`：数字、小写字母或三行 QWERTY 键盘行上长度 ≥ 4 的连续序列，支持正序/倒序（如 `1234`、`abcd`、`qwer`、`rewq`）；
   - `common_substitution`：常见 leet 替换归一化后命中词表（替换表：`@/4→a`、`3→e`、`1→i`、`0→o`、`$/5→s`、`7→t`、`8→b`、`!→i`）；
   - `pure_digits` / `pure_letters`：纯数字 / 纯 ASCII 字母；
   - `year`：含 1900–2099 四位年份。

### 4.4 常见密码词表

`toolbox/tools/crypto/_common_passwords.py` 内置 **165 条**去重后的离线常见弱口令（全球高频 + 国内拼音/数字组合，如 `123456`、`qwerty`、`password`、`woaini`、`a123456` 等），比较前对输入做小写化；刻意不逐字收录 `p@ssw0rd` 等 leet 变体，使其经归一化路径命中 `common_substitution` 规则。**禁止联网下载词表**；需要扩展时直接增补该 frozenset 并同步测试。

### 4.5 规则与建议的隐私口径

- 每条 `rules[]` 为双语对象 `{code, message_zh, message_en, ...detail}`；`detail` 只包含 `max_run_length`、`runs[{start,length}]`、`sequences[{start,length,kind,direction}]`、`positions`、`count`、`length`、`normalized_length`、`list_size` 等**非秘密信息**，绝不回显密码原文或命中的子串（静态说明文案中的示例性字符不属于回显）。
- `suggestions[]` 为双语 `{code,message_zh,message_en,...}` 数组，按命中规则、缺失字符类、长度（<12 给 `increase_length`，建议 ≥12）与熵（<60 给 `increase_entropy`，目标 60 bits）针对性生成并按 `code` 去重；无任何建议时给 `keep_unique`。

### 4.6 猜测时间估算（明确标注估算）

平均猜测次数按均匀搜索的期望值 \(2^{H-1}\) 估算，先计算 `log2` 形式防止大熵值浮点溢出；提供两档假设速率：

| 场景 code | 假设速率 | 类比 |
| --- | --- | --- |
| `fast_offline` | \(10^{10}\) 次/秒 | 未加盐快速哈希（MD5/SHA1 量级，仅为量级假设） |
| `slow_hash` | \(10^{5}\) 次/秒 | 带盐慢哈希（PBKDF2/bcrypt 量级的保守假设） |

每档返回 `average_guesses`（超 float 上限为 `null`，同时给 `average_guesses_log2`）、`crack_seconds`（同样可能为 `null` 并给 `crack_seconds_log2`）、双语 `readable` 时长对象（年按 365.25 天，≥10^6 用科学计数法）与 `estimated:true`。顶层 `estimate_assumptions` 双语说明：**未计入盐、慢哈希算法、GPU/集群算力、字典与模式攻击，熵为理论上界，不代表真实破解时间**。

---

## 5. `crypto.token` —— 安全令牌 / PIN / API Key 生成

### 5.1 参数

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `kind` | enum | 否 | `token_hex` | `token_hex` / `token_urlsafe` / `token_base64` / `pin` / `api_key` |
| `length` | int | 否 | 字节类 32；`pin` 为 6 | 字节类指随机字节数（8–128）；`pin` 指位数（4–12）。**单一参数按 kind 解析默认值**，因此注册表元数据中该参数 `default` 为 `null`，省略时由工具按 kind 补默认 |
| `prefix` | string | 否 | `api_key` 为 `sk-`，其余 `null` | 正则 `^[A-Za-z0-9_-]{1,16}$`；非法返回 `invalid_prefix`（不回显非法值） |

错误码：`invalid_token_length`（field=`length`，字节类越界）、`invalid_pin_length`（field=`length`，PIN 位数越界）、`invalid_prefix`（field=`prefix`）。

### 5.2 输出

```json
{
  "ok": true,
  "data": {
    "kind": "token_urlsafe",
    "token": "1yyN-DNClgZ9rPD3_wdTp3H-v7Fc4JDfZVxO5i_13JM",
    "bytes": 32,
    "entropy_bits": 256.0,
    "prefix": null
  }
}
```

- `token_hex`：`secrets.token_hex(n)`，长度 \(2n\) 个十六进制字符。
- `token_urlsafe`：`secrets.token_urlsafe(n)`，长度约 \(\lceil 4n/3\rceil\)（32 字节 → 43 字符，无 `=` 填充）。
- `token_base64`：`base64.b64encode(secrets.token_bytes(n))`，标准字母表含 `+`/`/` 与 `=` 填充（32 字节 → 44 字符）。
- `pin`：`secrets.randbelow(10**digits)` 后 `str(...).zfill(digits)`，**前导零保留、输出定长字符串**；`bytes` 字段为位数，`entropy_bits = digits × log2(10)`（如 6 位 ≈ 19.93 bits）。
- `api_key`：缺省前缀 `sk-`（可用合法 `prefix` 覆盖，显式传空串会被正则拒绝），主体为 `token_urlsafe(n)`，输出 `prefix + body`；`prefix` 字段回显实际前缀。
- 字节类 `entropy_bits = 8 × n`（int）；所有随机数来自操作系统 CSPRNG（`secrets`）。

### 5.3 与 `misc.randstr` 的分工

- `crypto.token` 面向**标准令牌格式与密钥材料**：固定编码（hex/urlsafe/base64）、定长数字 PIN、带前缀 API Key，并给出熵位数与明确的长度/前缀校验。
- `misc.randstr` 面向**自定义字符集的通用随机串**：9 种字符集、长度上限更大（0–1,048,576），不做令牌格式与熵评估。
- 两者并存，本波不改动 `randstr`。

---

## 6. `crypto.totp` —— TOTP/HOTP 动态口令（RFC 6238 / RFC 4226）

### 6.1 参数

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `mode` | enum | 否 | `totp_generate` | `totp_generate` / `totp_verify` / `hotp_generate` / `hotp_verify` |
| `secret` | **secret**（Base32 文本） | generate 可空；verify 必填 | 生成模式随机 | 大写化、容忍省略 `=` 填充；generate 留空时 `secrets.token_bytes(20)` 后 Base32（无填充大写）返回 |
| `code` | **secret**（F4 由 string 改型，渲染密码框） | verify 必填 | — | 6–8 位**数字字符串**，正则 `^\d{6,8}$`，保留前导零；非法格式报 `invalid_totp_code`（field=`code`）。长度与 `digits` 不一致时**不报错、不截断**，按不匹配处理（见 §6.3） |
| `digits` | int | 否 | `6` | 仅允许 `6`/`8`，否则 `invalid_digits`（field=`digits`）。**实现偏差说明见 §6.7** |
| `period` | int | 否 | `30` | TOTP 时间步长秒数，范围 10–120，越界 `invalid_period` |
| `algorithm` | enum | 否 | `sha1` | `sha1` / `sha256` / `sha512`（复用全局 `choice.sha*` 标签） |
| `counter` | int | HOTP 必填语义 | `0` | HOTP 计数器，uint64（0–18446744073709551615）；负数/超范围/非整数报 `invalid_counter` |
| `window` | int | 否 | `1` | verify 容差窗口，范围 0–5；允许命中 `±window` 个时间步/计数器，越界 `invalid_window` |
| `timestamp` | int（Unix 秒） | 否 | `time.time()` | 仅测试/复现使用；范围 0–9223372036854775807，非法 `invalid_totp_timestamp`。**不使用 `datetime.UTC`，保持 Python 3.10 兼容** |
| `issuer` / `account` | string | 否 | 缺省 label `toolbox` | 仅用于 `otpauth://` URI 的 label 与 `issuer` 查询参数 |

### 6.2 generate 输出

```json
{
  "ok": true,
  "data": {
    "mode": "totp_generate",
    "secret": "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ",
    "code": "287082",
    "digits": 6,
    "algorithm": "sha1",
    "counter": 1,
    "period": 30,
    "remaining_seconds": 1,
    "next_step_at": 60,
    "otpauth_uri": "otpauth://totp/toolbox?secret=...&algorithm=SHA1&digits=6&period=30",
    "replay_protection": { "code": "replay_protection_disclaimer", "message_zh": "…", "message_en": "…", "stateless": true, "replay_protection": false }
  }
}
```

- `remaining_seconds = period - (timestamp % period)`，`next_step_at = timestamp + remaining_seconds`（当前步结束的 Unix 秒）。
- HOTP generate 输出 `counter`（回显入参），`period`/`remaining_seconds`/`next_step_at` 为 `null`，URI 为 `otpauth://hotp/...?counter=N&...`（无 `period`）。
- `otpauth_uri` 用 `urllib.parse.quote(..., safe="")` 编码参数值；label 中 **issuer 与 account 分别** `quote(x, safe="")` 后再用字面 `":"` 连接（path 中仅有这一个分隔冒号，issuer/account 内部的 `: & # ? /` 等均被百分号编码，F3 安全修复）；label 为 `issuer:account`（两者都缺省时 `toolbox`，仅其一存在时不加前导/尾随冒号），`issuer` 查询参数仅在提供 `issuer` 时出现；`algorithm` 在 URI 中大写（`SHA1`/`SHA256`/`SHA512`）。URI 可被 `urllib.parse.urlparse/parse_qs` 解析且参数完整（query 键集合恰为 `secret/issuer/algorithm/digits/period`，HOTP 为 `counter`）。

### 6.3 verify 语义（验证码错误是正常结果）

```json
{
  "ok": true,
  "data": {
    "mode": "totp_verify",
    "valid": true,
    "matched_step": 1,
    "counter": 1,
    "digits": 6,
    "algorithm": "sha1",
    "period": 30,
    "window": 1,
    "remaining_seconds": 1,
    "replay_protection": { "...": "同 generate" }
  }
}
```

- 窗口遍历 `base-window … base+window`（TOTP 的 `base = timestamp // period`；HOTP 的 `base = counter`），跳过负时间步；每个候选步用 `hmac.compare_digest` 比较，命中即返回 `valid:true` 与 `matched_step`（TOTP 为时间步编号，HOTP 为计数器值）。
- 未命中：HTTP 200 / `ok:true`，`valid:false`、`matched_step:null`（**不是 ToolError**）。
- **长度不符按不匹配处理（N-4 裁定，不新增错误码）**：`code` 满足 6–8 位数字格式但长度与 `digits` 不一致时（如 `digits=6` 传 7 位、`digits=8` 传 6 位），候选口令定长比较必然不等，返回同样的 200 `valid:false`；**不会截断到 `digits` 位再比较，不存在截断绕过**。只有字符集/长度区间本身非法（非数字或 9 位以上）才报 `invalid_totp_code`。
- verify 响应**不返回** `secret` 与 `otpauth_uri`。

### 6.4 Base32 严格解码策略

`decode_base32_secret`（`toolbox/tools/crypto/totp_tool.py`）：

1. 先 `strip()` 并大写化（容忍首尾空白与小写）；这是 §2“空白保留”总规则的**唯一工具内例外**：verify 模式下 `_resolve_secret` 对 `strip()` 后为空的 secret 直接返回 `required`（纯空白密钥不进入解码）；
2. 字符集正则 `^[A-Z2-7=]+$`（RFC 4648 Base32 字母表，拒绝 `0/1/8/9` 与其他符号）；
3. 校验 `=` 只出现在末尾、总长度为 8 的倍数、合法填充数为 1/3/4/6（对应核心长度模 8 为 7/5/4/2），核心长度模 8 ∈ `{0,2,4,5,7}`；
4. `base64.b32decode` 后用 `b32encode(...).rstrip("=")` 重编码比对，拒绝“末尾未使用位非零”的非规范编码；
5. 任何失败抛 `invalid_base32_secret`（field=`secret`），`details` 仅含 `length`（输入字符数），**不回显 secret 原文**。

### 6.5 KAT（硬编码，禁止用被测函数自造期望）

- **RFC 6238**（SHA1、secret=`GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ`、digits=8、period=30）：

  | Unix 时间 `t` | 期望口令 |
  | --- | --- |
  | 59 | `94287082` |
  | 1111111109 | `07081804` |
  | 1111111111 | `14050471` |
  | 1234567890 | `89005924` |
  | 2000000000 | `69279037` |
  | 20000000000 | `65353130` |

  默认 6 位截断：`t=59 → 287082`；并测试 `window=1` 可验证相邻步（t=89 用 step 1 的 `287082` 命中 `matched_step=1`）、`window=0` 拒绝相邻步。
- **RFC 4226 附录 D**（HOTP，SHA1、6 位，counter 0–9）：`755224 287082 359152 969429 338314 254676 287922 162583 399871 520489`；`hotp_verify` 命中后 `matched_step` 等于 counter。
- 上述向量在开发期另用标准库 `hmac/hashlib/struct` 独立交叉验算；测试文件 `tests/test_crypto_totp.py` 直接硬编码期望值。

### 6.6 重放限制（必须告知调用方）

TOTP/HOTP 是**无状态**算法：工具只根据密钥与时间步/计数器计算或比对，**不记录任何已用步骤**，因此**不能防止重放**——同一个有效口令在窗口内可被重复提交。`generate` 与 `verify` 的成功 `data` 均带双语对象：

```json
{ "code": "replay_protection_disclaimer",
  "message_zh": "……无状态 TOTP/HOTP 不能防止重放，调用方必须自行记录已成功使用的时间步/计数器并拒绝重复使用。",
  "message_en": "……stateless TOTP/HOTP provides no replay protection; the caller must track consumed steps/counters and reject reuse.",
  "stateless": true, "replay_protection": false }
```

服务端集成时应由调用方（认证系统）持久化“已用时间步/计数器”，并在 `window` 容差与一次性记录之间取平衡。

### 6.7 实现偏差说明：`digits` 用 int + 集合校验而非 enum

规格 B.4 字面写“`digits` 枚举 6(默认)/8”，但本仓库 `choice.*` 标签为**全局共享**：`choice.8` 已被 numeric 进制工具占用（zh「八进制」/en「Octal」），若把 `"6"/"8"` 做成 enum 字符串选项，TOTP 下拉框会错误显示“八进制”。因此实现遵循仓库既有受限数值参数惯例（`port`/`timeout`/`iterations`/`dklen`/PIN 长度均为 int + 范围/集合校验）：`digits` 为 **int 参数（默认 6）**，仅接受 `6`/`8`，其他值返回 `invalid_digits`（field=`digits`，HTTP 400 双语）；前端渲染为数字输入框。此偏差仅影响控件类型与错误码，不影响算法与输出。如审计要求严格 enum，可在后续为 `choice.6`/`choice.8` 增加工具级标签覆盖机制后再改。

---

## 7. `crypto.jwt` —— JWT 解码 / HMAC 签名 / 严格校验（仅 HS 族）

### 7.1 参数

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `mode` | enum | 否 | `decode` | `decode` / `sign` / `verify` |
| `token` | text | decode/verify 必填 | — | 三段式 JWT；长度上限 1,048,576 字符（`jwt_input_too_large`） |
| `secret` | **secret** | sign/verify 必填 | — | HMAC 密钥，UTF-8 编码；任何响应/错误均不回显 |
| `payload` | text | sign 必填 | — | **JSON 对象**文本；数组/标量/null/非法 JSON 返回 `invalid_jwt_json`（field=`payload`） |
| `algorithm` | enum | 否 | `HS256` | `HS256` / `HS384` / `HS512`（仅 sign 使用；verify 以 token 头声明为准并做白名单校验） |
| `verify_exp` | bool | 否 | `true` | verify 时是否校验 `exp` |
| `leeway` | int | 否 | `30` | 时间声明时钟容差秒数，范围 0–3600，越界 `invalid_leeway`（field=`leeway`） |

### 7.2 三段式与编码

- 结构：`base64url(header_json).base64url(payload_json).base64url(signature)`，无 `=` 填充；解码使用包内严格 base64url 实现（字符集 `[A-Za-z0-9_-]`、补齐填充、规范编码重编码比对，拒绝非规范末尾位）。
- `sign`：header 固定 `{"alg":<algorithm>,"typ":"JWT"}`；payload 先 `json.loads` 解析再以 `separators=(",",":")`、`ensure_ascii=False` 紧凑序列化，**保留解析后的键顺序**；签名输入为 `header_segment + "." + payload_segment` 的 ASCII 字节（**不重新序列化**），HMAC 分别使用 `hashlib.sha256/sha384/sha512`。
- `decode`：不验签，返回 `header`、`payload`、`signature`（base64url 原文，允许空签名段以便观察 `alg=none` 令牌）以及双语警告对象 `unsigned_token`（`unsigned:true` 语义）；签名无效不报错。

### 7.3 verify 判定矩阵（严格顺序）

| 顺序 | 检查 | 失败形态 | HTTP |
| --- | --- | --- | --- |
| 1 | `token` 先 `strip()`（容忍复制带入的首尾空白/换行，长度上限与分段均按 strip 后计算，F9），再校验非空、长度 ≤ 1 MiB、恰好 3 段；header/payload 严格 base64url 解码且为 JSON **对象**（拒绝 NaN/Infinity 常量） | `required` / `jwt_input_too_large` / `invalid_jwt` / `invalid_jwt_segment` / `invalid_jwt_json`（field=`token`） | 400 ToolError |
| 2 | `header.alg` 必须是 `HS256/HS384/HS512`；**显式拒绝 `none`（大小写不敏感：`none/None/NONE/nOnE`）与 `RS*`/`ES*`/`PS*` 等一切非 HMAC**；缺失 `alg` 同样拒绝 | `unsupported_algorithm`（field=`algorithm`，`details.alg` 仅含非秘密的头声明值，缺失时为 `"<missing>"`；绝不回显 secret 或签名段） | 400 ToolError |
| 3 | 解码签名段（非法 → `invalid_jwt_segment`）；对**原始前两段字节**用 `hmac.compare_digest` 常量时间比对 | 不匹配：`ok:true,data.valid:false,reason:"bad_signature"`（含 header/payload/claims/algorithm/leeway） | **200 正常结果** |
| 4a | `exp`/`nbf`/`iat` 若存在必须是数字（`bool` 不算，浮点须有限），且绝对值 ≤ `10**12` 秒（`MAX_CLAIM_SECONDS`，覆盖公元数千年；F7 显式范围检查，超大 int 如 `10**400` 不依赖 `OverflowError` 即拦截） | `valid:false,reason:"invalid_claim"` | 200 正常结果 |
| 4b | `iat - now > leeway`（明显未来签发时间，超出容差） | `valid:false,reason:"invalid_claim"` | 200 |
| 4c | `verify_exp=true` 且 `now >= exp + leeway` | `valid:false,reason:"expired"` | 200 |
| 4d | `now < nbf - leeway` | `valid:false,reason:"not_before"` | 200 |
| 5 | 全部通过 | `valid:true,reason:null`，返回 `header/payload/claims`（`claims` 与 `payload` 同对象）、`algorithm`、`leeway` | 200 |

说明：

- **先验签、后验声明**：未通过签名的令牌不会进入时间声明判定，因此篡改 payload 后即使 `exp` 已过，也优先得到 `bad_signature`。
- `leeway` 同时作用于 `exp`（容忍过期）、`nbf`（容忍提前）与 `iat`（未来签发）；`verify_exp=false` 仅跳过 `exp`，`nbf`/`iat` 仍校验。
- `bad_signature`/`expired`/`not_before`/`invalid_claim` 都是 **HTTP 200 + `ok:true`** 的业务结果，前端按 `data.valid` 渲染；只有“令牌无法按本工具规则处理”（结构/编码/JSON/算法不受支持/参数非法）才是 HTTP 400 错误信封。

### 7.4 KAT 与用例

- **jwt.io 公开 HS256 样例**（secret `your-256-bit-secret`，令牌见 `tests/test_crypto_jwt.py` 常量 `PUBLIC_TOKEN`，payload 含 `sub=1234567890`、`name=John Doe`、`iat=1516239022`）verify 通过。
- HS256/HS384/HS512 自签自验往返（含中文 payload、紧凑无空格、键顺序保留）。
- 构造用例：`alg:none`（空签名，含大小写变体）、`RS256/RS384/RS512/ES256/ES384/PS256` 头、错误密钥签名、篡改 payload、过期 `exp`（含 leeway 容忍边界）、未来 `nbf`、非法类型 `exp:"soon"`/`nbf:true`/`iat:"now"`、越界时间声明 `exp=10**400`/`nbf=-10**400`/`iat=10**400`（`invalid_claim`，而 `exp=2_000_000_000` 等合理大整数正常通过）、首尾空白/换行包裹的合法令牌、未来 `iat`、畸形段数、坏 base64url（三段消息均涵盖 header/payload/signature）、非对象 header/payload、sign 时数组/标量/null/坏 JSON payload、leeway=-1/3601、超长 token。
- 全部响应（含错误路径）经 `json.dumps` 序列化后断言不含 secret 标记串。

---

## 8. `crypto.xor` —— 重复密钥 XOR 编解码（**教学工具，不安全**）

> **安全警告（成功响应中始终附带双语对象 `insecure_xor`）**：重复密钥 XOR **不是加密**——没有完整性校验与身份认证，密钥复用可被已知明文攻击、统计分析与频率分析破解，密钥长度不提供真正的安全边界。本工具仅用于演示 XOR 运算、简单混淆与教学，**不得用于保护真实秘密或传输敏感数据**；真实保密请使用经审计的现代 AEAD 方案（标准库不提供，见 §1.2 与 §11 的 native sidecar 路线）。

### 8.1 参数

| 参数 | 类型 | 必填 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| `mode` | enum | 否 | `encode` | `encode` / `decode` |
| `text` | text | 是 | — | encode 为明文；decode 为 hex/base64 密文；长度上限 **1,048,576 字符**，超限 `misc_input_too_large`（field 位置传上限数字字符串，沿用项目既有约定） |
| `key` | **secret** | 是（两模式均必填，spec `required=true`，HTML 带 `required`） | — | 非空，长度 ≤ **4096 字符**（按 UTF-8 字节循环）；空串/缺失 `required`，超长 `invalid_xor_key`（field=`key`，`details.max_length=4096`） |
| `output` | enum | 否 | `hex` | `hex` / `base64`：encode 的密文编码；decode 按此编码解析输入 |

### 8.2 行为与输出

- 编解码均按 **UTF-8 字节**循环异或：`out[i] = data[i] XOR key_bytes[i mod len(key_bytes)]`（XOR 自逆，encode/decode 同一核心）。
- encode 输出 `{mode:"encode", encoding, ciphertext, ciphertext_bytes, warning}`；`hex` 为小写十六进制，`base64` 为标准字母表（`+/` 与 `=` 填充）。
- decode 先按 `output` **严格解析**密文：
  - `hex`：正则 `^[0-9a-fA-F]*$` 且偶数长度，否则复用既有 `invalid_hex`（field=`text`）；
  - `base64`：**严格填充校验**（F6/N5）——字符集正则后，允许省略末尾 `=` 的无填充输入（按核心长度补全）；一旦出现 `=`，总长度必须为 4 的倍数、`=` 仅在末尾且填充数与核心长度 mod 4 匹配（mod2→2 个 `=`、mod3→1 个，mod1 非法；核心 mod4=0 却带 `=` 非法），再 `validate=True` 解码并用 `b64encode` 规范化重编码复核长度自洽；畸形单填充如 `AB=` 拒绝（旧实现会静默补成 `AB==` 接受），`AB==` 与无填充 `AB` 均接受。非法复用既有 `invalid_base64`（field=`text`）；
  - 再异或得到候选字节，最后**严格 UTF-8 解码**。解码失败抛 code=`invalid_utf8`（field=`text`），通过专用消息键 `invalid_xor_utf8` 渲染双语模板，`details` **仅含** `candidate_bytes`（恢复字节总长度，整数）与 `position`（`UnicodeDecodeError.start` 首个非法偏移，整数）。
  - **安全偏离（F1/M1，有意覆盖 CRYPTO_SPEC B.6/C“invalid_utf8 附候选字节 hex”的原要求）**：旧版 `details` 还含 `candidate_hex`（前 256 恢复字节 hex）与 `preview_bytes`，攻击者可用 `key="K"*300` 配合密文前缀 `00` 构造出等于 key 前缀的恢复字节，经注册表/HTTP 错误响应还原密钥片段；整改后**不返回任何恢复字节内容（含 hex 预览）**，错误消息与整个 HTTP 信封均不得出现可还原密钥的 hex 串。安全优先，规格文本以后续评审勘误为准。
- decode 成功输出 `{mode:"decode", encoding, text, ciphertext_bytes, warning}`。
- `warning` 为双语对象：`{code:"insecure_xor", message_zh, message_en, secure:false, authentication:false}`，encode/decode 均返回。

### 8.3 KAT 与用例

- 已知字节向量：`key="A", text="B"` → 密文 hex `03`（`0x41 XOR 0x42 = 0x03`）；`key="AB", text="abc"` → `202022`。
- base64 往返（含中文与 emoji 的 UTF-8 多字节）、密钥长于/短于明文的循环覆盖。
- 错误用例：缺 `text`/`key`、空 key（`required`）、key 4097 字符（`invalid_xor_key`，4096 边界可用）、text 超 1,048,576（`misc_input_too_large`；恰好 1,048,576 字符接受）、坏 hex（`zz`、奇数长度 `abc`）、坏 base64（`!!!`、畸形单填充 `AB=`；`AB==`/无填充 `AB` 接受）、非法 UTF-8（密文 `fffe` 配 key `A` 得到候选字节 `bebf`，`invalid_utf8` 且**消息/信封不含 `bebf`**，仅含长度 2 与位置 0；base64 路径 `/v4=` 同）、非法枚举。
- F1 攻击回归：`key="K"*300`、`text="00"*256+"ff"`（hex 模式，257 字节密文）时，注册表直调与真实 HTTP（`127.0.0.1:8845` 冒烟）均断言 400/`invalid_utf8`、序列化文本无字面 key、无 `"4b"*32` 重复 hex 前缀，且错误消息内所有 hex 串解码后均不包含 key 字节前缀。
- 成功/错误响应均断言不回显 key 标记串。

---

## 9. 双语 data 约定（与错误通道区分）

工具**成功 data 内的说明性文本**（弱迭代警告、命中规则、改进建议、估算场景、假设说明、可读时长）统一为双语对象：

```json
{ "code": "stable_machine_code", "message_zh": "中文文案", "message_en": "English text", "...": "可选数值细节" }
```

- `code` 是稳定的机器消费标识（测试与前端逻辑可依赖）；`message_zh`/`message_en` 供 CLI、HTTP 与注册表直调直接阅读。
- 数组字段（`warnings`、`rules`、`suggestions`、`guess_time` 内的 `readable` 等）元素遵循同一约定；`guess_time` 的场景键 `fast_offline`/`slow_hash` 本身也是 code。
- **校验失败一律走 `ToolError`**：`{"ok":false,"error":{"code":"…","message":"…"}}`，消息由 `zh-CN.json`/`en.json` 的 `error.*` 键渲染，不把说明性双语对象塞进错误通道。
- 新增错误码、`group.crypto` 组名、工具名/参数 label/help、枚举 `choice.*` 必须在两份词典成对补齐；`tests/test_i18n.py` 的 parity 测试强制键集合与占位符一致。第二波新增 19 个叶子键（TOTP 11、JWT 6、XOR 2），词典叶子键总数由 273 增至 **292**。

---

## 10. 测试与验证

**整改波后测试规模（2026-12-28 实测，crypto 审查 F1–F11 合并整改）**：Python 全量 **416 个测试方法**，`py -3`（Python 3.13.0）与 PATH `python`（3.13.16）双解释器均 `Ran 416 tests … OK`；`node --test tests/js` 为 **21/21 pass**（jsonloss 13、app_filter 2、secret_clear 6）。

crypto 相关测试文件与方法数：

| 文件 | 方法数 | 覆盖 |
| --- | --- | --- |
| `tests/test_crypto.py` | 45 | 注册表顺序/组名/secret 元数据、PBKDF2 KAT（RFC 6070 全 6 组，含 c=16777216 模块级）/行为/错误/超长迭代加固/stored 参数权威、强度评估、token（含 pin 忽略 prefix） |
| `tests/test_crypto_totp.py` | 26 | RFC 6238/4226 KAT、窗口、自动密钥、otpauth URI（含 label 冒号编码）、base32 严格解码、uint64 边界与全部边界、位数交叉、不回显 |
| `tests/test_crypto_jwt.py` | 28 | jwt.io 样例、HS 三算法往返、alg=none/RS* 拒绝、签名/声明矩阵（含超大时间声明范围）、畸形与边界（含 token strip）、secret 零回显 |
| `tests/test_crypto_xor.py` | 16 | 已知向量、hex/base64 往返、严格填充、非法 UTF-8 仅回长度/位置且零 key hex 泄漏（含 K×300 攻击回归）、长度边界、警告与不回显 |
| `tests/test_http_crypto.py` | 12 | 两波 HTTP 端到端：元数据/secret 控件（7 密码框）/双语错误/零回显（6 方法）+ totp/jwt/xor 成功/错误/双语/控件（6 方法，含 F1 真实 HTTP 攻击回归） |
| `tests/test_web.py` | 21（含修改） | 首页 7 个密码框（含 `totp.code`）、显隐按钮 aria 双语、无 value 回显 |
| `tests/test_protocol.py` | 9 | secret 绑定（空格保留、required 空串语义、非字符串、元数据、不可 enum） |
| `tests/js/secret_clear.test.mjs` | 6 个 node:test（node 套件共 21） | 成功清空、**200 业务 false（valid/match=false）仍清空**、失败/网络错误保留、显隐委托、源码守卫 |

- 全量门禁命令：`py -3 -B -m unittest discover -s tests -t . -q` 与 `python -B -m unittest discover -s tests -t . -q`（双解释器均 416 OK）、`node --test tests/js`（21 项）。
- 整改波新增/强化的边界：RFC 6070 第 4 组 c=16777216（模块级 derive_key 层，绕过 10M 工具上限）；XOR `K`×300 构造密文零 hex 回显（注册表+HTTP）、base64 畸形单填充 `AB=` 拒绝而 `AB==`/`AB` 接受、text 恰 1,048,576 字符边界；TOTP otpauth label 特殊字符冒号编码、`code` 改 secret 类型、位数与 digits 交叉按不匹配处理；PBKDF2 显式空 salt 拒绝、verify 以 stored 参数为准；JWT `exp=10**400` 等越界声明 `invalid_claim`、token 首尾空白 strip；token pin+非法 prefix 成功且 `prefix=null`。所有异常均映射为结构化 `ToolError`（HTTP 400 双语），无未捕获 `ValueError/OverflowError/ZeroDivisionError/TypeError` 逃逸为 `internal_error`（HTTP 500）。
- **PBKDF2 加固回归**：`_STORED_RE` 迭代段收紧为 `\d{1,8}`（上限 10,000,000 为 8 位），`int(iterations_text)` 与两处 `bytes.fromhex` 外包 `try/except ValueError` 统一转 `invalid_pbkdf2_format`；5000 位迭代数字串的 stored 用例断言 400 而非 500。
- 2026-12-28 第一波曾用 `127.0.0.1:8840` 做真实 HTTP 冒烟；第二波使用 `127.0.0.1:8842`；crypto 审查合并整改波使用 `127.0.0.1:8845`（见 HANDOFF.md 当日记录），验完停止进程并确认 8800–8899 无残留监听；自动化测试一律使用端口 0，不触碰 8765 端口（PID 1888，wslrelay）。

---

## 11. 后续路线（本波不实现）

- **独立安全审查**：`audit/phase2-crypto-security.md` 由独立密码学安全审查 Agent 产出（常量时间比较、注入面、alg 拒绝、salt 随机性、秘密泄漏面、无外网请求、TOTP 重放说明、XOR 不安全声明等）；本波实现已按上述口径自检，审计发现的问题再走返工。
- **native sidecar 现代密码学**：标准库不提供 AES-GCM/ChaCha20-Poly1305/RSA/Ed25519/ECDSA/Argon2，禁止手写冒充。Rust sidecar 骨架打通后，若 cargo 可联网或可 vendored，优先用审计过的 crate（`aes-gcm`、`chacha20poly1305`、`rsa`、`ed25519-dalek`、`argon2`、`x25519-dalek`；版本与许可记录于 `RUST_PLAN.md`）实现 AES-256-GCM 作为首个原生能力，用 NIST 公开向量做 parity，Python 侧保留回退与同一套 `ToolSpec`/错误码/i18n；构建期无网络且无法 vendor 时在 `RUST_PLAN.md` 明确阻塞原因与离线替代方案（如可选 openssl CLI 后端需单独跨平台评估，不得静默依赖）。
- **视角投影（perspectives）**：security/ops/frontend/student/general 角色的 crypto 分组归属按 `CRYPTO_SPEC.md` E 节预留；本波只保证 `group=crypto`、工具 ID 与参数字段稳定，不修改 perspectives/Rust 文件。
