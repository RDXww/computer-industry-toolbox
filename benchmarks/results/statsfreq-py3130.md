# text.stats / text.frequency Rust 加速基准（自动生成）

- 生成时间：2026-12-28 19:02:51
- 机器：Windows-11-10.0.26300-SP0 / AMD64 / Intel64 Family 6 Model 183 Stepping 1, GenuineIntel
- Python：3.13.0（`~\AppData\Local\Programs\Python\Python313\python.exe`）
- PATH 默认 rustc：rustc 1.88.0 (6b00bc388 2025-06-23)；cargo：cargo 1.88.0 (873a06493 2025-05-10)
- gnu release 构建工具链：rustc rustc 1.101.0 (4fe83d837 2026-12-22)；cargo cargo 1.101.0 (6b5fa4792 2026-12-16)
- sidecar：`<PROJECT_ROOT>\toolbox\native\target\x86_64-pc-windows-gnu\release\toolbox-native.exe`（406.0 KiB）；version：`toolbox-native 0.1.0 rustc 1.101.0 target x86_64-pc-windows-gnu`
- 导入 DLL：`KERNEL32.dll`, `api-ms-win-core-synch-l1-2-0.dll`, `api-ms-win-crt-environment-l1-1-0.dll`, `api-ms-win-crt-heap-l1-1-0.dll`, `api-ms-win-crt-locale-l1-1-0.dll`, `api-ms-win-crt-math-l1-1-0.dll`, `api-ms-win-crt-private-l1-1-0.dll`, `api-ms-win-crt-runtime-l1-1-0.dll`, `api-ms-win-crt-stdio-l1-1-0.dll`, `api-ms-win-crt-string-l1-1-0.dll`, `bcryptprimitives.dll`, `ntdll.dll`
- MinGW 运行时 DLL：无
- 门控：原始 text 码点长度 ≥ **16384** 才尝试桥接；frequency 另有 75 个 Unicode 版本漂移码点（27 段）的保守 lower 能力门控。
- 计时为 `registry.run` 端到端（含参数绑定、JSON Lines IPC、Rust 扫描与结果校验）；`native_forced` 把阈值临时置 0，用于观测真实 Rust 通道耗时与加速比，**不代表生产命中率**；生产命中率见文末路由表。

## 1. 语料规模

| 语料 | 说明 | UTF-8 字节 | 码点数 |
| --- | --- | ---: | ---: |
| `mixed_17k` | 中英混合 + Unicode 边界，目标 17.6 KiB（门控加密档） | 18.7 KiB (19138) | 15022 |
| `mixed_1m` | 中英混合，目标 1 MiB UTF-8 | 1.00 MiB (1049856) | 824064 |
| `mixed_10m` | 中英混合，目标 10 MiB UTF-8 | 10.00 MiB (10487624) | 8232056 |
| `zh_1m` | 纯中文（含中文标点），目标 1 MiB UTF-8 | 1.00 MiB (1048800) | 350550 |
| `ascii_1m` | 纯 ASCII 英文技术词，目标 1 MiB UTF-8 | 1.00 MiB (1049610) | 1049610 |
| `emoji_1m` | emoji 密集（全部被分词器丢弃），目标 1 MiB UTF-8 | 1.00 MiB (1048728) | 427128 |
| `wide_vocab` | 150,000 不同纯字母 token 宽词表（frequency 重点） | 1.34 MiB (1399999) | 1399999 |

## 2. 计时与加速比（Python 权威 vs 强制过桥 native）

| 语料 | 工具 | cs | Python 中位 ms | Python min–max | native 中位 ms | native min–max | 加速比 | parity |
| --- | --- | --- | ---: | --- | ---: | --- | ---: | --- |
| `mixed_17k` | `stats` | 否 | 2.142 | 1.978–2.338 | 0.382 | 0.357–0.475 | 5.61× | PASS |
| `mixed_17k` | `frequency` | 否 | 1.702 | 1.536–2.562 | 0.885 | 0.797–1.063 | 1.92× | PASS |
| `mixed_1m` | `stats` | 否 | 115.462 | 115.014–116.952 | 16.049 | 15.742–16.168 | 7.19× | PASS |
| `mixed_1m` | `frequency` | 否 | 92.435 | 88.415–92.991 | 37.001 | 36.316–38.487 | 2.5× | PASS |
| `mixed_1m` | `frequency` | 是 | 86.68 | 86.154–88.988 | 20.715 | 20.469–21.19 | 4.18× | PASS |
| `mixed_10m` | `stats` | 否 | 1156.424 | 1156.24–1158.007 | 160.94 | 159.716–164.315 | 7.19× | PASS |
| `mixed_10m` | `frequency` | 否 | 896.009 | 890.595–958.503 | 373.287 | 371.748–378.944 | 2.4× | PASS |
| `zh_1m` | `stats` | 否 | 149.455 | 147.688–153.164 | 9.889 | 9.513–10.302 | 15.11× | PASS |
| `zh_1m` | `frequency` | 否 | 172.127 | 169.126–176.879 | 24.132 | 23.751–24.978 | 7.13× | PASS |
| `ascii_1m` | `stats` | 否 | 76.929 | 74.946–77.819 | 12.506 | 12.117–12.879 | 6.15× | PASS |
| `ascii_1m` | `frequency` | 否 | 42.452 | 42.052–43.475 | 34.777 | 34.616–35.773 | 1.22× | PASS |
| `emoji_1m` | `stats` | 否 | 95.089 | 94.104–95.819 | 10.531 | 10.277–10.924 | 9.03× | PASS |
| `emoji_1m` | `frequency` | 否 | 92.98 | 92.015–96.571 | 16.89 | 16.441–17.274 | 5.51× | PASS |
| `wide_vocab` | `stats` | 否 | 105.642 | 104.514–117.446 | 16.387 | 16.06–16.679 | 6.45× | PASS |
| `wide_vocab` | `frequency` | 否 | 94.442 | 93.256–95.227 | 132.668 | 127.854–137.614 | 0.71× | PASS |
| `wide_vocab` | `frequency` | 是 | 89.784 | 89.213–94.409 | 104.184 | 101.3–107.339 | 0.86× | PASS |

### 2.1 实测解读（非估算）

- 加速明显（≥1.05×）14 项；基本持平（0.95–1.05×）0 项；native 反而更慢（<0.95×）2 项。
- ⚠️ `wide_vocab` / `text.frequency`：native 132.668 ms vs Python 94.442 ms（0.71×）。该档为高基数/大响应（宽词表 150k 键、约 2 MB JSON），耗时主要在 Rust 序列化 + JSON Lines 传输 + Python 解析与结果校验，计数本身的加速被响应开销抵消；生产长度门控仍会过桥，后续可评估按不同词数/响应字节增加 cardinality 门控，当前静默回退保证正确性，仅极端宽词表场景有端到端负向开销。
- ⚠️ `wide_vocab` / `text.frequency` cs=True：native 104.184 ms vs Python 89.784 ms（0.86×）。该档为高基数/大响应（宽词表 150k 键、约 2 MB JSON），耗时主要在 Rust 序列化 + JSON Lines 传输 + Python 解析与结果校验，计数本身的加速被响应开销抵消；生产长度门控仍会过桥，后续可评估按不同词数/响应字节增加 cardinality 门控，当前静默回退保证正确性，仅极端宽词表场景有端到端负向开销。
- `text.stats` 在全部语料上均更快，最佳为 `zh_1m` 15.11×；该工具响应仅 9 个整数，无大响应抵消问题。

## 3. 生产门控路由（真实过桥计数）

总请求 26，过桥 20，命中率 **76.9%**（含刻意构造的 16383 码点下沿与能力门控回退用例；按语料的决策见下表）。

| 语料 | 工具 | 码点 | 过桥调用 | 决策 | 响应 ok |
| --- | --- | ---: | ---: | --- | --- |
| `mixed_17k` | `stats` | 15022 | 0/1 | below_threshold | None |
| `mixed_17k` | `frequency` | 15022 | 0/1 | below_threshold | None |
| `mixed_1m` | `stats` | 824064 | 1/1 | bridge | True |
| `mixed_1m` | `frequency` | 824064 | 1/1 | bridge | True |
| `mixed_10m` | `stats` | 8232056 | 1/1 | bridge | True |
| `mixed_10m` | `frequency` | 8232056 | 1/1 | bridge | True |
| `zh_1m` | `stats` | 350550 | 1/1 | bridge | True |
| `zh_1m` | `frequency` | 350550 | 1/1 | bridge | True |
| `ascii_1m` | `stats` | 1049610 | 1/1 | bridge | True |
| `ascii_1m` | `frequency` | 1049610 | 1/1 | bridge | True |
| `emoji_1m` | `stats` | 427128 | 1/1 | bridge | True |
| `emoji_1m` | `frequency` | 427128 | 1/1 | bridge | True |
| `wide_vocab` | `stats` | 1399999 | 1/1 | bridge | True |
| `wide_vocab` | `frequency` | 1399999 | 1/1 | bridge | True |

### 阈值上下沿（码点；CJK 3 字节/字、emoji 4 字节/字）

| 字符集 | 码点 | UTF-8 字节 | 工具 | 过桥调用 | 结果 |
| --- | ---: | ---: | --- | ---: | --- |
| cjk | 16383 | 49149 | `stats` | 0 | python |
| cjk | 16383 | 49149 | `frequency` | 0 | python |
| cjk | 16384 | 49152 | `stats` | 1 | bridge |
| cjk | 16384 | 49152 | `frequency` | 1 | bridge |
| cjk | 16385 | 49155 | `stats` | 1 | bridge |
| cjk | 16385 | 49155 | `frequency` | 1 | bridge |
| emoji | 16383 | 65532 | `stats` | 0 | python |
| emoji | 16383 | 65532 | `frequency` | 0 | python |
| emoji | 16384 | 65536 | `stats` | 1 | bridge |
| emoji | 16384 | 65536 | `frequency` | 1 | bridge |
| emoji | 16385 | 65540 | `stats` | 1 | bridge |
| emoji | 16385 | 65540 | `frequency` | 1 | bridge |

## 4. 基准内 parity 校验

- `mixed_17k` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `mixed_17k` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `mixed_1m` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `mixed_1m` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `mixed_1m` / `text.frequency` cs=True：PASS (py_ok=True, native_ok=True)
- `mixed_10m` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `mixed_10m` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `zh_1m` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `zh_1m` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `ascii_1m` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `ascii_1m` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `emoji_1m` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `emoji_1m` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `wide_vocab` / `text.stats`：PASS (py_ok=True, native_ok=True)
- `wide_vocab` / `text.frequency`：PASS (py_ok=True, native_ok=True)
- `wide_vocab` / `text.frequency` cs=True：PASS (py_ok=True, native_ok=True)
