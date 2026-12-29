# Phase2 crypto 组独立密码学安全审查报告

- 审查对象：`0f28e25..7e08e0f`（提交 `7233436` C1、`7e08e0f` C2）相对父提交 `0f28e25` 的全部 crypto/secret 改动
- 审查员：独立密码学安全审查 Agent（与实现者不同上下文，默认怀疑、只信证据）
- 审查时间：2026-12-28 凌晨（UTC+8，收尾命令时间戳 `2026-12-28 01:43:03 +08:00`）
- 项目根：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱`（Windows + PowerShell 7，Bash 禁用）
- 审查性质：**只读审查 + 动态验证 + 写本报告**；未修改任何源码/测试/文档，未执行 `git add/commit`
- 测试秘密均为明显假值（`Review-Only-Secret-123!`、`Zz-Xor-Key-9f3k!Q`、公开样例 `your-256-bit-secret`、`K`×300 构造值等）；报告不含任何真实密码

---

## 1. 审查范围与方法

### 1.1 Git 基线与工作区

| 项 | 值 / 原始输出 |
| --- | --- |
| 开始前 `git log --oneline -3` | `7e08e0f Phase2 事项4（2/2）：crypto.totp/jwt/xor，6 工具齐备`；`7233436 Phase2 事项4（1/2）：secret 参数类型 + crypto.pbkdf2/password_strength/token`；`0f28e25`（父提交） |
| `git rev-parse HEAD` | `7e08e0f7b2fb47762810dd2e40da9573c02590ce` |
| 开始前 / 收尾 `git status --short` | 均为空（工作区干净；本报告写入后仅新增未跟踪文件 `audit/phase2-crypto-security.md`，`audit/` 为 git 跟踪目录且该文件未被 `.gitignore` 忽略，`git check-ignore` 退出码 1） |
| 范围统计 `git diff --stat 0f28e25..HEAD` | **32 files changed, 4912 insertions(+), 33 deletions(-)** |

### 1.2 变更文件清单（`git diff --name-only 0f28e25..HEAD`，32 个）

- 文档：`ARCH.md`、`HANDOFF.md`、`README.md`、`docs/CRYPTO.md`
- 测试：`tests/test_crypto.py`、`tests/test_crypto_jwt.py`、`tests/test_crypto_totp.py`、`tests/test_crypto_xor.py`、`tests/test_http_crypto.py`、`tests/test_protocol.py`、`tests/test_web.py`、`tests/js/index.js`、`tests/js/secret_clear.test.mjs`
- 核心/绑定层：`toolbox/core/model.py`、`toolbox/core/protocol.py`
- 工具：`toolbox/tools/__init__.py`、`toolbox/tools/hashing/hmac_tool.py`、`toolbox/tools/crypto/__init__.py`、`toolbox/tools/crypto/_common_passwords.py`、`toolbox/tools/crypto/_messages.py`、`toolbox/tools/crypto/pbkdf2.py`、`toolbox/tools/crypto/password_strength.py`、`toolbox/tools/crypto/token_tool.py`、`toolbox/tools/crypto/totp_tool.py`、`toolbox/tools/crypto/jwt_tool.py`、`toolbox/tools/crypto/xor_tool.py`
- Web：`toolbox/web/views.py`、`toolbox/web/static/app.js`、`toolbox/web/static/app.css`、`toolbox/web/templates/index.html`
- 双语：`toolbox/locales/zh-CN.json`、`toolbox/locales/en.json`

> 说明：`toolbox/web/server.py` **不在**本波变更清单内（C1/C2 均未改），其既有 Host/Origin、安全头、413 有界排空、`log_message` 静默等防护经本次 8841 实测继续有效（见 1.4、第 4 节）。

### 1.3 通读的权威材料

1. 审查任务书 `SECURITY_REVIEW_BRIEF.md`（含第 7 节报告结构，已逐条对齐）。
2. 权威规格 `CRYPTO_SPEC.md`（重点 B.4–B.6、C、D、E 节）。
3. 项目文档：`docs/CRYPTO.md` 全文、`ARCH.md` crypto/secret 相关章节（第 130、203、207–212、316、326、355 行等）、`HANDOFF.md` 顶部两节及 KAT 段（第 24、63 行）。
4. 源码：`toolbox/tools/crypto/` 全部 8 个 `.py`、`toolbox/core/model.py`、`toolbox/core/protocol.py`、`toolbox/core/registry.py`、`toolbox/web/views.py`、`toolbox/web/server.py`、`toolbox/web/static/app.js`、`app.css`（diff）、`templates/index.html`、`toolbox/tools/hashing/hmac_tool.py`。
5. 测试：上述 9 个测试文件全文或关键段落（含 `tests/js/secret_clear.test.mjs`）。

### 1.4 动态验证方法与复跑原始统计

**（1）双解释器全量 Python 测试（命令与原始输出）**

```text
PS> py -3 --version
Python 3.13.0
PS> py -3 -B -m unittest discover -s tests -t . -q
..............................................................................
（省略进度点）
Ran 408 tests in 7.491s

OK
```

```text
PS> python --version
Python 3.13.16
PS> python -B -m unittest discover -s tests -t . -q
Ran 408 tests in 8.136s

OK
```

两个解释器退出码均为 0；`-B` 禁止写字节码，收尾 `git status` 仍干净。

**（2）Node 前端测试**

```text
PS> node --version
v22.23.2
PS> node --test tests/js
# tests 20
# pass 20
# fail 0
# cancelled 0
# skipped 0
# todo 0
# duration_ms 91.3581
```

其中 `tests/js/secret_clear.test.mjs` 含 5 个 `test(...)`（成功清空+按钮复位、失败/网络异常保留、纯函数清空/复位、显隐委托、源码守卫）；node 套件总数 20。

**（3）crypto 相关测试方法计数（`Select-String '^\s+def test_'` 实测）**

| 文件 | 方法数 |
| --- | ---: |
| `tests/test_crypto.py` | 43 |
| `tests/test_crypto_totp.py` | 24 |
| `tests/test_crypto_jwt.py` | 26 |
| `tests/test_crypto_xor.py` | 15 |
| `tests/test_http_crypto.py` | 11 |
| 合计 | **119** |

另有 `tests/test_protocol.py` 5 个 secret 专项（第 93、99、110、115、125 行）、`tests/test_web.py` 1 个密码框渲染用例（diff 新增）。

**（4）独立探针（临时文件，已删除）**

- `%TEMP%\audit_crypto_probe.py`：113 项断言，覆盖 ① RFC 6070 全 6 向量独立预言机 + 被测交叉验证；② RFC 6238/4226 独立实现；③ jwt.io 样例独立 HMAC 验签；④ 20 个工具/模式/错误路径的假秘密扫描；⑤ otpauth URI 注入与歧义；⑥ JWT 边界矩阵（冻结 `time.time`）；⑦ PBKDF2/TOTP/XOR/强度健壮性；⑧ 127.0.0.1:**8841** 真实 HTTP 栈 21 项（响应头/CSP、413、403 Host/Origin、400 信封、端口释放）。
- `%TEMP%\audit_xor_http.py`：XOR 候选 hex 经真实 HTTP 400 回显 key 前缀的端到端复现。
- 说明：探针中部分检查名为“问题复现型”，其 `PASS` 表示“该构造被成功复现/行为符合预期”，不代表安全结论；问题本身在第 3 节定级。探针进程退出码 0（无脚本错误）。
- 探针仅绑定 `127.0.0.1:8841`，进程内 daemon 线程随脚本退出；结束后 `Get-NetTCPConnection -LocalPort 8841 -State Listen` 无记录（**8841 free**）。
- 全程未连接、未扫描 8765；仅在收尾用只读 `Get-NetTCPConnection -LocalPort 8765` / `Get-Process -Id 1888` 确认其仍为 `127.0.0.1:8765` LISTEN、`PID 1888 wslrelay`（计数 1，未受影响）。
- 规范原文仅只读访问 `https://www.rfc-editor.org/rfc/rfc6070.txt`、`rfc6238.txt`、`rfc4226.txt`（任务书允许），未做任何外网扫描。

**（5）其他机器对账（只读一行脚本）**

`COMMON_PASSWORDS` 实际 **165** 条；`zh-CN.json`/`en.json` 叶子键各 **292** 且键集合相同（parity=True）；注册表工具总数 **59**。与 `docs/CRYPTO.md:199,465,471`、`ARCH.md:3,355` 声明一致（计数类声明核对通过，唯一例外见 M2）。

---

## 2. 结论摘要

### 2.1 计数与总体结论

| 级别 | 数量 | 编号 |
| --- | ---: | --- |
| Blocker | **0** | — |
| Major | **0** | — |
| Minor | **2** | M1、M2 |
| Nit | **7** | N1–N7 |

**总体结论：PASS-WITH-NITS（可进入下一阶段）。**

- 6 个 crypto 工具的密码学原语使用正确：PBKDF2/TOTP/HOTP/JWT(HMAC)/XOR/token/强度评分均经独立预言机或 RFC 权威向量复核；未发现算法混淆、`alg=none` 接受、空签名接受、常量时间比较缺失、命令注入、越权或服务端日志/响应回显密码等 Blocker/Major 问题。
- 秘密全链路的主路径（绑定层、成功 data、错误信封、前端 DOM/localStorage/URL、安全响应头、Host/Origin、413）设计与实现一致，双解释器 408/408、Node 20/20 全绿。
- 但发现 **1 个 Minor 级秘密处理不变量缺陷（M1：XOR `invalid_utf8` 的候选字节 hex 在精心构造的密文下可等于 key 前缀，且现有“不回显”测试因 hex 编码存在盲区）**，以及 **1 个 Minor 级 KAT 覆盖/文档勘误（M2：RFC 6070 实为 6 向量，测试硬编码 5 个、文档三处误称“全部 4 组”，且 CRYPTO.md 把 NUL 向量的输入写错）**。
- 放行建议：**不阻塞进入下一阶段**，但建议合并前优先修复 M1（改动小：移除/收窄原始字节预览并补“解码 hex 后与 key 字节比对”的回归测试）并更正 M2；若团队把“错误响应不得包含可还原密钥材料”列为硬性安全门禁，则 M1 修复并回归后再放行。N1–N7 为加固/一致性/文档类建议，可排入后续迭代。

### 2.2 Blocker / Major 摘要

- **Blocker：无。**
- **Major：无。**
- Minor 摘要：
  - **M1（秘密处理 + 测试盲区）**：`toolbox/tools/crypto/xor_tool.py:134-142` 的 `candidate_hex` 预览取“恢复字节前 256 字节”。当密文前缀被构造成 `0x00` 时，恢复字节前缀等于 key 前缀，该 hex 经 HTTP 400 错误消息返回（已端到端复现）。同主体、回环、需调用方自行构造密文，无跨主体/远程利用路径，故定 Minor；但它与 `ARCH.md:212`、`docs/CRYPTO.md:441`“不含 key 明文”的明确安全声明不符，且 `tests/test_crypto_xor.py:165-177` 只用字面量 marker 扫描 JSON，无法发现 hex 编码的密钥材料。
  - **M2（KAT 覆盖 + 文档错误）**：RFC 6070 权威文本含 **6** 个向量；`tests/test_crypto.py:21-34` 硬编码 **5** 个，遗漏 c=16777216（`eefe3d61…e984`）；`docs/CRYPTO.md:114`、`ARCH.md:218`、`HANDOFF.md:63` 三处称“全部 4 组”（CRYPTO.md 同段却列出 5 个 bullet）；`docs/CRYPTO.md:119` 将 NUL 向量输入误写为 `P="password\0PASSWORD" S="salt\0SALT"`（正确为 `P="pass\0word" S="sa\0lt"`，测试 `tests/test_crypto.py:32` 正确）。

---

## 3. 逐项发现表

> 级别定义：Blocker=可直接导致密钥泄漏/认证绕过/RCE 等严重后果；Major=真实安全弱点、应在放行前修复；Minor=防御纵深/不变量/测试可信度/文档准确性问题，利用条件受限；Nit=一致性、可维护性或体验建议。

| ID | 级别 | 位置（文件:行号） | 问题 | 攻击 / 失败场景 | 修复建议 | 证据 |
| --- | --- | --- | --- | --- | --- | --- |
| **M1** | Minor | `toolbox/tools/crypto/xor_tool.py:130-143`（预览在 `:134`，`candidate_hex` 在 `:141`；模块 docstring 的“不含 key 明文”声明在 `:10-11`）；模板 `toolbox/locales/zh-CN.json:293`、`en.json:293`；声明 `ARCH.md:212`、`docs/CRYPTO.md:441`；测试盲区 `tests/test_crypto_xor.py:160-177`（断言 `:175-177`）、`:134-147`；HTTP 断言 `tests/test_http_crypto.py:446` | XOR 解码失败时把“恢复字节前 256 字节”的 hex 放进 `ToolError.details.candidate_hex` 并经 `invalid_xor_utf8` 双语模板进入 HTTP 400 响应。恢复字节 = 密文 XOR key，调用方完全控制密文；当密文前 256 字节为 `0x00` 时，恢复前缀就是 key 的 UTF-8 前缀，预览 hex 即 key 前缀的可逆编码。实现注释与文档称“候选字节是用户输入的派生字节，不含 key 明文”，该不变量对构造输入不成立 | 同用户在回环本地工具中提交 `key="K"*300`、`text="00"*256+"ff"`（hex），服务端返回 400，消息含 512 个 hex 字符 = key 前 256 字节（`4b`×256）。密码框虽遮蔽，错误结果面板/DOM 文本/手动复制可看到密钥前缀；若未来经反向代理、访问日志、错误上报或共享终端使用，密钥材料会进入这些新出口。无 CSRF（`server.py:97-110` Origin/Host 校验）、无远程触发，攻击者无法让受害者提交该构造，故无跨主体利用 | ① 首选：错误中不再返回原始恢复字节 hex，仅保留 `candidate_bytes`、`preview_bytes` 与 `UnicodeDecodeError.start` 偏移，或改为候选字节的非可逆指纹（如 SHA-256 前 16 字节）；② 若保留预览，应只取“首个非法序列附近”的小窗口，并在文档明确“派生字节由用户输入决定，可被构造为任意值（含 key 片段）”；③ 测试改为：解析 `details.candidate_hex`/HTTP 消息中的 hex 并 `bytes.fromhex` 后与 `key.encode()` 做前缀/子串比对，新增零前缀构造回归；④ 同步修正 `ARCH.md:212`、`docs/CRYPTO.md:441` 的“不含 key 明文”绝对表述 | 探针 `audit_xor_http.py` 实测：`HTTP status: 400`、`code: invalid_utf8`、`key prefix hex (512 chars) present in HTTP body: True`、`literal key string present in HTTP body: False`；注册表探针同构复现（`candidate_len=256`，`literal_in_json=False`）。现有 `test_key_never_in_outputs` 仅 `assertNotIn(KEY_MARKER, json.dumps(...))`，hex 编码使字面量扫描必然漏检 |
| **M2** | Minor | 测试 `tests/test_crypto.py:21-34`（缺向量）、`:31` 注释自称“第 6 组”；文档 `docs/CRYPTO.md:114`（“全部 4 组”，同段 `:115-119` 列 5 条）、`ARCH.md:218`、`HANDOFF.md:63`；向量输入笔误 `docs/CRYPTO.md:119` | ① RFC 6070 权威文本含 6 个测试向量，测试仅硬编码 5 个，遗漏 c=16777216/dkLen=20（期望 `eefe3d61cd4da4e4e9945b3d6ba2158c2634e984`）；② 三份文档称“全部 4 组”，与“测试实含 5 个、RFC 实含 6 个”均不符；③ `docs/CRYPTO.md:119` NUL 向量的 P/S 输入描述错误（写成 `password\0PASSWORD`/`salt\0SALT`），但其给出的 DK `56fa6aa7…e0c3` 与正确输入 `pass\0word`/`sa\0lt` 对应 | 测试可信度与文档可追溯性受损：读者按“全部”与错误输入无法复现 NUL 向量；高迭代向量（专门覆盖 c 很大的情形）无回归锁定。无代码运行风险（PBKDF2 直接用标准库 `hashlib.pbkdf2_hmac`，独立预言机验证缺失向量同样通过） | ① 在 `derive_key()` 层补 c=16777216 向量（不受工具 10M 迭代上限约束；本次独立计算约 1 秒级），或在测试/文档显式说明“因 10M 上限与耗时有意省略第 4 组”；② 将三处“全部 4 组”改为与事实一致的“RFC 6070 共 6 组，本仓硬编码 5 组（第 4 组高迭代省略/或补齐）”；③ 更正 `docs/CRYPTO.md:119` 输入为 `P="pass\0word" S="sa\0lt"` | 只读抓取 rfc-editor.org RFC 6070 原文（C.1–C.6 六组，含 `ee fe 3d 61 cd 4d a4 e4 e9 94 5b 3d 6b a2 15 8c 26 34 e9 84`）；探针读取测试源码确认 `eefe3d61cd4da4e4` **不在** `test_crypto.py`，其余 5 个前缀均在；独立 `hashlib.pbkdf2_hmac` 对 6 组全部复算一致（见第 5 节） |
| **N1** | Nit | `toolbox/tools/crypto/totp_tool.py:194`（label 拼接）、`:204-208`（query `safe=''`、label `safe=':'`，关键在 `:208`）；文档 `docs/CRYPTO.md:301` | `otpauth` URI 的 label 用 `quote(label, safe=':')`，把 issuer/account 中用户可填的冒号原样保留；`issuer="a:b"`、`account="c"` 生成路径 `/a:b:c`（两个冒号）。认证器按“第一个冒号”切分 issuer/account 时会产生标签解析歧义（显示 issuer 变成 `a`、account 变成 `b:c`）。**查询参数无注入**：`& # ? = %`、制表/换行等控制字符均被百分号编码，`/` 也因 `safe` 覆盖默认值 `'/'` 而编码为 `%2F`（实测 `/a%2Fb:c`），`parse_qs` 解析出的 query 键恰为 `secret/issuer/algorithm/digits/period` | 用户在本机生成带冒号 issuer/account 的 URI 并扫码时，认证器展示的发行方/账号可能与预期不一致；不涉及密钥泄漏或参数注入，且为用户自填自扫 | 对 issuer、account **分别** `quote(x, safe='')` 后再用字面 `:` 连接：`f"{quote(issuer or '', safe='')}:{quote(account or '', safe='')}"`，缺省 label 仍为 `toolbox`；补一条含 `:`/`/`/`&` 的 URI 解析回归 | 探针实测 URI：`otpauth://totp/a%26b%3Dc%23d%3Fe%25f:g%2Fh%5Ci%09j%0Ak:u%26v%3Dw%23x%3Fy%25z:q%2Fr?secret=...&issuer=...`；`urlparse.path == '/a:b:c'`；query 键集合精确匹配；issuer 可往返 |
| **N2** | Nit | `toolbox/tools/crypto/totp_tool.py:63-67`（`code` 为 `string`）；前端仅清密码框 `toolbox/web/static/app.js:149-157`（选择器 `input[type=password]`）、调用点 `:287` | TOTP/HOTP 验证码参数 `code` 是普通文本控件（非 secret），提交成功后也不清空，6–8 位一次性口令在表单/DOM 中停留至下次操作 | 共享屏幕/录屏/截图时，30 秒有效的动态码可见；风险窗口短、本地单用户，且权威规格 B.4 明确将 `code` 定为 `string`，故仅为加固建议 | 可选：将 `code` 标记为 `secret`（自动获得密码框/显隐/成功清空），或在 `totp_verify` 成功后单独清空该输入；若保留现状，建议在文档说明该字段不属长期秘密 | 代码与规格一致；探针验证 `code` 格式校验严格（`123/123456789/abcdef/"12 3456"` 均 `invalid_totp_code`），8 位码在 `digits=6` 下不匹配（`valid:false`，无截断绕过） |
| **N3** | Nit | `toolbox/web/static/app.js:159-167`（`data.ok === true` 即清空）、`:287`；业务失败为 HTTP 200 信封：`toolbox/tools/crypto/pbkdf2.py:188`（`match=false`）、`jwt_tool.py:260-261`（`bad_signature`）、`totp_tool.py:292-308`（`valid=false`） | 前端按 **HTTP 信封** `ok:true` 清空密码框；而“密码错误/签名错误/动态码不匹配”在产品语义上是业务失败，但其信封仍是 `{ok:true,result:{match=false 或 valid=false}}`，因此这些场景下密码/密钥框也会被清空，与 `docs/CRYPTO.md`/`ARCH.md:316`“失败保留以便修正”的直觉表述存在语义偏差 | 用户在 PBKDF2 verify 输错密码、JWT 验签错密钥、TOTP 输错码后，需重新输入长密码/密钥才能重试，体验受损。安全方向是“清空”（减少驻留），不构成泄漏；且严格符合任务书“仅 `ok:true` 后清空，失败/网络异常保留”的字面门禁（此处“失败”指 `ok:false` 信封与网络异常，探针与 node 测试均覆盖该分支） | 二选一：① 文档明确“‘执行成功’指工具正常返回（含 `match/valid=false` 的业务结果），此时即清空；仅工具级错误信封/网络异常保留”；② 若希望错密码时保留以便修正，可在 `data.result` 业务失败且字段为 secret 时跳过清空（但会略微增加秘密在 DOM 的驻留，需权衡，不建议为体验牺牲清空策略） | `app.js:162` 条件为 `data.ok === true`；`showResponse` 在 `:129-133` 以 `data.ok` 切换错误样式与复制/下载按钮；node 用例 `ok:false and network-error envelopes retain secret inputs` 锁定信封级行为 |
| **N4** | Nit | `toolbox/tools/crypto/pbkdf2.py:35`（`_HEX_RE = ^[0-9a-fA-F]*$` 允许空串）、`:100-107`（`_parse_hex_salt("")` 返回 `b""`）；默认随机盐 `:101-102`、常量 `:29` | hash 模式显式传 `salt=""`（空字符串，区别于省略/`None`）会被接受为**空盐**并正常派生、写入自描述串且可 verify 往返 | 用户误以为“留空=随机盐”而显式传空串时，得到无盐的确定性派生（相同密码+空盐可预计算），削弱抗彩虹表能力；默认路径（省略 salt）不受影响，仍为 `secrets.token_bytes(16)` | 将空字符串与 `None` 同等视为“未提供”并生成随机盐，或直接报 `invalid_salt`；在参数 label/help 注明“省略或空串均随机” | 探针实测：`salt=""` → `ok=True`，返回 `stored` 且 verify `match=True`；`DEFAULT_SALT_BYTES=16`（`:29`），省略路径正确 |
| **N5** | Nit | `toolbox/tools/crypto/xor_tool.py:95-102`（正则 `:28`、补填充 `:98`、`validate=True` 解码 `:100`） | base64 解析在“严格字符集 + 自动补齐”之外，还会**静默修补长度为 3 且带 1 个 `=` 的畸形填充**：实测 `"AB="`（规范应为 `"AB=="`）被补成 `"AB=="` 后接受（`ok=True`）；而 `"AAAA="`、`"A==="`、`"!!!"` 被拒 | 仅影响教学用 XOR 密文解析的宽容度，无安全决策、无认证；与任务书“base64 严格解析”和 `ARCH.md:212`“严格解析”的口径有细微出入，可能掩盖调用方编码错误 | 先校验 `len(text) % 4 == 0` 且 `=` 仅出现在末尾、填充数与长度匹配，再解码；或在文档明确“容忍省略填充，但不接受错误填充”，并补 `"AB="` 拒绝用例 | 探针输入矩阵：`"AAAA="→invalid_base64`、`"AB="→ok=True`、`"A==="→invalid_base64`、`"!!!"→invalid_base64`、`"AAAA"→ok=True`（合法无填充） |
| **N6** | Nit | `toolbox/tools/crypto/jwt_tool.py:104-108`（`_finite_float` 仅作用于 JSON 浮点）、`:150-155`（`_is_number` 接受任意大 int）、`:268-284`（时间声明比较与 `OverflowError` 兜底） | JSON 整数型 `exp/nbf/iat` 不做有限/范围校验（`1e999` 这类浮点会被 `_finite_float` 拒绝为 `invalid_jwt_json`，但 `10**400` 这样的整数字面量被正常解析）。实测 `exp=10**400` 被当作“极远未来过期时间”返回 `valid:true`；`iat=10**400` 因 `int - float` 转 float 溢出被 `:282` 捕获为 `invalid_claim` | 语义不一致：超大整数 exp 表示“永不过期”，虽无 500/DoS（400 位整数比较廉价，HTTP body 又有 1 MiB 上限），但与“时间声明必须是有限数字”的严谨预期不符；极端情况下可能让调用方误判令牌有效期 | 对 `exp/nbf/iat` 增加合理整数范围（如 `0 ≤ x ≤ 10^12` 秒，覆盖到公元数千年级），越界返回 `invalid_claim`；或在文档说明超大整数按远期时间处理 | 冻结 `time.time=1_000_000` 的探针：`exp=10**400` → `valid:true,reason:null`；`iat=10**400` → `valid:false,reason:invalid_claim`；`exp=1e999`（浮点）在 JSON 解析阶段即 `invalid_jwt_json` |
| **N7** | Nit | `toolbox/tools/crypto/jwt_tool.py:235-249`（verify 以 `header.alg` 为白名单与签名算法来源，入参 `algorithm` 未参与比对）；参数标签 `:65-69` 已注明“sign 模式”，文档 `docs/CRYPTO.md:383` 已说明 | verify 模式传入的 `algorithm`（默认 HS256）不与令牌头 `alg` 比较；例如头为 HS512 且签名合法的令牌，用默认 `algorithm=HS256` 调 verify 仍 `valid:true`（实际按 HS512 验签） | 无算法混淆绕过：所有接受算法均为 HMAC 族、共用同一对称密钥，RS/ES/PS 与 `none` 全在白名单外（`:244-248`），不存在 RS256→HS256 公钥混淆路径。仅为“调用方想固定算法时无法强制”的纵深防御/易误解点 | 若显式传入 `algorithm` 且与 `header.alg` 不同，返回 `unsupported_algorithm`/`invalid_claim`；或在 verify 参数 label/帮助中更醒目写明“以令牌头为准” | 探针与 `tests/test_crypto_jwt.py` 均覆盖 HS256/384/512 自签自验；`_DIGESTS` 仅含三个 HMAC（`:32-39`），白名单外一律结构化拒绝 |

---

## 4. 五大类清单核对表

> 结论口径：**PASS** = 有行号/命令证据支持且未发现不符合项；**PASS（带 N/M）** = 主要求满足但有表 3 所列保留项；**FAIL（M1）** = 该子项存在已确认的 Minor 不符合。

### 4.1 类别一：秘密全链路泄漏（最高优先）——**FAIL（仅 M1 一个 Minor 不符合；其余全部 PASS）**

| 检查子项 | 结论 | 证据（文件:行号 / 命令） |
| --- | --- | --- |
| 绑定层 `secret` 保留空格/首尾字符 | PASS | `toolbox/core/protocol.py:11-14` 对 `secret` 与 string/text 同走原样返回（不 strip）；`tests/test_protocol.py:93-97` 断言 `"  p a s s  "` 原样回显并传入工具 |
| 空串走 required；纯空格保留 | PASS | `protocol.py:69-70` 仅 `value is None or value == ""` 判空；`tests/test_protocol.py:99-108`（`""`/`None`→`required`，`"   "` 保留） |
| 非字符串 → `invalid_text` | PASS | `protocol.py:11-14`（`isinstance(value, str)` 否则 `invalid_text`）；`tests/test_protocol.py:110-113`（`12345` 被拒）；bool 同样非 str |
| 不可带 choices；enum 与 choices 互斥 | PASS | `protocol.py:42-43`：`(param.type == "enum") != bool(param.choices)` 即 `ValueError`，secret+choices 与 enum 无 choices 均在注册期拒绝；`tests/test_protocol.py:125-136` 用 `assertRaises(ValueError)` 锁定；`tests/test_http_crypto.py:257-284` 校验元数据 `type=="secret"`、`choices==[]` |
| 错误 details / 异常消息不回显 secret | **FAIL（M1）** | 注册表层 `registry.py:80-81` 仅返回 `failure(error, lang)`；`protocol.py:75-77` 的 HTTP 信封**只序列化 `code` 与 `message`**，`details` 仅用于 `.format()` 填充模板、不单独输出。逐模板审查：`error.invalid_salt`（`zh-CN.json:270`/`en.json:270`）**不含 `{salt}` 占位符**（即使 details 带 salt 也不渲染，salt 本身非秘密）；`invalid_base32_secret` 仅 `length`（`zh-CN.json:283`、`totp_tool.py:113-133`）；`invalid_prefix` 仅 `{field}`（`zh-CN.json:274`、`token_tool.py:60-62` 不带非法前缀值）；`unsupported_algorithm` 仅非秘密的头 `alg`（`jwt_tool.py:244-248`）；**唯一例外是 XOR `invalid_xor_utf8` 的 `candidate_hex`，见 M1**（`zh-CN.json:293`、`xor_tool.py:134-142`）。`print(` 在 `toolbox/tools/crypto/*.py` 0 命中；无 logging/文件写入 |
| 6 工具成功 data / warnings / rules / suggestions 不回显秘密原文 | PASS（XOR 错误预览见 M1） | 20 个工具×模式×错误路径的假秘密扫描（`Review-Only-Secret-123!`/`Review-Jwt-Secret-456!`/`Review-Xor-Key-789!`）对 `json.dumps(result, ensure_ascii=False)` 0 命中（探针）；`password_strength.py:216-284` rules 只给 code/长度/位置/类型，`:286-300` suggestions 只给类别；探针用独特口令 `Zx9#mQ2!vL7pR` 与弱口令 `aaa1234` 验证规则/建议 JSON 不含原文；PBKDF2 警告仅含迭代数（`pbkdf2.py:135-146`）；TOTP verify 不返回 secret/URI（`totp_tool.py:296-308`，`tests/test_http_crypto.py:308-313`）；JWT 成功/失败响应不含 secret（`tests/test_crypto_jwt.py:353-375`，7 个用例字面量扫描）；TOTP generate 返回新生成 secret/otpauth 是规格允许的唯一例外（`totp_tool.py:249,257`） |
| 前端密码框 `type=password` + `autocomplete="off"` + 无 `value` | PASS | `views.py:38-51`：secret 分支固定渲染 `<input type="password" {attrs} autocomplete="off">`，不拼接 `value`（`:52` 的默认值分支仅用于非 secret）；`tests/test_web.py` diff 新增用例断言 6 个密码框、`autocomplete="off"`、无 `value=`、6 个 `data-toggle-secret` 与双语文案；8841 实测 `6 password inputs`、所有标签满足条件、HTML 无 `http(s)://` 外链 |
| 显隐按钮无内联事件、不入 args | PASS | 按钮为 `type="button"` 且无 `name`（`views.py:46-49`）；事件在 `app.js:169-183` 文档级委托（`closest("button[data-toggle-secret]")`），无 `onclick`；提交循环 `app.js:262-269` 跳过无 `name` 与 `button/submit` 类型，按钮不会进入 `args`；`index.html` 无内联 script/handler（仅两个 `defer` 外链脚本，`:9-10`） |
| 仅 `ok:true` 后清空当前表单密码框；失败/网络异常保留 | PASS（语义见 N3） | `app.js:149-167`、调用点 `:287`（`showResponse` 之后）；`catch` 分支 `:289-292` 不调用清空；切换工具 `form.reset()` 后 `clearSecretInputs(form)`（`:228-229`）；清空范围为当前 `active` fieldset（`:287` 传 `active`）；node 5 用例锁定成功清空/失败保留/源码守卫 |
| secret 不进 localStorage/sessionStorage/URL query/history/dataset/DOM 文本/console/错误上报 | PASS | `app.js` 中 `localStorage` 仅语言/主题偏好（`:32,40`，键为语言/主题，node 源码守卫断言无 `sessionStorage` 且记忆键不含 password/secret/token）；URL 仅 `?lang=`（`:276`，语言值服务端白名单校验 `server.py:187-191`）；`location.hash` 仅存工具 id（`:223,238`）；全部 `dataset.*` 写入均为主题/搜索/折叠/工具 id/组/静态 i18n 文案（`:54,99,106-111,128,144,180,194-218,224,244-245,273,279,291`），无字段值；`console.*` 在 `app.js` 0 命中；无错误上报/外链；`window.ToolboxSecrets` 仅导出 3 个函数（`app.js:186-188`），不含任何值 |
| 服务端不记录请求体/args；query 不含 secret；错误信封不回显 args | PASS | `server.py:85-86` `log_message` 直接 `return`（访问日志静默，无任何请求行/体落盘）；secret 仅在 POST JSON body（`app.js:276-280`），query 只有 lang；`server.py:178-182` 成功返回 `{ok,result}`、失败返回 `outcome`（即 `failure()` 的 code/message 信封），无 args 字段；8841 未知工具用例 `MARK.encode() not in raw and b"args" not in raw` 通过 |
| 安全响应头（CSP 逐字、Referrer/X-Frame/nosniff/no-store）对含密码 POST 生效 | PASS | `server.py:214-229` 对所有响应（含 POST 400/413）统一加 `Cache-Control: no-store`、`X-Content-Type-Options: nosniff`、`Referrer-Policy: no-referrer`、`X-Frame-Options: DENY` 与逐字 CSP `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`（无 `object-src`，回退 default-src）；8841 实测 GET 200 与 alg=none 的 POST 400 均带 CSP 与 no-store；`Server` 头固定 `Toolbox`（`server.py:88-91`，Phase1 已审，本波未改） |

### 4.2 类别二：密码学正确性——**PASS（带 N1、N5、N6、N7 提示；KAT 见第 5 节）**

| 子项 | 结论 | 证据 |
| --- | --- | --- |
| PBKDF2 算法白名单 / 迭代与 dklen 边界 / 资源防御 | PASS | `pbkdf2.py:32-34` 白名单 sha1/256/512；`MIN_ITERATIONS=1000`、`MAX_ITERATIONS=10_000_000`（`:24-25`）、`MIN_DKLEN=16`/`MAX_DKLEN=128`（`:27-28`），hash 路径 `:118-123`、verify 路径 `:181-183` 双校验；自描述串正则把迭代段限 1–8 位数字（`:38-40`，注释说明规避 Python 3.11+ 超长 int 位数限制），探针 5000 位迭代串返回 `invalid_pbkdf2_format`、超长 dklen/畸形 hex 均结构化拒绝；正则无嵌套量词、无回溯灾难 |
| PBKDF2 盐与比较 | PASS（空盐见 N4） | 缺省 `secrets.token_bytes(16)`（`:29,101-102`），verify 用自描述串内盐（`:176`）不重新随机；`hmac.compare_digest` 比较派生密钥（`:188`）；错密码为 HTTP 200 `ok:true,data.match=false`（探针与 `tests/test_crypto.py`、`test_http_crypto.py:102-115`）；弱迭代仅警告不报错（`<100000`，`:32,135-146`，探针验证 99999 有警告/100000 无） |
| TOTP/HOTP RFC 6238/4226 | PASS | 时间步 `now//period`（`totp_tool.py:271`）、大端 8 字节计数器 `struct.pack(">Q", counter)`（`:167`）、RFC 4226 动态截断（`:165-189`）、前导零 `zfill`；独立预言机 6+10 向量全部一致（第 5 节）；窗口 `±window`（默认 1、0–5）循环并 `compare_digest`（`:285-294`），`matched_step` 语义明确（`:293,299`）；负步/超 uint64 步跳过防 `struct.error`（`:287-290`，探针 `2^64-1`+window=1 返回 `valid:false` 无 500） |
| Base32 严格解码 | PASS | `totp_tool.py:110-133`：大写化、字符集 `^[A-Z2-7=]+$`（`:50`）、填充位置/长度校验、`b32decode(casefold=True)` 后再编码做规范位比对（拒绝非规范尾位）；失败 details 仅长度（`:113-133`）；`tests/test_crypto_totp.py` 覆盖非法字符/填充/规范位 |
| otpauth URI 编码 | PASS（冒号歧义 N1） | query 键值均 `quote(safe='')`（`totp_tool.py:204-205`），`& # ? = %` 与控制字符无参数注入（探针）；label 仅冒号处理见 N1 |
| TOTP 重放风险明示 | PASS | `totp_tool.py:306` 始终带 `replay_protection` 双语对象（`stateless:true,replay_protection:false`）；`ARCH.md:210`、`docs/CRYPTO.md`、README 均声明无状态不能防重放、需调用方记录时间步 |
| JWT 算法白名单 / 拒绝 none 与非对称 / 绝不接受空签名 | PASS | `jwt_tool.py:32-39` 仅 HS256/384/512；`:244-248` 白名单外（含 `none/None/NONE/nOnE/"none "`、`RS256/RS384/ES256/PS256`、缺失 alg）一律 `unsupported_algorithm` 且为 400 工具错误；空签名段在 alg 合法时于 `:252-255` 解码失败 → `invalid_jwt_segment`（400），探针确认不被接受；`alg=none` 因先过算法检查返回 `unsupported_algorithm`（HTTP 400 实测） |
| JWT 签名计算与常量时间比较 | PASS | 对**原始前两段** `f"{parts[0]}.{parts[1]}"` 的 ASCII 字节计算（`jwt_tool.py:251-259`），不重新序列化；`hmac.compare_digest(provided, expected)`（`:260`）；签名错误为 HTTP 200 `valid:false,reason=bad_signature`（`:261`，探针+测试）；签名段 base64url 规范校验（`:86-97`，拒绝非规范尾位） |
| JWT 声明类型与 leeway 边界 | PASS（超大整数 N6） | 类型循环 `:263-266`（bool 被 `_is_number` 排除，`:150-155`）；未来 iat 超容差 `:269-273`；exp 过期 `now >= exp+leeway`（`:276`，等于边界判过期，冻结时间探针验证 `exp=now` leeway0 与 `exp=now-30,leeway=30` 均 expired）；nbf `now < nbf-leeway`（`:280`，等于边界有效）；`verify_exp=false` 仅跳过 exp，nbf/iat 仍校验（探针）；`OverflowError/TypeError/ValueError` 收敛为 `invalid_claim`（`:282-284`）；leeway 严格 int 且 0–3600（`:237-238`，bool 因 `type(...) is not int` 被拒） |
| JWT 畸形输入映射与 payload 警告 | PASS | 段数 ≠3 → `invalid_jwt`（`:130-133`）；base64/JSON 畸形 → `invalid_jwt_segment`/`invalid_jwt_json`（`:134-140,111-122`）；JSON 常量 `NaN/Infinity` 与非有限浮点拒绝（`:100-108`，探针）；sign payload 必须 JSON 对象、紧凑序列化、保序（`:184-200`，数组/标量/null/坏 JSON 全部 `invalid_jwt_json`，探针）；token 超 1 MiB → `jwt_input_too_large`（`:128-129`，探针）；decode 始终带 `unsigned_token` 警告（`:158-177`），文档明示 payload 仅 Base64 非加密 |
| XOR 教学定位、限制与严格解析 | PASS（N4 同类空值、N5 填充宽容、M1 预览） | 成功响应始终带 `insecure_xor` 双语警告（`xor_tool.py:105-123` 等，`secure:false,authentication:false`）；key ≤4096（`:24,71-75`）、text ≤1,048,576；hex 正则偶数长度（`:88-94`）、base64 字符集+`validate=True`（`:96-102`）；严格 UTF-8 失败 `invalid_utf8`（`:131-143`）；全仓无任何把 XOR 用于安全决策（哈希/校验/认证）的路径（仅 `crypto/xor_tool.py` 自身） |
| token CSPRNG / PIN / 前缀 | PASS | 全部随机来自 `secrets`（`token_tool.py:7,74,89-92`）；PIN `secrets.randbelow(10**digits)` + `zfill`（`:73-74`）保前导零，位数 4–12（`:70-72`）；字节长度 8–128；前缀白名单 `^[A-Za-z0-9_-]{1,16}$`（`:28,57-63`），非法前缀错误不带入值（`:62` 无 details，模板 `zh-CN.json:274` 仅 `{field}`）；默认 api_key 前缀 `sk-` |
| password_strength 评分/熵/溢出/NaN | PASS | 字符类池 `P`、`entropy=L*log2(P)`，`P=0` 时熵 0.0 无除零（`password_strength.py:367-368`）；`_finite_exp2` 先比 `log2(sys.float_info.max)` 再 `exp`，超界返回 `None`（`:165-168`）；猜测次数先算 log2（`:196-200`）；返回值经注册表 `valid_result` 与 `json.dumps(allow_nan=False)` 双重约束（`registry.py:78`、`protocol.py:80+`）；探针 20 万字符 `a` 与 1000 个 emoji（单字符类池=1）均正常返回且严格 JSON 可序列化 |

### 4.3 类别三：注入与健壮性——**PASS（带 N5、N6）**

| 子项 | 结论 | 证据 |
| --- | --- | --- |
| 无危险执行/文件/网络 API | PASS | 对 `toolbox/tools/crypto/` grep 危险调用（`subprocess`、`os.system`、`eval(`、`exec(`、`pickle`、`compile(`、`__import__`、`urllib.request`、`socket`、`requests`、`http.client`、`open(`，正则以竖线交替）：仅命中 9 处 `re.compile`（正则编译，非内置 `compile`），无任何命令执行、反序列化、文件或网络访问；TOTP 仅 `urllib.parse.quote`（纯字符串编码） |
| 输入类型/范围/长度/枚举闭环 | PASS | 绑定层 `protocol.py:10-36` 类型转换（int 严格 `type is int` 拒 bool、bool 字符串白名单、enum 白名单）；各工具 `_validate_*` 二次校验；探针构造超大 int、超长字符串（20 万字符）、非法 Unicode（`fffe`/`bebf`）、NUL 字节（RFC 向量）、代理/多字节（emoji）、畸形 JSON、超长 token 等，均得到结构化 `ToolError`（HTTP 400）或正常结果，无未捕获异常导致的 500（HTTP 实测 413/400/403/404 均为结构化信封） |
| HTTP body 限制与 413 有界排空未被绕过 | PASS | `server.py:136-159`：Content-Length 必须唯一且为纯数字、拒 `Transfer-Encoding`、>10 位长度先拦、`MAX_BODY=1 MiB`，超限先 `_drain_oversized_body`（上限 `DRAIN_LIMIT=MAX_BODY+256KiB`，`:18`，64 KiB 分块，`:112-134`）再 413 并关连接；8841 发送约 1.10 MB body 实测 **413**；新工具全部走同一 `/api/run` 入口（`server.py:194-196`），无新端点 |
| Host/Origin 校验覆盖所有方法与新工具 | PASS | `server.py:97-110`：Host 必须唯一且在本机地址/`server.host`/`localhost` 白名单（`_authority` 归一化端口），Origin 缺省放行（同源 GET/导航）否则必须恰为 `http://<host>`；`_dispatch` 在路由前统一调用（`:192-193`）；8841 裸 socket 实测恶意 Host `evil.example:8841` → **403**、恶意 `Origin: http://evil.example` → **403**、合法同源 Origin → 非 403 |
| 错误信封与既有契约一致 | PASS | `server.py:178-182`：未知工具 404、internal_error/invalid_result 500，其余工具错误按 400；成功 200 `{ok:true,result}`；`registry.py:71-84` 对 `ToolError`/`Exception`/`SystemExit`/非法结果分别返回 `failure()` 或 `internal_error`/`invalid_result`，不向外抛栈；8841 未知工具 `nope.tool` → 404 且响应体无 `args`/假秘密 |

### 4.4 类别四：测试可信度——**PASS（带 M2 与 M1 测试盲区）**

| 子项 | 结论 | 证据 |
| --- | --- | --- |
| KAT 来自权威规范且硬编码值正确 | PASS（覆盖缺口 M2） | RFC 6070/6238/4226 与 jwt.io 样例的硬编码值经独立预言机与 rfc-editor 原文双向核对（第 5 节）；`tests/test_crypto.py:19-40` 注释明确记录“简报向量有误、以 RFC 原文为准”，与本次抓取一致（任务书所给首组串确为错误/残缺，实现采用的 `0c60c80f…37a6` 与 RFC 一致） |
| 关键安全分支为非恒真断言 | PASS | 抽查：`alg=none` 五种变体+RS/ES/PS 断言 `unsupported_algorithm`（`test_crypto_jwt.py`）；空签名、坏签名 `valid:false`、过期/未生效/非法 claim reason 矩阵均有断言；PBKDF2 错密码 `match is False`；TOTP 窗口边界与 uint64；XOR `bebf` 字节与预览长度；HTTP 层断言状态码+响应体（`test_http_crypto.py`，非仅调函数）；secret 控件数量/无 value/双语文案；`test_protocol.py` 注册期 ValueError 用 `assertRaises` |
| HTTP 集成测试真实起服务 | PASS | `tests/test_http_crypto.py` 使用 `http.client.HTTPConnection` 连接 `ToolboxServer`（端口 0/临时端口）真实收发，覆盖 GET `/`、`/api/tools`、POST `/api/run`、400/200 与 HTML 渲染；本次 8841 独立实测与其结论一致 |
| 前端 node 测试 DOM 桩风险 | PASS（限制说明） | `tests/js/secret_clear.test.mjs` 在 `node:vm` + 手写 DOM 桩中测试纯函数与事件委托，桩的 `querySelector` 每次返回新对象、`closest` 多为 null，**不能**验证真实浏览器选择器与 DOM 结构接线；但真实 HTML 结构/`name`/`data-*`/计数由 `tests/test_web.py` 与 `tests/test_http_crypto.py:182-194,450-458` 经真实 HTTP 断言，且 `tests/test_js_assets.py` 在有 node 时运行整套 node 测试。残余风险：桩与真实 DOM 行为差异（如 `fieldset.elements` 集合、`form.reset()` 对 password 的影响）无浏览器 E2E 锁定；本次以代码走查 + HTTP HTML 断言补偿，未发现缺陷 |
| 双解释器 + node 全量复跑 | PASS | 见 1.4：408/408 OK（Python 3.13.0 与 3.13.16）、node 20/20；与 `docs/CRYPTO.md:471`、`ARCH.md:355`、`HANDOFF.md:24` 声明的 408/20 一致 |
| 测试本身缺陷 | **M2 + M1 盲区** | ① RFC 6070 少第 4 组且文档计数错误（M2）；② XOR 不回显测试为字面量扫描，无法发现 hex 编码的 key 字节（M1）；③ 其余断言未发现恒真/错期望。`tests/test_crypto.py:104-117` 仅对长口令 c=4096 向量走注册表，c=4096/dk20 与 NUL 等在 `derive_key` 层循环验证（`:89-95`），覆盖策略合理（迭代下限导致 c=1/2 无法走注册表，注释已说明） |

### 4.5 类别五：合规与文档——**PASS（带 M2、N1）**

| 子项 | 结论 | 证据 |
| --- | --- | --- |
| 仅标准库 / 离线 | PASS | crypto 8 个模块 import 仅 `hashlib/hmac/secrets/base64/struct/json/math/time/re/urllib.parse/string/dataclasses/typing/__future__`（grep 与逐文件阅读）；无第三方包、无网络调用；README/CRYPTO.md 声明离线 |
| 双语 parity / choice 键齐全 | PASS | 实测 zh/en 各 292 叶子键、键集合相同；`tests/test_i18n.py` parity（含占位符）在 408 全量中通过；新增错误码 `invalid_*`/`unsupported_algorithm`/`jwt_input_too_large`/`invalid_xor_utf8` 等在两份 JSON 成对存在（如 `zh-CN.json:270,274,283,293` 与 `en.json` 同行号）；TOTP `digits` 刻意用 int 而非 enum（避免占用全局 `choice.8`），文档 `docs/CRYPTO.md:270`（digits 行，偏差说明见 §6.7）、`ARCH.md:210` 说明 |
| Python 3.10 兼容 | PASS（静态扫描，未在 3.10 实跑——“未能验证”运行时部分） | 新文件均含 `from __future__ import annotations`（实测行号：`jwt_tool.py:16`、`totp_tool.py:15`、`pbkdf2.py:11`、`xor_tool.py:14`、`token_tool.py:11`、`password_strength.py:20`、`_messages.py:12`、`_common_passwords.py:8`），PEP 604 注解为字符串；`model.py:6` 的 `str／int／bool` 联合注解为运行时表达式但 PEP 604 在 3.10 已支持；grep `datetime.UTC`、`tomllib`、`ExceptionGroup`、`TaskGroup` 在 `toolbox/tools/crypto`、`core`、`web` **0 命中**；未使用 3.11+ 独有 API（`base64.b32decode(casefold=)`、`math.log2`、`secrets` 均为老 API）。**未能验证**：本机仅有 Python 3.13.0/3.13.16，未在 3.10 解释器实跑；结论为静态兼容判断 |
| 文档安全声明与实现一致（不夸大） | PASS（M1/M2 两处不一致） | `docs/CRYPTO.md` 明确：PBKDF2 迭代建议与弱迭代警告、强度为理论熵上界（`:240` 附近示例、`ARCH.md:208`）、XOR 教学不安全（`:441-449`）、TOTP 无状态不防重放、JWT payload 非加密且仅 HMAC（`:383,398,414-416`）、native AES/RSA 路线未实现（`:496`）；README 隐私节区分 `encoding.jwt`（只解码）与 `crypto.jwt`（HMAC 验签），未夸大。**不一致**：M1 的“不含 key 明文”绝对表述（`ARCH.md:212`、`docs/CRYPTO.md:441`）、M2 的“全部 4 组”与 NUL 输入笔误（`docs/CRYPTO.md:114,119`、`ARCH.md:218`、`HANDOFF.md:63`）；N1 的冒号编码边界未文档化 |
| 范围外既有问题 | 未发现需在本报告展开项 | `server.py`、`encoding.jwt` 等 Phase1 代码本波未改；`audit/phase1-*.md` 已有历史报告，本次未重复审计其未改动部分 |

---

## 5. KAT 独立复核记录

### 5.1 方法与独立性

- **预言机不使用被测函数**：临时探针自行用标准库 `hashlib.pbkdf2_hmac`、`hmac.new`+`hashlib.sha1`+`struct.pack(">Q", counter)` 与 RFC 4226 动态截断公式、`base64.urlsafe_b64encode` 实现独立参考实现；期望值在探针中按 **rfc-editor.org 只读抓取的 RFC 原文**转录，再与 ① 独立预言机输出、② 被测注册表/模块输出三方比对。
- 抓取来源（只读，任务书允许）：
  - RFC 6070 <https://www.rfc-editor.org/rfc/rfc6070.txt>
  - RFC 6238 <https://www.rfc-editor.org/rfc/rfc6238.txt>
  - RFC 4226 <https://www.rfc-editor.org/rfc/rfc4226.txt>
- 被测交叉验证走真实注册表 `build_registry().run(...)`（c=4096 等在允许范围的向量）或模块级 `derive_key()`（c=1/2 低于工具 1000 下限，以及 c=16777216 超 10M 上限的缺失向量补算）。

### 5.2 PBKDF2-HMAC-SHA1（RFC 6070）——独立预言机 6/6 与 RFC 一致；被测硬编码 5/6

| # | P / S / c / dkLen | RFC 期望 DK（节选/全量） | 独立预言机 | 被测 |
| --- | --- | --- | --- | --- |
| 1 | `password` / `salt` / 1 / 20 | `0c60c80f961f0e71f3a9b524af6012062fe037a6` | ✅ | ✅ `derive_key`（`test_crypto.py:22-23`） |
| 2 | `password` / `salt` / 2 / 20 | `ea6c014dc72d6f8ccd1ed92ace1d41f0d8de8957` | ✅ | ✅ `derive_key`（`:24-25`） |
| 3 | `password` / `salt` / 4096 / 20 | `4b007901b765489abead49d926f721d065a429c1` | ✅ | ✅ `derive_key`（`:26-27`） |
| 4 | `password` / `salt` / **16777216** / 20 | `eefe3d61cd4da4e4e9945b3d6ba2158c2634e984` | ✅（本次补算） | ⚠️ **测试未硬编码**（M2）；`derive_key` 补算一致 |
| 5 | `passwordPASSWORDpassword` / `saltSALTsaltSALTsaltSALTsaltSALTsalt` / 4096 / 25 | `3d2eec4fe41c849b80c8d83662c0e44a8b291a964cf2f07038` | ✅ | ✅ 注册表端到端（`test_crypto.py:104-117`）+ `derive_key` |
| 6 | `pass\0word` / `sa\0lt` / 4096 / 16 | `56fa6aa75548099dcc37d7f03425e0c3` | ✅（含 NUL 字节） | ✅ `derive_key`（`:31-33`） |

- 另核对 PBKDF2-HMAC-SHA256 公开向量 `password/salt/c=1/dkLen=32 → 120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b`（`test_crypto.py:37-40`）：独立 `hashlib.pbkdf2_hmac("sha256",...)` 一致，被测一致。
- 任务书/简报曾给出的首组串 `0c60c9807f04…d2b8a?` 与 RFC 不符（残缺/错误）；实现采用 RFC 正确值，本次复核确认实现正确。

### 5.3 TOTP（RFC 6238 Appendix B，SHA1/8 位，secret ASCII `12345678901234567890` → Base32 `GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ`，X=30，T0=0）

| Unix 时间 | RFC 6238 TOTP | 独立预言机 | 被测 `totp_generate` |
| ---: | --- | --- | --- |
| 59 | `94287082` | ✅ | ✅ |
| 1111111109 | `07081804` | ✅ | ✅ |
| 1111111111 | `14050471` | ✅ | ✅ |
| 1234567890 | `89005924` | ✅ | ✅ |
| 2000000000 | `69279037` | ✅ | ✅ |
| 20000000000 | `65353130` | ✅ | ✅ |

6/6 一致（含前导零向量 `07081804`）。RFC 6238 同表的 SHA256/SHA512 8 位向量（如 t=59 `46119246`/`90693936`）**未硬编码**，实现对 SHA256/512 仅做自签自验往返；规格 B.4 仅要求 SHA1 六向量，记为可选增强（非缺陷）。

### 5.4 HOTP（RFC 4226 Appendix D，counter 0–9，6 位）

`755224, 287082, 359152, 969429, 338314, 254676, 287922, 162583, 399871, 520489`：独立预言机 10/10 一致，被测 `hotp_generate` 10/10 一致（`tests/test_crypto_totp.py` 硬编码同值）。动态截断偏移取 HMAC 末字节低 4 位、`0x7f` 掩码取 31 位整数的实现与 RFC 一致（独立实现同法复算）。

### 5.5 JWT（jwt.io 公开 HS256 样例）

- 令牌（公开样例，secret `your-256-bit-secret`）：
  `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIiwibmFtZSI6IkpvaG4gRG9lIiwiaWF0IjoxNTE2MjM5MDIyfQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c`
- 独立预言机：对 `header.payload` 原始 ASCII 字节做 `hmac.new(b"your-256-bit-secret", ..., sha256)` 并 base64url 去填充，得到 `SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c`，与第三段**逐字符一致**；被测 `crypto.jwt verify`（`verify_exp=false` 以忽略 2017 年 iat/无 exp 的时间因素）返回 `valid:true, algorithm:HS256`。
- 另用独立构造验证：`alg=none`（空签名）、`RS256/ES256/PS256` 头、错误密钥、篡改段、非对象 payload、非规范 base64url、`NaN` 常量、超 1 MiB token 均被正确拒绝或映射（见第 3、4 节）。

### 5.6 复核结论

所有**已硬编码**的 KAT 期望值真实、正确，且与独立预言机一致；未发现“测试期望值由被测函数自证”的情况（测试直接断言字面量，且本次另起独立预言机）。唯一缺口是 RFC 6070 第 4 组未纳入（M2），不影响已覆盖向量的正确性。

---

## 6. 残留风险与文档建议

1. **M1 修复前的暴露面限定**：XOR 候选 hex 回显仅在“同主体 + 回环 + 调用方自行构造密文”下可复现，本机单用户威胁模型下风险低；但该通道是错误响应中的新密钥材料出口，建议在任何非回环部署、反向代理、集中日志或多用户共享场景启用前修复（见 M1 建议）。服务端当前不写日志（`server.py:85-86`），因此不存在服务端落盘/日志泄漏。
2. **TOTP 无状态、不能防重放**：实现与文档已正确声明（`totp_tool.py:306`、`ARCH.md:210`）。调用方若用于真实认证，必须自行记录已用时间步/计数器并做服务端去重；本机工具不提供该状态。
3. **XOR 仅为教学混淆，不是加密**：无完整性/认证、密钥复用可破、已知明文可恢复密钥；UI 与双语警告已显著展示（`xor_tool.py` 成功 data 的 `insecure_xor`）。禁止把它用于任何安全决策。
4. **口令强度为理论估算**：`entropy_bits = L·log2(P)` 是字符类池上界，不反映真实人类口令分布；165 条词表为离线最小集（`_common_passwords.py`，实测 165），leet 归一化仅覆盖有限映射；猜测时间基于给定速率假设（快速离线 1e10/s、慢哈希 1e5/s），`ARCH.md:208`/`docs/CRYPTO.md` 已标注 `estimated:true` 与假设。不应作为“口令一定安全”的依据。
5. **JWT 信任边界**：`crypto.jwt` 仅 HMAC 对称族，无 RSA/ECDSA/EdDSA，不提供密钥管理、轮换、`kid/jku` 处理与吊销；payload 仅 Base64URL 编码，任何拿到 token 者均可读（非加密）；`encoding.jwt` 只解码不验签，两者文档已区分，勿混用。
6. **PBKDF2 参数**：默认 200000 次 SHA256（`pbkdf2.py:23`，`ARCH.md:207`）处于现代可接受区间但非最高；工具允许 1000 下限（仅警告，不阻断），verify 接受自描述串中 1000–10,000,000 的任意迭代数（上限有界，防资源耗尽）；调用方应优先使用 ≥600000（SHA256 现行建议量级）并使用随机盐（默认已满足）。
7. **回环无认证的固有边界**：服务默认绑定 `127.0.0.1`、无身份认证；Host/Origin 校验可缓解浏览器 CSRF 与 DNS rebinding，但不能防御本机恶意进程或本机其他用户。若用户按 README 改为 `--host 0.0.0.0`，上述所有“同主体/回环”限定与 M1 的风险评级都应重新评估（README 已有可信网络提示）。
8. **时序侧信道（低）**：TOTP verify 窗口循环在命中时 `break`，响应时间可能泄露 `matched_step`；但 `matched_step` 本身就在成功响应中返回，且仅回环可达，实际可利用性可忽略。PBKDF2/JWT 比较均使用 `hmac.compare_digest`。
9. **Python 3.10 未实跑**：仅静态兼容扫描（4.5 节）；建议 CI 在 3.10/3.12 各跑一次全量与 node 测试（`ARCH.md:355` 提到 Linux + Python 3.12 跨平台审核环境，可补跑确认）。
10. **文档勘误清单（随 M2/N1 一并处理）**：
    - `docs/CRYPTO.md:114`、`ARCH.md:218`、`HANDOFF.md:63`：“RFC 6070 全部 4 组”改为与实际一致的表述（RFC 6 组 / 本仓 5 组，第 4 组处理方式显式说明）。
    - `docs/CRYPTO.md:119`：NUL 向量输入改为 `P="pass\0word" S="sa\0lt"`。
    - `ARCH.md:212`、`docs/CRYPTO.md:441`：修正候选 hex“不含 key 明文”的绝对表述（M1）。
    - `docs/CRYPTO.md:301`：补充 issuer/account 含 `:` 时的 label 编码说明（N1）。
11. **未实现的现代密码学路线**：标准库不提供 AES-GCM/ChaCha20-Poly1305/RSA/Ed25519/Argon2，`docs/CRYPTO.md:496` 的 native sidecar 规划（审计过的 crate + NIST 向量 parity）合理；在其落地前不应以 XOR/自研加密替代。

---

## 7. 附录：探针/临时文件、端口与进程清理确认

### 7.1 临时文件

- 本次审查仅在 `%TEMP%` 创建过 3 个临时文件：`audit_crypto_probe.py`、`audit_xor_http.py`、`audit_probe_out.txt`，**均已删除**（删除后 `Get-ChildItem "$env:TEMP\audit_*"` 不再列出这 3 个文件）。
- `%TEMP%` 下另有 `audit_probe_main\`（目录）、`audit_probe_head.py`、`audit_probe.diff` 三个条目，**非本次审查创建**（疑似编排方/并行审查产物），未读取、未修改、未删除，保持原样。
- 未在项目目录创建任何临时文件；未使用 `__pycache__`（全部 Python 命令带 `-B`）；收尾 `git status --short` 在写本报告前为空，写报告后仅新增本交付物 `audit/phase2-crypto-security.md`（未执行 `git add`/`commit`）。

### 7.2 端口与进程

- 动态 HTTP 验证仅使用 `127.0.0.1:8841`（`ToolboxServer` 进程内 daemon 线程，脚本 `finally` 中 `shutdown()` + `server_close()`）：探针输出 `8841 released`；收尾 `Get-NetTCPConnection -LocalPort 8841 -State Listen` 无记录（**8841 free**），无残留监听进程。
- 未触碰 **8765**：未向其发起任何连接或请求；收尾只读查询确认 `127.0.0.1:8765` 仍为 `Listen`、`OwningProcess=1888`、进程名 `wslrelay`（与审查前一致，监听计数 1）。
- 未对任何外网目标发起扫描；仅只读抓取 3 个 rfc-editor.org 规范文本页面。

### 7.3 测试与命令留痕

- 复跑命令与原始统计见 1.4：`py -3`（3.13.0）`Ran 408 tests ... OK`（7.491s）、`python`（3.13.16）`Ran 408 tests ... OK`（8.136s）、`node --test tests/js` `# tests 20 / # pass 20 / # fail 0`。
- 本报告所有文件:行号引用均来自本次对 `7e08e0f` 工作区的直接读取与 grep；所有动态结论均可由上述命令/临时探针方法复现（探针脚本已按要求删除，复现方法已在第 1.4、第 3 节给出）。
- 未能验证项已在正文标注：Python 3.10 实跑兼容性（仅静态扫描）；浏览器真实 DOM 接线（以 HTTP HTML 断言 + node 桩测试替代，见 4.4）。
