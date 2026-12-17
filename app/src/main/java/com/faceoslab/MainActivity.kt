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
import androidx.activity.SystemBarStyle
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.background
import androidx.compose.ui.Alignment
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.dimensionResource
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.faceoslab.ui.EntryRow
import com.faceoslab.ui.GroupSurface
import com.faceoslab.ui.LabButton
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

@OptIn(ExperimentalMaterial3Api::class)
class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val bars = SystemBarStyle.light(android.graphics.Color.TRANSPARENT, getColor(R.color.classroom_canvas))
        enableEdgeToEdge(statusBarStyle = bars, navigationBarStyle = bars)
        val mainTid = Process.myTid()
        setContent {
            val base = lightColorScheme()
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
            MaterialTheme(colorScheme = colors) {
                CompositionLocalProvider(LocalRippleConfiguration provides RippleConfiguration(color = accent)) {
                    FaceOSApp(this, mainTid)
                }
            }
        }
    }
}

@Composable
private fun FaceOSApp(activity: ComponentActivity, mainTid: Int) {
    val diagnostic = activity.packageName != "com.faceoslab"
    val pages = if (diagnostic) listOf("实时", "身份", "系统", "实验", "诊断") else listOf("实时", "身份", "系统", "实验")
    val classroomAvailable = remember { com.faceoslab.identity.ClassroomDemo.supported(activity) }
    val icons = listOf(R.drawable.lab_live, R.drawable.lab_identity, R.drawable.lab_system, R.drawable.lab_experiment, R.drawable.lab_diagnostics)
    var page by rememberSaveable { mutableIntStateOf(0) }
    LaunchedEffect(pages.size) { if (page !in pages.indices) page = 0 }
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
        Column {
            HorizontalDivider(thickness = dimensionResource(R.dimen.lab_hairline), color = colorResource(R.color.classroom_line))
            NavigationBar(containerColor = colorResource(R.color.classroom_card), tonalElevation = 0.dp) {
                pages.forEachIndexed { index, title ->
                    NavigationBarItem(selected = page == index, onClick = { page = index },
                        icon = { Icon(painterResource(icons[index]), null) }, label = { Text(title) },
                        colors = NavigationBarItemDefaults.colors(indicatorColor = Color.Transparent,
                            selectedIconColor = MaterialTheme.colorScheme.primary, selectedTextColor = MaterialTheme.colorScheme.primary,
                            unselectedIconColor = MaterialTheme.colorScheme.onSurfaceVariant, unselectedTextColor = MaterialTheme.colorScheme.onSurfaceVariant))
                }
            }
        }
    }) { padding ->
        LazyColumn(modifier = Modifier.fillMaxSize().padding(padding),
            contentPadding = PaddingValues(dimensionResource(R.dimen.lab_page_margin)), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            item {
                Text("FACEOS LAB", style = MaterialTheme.typography.labelSmall, letterSpacing = 1.5.sp,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                Text(pages.getOrElse(page) { pages.first() }, fontSize = 32.sp, lineHeight = 40.sp, fontWeight = FontWeight.Bold)
                message?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
                exportMessage?.let { Text(it, color = MaterialTheme.colorScheme.primary) }
            }
            when (page) {
                0 -> {
                    item {
                        GroupSurface {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                Text(if (classroomAvailable) "人脸识别与活体检测" else "人脸检测", fontWeight = FontWeight.SemiBold, fontSize = 17.sp)
                                Text(if (classroomAvailable) "请正对前摄。识别结果在手机上显示，首次使用可在身份页注册。" else "使用前置摄像头查看人脸框和检测耗时。")
                                LabButton(onClick = {
                                    val intent = Intent(activity, com.faceoslab.camera.LiveScreen::class.java)
                                    if (classroomAvailable) intent.putExtra("m4", true).putExtra(com.faceoslab.identity.ClassroomDemo.EXTRA, true)
                                    activity.startActivity(intent)
                                }, enabled = permissionState == CameraPermissionState.GRANTED, modifier = Modifier.fillMaxWidth()) {
                                    Text(if (classroomAvailable) "开始识别" else "打开前摄检测")
                                }
                            }
                        }
                    }
                    if (permissionState != CameraPermissionState.GRANTED) item {
                        InfoCard("相机权限", when (permissionState) {
                            CameraPermissionState.GRANTED -> "已授权。授权状态不代表相机或模型已经运行。"
                            CameraPermissionState.NOT_REQUESTED -> "未申请。可主动申请以检查权限流程。"
                            CameraPermissionState.DENIED -> "已拒绝。可再次申请；拒绝不会影响其他页面。"
                            CameraPermissionState.NOT_GRANTED -> "当前未授权。可主动再次申请；若系统不再弹窗，请打开应用权限设置。"
                        })
                        Spacer(Modifier.height(12.dp))
                        if (permissionState.canRequest) LabButton(onClick = { permissionLauncher.launch(Manifest.permission.CAMERA) }) { Text(if (requested) "再次申请相机权限" else "申请相机权限") }
                        if (permissionState.showSettings) LabButton(primary = false, onClick = {
                            try { activity.startActivity(Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:${activity.packageName}"))) }
                            catch (_: android.content.ActivityNotFoundException) { message = "系统未提供应用设置入口，请手动检查" }
                        }) { Text("打开应用权限设置") }
                    }
                    if (diagnostic) item {
                        GroupSurface {
                            EntryRow("研究分数采集", "使用研究模板记录匿名分数", permissionState == CameraPermissionState.GRANTED) {
                                activity.startActivity(Intent(activity, com.faceoslab.camera.LiveScreen::class.java).putExtra("m4", true))
                            }
                        }
                    }
                }
                1 -> {
                    if (classroomAvailable) item {
                        InfoCard("已注册身份", "课堂识别支持一位注册者。模板只保存在这台手机上。")
                        Spacer(Modifier.height(12.dp))
                        LabButton(onClick = {
                            activity.startActivity(Intent(activity, com.faceoslab.identity.IdentityActivity::class.java)
                                .putExtra(com.faceoslab.identity.ClassroomDemo.EXTRA, true))
                        }, modifier = Modifier.fillMaxWidth()) { Text("管理身份") }
                    }
                    if (!classroomAvailable && !diagnostic) item { InfoCard("身份识别", "当前设备可使用前摄检测，课堂身份识别已在指定 K90 上验证。") }
                    if (diagnostic) item {
                        InfoCard("研究模板库", "用于研究分数采集，与课堂身份分别加密保存。")
                        LabButton(primary = false, onClick = {
                            activity.startActivity(Intent(activity, com.faceoslab.identity.IdentityActivity::class.java))
                        }) { Text("管理研究模板") }
                    }
                }
                2 -> {
                    item {
                        GroupSurface {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                                Text("当前进程",fontWeight=FontWeight.SemiBold,fontSize=17.sp)
                                Row(modifier=Modifier.background(colorResource(R.color.classroom_alt),
                                    RoundedCornerShape(dimensionResource(R.dimen.lab_pill_radius))).padding(horizontal=12.dp,vertical=4.dp),
                                    verticalAlignment=Alignment.CenterVertically,horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                                    Spacer(Modifier.size(8.dp).background(colorResource(R.color.classroom_success),androidx.compose.foundation.shape.CircleShape))
                                    Text("本地运行",style=MaterialTheme.typography.labelMedium)
                                }
                                Row(horizontalArrangement=Arrangement.spacedBy(16.dp)) {
                                    for ((label,value) in listOf("主进程 PID" to Process.myPid(),"主线程 TID" to mainTid)) {
                                        Column(Modifier.weight(1f)) {
                                            Text(label,style=MaterialTheme.typography.labelMedium)
                                            Text(value.toString(),style=MaterialTheme.typography.headlineSmall.copy(fontFeatureSettings="tnum"))
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if (classroomAvailable) {
                        item {
                            LabButton(onClick = {
                                activity.startActivity(Intent(activity, com.faceoslab.camera.LiveScreen::class.java)
                                    .putExtra("m4", true)
                                    .putExtra(com.faceoslab.identity.ClassroomDemo.EXTRA, true)
                                    .putExtra(com.faceoslab.identity.ClassroomDemo.SHOW_MONITOR, true))
                            }, modifier = Modifier.fillMaxWidth(), enabled = permissionState == CameraPermissionState.GRANTED) { Text("查看实时系统读数") }
                            if (permissionState != CameraPermissionState.GRANTED) Text("请先在实时页授权前摄")
                        }
                    }
                    item {
                        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            LabButton(primary = false, onClick = { refresh++ }, enabled = !collecting) { Text(if (collecting) "采集中" else "刷新摘要") }
                            if (diagnostic) LabButton(primary = false, onClick = { export() }, enabled = snapshot != null && !collecting && pendingJson == null && !exporting) { Text("导出摘要") }
                        }
                        snapshot?.let { Text("单调采集时间：${it.collectedElapsedRealtimeNanos} ns（开机后）", style = MaterialTheme.typography.bodySmall.copy(fontFeatureSettings = "tnum")) }
                    }
                    items(snapshot?.fields.orEmpty(), key = { it.key }) { field ->
                        val state = when (field.status.name) {
                            "AVAILABLE" -> "可用"
                            "UNSUPPORTED" -> "不支持"
                            "NOT_COLLECTED" -> "未采集"
                            else -> "不可获得"
                        }
                        GroupSurface {
                            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                                    Text(field.label, Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                                    Text(field.value ?: state, Modifier.weight(1f), textAlign = androidx.compose.ui.text.style.TextAlign.End,
                                        style = MaterialTheme.typography.bodyMedium.copy(fontFeatureSettings = "tnum"))
                                }
                                Text("状态：$state · 来源：${field.source}", style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                                field.note?.let { Text(it, style = MaterialTheme.typography.bodySmall) }
                            }
                        }
                    }
                }
                3 -> {
                    item {
                        GroupSurface {
                            EntryRow(activity.getString(R.string.course_replay), "查看已归档的 K90 实验") {
                                activity.startActivity(Intent(activity, com.faceoslab.ui.CourseReplayActivity::class.java))
                            }
                            if (activity.packageName == "com.faceoslab" && android.os.Build.VERSION.SDK_INT >= 28 &&
                                activity.applicationInfo.flags and android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE != 0) {
                                EntryRow(activity.getString(R.string.ipc_model_recovery), "独立进程中的三模型验证", divider = true) {
                                    activity.startActivity(Intent(activity, com.faceoslab.ipc.RecoveryActivity::class.java))
                                }
                            }
                            if (diagnostic) EntryRow("双进程通信测试", "查看 Binder 请求与回传", divider = true) {
                                activity.startActivity(Intent(activity, com.faceoslab.ipc.IpcTestActivity::class.java))
                            }
                        }
                    }
                    if (diagnostic) item { InfoCard("确定性协议测试", "仅验证AIDL小请求；不运行人脸模型，不代表性能或准确率验收。") }
                }
                4 -> {
                    item { InfoCard("运行诊断", "课堂前摄页可查看单进程线程与阶段耗时。实验页提供独立的双进程 AIDL 通信测试。") }
                    item { LabButton(primary = false, onClick = { export() }, enabled = snapshot != null && !collecting && pendingJson == null && !exporting) { Text("导出设备摘要") } }
                }
            }
        }
    }
}

@Composable
private fun InfoCard(title: String, body: String) {
    GroupSurface {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(title, style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.SemiBold))
            Text(body, style = MaterialTheme.typography.bodyMedium.copy(fontFeatureSettings = "tnum"), color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
