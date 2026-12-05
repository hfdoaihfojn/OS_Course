package com.faceoslab.device

import android.Manifest
import android.app.ActivityManager
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.graphics.ImageFormat
import android.graphics.SurfaceTexture
import android.hardware.camera2.CameraAccessException
import android.hardware.camera2.CameraCharacteristics
import android.hardware.camera2.CameraManager
import android.os.BatteryManager
import android.os.Build
import android.os.PowerManager
import android.os.Process
import android.os.SystemClock
import android.system.Os
import android.system.OsConstants
import android.util.Size

/** Read-only queries. Never opens a camera, starts inference, or records frames. */
class DeviceInfoCollector(context: Context) {
    private val context = context.applicationContext

    /** Invoke off the UI thread; obtain mainThreadTid on the Activity's main thread. */
    fun collect(mainThreadTid: Int): DeviceSnapshot {
        val startedAt = SystemClock.elapsedRealtimeNanos()
        val fields = mutableListOf<DeviceField>()
        fields.addValue("process.pid", "本进程 PID", Process.myPid().toString(), "android.os.Process.myPid")
        fields.addValue(
            "process.main_tid", "主线程 TID", mainThreadTid.takeIf { it > 0 }?.toString(),
            "Activity 主线程调用 android.os.Process.myTid",
        )
        fields.addBuild("device.manufacturer", "制造商", Build.MANUFACTURER, "Build.MANUFACTURER")
        fields.addBuild("device.brand", "品牌", Build.BRAND, "Build.BRAND")
        fields.addBuild("device.model", "设备型号（系统报告）", Build.MODEL, "Build.MODEL")
        fields.addBuild("device.product", "产品代号", Build.PRODUCT, "Build.PRODUCT")
        fields.addBuild("system.android", "Android 版本", Build.VERSION.RELEASE, "Build.VERSION.RELEASE")
        fields.addValue("system.api", "Android API", Build.VERSION.SDK_INT.toString(), "Build.VERSION.SDK_INT")
        fields.addBuild("system.build", "系统构建版本", Build.DISPLAY, "Build.DISPLAY")
        fields.addBuild("system.incremental", "增量构建版本", Build.VERSION.INCREMENTAL, "Build.VERSION.INCREMENTAL")
        fields.addBuild("system.security_patch", "安全补丁日期", Build.VERSION.SECURITY_PATCH, "Build.VERSION.SECURITY_PATCH")
        fields.addValue(
            "device.abis", "支持的 ABI", Build.SUPPORTED_ABIS.joinToString(", ").ifBlank { null },
            "Build.SUPPORTED_ABIS", "系统报告的 ABI 列表。",
        )
        fields.read("system.page_size_bytes", "系统页大小（字节）", "Os.sysconf(OsConstants._SC_PAGESIZE)") {
            Os.sysconf(OsConstants._SC_PAGESIZE).takeIf { it > 0 }?.toString()
        }
        fields.read("device.total_memory_bytes", "系统可见总内存（字节）", "ActivityManager.MemoryInfo.totalMem") {
            context.getSystemService(ActivityManager::class.java)?.let { manager ->
                ActivityManager.MemoryInfo().also(manager::getMemoryInfo).totalMem
                    .takeIf { it > 0 }?.toString()
            }
        }
        collectCamera(fields)
        collectThermal(fields)
        collectBattery(fields)
        fields.missing("process.ai_pid", "AI 进程 PID", "摘要读取当前进程", "服务 PID 可在实验页连接双进程通信测试后查看。")
        fields.missing("process.cpu", "进程 CPU 占用", "单次设备摘要", "打开前摄与课堂系统状态可查看区间 CPU 占用。")
        fields.read("process.pss", "本进程 PSS（KiB）", "android.os.Debug.getMemoryInfo",
            "刷新摘要时采样；包括本进程独占内存以及按比例分摊的共享内存。") {
            val memory = android.os.Debug.MemoryInfo()
            android.os.Debug.getMemoryInfo(memory)
            memory.totalPss.takeIf { it > 0 }?.toString()
        }
        fields.missing("trace.perfetto", "Perfetto 数据源与事件", "设备摘要未开启系统跟踪")
        fields.missing("inference.backend", "模型后端能力", "设备摘要未运行模型", "普通版课堂前摄使用 ONNX Runtime CPU。")
        return DeviceSnapshot(startedAt, fields)
    }

    private fun collectCamera(fields: MutableList<DeviceField>) {
        fields.addValue(
            "camera.permission", "相机权限（采集时）",
            if (context.checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) "已授权" else "未授权",
            "Context.checkSelfPermission(CAMERA)",
            "这里只查询公开能力元数据，不打开摄像头；权限状态以实时页为准。",
        )
        fields.missing("camera.negotiated_size", "实际协商分辨率", "设备摘要不绑定 CameraX", "下列尺寸均为候选能力，不是实际输出。")
        fields.missing("camera.actual_fps", "实际帧率", "设备摘要不接收相机帧")
        fields.missing("camera.actual_timestamp", "实际图像时间戳", "设备摘要不接收相机帧")
        val source = "CameraManager.cameraIdList + CameraCharacteristics.LENS_FACING"
        val manager = context.getSystemService(CameraManager::class.java)
        if (manager == null) {
            fields.addUnavailable("camera.front_ids", "前摄 ID", source, "系统未提供 CameraManager。")
            return
        }
        try {
            val frontIds = mutableListOf<String>()
            var incomplete = false
            manager.cameraIdList.forEach { id ->
                try {
                    val characteristics = manager.getCameraCharacteristics(id)
                    val facing = characteristics[CameraCharacteristics.LENS_FACING]
                    if (facing == null) {
                        incomplete = true
                        fields.addUnavailable("camera.$id.facing", "相机 $id 朝向", "CameraCharacteristics.LENS_FACING", "驱动未返回朝向，无法判断是否为前摄。")
                    } else if (facing == CameraCharacteristics.LENS_FACING_FRONT) {
                        frontIds += id
                        collectFrontCamera(fields, id, characteristics)
                    }
                } catch (error: Exception) {
                    incomplete = true
                    fields.addUnavailable("camera.$id.metadata", "相机 $id 能力", "CameraManager.getCameraCharacteristics", errorNote(error))
                }
            }
            if (incomplete) {
                fields.addUnavailable("camera.front_ids", "前摄 ID（完整列表）", source, "部分相机元数据无法读取；已确认前摄 ID：${frontIds.joinToString().ifBlank { "无" }}。")
            } else {
                fields.addValue("camera.front_ids", "前摄 ID", frontIds.joinToString().ifBlank { "无前摄 ID" }, source, "系统向本应用公开的前摄列表，不推断隐藏的物理摄像头。")
            }
        } catch (error: Exception) {
            fields.addUnavailable("camera.front_ids", "前摄 ID", source, errorNote(error))
        }
    }

    private fun collectFrontCamera(fields: MutableList<DeviceField>, id: String, characteristics: CameraCharacteristics) {
        val streamSource = "CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP"
        val candidateNote = "驱动公开的候选输出尺寸；未绑定 CameraX，不代表实际协商尺寸。"
        fields.read("camera.$id.yuv_sizes", "前摄 $id YUV 候选尺寸", "$streamSource / YUV_420_888", candidateNote) {
            formatSizes(characteristics[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]?.getOutputSizes(ImageFormat.YUV_420_888))
        }
        fields.read("camera.$id.jpeg_sizes", "前摄 $id JPEG 候选尺寸", "$streamSource / JPEG", candidateNote) {
            formatSizes(characteristics[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]?.getOutputSizes(ImageFormat.JPEG))
        }
        fields.read("camera.$id.preview_sizes", "前摄 $id 预览候选尺寸", "$streamSource / SurfaceTexture", candidateNote) {
            formatSizes(characteristics[CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP]?.getOutputSizes(SurfaceTexture::class.java))
        }
        fields.read("camera.$id.ae_fps_ranges", "前摄 $id AE 候选帧率范围", "CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES", "单位 fps；可请求范围，不代表当前帧率或任意尺寸下的保证。") {
            characteristics[CameraCharacteristics.CONTROL_AE_AVAILABLE_TARGET_FPS_RANGES]
                ?.joinToString(", ") { "${it.lower}..${it.upper}" }?.ifBlank { null }
        }
        fields.read("camera.$id.timestamp_source", "前摄 $id 时间戳来源", "CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE", "相机元数据；实际帧的时间戳来自图像回调。") {
            when (val value = characteristics[CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE]) {
                null -> null
                CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_REALTIME -> "REALTIME：与 elapsedRealtimeNanos 相同时间基准"
                CameraCharacteristics.SENSOR_INFO_TIMESTAMP_SOURCE_UNKNOWN -> "UNKNOWN：驱动未声明可与系统单调时钟直接比较"
                else -> "未识别的驱动枚举值 ($value)"
            }
        }
    }

    private fun collectThermal(fields: MutableList<DeviceField>) {
        val source = "PowerManager.currentThermalStatus (API 29+)"
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q) {
            fields += DeviceField("device.thermal_status", "系统热状态", null, source, Availability.UNSUPPORTED, "系统 API 小于 29。")
            return
        }
        fields.read("device.thermal_status", "系统热状态（API 返回）", source, "这是系统接口返回的热等级，不是芯片温度或功耗测量。") {
            context.getSystemService(PowerManager::class.java)?.currentThermalStatus?.let { value ->
                when (value) {
                    PowerManager.THERMAL_STATUS_NONE -> "NONE：未报告热限制"
                    PowerManager.THERMAL_STATUS_LIGHT -> "LIGHT：轻度"
                    PowerManager.THERMAL_STATUS_MODERATE -> "MODERATE：中度"
                    PowerManager.THERMAL_STATUS_SEVERE -> "SEVERE：严重"
                    PowerManager.THERMAL_STATUS_CRITICAL -> "CRITICAL：临界"
                    PowerManager.THERMAL_STATUS_EMERGENCY -> "EMERGENCY：紧急"
                    PowerManager.THERMAL_STATUS_SHUTDOWN -> "SHUTDOWN：关机级别"
                    else -> "未识别的系统热等级 ($value)"
                }
            }
        }
    }

    private fun collectBattery(fields: MutableList<DeviceField>) {
        val source = "Intent.ACTION_BATTERY_CHANGED sticky broadcast"
        fields.missing("device.power_watts", "设备功耗", "设备摘要未测量功率", "电池电量不等同于瞬时功耗。")
        try {
            val intent = context.registerReceiver(null, IntentFilter(Intent.ACTION_BATTERY_CHANGED))
            if (intent == null) {
                fields.addUnavailable("device.battery_interface", "电池接口", source, "系统未返回电池广播。")
                return
            }
            fields.addValue("device.battery_interface", "电池接口", "已读到系统电池广播", source)
            val level = intent.getIntExtra(BatteryManager.EXTRA_LEVEL, -1)
            val scale = intent.getIntExtra(BatteryManager.EXTRA_SCALE, -1)
            val percent = if (scale > 0 && level in 0..scale) "${level * 100L / scale}%" else null
            fields.addValue("device.battery_percent", "电池电量", percent, "$source / EXTRA_LEVEL, EXTRA_SCALE")
            val plugged = intent.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1)
            fields.addValue("device.battery_power", "电池供电状态", when (plugged) {
                -1 -> null
                0 -> "未接外部电源"
                BatteryManager.BATTERY_PLUGGED_AC -> "交流电源"
                BatteryManager.BATTERY_PLUGGED_USB -> "USB 电源"
                BatteryManager.BATTERY_PLUGGED_WIRELESS -> "无线电源"
                else -> "系统报告的外部供电类型 ($plugged)"
            }, "$source / EXTRA_PLUGGED")
        } catch (error: Exception) {
            fields.addUnavailable("device.battery_interface", "电池接口", source, errorNote(error))
        }
    }

    private fun formatSizes(sizes: Array<Size>?): String? = sizes
        ?.sortedWith(compareByDescending<Size> { it.width.toLong() * it.height }.thenByDescending { it.width })
        ?.joinToString(", ") { "${it.width}×${it.height}" }?.ifBlank { null }

    private fun MutableList<DeviceField>.addBuild(key: String, label: String, value: String, source: String) =
        addValue(key, label, value.takeUnless { it.isBlank() || it == Build.UNKNOWN }, source)

    private fun MutableList<DeviceField>.addValue(key: String, label: String, value: String?, source: String, note: String? = null) {
        add(DeviceField(key, label, value?.takeUnless { it.isBlank() }, source, if (value.isNullOrBlank()) Availability.UNAVAILABLE else Availability.AVAILABLE,
            note ?: if (value.isNullOrBlank()) "接口未返回可用值。" else null))
    }

    private fun MutableList<DeviceField>.addUnavailable(key: String, label: String, source: String, note: String) {
        add(DeviceField(key, label, null, source, Availability.UNAVAILABLE, note))
    }

    private fun MutableList<DeviceField>.missing(key: String, label: String, source: String, note: String? = null) {
        add(DeviceField(key, label, null, source, Availability.NOT_COLLECTED, note))
    }

    private inline fun MutableList<DeviceField>.read(key: String, label: String, source: String, note: String? = null, query: () -> String?) {
        try {
            addValue(key, label, query(), source, note)
        } catch (error: Exception) {
            addUnavailable(key, label, source, errorNote(error))
        }
    }

    /** Avoid dumping system exception messages or identifiers to exports/logs. */
    private fun errorNote(error: Exception): String = when (error) {
        is SecurityException -> "系统拒绝访问；请检查权限或设备策略。"
        is CameraAccessException -> "相机服务查询失败（reason=${error.reason}）；可以稍后刷新。"
        else -> "接口查询失败（${error.javaClass.simpleName}）；可稍后刷新或通过 ADB 核查。"
    }
}
