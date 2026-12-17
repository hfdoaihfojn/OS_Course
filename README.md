# FaceOS Lab

操作系统课程综合实验项目：在 Android 真机（Redmi K90 Pro Max，Android 16 / API 36）上离线部署人脸检测、活体检测与身份识别，并基于这套链路实测了独立进程 IPC、线程并发、Semaphore 背压、CameraX I/O 事件链和计算图优化。

## 整体流程

前摄采集到的画面依次经过三个端侧模型（ONNX Runtime Android 1.20.0）：

- **SCRFD-500M-KPS**（`640×640 RGB`）：人脸检测与 5 关键点定位
- **MiniFASNetV2**（`80×80 BGR`，2.7× 扩框裁剪）：活体检测，连续 3 帧稳定判真人后才放行识别
- **EdgeFace-XXS**（`112×112 RGB`，5 点相似变换对齐）：提取特征并与本地模板做余弦相似度匹配

运行模式分两种：
- **课堂前摄模式**：在主进程内运行，拆分为相机采集线程、推理线程和 UI 主线程，界面可实时查看 PID/TID、可用许可、忙丢弃率、已应用帧数和各阶段耗时。
- **双进程对照模式**：把推理移到独立 `:ai` 进程（`PoolService`），主进程将输入写入共享内存槽，通过 Binder（AIDL）传递槽信息、请求与释放确认，并支持服务退出/请求超时后的恢复测试。

## 关键代码位置

- **摄像头与线程分工**：`app/src/main/java/com/faceoslab/camera/LiveScreen.kt`、`ClassroomMonitor.kt`
- **信号量与帧控**：`app/src/main/java/com/faceoslab/camera/CameraFrameGate.kt`、`app/src/main/java/com/faceoslab/ipc/RequestLedger.kt`
- **独立进程与 Binder IPC**：`app/src/main/AndroidManifest.xml`（声明 `:ai`）、`app/src/main/aidl/com/faceoslab/ipc/`、`PoolGateway.kt`、`PoolService.kt`
- **共享内存槽与故障恢复**：`SharedSlotClient.kt`、`SharedSlotService.kt`、`RecoveryCycle.kt`、`RecoveryActivity.kt`
- **推理与身份业务**：`app/src/main/java/com/faceoslab/core/inference/`、`app/src/main/java/com/faceoslab/identity/BusinessPipeline.kt`
- **实验脚本与 Perfetto SQL**：`tools/m6/`（含 `perfetto_request71.sql`、`perfetto_request73.sql`、`queue_replay.py` 等）

## 本地构建

环境要求：JDK 17、Android SDK Platform 35、Build Tools 35.0.0、Python 3.12（Gradle Wrapper 已固定为 8.11.1）。

模型权重未直接放进仓库，可按脚本自动拉取并校验哈希（来源与许可见 [contracts.md](docs/models/contracts.md)、[model-lock.json](docs/models/model-lock.json) 和 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)）：

```bash
# 1. 拉取并转换三模型，准备好 assets
python tools/m2/fetch_models.py
python tools/m2/export_validate.py
python tools/m3/prepare_assets.py
python tools/m4/prepare_assets.py

# 2. 构建调试包并运行单测与 lint（Windows 下把 ./gradlew 换成 .\gradlew.bat）
./gradlew assembleDebug testDebugUnitTest lintDebug
```

输出 APK 位于 `app/build/outputs/apk/debug/app-debug.apk`，可用 `python tools/verify_classroom_apk.py` 检查内置模型资产是否完整。

## 真机实测与复现材料

实验原始指标保存在 `docs/evidence/`，图表与 Perfetto 截图在 `docs/reports/`，脚本在 `tools/m6/`：

- **背压与排队（E5）**：队深同为 2、UI 更新率同为 4.20 次/秒时，满队列由“丢新帧”改为“丢旧帧”，平均排队时间从 457.15 ms 降到 43.93 ms；队深缩至 1 为 18.24 ms。
- **I/O 与内核调度（请求 71）**：应用队列等待 40.285 ms；工作线程在 CPU 6 的 190.724 ms 执行窗内离核仅 0.275 ms。
- **线程并行（E4 / 请求 73）**：`intra-op` 从 1 提到 2 可在 Perfetto 看到 CPU 6 与 CPU 0 并行重叠 37.78 ms，合计 CPU 从 212.32% 升至 237.17%，端到端 P95 仍接近 339 ms。
- **双进程与恢复（E2 / M5d）**：合成负载发送至服务接纳平均 0.274 ms，两进程合计平均 PSS 多约 41.62 MiB；服务退出和请求超时从通知到旧槽归还且新会话三模型核对通过分别耗时 1321 ms、1535 ms。
- **图优化（E1）**：8 轮交错测试中建会话平均多 6.26 ms，单次检测推理平均少 7.59 ms（收益集中在一对轮次），183 对现场同帧结果 100% 一致。

## 目录概览

```text
app/                    Android 源码、AIDL、单测与真机测试
docs/evidence/          各组对照实验的原始指标 JSON 与汇总
docs/models/            模型契约、SHA 锁与上游许可文件
docs/reports/           实验图表、Perfetto 截图与复现说明
tools/                  模型转换、实验统计与 Perfetto SQL 脚本
gradle/                 Gradle Wrapper 与依赖版本目录
```
