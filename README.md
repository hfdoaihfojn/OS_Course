# FaceOS Lab · 工程接手入口

Android 操作系统课程实验，目标设备 Redmi K90 Pro Max（ARM64、Android 17、4 KB 页），普通包 ORT 1.20.0。正式工作目录为 `D:\操作系统实验\FaceOSLab`。

## 从这里开始

K90 已完成[四步课堂手测](docs/k90-classroom-check.md#当前课堂演示手测)，包括结束运行后首次打开及取消删除后匹配。玫红版已在 K90 [录下两次固定输入三模型推理](../交付预检/视频/K90-三模型端侧运行-20261205-232541.mp4)。当前普通包的 15 个课堂页面统一使用浅灰背景、白色分组卡片及蓝色主操作，系统读数使用等宽数字。[15 页 K90 实截](../交付预检/K90浅色界面评审-20261206/逐页查看.html) · [截图包](../交付预检/K90浅色界面评审-20261206.zip)。[离线回放](app/src/main/assets/course/replay.html)、[实验报告初稿](docs/reports/course-report-draft.md)及其[阅读版](docs/reports/course-report-draft.pdf)已同步三组现场数据。

独立重建记录对应 `d8454c4`。课堂版最近在电脑上补了启动图标与诊断跟踪收尾。E1 三组现场数据已在手机原安装导出，九份回执逐份核验一致。[源码与模型重建](docs/course-delivery.md#从-git-源码构建普通版) · [K90 八项课堂核查顺序](docs/k90-classroom-check.md)

等待 E1 第三组期间，电脑已补两项课堂功能。“实验 → K90 实验回放 → 丢旧帧还是丢新帧”增加相同分派机会下的队列积压对照；“推理服务退出与重连”在新会话验证成功后显示恢复耗时与前后服务 PID。回放可先在电脑阅读，新版应用已在 K90 完成八项设备核查。[桌面回放](app/src/main/assets/course/replay.html) · [恢复指标口径](docs/acceptance-m5d.md#判据与边界)

课程总报告初稿已将课堂识别、离线评价和系统对照放在同一份材料中。报告含两张由 K90 原始轨迹取得的 Perfetto 截图。[阅读版 PDF](docs/reports/course-report-draft.pdf) · [可编辑稿及证据链接](docs/reports/course-report-draft.md)

新版普通包的“实验 → K90 实验回放”可离线展开四组历史证据：请求 71 的摄像头时序、单双进程、三种背压策略、SCRFD 图优化。电脑可直接打开同一份页面。[打开实验回放](app/src/main/assets/course/replay.html) · [三模型实际输入图解](docs/reports/course-model-inputs.png) · [来源与复现方法](docs/course-delivery.md#实验回放与模型输入)

电脑构建的课堂版在“前摄 → 系统状态”显示当前帧的任务进度，并按最近 120 个已应用结果汇总检测、活体、特征耗时。预览边缘的人脸检测分数使用带底色的标签。[现场核查口径](docs/course-delivery.md#普通包的课堂功能与下一次装机核查) · [屏幕照片未形成判定的一例](docs/evidence/m6/e1-field-k90/INDEX.md#一例屏幕照片为何没有判成攻击)

普通 debug 包的“实验 → 推理服务退出与重连”支持重复运行固定输入，查看 IPC 计数与耗时，并分别模拟服务退出、请求超时。两种故障已分别在 K90 恢复，通知至验证恢复为 1321 ms 和 1535 ms（各一次）。[M5d 操作及验收口径](docs/acceptance-m5d.md) · [E1 三组匿名对照表](docs/evidence/m6/e1-field-k90/field-summary-3groups.md)

新版普通包的“实时 → 单身份课堂演示”集中提供注册和前摄匹配。识别结论、同帧耗时与可展开的系统读数分区显示，横屏可并排观察预览和读数。该布局已在电脑构建，K90 已完成新版八项设备核查。[操作与待核查项](docs/course-delivery.md#普通包的课堂功能与下一次装机核查)

课程提交物、从 Git 源码恢复三模型并构建普通 APK 的完整命令、工程贡献定位和背压实验图见[交付与复现指南](docs/course-delivery.md)。

最新普通包可在身份页分别管理课堂库与研究库，系统页可查看主进程 PSS，课堂监控可看最近结果的 P50/P95 和窗口绘制超预算次数。八项设备核查已在 K90 完成，手持操作和视觉精修另行核对。[入口、指标与核查步骤](docs/course-delivery.md#普通包的课堂功能与下一次装机核查)

课堂前摄面板还可查看实际单许可信号量、忙丢弃率和同一帧从回调到界面应用的四段耗时。新版本已在 K90 完成八项核查。[帧许可实现](app/src/main/java/com/faceoslab/camera/CameraFrameGate.kt) · [I/O 时序口径](docs/course-delivery.md#普通包的课堂功能与下一次装机核查)

2026-12-05 · K90 已完成三组各 3 次 E1 现场对照。183 对同帧的检测人数和最终判定均一致。未注册真人 3/3 曾明确判未知，0/3 误接。[三组完整结果](docs/evidence/m6/e1-field-k90/INDEX.md#三组完整现场结果)

2026-12-05 · K90 普通版“实时 → E1 同帧对照”已可分时段进行本人、未注册者及本人屏幕照片测试；每次在内存中对同一帧运行两种配置。[现场步骤](docs/evidence/m6/e1-field-k90/protocol.md) · [安装与合成验证](docs/evidence/m6/e1-field-k90/INDEX.md)

2026-12-05 · K90 普通包“系统 → 打开前摄与课堂系统状态”可查看课堂单进程的分析／推理线程、忙丢帧、CPU 与同帧阶段耗时；已有识别页也可随时展开。详见[操作及指标口径](docs/evidence/m4/classroom-monitor-k90-20261205/INDEX.md)。

2026-12-05 · K90 普通包现有“实时 → 单身份课堂演示”入口，支持独立课堂库注册、匹配、删除与活体提示。用户批准的阈值仅用于此项课程联调；实现、13 项真机合成与回归验证、手动操作步骤见[课堂联调记录](docs/evidence/m4/classroom-k90-20261205/INDEX.md)。真实参与者与攻击素材的现场验收另记。

1. 阅读 [协作规则](AGENTS.md) 和 [项目状态](PROJECT_STATUS.md)。先看状态文件页首的最新决定和第 3 节里程碑表；带日期的历史记录保留当时的结论。
2. 逐项对照父目录的[老师课程要求 PDF](../《操作系统》综合实验要求-2026年秋季学期.pdf)和[技术实施方案](../FaceOS-Lab-技术实施方案.md)。前者规定课程要求，后者记录工程计划。
3. 课堂准备可直接看[答辩彩排与源码定位](#k90-答辩彩排)。E1 已完成[固定输入预检](docs/evidence/m6/e1-graph-preflight/INDEX.md)、[SCRFD 八轮性能对照](docs/evidence/m6/e1-graph-performance/INDEX.md)及[合成样本的检测、身份与活体配对回放](docs/evidence/m6/e1-paired-results/INDEX.md)。真实同集业务精度仍待验证。其余已限定范围验收的实验与原始证据见下表。

| M6 实验 | 最近一次获准采用的证据 |
|---|---|
| E0 基线、E6 请求级 I/O | [六轮正式批次](docs/evidence/m6/e0-e6-fixed-v3/INDEX.md) |
| E2 单／双进程 | [八轮对照](docs/evidence/m6/e2-k90-v1/INDEX.md) |
| E4 线程配置与调度 | [ABBA、独立 Perfetto 与请求 73 的证据入口](docs/evidence/m6/e4-abba-v1/INDEX.md) · [请求 73 的双核并行时间图](docs/reports/e4-request73.png) |
| E5 限流与背压 | [十二轮对照](docs/evidence/m6/e5-k90-v1/INDEX.md) |

## 代码与本机资料

- Android 业务与双进程协议在 `app/src/main`，隔离相机诊断在 `app/src/cameraLab`，真机实验在 `app/src/androidTest` 和 `app/src/androidTestCameraLab`。按阶段查看 `tools/m2` 至 `tools/m6` 中对应的构建、采集与审计工具。
- 模型契约见 [M2 验收](docs/acceptance-m2.md)；CameraX 与对齐、离线评价分别见 [M3](docs/acceptance-m3.md)、[M4](docs/acceptance-m4.md)。共享内存、Semaphore 及所有权见 [M5b](docs/acceptance-m5b.md)、[M5c](docs/acceptance-m5c.md)。
- `docs/evidence` 按阶段保存实验记录，`docs/reports` 保存报告。审查包在父目录 `审查材料`。模型权重、完整系统轨迹及本机工具链的位置见[文件位置说明](docs/storage-layout.md)。新会话优先打开本机现有工程；单独克隆 Git 不含这些本机资产。
- M4 正式业务与安全注册、多身份 margin、M5d 仍开放。E4 的验收范围仅含两种 intra-op 配置对照与请求 73 的多核调度实例。下一项正式实验由用户另行决定。

## 系统状态从哪里看

按老师课程要求第 2–3 页逐项核对。下表依据当前源码及既有真机回执，2026-12-05 在电脑上复算了 E2 八轮归档。

| 入口 | 可以观察什么 | 仍需区分的指标 |
|---|---|---|
| 普通版 → 系统 → 打开前摄与课堂系统状态 | 真实前摄识别的主进程 PID，UI／分析／推理 TID，已应用、忙丢弃、CPU、Java 堆和各模型阶段耗时。K90 手测确认 PID 可见、已应用计数增长。[课堂实测](docs/evidence/m4/classroom-monitor-k90-20261205/INDEX.md) | 此路径使用单进程。占用 0/1 反映课堂分析是否忙，双进程队列和许可另有入口。 |
| 普通版 → 实验 → M5a 双进程通信测试 | 连接后发送 7，独立服务返回 15。新构建汇总连接状态、主／服务 PID、发送和成功次数，以及最近发送请求的三段读数；旧版已在 K90 验证协议，新摘要待装机核对。[界面实现](app/src/main/java/com/faceoslab/ipc/IpcTestActivity.kt) · [真机协议验证](docs/acceptance-m5a.md) | 两个单向读数分别为发送到服务接纳、结果发出到客户端收到；往返还含服务端 100 ms 测试等待。计数在新连接时清零，未发出的本地拒绝不计入。失败详情见同页日志。服务进程死亡后恢复仍待单独验证。 |
| 隔离诊断版 → M6 系统监控 · 合成输入 | 固定输入运行模型，可显示主／服务 PID、工作线程、逻辑／物理许可、队列深度、完成／丢弃／超时、结果 FPS 和分进程资源。[界面指标](app/src/cameraLab/java/com/faceoslab/ipc/DiagnosticMonitor.kt) · [真机验证](docs/reports/m6-request-stage.md) | 界面显示请求延迟。进一步拆分“提交到服务接纳”和“结果回调到客户端”可查 [E2 八轮对照](docs/evidence/m6/e2-k90-v1/INDEX.md)，两段都含 Binder 传送与线程调度。 |

## K90 答辩彩排

老师在课程要求第 6 页建议每组用 8–10 分钟完成汇报和演示。以下按 9 分钟安排。准备 K90 普通版、由本人同意展示的屏幕照片、电脑上的对应源码和两条请求记录。课堂库只容纳一个身份，现场若要从头演示注册，应由本人在彩排时决定何时删除既有模板，并核验删除后的提示。[课程要求](../《操作系统》综合实验要求-2026年秋季学期.pdf) · [注册与删除操作](docs/evidence/m4/classroom-k90-20261205/INDEX.md)

| 时间 | 操作 | 给老师看的证据 |
|---|---|---|
| 0–1 分钟 | 用一句话讲数据流，交代手机、页大小和运行时。 | 前摄帧先检测并定位人脸，通过质量与活体判断后匹配本地模板。 |
| 1–4 分钟 | “实时 → 单身份课堂演示”。空库时现场注册，确认后继续面对镜头；重开匹配，再依次展示真人、无人和另一屏幕上的本人照片。 | 指出人脸框、昵称或拒识提示、活体结果，按屏幕实际结果解释。未知人只在本人同意时参与。打印照片也已在 K90 手测，用户反馈表现与屏幕照片相近。[打印照片现场记录](docs/evidence/m4/classroom-k90-20261205/INDEX.md#打印照片手测) |
| 4–5 分钟 | “系统 → 打开前摄与课堂系统状态”。指出 PID、线程号和“已应用”，切换本人入镜与无人。 | K90 手测确认 PID 可见，已应用持续增加。无人帧也能产生有效检测结果。帧号标识本次请求，面板的“结果/秒”才是开窗平均速率。[读数口径](docs/evidence/m4/classroom-monitor-k90-20261205/INDEX.md) |
| 5–7 分钟 | 转到电脑，打开双进程实验的请求 71，再展示请求 73 的调度表。 | 请求 71 可跟到 Binder 事务和服务工作线程。请求 73 的 SCRFD 窗口中，一个候选线程与 worker 在不同 CPU 上重叠约 37.8 ms。两条记录来自不同批次，都可按请求编号复核。[请求 71](docs/evidence/m6/e0-e6-fixed-v3/INDEX.md) · [请求 73](docs/evidence/m6/e4-request73/INDEX.md) |
| 7–9 分钟 | 用背压对照解释队列策略，再定位下面的源码，最后交代尚待验证的场景和个人贡献。 | K90 合成三模型短窗口，三种策略均为 4.2 个 UI 结果/秒，Q1 丢旧的结果更新鲜。吞吐相近时，仍可用结果年龄衡量体验。当前默认 Q2 丢旧。[背压对照](docs/evidence/m6/e5-acceptance/INDEX.md) |

### 老师问到源码时

- **进程在哪里创建？** Android 按服务的 `android:process=":ai"` 声明，在绑定服务时按需创建 AI 进程。点开 `PoolGateway` 的 `bindService`，再看 `ISlotControl` 的 `registerSlot` 和 `readSlot`。普通课堂页显示本进程 PID；上述双进程证据来自独立实验路径。[服务声明](app/src/main/AndroidManifest.xml) · [绑定](app/src/main/java/com/faceoslab/ipc/PoolGateway.kt) · [AIDL](app/src/main/aidl/com/faceoslab/ipc/ISlotControl.aidl)
- **谁处理帧？** CameraX 将帧交给 `faceos-camera`，模型运行在 `faceos-inference`，主线程应用结果。硬件事件／驱动 → Camera HAL 和系统服务 → CameraX → 分析回调 → 推理 → UI。应用时间戳从收到回调起算，硬件中断发生时刻没有在该回调直接测得。[线程与回调](app/src/main/java/com/faceoslab/camera/LiveScreen.kt) · [真实请求 71 的 I/O 分层图](docs/reports/m6-camera-io-request71.md)
- **什么时候能处理下一个请求，什么时候能复用槽？** 双进程实验的 `RequestLedger.take()` 获取本进程的逻辑与物理许可。`terminal()` 归还逻辑许可，`released()` 核对请求、槽及代次后归还物理许可。一个请求即便已取消，远端也可能仍在读槽。跨进程归还由 Binder 回调协调。[许可与槽](app/src/main/java/com/faceoslab/ipc/RequestLedger.kt) · [回调协议](app/src/main/aidl/com/faceoslab/ipc/ISlotCallback.aidl)

<details>
<summary>M1–M3 历史说明、构建示例与设备联调记录</summary>

## M3 阶段原始说明

Android 原生实验工程，当前阶段为 CameraX 前摄与 SCRFD 实时检测闭环。M3 正在质量修复与补验，尚未整体验收放行；M4 未授权。仅使用获授权的本人实时画面本地检测，不保存或上传图像、不注册身份。

正式工程目录：`D:\操作系统实验\FaceOSLab`。包名：`com.faceoslab`；应用版本：`0.3.0-m3`。当前构建与真机状态见 [M3 验收记录](docs/acceptance-m3.md)，工具路径及探测依据见 [环境记录](docs/environment.md)。源码实现、构建通过和真机通过是三种不同证据。

## 当前功能

- Compose + Material 3，提供“实时、身份、系统、实验、诊断”五个中文页面及深浅主题。
- 实时页处理相机权限未申请、拒绝、已授权状态，并提供再次申请或应用权限设置入口。授权后可主动打开前摄检测，显示框、五点和人数；关闭检测返回主界面。
- 系统页显示真实 PID、主线程 TID；在后台查询设备型号、Android/API、ABI、页大小、系统可见总内存、前摄元数据、热状态和电池接口。
- 每项能力携带值、来源、可用性及说明；未知值用 `null`，未采集指标明确标示。
- 系统页和诊断页通过系统文件选择器导出 UTF-8 JSON 摘要，保存位置由用户选择。
- 前摄候选尺寸、AE 帧率范围和时间戳来源属于驱动元数据；实际协商尺寸、实际帧率和图像时间戳尚未采集。

已实现 CameraX 预览与 SCRFD 检测；尚未实现身份识别/PAD、身份库、AI 服务、AIDL、共享内存、Semaphore、性能实验及连续资源采样。页面不展示模拟推理或伪造性能数据。领域状态类型仅为后续实现保留词汇，不表示对应功能已经接入。

## 构建与安装

固定组合：JDK 17、AGP 8.9.2、Gradle 8.11.1、Kotlin/Compose compiler 2.1.20、Compose BOM 2025.04.01；`compileSdk=35`、`targetSdk=35`、`minSdk=27`、Build Tools 35.0.0。依赖版本集中于 `gradle/libs.versions.toml`。minSdk 27 为后续 SharedMemory 方案保留基础，本阶段未使用共享内存。

工程提供 `tools/build.ps1`，依次执行 assembleDebug、lintDebug、testDebugUnitTest。以下 PowerShell 命令使用本轮实际工具路径，只修改当前进程环境。换电脑时将路径改为实际 JDK、SDK 和可写缓存目录；不要提交本机路径、代理或签名配置。

```powershell
$taskWork = 'D:\操作系统实验\开发环境\faceos-lab-m1-m2\work'
$jdkPath = 'C:\Program Files\JetBrains\IntelliJ IDEA Community Edition 2023.1.2\jbr'
$sdkPath = Join-Path $taskWork 'android-sdk'
# 清除当前进程继承的旧变量，避免与 ANDROID_USER_HOME 的不同路径冲突。
Remove-Item Env:ANDROID_SDK_HOME -ErrorAction SilentlyContinue
Set-Location -LiteralPath 'D:\操作系统实验\FaceOSLab'
$buildOptions = @{
    JavaHome = $jdkPath
    AndroidSdk = $sdkPath
    GradleUserHome = Join-Path $taskWork 'gradle-home'
    AndroidUserHome = Join-Path $taskWork 'android-user'
    ProxyHost = '127.0.0.1'
    ProxyPort = 7897
    DirectMavenCentral = $true
}
.\tools\build.ps1 @buildOptions
```

`JavaHome`、`AndroidSdk` 是必填参数；缓存路径、代理及 `DirectMavenCentral` 可选。上例代理是本轮实际网络配置，其他环境请按需删除 `ProxyHost`、`ProxyPort`、`DirectMavenCentral` 三项。`DirectMavenCentral` 添加 `-Dhttp.nonProxyHosts=repo.maven.apache.org`，本轮 Maven Central 经代理出现 TLS 错误后采用直连。脚本只设置进程级 JAVA_HOME、ANDROID_HOME、GRADLE_USER_HOME、ANDROID_USER_HOME；并清除当前进程中旧的 ANDROID_SDK_HOME，避免路径冲突。脚本固定使用进程内 Kotlin 编译、2 个 worker，并关闭文件监视。

首次构建需要下载固定版本的 Gradle 与 Maven 依赖。Wrapper 保留官方分发地址，并校验固定 SHA-256。工程不提交本机代理配置；首次联网获取依赖不代表 App 需要网络权限。若 Windows 上出现 Gradle 缓存目录移动失败，可在环境变量已设置后使用 `--max-workers=2 --no-watch-fs` 重试相同任务；最终构建脚本已通过；详见验收证据。

成功构建后 APK 位于 `app\build\outputs\apk\debug\app-debug.apk`；lint 报告位于 `app\build\reports\lint-results-debug.html`；单元测试报告位于 `app\build\reports\tests\testDebugUnitTest\index.html`。历史 M1 基线（14f9f72）这些产物均已生成：assembleDebug、lintDebug 和 testDebugUnitTest 均通过；lint 为 0 错误、21 警告，12 项测试全部通过。

历史 M1 验证时目标手机已连接并授权，ADB 实测识别为 REDMI K90 Pro Max（系统型号 25102RKBEC），Android 16／API 36、arm64-v8a、页大小 4096 字节。已安装并启动 APK，用户确认五页、拒绝后重新授权和导出正常；ADB 复核了设备 JSON、重启后的授权状态。各项证据及未覆盖的边界见验收记录。

沙箱内的 ADB 5038 服务打开 USB 句柄时收到 Error 5 拒绝访问。现由用户在普通 PowerShell 启动官方 ADB 服务，使用独立端口 5039；这不是数据线或手机授权故障。以下是服务启动方式，已经运行时不要重复启动，保持该窗口打开：

```powershell
$adb = 'D:\操作系统实验\开发环境\faceos-lab-m1-m2\work\android-sdk\platform-tools\adb.exe'
& $adb -P 5039 nodaemon server
```

构建成功后，在另一个 PowerShell 中连接该本机服务并安装：

```powershell
$adb = 'D:\操作系统实验\开发环境\faceos-lab-m1-m2\work\android-sdk\platform-tools\adb.exe'
& $adb devices -l
# 将下列值替换为 devices 列表里已确认的目标手机序列号。
# 多台设备时先核对目标，不默认选择第一台。
$deviceSerial = '<已确认的目标手机序列号>'
Set-Location -LiteralPath 'D:\操作系统实验\FaceOSLab'
& $adb -s $deviceSerial install -r '.\app\build\outputs\apk\debug\app-debug.apk'
& $adb -s $deviceSerial shell am start -n 'com.faceoslab/.MainActivity'
```

当前已验证D盘ADB默认服务端口5037；早期5039连接方式仅属于历史环境记录。不要为排查连接终止其他应用或其他 ADB 服务。设备属性证据见 `docs/evidence/adb-device-properties.json`；测试操作与需留存的页面记录见验收文档。

JBR 17 在这台 Windows 上使用 GBK 读取 JVM 参数文件，因此 `gradle.properties` 不强制 daemon 为 UTF-8，避免中文路径导致测试类加载失败。源码、XML 和 JSON 仍使用 UTF-8；不要重新添加 `-Dfile.encoding=UTF-8` 到 Gradle daemon 参数。

## 设备摘要与隐私边界

采集时间为 `SystemClock.elapsedRealtimeNanos()`，表示本次查询开始时自开机起、包含休眠的单调时间，单位纳秒；不把它解释为日期。墙钟仅用于导出文件名。不同字段在一次查询期间依次读取，摘要并非同一瞬间的全设备快照。

导出状态包括 `AVAILABLE`、`UNAVAILABLE`、`UNSUPPORTED`、`NOT_COLLECTED`。值为 0 只有在接口真实返回且语义成立时才有效；缺失值为 `null`。设备信息是系统公开值，不等于商品规格、NPU 可用证明或模型兼容结论。电池电量不等于功耗，系统热等级不等于芯片温度。

业务危险权限仅 CAMERA；合并 Manifest 另有 AndroidX 的应用签名级内部广播保护权限 `com.faceoslab.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`；无 INTERNET、广泛存储或后台摄像权限。默认不记录摄像帧、人名、特征向量或设备序列号。摘要含设备与构建信息，导出前由用户主动选择路径。备份规则排除应用数据；厂商设备迁移行为仍需后续真机核对。

## 工程入口与阶段状态

- `app/src/main/java/com/faceoslab/MainActivity.kt`：五页、权限、生命周期刷新和导出。
- `app/src/main/java/com/faceoslab/DeviceExportViewModel.kt`：导出任务及旋转期间的反馈保留。
- `app/src/main/java/com/faceoslab/device/DeviceInfoCollector.kt`：只读设备能力查询。
- `app/src/main/java/com/faceoslab/device/DeviceSnapshot.kt`：字段、可用性约束及 JSON。
- `app/src/main/java/com/faceoslab/domain/LabState.kt`：有限领域状态及权限状态解析。
- `app/src/test/`：权限解析及摘要约束的单元测试；不替代 Android 真机测试。

以当前修订技术方案及PROJECT_STATUS.md为准：M1有条件放行，M2有条件关闭，M3正在质量修复与验收，M4未授权。身份/PAD、系统双进程和完整实验仍按后续门禁推进。

仓库不追踪模型权重；依法获取并验证的本机资产供构建使用，当前主App仅接入SCRFD，测试APK包含M2固定输入验证模型。不能由本机测试推断模型再分发许可。见[第三方说明](THIRD_PARTY_NOTICES.md)。

## M1 收尾与协作入口

工程根目录 `AGENTS.md` 与 `PROJECT_STATUS.md` 为正式协作规则和当前状态；C 盘交付草稿不再作为最新状态。收尾后的构建与真机结果见 `docs/acceptance-m1.md` 新增记录，历史 APK/源码包不代表最新修复版本。

未授权时保留用户主动申请和已申请后的设置兜底；系统不再弹窗不触发自动重试。`gradlew` 使用 LF，Git 执行位纳入版本控制；Linux/macOS 实际构建未验证。

## M2 固定输入验证入口

用户已于2026-11-10有条件放行M1并授权M2，M1延期项不关闭。M2使用官方锁定权重、PyTorch/官方ONNX参考、桌面ORT和Android CPU固定输入验证；步骤见 `tools/m2/README.md`，许可/契约见 `docs/models/contracts.md`，实时验收状态见 `docs/acceptance-m2.md`。M2固定输入模型用于测试APK；当前M3主App已正式接入SCRFD，M4身份/PAD业务尚未实现。

## M3 前摄检测（当前开发中）

M2已获用户有条件关闭，当前执行M3，阶段状态以PROJECT_STATUS.md为准。已有SCRFD转换产物时先执行`.local/m2/venv/Scripts/python.exe tools/m3/prepare_assets.py`，校验M2锁后复制到忽略目录`.local/m3/assets/m3`；再使用tools/m2/build.ps1执行现有完整构建。主APK新增本地SCRFD，身份/PAD仍不接入。

实时页主动打开前摄检测；返回/关闭释放，后台停止分析。只在已授权场景使用，不保存或上传图像。事件日志tag为FaceOSFrame，仅含ID/时间/PID/TID/状态。M3验收边界与已知慢响应见docs/acceptance-m3.md。不要将仓库中的旧M1/M2阶段说明当作当前功能快照。

M3补验入口：`tools/m3/run_quality.py --adb <D盘adb.exe> --serial <目标设备>`运行不打开真实相机的合成/故障测试，先验证APK资产并保存源码/安装摘要。需亮屏解锁和相机权限以覆盖已授权页面的故障路径。无权限测试单独在手动撤销权限后运行`M3PermissionTest`；本机需Instrumentation参数`-e foregroundSetup true`在测试进程内先打开主界面，默认不传可复现系统拒绝后台启动的45秒超时。不要关闭系统安全限制。测试后手动恢复权限。

</details>
