package com.faceoslab

import android.app.Activity
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import androidx.core.view.descendants
import android.view.ViewGroup
import com.faceoslab.camera.CameraPageLayout
import android.graphics.Rect
import android.os.SystemClock
import android.view.MotionEvent
import android.view.WindowManager
import android.view.accessibility.AccessibilityNodeInfo
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import androidx.test.platform.app.InstrumentationRegistry
import com.faceoslab.camera.LiveScreen
import com.faceoslab.identity.ClassroomDemo
import com.faceoslab.identity.IdentityActivity
import com.faceoslab.ipc.IpcTestActivity
import com.faceoslab.ipc.RecoveryActivity
import com.faceoslab.ui.CourseReplayActivity
import java.io.File
import org.junit.Assume.assumeTrue
import org.junit.Test

/** Opt-in review screenshots. Camera pages require the operator to point the device at an empty wall. */
class ClassroomPageCapture {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val ui get() = instrumentation.uiAutomation
    private val app get() = instrumentation.targetContext
    private val output get() = File(app.cacheDir, "course-ui-review")

    private fun foreground(type: Class<out Activity>): Activity {
        val end = SystemClock.elapsedRealtime() + 12000
        while (SystemClock.elapsedRealtime() < end) {
            var answer: Activity? = null
            instrumentation.runOnMainSync {
                answer = ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)
                    .firstOrNull { type.isInstance(it) }
                answer?.window?.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
            answer?.let { return it }
            SystemClock.sleep(150)
        }
        error("等待页面超时：${type.simpleName}")
    }

    private fun descendants(node: AccessibilityNodeInfo): Sequence<AccessibilityNodeInfo> = sequence {
        yield(node)
        for (i in 0 until node.childCount) node.getChild(i)?.let { yieldAll(descendants(it)) }
    }

    private fun root(): AccessibilityNodeInfo = checkNotNull(ui.rootInActiveWindow).also {
        check(it.packageName == app.packageName) { "课堂应用不在前台" }
    }

    private fun capture(name: String, activity: Activity? = null) {
        instrumentation.waitForIdleSync()
        SystemClock.sleep(350)
        val tree = root()
        val shot = checkNotNull(ui.takeScreenshot())
        val image = shot.copy(Bitmap.Config.ARGB_8888, true)
        shot.recycle()
        val canvas = Canvas(image)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        if (activity is LiveScreen) {
            // Mask the actual viewport before writing any image to device storage.
            instrumentation.runOnMainSync {
                val camera = activity.findViewById<ViewGroup>(android.R.id.content).descendants
                    .filterIsInstance<CameraPageLayout>().single().camera
                val origin = IntArray(2).also(camera::getLocationOnScreen)
                val bounds = Rect(origin[0], origin[1], origin[0]+camera.width, origin[1]+camera.height)
                check(bounds.width() > 0 && bounds.height() > 0)
                val radius = activity.resources.getDimension(R.dimen.lab_card_radius)
                paint.color = app.getColor(R.color.classroom_preview)
                canvas.drawRoundRect(android.graphics.RectF(bounds), radius, radius, paint)
                paint.color = app.getColor(R.color.classroom_on_accent)
                paint.textAlign = Paint.Align.CENTER
                paint.textSize = activity.resources.displayMetrics.density * 16
                canvas.drawText("前摄画面已遮盖",bounds.exactCenterX(),bounds.exactCenterY(),paint)
                val badge = camera.getChildAt(camera.childCount-1) as android.widget.TextView
                val loc = IntArray(2).also(badge::getLocationOnScreen)
                canvas.save()
                canvas.translate(loc[0].toFloat(),loc[1].toFloat())
                badge.draw(canvas)
                canvas.restore()
            }
        }
        for (node in descendants(tree).filter { it.text?.startsWith("删除：") == true }) {
            val bounds = Rect().also(node::getBoundsInScreen)
            paint.color = app.getColor(R.color.classroom_card)
            canvas.drawRect(bounds, paint)
            paint.color = app.getColor(R.color.classroom_danger)
            paint.textAlign = Paint.Align.CENTER
            paint.textSize = android.util.TypedValue.applyDimension(android.util.TypedValue.COMPLEX_UNIT_SP,16f,app.resources.displayMetrics)
            canvas.drawText("删除：昵称已遮盖",bounds.exactCenterX(),bounds.exactCenterY()-(paint.descent()+paint.ascent())/2,paint)
        }
        output.mkdirs()
        File(output, "$name.png").outputStream().use { check(image.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        image.recycle()
    }

    private fun tab(label: String, marker: String, name: String) {
        val button = descendants(root()).filter { it.text?.toString() == label }
            .maxBy { Rect().also(it::getBoundsInScreen).bottom }
        val bounds = Rect().also(button::getBoundsInScreen)
        val home = foreground(MainActivity::class.java)
        instrumentation.runOnMainSync {
            val view = home.window.decorView
            val origin = IntArray(2).also(view::getLocationOnScreen)
            val at = SystemClock.uptimeMillis()
            for (action in listOf(MotionEvent.ACTION_DOWN, MotionEvent.ACTION_UP)) {
                val event = MotionEvent.obtain(at, SystemClock.uptimeMillis(), action,
                    bounds.exactCenterX()-origin[0], bounds.exactCenterY()-origin[1], 0)
                try { view.dispatchTouchEvent(event) } finally { event.recycle() }
            }
        }
        val end = SystemClock.elapsedRealtime() + 6000
        while (descendants(root()).none { it.text?.contains(marker) == true }) {
            check(SystemClock.elapsedRealtime() < end) { "未打开：$label" }
            SystemClock.sleep(120)
        }
        // Capture the settled tab, after its touch ripple has faded.
        SystemClock.sleep(450)
        capture(name)
    }

    private fun page(name: String, type: Class<out Activity>, extras: Intent.() -> Unit = {}) {
        val intent = Intent(app, type).apply(extras)
        val home = foreground(MainActivity::class.java)
        instrumentation.runOnMainSync { home.startActivity(intent) }
        val activity = foreground(type)
        try {
            check(activity.window.attributes.flags and WindowManager.LayoutParams.FLAG_SECURE == 0)
            SystemClock.sleep(if (type == LiveScreen::class.java) 3500 else 1200)
            capture(name,activity)
        } finally { instrumentation.runOnMainSync { activity.finish() } }
    }

    @Test fun captureReviewPages() {
        val args = InstrumentationRegistry.getArguments()
        assumeTrue(args.getString("reviewPages") == "true")
        openClassroomHomeForTest()
        val home = foreground(MainActivity::class.java)
        try {
            SystemClock.sleep(800)
            tab("实时", "单身份课堂演示", "01-live")
            tab("身份", "管理课堂身份", "02-identity")
            tab("系统", "当前进程", "03-system")
            tab("实验", "推理服务退出与重连", "04-experiments")
            tab("诊断", "运行诊断", "05-diagnostics")
            page("06-classroom-identity", IdentityActivity::class.java) { putExtra(ClassroomDemo.EXTRA, true) }
            page("07-research-identity", IdentityActivity::class.java)
            page("08-replay", CourseReplayActivity::class.java)
            page("09-recovery", RecoveryActivity::class.java)
            page("10-ipc", IpcTestActivity::class.java)
            if (args.getString("emptyWall") == "true") {
                page("11-detection", LiveScreen::class.java)
                page("12-classroom-camera", LiveScreen::class.java) {
                    putExtra("m4", true); putExtra(ClassroomDemo.EXTRA, true)
                }
                page("13-camera-system", LiveScreen::class.java) {
                    putExtra("m4", true); putExtra(ClassroomDemo.EXTRA, true); putExtra(ClassroomDemo.SHOW_MONITOR, true)
                }
                page("14-research-camera", LiveScreen::class.java) { putExtra("m4", true) }
                page("15-enrollment", LiveScreen::class.java) {
                    putExtra("m4", true); putExtra(ClassroomDemo.EXTRA, true); putExtra("enroll", "界面预览")
                }
            }
        } finally { instrumentation.runOnMainSync { home.window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) } }
    }
}
