# 第三方组件与来源记录

本文件列出 M1 已声明的直接依赖与工具来源，供后续整理完整分发许可使用。它不是对全部传递依赖许可证的完成审计，也不替代上游随附 LICENSE/NOTICE。最终 APK 分发前应按实际解析依赖补齐所需声明。

## M1 应用及测试依赖

| 组件 | 工程固定版本 | 上游来源／许可入口 |
|---|---|---|
| Kotlin／Compose compiler plugin | 2.1.20 | JetBrains Kotlin；https://github.com/JetBrains/kotlin |
| AndroidX Core KTX | 1.16.0 | AndroidX；https://android.googlesource.com/platform/frameworks/support/ |
| AndroidX Activity Compose | 1.10.1 | AndroidX；同上 |
| AndroidX Lifecycle Runtime／Runtime Compose | 2.9.0 | AndroidX；同上 |
| Compose UI、Material 3、调试 Tooling | BOM 2025.04.01 | AndroidX Compose；组件实际版本由固定 BOM 解析 |
| JUnit（仅测试） | 4.13.2 | https://github.com/junit-team/junit4 |

直接依赖声明以 `gradle/libs.versions.toml`、`app/build.gradle.kts` 为准。Kotlin 与 AndroidX 上游提供 Apache-2.0 许可；JUnit 4 上游提供 EPL-1.0。仍须以具体发布包随附文本、传递依赖与最终实际打包内容核对，不能用本表覆盖第三方通知。

## 构建工具

- Android Gradle Plugin 8.9.2、SDK Platform 35、Build Tools 35.0.0、Command-line Tools 12.0、Platform Tools 37.0.1：Android 官方分发；各包随附许可／NOTICE 保留在本机 SDK 中。本工程不将整个 SDK 再打包分发。
- Gradle 8.11.1：https://gradle.org/；Wrapper 固定官方分发 URL 和 SHA-256。首次安装镜像下载及官方摘要核验过程见 `docs/environment.md`。
- 本机构建复用 IntelliJ IDEA Community Edition 2023.1.2 附带 JetBrains Runtime 17.0.6；不随工程分发 JDK。

## 模型与人脸资料

M1 没有下载或打包 SCRFD、EdgeFace、MiniFASNet 等模型，也没有将上游示例图片或参与者人脸纳入工程。页面中的模型名只描述后续计划。

M2 经确认后，应分别记录源码、原权重与转换产物的来源、版本、SHA-256、许可文本及再分发决定；代码许可证不自动覆盖模型权重。权重许可未落实时不得将其放入公开仓库或声称可再分发。参与者图片、身份模板和密钥不进入 Git。

## M2 新增来源（本机研究，未公开分发权重）

- ONNX Runtime Android 1.20.0 / Python 1.20.0：Microsoft，MIT；https://github.com/microsoft/onnxruntime 。Android仅使用onnxruntime-android AAR，不混入桌面native包。
- AndroidX Test runner 1.6.2、ext:junit 1.2.1：Apache-2.0，仅测试依赖。
- 模型源码、权重、转换产物分别锁定于 `docs/models/source-lock.json`、`model-lock.json`、`ModelSpec.json`；许可文本/模型卡见 `docs/models/licenses/`，具体适用边界见 `docs/models/contracts.md`。模型不进入Git；本机测试APK不构成对外分发授权。
- 仅电脑转换环境：PyTorch/torchvision（BSD-style）、timm（Apache-2.0）、ONNX（Apache-2.0）、NumPy（BSD）、OpenCV（Apache-2.0）、Pillow（HPND）；精确版本和传递依赖见 tools/m2/requirements-lock.txt。第三方参考源码在忽略目录按固定commit获取，不冒充本项目原创代码。

## M3 本机检测

新增CameraX camera-camera2、camera-lifecycle、camera-view 1.4.2（AndroidX），固定版本见app/build.gradle.kts。主APK现在包含M2已锁定的SCRFD检测权重，不再只有测试APK包含模型；继续遵守InsightFace预训练非商业研究条款。本机安装不代表公开再分发已获许可。权重仍不进入Git，合法获取/转换入口保持M2脚本。
