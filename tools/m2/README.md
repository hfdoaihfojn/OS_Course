# M2 复现步骤

在工程根目录执行；Python 3.12，JDK/SDK沿用M1。权重/环境/生成测试资产位于被Git忽略的 `.local/m2`。真实人脸资料不要放入此目录并提交Git。

```powershell
py -3.12 -m venv .local/m2/venv
.local/m2/venv/Scripts/python.exe -m pip install --extra-index-url https://download.pytorch.org/whl/cpu -r tools/m2/requirements-lock.txt
.local/m2/venv/Scripts/python.exe tools/m2/fetch_models.py
.local/m2/venv/Scripts/python.exe tools/m2/export_validate.py
```

`fetch_models.py` 校验固定commit源码与权重SHA；普通复现不使用 `--record-initial-hashes`。模型许可和用途见 docs/models/contracts.md。官方HF raw接口首次TLS失败，改同一revision的resolve接口成功，未禁用TLS校验。获取脚本只取 buffalo_sc 的检测权重，不加载其中的MobileFaceNet。

`export_validate.py` 严格加载官方模型，执行PyTorch/官方ONNX→桌面ORT，生成固定输入及参考输出。失败会返回非零，不能继续当作通过。原始输出在 `docs/evidence/m2/desktop-raw-outputs.npz`，每个输入的名称/hash与预处理误差在 fixture-manifest.json。输入为可重建合成图案，不是人脸或攻击测试集。

编译（依实际电脑填写路径）：

```powershell
$work = 'C:\Users\liu\Documents\Codex\2026-11-10\faceos-lab-m1-m2\work'
.\tools\m2\build.ps1 -JavaHome 'C:\Program Files\JetBrains\IntelliJ IDEA Community Edition 2023.1.2\jbr' -AndroidSdk "$work\android-sdk" -GradleUserHome "$work\gradle-home" -AndroidUserHome "$work\android-user" -ProxyHost 127.0.0.1 -ProxyPort 7897 -DirectMavenCentral
```

代理参数是本机配置，其他环境按需省略。脚本执行 clean、主包/测试包构建、lint和单测；不修改网络或lint门禁。模型资产只打包进androidTest测试APK，主App仍保留原有五页空状态，没有完整摄像头/身份/PAD业务。

手机连接并授权后（serial用 adb devices 返回值）：

```powershell
.local/m2/venv/Scripts/python.exe tools/m2/run_android.py --adb "$work\android-sdk\platform-tools\adb.exe" --serial <设备序列号>
```

脚本安装主App和测试包（后者 com.faceoslab.test，手机可能再次要求确认），核对本地/安装APK摘要，执行Instrumentation，回收原始输出。每次新建 android-日期时间 证据目录，失败保留 commands.json，不覆盖成功记录；最新已执行报告入口为 latest-android-run.txt。部署期间保持USB连接。只检查当前设备，不推断其他ABI/页大小兼容性。

输出逐头重新与原参考比对，另验embedding余弦、PAD概率/类别；对8次关闭重载的后5个样本进行资源初筛。资源阈值见 docs/models/resource-policy.json，数值误差阈值见 tolerances.json。阈值在相应首次测试前声明；资源初筛不替代长期压力测试。

正确性测试必须在更换权重、预处理、运行时或优化图后重跑。通过数值回归也不能省略授权真实图像、对齐与PAD场景测试。M2整体是否通过以 docs/acceptance-m2.md 为准，不能只看Gradle或模型加载成功。

桌面几何参考补验：`.local/m2/venv/Scripts/python.exe tools/m2/verify_geometry.py`。解析用例不替代真实图像与Android后处理验证。

独立合成几何补验：`.local/m2/venv/Scripts/python.exe tools/m2/test_geometry.py`。13项含官方对照；需要fetch_models获取锁定源码。它与verify_geometry.py的官方函数解析检查不同，不替代手机/真实图像验证。
