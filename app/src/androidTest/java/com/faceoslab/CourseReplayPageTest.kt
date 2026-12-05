package com.faceoslab

import android.os.SystemClock
import android.view.ViewGroup
import android.webkit.WebView
import android.widget.Button
import androidx.core.view.descendants
import androidx.test.core.app.ActivityScenario
import com.faceoslab.ui.CourseReplayActivity
import org.junit.Assert.*
import org.junit.Test

class CourseReplayPageTest {
    @Test fun packagedPageLoadsOfflineAndReturns() {
        openClassroomHomeForTest()
        ActivityScenario.launch(CourseReplayActivity::class.java).use { scene ->
            var loaded = false
            val deadline = SystemClock.elapsedRealtime() + 10_000
            while (!loaded && SystemClock.elapsedRealtime() < deadline) {
                scene.onActivity { activity ->
                    val web = activity.findViewById<ViewGroup>(android.R.id.content).descendants.filterIsInstance<WebView>().single()
                    assertTrue(web.settings.blockNetworkLoads)
                    loaded = web.title == "K90 实验回放" && web.progress == 100
                }
                if (!loaded) SystemClock.sleep(50)
            }
            assertTrue("本地回放页面未完成加载", loaded)
            scene.onActivity { activity ->
                activity.findViewById<ViewGroup>(android.R.id.content).descendants.filterIsInstance<Button>()
                    .single { it.text == activity.getString(R.string.course_replay_back) }.performClick()
                assertTrue(activity.isFinishing)
            }
        }
    }
}
