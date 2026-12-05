# M6 E4 · 四轮配置对照与独立 Perfetto

2026-12-05，用户确认 K90 两种 intra-op 配置的性能对照与 run-06 请求 73 多核调度展示有条件验收，决定提交 `d7a5c98`。两组预检获事前授权；其后四轮 ABBA 与两轮 Perfetto 在单独确认前执行，用户事后接受六轮用于限定分析。

| 范围 | 证据 |
|---|---|
| 两组预检与数值／串行检查 | [预检入口](../e4-intra-preflight/INDEX.md) |
| 四轮 ABBA | [协议](protocol.md)、[产物及顺序](freeze.json)、run-01 至 run-04 的 events、samples、seal、metrics 与 post |
| 两轮独立调度取证 | run-05、run-06；review 目录含两份脱敏轨迹、原件完整性摘要及选定请求的见证 |
| 请求 73 的辅助线程离线补证 | [报告与纳秒级片段](../e4-request73/INDEX.md) |
| 组间汇总与历史导出失败 | [逐轮与两臂汇总](review/comparison.json)、[首轮主机导出错误](review/export-error.txt)、[恢复输出](resume-output.txt) |

在工程根目录执行 `python -B tools/m6/compare_e4.py` 可从账本复算。仅前四轮进入组间常规性能均值。六轮手机实现为 `77db6f9`，主机导出修复为 `f899581`。预检使用另一份构建，见其 manifest。

公开资料取自已经复核的分组 ZIP，并按包内 SHA 核对。27 份本地原始命令、系统状态等记录保留在批次原路径，完整系统轨迹在本机 .local 目录。[本机原件清单](local-originals.json) 分别给出了相对路径、文件哈希及两份复核包的摘要。批次 .gitignore 只列这 27 个具体文件名。跨机器交接如需核查完整轨迹或原始主机日志，应使用原机或单独获准的本地副本。
