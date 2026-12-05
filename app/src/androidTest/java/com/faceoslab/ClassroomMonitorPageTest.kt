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
import org.junit.Assert.*
import org.junit.Test
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

class ClassroomMonitorPageTest {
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
                fun awaitText(fragment: String) {
                    val end = SystemClock.elapsedRealtime() + 5000
                    var found = false
                    while (!found && SystemClock.elapsedRealtime() < end) {
                        scenario.onActivity { found = texts().any { v -> v.isShown && fragment in v.text.toString() } }
                        if (!found) SystemClock.sleep(50)
                    }
                    assertTrue(fragment, found)
                }
                awaitText("准入 0 · 忙丢弃 0")
                M3TestHooks.beforeRun = { entered.countDown(); check(release.await(12, TimeUnit.SECONDS)) }
                try {
                    page.consume(syntheticImage())
                    assertTrue(entered.await(10, TimeUnit.SECONDS))
                    page.consume(syntheticImage())
                    awaitText("准入 1 · 忙丢弃 1 · 已应用 0 · 占用 1/1")
                } finally { release.countDown() }
                awaitText("占用 0/1")
                scenario.onActivity {
                    val toggle = texts().filterIsInstance<Button>().single { b -> b.text == "收起系统状态" }
                    toggle.performClick()
                    assertTrue(texts().none { v -> v.isShown && "进程 CPU" in v.text.toString() })
                    toggle.performClick()
                }
                awaitText("准入 0 · 忙丢弃 0 · 已应用 0")
            }
        } finally { release.countDown(); M3TestHooks.reset() }
    }
}
