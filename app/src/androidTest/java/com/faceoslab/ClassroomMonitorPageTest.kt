package com.faceoslab

import android.content.Intent
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.view.ViewGroup
import android.widget.Button
import android.widget.TextView
import androidx.core.view.descendants
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.LiveScreen
import com.faceoslab.camera.M3TestHooks
import com.faceoslab.identity.ClassroomDemo
import com.faceoslab.device.Availability
import com.faceoslab.device.DeviceInfoCollector
import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class ClassroomMonitorPageTest {
    @Test fun classroomLayoutKeepsPreviewWhenReadingsExpand() {
        val inst = InstrumentationRegistry.getInstrumentation()
        inst.runOnMainSync {
            for ((width, height) in listOf(360 to 720, 720 to 360)) {
                val base = inst.targetContext
                val config = android.content.res.Configuration(base.resources.configuration).apply {
                    orientation = if (width > height) android.content.res.Configuration.ORIENTATION_LANDSCAPE
                                  else android.content.res.Configuration.ORIENTATION_PORTRAIT
                    fontScale = 1.5f
                }
                val ctx = android.view.ContextThemeWrapper(base.createConfigurationContext(config), R.style.Theme_FaceOSLab)
                val room = com.faceoslab.camera.ClassroomLiveView(ctx, false)
                fun layout() {
                    fun spec(dp: Int) = android.view.View.MeasureSpec.makeMeasureSpec(
                        com.faceoslab.ui.ClassroomStyle.dp(ctx, dp), android.view.View.MeasureSpec.EXACTLY)
                    room.measure(spec(width), spec(height))
                    room.layout(0, 0, room.measuredWidth, room.measuredHeight)
                }
                layout()
                val before = room.camera.width to room.camera.height
                assertTrue(before.first > 0 && before.second > 0)
                room.showFrame(41, 1, 17, 55)
                room.showMonitor(com.faceoslab.camera.ClassroomMonitor.Readings("排队测试", "资源测试", "阶段测试", "模型统计测试"))
                layout()
                assertEquals(before, room.camera.width to room.camera.height)
                val labels = room.descendants.filterIsInstance<TextView>()
                assertTrue(labels.any { it.text == "17 ms" })
                assertTrue(labels.any { it.text == "55 ms" })
                room.clearFrame()
                room.hideMonitor()
                assertTrue(labels.none { it.text == "排队测试" })
                assertTrue(labels.none { it.text == "17 ms" || it.text == "55 ms" })
            }
        }
    }

    @Test fun snapshotReportsCurrentProcessMemory() {
        val inst = InstrumentationRegistry.getInstrumentation()
        var mainTid = 0
        inst.runOnMainSync { mainTid = android.os.Process.myTid() }
        val fields = DeviceInfoCollector(inst.targetContext).collect(mainTid).fields
        val pss = fields.single { it.key == "process.pss" }
        assertEquals(Availability.AVAILABLE, pss.status)
        assertTrue(checkNotNull(pss.value).toLong() > 0)
    }

    @Test fun countsBusyFrameAndClearsOnReopen() {
        val inst = InstrumentationRegistry.getInstrumentation()
        val context = inst.targetContext
        val ready = CountDownLatch(1)
        val entered = CountDownLatch(1)
        val release = CountDownLatch(1)
        val launcher = checkNotNull(context.packageManager.getLaunchIntentForPackage(context.packageName)?.component)
        M3TestHooks.suppressCamera = true
        M3TestHooks.event = { _, _, name -> if (name == "MODEL_READY") ready.countDown() }
        val intent = Intent(context, LiveScreen::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            .putExtra("m4", true).putExtra(ClassroomDemo.EXTRA, true).putExtra(ClassroomDemo.SHOW_MONITOR, true)
        try {
            ParcelFileDescriptor.AutoCloseInputStream(inst.uiAutomation.executeShellCommand(
                "am start -W -n ${launcher.flattenToString()}")).use { it.readBytes() }
            ActivityScenario.launch<LiveScreen>(intent).use { scenario ->
                lateinit var page: LiveScreen
                scenario.onActivity { page = it }
                assertTrue(ready.await(25, TimeUnit.SECONDS))
                fun texts() = page.findViewById<ViewGroup>(android.R.id.content).descendants.filterIsInstance<TextView>()
                fun awaitLabel(description: String, matches: (String) -> Boolean) {
                    val end = SystemClock.elapsedRealtime() + 5000
                    var found = false
                    while (!found && SystemClock.elapsedRealtime() < end) {
                        scenario.onActivity { found = texts().any { v -> v.isShown && matches(v.text.toString().replace('\t', ' ')) } }
                        if (!found) SystemClock.sleep(50)
                    }
                    assertTrue(description, found)
                }
                fun awaitText(fragment: String) = awaitLabel(fragment) { fragment in it }
                awaitText("准入 0\n忙丢弃 0")
                awaitText("可用许可 1/1\n忙丢弃率 等待回调")
                awaitText("回调至应用 P50 / P95：等待结果（最近 0 帧）")
                awaitText("漏收绘制报告")
                awaitText("活体　0/0 帧")
                if (android.os.Build.VERSION.SDK_INT >= 31) {
                    val measuredBudget = Regex("窗口绘制超预算：\\d+/[1-9]\\d*")
                    awaitLabel("收到窗口帧的有效绘制预算", measuredBudget::containsMatchIn)
                }
                M3TestHooks.beforeRun = { entered.countDown(); check(release.await(12, TimeUnit.SECONDS)) }
                try {
                    page.consume(syntheticImage())
                    assertTrue(entered.await(10, TimeUnit.SECONDS))
                    page.consume(syntheticImage())
                    awaitText("准入 1\n忙丢弃 1\n已应用 0\n占用 1/1")
                    awaitText("可用许可 0/1\n忙丢弃率 50.0%")
                    awaitText("推理线程处理")
                } finally { release.countDown() }
                awaitText("占用 0/1")
                awaitText("当前应用任务 空闲")
                awaitText("可用许可 1/1\n忙丢弃率 50.0%")
                scenario.onActivity {
                    val toggle = texts().filterIsInstance<Button>().single { b -> b.text == "收起系统状态" }
                    toggle.performClick()
                    assertTrue(texts().none { v -> v.isShown && "进程 CPU" in v.text.toString() })
                    toggle.performClick()
                }
                awaitText("准入 0\n忙丢弃 0\n已应用 0")
            }
        } finally { release.countDown(); M3TestHooks.reset() }
    }
}
