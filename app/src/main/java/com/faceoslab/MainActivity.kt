package com.faceoslab

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Bundle
import android.os.Process
import android.provider.Settings
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.colorResource
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.faceoslab.device.DeviceInfoCollector
import com.faceoslab.device.DeviceSnapshot
import com.faceoslab.domain.CameraPermissionState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val mainTid = Process.myTid()
        setContent {
            val base = if (isSystemInDarkTheme()) darkColorScheme() else lightColorScheme()
            val ink = colorResource(R.color.classroom_ink)
            val card = colorResource(R.color.classroom_card)
            val accent = colorResource(R.color.classroom_accent)
            val tint = colorResource(R.color.classroom_accent_soft)
            val colors = base.copy(
                primary = accent, onPrimary = colorResource(R.color.classroom_on_accent),
                surfaceTint = accent, secondaryContainer = tint, onSecondaryContainer = colorResource(R.color.classroom_on_soft),
                background = colorResource(R.color.classroom_canvas), onBackground = ink,
                surface = card, surfaceContainer = card, surfaceContainerHighest = card,
                onSurface = ink, onSurfaceVariant = colorResource(R.color.classroom_secondary),
                outline = colorResource(R.color.classroom_line)
            )
            MaterialTheme(colorScheme = colors) { FaceOSApp(this, mainTid) }
        }
    }
}

@Composable
private fun FaceOSApp(activity: ComponentActivity, mainTid: Int) {
    val pages = listOf("实时", "身份", "系统", "实验", "诊断")
    val classroomAvailable = remember { com.faceoslab.identity.ClassroomDemo.supported(activity) }
    val symbols = listOf("◎", "人", "≡", "∑", "⌕")
    var page by rememberSaveable { mutableIntStateOf(0) }
    val prefs = remember { activity.getSharedPreferences("permission_history", 0) }
    fun permissionGranted() = ContextCompat.checkSelfPermission(activity, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED
    var granted by remember { mutableStateOf(permissionGranted()) }
    var requested by remember { mutableStateOf(prefs.getBoolean("camera_requested", false)) }
    var rationale by remember { mutableStateOf(activity.shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)) }
    val permissionState = CameraPermissionState.resolve(granted, requested, rationale)
    var refresh by remember { mutableIntStateOf(0) }
    var snapshot by remember { mutableStateOf<DeviceSnapshot?>(null) }
    var collecting by remember { mutableStateOf(false) }
    var message by rememberSaveable { mutableStateOf<String?>(null) }
    var pendingJson by rememberSaveable { mutableStateOf<String?>(null) }
    val exporter = remember(activity) { ViewModelProvider(activity)[DeviceExportViewModel::class.java] }
    val exporting by exporter.busy.collectAsStateWithLifecycle()
    val exportMessage by exporter.message.collectAsStateWithLifecycle()
    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner) {
        val observer = LifecycleEventObserver { _, event ->
            if (event == Lifecycle.Event.ON_RESUME) {
                granted = permissionGranted()
                requested = prefs.getBoolean("camera_requested", false)
                rationale = activity.shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
            }
        }
        owner.lifecycle.addObserver(observer)
        onDispose { owner.lifecycle.removeObserver(observer) }
    }
    val permissionLauncher = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { allowed ->
        prefs.edit().putBoolean("camera_requested", true).apply()
        requested = true
        granted = allowed
        rationale = activity.shouldShowRequestPermissionRationale(Manifest.permission.CAMERA)
        refresh++
    }
    LaunchedEffect(granted, refresh) {
        collecting = true
        message = null
        try {
            snapshot = withContext(Dispatchers.IO) { DeviceInfoCollector(activity.applicationContext).collect(mainTid) }
        } catch (cancelled: CancellationException) {
            throw cancelled
        } catch (error: Exception) {
            snapshot = null
            message = "设备摘要采集失败：${error.javaClass.simpleName}，请稍后刷新"
        } finally { collecting = false }
    }
    val exportLauncher = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        val json = pendingJson
        pendingJson = null
        if (uri == null) message = "已取消导出"
        else if (json == null) message = "摘要已失效，请重新导出"
        else exporter.export(activity.applicationContext.contentResolver, uri, json)
    }
    fun export() {
        snapshot?.let {
            message = null
            exporter.clearFeedback()
            pendingJson = it.toJson()
            // Wall clock is used only for the human-readable filename.
            val date = SimpleDateFormat("yyyyMMdd-HHmmss", Locale.ROOT).format(Date())
            exportLauncher.launch("FaceOSLab-device-$date.json")
        }
    }
    Scaffold(bottomBar = {
        NavigationBar {
            pages.forEachIndexed { index, title ->
                NavigationBarItem(selected = page == index, onClick = { page = index },
                    icon = { Text(symbols[index]) }, label = { Text(title) })
            }
        }
    }) { padding ->
        LazyColumn(modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(20.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            item {
                Surface(modifier = Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.extraLarge,
                    color = colorResource(R.color.classroom_feature), contentColor = colorResource(R.color.classroom_on_feature)) {
                    Column(Modifier.padding(horizontal = 22.dp, vertical = 16.dp)) {
                        Text("FaceOS Lab", style = MaterialTheme.typography.labelLarge, color = colorResource(R.color.classroom_feature_detail))
                        Text(pages[page], style = MaterialTheme.typography.headlineLarge)
                        Text("前摄人脸分析与操作系统实验", style = MaterialTheme.typography.bodyMedium)
                    }
                }
                message?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
                exportMessage?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
            }
            when (page) {
                0 -> {
                    if (classroomAvailable) {
                        item { Button(onClick = { activity.startActivity(Intent(activity, com.faceoslab.identity.IdentityActivity::class.java).putExtra(com.faceoslab.identity.ClassroomDemo.EXTRA, true)) }, modifier = Modifier.fillMaxWidth()) { Text("单身份课堂演示") } }
                    }
                    item { OutlinedButton(onClick = { activity.startActivity(Intent(activity, com.faceoslab.camera.LiveScreen::class.java)) }, enabled = permissionState == CameraPermissionState.GRANTED) { Text("打开前摄检测（本地、不保存图像）") } }
                    item {
                        InfoCard("相机权限", when (permissionState) {
                            CameraPermissionState.GRANTED -> "已授权。授权状态不代表相机或模型已经运行。"
                            CameraPermissionState.NOT_REQUESTED -> "未申请。可主动申请以检查权限流程。"
                            CameraPermissionState.DENIED -> "已拒绝。可再次申请；拒绝不会影响其他页面。"
                            CameraPermissionState.NOT_GRANTED -> "当前未授权。可主动再次申请；若系统不再弹窗，请打开应用权限设置。"
                        })
                        Spacer(Modifier.height(12.dp))
                        if (permissionState.canRequest) Button(onClick = { permissionLauncher.launch(Manifest.permission.CAMERA) }) { Text(if (requested) "再次申请相机权限" else "申请相机权限") }
                        if (permissionState.showSettings) OutlinedButton(onClick = {
                            try { activity.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${activity.packageName}"))) }
                            catch (_: android.content.ActivityNotFoundException) { message = "系统未提供应用设置入口，请手动检查" }
                        }) { Text("打开应用权限设置") }
                    }
                    if (classroomAvailable) {
                        item { OutlinedButton(onClick = { activity.startActivity(Intent(activity, com.faceoslab.camera.PairedFieldActivity::class.java)) }, enabled = permissionState == CameraPermissionState.GRANTED) { Text("E1 同帧对照") } }
                    }
                    item { OutlinedButton(onClick = { activity.startActivity(Intent(activity, com.faceoslab.camera.LiveScreen::class.java).putExtra("m4", true)) }, enabled = permissionState == CameraPermissionState.GRANTED) { Text("M4 研究分数采集") } }
                    item { InfoCard("本地推理", if(classroomAvailable) "课堂演示可注册一位身份，查看活体与匹配结果。研究分数采集使用独立模板库。" else "前摄检测使用本地 SCRFD。研究入口可运行身份与活体模型。") }
                }
                1 -> {
                    if (classroomAvailable) item {
                        InfoCard("课堂身份", "查看、注册或删除单身份课堂演示使用的本机模板。")
                        Button(onClick = {
                            activity.startActivity(Intent(activity, com.faceoslab.identity.IdentityActivity::class.java)
                                .putExtra(com.faceoslab.identity.ClassroomDemo.EXTRA, true))
                        }) { Text("管理课堂身份") }
                    }
                    item {
                        InfoCard("研究模板库", "用于研究分数采集，与课堂身份分别加密保存。")
                        OutlinedButton(onClick = {
                            activity.startActivity(Intent(activity, com.faceoslab.identity.IdentityActivity::class.java))
                        }) { Text("管理研究模板") }
                    }
                }
                2 -> {
                    item { InfoCard("当前进程", "主进程 PID：${Process.myPid()}\n主线程 TID：$mainTid") }
                    if (classroomAvailable) {
                        item {
                            Button(onClick = {
                                activity.startActivity(Intent(activity, com.faceoslab.camera.LiveScreen::class.java)
                                    .putExtra("m4", true)
                                    .putExtra(com.faceoslab.identity.ClassroomDemo.EXTRA, true)
                                    .putExtra(com.faceoslab.identity.ClassroomDemo.SHOW_MONITOR, true))
                            }, enabled = permissionState == CameraPermissionState.GRANTED) { Text("打开前摄与课堂系统状态") }
                            if (permissionState != CameraPermissionState.GRANTED) Text("请先在实时页授权前摄")
                        }
                    }
                    item {
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            Button(onClick = { refresh++ }, enabled = !collecting) { Text(if (collecting) "采集中" else "刷新摘要") }
                            OutlinedButton(onClick = { export() }, enabled = snapshot != null && !collecting && pendingJson == null && !exporting) { Text("导出摘要") }
                        }
                        snapshot?.let { Text("单调采集时间：${it.collectedElapsedRealtimeNanos} ns（开机后）", style = MaterialTheme.typography.bodySmall) }
                    }
                    items(snapshot?.fields.orEmpty(), key = { it.key }) { field ->
                        val state = when (field.status.name) {
                            "AVAILABLE" -> "可用"
                            "UNSUPPORTED" -> "不支持"
                            "NOT_COLLECTED" -> "未采集"
                            else -> "不可获得"
                        }
                        InfoCard(field.label, "${field.value ?: state}\n状态：$state\n来源：${field.source}" + (field.note?.let { "\n$it" } ?: ""))
                    }
                }
                3 -> {
                    item { OutlinedButton(onClick = {
                        activity.startActivity(Intent(activity, com.faceoslab.ui.CourseReplayActivity::class.java))
                    }) { Text(activity.getString(R.string.course_replay)) } }
                    if (activity.packageName == "com.faceoslab" && android.os.Build.VERSION.SDK_INT >= 28 &&
                        activity.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0) {
                        item { Button(onClick = { activity.startActivity(Intent(activity, com.faceoslab.ipc.RecoveryActivity::class.java)) }) {
                            Text(activity.getString(R.string.ipc_model_recovery))
                        } }
                    }
                    item { Button(onClick = { activity.startActivity(Intent(activity, com.faceoslab.ipc.IpcTestActivity::class.java)) }) { Text("M5a 双进程通信测试") } }
                    item { InfoCard("确定性协议测试", "仅验证AIDL小请求；不运行人脸模型，不代表性能或准确率验收。") }
                }
                4 -> {
                    item { InfoCard("运行诊断", "课堂前摄页可查看单进程线程与阶段耗时。实验页提供独立的双进程 AIDL 通信测试。") }
                    item { OutlinedButton(onClick = { export() }, enabled = snapshot != null && !collecting && pendingJson == null && !exporting) { Text("导出设备摘要") } }
                }
            }
        }
    }
}

@Composable
private fun InfoCard(title: String, body: String) {
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            Text(body, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
