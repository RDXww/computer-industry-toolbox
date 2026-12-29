# R0 基准原始数据（benchmarks/run_benchmarks.py 自动生成）

- 生成时间：2026-12-28 05:04:37
- 机器：Windows-11-10.0.26300-SP0 / AMD64 / Intel64 Family 6 Model 183 Stepping 1, GenuineIntel
- Python：3.13.0（C:\Users\<user>\AppData\Local\Programs\Python\Python313\python.exe）
- rustc：rustc 1.88.0 (6b00bc388 2025-06-23)；cargo：cargo 1.88.0 (873a06493 2025-05-10)；host：x86_64-pc-windows-msvc
- sidecar：`C:\Users\<user>\Desktop\本地AI\计算机行业工具箱\toolbox\native\target\x86_64-pc-windows-gnu\release\toolbox-native.exe`（389.0 KiB）
- version：`toolbox-native 0.1.0 rustc 1.101.0 target x86_64-pc-windows-gnu`
- `--version` 一次性握手：中位数 7.243 ms（min 6.732 ms）

## text.diff（逐行 LCS，重复行输入）

| 档位 | 输入规模 | 后端 | 中位 ms | 最小 ms | 最大 ms | 结果 |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| small_1KB | 5.7 KiB / 180 行 | python | 0.644 | 0.63 | 0.752 | 98 changes |
| medium_64KB | 75.8 KiB / 2400 行 | python | 158.122 | 155.96 | 158.617 | 1300 changes |
| large_1MB | 1201.1 KiB / 38000 行 | python | 44359.963 | 43848.251 | 44391.241 | 20539 changes |
| small_1KB | 5.7 KiB / 180 行 | native | 0.431 | 0.386 | 0.552 | 98 changes |
| medium_64KB | 75.8 KiB / 2400 行 | native | 13.969 | 13.494 | 14.438 | 1300 changes |
| large_1MB | 1201.1 KiB / 38000 行 | native | 3158.888 | 3125.472 | 3175.057 | 20539 changes |

## interpreter.stack_vm（栈式 VM 循环）

| 档位 | 输入规模 | 后端 | 中位 ms | 最小 ms | 最大 ms | 结果 |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| small_45steps | 129 B / 14 行程序 | python | 0.03 | 0.028 | 0.041 | steps=45, out=10B |
| medium_1Msteps | 65 B / 10 行程序 | python | 193.373 | 189.326 | 196.639 | steps=1000002, out=0B |
| large_9p5Msteps | 66 B / 10 行程序 | python | 1765.292 | 1745.628 | 1850.358 | steps=9500002, out=0B |
| small_45steps | 129 B / 14 行程序 | native | 0.175 | 0.122 | 0.314 | steps=45, out=10B |
| medium_1Msteps | 65 B / 10 行程序 | native | 3.967 | 3.636 | 4.025 | steps=1000002, out=0B |
| large_9p5Msteps | 66 B / 10 行程序 | native | 36.515 | 34.271 | 37.349 | steps=9500002, out=0B |

## 加速比透视（Python 中位 / native 中位）

| 工具 | 档位 | Python ms | native ms | 加速比 | 结论 |
| --- | --- | ---: | ---: | ---: | --- |
| text.diff | small_1KB | 0.644 | 0.431 | 1.49× | native 更快 |
| text.diff | medium_64KB | 158.122 | 13.969 | 11.32× | native 更快 |
| text.diff | large_1MB | 44359.963 | 3158.888 | 14.04× | native 更快 |
| interpreter.stack_vm | small_45steps | 0.03 | 0.175 | 0.17× | 负向开销 |
| interpreter.stack_vm | medium_1Msteps | 193.373 | 3.967 | 48.75× | native 更快 |
| interpreter.stack_vm | large_9p5Msteps | 1765.292 | 36.515 | 48.34× | native 更快 |

## 基准内 parity 校验（完整返回 dict 相等）

- text.diff / small_1KB：PASS (py_ok=True, native_ok=True)
- text.diff / medium_64KB：PASS (py_ok=True, native_ok=True)
- text.diff / large_1MB：PASS (py_ok=True, native_ok=True)
- interpreter.stack_vm / small_45steps：PASS (py_ok=True, native_ok=True)
- interpreter.stack_vm / medium_1Msteps：PASS (py_ok=True, native_ok=True)
- interpreter.stack_vm / large_9p5Msteps：PASS (py_ok=True, native_ok=True)
