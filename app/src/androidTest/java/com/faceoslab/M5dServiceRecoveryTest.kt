package com.faceoslab

import android.os.Process
import android.os.SystemClock
import android.view.ViewGroup
import android.widget.Button
import android.widget.TextView
import androidx.core.view.descendants
import androidx.test.core.app.ActivityScenario
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.ipc.RecoveryActivity
import org.junit.Assert.*
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

class M5dServiceRecoveryTest {
    @Test fun realServiceExitAndCheckedOutputInNewProcess() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("m5dFault") == "true")
        val pid = Process.myPid()
        ActivityScenario.launch(RecoveryActivity::class.java).use { scene ->
            fun click(label: String) = scene.onActivity { page ->
                val b = page.findViewById<ViewGroup>(android.R.id.content).descendants
                    .filterIsInstance<Button>().single { it.text == label }
                assertTrue(b.isEnabled)
                b.performClick()
            }
            fun await(label: String): String {
                val end = SystemClock.elapsedRealtime() + 90_000
                var text = ""
                do {
                    scene.onActivity { page ->
                        text = page.findViewById<ViewGroup>(android.R.id.content).descendants
                            .filterIsInstance<TextView>().joinToString("\n") { it.text }
                    }
                    if (label in text) return text
                    SystemClock.sleep(100)
                } while (SystemClock.elapsedRealtime() < end)
                throw AssertionError("等待 $label 超时：$text")
            }
            fun servicePid(text: String) = Regex("服务 PID (\\d+) · 第").find(text)!!.groupValues[1].toInt()
            click("连接并验证三模型")
            val before = servicePid(await("三模型推理已就绪"))
            assertNotEquals(pid, before)
            click("模拟推理服务意外退出")
            val after = await("重连成功，三模型输出已核对")
            val newPid = servicePid(after)
            assertNotEquals(before, newPid)
            assertNotEquals(pid, newPid)
            assertTrue(after.contains("BINDER_DEAD"))
            assertTrue(after.contains("旧会话已解绑"))
            assertTrue(after.contains("主 PID $pid"))
            assertTrue(after.contains("第 2 代 · 三模型已加载"))
            assertTrue(after.contains("第 2 代 · 请求 1 输出已核对"))
            File(InstrumentationRegistry.getInstrumentation().targetContext.filesDir,
                "m5d-recovery.txt").writeText(after)
        }
    }
}
