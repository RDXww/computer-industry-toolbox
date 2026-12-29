# R0 基准原始数据（benchmarks/run_benchmarks.py 自动生成）

- 生成时间：2026-12-28 05:11:51
- 机器：Windows-11-10.0.26300-SP0 / AMD64 / Intel64 Family 6 Model 183 Stepping 1, GenuineIntel
- Python：3.13.16（C:\Users\<user>\AppData\Local\Doubao\User Data\sandbox_runtime\bases\443d029cf52a32ab98529bf54f395ce1\python\python.exe）
- rustc：rustc 1.88.0 (6b00bc388 2025-06-23)；cargo：cargo 1.88.0 (873a06493 2025-05-10)；host：x86_64-pc-windows-msvc
- sidecar：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱\toolbox\native\target\x86_64-pc-windows-gnu\release\toolbox-native.exe`（389.0 KiB）
- version：`toolbox-native 0.1.0 rustc 1.101.0 target x86_64-pc-windows-gnu`

## text.diff（逐行 LCS，重复行输入）

| 档位 | 输入规模 | 后端 | 中位 ms | 最小 ms | 最大 ms | 结果 |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| small_1KB | 5.7 KiB / 180 行 | python | 0.586 | 0.577 | 0.617 | 98 changes |
| medium_64KB | 75.8 KiB / 2400 行 | python | 146.185 | 145.233 | 148.788 | 1300 changes |
| large_1MB | 1201.1 KiB / 38000 行 | python | 41187.058 | 40795.671 | 41764.764 | 20539 changes |

## interpreter.stack_vm（栈式 VM 循环）

| 档位 | 输入规模 | 后端 | 中位 ms | 最小 ms | 最大 ms | 结果 |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| small_45steps | 129 B / 14 行程序 | python | 0.032 | 0.029 | 0.047 | steps=45, out=10B |
| medium_1Msteps | 65 B / 10 行程序 | python | 192.938 | 188.401 | 193.952 | steps=1000002, out=0B |
| large_9p5Msteps | 66 B / 10 行程序 | python | 1747.233 | 1717.283 | 1776.55 | steps=9500002, out=0B |

## 加速比透视（Python 中位 / native 中位）

| 工具 | 档位 | Python ms | native ms | 加速比 | 结论 |
| --- | --- | ---: | ---: | ---: | --- |
| text.diff | small_1KB | 0.586 | — | — | 缺 native 列 |
| text.diff | medium_64KB | 146.185 | — | — | 缺 native 列 |
| text.diff | large_1MB | 41187.058 | — | — | 缺 native 列 |
| interpreter.stack_vm | small_45steps | 0.032 | — | — | 缺 native 列 |
| interpreter.stack_vm | medium_1Msteps | 192.938 | — | — | 缺 native 列 |
| interpreter.stack_vm | large_9p5Msteps | 1747.233 | — | — | 缺 native 列 |
