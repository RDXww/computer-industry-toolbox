# text.stats / text.frequency Rust 加速基准（自动生成）

- 生成时间：2026-12-28 19:03:22
- 机器：Windows-11-10.0.26300-SP0 / AMD64 / Intel64 Family 6 Model 183 Stepping 1, GenuineIntel
- Python：3.13.16（`~\AppData\Local\Doubao\User Data\sandbox_runtime\bases\443d029cf52a32ab98529bf54f395ce1\python\python.exe`）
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
| `mixed_17k` | `stats` | 否 | 2.02 | 1.914–2.16 | 0.378 | 0.359–0.663 | 5.34× | PASS |
| `mixed_17k` | `frequency` | 否 | 1.612 | 1.461–1.808 | 0.843 | 0.796–0.911 | 1.91× | PASS |
| `mixed_1m` | `stats` | 否 | 108.256 | 105.87–112.364 | 16.054 | 15.612–16.351 | 6.74× | PASS |
| `mixed_1m` | `frequency` | 否 | 82.414 | 81.442–84.867 | 37.721 | 36.877–38.83 | 2.18× | PASS |
| `mixed_1m` | `frequency` | 是 | 76.074 | 75.446–77.991 | 20.965 | 20.692–22.661 | 3.63× | PASS |
| `mixed_10m` | `stats` | 否 | 1077.526 | 1075.6–1108.824 | 159.342 | 158.935–160.527 | 6.76× | PASS |
| `mixed_10m` | `frequency` | 否 | 835.485 | 827.092–838.362 | 378.013 | 370.49–378.183 | 2.21× | PASS |
| `zh_1m` | `stats` | 否 | 132.095 | 130.476–132.725 | 9.646 | 9.392–9.799 | 13.69× | PASS |
| `zh_1m` | `frequency` | 否 | 155.369 | 152.945–159.929 | 25.859 | 23.415–32.85 | 6.01× | PASS |
| `ascii_1m` | `stats` | 否 | 74.607 | 73.632–75.556 | 11.798 | 11.323–12.974 | 6.32× | PASS |
| `ascii_1m` | `frequency` | 否 | 39.599 | 38.713–40.97 | 34.879 | 34.578–35.603 | 1.14× | PASS |
| `emoji_1m` | `stats` | 否 | 93.909 | 93.549–95.868 | 10.278 | 10.111–10.606 | 9.14× | PASS |
| `emoji_1m` | `frequency` | 否 | 91.095 | 90.81–91.424 | 16.455 | 16.125–16.654 | 5.54× | PASS |
| `wide_vocab` | `stats` | 否 | 101.249 | 100.18–102.957 | 15.194 | 14.869–15.373 | 6.66× | PASS |
| `wide_vocab` | `frequency` | 否 | 87.962 | 86.661–89.383 | 126.968 | 125.035–129.581 | 0.69× | PASS |
| `wide_vocab` | `frequency` | 是 | 83.361 | 81.603–84.939 | 104.701 | 101.063–106.129 | 0.8× | PASS |

### 2.1 实测解读（非估算）

- 加速明显（≥1.05×）14 项；基本持平（0.95–1.05×）0 项；native 反而更慢（<0.95×）2 项。
- ⚠️ `wide_vocab` / `text.frequency`：native 126.968 ms vs Python 87.962 ms（0.69×）。该档为高基数/大响应（宽词表 150k 键、约 2 MB JSON），耗时主要在 Rust 序列化 + JSON Lines 传输 + Python 解析与结果校验，计数本身的加速被响应开销抵消；生产长度门控仍会过桥，后续可评估按不同词数/响应字节增加 cardinality 门控，当前静默回退保证正确性，仅极端宽词表场景有端到端负向开销。
- ⚠️ `wide_vocab` / `text.frequency` cs=True：native 104.701 ms vs Python 83.361 ms（0.8×）。该档为高基数/大响应（宽词表 150k 键、约 2 MB JSON），耗时主要在 Rust 序列化 + JSON Lines 传输 + Python 解析与结果校验，计数本身的加速被响应开销抵消；生产长度门控仍会过桥，后续可评估按不同词数/响应字节增加 cardinality 门控，当前静默回退保证正确性，仅极端宽词表场景有端到端负向开销。
- `text.stats` 在全部语料上均更快，最佳为 `zh_1m` 13.69×；该工具响应仅 9 个整数，无大响应抵消问题。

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
