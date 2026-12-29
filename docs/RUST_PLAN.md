# Rust 受控试点波：基准、选型、Sidecar 协议与回退方案

- 波次：Phase 2 事项 3（Rust 受控试点）
- 基线提交：`da681ac`（视角波审计提交之后；本波**不 commit**，由编排者统一提交）
- 日期：2026-12-28（Asia/Shanghai）
- 状态：**受控试点已落地并通过双解释器全量门禁**；Python 标准库实现始终是权威实现与静默回退，native 为可选内部加速层，默认在未构建二进制的环境中零影响。
- 适用平台：本机 Windows 11 x86_64（gnu 工具链构建验证通过）；Linux/macOS 仅 Python 回退路径（见 §7.4）。

---

## 1. 背景、目标与边界

`docs/FEATURE_TRIAGE.md` §5.3/§6.2 把两个「纯 Python 热点 + 实现风险可控」的工具列为 P1/P2 试点：

1. `text.diff`：滚动 DP 求 LCS 长度 + Hirschberg 分治重构，重构段用 `before.index(line, old_start)` 对重复行做线性查找；大量重复行的 1 MiB 级输入会出现秒级到数十秒级耗时。
2. `interpreter.stack_vm`：纯 Python 栈式虚拟机解释循环，`step_limit` 上限 10,000,000；千万步级循环耗时明显。

本波只做：**R0 真实基准 → 选型 → 单二进制 JSON Lines sidecar 骨架（std-only）→ Python 桥接 → 1~2 个试点接入 → parity/熔断/超时/HTTP 测试 → Windows gnu 构建验证 → 文档**。

明确边界（红线）：

- **Python 标准库实现始终是权威实现**：native 缺失、崩溃、超时、非法响应、被禁用、返回未知错误码时，调用方静默回退，用户结果与纯 Python 完全一致（含错误 `code`/`field`/`details` 与双语 message）。
- 工具总数保持 **59**、分组 **10**；native 是内部加速层，**不在 `BUILTIN_TOOLS` 注册新工具**，不改 `/api/tools` 的 7 键 schema，不改 HTTP 成功/失败信封、状态码与 CSP/安全头。
- `core/` 不依赖桥；桥位于 `toolbox/tools/_native.py`，仅由具体工具模块（`text/diff.py`、`interpreter/stack_vm.py`）在阈值满足时调用。
- Python 侧仅标准库且兼容 **Python 3.10+**（未使用 `tomllib`/`datetime.UTC`/`ExceptionGroup`）；Rust 侧**零第三方 crate**（`Cargo.toml` 无 `[dependencies]`）。
- 不做全量工具重写；不碰 `audit/`、`docs/FEATURE_TRIAGE.md`、`toolbox/perspectives/`、视角波测试与 `web/` 前端（本波无 UI 变更）。
- 不手写任何密码学原语；AES-256-GCM 仅作为未来唯一候选记录在 §10。

---

## 2. R0 基准方法与环境

### 2.1 机器与工具链（实测）

| 项 | 值 |
| --- | --- |
| 操作系统 | Windows 11（10.0.26300），AMD64 |
| CPU | Intel64 Family 6 Model 183 Stepping 1（`platform.processor()` 原样） |
| Python（门禁解释器 1） | `py -3` → 3.13.0（`%LOCALAPPDATA%\Programs\Python\Python313\python.exe`，由 py 启动器解析） |
| Python（门禁解释器 2） | PATH `python` → 3.13.16 |
| rustc / cargo（默认 host） | 1.88.0（`x86_64-pc-windows-msvc`，无 link.exe/cl.exe，MSVC target 不可链接） |
| gnu 工具链（本波新增，用户级 rustup） | `stable-x86_64-pc-windows-gnu`，rustc **1.101.0**（4fe83d837 2026-12-22） |
| 链接器 | MinGW-w64 gcc 16.1.0（`D:\mingw64\bin\gcc.exe`，含 `objdump.exe`） |
| Node | v22.23.2（`node --test tests/js`） |

> 说明：默认 `rustc` 1.88.0 是 msvc host；gnu 构建使用独立的 gnu host 工具链 1.101.0（`cargo +stable-x86_64-pc-windows-gnu`），构建期 build script 也由 gnu gcc 链接，绕开缺失的 MSVC `link.exe`。未安装 Visual Studio Build Tools（系统级软件安装，红线禁止）。

### 2.2 方法与可复跑脚本

- 正式脚本：[`benchmarks/run_benchmarks.py`](../benchmarks/run_benchmarks.py)（不进 `tests/` discover）。
  - 确定性输入：固定随机种子 `random.Random(20261227)`，大输入现生成、不落盘；
  - 每档预热 1 次、计时 5 次，报告中位数/最小值/最大值与全部样本；
  - Python 列通过 `_native.disable()` 走权威实现；native 列把试点阈值强制置 0，使小输入也经过 sidecar，以暴露管道/JSON 负向开销；
  - 同进程内对三档输入做 Python/native 完整返回 dict 相等校验（parity 冒烟），失败以退出码 2 结束；
  - 记录机器、双 Python 版本、rustc/cargo、binary 大小与 `--version` 一次性握手耗时。
- 阈值拐点探针：[`benchmarks/probe_thresholds.py`](../benchmarks/probe_thresholds.py)，在候选阈值附近加密扫描（diff 4/8/16/32 KiB；VM cap 10k/50k/100k/200k 与「高 cap 小工作量」代理），并含 **diff 结构门形态矩阵**（前缀主导 / 混合词表 / 长前缀+混合尾部，输出中段 cells 与生产门路由判定），同样做 dict parity。
- 原始产物（JSON + Markdown，随本波交付）：
  - `benchmarks/results/benchmark-py3130.{json,md}`（`--backend all`，双后端）
  - `benchmarks/results/benchmark-py31316.{json,md}`（PATH python，`--backend python` 纯 Python 基线）
  - `benchmarks/results/threshold-probe-py3130.{json,md}`、`threshold-probe-py31316.{json,md}`（双解释器各一份）
- 复跑命令（项目根，PowerShell 7）：

```powershell
py -3 -B benchmarks/run_benchmarks.py --backend all --reps 5 --warmup 1
python -B benchmarks/run_benchmarks.py --backend python --reps 5 --warmup 1
py -3 -B benchmarks/probe_thresholds.py
```

> 大 diff 档（约 1.2 MiB、38,000 行）Python 单次约 44 s，整轮 `all` 约 6–8 分钟；建议后台运行，勿与其它 CPU 密集任务并行，避免污染计时。

---

## 3. R0 基准原始数据（2026-12-28 实测，禁止以估算替代）

### 3.1 正式三档（Python 3.13.0，`--backend all`，中位 ms；完整样本见 JSON）

#### `text.diff`（大量重复行 + 随机增删改；输入规模为 old+new 合计）

| 档位 | 输入规模 | Python ms | native ms | 加速比（Py/Nat） | 结果 |
| --- | ---: | ---: | ---: | ---: | --- |
| small | 5.7 KiB / 180 行（old+new 计 360 行） | 0.644 | 0.431 | 1.49× | 98 changes，parity PASS |
| medium | 75.8 KiB / 2,400 行 | 158.122 | 13.969 | **11.32×** | 1,300 changes，PASS |
| large | 1,201.1 KiB / 38,000 行 | 44,359.963 | 3,158.888 | **14.04×** | 20,539 changes，PASS |

最小/最大样本（ms）：small Py 0.630/0.752、Nat 0.386/0.552；medium Py 155.960/158.617、Nat 13.494/14.438；large Py 43,848.251/44,391.241、Nat 3,125.472/3,175.057。

#### `interpreter.stack_vm`（递减计数器循环，实际步数 = 5n+2）

| 档位 | 程序规模 | 实际步数 | Python ms | native ms | 加速比 | 结果 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| small（夹具） | 129 B / 14 行 | 45 | 0.030 | 0.175 | **0.17×（负向）** | output=10 B，PASS |
| medium | 65 B / 10 行 | 1,000,002 | 193.373 | 3.967 | **48.75×** | PASS |
| large | 66 B / 10 行 | 9,500,002 | 1,765.292 | 36.515 | **48.34×** | PASS |

最小/最大样本（ms）：small Py 0.028/0.041、Nat 0.122/0.314；medium Py 189.326/196.639、Nat 3.636/4.025；large Py 1,745.628/1,850.358、Nat 34.271/37.349。

#### 握手与管道开销

- `toolbox-native --version` **一次性短进程**握手：中位 **7.243 ms**（min 6.732 ms）。这是进程创建 + Rust 启动的成本；长连接建立后，单次 JSONL 请求的往返地板在阈值探针中约 **0.10–0.18 ms**（见 3.2 高 cap 小工作量行），不会每请求重新握手。
- sidecar 二进制：**399,360 字节（390.0 KiB，提交前复核修订重建后）**；首次交付构建为 398,336 字节（389.0 KiB），复核新增流式读取缓冲后 +1,024 字节。`strip=true` + `lto="thin"` + `codegen-units=1`。

### 3.2 阈值拐点探针（Python 3.13.0，7 次计时中位；`benchmarks/results/threshold-probe-py3130.md`）

> 单位说明：路由常量 `NATIVE_MIN_TOTAL_CHARS` 按 Python `len(str)` 的 **Unicode 码点**计；下表「实际字节」为 UTF-8 字节（中文每字 3 字节），故同一输入的字节数大于字符数。

#### `text.diff`（混合词表随机增删改夹具；native 强制过桥，阈值置 0）

| 目标档 | 实际字节 | 中段 cells | Python ms | native ms | 加速比 | native−Python ms | parity |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 4 KiB | 4,350 | 2,448 | 0.298 | 0.356 | 0.84× | +0.058 | PASS |
| 8 KiB | 8,928 | 16,128 | 1.593 | 0.726 | 2.19× | −0.867 | PASS |
| 16 KiB | 17,558 | 70,740 | 7.186 | 1.602 | **4.49×** | −5.584 | PASS |
| 32 KiB | 34,981 | 282,924 | 30.740 | 3.694 | **8.32×** | −27.046 | PASS |

#### `text.diff` 结构门形态矩阵（字符数相近、LCS 工作量不同；这是第二道阈值的依据）

| 形态 | 总字符 | 共享过滤后 old/new 行 | 中段 cells | 生产双门路由 | Python ms | native ms | 加速比 | parity |
| --- | ---: | ---: | ---: | :---: | ---: | ---: | ---: | --- |
| `prefix_heavy_32K`（同一行重复 560 次 + 尾部微增） | 31,906 | 560/540 | **0** | 否（Python） | 0.479 | 1.780 | 0.27× | PASS |
| `prefix_heavy_128K`（重复 2240 次） | 129,346 | 2240/2220 | **0** | 否（Python） | 1.805 | 6.848 | 0.26× | PASS |
| `mixed_pool_16K`（273 行、32 词表） | 14,842 | 273/265 | 70,740 | 否（字符门） | 7.222 | 1.557 | 4.64× | PASS |
| `mixed_pool_32K`（546 行、32 词表） | 29,479 | 546/526 | 282,924 | **是** | 30.737 | 4.051 | 7.59× | PASS |
| `long_prefix_tail_32K`（70% 相同前缀 + 30% 混合尾部） | 43,062 | 1120/1110 | 101,736 | **是** | 11.192 | 3.763 | 2.97× | PASS |

**关键结论（实测驱动的阈值修正）**：仅按字符数路由会把「同一行大量重复、仅尾部微小增量」的输入误送 sidecar——Python 权威实现先做共享行集合过滤、再由 `_lcs` 公共前后缀裁剪把问题清空（中段 cells=0，亚毫秒完成），而 sidecar 要承担约 1.2 ms 起的 JSON/IPC 地板与大载荷序列化，32–129 KiB 档反而慢 **3.6–3.8 倍**（0.26–0.27×）。因此在字符门之外增加第二道**中段 LCS 规模门**（见 §4.2），上述两类前缀主导输入在生产配置下直接走 Python；所有硬形态（cells ≥ 70,740）均稳定占优。

#### `stack_vm` 满负荷循环（`step_limit` = 扫描 cap，实际步数 5n+2 ≤ cap）

| cap | 实际步数 | Python ms | native ms | 加速比 | native−Python ms | parity |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 10,000 | 9,997 | 1.810 | 0.138 | 13.12× | −1.672 | PASS |
| 50,000 | 49,997 | 9.102 | 0.260 | 35.01× | −8.842 | PASS |
| 100,000 | 99,997 | 18.165 | 0.490 | **37.07×** | −17.675 | PASS |
| 200,000 | 199,997 | 36.861 | 0.873 | 42.22× | −35.988 | PASS |

#### 高 cap、小工作量代理（cap=100,000，但程序 45 步即 halt；衡量「按 cap 路由」的最坏负向）

| cap | 实际步数 | Python ms | native ms | 差值 ms | parity |
| ---: | ---: | ---: | ---: | ---: | --- |
| 100,000 | 45 | 0.028 | 0.087 | **+0.059** | PASS |

> PATH `python` 3.13.16 复跑同一探针（`threshold-probe-py31316.md`）结论一致：16 KiB 混合档 4.57×、`mixed_pool_32K` 7.20×、长前缀混合尾部 2.76×；前缀主导型同样为 0.27–0.28×（被结构门拦截）；100k 步档 38.49×、高 cap 小工作量 +0.087 ms。双门常量无需随解释器调整。

### 3.3 第二解释器对照（PATH python 3.13.16，纯 Python 基线）

PATH 上的 `python` 为 Doubao 沙箱运行时自带的 3.13.16（`...\sandbox_runtime\bases\443d029c...\python\python.exe`），与 `py -3` 的系统 Python 3.13.0 不同解释器。`--backend python` 实测中位 ms（完整数据 `benchmarks/results/benchmark-py31316.json`）：

| 档位 | Python 3.13.0（py -3） | Python 3.13.16（PATH python） |
| --- | ---: | ---: |
| diff small（5.7 KiB） | 0.644 | 0.586 |
| diff medium（75.8 KiB） | 158.122 | 146.185 |
| diff large（1,201 KiB） | 44,359.963 | 41,187.058 |
| vm 45 步 | 0.030 | 0.032 |
| vm 1,000,002 步 | 193.373 | 192.938 |
| vm 9,500,002 步 | 1,765.292 | 1,747.233 |

两解释器耗时差在约 10% 以内（大 diff 档 3.13.16 略快），选型与阈值结论不随解释器改变；native 列只在 3.13.0 轮次测量（同一二进制、同一机器，桥接为标准库代码，与解释器小版本无关）。

---

## 4. 选型结论与阈值（实测排序 + 理由 + 风险）

### 4.1 选型：两个试点都做（`text.diff` 与 `interpreter.stack_vm`）

实测排序：

1. **`interpreter.stack_vm` 收益最大且最稳**：满负荷循环 10k 步即有 12×，100k 步 34×，百万/千万步约 **48×**；Rust 侧是直接的解释器循环，无复杂算法分歧，parity 语料（含 13 个错误码、整数溢出、栈/输出/步数上限）完整覆盖。
2. **`text.diff` 收益次之但覆盖真实痛点**：重复行 LCS 在 76 KiB 档 11.3×、1.2 MiB 档 **14.0×**（Python 44.4 s → Rust 3.16 s），直接消除 `before.index()` 重复行查找与 Python 层 DP 的双重瓶颈；Rust 侧实现同构的滚动 DP + Hirschberg 分治 + 显式队列，parity 覆盖 CRLF/Unicode/`str.splitlines()` 全边界与 40 组随机 fuzz。

风险控制：两者都**不是**全量重写——Python 实现原样保留为 `_run_python` 权威路径；native 只在阈值以上被尝试，任何异常都回退。Rust 侧零第三方 crate，协议 JSON 解析器为手写的**协议专用**实现（见 §10 路线），不用于用户 JSON 工具。

### 4.2 阈值（模块常量，测试锁定「低于阈值不调桥」）

| 工具 | 常量 | 现值 | 依据 |
| --- | --- | ---: | --- |
| `text.diff` | `NATIVE_MIN_TOTAL_CHARS` | **16 × 1024 = 16,384 字符**（old+new 的 Unicode 码点长度之和；非 UTF-8 字节） | 探针显示混合词表形态约 4 KiB 为盈亏平衡附近（0.84×），8 KiB 起 2.19×，16 KiB 字节档（14,842 字符）4.49×、32 KiB 字节档（29,479 字符）7.59×；字符门作为廉价体积地板，<16K 字符的日常 diff 不启动/不请求 sidecar。 |
| `text.diff` | `NATIVE_MIN_LCS_CELLS` | **20,000**（共享行过滤后，首轮公共前缀/后缀裁剪留下的中段行数乘积 `mid_old × mid_new`） | 结构门形态矩阵（§3.2）：前缀主导型中段 cells=0，即使 129K 字符 native 仍慢 3.8×（0.26×），必须拦截；所有硬形态 cells ≥ 70,740（20k 的 3.5 倍余量）且 native 快 2.97–8.32×。20k 约对应 Python 1.5–2 ms 的 LCS 工作量，高于约 1.2 ms 的桥接地板，留足噪声余量。 |
| `interpreter.stack_vm` | `NATIVE_MIN_STEPS` | **100,000**（`step_limit` 入参，非实际步数） | 满负荷 100k 步 Python 约 18.2 ms、native 0.49 ms（37.1×）；10k 步已有 13.1×，取 100k 为保守档，避免把大量低 cap 程序送到 IPC 通道。 |
| `interpreter.stack_vm` | `NATIVE_MIN_PROGRAM_CHARS` | **16 × 1024 字符**（程序文本长度，OR 条件） | 装配阶段（分词/标签/正则/指令表）工作量随程序长度增长；长程序即使 `step_limit` 低也可能在装配阶段耗时，16 KiB 与 diff 口径一致。 |

`text.diff` 路由判定（`toolbox/tools/text/diff.py::_run`，预处理 `_prepare` 与 `_run_python` 共用，门未过时不重复 split/过滤）：

```python
if (len(old) + len(new) >= NATIVE_MIN_TOTAL_CHARS
        and _native.is_enabled()):
    before, after, common_old, common_new = _prepare(old, new)
    if _middle_cells(common_old, common_new) >= NATIVE_MIN_LCS_CELLS:
        response = _native.call("text.diff", {"old": old, "new": new})
        if response is not None and response.get("ok") is True:
            return {"ok": True, "data": response["data"]}
    # 门未过或调用失败：复用预处理结果直接走权威实现
    return _build_changes(before, after, _lcs(common_old, common_new))
return _run_python(old=old, new=new)
```

`_middle_cells` 逐行镜像 `_lcs` 入口的长度交换与公共前缀/后缀裁剪，只用于路由估算，不参与结果计算；`_run_python` 的算法与输出逐行保持基线不变。

`stack_vm.py::_run` 路由判定：

```python
if step_limit >= NATIVE_MIN_STEPS or len(program) >= NATIVE_MIN_PROGRAM_CHARS:
    # 尝试 native；None / 未知错误码 → _run_python；已知业务错误码 → 抛 ToolError
```

`step_limit` 在 Python 侧先经 `validate_step_limit` 校验（1–10,000,000），native 收到的一定是合法 int；绑定层与参数校验永远由 Python 完成。

**已知折中（如实记录）**：`step_limit` 是步数上限的代理指标，执行前无法知道真实步数。工具默认 `step_limit=100000`，因此一个「高 cap 但 45 步即 halt」的小程序也会走 native；探针实测该场景 native 仅多 **0.059–0.087 ms**（双解释器，0.028–0.029 → 0.087–0.116 ms），不可感知，且该路径持续得到真实流量验证。若未来要求极端保守，可把 `NATIVE_MIN_STEPS` 上调到 200,000（探针：37.6–42.2×），只需改常量与对应测试。

---

## 5. Sidecar 协议（JSON Lines，单行请求/响应）

### 5.1 传输与帧

- 标准输入/输出，**无网络监听、无端口**；每行一个 UTF-8 JSON 对象，`\n` 分隔；stdout 只写协议行，诊断仅 stderr（正常服务时 Rust 侧不写 stderr；仅 `--help/--version` 与未知参数走 stdout/stderr 约定输出）。
- 请求行上限 **16 MiB**（`MAX_LINE_BYTES`，与 Python 桥 `MAX_REQUEST_BYTES` 一致）：Rust `BoundedLineReader` 基于 `BufReader` 有界读入，超限丢弃该行剩余字节并回 `id:null` 的 `request_too_large`，不做无界内存放大。
- **分块/合并写入正确性**：读取器只消费到当前行的 `\n`，同一 `read` 块内换行之后的字节保留在 `BufReader` 内部缓冲供下一行读取；因此客户端一次写入多行（pipeline/合并写）、或一行被拆到多次写入，都不会丢行或使对端永久阻塞。超限行与其后紧随的合法行即使在同一块内也只丢弃超限行本身。
- 写响应后立即 `flush`，保证长连接请求/响应配对。

### 5.2 请求

```json
{"id": "<uuid hex 或任意字符串>", "tool": "text.diff | interpreter.stack_vm", "params": { ... }}
```

- `id` 原样回带；缺 `id` 时响应 `id:null`。
- `tool` 为白名单试点 ID；未知工具回结构化错误 `unknown_tool`（保留请求 id），不崩溃。
- `params` 缺省视为 `{}`；非 object 视为 `{}`（具体参数类型由 Python 绑定层先拦，native 内再做防御性解析）。

### 5.3 成功响应

```json
{"id": "...", "ok": true, "data": <与 Python 工具 data 完全同构的 JSON>}
```

- `text.diff` 的 `data` 为 `[{"op":"deleted|added|unchanged","text":"..."}, ...]`，键序与 Python 输出语义一致（JSON 对象键序不影响相等性，测试按完整 dict 比较）。
- `interpreter.stack_vm` 的 `data` 为 `{"instructions":[{"line":int,"opcode":str,"operand":int|null}], "output":str, "stack":[int], "steps":int}`。

### 5.4 失败响应（协议错误与业务错误同一信封，**不含本地化 message**）

```json
{"id": "...", "ok": false, "error": {"code": "<既有错误码>", "field": "<可选，字符串>", "details": {"<k>": "str|int"}}}
```

- 业务错误码复用 Python 既有 locale 模板：diff 无业务错误码（参数类型由绑定层拦截）；VM 白名单 13 码：
  `vm_input_too_large`、`vm_instruction_limit`、`vm_empty_program`、`vm_invalid_label`、`vm_duplicate_label`、`vm_unknown_opcode`、`vm_invalid_operand`、`vm_invalid_jump`、`vm_integer_overflow`、`vm_stack_underflow`、`vm_stack_limit`、`vm_output_limit`、`interpreter_step_limit`。
- `field` 为行号字符串；`interpreter_step_limit` 的 `field` 是上限值字符串（与 Python `ToolError(code, str(step_limit))` 一致）。
- `details` 仅允许字符串/整数（桥接校验，bool 拒绝），便于 Python 重建 `ToolError` 后由 registry 统一双语渲染；协议层不翻译文案，保证中英一致。
- 协议级错误：坏 JSON、非 object 行、缺 `tool` → `{"id":null,"ok":false,"error":{"code":"invalid_request"}}`，**进程不退出，继续读下一行**；单行 panic 被 `std::panic::catch_unwind` 捕获为 `id:null` 的 `internal_error` 响应（release profile 保持 `panic=unwind`，未设 `abort`，否则无法隔离）。

### 5.5 生命周期与并发模型

- 单例长连接：Python 桥懒启动一个 sidecar 进程，后台读线程按行读入 `queue.Queue`，调用方持 `RLock` 写请求并按 `id` 配对等待，保证同一进程内请求串行、响应不错配。
- 超时默认 **5 s**，`TOOLBOX_NATIVE_TIMEOUT` 可覆盖并钳制在 **1–60 s**；超时后 `kill()`+`wait()` 回收并熔断。
- 进程 EOF/死亡、非法 JSON、响应信封非法、`id` 不匹配、成功响应缺 `data`、错误信封畸形：立即回收进程并置**进程内熔断**，本进程后续调用直接回退（不再反复拉起）；`TOOLBOX_NATIVE_RESTART=1` 可在不重启服务的情况下清除熔断重试，否则下次进程启动自然恢复。
- `atexit` 注册 `shutdown()` 终止子进程；测试 `reset_for_tests()` 复用同一回收路径，杜绝孤儿。

---

## 6. Python 桥接（`toolbox/tools/_native.py`，仅标准库）

### 6.1 二进制发现顺序（`find_binary()`，结果缓存）

1. 环境变量 `TOOLBOX_NATIVE_BIN`（显式路径，**最高优先**；指向 `.py` 时用当前解释器 `sys.executable` 启动，作为测试 seam；路径不存在则视为无二进制，不回退候选目录）；
2. `toolbox/native/bin/<target-triple>/toolbox-native[.exe]`（预留预编译分发目录，已 gitignore）；
3. `toolbox/native/target/<target-triple>/release/toolbox-native[.exe]`（cargo `--target` 产物）；
4. `toolbox/native/target/release/toolbox-native[.exe]`（cargo 未指定 `--target` 的 host 产物）；
5. `PATH` 上的 `toolbox-native[.exe]`。

triple 映射：Windows x86_64 依次 `x86_64-pc-windows-gnu`、`x86_64-pc-windows-msvc`（gnu 优先，因本机无 MSVC 链接器）；ARM64/x86 与 Linux/macOS 给出对应候选（Linux `x86_64-unknown-linux-gnu`，本机未构建，自然落到「未发现」）。

### 6.2 开关与环境变量

| 变量 / 参数 | 作用 |
| --- | --- |
| `TOOLBOX_NO_NATIVE=1` | 真值 `1/true/yes/on`（大小写不敏感）直接不启动；CLI `--no-native` 等效调用 `disable()`，并在服务端 stderr 打印一行原因。 |
| `TOOLBOX_NATIVE_BIN=<path>` | 显式指定 sidecar 可执行文件（或测试用 `.py` 假 sidecar）。 |
| `TOOLBOX_NATIVE_TIMEOUT=<秒>` | 单次请求超时，钳制 1–60 s，默认 5 s；非法值回退 5 s。 |
| `TOOLBOX_NATIVE_RESTART=1` | 熔断后允许重新拉起（手动恢复开关）。 |
| `--no-native` | `python -m toolbox` / `启动工具箱.bat` 透传的 CLI 参数（英文帮助，与 `--no-browser` 风格一致，不进 locale）。 |

启动状态仅打印到服务端 **stderr**（英文、类别级）：启用时为 `[native] enabled: <path> (<version>)`，未构建/禁用/握手失败时说明原因并注明 Python fallback；**不进入 `/api/tools`、`/api/run` 响应或任何 HTTP 头**。

### 6.3 安全与可观测性

- 一律 `subprocess.Popen(argv=[...], shell=False)`，无 shell 注入面；`stderr=subprocess.DEVNULL`（长连接），避免无界管道阻塞；`--version` 短进程 `stderr=DEVNULL`。
- 日志只含工具名、耗时毫秒、错误类别（如 `circuit open (timeout after 5.0s)`、`business error vm_stack_underflow`），**禁止记录 params、输入文本或任何 secret**。
- 桥不解析业务 `data` 内部结构，只做协议级校验与 `json.dumps(allow_nan=False)` 可序列化检查；业务同构由 parity 测试锁定。
- `error_to_tool_error(response, known_codes)`：仅当 `code` 属于该工具的已知错误码白名单、`field` 为字符串或空、`details` 形状合法时重建 `core.ToolError`；否则返回 `None`，调用方回退权威 Python（避免 locale 缺模板导致 `KeyError` 被兜底成 `internal_error`）。

### 6.4 工具接入形态（以 diff 为例）

`text/diff.py` 原算法整体改名为 `_run_python(*, old, new)`（逐行逻辑零改动，仅把 split/共享过滤抽成共用的 `_prepare`），新薄 `_run` 做双门路由：

```python
def _run(*, old, new):
    if len(old) + len(new) >= NATIVE_MIN_TOTAL_CHARS and _native.is_enabled():
        before, after, common_old, common_new = _prepare(old, new)
        if _middle_cells(common_old, common_new) >= NATIVE_MIN_LCS_CELLS:
            response = _native.call("text.diff", {"old": old, "new": new})
            if response is not None and response.get("ok") is True:
                return {"ok": True, "data": response["data"]}
        # 门未过 / None / ok:false 一律用已完成的预处理回退权威实现
        return _build_changes(before, after, _lcs(common_old, common_new))
    return _run_python(old=old, new=new)
```

`stack_vm.py` 同构：先 `validate_step_limit`，再按双阈值尝试；`ok:false` 且错误码在 13 码白名单内时 `raise ToolError`（交给 registry 统一双语渲染），其余回退。

---

## 7. Rust 工程与 Windows gnu 构建验证

### 7.1 工程结构（`toolbox/native/`，std-only）

```text
toolbox/native/
├── Cargo.toml            # package toolbox-native 0.1.0，edition 2021，零 [dependencies]
├── build.rs              # 注入 CARGO_PKG_VERSION 之外的 RUSTC_VERSION / TARGET_TRIPLE
├── .cargo/config.toml    # [target.x86_64-pc-windows-gnu] rustflags 静态链接
└── src/
    ├── main.rs           # CLI 入口、JSONL 循环、有界行读、catch_unwind、协议错误
    ├── json.rs           # 零依赖 JSON 解析/序列化（仅满足协议所需）
    ├── diff.rs           # splitlines 语义 + 滚动 DP + Hirschberg 显式队列分治
    └── vm.rs             # 汇编器 + 栈式 VM（13 个错误码、i64 溢出、各上限）
```

`Cargo.toml` release profile：`opt-level=3`、`lto="thin"`、`codegen-units=1`、`strip=true`；保持默认 `panic=unwind` 以支持单请求隔离。

### 7.2 构建步骤（本机实测可复现）

```powershell
# 1) 用户级安装 gnu host 工具链（默认 msvc 无 link.exe，勿装 VS Build Tools）
#    若持久环境变量 RUSTUP_DIST_SERVER 指向的镜像缺 gnu 组件，临时覆盖为官方源：
$env:RUSTUP_DIST_SERVER = 'https://static.rust-lang.org'
rustup toolchain install stable-x86_64-pc-windows-gnu --profile minimal
rustup target add x86_64-pc-windows-gnu   # 若 gnu host 工具链已装，此步通常已含 std

# 2) 构建（在 toolbox/native 目录）
Set-Location toolbox\native
cargo +stable-x86_64-pc-windows-gnu build --release --target x86_64-pc-windows-gnu
```

- 首次构建（含 build script 编译）**18.19 s**，增量构建约 3–4 s；产物
  `target/x86_64-pc-windows-gnu/release/toolbox-native.exe`，复核修订重建后 **399,360 字节（390.0 KiB）**（首次交付为 398,336 字节）。
- 版本行实测：

```text
toolbox-native 0.1.0 rustc 1.101.0 target x86_64-pc-windows-gnu
```

- `--help` 正常输出 usage；无参数时进入 JSONL 服务。

### 7.3 DLL 依赖核查（`D:\mingw64\bin\objdump.exe -p ... | Select-String "DLL Name"`）

```text
DLL Name: bcryptprimitives.dll
DLL Name: KERNEL32.dll
DLL Name: ntdll.dll
DLL Name: api-ms-win-crt-environment-l1-1-0.dll
DLL Name: api-ms-win-crt-heap-l1-1-0.dll
DLL Name: api-ms-win-crt-locale-l1-1-0.dll
DLL Name: api-ms-win-crt-math-l1-1-0.dll
DLL Name: api-ms-win-crt-private-l1-1-0.dll
DLL Name: api-ms-win-crt-runtime-l1-1-0.dll
DLL Name: api-ms-win-crt-stdio-l1-1-0.dll
DLL Name: api-ms-win-crt-string-l1-1-0.dll
DLL Name: api-ms-win-core-synch-l1-2-0.dll
```

结论：**不依赖任何 MinGW 运行时 DLL**（无 `libgcc_s_seh-1.dll`、`libwinpthread-1.dll`、`libstdc++-6.dll`，`-C link-arg=-static` 已静态链接）；导入表全部为 Windows 系统组件——`KERNEL32.dll`、`ntdll.dll`、`bcryptprimitives.dll` 与 UCRT API set（`api-ms-win-crt-*`，Windows 10 1607+ 内置）及一个 `api-ms-win-core-*` 同步 API set。`.cargo/config.toml` 同时尝试了 `-C target-feature=+crt-static`，但当前 gnu 工具链下产物导入表与体积未发生变化（UCRT 仍以系统 API set 导入），故保留该 flag 作为未来工具链的前向兼容尝试，分发基线为 **Windows 10/11 自带 UCRT**，无需随附任何 DLL。

### 7.4 MSVC 与 Linux 说明

> **【2026-12-28 21:20 决策：放弃 MSVC 路线】** 用户拍板：不安装 VS Build Tools、不做 msvc 构建/parity/DLL 对比；Windows 原生加速统一 gnu 静态单文件（§7.3）。本节与 §12.3/§12.4 的 MSVC 探测记录和装后手册仅作历史存档，不再是待办。`_native.py` 的 msvc triple 发现候选保留为零成本前向兼容，不代表本项目构建或分发 msvc 产物。

- 本机默认 host 为 `x86_64-pc-windows-msvc` 且 PATH 无 `link.exe`/`cl.exe`，**MSVC target 不可链接**；本波不尝试安装 VS Build Tools。gnu 是本机唯一可链接路线，桥接发现顺序也把 gnu triple 排在 msvc 之前。
- 云主机 Linux（3.10/3.12，无 cargo、无网络工具链）**不构建** sidecar：桥接发现不到二进制时静默回退，Python 是全平台默认路径；编排者在 vm 以 `TOOLBOX_NO_NATIVE=1` 与默认（无二进制）两种模式跑全量即可。Linux 若未来构建，命令为 `cargo build --release --target x86_64-unknown-linux-gnu`（需 rustup + gcc），产物发现路径已预留。
- `toolbox/native/target/` 与 `toolbox/native/bin/` 均已写入 `.gitignore`，**二进制不入库**；`benchmarks/.generated/` 同样忽略，`benchmarks/results/` 的 JSON/MD 作为实测证据入库。

---

## 8. Parity、熔断与 HTTP 测试矩阵

测试文件（均在 `tests/`，随 `unittest discover` 与双解释器运行）：

### 8.1 `tests/test_native_parity.py`（30 个测试方法）

**A. 假 sidecar 桥接生命周期 12 个（始终运行，不依赖 Rust 构建）**——假 sidecar 是 `tempfile` 下的 Python 脚本，经 `TOOLBOX_NATIVE_BIN` 以 `sys.executable` 启动，覆盖任务书 §3 的 10 类要求：

1. `--version` 握手与版本解析；2. 正常 JSON 请求/响应与 id 配对；3. 坏 JSON 行后继续服务（直接驱动假进程：坏行→`id:null invalid_request`，下一合法请求正常）；4. 进程立即 `exit 1` → `call` 返回 `None` 且不抛；5. 垃圾行 / `ok:true` 缺 `data` 两子用例 → 回退；6. `sleep 10s` 假进程 + `timeout=0.5` → 杀进程、返回 `None`、`poll()` 非 None 且桥引用清空；7. `TOOLBOX_NO_NATIVE=1` 与 `disable()` 均不拉起进程；8. 熔断后计数文件仅 1 次拉起（两次调用）；9. `shutdown()` 终止子进程、无孤儿；10. 响应 id 不匹配被拒；另加业务错误响应透传重建 `ToolError`、未知错误码拒绝（回退）。

**B. 阈值路由与架构守卫 13 个（始终运行）**：diff/vm 低于字符阈值不调桥（monkeypatch `_native.call` 计数）；**双门常量锁定（16,384 字符 / 20,000 cells）**；过硬形态双门通过时调用 native 并使用 `data`；前缀主导型 1200 行重复输入即使超字符门也因 cells=0 不调桥；字符门优先（小字符大 cells 仍不调桥）；`_middle_cells` 裁剪语义单测；native 返回 `None` 回退 Python；VM 已知业务错误码抛 `ToolError`、未知码回退；`core/` 全部模块不得出现 `_native` 导入（架构守卫）；`/api/tools` 对应注册表仍为 59 工具。

**C. 真实二进制 parity 5 个（`setUpClass` 发现不到二进制则 `SkipTest`，本机 gnu 产物存在时全运行）**：

- 版本串断言（`toolbox-native 0.1.0` / `rustc 1.` / `x86_64-pc-windows-gnu`）；
- **text.diff 52 组语料 × zh-CN/en 完整返回 dict 相等**：空串、CRLF/LF、Unicode/CJK/emoji/扩展平面字符、`splitlines()` 全部边界（`\v \f \x1c \x1d \x1e \x85 \u2028 \u2029`）、重复行池、2000 行同构、40 组固定种子随机增删改 fuzz；
- **stack_vm 30 组语料 × zh-CN/en 完整返回 dict 相等**：夹具 45 步成功与 44 步步数上限、汇编错误（空程序/坏标签/重复标签/未知操作码/操作数缺失与多余/非法立即数/非法跳转）、栈下溢/重复栈/缺操作数、整数溢出与 i64 边界、死循环步数上限、栈上限、输出上限、1 MiB 程序上限、65,537 条指令上限、约 100 万步成功循环；
- 真实 sidecar 坏行后继续服务（直驱子进程）；未知 tool 返回 `unknown_tool` 且保留 id。

> 完整 dict 相等意味着：成功 `data` 的每个键值（含 `instructions` 回显的 `line/opcode/operand`、`steps`、`stack`、`output`）与失败信封经 registry 渲染后的双语 `message`、`field` 全部一致。

**D. 流式分块回归 4 个（`RealSidecarStreamingTests`，真实二进制，编排者独立复核时新增）**：

- 两条请求合并在一次 `write` 中发送（同一 `read` 块含多行）→ 两个响应按 id 全部返回，随后第三条请求正常，进程不退出；
- 一条请求被拆成两次 `write`（间隔 0.2 s）→ 正确拼装并返回；
- 略大于 16 MiB 的超限行与紧随的合法行在同一次写入中发送 → 先回 `id:null request_too_large`，后一条合法请求仍正常响应（验证超限行不吞掉后续行）；
- 65,537 条 `halt` 触发 `vm_instruction_limit` 时错误对象**不含 `field`**（与 Python 权威实现一致）；正对照 `interpreter_step_limit` 仍带 `field="1"`。

### 8.2 `tests/test_http_native.py`（9 个测试方法，服务绑定 `127.0.0.1:0`，不用 8847）

- 禁用态类 4 个：`/api/tools` 裸数组 59 项且每工具恰 7 键、无 `native` 字段；CSP 逐字与四个安全头；diff 硬形态（700 行混合词表，过双门）成功 + `old` 非字符串的 400 `invalid_text`；VM 百万步成功 + `step_limit=150000` 死循环的 400 `interpreter_step_limit`（消息含上限值）；45 步小程序成功。
- 启用态类 5 个（无二进制则整类 skip）：同样 4 项 + 中英双语下「HTTP 响应 == 同进程 Python 权威 registry 响应」逐 dict 对比（对比前临时 `disable()` 确保权威结果不走桥，再 `reset/enable` 发 HTTP）；对比语料同时包含硬形态 diff（真正过桥）与前缀主导型 diff（结构门拦截、Python 完成），覆盖门控两侧。
- `tearDownClass` 关闭 server、回收线程并 `reset_for_tests()` + `enable()`，避免全局桥状态污染其它测试模块。

### 8.3 门禁结果（最终复跑原文见 §11 与 HANDOFF 顶部小节）

- `py -3 -B -m unittest discover -s tests -t . -q`（Python 3.13.0）：**`Ran 503 tests in 17.770s — OK`**（视角波基线 460 + 本波 43：`test_native_parity.py` 34〔假 sidecar 桥接 12 + 阈值/结构门/架构守卫 13 + 真实二进制 parity 5 + 流式分块 4〕+ `test_http_native.py` 9）。
- `python -B -m unittest discover -s tests -t . -q`（PATH Python 3.13.16）：**`Ran 503 tests in 15.943s — OK`**。
- 无二进制环境（如 vm）：`RealNativeParityTests`（5 方法）、`NativeEnabledHttpTests`（5 方法）、`RealSidecarStreamingTests`（4 方法）三个类在 `setUpClass` 整体 skip——unittest 按**类级**计 `skipped=3`（类内 14 个方法不执行、不计入 Ran），其余 **489 个测试方法全部运行并通过**；本机临时移走 exe 全量实测：`Ran 489 tests in 15.165s — OK (skipped=3)`。假 sidecar 12 例、阈值/结构门路由、禁用态 HTTP 与全部既有测试不受影响。
- `node --test tests/js`（v22.23.2）：**tests 28 / pass 28 / fail 0 / skipped 0**（本波未改 JS，数量不变）。
- i18n：zh-CN/en 各 **304** 叶键（本波零新增用户可见文案；CLI `--no-native` 英文帮助不进 locale），parity 随全量通过。

### 8.4 编排者独立复核修订（提交前，2026-12-28 凌晨）

实现 Agent 交付后，编排者另行独立复跑全部门禁、通读 Python 桥与全部 Rust 源码，并用**独立随机对拍脚本**（新种子 210 组 diff 语料〔含 10 个边界用例〕直连 sidecar 对 `_run_python`；22 组 stack_vm 语料 × 双语经 registry 完整信封对拍；合并写/坏行协议直驱；`TOOLBOX_NO_NATIVE=1`、显式坏 `TOOLBOX_NATIVE_BIN` 子进程回退；进程孤儿检查）复核，全部一致。复核发现并修复两处问题（均在提交前）：

1. **流式帧缺陷（潜在，生产桥不触发）**：初版 `BoundedLineReader` 每个 8 KiB `read` 块只处理到首个换行，同一块内换行之后的字节被丢弃；当客户端把多行合并写入（pipeline）时，后续请求丢失、对端在 `readline()` 永久阻塞。当前 Python 桥严格「写一请求→等一响应」且持锁串行，不会合并写，故生产路径不可达；但 sidecar 作为独立 JSONL 进程违反流式契约。已改为 `BufReader` + `fill_buf/consume` 正确保留块内余量，并新增 D 组 4 个回归测试（含 16 MiB 超限行后接合法行）。
2. **错误信封字段一致性**：Rust `vm_instruction_limit` 初版携带 `field=行号`，Python 权威实现该错误无 field；因 zh/en 模板均无 `{field}` 占位符，渲染消息当前完全相同（parity 全绿），但为严格协议对齐已改为不携带 field，并由 D 组测试锁定（同时正对照 `interpreter_step_limit` 的 field 保留）。

修复后用 gnu 工具链重建（399,360 字节，导入表仍仅系统 DLL），双解释器 **503 OK**、无二进制 **489 OK (skipped=3)**、node **28/28**、零孤儿。`benchmarks/results/` 的 8 份实测产物生成于上述两处修订之前；修订仅涉及读帧缓冲与一个错误分支的 field，不触及 LCS/VM 热循环，§3 加速比与阈值结论继续有效（二进制体积仅 +1 KiB）。

---

## 9. 回退矩阵（任何异常都有确定行为）

| 场景 | 桥/工具行为 | 用户可见结果 |
| --- | --- | --- |
| 未构建二进制 / 发现不到 | `find_binary()=None`，熔断标记，不拉起 | 纯 Python，与基线完全一致；stderr 一行 `binary not found` |
| `TOOLBOX_NO_NATIVE=1` 或 `--no-native` | `is_enabled()=False`，不拉起、不请求 | 纯 Python；状态行说明原因 |
| 二进制启动失败（OSError） | 记英文类别日志 + 熔断，`call` 返回 None | 纯 Python 结果 |
| 进程立即退出 / 读线程 EOF | 回收进程 + 熔断 + None | 纯 Python 结果 |
| 请求超时（默认 5 s，可配 1–60 s） | `kill()`+`wait()` 回收 + 熔断 + None | 纯 Python 结果（Python 自身仍受工具步数/体积上限约束） |
| 输出垃圾行 / 非法 JSON / 信封缺字段 / id 不匹配 / 成功缺 data | 回收 + 熔断 + None | 纯 Python 结果 |
| 业务错误码不在白名单 / `field/details` 畸形 | `error_to_tool_error` 返回 None，不抛 KeyError | 回退 Python 重算，得到权威错误 |
| native 成功但 `data` 形状异常 | 协议层不解析；由 registry `valid_result` 兜底为 `internal_error`（理论上被 parity 排除） | 与其它内部错误同一信封；不会返回错误结构给前端 |
| 单请求 Rust panic | `catch_unwind` → 该请求 `internal_error` 错误行，进程存活 | 桥视为业务失败？——`internal_error` 不在两工具白名单 → 回退 Python |
| sidecar 进程整体崩溃 | 读线程 EOF 哨兵 → 熔断 + None | 纯 Python 结果；`TOOLBOX_NATIVE_RESTART=1` 可恢复 |
| 服务关闭 / 测试结束 / 进程退出 | `atexit` 与 `shutdown()` 终止子进程并关闭管道 | 无孤儿进程 |
| 超大请求（>16 MiB） | 桥写前拦截并熔断；Rust 有界读兜底 `request_too_large` | 回退 Python（HTTP 层另有 1 MiB body 上限，正常请求到不了 16 MiB） |

> 注：HTTP 服务的 `MAX_BODY=1 MiB` 与 CSP 等安全头本波未改；8847 冒烟同时验证了 1 MiB 边界下的既有行为。

---

## 10. 风险、限制与后续路线

1. **性能数字的适用范围**：加速比来自本机 Windows 11 + Intel Model 183、gnu 1.101.0 构建、确定性重复行/计数循环输入；不同 CPU、Python 版本、输入分布（尤其 diff 低重复率输入，LCS 本就接近线性）会有差异。脚本可复跑，禁止在其它机器直接引用为承诺值。Rust diff 在 1.2 MiB 极端重复行档仍需约 3.2 s，说明 Hirschberg 实现的常数与显式队列还有优化空间（未来可评估分配器、并行列计算或 `delta` 输出裁剪），但相对 Python 44 s 已消除主要卡顿。
2. **阈值是代理指标**：VM 按 `step_limit` 而非真实步数路由（§4.2 已记录 +0.059–0.087 ms 的高 cap 小工作量折中）；diff 已用「字符门 + 中段 cells 门」双门缓解结构差异（前缀主导型 cells=0 被拦截，避免 0.26× 负向），但 cells 仍是首轮裁剪的近似估算，若未来出现「首轮中段小、递归子问题大」的特殊分布，可能误判；当前 Hirschberg 复杂度主要由首轮中段乘积主导，且误判方向只是退回 Python（结果正确），无正确性风险。
3. **零 crate 约束的代价**：`src/json.rs` 是协议专用手写解析器（不支持完整 JSON 规范的全部边角，如深度嵌套栈保护、重复键策略按首个/末个的取舍）；它只解析桥发出的受控请求（`id/tool/params`，params 来自 Python `json.dumps`），不面向用户 JSON 工具。若未来要把 `format.json` 等用户工具移入 Rust，应引入成熟 `serde_json`（crate），不得用本解析器扩展。
4. **AES-256-GCM 候选（唯一允许的 crate 方向，本波不做）**：若未来试点密码学加速，必须：`Cargo.lock` 锁版本、记录 crate 名称/版本/许可证（如 `aes-gcm` 为 Apache-2.0 OR MIT）、确认仅构建期下载且运行时单文件分发、终端用户无需 Rust；用 NIST CAVP 向量与 Python `cryptography`/标准库路径做完整 parity；**禁止手写 AES/SHA/RSA 等密码学原语冒充实现**。任一网络/许可证条件不满足即跳过并在本文件记录阻塞。
5. **更多工具排序（基于 triage §5.3 与「先实测」原则）**：
   - 可继续基准：`text.frequency`/`text.stats`（大文本计数，注意 Python `str.count`/`Counter` 已在 C/哈希表实现，需先测是否真有收益）、`numeric.base`（大整数进制转换，Python 大整数转换为 C 实现，收益可能有限）、`format.json`（深嵌套/大 JSON，但依赖 serde_json，需先过 crate 门禁）。
   - 明确**不重写**：hashing（底层 OpenSSL/哈希 C 实现）、regex（Rust regex 与 PCRE 语义差异大且 Python 已是 C 引擎）、network（IO 等待主导）、xml/csv（标准库 C 加速 + 解析语义/错误兼容性风险）、cron（逻辑简单、耗时可忽略）、bytes、多数 encoding（编解码 C 表）、pbkdf2（`hashlib` OpenSSL C 实现）。
6. **分发方案（未来）**：当前二进制不入库，需本机 `cargo build`。若编排者决定分发预编译 sidecar，应把 gnu 产物放入 `toolbox/native/bin/x86_64-pc-windows-gnu/`（该目录已 gitignore，需显式 `git add -f` 或改忽略规则），并在 release 流程补充 Linux x86_64/macOS 构建与 SHA-256 校验；在那之前，未构建环境永远走 Python，不影响功能。
7. **Linux/macOS 未实测 native**：发现代码已做 triple 映射，但本波只在 Windows gnu 验证；vm 的 Linux 回归仅覆盖 Python 回退与跨平台纯 Python 测试。

---

## 11. 复现命令与交付文件清单

### 11.1 最终门禁（项目根，PowerShell 7）

```powershell
py -3 -B -m unittest discover -s tests -t . -q
python -B -m unittest discover -s tests -t . -q
node --test tests/js
# 8847 冒烟（用完回收进程树；禁止碰 8765/PID 1888=wslrelay）
py -3 -B -m toolbox --host 127.0.0.1 --port 8847 --no-browser
# 另起一个终端加 --no-native 跑第二轮
```

### 11.2 本波文件清单

新增：

- `toolbox/tools/_native.py`（Python 桥接，仅标准库）
- `toolbox/native/Cargo.toml`、`toolbox/native/Cargo.lock`（零第三方依赖，lock 仅含本包）、`toolbox/native/build.rs`、`toolbox/native/.cargo/config.toml`
- `toolbox/native/src/main.rs`、`json.rs`、`diff.rs`、`vm.rs`（std-only sidecar）
- `tests/test_native_parity.py`、`tests/test_http_native.py`
- `benchmarks/run_benchmarks.py`、`benchmarks/probe_thresholds.py`
- `benchmarks/results/benchmark-py3130.{json,md}`、`benchmark-py31316.{json,md}`、`threshold-probe-py3130.{json,md}`、`threshold-probe-py31316.{json,md}`
- `docs/RUST_PLAN.md`（本文件）

修改：

- `toolbox/tools/text/diff.py`（`_run_python` 权威实现 + 字符/中段 cells 双门路由，抽取共用 `_prepare`）
- `toolbox/tools/interpreter/stack_vm.py`（同上 + 13 错误码白名单）
- `toolbox/__main__.py`（`--no-native` 与启动状态行）
- `.gitignore`（忽略 `toolbox/native/target/`、`toolbox/native/bin/`、`benchmarks/.generated/`）
- `ARCH.md`、`README.md`、`HANDOFF.md`（文档与计数更新）

未纳入 git：`toolbox/native/target/`（构建产物，含约 390 KiB exe）、`toolbox/native/bin/`（预留）。

---

## 12. 2026-12-28 傍晚：扩量候选基准、排序与 MSVC 探测（压缩窗口，仅基准不改代码）

> 完整数据与方法：`audit/evening-rust-benchmark.md`（临时脚本在 `%TEMP%\evening-rust-bench\`，未入库）。本小节为结论留痕；本窗口未修改任何产品代码/测试。

### 12.1 候选排序（Python 权威实现代表输入中位耗时）

- **P0 `text.stats`**：10MB 混合文本 1474ms、1MB 145.9ms、17.6KiB 档 1.73ms；输出仅 9 个整数字段、无业务错误分支、线性 O(n)，parity 风险最低；难点为 `splitlines` 全边界、共享分词与汉字过滤。
- **P0 `text.frequency`**：10MB 1108ms、1MB 108.9ms；可与 stats 共享分词内核；额外风险为 Unicode lower、计数稳定排序、150k 宽词表响应约 2.2MB。
- **P1 `interpreter.brainfuck`**：约 10.8M 步/s，6.03M 步 551ms；u8 磁带语义简单，难点为步数口径与 cap 代理门控。
- **P1 `interpreter.lisp`**：300k 尾递归 4.5M 步 1525ms；闭包/ChainMap + 1000 位大整数 + 向下取整除法，工时高。
- **P1 `interpreter.expression`**：20k 语句 274ms；f64 libm ULP/round（银行家舍入）、int/float 类型、3322 位整数、错误位置，风险中高。
- **否决 `numeric.base`**：16384 位最大档仅 0.56ms、4933 位十进制 0.36ms，收益≈0 且大整数 parity 风险高。
- **本波否决 `format.json`**：1MB 222.6ms、8.7MB 1916.6ms 虽有收益，但零依赖须手写无损数字词法+精确美化+行列错误；现有 `toolbox/native/src/json.rs` 的 `Value` 仅 i64/f64，会丢 `1.000`/`1e3`/大整数；预估 240–360 分钟、收益不确定（2–4×），建议维持 Python（标准库 C 实现）。

### 12.2 桥地板与门控初值

- `--version` 握手约 7.356ms；长连接稳态单请求中位约 0.0544ms；Python 微调用 0.004–0.007ms。
- 门控应让 Python 工作量 ≥ 约 1–2ms 的输入过桥；`text.stats`/`text.frequency` 为线性扫描、无需结构门，**字符门初值 16384 个 Unicode 码点**，阈值由测试锁定后再用形态矩阵校准；小输入留 Python 避免 IPC 地板导致负加速。
- P1 候选门控初值（实现时以探针复跑校准）：brainfuck `step_limit >= 200000` 或程序 ≥16KiB；lisp/expression `step_limit >= 200000` 或程序 ≥32KiB；注意 BF 的步数口径与 cap 代理、expression 的 f64 舍入与错误位置 parity。
- 接入仍走 `toolbox/tools/_native.py` 桥 + 候选发现/超时 kill+wait/熔断/孤儿回收 + `TOOLBOX_NO_NATIVE=1`/`--no-native` 静默回退；parity 测试对同批输入比较完整 JSON 信封（含错误 code/details、输出顺序、UTF-8、整数边界）；零第三方 crate；gnu 重建命令同 §11.1。完整落地预估每个模块 75–100 分钟。

### 12.3 MSVC 探测结论（2026-12-28 16:46）

- 本机无 `vswhere.exe`、`where link.exe` 无结果；`cargo build --release --target x86_64-pc-windows-msvc` 失败 exit 101：`error: linker 'link.exe' not found`（标准库 target 已装，缺 VS/BuildTools 的 VC++ 工具链与 Windows SDK）。日志：`%TEMP%\msvc-build-evening.log`。
- 限时 15 分钟内未启动 winget 长安装（数 GB、可能 UAC）。手动安装（管理员 PowerShell）：

```powershell
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-source-agreements --accept-package-agreements --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

装后 `rustup target add x86_64-pc-windows-msvc` 再构建，并对 gnu/msvc 两产物跑同一套 parity/HTTP 冒烟、对比体积与 `dumpbin /dependents`（或 `D:\mingw64\bin\objdump.exe -p`）依赖。**当前官方分发路线维持 gnu 静态单文件（约 399KB，仅依赖系统 DLL，见 §7.3）。**

### 12.4 续作批次复测（2026-12-28 18:54）与装后验证手册

> **【2026-12-28 21:20 决策：本节装后手册不再执行】** 用户拍板放弃 MSVC 路线：不安装 VS Build Tools、不做 msvc 构建/parity/DLL 对比；Windows 原生加速统一 gnu 静态单文件（§7.3）。以下复测记录与 winget/验证步骤仅作历史存档。

18:54 只读复测（未安装、未改系统），结论与 §12.3 完全一致，MSVC 工具链仍缺失：

| 检查项 | 实测结果 |
| --- | --- |
| `C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe` | 不存在（VS Installer 目录缺失） |
| `where.exe link.exe`（PATH） | 未找到 |
| `C:\Program Files\Microsoft Visual Studio\2022\` | 目录存在但为**空目录**（无 edition、无 `VC\Tools\MSVC`、无 cl.exe），属残留 |
| `C:\Program Files (x86)\Windows Kits\10\` | 仅 `UnionMetadata`，无 `Include`/`Lib`（无 Windows SDK 头文件与库） |
| `winget list --id Microsoft.VisualStudio.2022.BuildTools` | 「找不到匹配的已安装程序包」；全量列表仅见 VS Code (User) 1.151.1 |
| `rustup target list --installed` | `x86_64-pc-windows-gnu`、`x86_64-pc-windows-msvc`（仅 Rust 标准库 target，缺链接器仍不可构建） |

本批**不擅自执行**数 GB 的 winget 安装（可能弹 UAC、耗时长）。需用户在场、以**管理员身份打开 PowerShell 7** 执行 §12.3 的 `winget install --id Microsoft.VisualStudio.2022.BuildTools ...` 命令（勾选 VCTools 工作负载与 Recommended 组件，含 MSVC 编译器与 Windows 11 SDK）。安装完成后**新开一个 PowerShell**（刷新 PATH 与 `vswhere` 环境），按下列步骤验证；全程不改动 gnu 路线：

```powershell
# 0) 安装后自检（新会话）
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 `
  -property installationPath
where.exe link.exe
where.exe cl.exe

# 1) 补 msvc target（标准库通常已随 rustup 安装，幂等）
rustup target add x86_64-pc-windows-msvc

# 2) 构建 msvc sidecar（在 toolbox/native 目录；cargo 默认 host 即 msvc）
Set-Location toolbox\native
cargo build --release --target x86_64-pc-windows-msvc
$msvcExe = "target\x86_64-pc-windows-msvc\release\toolbox-native.exe"
Get-Item $msvcExe | Select-Object FullName, Length, LastWriteTime

# 3) 强制桥接使用 msvc 产物跑全量门禁（发现顺序 gnu 优先，故必须用 TOOLBOX_NATIVE_BIN 显式指定）
Set-Location ..\..
$env:TOOLBOX_NATIVE_BIN = (Resolve-Path "toolbox\native\$msvcExe").Path
py -3 -B -m unittest discover -s tests -t . -q
python -B -m unittest discover -s tests -t . -q
node --test tests/js
# 成功标志：native parity/HTTP 用例实际走 msvc（stderr 可见 [native] ... ok，无 circuit open）；
# 可用 $env:TOOLBOX_NATIVE_TIMEOUT=5 复跑超时回退用例。
Remove-Item Env:\TOOLBOX_NATIVE_BIN

# 4) 与 gnu 产物对比体积与 DLL 导入表
$gnuExe = "toolbox\native\target\x86_64-pc-windows-gnu\release\toolbox-native.exe"
Get-Item $gnuExe, $msvcExe | Select-Object FullName, Length
D:\mingw64\bin\objdump.exe -p $gnuExe | Select-String "DLL Name"
D:\mingw64\bin\objdump.exe -p $msvcExe | Select-String "DLL Name"
# 预期：gnu 仅依赖系统 DLL（KERNEL32 等，可能含 msvcrt.dll）；
# msvc 产物通常额外依赖 VCRUNTIME140.dll 与 api-ms-win-crt-*（UCRT，Win10/11 自带），
# 若目标机器缺 VC++ Redistributable 需另行分发；记录实际差异到本小节。

# 5) HTTP 冒烟（用完即停，端口释放；禁止触碰 8765/PID 1888）
py -3 -B -m toolbox --host 127.0.0.1 --port 8874 --no-browser
# 另开终端：GET http://127.0.0.1:8874/api/tools 与一次 text.stats/text.frequency 调用，
# 确认响应正常且 stderr 无回退告警；随后 Ctrl+C 并确认端口释放、无 toolbox-native 孤儿。
```

说明：`_native.py` 的 Windows 候选发现顺序为 gnu 在前、msvc 在后（见 `toolbox/tools/_native.py` `_triples()`），因此即使 msvc 产物存在，默认仍优先 gnu；`TOOLBOX_NATIVE_BIN` 可绕过发现顺序强制指定，`TOOLBOX_NO_NATIVE=1` 可强制纯 Python。是否把默认顺序改为 msvc 或同时分发两产物，留待真实 msvc 构建与 parity/体积/DLL 对比数据出来后由用户决定；在那之前 gnu 单文件路线保持随时可用。
