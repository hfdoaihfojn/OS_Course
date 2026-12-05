# E0/E6 固定方向正式批次 v3

实现基线 b57280f，真机相机入口 da1554f，正式冻结 6a0733e。冻结清单 SHA-256 为 3e6e4d6f17fa72e911475490704b5ad5f968dc8e56bcee71b923c37f5b1ee843。设备 K90 Pro Max，ARM64，4 KB，隔离基准构建 ORT 1.20.0。两次预检共 46 帧，8 次 SCRFD 检测均为 NO_FACE。冻结前核对了实装双 APK 与三个模型。

|轮次|来源与监控|窗口 UI 数|入队前相机 OFFER/s|应用结果/s|UI 应用/s|相机回调到 UI 的 P95（ms）|全轮分派/物理释放|
|---|---|---:|---:|---:|---:|---:|---:|
|run-01|wall / regular|24|30.0|4.8|4.8|309.77|36/36|
|run-02|combined / regular|21|29.8|4.2|4.2|333.21|33/33|
|run-03|wall / regular|23|30.0|4.6|4.6|308.54|35/35|
|run-04|combined / regular|21|30.0|4.2|4.2|329.30|32/32|
|run-05|wall / monitor|24|30.2|4.8|4.8|305.75|36/36|
|run-06|wall / trace|23|30.0|4.6|4.6|310.06|36/36|

每轮有效窗口 5 秒，首个 UI 结果后的 2 秒预热单列。六轮共核对 1345 个 ImageProxy、208 次分派和 208 次物理释放。所有实到帧均为 640×480、0°。墙面轮用真实相机输入，仅执行 SCRFD；组合轮保留真实墙面的相机转换开销，服务端用固定合成正例执行全部三模型。各项样本数、平均、P50/P95、模型 Run、队列、丢弃、窗口及分进程 CPU/PSS/FD/线程统计见各轮 metrics.json。监控和跟踪各一次，仅作描述性比较。

第六轮真实墙面请求 71，主 PID 6150、服务 PID 6228、工作 TID 6357。原始 Perfetto 完整性检查通过，匹配一次 Binder 事务；工作段 190.724 ms，其中在 CPU 上 190.449 ms、离开 CPU 0.275 ms。UI_APPLIED 是应用回调。原始系统轨迹留在本地，公开切片重新提取的请求证据与原件一致。

两项真机前置测试分别见 m2.txt、reference-test.txt。六轮正式审计通过，全部 metrics.json 已逐字段复算。首次离线比对直接比较内存对象与 JSON 解析对象触发断言；按相同 JSON 表示比对后六轮字段差异均为空。旧批次首帧 270° 的停止记录仍独立保留。本次未重建 APK、未重跑 lint；建议窄范围 E0/E6 提交独立复核。

## 复算

在包根目录执行 `python tools/m6/audit_request.py docs/evidence/m6/e0-e6-fixed-v3/run-01 --formal`，依次将轮号改至 06。具备项目 Perfetto protobuf 依赖时，运行 `python tools/m6/request_trace.py docs/evidence/m6/e0-e6-fixed-v3/run-06/request-public.pftrace docs/evidence/m6/e0-e6-fixed-v3/run-06 --formal`。原始轨迹完整性与原件 SHA 见 trace-integrity.json；公开片段用于请求级复算。
